"""Independent recount and re-analysis of the V1 sampled-evaluation release (13 retained checkpoints).

Usage: python quick_v1.py SRC OUT.json
Re-scores every response (GSM8K with my own extraction; MATH with my extraction plus math-verify), checks the sampling
streams and the binding of each sampled evaluation to its greedy predecessor, and recomputes every published comparison
and the four V1 predictions (registered bootstrap: 10,000 resamples, PCG64 seed 20261111, numpy 2.5.4).
"""
import hashlib, json, re, sys, zipfile
from collections import Counter
from fractions import Fraction
from multiprocessing import Pool
from pathlib import Path
import numpy as np

SRC = Path(sys.argv[1]); REP = SRC / 'reports/p012_20261111'; RES = REP / 'amendment11_v1_s17_v1'
J = lambda p: json.loads(Path(p).read_bytes()); H = lambda b: hashlib.sha256(b).hexdigest()
results = []
def check(tag, cond, extra=''):
    results.append((tag, bool(cond))); print('  [%s] %s %s' % ('ok' if cond else 'FAIL', tag, extra)); return bool(cond)

def last_box(text):
    starts = [m.end() for m in re.finditer(r'\\boxed\s*\{', text)]
    if not starts: return None
    i, depth = starts[-1], 1
    while i < len(text):
        c = text[i]
        if c == '\\': i += 2; continue
        if c == '{': depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0: return text[starts[-1]:i].strip() or None
        i += 1
    return None

def frac(s, strip_percent=False):
    if s is None: return None
    s = s.strip().strip('$').strip()
    if strip_percent: s = re.sub(r'(?:\\%|%)\s*$', '', s).strip()
    if re.fullmatch(r'[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?', s): s = s.replace(',', '')
    m = re.fullmatch(r'\\d?frac\{([+-]?\d+)\}\{([+-]?\d+)\}', s)
    if m: s = m[1] + '/' + m[2]
    if not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:/[+-]?\d+)?', s): return None
    try: return Fraction(s)
    except (ValueError, ZeroDivisionError): return None

def gsm_ok(text, gold):
    a, g = last_box(text), frac(gold)
    if a is None or g is None: return False
    return frac(a) == g or frac(a, True) == g

def mv(pair):
    ans, gold = pair
    if ans is None: return False
    from math_verify import LatexExtractionConfig, parse, verify
    kw = dict(extraction_config=[LatexExtractionConfig()], fallback_mode='no_fallback')
    try:
        pg = parse('$' + gold + '$', **kw); pa = parse('$' + ans + '$', **kw)
        return bool(pg and pa and verify(pg, pa))
    except Exception:
        return False

def boot(delta):
    delta = np.asarray(delta, dtype=np.float64); rng = np.random.Generator(np.random.PCG64(20261111)); s = np.empty(10000)
    for a in range(0, 10000, 128):
        b = min(a + 128, 10000); ix = rng.integers(0, len(delta), size=(b - a, len(delta))); s[a:b] = delta[ix].mean(axis=1) * 100
    lo, hi = np.quantile(s, [.025, .975], method='linear'); return float(delta.mean() * 100), float(lo), float(hi)

def contrast(a, b, ids): return boot([float(a[q]) - float(b[q]) for q in ids])
close = lambda pub, c: abs(pub['delta_pp'] - c[0]) < 1e-9 and abs(pub['lower95_pp'] - c[1]) < 1e-9 and abs(pub['upper95_pp'] - c[2]) < 1e-9


def main():
    spec = J(REP / 'amendment11_addendum4_review_v1/V1_CHECKPOINTS.json'); pub = J(RES / 'V1_ANALYSIS.json')
    G, S, ids_of, issues = {}, {}, {}, []; pairs = {}; resp = Counter(); todo = []
    print('[1] Archives, sampling streams, binding to the greedy evaluation')
    for key, sp in spec.items():
        e = pub['endpoints'][key]; math_task = key.startswith('d_m1'); draws = 4 if math_task else 8
        gp = REP / sp['archive']; spth = RES / e['sampled_archive']
        if H(gp.read_bytes()) != sp['archive_sha256'] or sp['archive_sha256'] != e['greedy_archive_sha256'] or H(spth.read_bytes()) != e['sampled_archive_sha256']: issues.append((key, 'archive hash'))
        zg, zs = zipfile.ZipFile(gp), zipfile.ZipFile(spth)
        inp = [json.loads(l) for l in zs.read('evaluation/inputs.jsonl').splitlines()]; ids = [r['id'] for r in inp]; pos = {q: i for i, q in enumerate(ids)}; gold = {r['id']: r['gold'] for r in inp}
        if zg.read('evaluation/inputs.jsonl') != zs.read('evaluation/inputs.jsonl') or len(ids) != (5000 if math_task else 1319) or (e['questions'], e['draws']) != (len(ids), draws): issues.append((key, 'inputs'))
        gm, sm = json.loads(zg.read('evaluation/generation/MANIFEST.json')), json.loads(zs.read('evaluation/generation/MANIFEST.json')); cg, cs = gm['config'], sm['config']
        skip = ('temperature', 'n', 'chat_template_file')
        if (cs['temperature'], cs['n'], cs['top_p']) != (0.7, draws, 1.0) or (cg['temperature'], cg['n']) != (0.0, 1) or {k: v for k, v in cs.items() if k not in skip} != {k: v for k, v in cg.items() if k not in skip} or gm['chat_template_sha256'] != sm['chat_template_sha256']:
            issues.append((key, 'request'))
        if (cs.get('training_run_id'), cs.get('checkpoint_manifest_sha256')) != (sp['training_run_id'], sp['checkpoint_manifest_sha256']): issues.append((key, 'checkpoint binding'))
        rg = [json.loads(l) for l in zg.read('evaluation/generation/raw.jsonl').splitlines()]; lg = [json.loads(l) for l in zg.read('scores/labels.jsonl').splitlines()]
        rs = [json.loads(l) for l in zs.read('evaluation/generation/raw.jsonl').splitlines()]; ls = [json.loads(l) for l in zs.read('scores/labels.jsonl').splitlines()]
        if [r['id'] for r in rg] != ids or [l['id'] for l in lg] != ids: issues.append((key, 'greedy order'))
        if (len(rs) != draws * len(ids) or [(r['id'], r['draw']) for r in rs] != [(q, d) for d in range(draws) for q in ids] or [(l['id'], l['draw']) for l in ls] != [(r['id'], r['draw']) for r in rs]
                or any(r['sampling_seed'] != 20261203 + draws * pos[r['id']] + r['draw'] for r in rs)): issues.append((key, 'sampled order or seeds'))
        G[key] = {l['id']: bool(l['correct']) for l in lg}
        f = Counter()
        for l in ls: f[l['id']] += bool(l['correct'])
        S[key] = {q: f[q] / draws for q in ids}; ids_of[key] = ids; resp['greedy'] += len(rg); resp['sampled'] += len(rs)
        for kind, raw, lab in (('greedy', rg, lg), ('sampled', rs, ls)):
            for r, l in zip(raw, lab):
                if math_task: todo.append((key, kind, last_box(r['text']), gold[r['id']], bool(l['correct']), l.get('score_path')))
                else:
                    mine = gsm_ok(r['text'], gold[r['id']])
                    if mine != bool(l['correct']): pairs.setdefault((kind, l.get('score_path')), []).append((key, r['id']))
    check('13 sampled archives and their 13 greedy predecessors: hashes, identical test files, request differs only in temperature and draws, same template bytes, same checkpoint, draw seeds 20261203 + draws x position + draw', not issues, str(issues[:4]))
    uniq = sorted({(a, g) for _, _, a, g, _, _ in todo if a is not None})
    with Pool(2) as pool: verdict = dict(zip(uniq, pool.map(mv, uniq, chunksize=200)))
    mdis = Counter()
    for key, kind, a, g, pubc, path in todo:
        mine = verdict.get((a, g), False)
        if mine != pubc: mdis[kind, path, 'mine %s' % mine] += 1
    n_math = len(todo); n_gsm = resp['greedy'] + resp['sampled'] - n_math
    print('      GSM8K: %d responses re-scored, %d differ %s' % (n_gsm, sum(len(v) for v in pairs.values()), {k: len(v) for k, v in pairs.items()}))
    print('      MATH: %d responses re-scored (%d distinct answer/reference pairs), %d differ %s' % (n_math, len(uniq), sum(mdis.values()), dict(mdis)))
    check('GSM8K: every disagreement with my extraction is a math-verify fallback credit (unevaluated expression in the box)', all(k[1] == 'math_verify_fallback' for k in pairs))
    check('MATH: my re-scoring agrees on at least 99.9% of responses', sum(mdis.values()) <= n_math / 1000, '%d of %d' % (sum(mdis.values()), n_math))

    print('\n[2] Published numbers')
    acc = lambda d: 100 * sum(d.values()) / len(d)
    ok = all(abs(acc(S[k]) - e['sampled_pct']) < 1e-9 and abs(acc(G[k]) - e['greedy_pct']) < 1e-9 and close(e['sampled_minus_greedy'], contrast(S[k], G[k], ids_of[k])) for k, e in pub['endpoints'].items())
    check('sampled and greedy accuracy of the 13 endpoints and each sampled-minus-greedy interval equal the published values to 1e-9', ok)
    lower = sum(acc(S[k]) < acc(G[k]) for k in spec)
    okc = True; mine = {}
    for metric, D in (('sampled', S), ('greedy', G)):
        C = pub['comparisons'][metric]; four = [acc(D[k]) for k in ('b0_l', 's1_20261203', 's1_20261204', 's1_20261205')]
        pl = contrast(D['b0_p'], D['b0_l'], ids_of['b0_l']); mt = contrast(D['d_m1_65536'], D['d_m1_512'], ids_of['d_m1_512'])
        okc &= abs(C['four_L_range_pp'] - (max(four) - min(four))) < 1e-9 and close(C['B0_P_minus_L'], pl) and abs(C['B0_P_minus_L_halfwidth_pp'] - (pl[2] - pl[1]) / 2) < 1e-9 and close(C['MATH_65536_minus_512'], mt)
        for s in ('17', '29'):
            for a, b in ((4096, 512), (16384, 4096), (16384, 512)):
                okc &= close(C['D_G1_ladders'][s][f'{a}_minus_{b}'], contrast(D[f'd_g1_{a}_s{s}'], D[f'd_g1_{b}_s{s}'], ids_of['b0_l']))
        for p in (512, 4096, 16384): okc &= close(C['D_G1_seed29_minus_seed17'][str(p)], contrast(D[f'd_g1_{p}_s29'], D[f'd_g1_{p}_s17'], ids_of['b0_l']))
        mine[metric] = dict(range=max(four) - min(four), pl=pl, half=(pl[2] - pl[1]) / 2, math=mt, four=four)
    check('every published comparison (four-subset range, P - L, MATH 65,536 - 512, both ladders, seed differences; sampled and greedy) reproduces to 1e-9', okc)
    pred = {'V1-a': mine['sampled']['range'] >= 3.0, 'V1-b': lower >= 10, 'V1-c': mine['sampled']['half'] <= 0.8 * mine['greedy']['half'],
            'V1-d': mine['sampled']['math'][0] >= 1.0 and (mine['sampled']['math'][1] > 0 or mine['sampled']['math'][2] < 0)}
    check('the four V1 predictions come out as published (V1-a not supported; V1-b, V1-c, V1-d supported); sampled below greedy at %d of 13' % lower, pred == pub['predictions'] and lower == pub['sampled_lower_count'], str(pred))
    print('      four training subsets of the same Qwen L cell: greedy %s (range %.2f); sampled %s (range %.2f)' % (['%.2f' % x for x in mine['greedy']['four']], mine['greedy']['range'], ['%.2f' % x for x in mine['sampled']['four']], mine['sampled']['range']))
    print('      P - L: greedy %+.2f [%+.2f, %+.2f] (half-width %.2f); sampled %+.2f [%+.2f, %+.2f] (half-width %.2f)' % (*mine['greedy']['pl'], mine['greedy']['half'], *mine['sampled']['pl'], mine['sampled']['half']))
    print('      MATH 65,536 - 512: greedy %+.2f [%+.2f, %+.2f]; sampled %+.2f [%+.2f, %+.2f]' % (*mine['greedy']['math'], *mine['sampled']['math']))
    print('      sampled minus greedy by endpoint:', {k: round(acc(S[k]) - acc(G[k]), 2) for k in spec})
    n_ok = sum(v for _, v in results); print('\nchecks passed: %d of %d' % (n_ok, len(results)))
    json.dump({'release': 'amendment11_v1_s17_v1', 'gsm8k_responses_rescored': n_gsm, 'gsm8k_differ': sum(len(v) for v in pairs.values()), 'math_responses_rescored': n_math, 'math_differ': sum(mdis.values()),
               'checks': [{'check': t, 'passed': v} for t, v in results]}, open(sys.argv[2], 'w'), indent=1)
    sys.exit(0 if n_ok == len(results) else 1)

if __name__ == '__main__':
    main()
