"""Independent analysis of the Addendum 7 blocks (H5, F1, T2, M1, B4) from the published evidence, block by block.

Usage: python audit_a7_blocks.py SRC OUT.json
A block is analysed once all of its registered cells are published; until then the script reports how many are in.
The analysis is my own implementation of Addendum 7 sections 3 and 4 (odd/even cross-fitted learning-rate selection with
ties to the lower rate, per-question seed means, paired bootstrap with 10,000 resamples, PCG64 seed 20261111, numpy 2.5.4).
Where the execution side has published an analysis for the block, predictions and contrasts are compared with it.
"""
import hashlib, json, re, sys, zipfile
from collections import Counter
from math import log2, sqrt
from pathlib import Path
import numpy as np

SRC = Path(sys.argv[1]); REP = SRC / 'reports/p012_20261111'; RES = REP / 'amendment11_addendum7_results_v1'; A6 = REP / 'amendment11_addendum6_results_v1'
J = lambda p: json.loads(Path(p).read_bytes()); H = lambda b: hashlib.sha256(b).hexdigest()
LAB = {(512, 1, 2): 'L', (4096, 1, 2): 'P', (512, 8, 2): 'K8', (512, 1, 16): 'R', (2048, 2, 2): 'S2', (1024, 4, 2): 'S4'}
SH = ('L', 'P', 'K8', 'R'); LR = {'3em07': 3e-7, '1em06': 1e-6, '3em06': 3e-6, '3em05': 3e-5, '1em05': 1e-5}
ANCHOR, B, Q = 'llama_instruct', 'llama_base', 'qwen_instruct'; RATES = (1e-6, 3e-6, 1e-5)
F1 = [(2048, 1, 2), (512, 4, 2), (4096, 1, 1), (4096, 1, 4), (4096, 2, 2), (4096, 4, 2)]
FROZEN = dict(zip(F1, ((52.83, 52.83, 54.40), (52.75, 48.05, 54.28), (55.22, 55.22, 54.40), (53.58, 53.58, 54.40), (55.93, 53.58, 54.40), (57.46, 52.75, 54.40))))
out = {}


def greedy_labels(path):
    z = zipfile.ZipFile(path); ids = [json.loads(l)['id'] for l in z.read('evaluation/inputs.jsonl').splitlines()]
    lab = {l['id']: bool(l['correct']) for l in map(json.loads, z.read('scores/labels.jsonl').splitlines())}
    assert list(lab) == ids; return ids, lab

def sampled_fracs(path, draws=8):
    z = zipfile.ZipFile(path); c = Counter(); n = Counter()
    for l in map(json.loads, z.read('scores/labels.jsonl').splitlines()): c[l['id']] += bool(l['correct']); n[l['id']] += 1
    assert set(n.values()) == {draws}; return {q: c[q] / draws for q in n}

def boot(delta):
    delta = np.asarray(delta, dtype=np.float64); rng = np.random.Generator(np.random.PCG64(20261111)); s = np.empty(10000)
    for a in range(0, 10000, 128):
        b = min(a + 128, 10000); ix = rng.integers(0, len(delta), size=(b - a, len(delta))); s[a:b] = delta[ix].mean(axis=1) * 100
    lo, hi = np.quantile(s, [.025, .975], method='linear'); return float(delta.mean() * 100), float(lo), float(hi)

def select(tab, ids):
    best, top = None, None
    for lr in sorted(tab):
        t = sum(tab[lr][q] for q in ids)
        if top is None or t > top: best, top = lr, t
    return best

def fit(by_seed, order):
    common = sorted(set.intersection(*(set(t) for t in by_seed.values())))
    mean = {lr: {q: sum(t[lr][q] for t in by_seed.values()) / len(by_seed) for q in order} for lr in common}
    fe, fo, whole = select(mean, order[0::2]), select(mean, order[1::2]), select(mean, order)
    return {s: {q: t[fo if i % 2 == 0 else fe][q] for i, q in enumerate(order)} for s, t in by_seed.items()}, (fe, fo, whole), common

def contrast(fa, fb, order):
    seeds = sorted(fa)
    d = [sum(float(fa[s][q]) - float(fb[s][q]) for s in seeds) / len(seeds) for q in order]; pt, lo, hi = boot(d)
    per = [100 * sum(float(fa[s][q]) - float(fb[s][q]) for q in order) / len(order) for s in seeds]
    thr = abs(pt) >= 3 and (lo > 0 or hi < 0)
    if len(seeds) == 1: cls = 'threshold_met' if thr else 'below_threshold'
    elif thr and (all(x > 0 for x in per) or all(x < 0 for x in per)): cls = 'clear'
    elif lo > -3 and hi < 3: cls = 'equivalent'
    else: cls = 'indeterminate'
    return dict(point=pt, lo=lo, hi=hi, cls=cls, per_seed=per)

up = lambda c: c['cls'] in ('clear', 'threshold_met') and c['point'] > 0
flat = lambda c: c['cls'] not in ('clear', 'threshold_met')
acc = lambda v: 100 * sum(v.values()) / len(v)
show = lambda c: '%+.2f [%+.2f, %+.2f] %s' % (c['point'], c['lo'], c['hi'], c['cls'])
ZH = {'clear': '明显', 'equivalent': '等价', 'indeterminate': '未定', 'threshold_met': '达到门槛', 'below_threshold': '未达到'}

# ---------------------------------------------------------------- load
G, S = {}, {}; order = None; order_m = None
idx6 = J(A6 / 'INDEX.json')['endpoints']; hist6 = J(REP / 'amendment11_addendum6_review_v1/SOURCES.json')['greedy']
def name6(n):
    m = re.fullmatch(r'(h3|h4|t1)_(llama_instruct|llama_base|qwen_instruct)_gsm8k_p(\d+)_k(\d+)_e(\d+)(?:_lr(\w+))?_s(\d+)', n)
    return (m[1], m[2], (int(m[3]), int(m[4]), int(m[5])), LR.get(m[6], 1e-5), int(m[7])) if m else None
for n, v in list(hist6.items()) + [(n, v['greedy']) for n, v in idx6.items() if 'greedy' in v]:
    p = name6(n)
    if not p or p[2] not in LAB: continue
    root = REP if n in hist6 and v is hist6[n] else A6
    ids, lab = greedy_labels(root / v['archive']); order = order or ids; assert ids == order
    G[p[1], LAB[p[2]], p[4], p[3]] = lab
for n, v in idx6.items():
    p = name6(n)
    if p and p[2] in LAB and 'sampled' in v: S[p[1], LAB[p[2]], p[4], p[3]] = sampled_fracs(A6 / v['sampled']['archive'])
idx7 = J(RES / 'INDEX.json')['endpoints'] if (RES / 'INDEX.json').exists() else {}
have = Counter()
for n, row in idx7.items():
    m = re.fullmatch(r'(h5|f1|t2|m1)_(llama_instruct|llama_base|qwen_instruct)_(gsm8k|math)_p(\d+)_k(\d+)_e(\d+)(?:_lr(\w+?))?_s(\d+)', n)
    if row['status'] != 'accepted': continue
    grp, model, task, shape, lr, seed = m[1], m[2], m[3], (int(m[4]), int(m[5]), int(m[6])), LR.get(m[7], 1e-5), int(m[8])
    lab = LAB.get(shape, 'p%d_k%d_e%d' % shape); ids, g = greedy_labels(RES / row['evidence']['greedy']['archive'])
    if task == 'math': order_m = order_m or ids; assert ids == order_m; G['math', model, lab, seed, lr] = g
    else:
        assert ids == order; G[model, lab, seed, lr] = g
        if 'sampled' in row['evidence']: S[model, lab, seed, lr] = sampled_fracs(RES / row['evidence']['sampled']['archive'])
    have[grp] += 1
import os
if os.environ.get('A7_TEST'):   # dry run of the code paths only: fill missing cells with stand-ins from published data
    for m_ in (B, Q):
        for l_ in SH:
            for r_ in RATES: G.setdefault((m_, l_, 29, r_), G[m_, l_, 17, r_]); S.setdefault((m_, l_, 29, r_), {q: 0.9 * float(v) for q, v in G[m_, l_, 17, r_].items()})
        for l_, src_ in (('S2', 'P'), ('S4', 'K8')):
            for r_ in (3e-6, 1e-5): G.setdefault((m_, l_, 17, r_), G[m_, src_, 17, r_])
    for s_ in F1: G.setdefault((ANCHOR, 'p%d_k%d_e%d' % s_, 17, 3e-6), G[ANCHOR, 'P', 17, 3e-6]); S.setdefault((ANCHOR, 'p%d_k%d_e%d' % s_, 17, 3e-6), S[ANCHOR, 'K8', 17, 3e-6])
    have['h5'], have['f1'], have['t2'] = 24, 6, 8
print('published and accepted: H5 %d/24, F1 %d/6, T2 %d/8, M1 %d/22 fixed (+ conditional)' % (have['h5'], have['f1'], have['t2'], have['m1']))
pubs = {}
for f in RES.rglob('*.json'):
    if f.name.startswith('ANALYSIS') or f.name == 'PREDICTIONS.json':
        try:
            d = J(f)
            if isinstance(d, dict) and 'predictions' in d and 'block' in d: pubs[d['block']] = d
        except Exception: pass

# ---------------------------------------------------------------- H5
def _h5():
    print('\n=== H5: Llama base and Qwen Instruct x GSM8K, two seeds ===')
    res = {}; same = lower = 0
    for m in (B, Q):
        f2 = {lab: fit({s: {r: G[m, lab, s, r] for r in RATES} for s in (17, 29)}, order) for lab in SH}
        f1s = {lab: fit({29: {r: S[m, lab, 29, r] for r in RATES}}, order) for lab in SH}
        pairs = (('P', 'L'), ('P', 'K8'), ('P', 'R'), ('L', 'R'), ('K8', 'R'))
        res[m] = dict(g={p: contrast(f2[p[0]][0], f2[p[1]][0], order) for p in pairs}, s={p: contrast(f1s[p[0]][0], f1s[p[1]][0], order) for p in pairs},
                      fixed={r: {p: contrast({s: G[m, p[0], s, r] for s in (17, 29)}, {s: G[m, p[1], s, r] for s in (17, 29)}, order) for p in pairs} for r in RATES},
                      sel={lab: f2[lab][1] for lab in SH})
        print('  %s  accuracy %% (seed 17 / seed 29), greedy; sampled seed 29 in brackets' % m)
        for lab in SH:
            print('    %-2s ' % lab + '  '.join('%s: %5.2f / %5.2f [%5.2f]' % ('%.0e' % r, acc(G[m, lab, 17, r]), acc(G[m, lab, 29, r]), acc(S[m, lab, 29, r])) for r in RATES) + '   3e-05 (s17): %5.2f' % acc(G[m, lab, 17, 3e-5]))
            same += select({r: G[m, lab, 17, r] for r in RATES}, order) == select({r: G[m, lab, 29, r] for r in RATES}, order)
            lower += sum(acc(S[m, lab, 29, r]) < acc(G[m, lab, 29, r]) for r in RATES)
        print('    each allocation at its own best rate (two seeds, greedy | seed 29, sampled):')
        for p in pairs: print('      %-2s - %-2s  %s   |  %s' % (p[0], p[1], show(res[m]['g'][p]), show(res[m]['s'][p])))
        print('    selected rates (for even half, for odd half, whole test):', {lab: res[m]['sel'][lab] for lab in SH})
        print('    fixed 1e-5 (two seeds): ' + '; '.join('%s-%s %s' % (p[0], p[1], show(res[m]['fixed'][1e-5][p])) for p in (('P', 'K8'), ('L', 'R'))))
    bg, qg, bs, qs = res[B]['g'], res[Q]['g'], res[B]['s'], res[Q]['s']
    pred = {'H5-a': up(bg['P', 'K8']), 'H5-b': flat(bg['L', 'R']), 'H5-c': up(qg['P', 'K8']), 'H5-d': qg['P', 'K8']['cls'] == 'equivalent', 'H5-e': up(qg['K8', 'R']),
            'H5-f': up(bg['P', 'R']) and up(qg['P', 'R']), 'H5-g': flat(qg['L', 'R']), 'H5-h': same >= 6, 'H5-i': up(bs['P', 'K8']), 'H5-j': up(qs['P', 'K8']), 'H5-k': flat(qs['L', 'R']), 'H5-l': lower >= 20}
    print('  predictions:', pred, '| same best rate %d/8, sampled lower %d/24' % (same, lower)); out['h5'] = pred
# ---------------------------------------------------------------- F1
def _f1():
    print('\n=== F1: rule at 3e-6, Llama Instruct x GSM8K, seed 17 ===')
    lab = lambda s: 'p%d_k%d_e%d' % s; err = {}
    for s in F1:
        a = acc(G[ANCHOR, lab(s), 17, 3e-6]); err[s] = [a - t for t in FROZEN[s]]
        print('    (%4d,%d,%d)  greedy %5.2f  sampled %5.2f | rule %5.2f (error %+5.2f)  c=s %5.2f (%+5.2f)  nearest anchor %5.2f (%+5.2f)' % (*s, a, acc(S[ANCHOR, lab(s), 17, 3e-6]), FROZEN[s][0], err[s][0], FROZEN[s][1], err[s][1], FROZEN[s][2], err[s][2]))
    rm = lambda cells, j: sqrt(sum(err[s][j] ** 2 for s in cells) / len(cells)); multi = [s for s in F1 if s[1] > 1]
    c = contrast({17: S[ANCHOR, lab((4096, 4, 2)), 17, 3e-6]}, {17: S[ANCHOR, 'P', 17, 3e-6]}, order)
    cg = contrast({17: G[ANCHOR, lab((4096, 4, 2)), 17, 3e-6]}, {17: G[ANCHOR, 'P', 17, 3e-6]}, order)
    pred = {'F1-a': sum(abs(err[s][0]) <= 4 for s in F1) >= 5, 'F1-b': abs(err[4096, 1, 1][0]) <= 4, 'F1-c': rm(F1, 0) < rm(F1, 2), 'F1-d': rm(multi, 0) < rm(multi, 1), 'F1-e': c['point'] > 0 and (c['lo'] > 0 or c['hi'] < 0)}
    print('    RMSE over six cells: rule %.2f, c=s %.2f, nearest anchor %.2f; over the three K>1 cells: rule %.2f, c=s %.2f' % (rm(F1, 0), rm(F1, 1), rm(F1, 2), rm(multi, 0), rm(multi, 1)))
    print('    (4096,4,2) - P at 3e-6, seed 17: sampled %s; greedy %s' % (show(c), show(cg)))
    print('  predictions:', pred); out['f1'] = pred
# ---------------------------------------------------------------- T2
def _t2():
    print('\n=== T2: problems-for-solutions line, Llama base and Qwen Instruct, seed 17 ===')
    con = {}
    for m in (B, Q):
        ft = {l: fit({17: {r: G[m, l, 17, r] for r in (3e-6, 1e-5)}}, order) for l in ('P', 'S2', 'S4', 'K8')}
        con[m] = {p: contrast(ft[p[0]][0], ft[p[1]][0], order) for p in (('P', 'S2'), ('P', 'S4'), ('P', 'K8'), ('S4', 'K8'), ('S2', 'S4'))}
        print('  %s  ' % m + '; '.join('%s: %s' % (l, ' / '.join('%.2f' % acc(G[m, l, 17, r]) for r in (3e-6, 1e-5))) for l in ('P', 'S2', 'S4', 'K8')) + '  (3e-6 / 1e-5)')
        for p, c in con[m].items(): print('      %-2s - %-2s  %s' % (p[0], p[1], show(c)))
    pred = {'T2-a': flat(con[B]['P', 'S2']), 'T2-b': con[B]['S4', 'K8']['point'] >= 0, 'T2-c': flat(con[Q]['P', 'S2']), 'T2-d': up(con[Q]['P', 'S4'])}
    print('  predictions:', pred); out['t2'] = pred
# ---------------------------------------------------------------- M1
m1_names = [n for n in idx7 if n.startswith('m1_')]
def _m1():
    global order_m
    srcB = J(REP / 'amendment11_addendum7_review_b_v1/SOURCES.json')['greedy']
    for n, v in srcB.items():
        ids, g = greedy_labels(REP / v['archive']); order_m = order_m or ids; assert ids == order_m
        G['math', Q, 'L' if '_p512_' in n else 'P', 17, 1e-5] = g
    # a student is analysed as soon as its own fixed cells and its opened 3e-5 cells are in; the eight predictions need both students
    con = {}; best = []; A = lambda m, l, r: acc(G['math', m, l, 17, r])
    for m in (ANCHOR, Q):
        missing = [(l, r) for l in SH for r in RATES if ('math', m, l, 17, r) not in G]
        if missing: print('\nM1 %s: %d of 12 fixed cells not yet published: %s' % (m, len(missing), missing)); continue
        opened = {}
        for l in SH:
            c = {r: sum(G['math', m, l, 17, r].values()) for r in RATES}; opened[l] = c[1e-5] > c[1e-6] and c[1e-5] > c[3e-6]
        wait = [l for l in SH if opened[l] and ('math', m, l, 17, 3e-5) not in G]
        if wait: print('\nM1 %s: fixed cells complete; waiting for opened 3e-5 cells: %s' % (m, wait)); continue
        print('\n=== M1: MATH, %s, seed 17 (opened 3e-5: %s) ===' % (m, [l for l in SH if opened[l]] or 'none'))
        ft = {}
        for l in SH:
            tab = {r: G['math', m, l, 17, r] for r in RATES + ((3e-5,) if opened[l] else ())}; ft[l] = fit({17: tab}, order_m); best.append(ft[l][1][2])
            print('    %-14s %-2s ' % (m, l) + '  '.join('%s: %5.2f' % ('%.0e' % r, acc(tab[r])) for r in sorted(tab)) + '   selected (even, odd, whole) %s' % (ft[l][1],))
        con[m] = {p: contrast(ft[p[0]][0], ft[p[1]][0], order_m) for p in (('P', 'L'), ('P', 'K8'), ('P', 'R'), ('L', 'R'), ('K8', 'R'))}
        for p, c in con[m].items(): print('      %-2s - %-2s  %s   (each at its own best rate)' % (p[0], p[1], show(c)))
        allc = {('each at its own best rate', p): c for p, c in con[m].items()}
        for r in RATES:
            fx = {p: contrast({17: G['math', m, p[0], 17, r]}, {17: G['math', m, p[1], 17, r]}, order_m) for p in con[m]}
            print('      fixed %.0e: ' % r + '; '.join('%s-%s %s' % (p[0], p[1], show(fx[p])) for p in (('P', 'L'), ('L', 'R'), ('P', 'K8'))))
            allc.update({('fixed %.0e' % r, p): c for p, c in fx.items()})
        allc.update({('whole-test rate', p): contrast({17: G['math', m, p[0], 17, ft[p[0]][1][2]]}, {17: G['math', m, p[1], 17, ft[p[1]][1][2]]}, order_m) for p in con[m]})
        # compare every contrast with the published M1 analysis, where there is one
        pm = pubs.get('m1', {}).get('models', {}).get(m)
        if pm:
            dif = []
            for (lab_, p), c in allc.items():
                src_ = pm['crossfit_contrasts'] if lab_.startswith('each') else pm['full_test_selected_contrasts_descriptive'] if lab_.startswith('whole') else pm['fixed_rate_contrasts'].get(lab_.split()[1], {})
                t = src_.get('%s_minus_%s' % p)
                if t is None: dif.append((lab_, p, 'not in the published analysis'))
                elif max(abs(c['point'] - t['delta_pp']), abs(c['lo'] - t['lower95_pp']), abs(c['hi'] - t['upper95_pp'])) > 1e-9 or c['cls'] != t['classification']: dif.append((lab_, p, show(c), t['delta_pp'], t['lower95_pp'], t['upper95_pp'], t['classification']))
            sel_dif = {l: (ft[l][1], pm['arms'][l]['selection']) for l in SH if (ft[l][1][0], ft[l][1][1], ft[l][1][2]) != (pm['arms'][l]['selection']['selected_on_odd_applied_to_even'], pm['arms'][l]['selection']['selected_on_even_applied_to_odd'], pm['arms'][l]['full_test_upper_bound']['selected_on_all'])}
            print('      compared with the published M1 analysis: %d contrasts, differ %s; selected rates differ %s' % (len(allc), dif or 'none', sel_dif or 'none'))
    part = {}
    if ANCHOR in con: part.update({'M1-a': A(ANCHOR, 'R', 3e-6) - A(ANCHOR, 'R', 1e-5) >= 3 - 1e-9, 'M1-b': flat(con[ANCHOR]['P', 'L']), 'M1-c': flat(con[ANCHOR]['L', 'R']), 'M1-d': up(con[ANCHOR]['P', 'R'])})
    if Q in con:
        tq = [acc(v) for k, v in G.items() if k[0] == 'math' and k[1] == Q]
        part.update({'M1-e': max(tq) <= 51.92 - 3 + 1e-9, 'M1-f': flat(con[Q]['P', 'L']), 'M1-g': (A(Q, 'L', 1e-5) - A(Q, 'R', 1e-5)) - (A(Q, 'L', 3e-6) - A(Q, 'R', 3e-6)) >= 4 - 1e-9})
        print('    Qwen best trained %.2f%% (untuned 51.92%%)' % max(tq))
    if len(con) == 2:
        part['M1-h'] = sum(r < 1e-5 for r in best) >= 6; pred = {k: part[k] for k in sorted(part)}
        print('  predictions:', pred, '| best below 1e-5: %d/8' % sum(r < 1e-5 for r in best)); out['m1'] = pred
    elif part: print('  predictions decided so far (one student in):', part)
# ---------------------------------------------------------------- B4
idb = J(RES / 'b4/INDEX.json')['endpoints'] if (RES / 'b4/INDEX.json').exists() else {}
D = {}
def choice_file(raw):
    rows = [json.loads(l) for l in raw.splitlines()]; done = lambda r: r['recognition_category'] != 'length_limit'
    return dict(strict={r['id']: done(r) and r['strict_prediction'] == r['gold'] for r in rows}, capped=sum(not done(r) for r in rows), ids=[r['id'] for r in rows])
b5 = REP / 'amendment11_b3_addendum5_v1'; tm = J(b5 / 'seed17/TOKEN_MANIFEST.json')
for arm in ('L', 'P', 'R'):
    D[arm, 17, 1e-5] = choice_file((b5 / 'seed17' / tm[arm]['file']).read_bytes()); D[arm, 29, 1e-5] = choice_file((b5 / 'seed29' / f'{arm}_choices.jsonl').read_bytes())
D['S4', 17, 1e-5] = choice_file((b5 / 'seed17/S4_choices.jsonl').read_bytes())
for n, row in idb.items():
    m = re.fullmatch(r'b4_qwen_(l|p|r|s4)_lr(\w+)_s(\d+)', n)
    if row['status'] == 'accepted': D[m[1].upper(), int(m[3]), LR[m[2]]] = choice_file((RES / 'b4' / row['evidence']['choices']['archive']).read_bytes())
lq = D['L', 17, 1e-5]['ids']; r4 = (1e-6, 3e-6, 1e-5, 3e-5)
fixed_b4 = [(a, r) for a in 'LPR' for r in (1e-6, 3e-6, 3e-5)] + [('S4', 1e-6), ('S4', 3e-6)]
if os.environ.get('A7_TEST'):
    for a_, r_ in fixed_b4: D.setdefault((a_, 17, r_), D[a_, 17, 1e-5] if r_ != 3e-6 else D['P' if a_ == 'L' else a_, 17, 1e-5])
    D.setdefault(('L', 17, 3e-6), D['L', 17, 1e-5])
n_b4 = sum((a, 17, r) in D for a, r in fixed_b4); print('\nB4 fixed cells published: %d/11' % n_b4)
def _b4():
    sel = {}
    for arm in 'LPR':
        c = {r: sum(D[arm, 17, r]['strict'].values()) for r in r4}; top = max(c.values()); b_ = min(r for r in r4 if c[r] == top); sel[arm] = None if b_ == 1e-5 else b_
    need = [(a, r) for a, r in sel.items() if r is not None and (a, 29, r) not in D]
    print('=== B4: LogiQA, Qwen Instruct ===')
    for arm in ('L', 'P', 'R', 'S4'):
        rates = r4 if arm != 'S4' else r4[:3]
        print('    %-2s seed 17 strict %%: ' % arm + '  '.join('%s: %5.2f (limit %d)' % ('%.0e' % r, acc(D[arm, 17, r]['strict']), D[arm, 17, r]['capped']) for r in rates) +
              ('   seed 29: ' + '  '.join('%s: %5.2f' % ('%.0e' % r, acc(D[arm, 29, r]['strict'])) for r in r4 if (arm, 29, r) in D) if arm != 'S4' else ''))
    print('    seed-29 rate selected by the rule:', sel, '| still to run:', need)
    ft = {arm: fit({17: {r: D[arm, 17, r]['strict'] for r in (r4 if arm != 'S4' else r4[:3])}}, lq) for arm in ('L', 'P', 'R', 'S4')}
    con = {p: contrast(ft[p[0]][0], ft[p[1]][0], lq) for p in (('P', 'L'), ('P', 'R'), ('R', 'L'), ('S4', 'P'), ('S4', 'L'))}
    for p, c in con.items(): print('      %-2s - %-2s  %s   (seed 17, each at its own best rate)' % (p[0], p[1], show(c)))
    cnt = lambda arm, r: sum(D[arm, 17, r]['strict'].values())
    pred = {'B4-a': ft['P'][1][2] in (3e-6, 1e-5), 'B4-b': up(con['P', 'L']), 'B4-c': up(con['P', 'R']), 'B4-d': up(con['R', 'L']), 'B4-e': flat(con['S4', 'P']),
            'B4-f': 100 * (cnt('P', 1e-5) - cnt('P', 3e-5)) / 1572 >= 3 - 1e-9, 'B4-g': D['L', 17, 3e-6]['capped'] < 132}
    print('  predictions:', pred); out['b4'] = pred
    # robustness: S4 has no 3e-5 cell, so also compare S4 and P on the three rates both arms have
    ft3 = {arm: fit({17: {r: D[arm, 17, r]['strict'] for r in r4[:3]}}, lq) for arm in ('P', 'S4', 'L')}
    print('      S4 - P   %s   (seed 17, both arms restricted to 1e-6, 3e-6, 1e-5)' % show(contrast(ft3['S4'][0], ft3['P'][0], lq)))
    for r in r4:
        fx = {p: contrast({17: D[p[0], 17, r]['strict']}, {17: D[p[1], 17, r]['strict']}, lq) for p in (('P', 'L'), ('P', 'R'), ('R', 'L'))}
        print('      fixed %.0e: ' % r + '; '.join('%s-%s %s' % (p[0], p[1], show(c)) for p, c in fx.items()))
    two = {arm: fit({s: {r: D[arm, s, r]['strict'] for r in r4 if (arm, 29, r) in D} for s in (17, 29)}, lq) for arm in 'LPR'}
    con2 = {p: contrast(two[p[0]][0], two[p[1]][0], lq) for p in (('P', 'L'), ('P', 'R'), ('R', 'L'))}
    for p, c in con2.items(): print('      %-2s - %-2s  %s   (two seeds, rates both seeds have: %s / %s)%s' % (p[0], p[1], show(c), two[p[0]][2], two[p[1]][2], '' if not need else '   [seed-29 cells still to run]'))
    # compare with the latest published B4 analysis (it carries no block key, so it is read here)
    snaps = sorted((RES / 'b4').glob('b4_*/ANALYSIS.json'), key=lambda f: f.parent.name)
    if snaps:
        pa = J(snaps[-1]); pp = pa['predictions']; ms = pa['metrics']['strict']; dif = []
        # the snapshot may predate later seed-29 cells: redo the two-seed contrasts on exactly the endpoints the snapshot lists
        inp = set(pa['endpoints']); key = lambda a, s, r: '%s_s%d_%s' % (a, s, ('%.0e' % r))
        twoS = {arm: fit({s: {r: D[arm, s, r]['strict'] for r in r4 if key(arm, 17, r) in inp and key(arm, 29, r) in inp} for s in (17, 29)}, lq) for arm in 'LPR'}
        con2s = {p: contrast(twoS[p[0]][0], twoS[p[1]][0], lq) for p in con2}
        later = sorted(key(a, s, r) for (a, s, r) in D if key(a, s, r) not in inp)
        print('  snapshot %s lists %d endpoints; published since: %s' % (snaps[-1].parent.name, len(inp), later or 'none'))
        for p, c in con2s.items(): print('      %-2s - %-2s  %s   (two seeds, on the snapshot inputs: %s / %s)' % (p[0], p[1], show(c), twoS[p[0]][2], twoS[p[1]][2]))
        # the published analysis also carries fixed-rate contrasts and contrasts at the rate picked on the whole test (descriptive): redo those too
        pairs5 = (('P', 'L'), ('P', 'R'), ('R', 'L'), ('S4', 'P'), ('S4', 'L')); m17 = ms['seed17']; m2 = ms.get('two_seed_common_rates', {}); nm = lambda p: '%s_minus_%s' % p; n_cmp = 0
        tab2 = lambda arm, r: {s: D[arm, s, r]['strict'] for s in (17, 29)}; both = lambda arm, r: key(arm, 17, r) in inp and key(arm, 29, r) in inp
        extra = {}
        for r in r4:
            for p in pairs5:
                if (p[0], 17, r) in D and (p[1], 17, r) in D: extra['seed 17 fixed %.0e' % r, p] = (contrast({17: D[p[0], 17, r]['strict']}, {17: D[p[1], 17, r]['strict']}, lq), m17['fixed_rate_contrasts'].get('%.0e' % r, {}).get(nm(p)))
                if p[0] in 'LPR' and p[1] in 'LPR' and both(p[0], r) and both(p[1], r): extra['two seeds fixed %.0e' % r, p] = (contrast(tab2(p[0], r), tab2(p[1], r), lq), m2.get('fixed_rate_contrasts', {}).get('%.0e' % r, {}).get(nm(p)))
        for p in pairs5:
            extra['seed 17 whole-test rate', p] = (contrast({17: D[p[0], 17, ft[p[0]][1][2]]['strict']}, {17: D[p[1], 17, ft[p[1]][1][2]]['strict']}, lq), m17['full_test_selected_contrasts_descriptive'].get(nm(p)))
            if p[0] in 'LPR' and p[1] in 'LPR': extra['two seeds whole-test rate', p] = (contrast(tab2(p[0], twoS[p[0]][1][2]), tab2(p[1], twoS[p[1]][1][2]), lq), m2.get('full_test_selected_contrasts_descriptive', {}).get(nm(p)))
        for (lab_, p), (c, t) in extra.items():
            if lab_.startswith('two seeds'): print('      %-2s - %-2s  %s   (%s)' % (p[0], p[1], show(c), lab_))
            if t is None: dif.append((lab_, p, 'not in the published analysis')); continue
            n_cmp += 1
            if max(abs(c['point'] - t['delta_pp']), abs(c['lo'] - t['lower95_pp']), abs(c['hi'] - t['upper95_pp'])) > 1e-9 or c['cls'] != t['classification']: dif.append((lab_, p, show(c), t['delta_pp'], t['lower95_pp'], t['upper95_pp'], t['classification']))
        print('  fixed-rate and whole-test-rate contrasts compared with the published analysis: %d' % n_cmp)
        for lab_, mine, theirs in (('seed 17', con, ms['seed17']['crossfit_contrasts']), ('two seeds', con2s, ms.get('two_seed_common_rates', {}).get('crossfit_contrasts', {}))):
            for p, c in mine.items():
                t = theirs.get('%s_minus_%s' % p)
                if t is None: continue
                gap = max(abs(c['point'] - t['delta_pp']), abs(c['lo'] - t['lower95_pp']), abs(c['hi'] - t['upper95_pp']))
                if gap > 1e-9 or c['cls'] != t['classification']: dif.append((lab_, p, show(c), t['delta_pp'], t['lower95_pp'], t['upper95_pp'], t['classification']))
        same = {k: (pred[k], pp.get(k)) for k in pred if pp.get(k) is not None and pred[k] != pp[k]}
        print('  compared with published %s: predictions differ %s; contrasts differ %s; published seed-29 selection %s' % (snaps[-1].parent.name, same or 'none', dif or 'none', {a: v['selected_seed29_rate'] for a, v in pa['conditional'].items()}))
for name_, cond_, fn_ in (('H5', have['h5'] == 24, _h5), ('F1', have['f1'] == 6, _f1), ('T2', have['t2'] == 8, _t2), ('M1', have['m1'] >= 12, _m1), ('B4', n_b4 == 11, _b4)):
    if cond_:
        try: fn_()
        except Exception as e_:
            import traceback; print('\n%s: analysis error %r' % (name_, e_)); traceback.print_exc(limit=2)
for blk, pred in out.items():
    if blk in pubs: print('\n%s predictions equal the published analysis: %s' % (blk.upper(), pred == pubs[blk]['predictions']), {k: (pred[k], pubs[blk]['predictions'].get(k)) for k in pred if pred[k] != pubs[blk]['predictions'].get(k)})
if len(sys.argv) > 2: json.dump({'predictions': out, 'cells': dict(have), 'b4_fixed': n_b4}, open(sys.argv[2], 'w'), indent=1)
