"""Independent recount and re-analysis of B3 Addendum 5 (LogiQA: second seed for L, P, R; S2 and S4) from the public choice files.

Usage: python quick_b3a5.py SRC OUT.json
Only the seven-field choice files are read (no LogiQA text is public). Scores are recounted from the fields, every published
paired contrast is recomputed (10,000 resamples, PCG64 seed 20261111, numpy 2.5.4) and the ten predictions are re-derived
from the text of Addendum 5.
"""
import hashlib, json, sys, zipfile
from pathlib import Path
import numpy as np

SRC = Path(sys.argv[1]); REP = SRC / 'reports/p012_20261111'; ROOT = REP / 'amendment11_b3_addendum5_v1'
J = lambda p: json.loads(Path(p).read_bytes()); H = lambda b: hashlib.sha256(b).hexdigest()
FIELDS = {'id', 'draw', 'gold', 'strict_prediction', 'recognition_category', 'recognized_letter', 'output_tokens'}
results = []
def check(tag, cond, extra=''):
    results.append((tag, bool(cond))); print('  [%s] %s %s' % ('ok' if cond else 'FAIL', tag, extra)); return bool(cond)

def boot(delta):
    delta = np.asarray(delta, dtype=np.float64); rng = np.random.Generator(np.random.PCG64(20261111)); s = np.empty(10000)
    for a in range(0, 10000, 128):
        b = min(a + 128, 10000); ix = rng.integers(0, len(delta), size=(b - a, len(delta))); s[a:b] = delta[ix].mean(axis=1) * 100
    lo, hi = np.quantile(s, [.025, .975], method='linear'); return float(delta.mean() * 100), float(lo), float(hi)

def load(path):
    raw = path.read_bytes(); rows = [json.loads(l) for l in raw.splitlines()]
    ok = [r['id'] for r in rows] == ['logiqa/test/%05d' % i for i in range(1572)] and all(set(r) == FIELDS and r['draw'] == 0 for r in rows)
    ok &= all((r['recognition_category'] == 'length_limit') == (r['output_tokens'] == 4096) for r in rows)
    # registered B3 rule: a response that reached the length limit is wrong even if a boxed letter appears in it
    done = lambda r: r['recognition_category'] != 'length_limit'
    strict = {r['id']: done(r) and r['strict_prediction'] == r['gold'] for r in rows}
    tol = {r['id']: strict[r['id']] or (r['recognition_category'] in ('explicit_letter', 'exact_option_text') and r['recognized_letter'] == r['gold']) for r in rows}
    fin = {r['id'] for r in rows if r['recognition_category'] != 'length_limit'}
    return dict(ok=ok, sha=H(raw), strict=strict, tolerant=tol, finished=fin, gold=[(r['id'], r['gold']) for r in rows], capped=1572 - len(fin),
                capped_with_right_box=sum((not done(r)) and r['strict_prediction'] == r['gold'] for r in rows),
                tokens=sum(r['output_tokens'] for r in rows), valid=sum(r['recognition_category'] == 'valid_box' for r in rows))

print('[1] Choice files')
E = {}; tm = J(ROOT / 'seed17/TOKEN_MANIFEST.json'); meta = {}
for arm in ('L', 'P', 'R'):
    E[arm, 17] = load(ROOT / 'seed17' / tm[arm]['file']); meta[arm, 17] = dict(J(REP / f'amendment11_b3_corrected_qwen_s17_v1/{arm}.json'), choices_sha256=tm[arm].get('choices_sha256', E[arm, 17]['sha']))
    E[arm, 29] = load(ROOT / 'seed29' / f'{arm}_choices.jsonl'); meta[arm, 29] = J(ROOT / 'seed29' / f'{arm}.json')
for arm in ('S2', 'S4'):
    E[arm, 17] = load(ROOT / 'seed17' / f'{arm}_choices.jsonl'); meta[arm, 17] = J(ROOT / 'seed17' / f'{arm}.json')
order = [q for q, _ in E['L', 17]['gold']]
check('eight choice files: 1,572 questions in the registered order, only the seven approved fields, the same gold letters everywhere, length-limit rows are exactly those with 4,096 output tokens',
      all(v['ok'] and v['gold'] == E['L', 17]['gold'] for v in E.values()) and len(E) == 8)
ok = True; bad = []
for k, v in E.items():
    s = meta[k]['scores']; mine = (sum(v['strict'].values()), sum(v['tolerant'].values()), v['capped'])
    if mine != (s['strict_correct'], s['tolerant_correct'], s['length_limit']) or (k[1] == 29 or k[0] in ('S2', 'S4')) and meta[k].get('choices_sha256') != v['sha']: ok = False; bad.append((k, mine))
    if k[1] == 29 or k[0] in ('S2', 'S4'):
        with zipfile.ZipFile(ROOT / f'seed{k[1]}' / f'{k[0]}.zip') as z:
            ok &= z.read('evaluation/CHOICES.jsonl') == (ROOT / f'seed{k[1]}' / f'{k[0]}_choices.jsonl').read_bytes()
            m = json.loads(z.read('training/MANIFEST.json')); c = m['config']
            ok &= (c['learning_rate'], c['seed'], c['data_seed'], c['cutoff_len'], m['dose']['expected_updates']) == (1e-5, k[1], k[1], 4352, 1024 if k[0] != 'L' else 128)
            st = json.loads(z.read('training/checkpoint/trainer_state.json')); ok &= st['global_step'] == m['dose']['expected_updates']
check('strict correct, tolerant correct and length-limit counts recounted from the fields equal the published scores; the five new archives carry the same choice bytes, the 1e-5 recipe with the registered seed, and the full step count', ok, str(bad[:3]))
print('      strict correct / at length limit:', {'%s s%d' % k: (sum(v['strict'].values()), v['capped']) for k, v in E.items()})
print('      responses at the length limit that nevertheless contain the right boxed letter (counted wrong by the registered rule):', {'%s s%d' % k: v['capped_with_right_box'] for k, v in E.items() if v['capped_with_right_box']})

print('\n[2] Published contrasts')
def stat(a, b, seeds, metric, finished):
    qs = order
    if finished: qs = [q for q in order if all(q in E[a, s]['finished'] and q in E[b, s]['finished'] for s in seeds)]
    d = [sum(float(E[a, s][metric][q]) - float(E[b, s][metric][q]) for s in seeds) / len(seeds) for q in qs]
    return boot(d), len(qs)
okc = True; n_c = 0; mine = {}
for block, pairs in (('A', (('P', 'L'), ('R', 'L'), ('P', 'R'))), ('B', (('S2', 'P'), ('S4', 'P'), ('S4', 'L'), ('S2', 'S4')))):
    pub = J(ROOT / f'{block}_ANALYSIS.json')
    for a, b in pairs:
        node = pub['paired_contrasts'][f'{a}_minus_{b}']
        for name, seeds in (('seed17', (17,)), ('seed29', (29,)), ('two_seed_mean', (17, 29))):
            if name not in node: continue
            for sub, fin in (('all', False), ('finished_in_both_arms_at_every_included_seed', True)):
                for metric in ('strict', 'tolerant'):
                    (pt, lo, hi), n = stat(a, b, seeds, metric, fin); p = node[name][sub][metric]; n_c += 1
                    okc &= abs(p['delta_pp'] - pt) < 1e-9 and abs(p['lower95_pp'] - lo) < 1e-9 and abs(p['upper95_pp'] - hi) < 1e-9 and p['n_questions'] == n
                    mine[a, b, name, sub, metric] = (pt, lo, hi, n)
    ok_e = all(pub['endpoints'][f'{arm}_s{seed}']['scores']['strict_correct'] == sum(E[arm, seed]['strict'].values()) for arm, seed in E if f'{arm}_s{seed}' in pub['endpoints'])
    okc &= ok_e
check('all %d published contrasts (three pairs x three seed views in block A, four pairs in block B; all questions and the finished subset; strict and tolerant) reproduce to 1e-9, including subset sizes' % n_c, okc)

clear = lambda a, b: (lambda pt, lo, hi, n: abs(pt) >= 3 and (lo > 0 or hi < 0) and mine[a, b, 'seed17', 'all', 'strict'][0] * mine[a, b, 'seed29', 'all', 'strict'][0] > 0)(*mine[a, b, 'two_seed_mean', 'all', 'strict'])
single = lambda a, b: (lambda pt, lo, hi, n: abs(pt) >= 3 and (lo > 0 or hi < 0))(*mine[a, b, 'seed17', 'all', 'strict'])
acc = lambda arm, seed: 100 * sum(E[arm, seed]['strict'].values()) / 1572
predA = {'A-1': mine['P', 'L', 'seed29', 'all', 'strict'][0] > 0, 'A-2': clear('P', 'L'), 'A-3': mine['R', 'L', 'seed29', 'all', 'strict'][0] > 0,
         'A-4': clear('R', 'L') and mine['R', 'L', 'two_seed_mean', 'all', 'strict'][0] > 0, 'A-5': clear('P', 'R'), 'A-6': E['L', 29]['capped'] >= 0.05 * 1572}
predB = {'B-1': not single('S2', 'P'), 'B-2': not single('S4', 'P'), 'B-3': mine['S4', 'L', 'seed17', 'all', 'strict'][0] >= 3 and single('S4', 'L'), 'B-4': acc('S2', 17) >= acc('S4', 17)}
check('the six A predictions and four B predictions, re-derived from the text of Addendum 5, come out as published (A-4 not supported; the other nine supported)',
      predA == J(ROOT / 'A_ANALYSIS.json')['predictions'] and predB == J(ROOT / 'B_ANALYSIS.json')['predictions'], str({**predA, **predB}))
f = lambda t: '%+.2f [%+.2f, %+.2f]' % t[:3]
print('      two-seed mean, strict: P - L %s; R - L %s; P - R %s' % tuple(f(mine[a, b, 'two_seed_mean', 'all', 'strict']) for a, b in (('P', 'L'), ('R', 'L'), ('P', 'R'))))
print('      seed 17, strict: S2 - P %s; S4 - P %s; S4 - L %s; S2 - S4 %s' % tuple(f(mine[a, b, 'seed17', 'all', 'strict']) for a, b in (('S2', 'P'), ('S4', 'P'), ('S4', 'L'), ('S2', 'S4'))))
print('      strict accuracy: ' + ', '.join('%s s%d %.2f%%' % (a, s, acc(a, s)) for a, s in E))
n_ok = sum(v for _, v in results); print('\nchecks passed: %d of %d' % (n_ok, len(results)))
json.dump({'release': 'amendment11_b3_addendum5_v1', 'checks': [{'check': t, 'passed': v} for t, v in results]}, open(sys.argv[2], 'w'), indent=1)
sys.exit(0 if n_ok == len(results) else 1)
