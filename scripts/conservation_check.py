# -*- coding: utf-8 -*-
"""Conservation guard: did the polish change anything the author did not ask to change?

Checks each edit record (original vs revised) and the whole document for:
  numbers, number+unit pairs, citations, figure/table/equation references, math,
  hedges / approximators / claim verbs (strength), boosters, negation, causal connectives,
  quantifiers, correlation wording, and how extensive the rewrite is.

usage:
  conservation_check.py --original orig.md --revised revised.md [--records work/edits.json] --out check.json
"""
import argparse
import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from skilllib import MATH_RE, read_text, write_json, norm_ws, load_records  # noqa: E402

# ------------------------------------------------------------------ patterns
CITE_RE = re.compile(
    r'\[\s*\d+(?:\s*[,，\-–]\s*\d+)*\s*\]'
    r'|\\cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{[^}]*\}'
    r'|\(\s*[A-Z][A-Za-z\'\-]+(?:\s+(?:et\s+al\.?|and|&)\s*[A-Z]?[A-Za-z\'\-]*)?,?\s*\d{4}[a-z]?(?:\s*[;,]\s*[^()]{0,60}?)?\s*\)'
    r'|[A-Z][a-z]+(?:\s+et\s+al\.?)?\s*\(\s*\d{4}[a-z]?\s*\)'
    r'|（\s*[A-Z][^（）]{0,60}?\d{4}[a-z]?\s*）')

NUM_RE = re.compile(r'(?<![\w.])\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?')

UNIT_EN = ('mm|cm|km|μm|µm|nm|dm|kg|mg|mL|ml|ms|Hz|kHz|MHz|GHz|THz|dB|dBA|mV|kV|mA|kJ|kW|MW|kPa|MPa|GPa|mT|'
           'px|fps|FPS|bits|KB|MB|GB|TB|frames?|pixels?|°C|°F|×|\\\\%|%|m|g|t|L|l|s|min|h|d|V|A|K|J|W|N|T|G|B|x|M')
UNIT_ZH = ('毫米|厘米|分米|千米|公里|米|千克|公斤|克|吨|毫秒|微秒|纳秒|秒|分钟|小时|天|赫兹|像素|帧|倍|层|次|'
           '摄氏度|度|焦|瓦|千瓦|兆瓦|牛顿|帕|千帕|兆帕|吉帕|特斯拉|毫特斯拉|维')
UNIT_RE = re.compile(
    r'(?P<n1>\d+(?:,\d{3})*(?:\.\d+)?)\s?(?P<u1>' + UNIT_EN + r')(?![A-Za-z0-9])'
    r'|(?P<n2>\d+(?:,\d{3})*(?:\.\d+)?)\s?(?P<u2>' + UNIT_ZH + r')')

REF_LABEL = {'fig': 'fig', 'figs': 'fig', 'figure': 'fig', 'figures': 'fig', '图': 'fig',
             'table': 'table', 'tab': 'table', 'tables': 'table', '表': 'table',
             'eq': 'eq', 'eqn': 'eq', 'eqs': 'eq', 'equation': 'eq', 'equations': 'eq', '式': 'eq', '公式': 'eq',
             'section': 'sec', 'sec': 'sec', 'sections': 'sec', '节': 'sec', '章节': 'sec',
             'appendix': 'app', 'app': 'app', '附录': 'app',
             'algorithm': 'alg', 'alg': 'alg', '算法': 'alg', 'supplementary': 'sup'}
REF_RE = re.compile(
    r'(?i)(?P<label>fig\.?|figs\.?|figures?|tables?|tab\.?|eq\.?|eqn\.?|eqs\.?|equations?|sections?|sec\.?|appendix|app\.?|'
    r'algorithms?|alg\.?|图|表|式|公式|节|章节|附录|算法)\s*\.?\s*(?P<num>S?\d+[A-Za-z]?(?:\s*[-–,，至到和与]\s*S?\d+[A-Za-z]?)*)'
    r'|\\(?:ref|eqref|autoref|cref|Cref)\{[^}]*\}')


def _mask(text, pattern):
    return pattern.sub(lambda m: ' ' * len(m.group(0)), text)


def _norm_num(s):
    s = s.replace(',', '')
    s = re.sub(r'^0+(?=\d)', '', s)
    return s


def numbers(text):
    t = _mask(_mask(text, CITE_RE), MATH_RE)
    return Counter(_norm_num(m.group()) for m in NUM_RE.finditer(t))


def _unit_key(n, u):
    n = _norm_num(n)
    u = u.replace('\\%', '%')
    if u.isascii():
        single_upper = len(u) == 1 and u.isupper()
        return '%s %s' % (n, u if single_upper else u.lower())
    return '%s %s' % (n, u)


def units(text):
    t = _mask(_mask(text, CITE_RE), MATH_RE)
    c = Counter()
    for m in UNIT_RE.finditer(t):
        if m.group('u1'):
            c[_unit_key(m.group('n1'), m.group('u1'))] += 1
        else:
            c[_unit_key(m.group('n2'), m.group('u2'))] += 1
    return c


def citations(text):
    c = Counter()
    for m in CITE_RE.finditer(text):
        c[re.sub(r'\s+', '', m.group(0)).lower()] += 1
    return c


def _ref_family(label):
    lab = label.lower().rstrip('.')
    return REF_LABEL.get(lab, lab)


def _ref_num(num):
    num = re.sub(r'\s+', '', num)
    num = re.sub(r'[–—至到和与]', '-', num)
    num = num.replace('，', ',')
    return num


def refs(text):
    """Return (Counter[(family, numbers)], Counter[raw normalized string])."""
    fam, raw = Counter(), Counter()
    for m in REF_RE.finditer(text):
        g = m.group(0)
        if g.startswith('\\'):
            key = re.sub(r'\s+', '', g)
            fam[('latex', key)] += 1
            raw[key] += 1
            continue
        f = _ref_family(m.group('label'))
        n = _ref_num(m.group('num'))
        fam[(f, n)] += 1
        raw[(f, re.sub(r'\s+', '', g).lower().rstrip('.'))] += 1
    return fam, raw


def math(text):
    return Counter(norm_ws(m.group(0)) for m in MATH_RE.finditer(text))


# ------------------------------------------------------------------ lexicons
def _en(*stems):
    return r'(?<![A-Za-z])(?:' + '|'.join(stems) + r')(?![A-Za-z])'


LEX = {
    'hedge_weak': {
        'en': re.compile(_en(r'may', r'might', r'could', r'can', r'possibly', r'potentially', r'perhaps',
                             r'appear(?:s|ed|ing)?', r'seem(?:s|ed|ing)?', r'suggest(?:s|ed|ing)?',
                             r'impl(?:y|ies|ied|ying)', r'hint(?:s|ed|ing)?', r'like(?:ly|lihood)',
                             r'unlike(?:ly|lihood)', r'probabl(?:y|e)', r'presumabl(?:y|e)', r'partial(?:ly)?',
                             r'partly', r'somewhat', r'to some extent', r'in some cases', r'tend(?:s|ed|ing)?',
                             r'generally', r'typica(?:lly)?', r'usually', r'often', r'occasionally', r'rarely',
                             r'speculat(?:e|es|ed|ing)', r'hypothesi[sz](?:e|es|ed|ing)', r'we believe',
                             r'arguably', r'not fully', r'not entirely', r'it is possible'), re.I),
        'zh': re.compile(r'可能|或许|也许|有望|似乎|初步|提示|暗示|倾向于|往往|通常|一般|有时|偶尔|在一定程度上|部分地|不完全|未能完全|有助于'),
    },
    'approx': {
        'en': re.compile(_en(r'about', r'around', r'roughly', r'approx(?:imately|\.?)', r'nearly', r'close to',
                             r'on the order of', r'circa', r'ca\.'), re.I),
        'zh': re.compile(r'约(?=\d)|大约|约为|左右|上下'),
    },
    'claim_medium': {
        'en': re.compile(_en(r'show(?:s|ed|ing)?', r'indicat(?:e|es|ed|ing)', r'reveal(?:s|ed|ing)?',
                             r'report(?:s|ed|ing)?', r'observ(?:e|es|ed|ing)', r'found', r'find(?:s|ing)?',
                             r'achiev(?:e|es|ed|ing)', r'validat(?:e|es|ed|ing)'), re.I),
        'zh': re.compile(r'表明|显示|说明|发现|观察到|报告了'),
    },
    'claim_strong': {
        'en': re.compile(_en(r'prove(?:s|d|n)?', r'proven', r'confirm(?:s|ed|ing)?', r'verif(?:y|ies|ied|ying)',
                             r'establish(?:es|ed|ing)?', r'demonstrat(?:e|es|ed|ing)'), re.I),
        'zh': re.compile(r'证明|证实|确证'),
    },
    'booster': {
        'en': re.compile(_en(r'significant(?:ly)?', r'dramatical(?:ly)?', r'greatly', r'highly', r'strongly',
                             r'extremely', r'completely', r'entirely', r'fully', r'totally', r'always', r'never',
                             r'obviously', r'clearly', r'undoubtedly', r'substantial(?:ly)?', r'considerably',
                             r'remarkabl(?:y|e)', r'vastly', r'hugely', r'immensely', r'very', r'essential(?:ly)?',
                             r'definitely'), re.I),
        'zh': re.compile(r'显著|大大|大幅|极大|极大地|高度|完全|彻底|始终|从不|所有|全部|均|显然|无疑|非常|极其|相当|很大程度上'),
    },
    'negation': {
        'en': re.compile(_en(r'not', r'no', r'non', r'cannot', r'never', r'without', r'neither', r'nor',
                             r'unable', r'fail(?:s|ed)? to', r'lack(?:s|ing)?', r'none') + r'|\b(?:un|non)[a-z]{3,}\b', re.I),
        'zh': re.compile(r'不(?!同|仅|但|断|少|锈钢)|未(?!来)|无(?!论)|非(?!常|线性|对称|金属|接触|参数|平稳|刚性|破坏|零|饱和|均匀|光滑|极|凸|负|正|平衡|绝热|弹性|粘|Newton)|没有|无法|不能|并非'),
    },
    'causal': {
        'en': re.compile(_en(r'because', r'therefore', r'thus', r'hence', r'consequent(?:ly)?', r'as a result',
                             r'lead(?:s)? to', r'led to', r'cause(?:s|d|ing)?', r'due to', r'result(?:s|ed)? in',
                             r'attribut(?:e|es|ed|ing) to', r'so that', r'thereby'), re.I),
        'zh': re.compile(r'因为|由于|因此|因而|故|导致|造成|引起|归因于|所以|从而'),
    },
    'correlation': {
        'en': re.compile(_en(r'correlat(?:e|es|ed|ing|ion)', r'associat(?:e|es|ed|ing|ion)', r'relat(?:e|es|ed|ing) to',
                             r'relationship'), re.I),
        'zh': re.compile(r'相关|关联'),
    },
    'quantifier': {
        'en': re.compile(_en(r'all', r'every', r'each', r'most', r'many', r'some', r'few', r'several',
                             r'majority', r'minority', r'both', r'half'), re.I),
        'zh': re.compile(r'所有|每个|各自|各种|大多数|多数|部分|少数|全部|一半|两者'),
    },
}

CODE_OF = {
    'number': ('number_changed', 'high'), 'unit': ('unit_changed', 'high'),
    'citation': ('citation_changed', 'high'), 'ref_fam': ('reference_changed', 'high'),
    'ref_raw': ('reference_form_changed', 'low'), 'math': ('math_changed', 'high'),
    'hedge_weak': ('hedge_changed', 'high'), 'approx': ('approximator_changed', 'medium'),
    'claim_strong': ('claim_strength_changed', 'high'), 'claim_medium': ('claim_strength_changed', 'high'),
    'booster': ('booster_changed', 'medium'), 'negation': ('negation_changed', 'high'),
    'causal': ('causality_changed', 'medium'), 'correlation': ('correlation_wording_changed', 'low'),
    'quantifier': ('quantifier_changed', 'medium'),
}


def lex_counts(text):
    out = {}
    for name, d in LEX.items():
        out[name] = (len(d['en'].findall(text)), len(d['zh'].findall(text)))
    return out


def _levenshtein(a, b, cap=1200):
    a, b = a[:cap], b[:cap]
    if not a:
        return len(b)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def rewrite_ratio(original, revised):
    a, b = norm_ws(original), norm_ws(revised)
    if not b:
        return 1.0
    return _levenshtein(a, b) / max(len(a), len(b))


def check_pair(original, revised, sid=None):
    """Return list of flag dicts for one edit record."""
    flags = []
    o, r = original or '', revised or ''

    on, rn = numbers(o), numbers(r)
    miss, add = list((on - rn).elements()), list((rn - on).elements())
    if miss or add:
        flags.append(dict(code='number_changed', severity='high', detail='missing=%s added=%s' % (miss[:8], add[:8])))

    ou, ru = units(o), units(r)
    miss, add = list((ou - ru).elements()), list((ru - ou).elements())
    if miss or add:
        flags.append(dict(code='unit_changed', severity='high', detail='missing=%s added=%s' % (miss[:8], add[:8])))

    oc, rc = citations(o), citations(r)
    miss, add = list((oc - rc).elements()), list((rc - oc).elements())
    if miss or add:
        flags.append(dict(code='citation_changed', severity='high', detail='missing=%s added=%s' % (miss[:8], add[:8])))

    ofam, oraw = refs(o)
    rfam, rraw = refs(r)
    miss, add = list((ofam - rfam).elements()), list((rfam - ofam).elements())
    if miss or add:
        flags.append(dict(code='reference_changed', severity='high', detail='missing=%s added=%s' % (miss[:8], add[:8])))
    miss, add = list((oraw - rraw).elements()), list((rraw - oraw).elements())
    if miss or add:
        flags.append(dict(code='reference_form_changed', severity='low', detail='before=%s after=%s' % (miss[:6], add[:6])))

    om, rm = math(o), math(r)
    miss, add = list((om - rm).elements()), list((rm - om).elements())
    if miss or add:
        flags.append(dict(code='math_changed', severity='high', detail='missing=%s added=%s' % (miss[:4], add[:4])))

    lo, lr = lex_counts(o), lex_counts(r)

    def tot(d, k):
        return d[k][0] + d[k][1]

    dw = tot(lr, 'hedge_weak') - tot(lo, 'hedge_weak')
    if dw < 0:
        flags.append(dict(code='hedge_removed', severity='high', detail='weak hedge / modal count %d -> %d' % (tot(lo, 'hedge_weak'), tot(lr, 'hedge_weak'))))
    elif dw > 0:
        flags.append(dict(code='hedge_added', severity='medium', detail='weak hedge / modal count %d -> %d' % (tot(lo, 'hedge_weak'), tot(lr, 'hedge_weak'))))
    da = tot(lr, 'approx') - tot(lo, 'approx')
    if da != 0:
        flags.append(dict(code='approximator_changed', severity='medium', detail='approximator count %d -> %d' % (tot(lo, 'approx'), tot(lr, 'approx'))))
    ds, dm = tot(lr, 'claim_strong') - tot(lo, 'claim_strong'), tot(lr, 'claim_medium') - tot(lo, 'claim_medium')
    if ds > 0 and dm <= 0:
        flags.append(dict(code='claim_strengthened', severity='high', detail='strong claim verbs %d -> %d' % (tot(lo, 'claim_strong'), tot(lr, 'claim_strong'))))
    elif ds < 0 or (dm < 0 and dw > 0):
        flags.append(dict(code='claim_weakened', severity='high', detail='strong %d -> %d, medium %d -> %d' % (
            tot(lo, 'claim_strong'), tot(lr, 'claim_strong'), tot(lo, 'claim_medium'), tot(lr, 'claim_medium'))))
    db = tot(lr, 'booster') - tot(lo, 'booster')
    if db > 0:
        flags.append(dict(code='booster_added', severity='medium', detail='boosters %d -> %d (check if "significantly" is statistical)' % (tot(lo, 'booster'), tot(lr, 'booster'))))
    elif db < 0:
        flags.append(dict(code='booster_removed', severity='low', detail='boosters %d -> %d' % (tot(lo, 'booster'), tot(lr, 'booster'))))
    dn = tot(lr, 'negation') - tot(lo, 'negation')
    if dn != 0:
        flags.append(dict(code='negation_changed', severity='high', detail='negation markers %d -> %d' % (tot(lo, 'negation'), tot(lr, 'negation'))))
    dc = tot(lr, 'causal') - tot(lo, 'causal')
    if dc > 0:
        flags.append(dict(code='causality_added', severity='medium', detail='causal connectives %d -> %d' % (tot(lo, 'causal'), tot(lr, 'causal'))))
    elif dc < 0:
        flags.append(dict(code='causality_removed', severity='low', detail='causal connectives %d -> %d' % (tot(lo, 'causal'), tot(lr, 'causal'))))
    dq = tot(lr, 'quantifier') - tot(lo, 'quantifier')
    qo = Counter(m.group(0).lower() for m in LEX['quantifier']['en'].finditer(o)) + \
         Counter(m.group(0) for m in LEX['quantifier']['zh'].finditer(o))
    qr = Counter(m.group(0).lower() for m in LEX['quantifier']['en'].finditer(r)) + \
         Counter(m.group(0) for m in LEX['quantifier']['zh'].finditer(r))
    if dq != 0 or qo != qr:
        flags.append(dict(code='quantifier_changed', severity='medium', detail='quantifiers %s -> %s' % (
            dict(qo), dict(qr))))
    dcor = tot(lr, 'correlation') - tot(lo, 'correlation')
    if dcor != 0:
        flags.append(dict(code='correlation_wording_changed', severity='low', detail='correlation wording %d -> %d' % (tot(lo, 'correlation'), tot(lr, 'correlation'))))

    ratio = rewrite_ratio(o, r) if o.strip() and r.strip() else 0.0
    if ratio > 0.6:
        flags.append(dict(code='extensive_rewrite', severity='medium', detail='edit distance / length = %.2f (> 0.6 means this is a rewrite, not a minimal edit)' % ratio))
    for f in flags:
        f['sid'] = sid
    return flags, ratio


def check_document(original, revised):
    """Document-level totals (should be empty when every record passes)."""
    out = {}
    for name, fn in (('numbers', numbers), ('units', units), ('citations', citations), ('math', math)):
        a, b = fn(original), fn(revised)
        out[name] = {'missing': list((a - b).elements())[:50], 'added': list((b - a).elements())[:50],
                     'count_original': sum(a.values()), 'count_revised': sum(b.values())}
    fa, _ = refs(original)
    fb, _ = refs(revised)
    out['references'] = {'missing': [list(k) for k in (fa - fb).elements()][:50],
                         'added': [list(k) for k in (fb - fa).elements()][:50]}
    out['lexicon_totals'] = {'original': lex_counts(original), 'revised': lex_counts(revised)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--original', required=True)
    ap.add_argument('--revised', required=True)
    ap.add_argument('--records', default='', help='JSON list of edit records (optional, for per-record flags)')
    ap.add_argument('--out', default='')
    args = ap.parse_args()
    o, _ = read_text(args.original)
    r, _ = read_text(args.revised)
    result = {'document': check_document(o, r), 'records': []}
    if args.records and os.path.isfile(args.records):
        recs = json.load(open(args.records, encoding='utf-8-sig'))
        for rec in recs:
            fl, ratio = check_pair(rec.get('original', ''), rec.get('revised', ''), rec.get('sid'))
            result['records'].append({'sid': rec.get('sid'), 'rewrite_ratio': round(ratio, 3), 'flags': fl})
    if args.out:
        write_json(args.out, result)
    high = sum(1 for rec in result['records'] for f in rec['flags'] if f['severity'] == 'high')
    print(json.dumps({'high_flags': high, 'records': len(result['records']),
                      'document_diffs': {k: (len(v['missing']), len(v['added'])) for k, v in result['document'].items() if isinstance(v, dict) and 'missing' in v}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
