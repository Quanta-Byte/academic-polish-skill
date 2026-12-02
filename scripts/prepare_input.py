# -*- coding: utf-8 -*-
"""Step 1: read case inputs, split the manuscript into numbered sentences and review chunks.

usage:
  prepare_input.py --input-dir /input --work-dir /app/work --source /input/paper.md
                   [--sections "Introduction,Methods"] [--max-words 800] [--genre journal]
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from skilllib import (read_text, write_json, write_text, read_json, sha256_file, detect_lang,  # noqa: E402
                      is_protected_line, heading_of, split_sentences, norm_ws)


def word_count(s):
    cjk = len(re.findall(r'[\u3400-\u9fff]', s))
    return cjk + len(re.findall(r'[A-Za-z0-9]+', s))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input-dir', required=True)
    ap.add_argument('--work-dir', required=True)
    ap.add_argument('--source', required=True, help='manuscript file to polish (.md/.txt/.tex)')
    ap.add_argument('--sections', default='', help='comma separated heading names required by the task')
    ap.add_argument('--max-words', type=int, default=800)
    ap.add_argument('--genre', default='', help='journal|thesis|grant|rebuttal|abstract (from task.md)')
    args = ap.parse_args()

    os.makedirs(args.work_dir, exist_ok=True)
    anomalies = []
    case = None
    case_path = os.path.join(args.input_dir, 'case.json')
    input_files = []
    if os.path.isfile(case_path):
        try:
            case = read_json(case_path)
        except Exception as ex:  # noqa
            anomalies.append('case.json unreadable: %s' % ex)
    for root, _, names in os.walk(args.input_dir):
        for n in sorted(names):
            p = os.path.join(root, n)
            try:
                input_files.append({'path': os.path.relpath(p, args.input_dir).replace('\\', '/'),
                                    'bytes': os.path.getsize(p)})
            except OSError:
                pass

    text, enc = read_text(args.source)
    if '\ufffd' in text:
        anomalies.append('source contains undecodable bytes (replacement chars); encoding uncertain')
    lang = detect_lang(text)
    lines = text.split('\n')

    plan_lines, paragraphs, chunks = [], [], []
    section_path, sec_levels = [], {}
    sid = 0
    pid = 0
    cur = None  # current chunk
    chunk_idx = 0
    wanted = [s.strip() for s in args.sections.split(',') if s.strip()] if args.sections else None

    def new_chunk():
        nonlocal cur, chunk_idx
        chunk_idx += 1
        cur = {'chunk_id': 'chunk_%02d' % chunk_idx, 'path': 'chunks/chunk_%02d.md' % chunk_idx,
               'pids': [], 'words': 0, 'lines': []}
        chunks.append(cur)

    def section_matches(name):
        if not wanted:
            return True
        return any(w.lower() == name.lower() or name.lower().startswith(w.lower()) for w in wanted)

    for ln, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        heading, level = heading_of(raw)
        if heading:
            if level <= len(sec_levels):
                sec_levels = {k: v for k, v in sec_levels.items() if k < level}
                section_path = section_path[:level - 1]
            section_path = section_path[:level - 1] + [heading]
            sec_levels[level] = True
        sec_name = ' / '.join(section_path) if section_path else '(front)'
        if is_protected_line(raw):
            plan_lines.append({'line': ln, 'kind': 'protected'})
            if cur is not None and stripped:
                cur['lines'].append('[#] ' + raw.rstrip('\r'))
            continue
        pid += 1
        ptext = raw.rstrip('\r')
        spans = split_sentences(ptext, lang)
        sents = []
        for s, e in spans:
            sid += 1
            sents.append({'sid': 'S%04d' % sid, 'start': s, 'end': e, 'text': ptext[s:e]})
        para = {'pid': 'P%04d' % pid, 'line': ln, 'section': sec_name, 'sentences': sents,
                'words': word_count(ptext), 'in_scope': section_matches(sec_name.split(' / ')[-1]) or section_matches(sec_name)}
        paragraphs.append(para)
        plan_lines.append({'line': ln, 'kind': 'paragraph', 'pid': para['pid']})
        if cur is None or (cur['words'] + para['words'] > args.max_words and cur['pids']):
            new_chunk()
        cur['pids'].append(para['pid'])
        cur['words'] += para['words']
        cur['lines'].append('%s | %s' % (para['pid'], sec_name))
        for st in sents:
            cur['lines'].append('[%s] %s' % (st['sid'], st['text']))
        cur['lines'].append('')

    os.makedirs(os.path.join(args.work_dir, 'chunks'), exist_ok=True)
    for c in chunks:
        write_text(os.path.join(args.work_dir, c['path']),
                   '<!-- %s | paragraphs: %d | words: %d -->\n' % (c['chunk_id'], len(c['pids']), c['words'])
                   + '\n'.join(c['lines']) + '\n')

    out_contract = None
    case_id = None
    if isinstance(case, dict):
        out_contract = case.get('output_contract')
        case_id = case.get('case_id') or case.get('id')
    plan = {
        'case_id': case_id,
        'source': {'path': os.path.abspath(args.source), 'sha256': sha256_file(args.source),
                   'encoding': enc, 'lang': lang, 'lines': len(lines), 'chars': len(text)},
        'genre': args.genre,
        'sections_requested': wanted or [],
        'output_contract': out_contract,
        'case_json_keys': sorted(case.keys()) if isinstance(case, dict) else [],
        'input_files': input_files,
        'plan_lines': plan_lines,
        'paragraphs': paragraphs,
        'chunks': [{k: v for k, v in c.items() if k != 'lines'} for c in chunks],
        'anomalies': anomalies,
    }
    write_json(os.path.join(args.work_dir, 'plan.json'), plan)

    n_sent = sum(len(p['sentences']) for p in paragraphs)
    in_scope = [p for p in paragraphs if p['in_scope']]
    print(json.dumps({
        'plan': os.path.join(args.work_dir, 'plan.json'),
        'case_id': case_id, 'lang': lang, 'encoding': enc, 'genre': args.genre or '(unspecified)',
        'case_json_keys': plan['case_json_keys'], 'output_contract': out_contract,
        'sections_requested': plan['sections_requested'],
        'paragraphs_total': len(paragraphs), 'paragraphs_in_scope': len(in_scope),
        'sentences_total': n_sent, 'sentences_in_scope': sum(len(p['sentences']) for p in in_scope),
        'chunks': [{'chunk_id': c['chunk_id'], 'path': c['path'], 'words': c['words'], 'pids': c['pids']} for c in chunks],
        'anomalies': anomalies,
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
