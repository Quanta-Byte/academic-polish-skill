# -*- coding: utf-8 -*-
"""Terminology governance: table-driven consistency sweep + candidate term extraction.

Term table (UTF-8 CSV) columns:
  concept,canonical_zh,canonical_en,variants_zh,variants_en,abbr,long_en,note
  - variants are separated by '|'
  - abbr: canonical abbreviation (optional); long_en: English long form that must appear at first use

usage:
  term_scan.py --text revised.md --terms terminology.csv --out term_scan.json [--lang zh|en|auto]
  term_scan.py --text original.md --build --out candidates.csv      # extract candidate terms / drift
"""
import argparse
import csv
import io
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from skilllib import read_text, write_json, write_text, detect_lang  # noqa: E402

COLUMNS = ['concept', 'canonical_zh', 'canonical_en', 'variants_zh', 'variants_en', 'abbr', 'long_en', 'note']


def load_terms(path):
    text, _ = read_text(path)
    rows = []
    reader = csv.DictReader(io.StringIO(text))
    keys = {k.strip().lower(): k for k in (reader.fieldnames or [])}
    for r in reader:
        get = lambda col: (r.get(keys.get(col, ''), '') or '').strip()  # noqa: E731
        row = {c: get(c) for c in COLUMNS}
        if not any(row[c] for c in COLUMNS):
            continue
        row['variants_zh'] = [v.strip() for v in re.split(r'[|｜]', row['variants_zh']) if v.strip()]
        row['variants_en'] = [v.strip() for v in re.split(r'[|｜]', row['variants_en']) if v.strip()]
        rows.append(row)
    return rows


def _line_of(text, off):
    return text.count('\n', 0, off) + 1


def _snippet(text, off, end, width=40):
    s = max(0, off - width)
    e = min(len(text), end + width)
    return re.sub(r'\s+', ' ', text[s:e]).strip()


def _find(text, needle, whole_word=True, flags=0):
    out = []
    if not needle:
        return out
    pat = re.escape(needle)
    if whole_word and re.match(r'[A-Za-z0-9]', needle[0]) and re.match(r'[A-Za-z0-9]', needle[-1]):
        pat = r'(?<![A-Za-z0-9])' + pat + r'(?![A-Za-z0-9])'
    for m in re.finditer(pat, text, flags):
        out.append((m.start(), m.end(), m.group(0)))
    return out


def scan(text, rows, lang):
    issues = []
    for row in rows:
        canon_zh, canon_en, abbr = row['canonical_zh'], row['canonical_en'], row['abbr']
        for v in row['variants_zh']:
            for s, e, g in _find(text, v, whole_word=False):
                issues.append(dict(code='variant_used', severity='medium', term=v, line=_line_of(text, s),
                                   snippet=_snippet(text, s, e), suggestion=canon_zh or canon_en or '(set canonical)'))
        def _is_canonical(g, canon, s):
            if g == canon:
                return True
            return bool(canon.islower() and g == canon.capitalize() and (s == 0 or text[s - 1] in '.!?\n'))

        for v in row['variants_en']:
            for s, e, g in _find(text, v, flags=re.I if canon_en and canon_en.islower() else 0):
                if canon_en and _is_canonical(g, canon_en, s):
                    continue
                issues.append(dict(code='variant_used', severity='medium', term=g, line=_line_of(text, s),
                                   snippet=_snippet(text, s, e), suggestion=canon_en or canon_zh))
        if canon_en:
            for s, e, g in _find(text, canon_en, flags=re.I):
                if _is_canonical(g, canon_en, s):
                    continue
                issues.append(dict(code='case_mismatch', severity='medium', term=g, line=_line_of(text, s),
                                   snippet=_snippet(text, s, e), suggestion=canon_en))
        # abbreviation first-use discipline
        if abbr:
            occ = _find(text, abbr)
            if occ:
                defs = []
                if row['long_en']:
                    defs += [(s, e) for s, e, _ in _find(text, row['long_en'], whole_word=False)
                             if re.match(r'\s*[（(]\s*' + re.escape(abbr) + r'\s*[)）]', text[e:e + len(abbr) + 4])]
                if canon_zh:
                    defs += [(s, e) for s, e, _ in _find(text, canon_zh, whole_word=False)
                             if re.match(r'\s*[（(]\s*' + re.escape(abbr) + r'\s*[)）]', text[e:e + len(abbr) + 4])]
                first = occ[0][0]
                if not any(d[0] <= first for d in defs):
                    issues.append(dict(code='abbr_undefined_at_first_use', severity='medium', term=abbr,
                                       line=_line_of(text, first), snippet=_snippet(text, occ[0][0], occ[0][1]),
                                       suggestion='write %s (%s) at first use' % (row['long_en'] or canon_zh or '<long form>', abbr)))
                if len(defs) > 1:
                    issues.append(dict(code='abbr_redefined', severity='low', term=abbr, line=_line_of(text, defs[1][0]),
                                       snippet=_snippet(text, defs[1][0], defs[1][1]), suggestion='define once'))
                if len(occ) >= 3:
                    long_form = row['long_en'] or ''
                    late = [s for s, e, _ in _find(text, long_form, whole_word=False) if s > first and (s, e) not in defs] if long_form else []
                    if late:
                        issues.append(dict(code='long_form_after_definition', severity='low', term=long_form,
                                           line=_line_of(text, late[0]), snippet=_snippet(text, late[0], late[0] + len(long_form)),
                                           suggestion='use %s after definition (unless at a new chapter start)' % abbr))
    return issues


def build_candidates(text, lang):
    cands, drift = [], []
    for m in re.finditer(r'([A-Z][A-Za-z\-]+(?:[ \-][A-Za-z\-]+){0,6}?)\s*[（(]\s*([A-Z][A-Z0-9\-]{1,12})\s*[)）]', text):
        cands.append({'long_en': m.group(1).strip(), 'abbr': m.group(2), 'line': _line_of(text, m.start())})
    acr = Counter(re.findall(r'(?<![A-Za-z0-9])([A-Z][A-Z0-9]{1,9})(?![A-Za-z0-9])', text))
    defined = {c['abbr'] for c in cands}
    for a, n in sorted(acr.items(), key=lambda x: -x[1]):
        if n >= 2 and a not in defined and len(a) >= 2 and not a.isdigit():
            drift.append(dict(code='undefined_acronym', severity='medium', term=a, count=n, line=_line_of(text, text.find(a)),
                              snippet='', suggestion='define at first use or add to terminology table'))
    # hyphen drift: "real-time" vs "real time"
    pairs = defaultdict(Counter)
    for m in re.finditer(r'(?<![A-Za-z])([a-z]+)-([a-z]+)(?![A-Za-z])', text):
        a, b = m.group(1), m.group(2)
        plain = re.findall(r'(?<![A-Za-z])%s %s(?![A-Za-z])' % (a, b), text, flags=re.I)
        if plain:
            drift.append(dict(code='hyphen_inconsistent', severity='medium', term='%s-%s / %s %s' % (a, b, a, b), count=len(plain) + 1,
                              line=_line_of(text, m.start()), snippet=_snippet(text, m.start(), m.end()), suggestion='pick one form in the term table'))
    # case drift beyond first letter: LiDAR / Lidar / lidar
    forms = defaultdict(Counter)
    for m in re.finditer(r'(?<![A-Za-z])([A-Za-z][a-z]*[A-Z][A-Za-z]*|[a-z]+)(?![A-Za-z])', text):
        w = m.group(1)
        if len(w) >= 4:
            forms[w.lower()][w] += 1
    for low, c in forms.items():
        distinct = set(c)
        if len(distinct) >= 2 and any(re.search(r'[A-Z]', w[1:]) for w in distinct):
            drift.append(dict(code='case_inconsistent', severity='medium', term=' / '.join('%s(%d)' % (w, n) for w, n in c.items()),
                              count=sum(c.values()), line=_line_of(text, text.find(sorted(distinct)[0])), snippet='', suggestion='fix one capitalisation in the term table'))
    return cands, drift


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--text', required=True)
    ap.add_argument('--terms', default='')
    ap.add_argument('--out', default='')
    ap.add_argument('--build', action='store_true')
    ap.add_argument('--lang', default='auto')
    args = ap.parse_args()
    text, _ = read_text(args.text)
    lang = detect_lang(text) if args.lang == 'auto' else args.lang
    if args.build:
        cands, drift = build_candidates(text, lang)
        if args.out and args.out.lower().endswith('.csv'):
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(['concept', 'canonical_zh', 'canonical_en', 'variants_zh', 'variants_en', 'abbr', 'long_en', 'note', 'line'])
            seen = set()
            for c in cands:
                if c['abbr'] in seen:
                    continue
                seen.add(c['abbr'])
                w.writerow(['', '', c['abbr'], '', '', c['abbr'], c['long_en'], 'candidate: confirm canonical form', c['line']])
            write_text(args.out, buf.getvalue())
        result = {'mode': 'build', 'lang': lang, 'candidates': cands, 'drift': drift}
        write_json((args.out or 'term_candidates.json') if not args.out.lower().endswith('.csv') else os.path.splitext(args.out)[0] + '.json', result)
        print(json.dumps({'mode': 'build', 'candidates': len(cands), 'drift': drift}, ensure_ascii=False, indent=1))
        return
    if not args.terms:
        print(json.dumps({'error': '--terms CSV required (or use --build)'}, ensure_ascii=False))
        sys.exit(2)
    rows = load_terms(args.terms)
    issues = scan(text, rows, lang)
    cands, drift = build_candidates(text, lang)
    for d in drift:
        d['code'] = 'drift_' + d['code']
        d['severity'] = 'low'
    result = {'mode': 'scan', 'lang': lang, 'terms': len(rows), 'issues': issues, 'heuristics': drift,
              'stats': {'variant_used': sum(1 for i in issues if i['code'] == 'variant_used'),
                        'case_mismatch': sum(1 for i in issues if i['code'] == 'case_mismatch'),
                        'abbr_issues': sum(1 for i in issues if i['code'].startswith('abbr') or i['code'] == 'long_form_after_definition')}}
    if args.out:
        write_json(args.out, result)
    print(json.dumps(result['stats'], ensure_ascii=False))


if __name__ == '__main__':
    main()
