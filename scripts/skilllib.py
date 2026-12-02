# -*- coding: utf-8 -*-
"""Shared helpers for academic-minimal-polish (stdlib only, Python 3.8+)."""
import hashlib
import json
import os
import re
from collections import Counter

CJK_RE = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff]')

MATH_RE = re.compile(
    r'(\$[^$\n]+?\$|\\\(.*?\\\)|\\\[.*?\\\]|\\begin\{(equation|align|gather|multline)\*?\}.*?\\end\{\2\*?\})',
    re.S)


# ---------------------------------------------------------------- io helpers
def read_text(path):
    raw = open(path, 'rb').read()
    for enc in ('utf-8-sig', 'utf-8', 'gb18030', 'utf-16'):
        try:
            return raw.decode(enc), enc
        except (UnicodeDecodeError, UnicodeError):
            continue
    return raw.decode('utf-8', errors='replace'), 'utf-8(replace)'


def write_text(path, text):
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def write_json(path, obj):
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=2))


def read_json(path):
    with open(path, 'r', encoding='utf-8-sig') as f:
        return json.load(f)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 16), b''):
            h.update(chunk)
    return h.hexdigest()


def norm_ws(s):
    return re.sub(r'\s+', ' ', s).strip()


def detect_lang(text):
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 'en'
    cjk = sum(1 for c in letters if CJK_RE.match(c))
    return 'zh' if cjk / len(letters) > 0.15 else 'en'


# ---------------------------------------------------------------- line types
def is_protected_line(line):
    """Protected lines are kept verbatim: headings, tables, math blocks, code, TeX commands."""
    s = line.strip()
    if not s:
        return True
    if s.startswith(('#', '```', '|', '%', '<', '![')):
        return True
    if s.startswith('\\') and not s.startswith('\\('):
        return True
    if s.startswith('---') or s.startswith('==='):
        return True
    if re.match(r'^:\s*(image|video|audio|width|height|alt)\s*:', s):  # pandoc fig attribute
        return True
    return False


def heading_of(line):
    m = re.match(r'^(#{1,6})\s+(.*?)\s*#*\s*$', line.strip())
    if m:
        return m.group(2), len(m.group(1))
    m = re.match(r'^\\(section|subsection|subsubsection)\*?\{(.*)\}\s*$', line.strip())
    if m:
        return m.group(2), {'section': 1, 'subsection': 2, 'subsubsection': 3}[m.group(1)]
    return None, 0


# ---------------------------------------------------------------- sentences
ABBREV = set("""e.g i.e et al etc vs cf fig figs eq eqs ref refs tab sec secs dr pro no nos
approx ca mr ms jr sr st inc ltd co ph.d phd i.i.d w.r.t resp est min max avg al fig no
ibid idem cf s.t n.b w.r.t""".split())

EN_BOUNDARY = re.compile(r'[.!?](?P<close>["\')\]]*)(?P<ws>\s+)(?=["\'(\[A-Z0-9])')
ZH_CLOSE = '”’」』）)》'


def _probe(text):
    """Replace math spans with same-length filler so boundaries are not found inside math."""
    out = list(text)
    for m in MATH_RE.finditer(text):
        for i in range(m.start(), m.end()):
            if text[i] != '\n':
                out[i] = 'x'
    return ''.join(out)


def _is_abbrev_before(text, j):
    """True if the '.' at text[j] belongs to an abbreviation / decimal / initial."""
    k = j - 1
    while k >= 0 and (text[k].isalnum() or text[k] in '.-'):
        k -= 1
    token = text[k + 1:j]
    low = token.lower()
    if low in ABBREV:
        return True
    if re.fullmatch(r'[A-Z]', token):          # initial like "J."
        return True
    if j + 1 < len(text) and text[j + 1].isdigit():   # decimal 3.5
        return True
    if re.fullmatch(r'v\d+(\.\d+)*|\d+(\.\d+)+', token):  # version v2 / 2.0 / v1.2
        return True
    return False


def split_sentences(text, lang=None):
    """Return list of (start, end) spans; sentence text = text[start:end].rstrip()."""
    if lang is None:
        lang = detect_lang(text)
    n = len(text)
    spans = []
    i = 0
    probe = _probe(text)
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if i >= n:
            break
        start = i
        j = start
        end = None
        while j < n:
            c = probe[j]
            if c in '。！？；':
                k = j + 1
                while k < n and text[k] in ZH_CLOSE:
                    k += 1
                end = k
                break
            if c in '.!?':
                k = j + 1
                while k < n and text[k] in '"\')]}':
                    k += 1
                if k < n and text[k] == '\n':
                    end = k
                    break
                if k < n and text[k].isspace():
                    m2 = k
                    while m2 < n and text[m2].isspace():
                        m2 += 1
                    nxt = text[m2] if m2 < n else ''
                    if c == '.' and _is_abbrev_before(text, j):
                        j = k
                        continue
                    if lang == 'en' and nxt and not (nxt.isupper() or nxt.isdigit() or nxt in '"\'(['):
                        j = k
                        continue
                    if lang == 'zh' and nxt and not (nxt.isupper() or nxt.isdigit() or nxt in '"\'([‘“'):
                        j = k
                        continue
                    end = k
                    break
                j = k
                continue
            j += 1
        if end is None:
            end = n
        seg_end = end
        while seg_end > start and text[seg_end - 1].isspace():
            seg_end -= 1
        spans.append((start, seg_end))
        i = end
    # secondary split of very long sentences at ';' / '；' so each unit is a reviewable clause
    out = []
    limit = 220 if lang == 'zh' else 420
    for s, e in spans:
        if e - s <= limit:
            out.append((s, e))
            continue
        pos = s
        for m in re.finditer(r'[;；]', text[s:e]):
            cut = s + m.end()
            if cut - pos >= limit * 0.5:
                out.append((pos, cut))
                pos = cut
        if pos < e:
            out.append((pos, e))
    return [(s, e) for s, e in out if norm_ws(text[s:e])]


# ---------------------------------------------------------------- records
def load_records(work_dir):
    """Load edit records from work/edits/*.json (list) or work/edits.json. Return (records, errors)."""
    recs, errors = [], []
    candidates = []
    ed_dir = os.path.join(work_dir, 'edits')
    if os.path.isdir(ed_dir):
        for name in sorted(os.listdir(ed_dir)):
            if name.lower().endswith('.json'):
                candidates.append(os.path.join(ed_dir, name))
    single = os.path.join(work_dir, 'edits.json')
    if os.path.isfile(single):
        candidates.append(single)
    seen = {}
    for p in candidates:
        try:
            data = read_json(p)
        except Exception as ex:  # noqa
            errors.append({'file': p, 'error': 'unreadable_json: %s' % ex})
            continue
        if isinstance(data, dict):
            data = data.get('edits') or data.get('records') or []
        if not isinstance(data, list):
            errors.append({'file': p, 'error': 'record_file_not_list'})
            continue
        for r in data:
            if not isinstance(r, dict) or not r.get('sid'):
                errors.append({'file': p, 'error': 'record_without_sid', 'record': str(r)[:120]})
                continue
            r = dict(r)
            r['_file'] = os.path.relpath(p, work_dir).replace('\\', '/')
            if r['sid'] in seen:
                errors.append({'file': r['_file'], 'sid': r['sid'], 'error': 'duplicate_sid_first_wins'})
                continue
            seen[r['sid']] = True
            recs.append(r)
    return recs, errors
