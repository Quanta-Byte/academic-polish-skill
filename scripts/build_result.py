# -*- coding: utf-8 -*-
"""Step 4: validate the edit ledger, rebuild the polished text from it, run conservation and
terminology checks, and assemble the structured result.

The polished text is *derived* from (original + ledger), so every difference in the output
corresponds to exactly one record. Nothing is hand-edited.

usage:
  build_result.py --work-dir /app/work --out-dir /app/output [--input-dir /input] [--terms work/terminology.csv]
                  [--genre journal] [--sections "Introduction,Methods"] [--no-require-review]
"""
import argparse
import json
import os
import re
import shutil
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from skilllib import (read_text, write_text, write_json, read_json, sha256_file, norm_ws,  # noqa: E402
                      load_records, is_protected_line)
import conservation_check as cc  # noqa: E402
import term_scan as ts  # noqa: E402

EDIT_TYPES = ['grammar', 'punctuation', 'word_choice', 'term_consistency', 'register_tone', 'hedge_guard',
              'sentence_split', 'merge', 'redundancy', 'typo', 'format', 'other']
RISK_ORDER = {'low': 0, 'medium': 1, 'high': 2}


def max_risk(a, b):
    return a if RISK_ORDER.get(a, 0) >= RISK_ORDER.get(b, 0) else b


def md_cell(s):
    s = norm_ws(str(s)).replace('|', '\\|')
    return s if s else '—'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work-dir', required=True)
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--input-dir', default='')
    ap.add_argument('--terms', default='')
    ap.add_argument('--genre', default='')
    ap.add_argument('--sections', default='')
    ap.add_argument('--source', default='', help='override source path (default: plan.json source)')
    ap.add_argument('--no-require-review', action='store_true')
    args = ap.parse_args()
    wd, od = args.work_dir, args.out_dir
    os.makedirs(od, exist_ok=True)
    anomalies, gaps, uncertainty, human_items = [], [], [], []
    plan_path = os.path.join(wd, 'plan.json')
    if not os.path.isfile(plan_path):
        print(json.dumps({'status': 'failed', 'error': 'plan.json missing; run prepare_input.py first'}, ensure_ascii=False))
        sys.exit(1)
    plan = read_json(plan_path)
    src = args.source or plan['source']['path']
    if not os.path.isfile(src):
        print(json.dumps({'status': 'failed', 'error': 'source missing: %s' % src}, ensure_ascii=False))
        sys.exit(1)
    text, enc = read_text(src)
    sha = sha256_file(src)
    if sha != plan['source']['sha256']:
        anomalies.append('source sha256 differs from plan.json; sentence offsets may be stale')
    lines = text.split('\n')
    anomalies += ['prepare: ' + a for a in plan.get('anomalies', [])]

    # ---- index sentences
    sent_index, para_index = {}, {}
    for p in plan['paragraphs']:
        para_index[p['pid']] = p
        for s in p['sentences']:
            sent_index[s['sid']] = (p, s)
    edits_by_pid = defaultdict(dict)

    # ---- validate ledger
    recs, rec_errors = load_records(wd)
    for e in rec_errors:
        anomalies.append('ledger: %s' % json.dumps(e, ensure_ascii=False))
    valid, dropped = [], []
    for r in recs:
        sid = r['sid']
        if sid not in sent_index:
            dropped.append({'sid': sid, 'why': 'unknown_sid'})
            continue
        para, sent = sent_index[sid]
        orig, rev = norm_ws(r.get('original', '')), r.get('revised', None)
        if rev is None:
            dropped.append({'sid': sid, 'why': 'no_revised_field'})
            continue
        if orig != norm_ws(sent['text']):
            dropped.append({'sid': sid, 'why': 'original_mismatch', 'expected': sent['text'][:160], 'got': r.get('original', '')[:160]})
            continue
        types = [t for t in (r.get('edit_types') or []) if isinstance(t, str)]
        if norm_ws(rev) == norm_ws(sent['text']):
            dropped.append({'sid': sid, 'why': 'noop (revised == original)'})
            continue
        if not rev.strip() and 'merge' not in types:
            dropped.append({'sid': sid, 'why': 'empty revised without merge type'})
            continue
        flags, ratio = cc.check_pair(sent['text'], rev, sid)
        override = r.get('override') or ''
        auto = 'low'
        for f in flags:
            f['acknowledged'] = bool(override)
            auto = max_risk(auto, f['severity'])
        unknown_types = [t for t in types if t not in EDIT_TYPES]
        if unknown_types:
            anomalies.append('%s: unknown edit_types %s' % (sid, unknown_types))
        if not types:
            flags.append(dict(code='missing_edit_type', severity='medium', detail='edit_types empty', sid=sid, acknowledged=False))
            auto = max_risk(auto, 'medium')
        reason = norm_ws(r.get('reason', ''))
        if len(reason) < 5:
            flags.append(dict(code='missing_reason', severity='high', detail='reason shorter than 5 chars', sid=sid, acknowledged=False))
            auto = max_risk(auto, 'high')
        risk = max_risk(max_risk(r.get('risk', 'low'), auto), 'high' if any(f['severity'] == 'high' and not f['acknowledged'] for f in flags) else 'low')
        hc = bool(r.get('human_confirm')) or bool(override) or risk == 'high'
        rec = {'sid': sid, 'pid': para['pid'], 'section': para['section'], 'line': para['line'],
               'original': sent['text'], 'revised': rev, 'edit_types': types, 'reason': reason,
               'risk': risk, 'declared_risk': r.get('risk', ''), 'human_confirm': hc,
               'override': override, 'rewrite_ratio': round(ratio, 3), 'flags': flags, 'note': r.get('note', '')}
        valid.append(rec)
        edits_by_pid[para['pid']][sid] = rec
    for d in dropped:
        anomalies.append('ledger record dropped: %s' % json.dumps(d, ensure_ascii=False))

    # ---- rebuild polished text from original + ledger
    out_lines = list(lines)
    for pid, smap in edits_by_pid.items():
        para = para_index[pid]
        raw = lines[para['line'] - 1]
        body = raw.rstrip('\r')
        trail = raw[len(body):]
        pieces, pos = [], 0
        for s in para['sentences']:
            pieces.append(body[pos:s['start']])
            pieces.append(smap[s['sid']]['revised'] if s['sid'] in smap else s['text'])
            pos = s['end']
        pieces.append(body[pos:])
        for i, s in enumerate(reversed(para['sentences'])):
            if s['sid'] in smap and not smap[s['sid']]['revised'].strip():
                idx = 2 * (len(para['sentences']) - 1 - i)
                pieces[idx] = ''  # drop separator before a merged-away sentence
        out_lines[para['line'] - 1] = ''.join(pieces) + trail
    revised_text = '\n'.join(out_lines)
    ext = os.path.splitext(src)[1].lower() or '.md'
    if ext not in ('.md', '.txt', '.tex', '.markdown'):
        ext = '.md'
    revised_name = 'revised' + ext
    write_text(os.path.join(od, revised_name), revised_text)

    # ---- conservation: per record + whole document
    doc_check = cc.check_document(text, revised_text)
    high_unack = [f for rec in valid for f in rec['flags'] if f['severity'] == 'high' and not f['acknowledged']]
    must_fix = [{'sid': f['sid'], 'code': f['code'], 'detail': f['detail']} for f in high_unack]

    # ---- terminology
    terms_path = args.terms or os.path.join(wd, 'terminology.csv')
    term_result = {'table': None, 'rows': 0, 'introduced': [], 'pre_existing_unresolved': [], 'table_conflicts': []}
    if terms_path and os.path.isfile(terms_path):
        rows = ts.load_terms(terms_path)
        term_result['rows'] = len(rows)
        shutil.copyfile(terms_path, os.path.join(od, 'terminology.csv'))
        term_result['table'] = 'terminology.csv'
        # table conflicts
        seen_abbr, seen_long = defaultdict(set), defaultdict(set)
        for row in rows:
            if row['abbr']:
                seen_abbr[row['abbr']].add(row['canonical_en'] or row['canonical_zh'])
            if row['long_en']:
                seen_long[row['long_en'].lower()].add(row['canonical_en'] or row['abbr'])
        for k, v in seen_abbr.items():
            if len(v) > 1:
                term_result['table_conflicts'].append({'abbr': k, 'canonical_forms': sorted(v)})
        for k, v in seen_long.items():
            if len(v) > 1:
                term_result['table_conflicts'].append({'long_en': k, 'canonical_forms': sorted(v)})
        for c in term_result['table_conflicts']:
            human_items.append({'kind': 'term_table_conflict', 'detail': c, 'action': 'human decides the canonical form; variants left unchanged'})
        iss_rev = ts.scan(revised_text, rows, plan['source']['lang'])
        iss_orig = ts.scan(text, rows, plan['source']['lang'])
        key = lambda i: (i['code'], i['term'])  # noqa: E731
        cr, co = Counter(key(i) for i in iss_rev), Counter(key(i) for i in iss_orig)
        for k in sorted(set(cr) | set(co), key=lambda x: (-cr[x], x)):
            if cr[k] > co[k]:
                term_result['introduced'].append({'code': k[0], 'term': k[1], 'count_before': co[k], 'count_after': cr[k],
                                                  'line': next(i['line'] for i in iss_rev if key(i) == k),
                                                  'suggestion': next(i['suggestion'] for i in iss_rev if key(i) == k)})
            elif cr[k] > 0:
                term_result['pre_existing_unresolved'].append({'code': k[0], 'term': k[1], 'count': cr[k]})
    else:
        gaps.append('no terminology table supplied or built; terminology consistency checked only by heuristics')
        _, drift = ts.build_candidates(revised_text, plan['source']['lang'])
        term_result['heuristics'] = drift
    for t in term_result['introduced']:
        if t['code'] in ('variant_used', 'case_mismatch'):
            human_items.append({'kind': 'term_introduced_by_polish', 'detail': t, 'action': 'restore canonical form or add an acknowledged override'})

    # ---- coverage
    notes_path = os.path.join(wd, 'review_notes.json')
    notes = read_json(notes_path) if os.path.isfile(notes_path) else []
    if isinstance(notes, dict):
        notes = notes.get('notes') or notes.get('paragraphs') or []
    reviewed = {n.get('pid'): n for n in notes if isinstance(n, dict) and n.get('pid') and n.get('reviewed', True)}
    wanted = [s.strip() for s in args.sections.split(',') if s.strip()] or plan.get('sections_requested') or []
    coverage = {'sections_requested': wanted, 'paragraphs_total': len(plan['paragraphs']), 'edited': 0,
                'reviewed_unchanged': 0, 'not_reviewed': [], 'out_of_scope': 0}
    para_status = {}
    for p in plan['paragraphs']:
        in_scope = p.get('in_scope', True) if wanted else True
        if not in_scope:
            coverage['out_of_scope'] += 1
            para_status[p['pid']] = 'out_of_scope'
        elif p['pid'] in edits_by_pid:
            coverage['edited'] += 1
            para_status[p['pid']] = 'edited'
        elif p['pid'] in reviewed:
            coverage['reviewed_unchanged'] += 1
            para_status[p['pid']] = 'reviewed_unchanged'
        else:
            coverage['not_reviewed'].append(p['pid'])
            para_status[p['pid']] = 'not_reviewed'
    if wanted and not any(p.get('in_scope') for p in plan['paragraphs']):
        gaps.append('requested sections not found in source: %s' % wanted)

    # ---- status
    status = 'success'
    if not valid and not coverage['reviewed_unchanged']:
        status = 'failed'
        gaps.append('no valid edit records and no review notes: nothing was produced')
    elif high_unack or (coverage['not_reviewed'] and not args.no_require_review):
        status = 'partial'
    elif anomalies or term_result['introduced'] or gaps:
        status = 'partial'
    for f in high_unack:
        human_items.append({'kind': 'unacknowledged_high_risk_edit', 'sid': f['sid'], 'code': f['code'], 'detail': f['detail'],
                            'action': 'restore the original, or add override with evidence'})
    for rec in valid:
        if rec['human_confirm'] and not any(h.get('sid') == rec['sid'] and h['kind'] == 'unacknowledged_high_risk_edit' for h in human_items):
            human_items.append({'kind': 'edit_needs_confirmation', 'sid': rec['sid'], 'detail': rec['override'] or rec['reason'],
                                'flags': [f['code'] for f in rec['flags']]})
    if coverage['not_reviewed']:
        gaps.append('paragraphs not reviewed: %s' % ', '.join(coverage['not_reviewed'][:20]) + (' ...' if len(coverage['not_reviewed']) > 20 else ''))
    if not plan.get('genre') and not args.genre:
        uncertainty.append('target genre not specified; treated as journal-article register')

    # ---- change log files
    for i, rec in enumerate(valid, 1):
        rec['id'] = 'C%03d' % i
    type_counts = Counter(t for rec in valid for t in rec['edit_types'])
    summary = {
        'sentences_total': sum(len(p['sentences']) for p in plan['paragraphs']),
        'sentences_edited': len(valid),
        'paragraphs_edited': coverage['edited'],
        'paragraphs_reviewed_unchanged': coverage['reviewed_unchanged'],
        'paragraphs_not_reviewed': len(coverage['not_reviewed']),
        'edit_type_counts': dict(type_counts),
        'risk_counts': dict(Counter(rec['risk'] for rec in valid)),
        'flag_counts': dict(Counter(f['code'] for rec in valid for f in rec['flags'])),
        'high_unacknowledged': len(high_unack),
        'mean_rewrite_ratio': round(sum(rec['rewrite_ratio'] for rec in valid) / len(valid), 3) if valid else 0.0,
        'max_rewrite_ratio': max([rec['rewrite_ratio'] for rec in valid] or [0.0]),
    }
    write_json(os.path.join(od, 'change_log.json'), [
        {k: v for k, v in rec.items()} for rec in valid])
    md = ['# 修改台账（原文 → 改文 → 类型 → 理由）', '',
          '状态：%s ｜ 修改句数：%d ｜ 高风险未确认：%d' % (status, len(valid), len(high_unack)), '',
          '| # | 句/段 | 位置 | 原文 | 改文 | 修改类型 | 理由 | 风险 | 校验标记 |', '|---|---|---|---|---|---|---|---|---|']
    for rec in valid:
        marks = '; '.join('%s(%s%s)' % (f['code'], f['severity'], ', 已确认' if f['acknowledged'] else '') for f in rec['flags']) or '通过'
        md.append('| %s | %s/%s | %s (L%d) | %s | %s | %s | %s | %s | %s |' % (
            rec['id'], rec['sid'], rec['pid'], md_cell(rec['section']), rec['line'], md_cell(rec['original']), md_cell(rec['revised']),
            md_cell(', '.join(rec['edit_types'])), md_cell(rec['reason']), rec['risk'], md_cell(marks)))
    write_text(os.path.join(od, 'change_log.md'), '\n'.join(md) + '\n')

    ov = ['# 原文—改文逐句对照', '', '> 由修改台账自动生成；每处差异对应一条记录。未列出的句子与原文一致。', '']
    cur_sec = None
    for rec in valid:
        if rec['section'] != cur_sec:
            cur_sec = rec['section']
            ov += ['', '## %s' % cur_sec]
        ov += ['### %s ｜ %s ｜ 第 %d 行 ｜ 风险：%s' % (rec['sid'], ', '.join(rec['edit_types']), rec['line'], rec['risk']),
               '- 原文：%s' % rec['original'], '- 改文：%s' % (rec['revised'] or '（并入上一句）'),
               '- 理由：%s' % rec['reason']]
        if rec['flags']:
            ov.append('- 校验：%s' % '；'.join('%s（%s）%s' % (f['code'], f['severity'], '，依据：' + rec['override'] if f['acknowledged'] and rec['override'] and f['severity'] != 'low' else '') for f in rec['flags']))
        ov.append('')
    write_text(os.path.join(od, 'original_vs_revised.md'), '\n'.join(ov) + '\n')
    write_json(os.path.join(od, 'conservation_check.json'), {'document': doc_check, 'records': [
        {'sid': r['sid'], 'rewrite_ratio': r['rewrite_ratio'], 'flags': r['flags']} for r in valid]})
    write_json(os.path.join(od, 'term_scan.json'), term_result)
    if os.path.isfile(notes_path):
        shutil.copyfile(notes_path, os.path.join(od, 'review_notes.json'))

    # ---- output contract
    contract_fields, contract_raw = {}, None
    contract = plan.get('output_contract')
    if isinstance(contract, dict):
        contract_raw = contract
        contract_fields = {k: None for k in contract.keys()}
    elif isinstance(contract, list):
        contract_raw = contract
        contract_fields = {str(k): None for k in contract}
    elif contract:
        contract_raw = contract
    extra_path = os.path.join(wd, 'extra_fields.json')
    extra = read_json(extra_path) if os.path.isfile(extra_path) else {}
    if not isinstance(extra, dict):
        extra = {}

    result = {
        'case_id': plan.get('case_id'),
        'status': status,
        'skill': 'academic-minimal-polish',
        'input': {'case_id': plan.get('case_id'), 'source_file': os.path.basename(src), 'source_sha256': sha,
                  'encoding': enc, 'lang': plan['source']['lang'], 'input_files_seen': plan.get('input_files', []),
                  'sections_requested': wanted},
        'task': {'genre': args.genre or plan.get('genre') or 'journal (default)', 'source_lang': plan['source']['lang']},
        'main_result': {'revised_text': revised_name, 'format': ext.lstrip('.'), 'sentences_total': summary['sentences_total'],
                        'sentences_edited': len(valid), 'change_log': 'change_log.json', 'side_by_side': 'original_vs_revised.md',
                        'terminology_table': term_result['table']},
        'change_records': [{k: v for k, v in rec.items() if k != 'id'} for rec in valid],
        'summary': summary,
        'coverage': coverage,
        'conservation_check': {'high_unacknowledged': len(high_unack), 'must_fix': must_fix,
                               'document_diffs': {k: v for k, v in doc_check.items() if isinstance(v, dict) and 'missing' in v},
                               'detail_file': 'conservation_check.json'},
        'terminology': term_result,
        'human_confirm_items': human_items,
        'gaps': gaps,
        'anomalies': anomalies,
        'uncertainty': uncertainty,
        'output_contract_fields': contract_fields,
        'output_contract_raw': contract_raw,
        'environment': {'python': sys.version.split()[0], 'stdlib_only': True,
                        'scripts': ['prepare_input.py', 'term_scan.py', 'conservation_check.py', 'build_result.py']},
        'extra': extra,
    }
    # fill contract fields from result / aliases / extra
    aliases = {'revised_text': revised_name, 'polished_text': revised_name, 'revised': revised_name,
               'change_records': valid, 'changes': valid, 'edit_records': valid, 'edits': valid,
               'status': status, 'main_result': result['main_result'], 'human_confirm_items': human_items,
               'gaps': gaps, 'uncertainty': uncertainty, 'sources': [{'file': os.path.basename(src), 'sha256': sha}]}
    for k in list(contract_fields):
        if k in result:
            contract_fields[k] = result[k]
        elif k in extra:
            contract_fields[k] = extra[k]
        elif k in aliases:
            contract_fields[k] = aliases[k]
        else:
            gaps.append('output_contract field "%s" not filled (set it in work/extra_fields.json)' % k)
    write_json(os.path.join(od, 'result.json'), result)

    print(json.dumps({
        'status': status, 'result': os.path.join(od, 'result.json'), 'revised': os.path.join(od, revised_name),
        'summary': summary, 'coverage': {k: (v if not isinstance(v, list) else len(v)) for k, v in coverage.items()},
        'must_fix': must_fix[:30], 'human_confirm_items': len(human_items),
        'term_introduced': term_result['introduced'][:20], 'term_table_conflicts': term_result['table_conflicts'],
        'gaps': gaps, 'anomalies': anomalies[:20], 'uncertainty': uncertainty,
        'unfilled_contract_fields': [k for k, v in contract_fields.items() if v is None],
    }, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
