# -*- coding: utf-8 -*-
"""End-to-end self-check on the bundled EXAMPLES (not official cases).

Runs prepare -> ledger -> build for an English and a Chinese sample and asserts that the
planted problems (dropped hedge, dropped citation, changed negation, claim shift) are caught,
that the rebuilt text equals original + ledger, and that status is honest.

usage: python tests/run_example.py [--keep DIR]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
PY = sys.executable


def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
    if p.returncode != 0:
        raise SystemExit('command failed: %s\n%s\n%s' % (' '.join(cmd), p.stdout, p.stderr))
    return json.loads(p.stdout[p.stdout.index('{'):])


def pipeline(root, lang):
    src = os.path.join(SKILL, 'examples', 'sample_%s.md' % lang)
    inp = os.path.join(root, lang, 'input')
    work = os.path.join(root, lang, 'work')
    out = os.path.join(root, lang, 'output')
    os.makedirs(inp, exist_ok=True), os.makedirs(work, exist_ok=True), os.makedirs(out, exist_ok=True)
    shutil.copyfile(src, os.path.join(inp, 'paper.md'))
    with open(os.path.join(inp, 'case.json'), 'w', encoding='utf-8') as f:
        json.dump({'case_id': 'example-' + lang, 'output_contract': {'revised_text': 'path', 'change_records': 'list', 'status': 'enum'}}, f)
    prep = run([PY, os.path.join(SKILL, 'scripts', 'prepare_input.py'), '--input-dir', inp, '--work-dir', work,
                '--source', os.path.join(inp, 'paper.md'), '--genre', 'journal'])
    os.makedirs(os.path.join(work, 'edits'))
    shutil.copyfile(os.path.join(SKILL, 'examples', 'edits_example_%s.json' % lang), os.path.join(work, 'edits', 'chunk_01.json'))
    shutil.copyfile(os.path.join(SKILL, 'examples', 'review_notes_example.json'), os.path.join(work, 'review_notes.json'))
    shutil.copyfile(os.path.join(SKILL, 'examples', 'terminology.csv'), os.path.join(work, 'terminology.csv'))
    cand = run([PY, os.path.join(SKILL, 'scripts', 'term_scan.py'), '--text', os.path.join(inp, 'paper.md'), '--build',
                '--out', os.path.join(work, 'term_candidates.csv')])
    res = run([PY, os.path.join(SKILL, 'scripts', 'build_result.py'), '--work-dir', work, '--out-dir', out, '--input-dir', inp,
               '--terms', os.path.join(work, 'terminology.csv'), '--genre', 'journal'])
    result = json.load(open(os.path.join(out, 'result.json'), encoding='utf-8'))
    revised = open(os.path.join(out, 'revised.md'), encoding='utf-8').read()
    return prep, cand, res, result, revised


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keep', default='')
    args = ap.parse_args()
    root = args.keep or tempfile.mkdtemp(prefix='polish-example-')
    report = {'workdir': root, 'checks': []}

    def check(name, ok, detail=''):
        report['checks'].append({'check': name, 'ok': bool(ok), 'detail': detail})

    # ---------------- English
    prep, cand, res, result, revised = pipeline(root, 'en')
    codes = {r['sid']: [f['code'] for f in r['flags']] for r in result['change_records']}
    check('en: sentences split', prep['sentences_total'] == 9, str(prep['sentences_total']))
    check('en: dropped hedge caught', 'hedge_removed' in codes.get('S0004', []), str(codes.get('S0004')))
    check('en: dropped citation caught', 'citation_changed' in codes.get('S0007', []), str(codes.get('S0007')))
    check('en: acknowledged claim shift kept out of must_fix', 'claim_weakened' in codes.get('S0003', []) and not any(m['sid'] == 'S0003' for m in res['must_fix']), str(codes.get('S0003')))
    check('en: status partial (2 unacknowledged high flags)', result['status'] == 'partial' and len(res['must_fix']) == 2, '%s / %d' % (result['status'], len(res['must_fix'])))
    check('en: rebuilt text contains revised sentence', 'existing methods consist of heavy backbones' in revised)
    check('en: protected table untouched', '| train | 37,125 | official |' in revised)
    check('en: numbers/units conserved document-wide', all(not v['missing'] and not v['added'] for k, v in result['conservation_check']['document_diffs'].items() if k in ('numbers', 'units')), json.dumps({k: result['conservation_check']['document_diffs'][k] for k in ('numbers', 'units')}, ensure_ascii=False))
    check('en: term scan flags lidar variant (pre-existing)', any(t['term'] == 'lidar' for t in result['terminology']['pre_existing_unresolved']), json.dumps(result['terminology']['pre_existing_unresolved'], ensure_ascii=False))
    check('en: term candidate extraction ran', cand.get('mode') == 'build' and cand.get('candidates', 0) >= 0, json.dumps(cand, ensure_ascii=False)[:200])
    check('en: output contract fields mapped', result['output_contract_fields']['revised_text'] == 'revised.md' and isinstance(result['output_contract_fields']['change_records'], list), json.dumps({k: type(v).__name__ for k, v in result['output_contract_fields'].items()}))

    # ---------------- Chinese
    prep, cand, res, result, revised = pipeline(root, 'zh')
    codes = {r['sid']: [f['code'] for f in r['flags']] for r in result['change_records']}
    check('zh: sentences split', prep['sentences_total'] == 6, str(prep['sentences_total']))
    check('zh: negation scope change caught', 'negation_changed' in codes.get('S0003', []), str(codes.get('S0003')))
    check('zh: claim shift caught', 'claim_weakened' in codes.get('S0002', []), str(codes.get('S0002')))
    check('zh: acknowledged flags -> success', result['status'] == 'success', result['status'])
    check('zh: rebuilt text', '实验结果表明' in revised and '如图 2 所示' in revised)
    check('zh: refs conserved', not result['conservation_check']['document_diffs']['references']['missing'])

    # ---------------- negative ledger (tampered original must be rejected)
    work = os.path.join(root, 'en', 'work')
    with open(os.path.join(work, 'edits', 'chunk_02.json'), 'w', encoding='utf-8') as f:
        json.dump([{'sid': 'S0006', 'original': 'Monocular depth estimation is', 'revised': 'x', 'edit_types': ['grammar'], 'reason': 'tampered'}], f)
    res2 = run([PY, os.path.join(SKILL, 'scripts', 'build_result.py'), '--work-dir', work, '--out-dir', os.path.join(root, 'en', 'output2')])
    check('ledger: original_mismatch record dropped', any('original_mismatch' in a for a in res2['anomalies']), str([a for a in res2['anomalies'] if 'dropped' in a]))

    report['all_ok'] = all(c['ok'] for c in report['checks'])
    print(json.dumps(report, ensure_ascii=False, indent=1))
    sys.exit(0 if report['all_ok'] else 1)


if __name__ == '__main__':
    main()
