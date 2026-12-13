"""Independent analysis of the Addendum 8 blocks (M2, E2, L2, S5) from the published evidence.

Usage: python audit_a8_blocks.py SRC [OUT.json]
Every block is reported as far as it has been published; a prediction is decided only when all the cells it needs are in.
The analysis is my own implementation of Addendum 8 section 3 (which keeps Addendum 6 section 4 and Addendum 7 section 3):
odd/even cross-fitted learning-rate selection with ties to the lower rate, per-question seed means, paired bootstrap with
10,000 resamples (PCG64 seed 20261111, numpy 2.5.4). Where the execution side has published an analysis, contrasts and
prediction decisions are compared with it.
"""
import json, re, sys, zipfile
from collections import Counter
from pathlib import Path
import numpy as np

SRC = Path(sys.argv[1]); REP = SRC / 'reports/p012_20261111'
A6, A7, RES = REP / 'amendment11_addendum6_results_v1', REP / 'amendment11_addendum7_results_v1', REP / 'amendment11_addendum8_results_v1'
J = lambda p: json.loads(Path(p).read_bytes())
LAB = {(512, 1, 2): 'L', (4096, 1, 2): 'P', (512, 8, 2): 'K8', (512, 1, 16): 'R'}; SH = ('L', 'P', 'K8', 'R')
LR = {'3em07': 3e-7, '1em06': 1e-6, '3em06': 3e-6, '3em05': 3e-5, '1em05': 1e-5}
LI, LB, Q, S05, S3 = 'llama_instruct', 'llama_base', 'qwen_instruct', 'qwen_05b_instruct', 'qwen_3b_instruct'
PAIRS = (('P', 'L'), ('P', 'K8'), ('P', 'R'), ('L', 'R'), ('K8', 'R'))
out = {'predictions': {}, 'progress': {}, 'compared': {}}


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
acc = lambda v: 100 * sum(v.values()) / len(v)
show = lambda c: '%+.2f [%+.2f, %+.2f] %s' % (c['point'], c['lo'], c['hi'], c['cls']) + ('' if len(c['per_seed']) == 1 else '  (per seed %s)' % ', '.join('%+.2f' % x for x in c['per_seed']))
def same(c, t): return t is not None and max(abs(c['point'] - t['delta_pp']), abs(c['lo'] - t['lower95_pp']), abs(c['hi'] - t['upper95_pp'])) <= 1e-9 and c['cls'] == t['classification']

def find_contrasts(node, path=()):
    """Every published contrast in an analysis file, with the path that leads to it."""
    if isinstance(node, dict):
        if {'delta_pp', 'lower95_pp', 'upper95_pp', 'classification'} <= set(node): yield path, node
        else:
            for k, v in node.items(): yield from find_contrasts(v, path + (str(k),))

def published(block_dir_names):
    """Analysis files the execution side has published for a block (searched by directory name), newest snapshot last."""
    hits = []
    for f in sorted(RES.rglob('ANALYSIS*.json')):
        if any(n in f.relative_to(RES).as_posix().lower() for n in block_dir_names): hits.append(f)
    return hits

def compare(tag, mine, files, key):
    """mine: {label: contrast}; key(path) -> label or None. Reports how many of my contrasts are found identical in the published files."""
    if not files: return
    for f in files:
        theirs = {}
        for path, node in find_contrasts(J(f)):
            k = key(path)
            if k is not None: theirs[k] = node
        hit = [k for k in mine if k in theirs]; dif = [(k, show(mine[k]), theirs[k]['delta_pp'], theirs[k]['lower95_pp'], theirs[k]['upper95_pp'], theirs[k]['classification']) for k in hit if not same(mine[k], theirs[k])]
        print('  compared with published %s: %d of my %d contrasts found there, differ: %s' % (f.relative_to(RES), len(hit), len(mine), dif or 'none'))
        out['compared'][tag + ':' + str(f.relative_to(RES))] = {'found': len(hit), 'mine': len(mine), 'differ': len(dif)}

def compare_predictions(tag, pred, files):
    for f in files:
        d = J(f); pp = d.get('predictions') if isinstance(d, dict) else None
        if isinstance(pp, dict):
            pp = {k: (v.get('holds', v.get('decision', v)) if isinstance(v, dict) else v) for k, v in pp.items()}
            dif = {k: (pred[k], pp.get(k)) for k in pred if k in pp and pred[k] != pp[k]}
            print('  prediction decisions compared with published %s: %d in common, differ: %s' % (f.relative_to(RES), sum(k in pp for k in pred), dif or 'none'))
            out['compared'][tag + ':predictions:' + str(f.relative_to(RES))] = {'common': sum(k in pp for k in pred), 'differ': len(dif)}

# ---------------------------------------------------------------- load: earlier GSM8K (Addendum 6), MATH seed 17 (Addendum 7), Addendum 8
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
    G['gsm8k', p[1], LAB[p[2]], p[4], p[3]] = lab
for n, v in idx6.items():
    p = name6(n)
    if p and p[2] in LAB and 'sampled' in v: S['gsm8k', p[1], LAB[p[2]], p[4], p[3]] = sampled_fracs(A6 / v['sampled']['archive'])
for n, row in J(A7 / 'INDEX.json')['endpoints'].items():
    m = re.fullmatch(r'm1_(llama_instruct|qwen_instruct)_math_p(\d+)_k(\d+)_e(\d+)(?:_lr(\w+?))?_s17', n)
    if not m or row['status'] != 'accepted': continue
    ids, g = greedy_labels(A7 / row['evidence']['greedy']['archive']); order_m = order_m or ids; assert ids == order_m
    G['math', m[1], LAB[int(m[2]), int(m[3]), int(m[4])], 17, LR.get(m[5], 1e-5)] = g
for n, v in J(REP / 'amendment11_addendum7_review_b_v1/SOURCES.json')['greedy'].items():   # Qwen MATH L and P at 1e-5, seed 17, from the main grid
    ids, g = greedy_labels(REP / v['archive']); assert ids == order_m
    G['math', Q, 'L' if '_p512_' in n else 'P', 17, 1e-5] = g
idx8 = J(RES / 'INDEX.json')['endpoints'] if (RES / 'INDEX.json').exists() else {}
E = {}; U = {}; T = {}; have = Counter()
for n, row in idx8.items():
    m = re.fullmatch(r'(m2|e2|s5)_(llama_instruct|llama_base|qwen_instruct|qwen_05b_instruct|qwen_3b_instruct)_(gsm8k|math)_(?:base|p(\d+)_k(\d+)_e(\d+)(?:_lr(\w+?))?)_s(\d+)', n)
    if row['status'] != 'accepted': continue
    grp, model, task, seed = m[1], m[2], m[3], int(m[8]); ids, g = greedy_labels(RES / row['evidence']['greedy']['archive'])
    assert ids == (order if task == 'gsm8k' else order_m); have[grp, model, task] += 1
    if m[4] is None: U[model] = g; continue
    shape = (int(m[4]), int(m[5]), int(m[6])); lr = LR.get(m[7], 1e-5)
    if grp == 'e2': E[task, model, shape[2]] = (lr, g)
    else:
        G[task, model, LAB[shape], seed, lr] = g
        if 'sampled' in row['evidence']: S[task, model, LAB[shape], seed, lr] = sampled_fracs(RES / row['evidence']['sampled']['archive'])
    if grp == 's5':
        z = zipfile.ZipFile(RES / row['evidence']['greedy']['archive']); r1 = json.loads(z.read('RESULTS.json')); t = [json.loads(z.read('training/TIMING.json'))['wall_seconds'], r1['evaluation_wall_seconds_including_scoring']]
        if 'sampled' in row['evidence']: t.append(json.loads(zipfile.ZipFile(RES / row['evidence']['sampled']['archive']).read('RESULTS.json'))['evaluation_wall_seconds_including_scoring'])
        T[model, LAB[shape], lr] = t

# ---------------------------------------------------------------- M2
def _m2():
    print('\n=== M2: MATH, second seed (candidates 1e-6 and 3e-6; greedy, 5,000 questions) ===')
    con = {}; near = 0; n29 = 0; mine_all = {}
    for m in (LI, Q):
        got = [(l, r) for l in SH for r in (1e-6, 3e-6) if ('math', m, l, 29, r) in G]; n29 += len(got)
        print('  %s: %d of 8 seed-29 cells published' % (m, len(got)))
        for l in SH:
            cells = []
            for r in (1e-6, 3e-6):
                a17 = acc(G['math', m, l, 17, r]); a29 = acc(G['math', m, l, 29, r]) if ('math', m, l, 29, r) in G else None
                cells.append('%.0e: %5.2f / %s' % (r, a17, '%5.2f (%+.2f)' % (a29, a29 - a17) if a29 is not None else '  -  '))
                if a29 is not None: near += abs(sum(G['math', m, l, 29, r].values()) - sum(G['math', m, l, 17, r].values())) <= 100
            print('    %-2s seed 17 / seed 29   ' % l + '   '.join(cells) + '      1e-05 (seed 17 only): %5.2f' % acc(G['math', m, l, 17, 1e-5]))
        if len(got) < 8: continue
        ft = {l: fit({s: {r: G['math', m, l, s, r] for r in (1e-6, 3e-6)} for s in (17, 29)}, order_m) for l in SH}
        con[m] = {p: contrast(ft[p[0]][0], ft[p[1]][0], order_m) for p in PAIRS}
        print('    selected rates (for even half, for odd half, whole test): %s' % {l: ft[l][1] for l in SH})
        for p, c in con[m].items(): print('      %-2s - %-2s  %s   (two seeds, each at its own best rate)' % (p[0], p[1], show(c))); mine_all[m, 'crossfit', p] = c
        for r in (1e-6, 3e-6):
            fx = {p: contrast({s: G['math', m, p[0], s, r] for s in (17, 29)}, {s: G['math', m, p[1], s, r] for s in (17, 29)}, order_m) for p in PAIRS}
            print('      fixed %.0e (two seeds): ' % r + '; '.join('%s-%s %+.2f [%+.2f, %+.2f] %s' % (p[0], p[1], c['point'], c['lo'], c['hi'], c['cls']) for p, c in fx.items()))
            for p, c in fx.items(): mine_all[m, 'fixed %.0e' % r, p] = c
        wh = {p: contrast({s: G['math', m, p[0], s, ft[p[0]][1][2]] for s in (17, 29)}, {s: G['math', m, p[1], s, ft[p[1]][1][2]] for s in (17, 29)}, order_m) for p in PAIRS}
        print('      whole-test rate (two seeds): ' + '; '.join('%s-%s %+.2f [%+.2f, %+.2f] %s' % (p[0], p[1], c['point'], c['lo'], c['hi'], c['cls']) for p, c in wh.items()))
        for p, c in wh.items(): mine_all[m, 'whole', p] = c
        s29 = {l: fit({29: {r: G['math', m, l, 29, r] for r in (1e-6, 3e-6)}}, order_m) for l in SH}
        print('      seed 29 alone: ' + '; '.join('%s-%s %+.2f [%+.2f, %+.2f] %s' % (p[0], p[1], c['point'], c['lo'], c['hi'], c['cls']) for p, c in ((p, contrast(s29[p[0]][0], s29[p[1]][0], order_m)) for p in PAIRS)))
    pred = {}
    eq = lambda c: c['cls'] == 'equivalent'; clear_up = lambda c: c['cls'] == 'clear' and c['point'] > 0
    if LI in con: pred.update({'M2-a': clear_up(con[LI]['L', 'R']), 'M2-b': eq(con[LI]['P', 'L']), 'M2-c': eq(con[LI]['P', 'K8'])})
    if Q in con:
        top = max(sum(G['math', Q, l, 29, r].values()) for l in SH for r in (1e-6, 3e-6))
        pred.update({'M2-d': clear_up(con[Q]['L', 'R']), 'M2-e': eq(con[Q]['P', 'L']), 'M2-h': top <= 2446}); print('    Qwen Instruct best seed-29 cell: %d correct (%.2f%%); untuned 51.92%%' % (top, top / 50))
    if len(con) == 2: pred['M2-f'] = all(clear_up(con[m][k]) for m in (LI, Q) for k in (('P', 'R'), ('K8', 'R'))); pred['M2-g'] = near >= 13
    elif near >= 13: pred['M2-g'] = True
    elif near + (16 - n29) < 13: pred['M2-g'] = False
    print('  cells within 2.0 points of seed 17: %d of %d published (needs 13 of 16)' % (near, n29))
    print('  predictions decided so far:', {k: pred[k] for k in sorted(pred)})
    out['predictions'].update(pred); out['progress']['m2'] = '%d/16' % n29
    files = published(('m2',))
    def key(path):
        m = next((x for x in (LI, Q) if x in path), None); pr = next((tuple(x.split('_minus_')) for x in path if '_minus_' in x), None)
        if not m or not pr: return None
        kind = 'crossfit' if 'crossfit_contrasts' in path else 'whole' if any('full_test' in x for x in path) else next(('fixed ' + x for x in path if re.fullmatch(r'\de-0\d', x)), None) if 'fixed_rate_contrasts' in path else None
        return (m, kind, pr) if kind and not any('seed29' in x or 'seed17' in x or 'single' in x for x in path) else None
    compare('m2', mine_all, files, key); compare_predictions('m2', pred, files)

# ---------------------------------------------------------------- E2 (numeric)
E2 = (('gsm8k', LI, 3e-6), ('gsm8k', LB, 1e-5), ('gsm8k', Q, 3e-6), ('math', LI, 3e-6), ('math', Q, 3e-6))
def _e2():
    print('\n=== E2: epoch ladder at 512 problems, one solution each (seed 17, greedy) ===')
    pts = {}; mine_all = {}; n_in = 0
    for task, m, r in E2:
        od = order if task == 'gsm8k' else order_m
        row = {2: G[task, m, 'L', 17, r], 16: G[task, m, 'R', 17, r]}
        for e in (4, 8):
            if (task, m, e) in E:
                assert E[task, m, e][0] == r; row[e] = E[task, m, e][1]; n_in += 1
        pts[task, m] = row
        line = '  %-5s %-14s lr %.0e   ' % (task, m, r) + '  '.join('E%-2d %s' % (e, ('%5.2f (%d)' % (acc(row[e]), sum(row[e].values()))) if e in row else '   -   ') for e in (2, 4, 8, 16))
        if len(row) == 4:
            c_ = [sum(row[e].values()) for e in (2, 4, 8, 16)]; line += '   strictly decreasing: %s' % all(a > b for a, b in zip(c_, c_[1:]))
        print(line)
        for e in (4, 8):
            if e in row:
                for ref, nm in ((2, 'L'), (16, 'R')):
                    c = contrast({17: row[e]}, {17: row[ref]}, od); mine_all[task, m, 'E%d' % e, nm] = c
                print('        E%d - L  %s    E%d - R  %s' % (e, show(mine_all[task, m, 'E%d' % e, 'L']), e, show(mine_all[task, m, 'E%d' % e, 'R'])))
    pred = {}; cnt = lambda t, m, e: sum(pts[t, m][e].values())
    full = lambda t, m: len(pts[t, m]) == 4; dec = lambda t, m: all(cnt(t, m, a) > cnt(t, m, b) for a, b in ((2, 4), (4, 8), (8, 16)))
    if full('math', LI): pred['E2-a'] = dec('math', LI)
    if full('math', Q): pred['E2-b'] = dec('math', Q)
    if all(4 in pts['math', m] for m in (LI, Q)): pred['E2-c'] = all(cnt('math', m, 2) - cnt('math', m, 4) >= 75 for m in (LI, Q))
    gs = [(m, e) for m in (LI, LB, Q) for e in (4, 8) if e in pts['gsm8k', m]]; close = sum(abs(cnt('gsm8k', m, e) - cnt('gsm8k', m, 2)) <= 39 for m, e in gs)
    if len(gs) == 6 or close >= 5 or close + (6 - len(gs)) < 5: pred['E2-g'] = close >= 5
    print('  GSM8K new cells within 3 points of L at the same rate: %d of %d published (needs 5 of 6)' % (close, len(gs)))
    print('  predictions decided so far (numeric):', {k: pred[k] for k in sorted(pred)})
    out['predictions'].update(pred); out['progress']['e2_numeric'] = '%d/10' % n_in
    files = [f for f in published(('e2',)) if 'logiqa' not in f.as_posix()]
    def key(path):
        t = next((x for x in ('gsm8k', 'math') if x in path), None); m = next((x for x in (LI, LB, Q) if x in path), None)
        pr = next((re.fullmatch(r'E(\d+)_minus_(L|R)', x) for x in path if re.fullmatch(r'E(\d+)_minus_(L|R)', x)), None)
        return (t, m, 'E' + pr[1], pr[2]) if t and m and pr else None
    compare('e2', mine_all, files, key); compare_predictions('e2', pred, files)

# ---------------------------------------------------------------- LogiQA: Qwen history, Llama cells, Qwen ladder
def choice_file(raw):
    rows = [json.loads(l) for l in raw.splitlines()]; done = lambda r: r['recognition_category'] != 'length_limit'
    strict = {r['id']: done(r) and r['strict_prediction'] == r['gold'] for r in rows}
    tol = {r['id']: strict[r['id']] or (done(r) and r['recognition_category'] in ('explicit_letter', 'exact_option_text') and r['recognized_letter'] == r['gold']) for r in rows}
    fin = [r for r in rows if done(r)]; valid = [r for r in fin if r['recognition_category'] == 'valid_box']; top = Counter(r['strict_prediction'] for r in valid).most_common(1)
    gate = dict(finished=100 * len(fin) / len(rows), valid=100 * len(valid) / max(1, len(fin)), strict=100 * sum(strict.values()) / len(rows), top=100 * top[0][1] / max(1, len(valid)) if top else 0.0)
    gate['pass'] = gate['finished'] >= 80 and gate['valid'] >= 95 and gate['strict'] >= 30 and gate['top'] <= 45
    return dict(strict=strict, tolerant=tol, capped=sum(not done(r) for r in rows), ids=[r['id'] for r in rows], gate=gate)
D = {}
b5 = REP / 'amendment11_b3_addendum5_v1'; tm = J(b5 / 'seed17/TOKEN_MANIFEST.json')
for arm in ('L', 'P', 'R'):
    D[Q, arm, 17, 1e-5] = choice_file((b5 / 'seed17' / tm[arm]['file']).read_bytes()); D[Q, arm, 29, 1e-5] = choice_file((b5 / 'seed29' / f'{arm}_choices.jsonl').read_bytes())
for n, row in J(A7 / 'b4/INDEX.json')['endpoints'].items():
    m = re.fullmatch(r'b4_qwen_(l|p|r|s4)_lr(\w+)_s(\d+)', n)
    if row['status'] == 'accepted' and m[1] != 's4': D[Q, m[1].upper(), int(m[3]), LR[m[2]]] = choice_file((A7 / 'b4' / row['evidence']['choices']['archive']).read_bytes())
idl = J(RES / 'logiqa/INDEX.json')['endpoints'] if (RES / 'logiqa/INDEX.json').exists() else {}
for n, row in idl.items():
    m = re.fullmatch(r'(l2_llama3|e2_qwen)_logiqa_(l|p|r|e4|e8)_lr(\w+)_s(\d+)', n)
    if row['status'] == 'accepted': D[LI if m[1] == 'l2_llama3' else Q, m[2].upper(), int(m[4]), LR[m[3]]] = choice_file((RES / 'logiqa' / row['evidence']['choices']['archive']).read_bytes())
lq = D[Q, 'L', 17, 1e-5]['ids']; R3 = (3e-6, 1e-5, 3e-5); LP = (('P', 'L'), ('P', 'R'), ('R', 'L'))
cnt = lambda k: sum(D[k]['strict'].values())

def _e2_logiqa():
    print('\n=== E2 on LogiQA: Qwen Instruct at 1e-5, seed 17 (strict) ===')
    L_, R_, P_ = cnt((Q, 'L', 17, 1e-5)), cnt((Q, 'R', 17, 1e-5)), cnt((Q, 'P', 17, 1e-5)); got = {e: cnt((Q, e, 17, 1e-5)) for e in ('E4', 'E8') if (Q, e, 17, 1e-5) in D}
    print('  L (2 epochs) %d (%.2f%%)   E4 %s   E8 %s   R (16 epochs) %d (%.2f%%)   P at 1e-5 %d (%.2f%%)' % (
        L_, L_ / 15.72, *(('%d (%.2f%%), at limit %d' % (got[e], got[e] / 15.72, D[Q, e, 17, 1e-5]['capped'])) if e in got else '-' for e in ('E4', 'E8')), R_, R_ / 15.72, P_, P_ / 15.72))
    mine_all = {}
    for e in got:
        for ref in ('L', 'R'):
            mine_all[e, ref] = contrast({17: D[Q, e, 17, 1e-5]['strict']}, {17: D[Q, ref, 17, 1e-5]['strict']}, lq)
        print('      %s - L  %s    %s - R  %s' % (e, show(mine_all[e, 'L']), e, show(mine_all[e, 'R'])))
    pred = {}
    if len(got) == 2: pred = {'E2-d': min(got.values()) >= L_, 'E2-e': got['E8'] - L_ >= 32, 'E2-f': max(got.values()) <= P_}
    elif 'E8' in got: pred['E2-e'] = got['E8'] - L_ >= 32
    if got and min(got.values()) < L_: pred['E2-d'] = False
    if got and max(got.values()) > P_: pred['E2-f'] = False
    print('  predictions decided so far (LogiQA ladder):', pred); out['predictions'].update(pred); out['progress']['e2_logiqa'] = '%d/2' % len(got)
    files = [f for f in published(('e2',)) if 'logiqa' in f.as_posix()]
    def key(path):
        pr = next((re.fullmatch(r'(E\d)_minus_(L|R)', x) for x in path if re.fullmatch(r'(E\d)_minus_(L|R)', x)), None)
        return (pr[1], pr[2]) if pr and 'strict' in path else None
    compare('e2_logiqa', mine_all, files, key); compare_predictions('e2_logiqa', pred, files)

def _l2():
    cells = sorted(k for k in D if k[0] == LI); print('\n=== L2: LogiQA, Llama-3.2-1B-Instruct (strict) — %d cells published ===' % len(cells))
    if not cells: return
    for arm in 'LPR':
        row = []
        for s in (17, 29):
            for r in R3:
                if (LI, arm, s, r) in D: row.append('s%d %.0e: %5.2f%% (%d; at limit %d; tolerant %d)   [Qwen %s]' % (s, r, cnt((LI, arm, s, r)) / 15.72, cnt((LI, arm, s, r)), D[LI, arm, s, r]['capped'], sum(D[LI, arm, s, r]['tolerant'].values()),
                                                       '%.2f%%' % (cnt((Q, arm, s, r)) / 15.72) if (Q, arm, s, r) in D else '-'))
        print('    %-2s ' % arm + ' | '.join(row) if row else '    %-2s -' % arm)
    pred = {}
    if (LI, 'P', 17, 1e-5) not in D: print('  the P cell at 1e-5 is not in yet: the continuation conditions are undecided'); out['progress']['l2'] = '%d cells, gate pending' % len(cells); return
    g = D[LI, 'P', 17, 1e-5]['gate']; pred['L2-0'] = g['pass']
    print('  continuation conditions on P at 1e-5: finished %.2f%% (>=80), valid box among finished %.2f%% (>=95), strict %.2f%% (>=30), most frequent letter %.2f%% (<=45) -> %s' % (g['finished'], g['valid'], g['strict'], g['top'], 'all four hold' if g['pass'] else 'NOT all hold: L2 stops here'))
    later = [k for k in cells if not (k[2] == 17 and k[3] == 1e-5 and k[1] in 'LP')]
    if not g['pass'] and later: print('  !! cells were run after a failed gate:', later)
    s17 = {a: [r for r in R3 if (LI, a, 17, r) in D] for a in 'LPR'}; mine_all = {}
    if g['pass'] and all(len(v) == 3 for v in s17.values()):
        ft = {a: fit({17: {r: D[LI, a, 17, r]['strict'] for r in R3}}, lq) for a in 'LPR'}; con = {p: contrast(ft[p[0]][0], ft[p[1]][0], lq) for p in LP}
        best = {a: min(R3, key=lambda r: (-cnt((LI, a, 17, r)), r)) for a in 'LPR'}
        print('    selected rates (even, odd, whole test): %s; best on the whole test (ties to the lower rate): %s' % ({a: ft[a][1] for a in 'LPR'}, best))
        for p, c in con.items(): print('      %-2s - %-2s  %s   (seed 17, each at its own best rate)' % (p[0], p[1], show(c))); mine_all['strict', 'seed17', 'crossfit', p] = c
        for r in R3:
            fx = {p: contrast({17: D[LI, p[0], 17, r]['strict']}, {17: D[LI, p[1], 17, r]['strict']}, lq) for p in LP}
            print('      fixed %.0e: ' % r + '; '.join('%s-%s %+.2f [%+.2f, %+.2f] %s' % (p[0], p[1], c['point'], c['lo'], c['hi'], c['cls']) for p, c in fx.items()))
            for p, c in fx.items(): mine_all['strict', 'seed17', 'fixed %.0e' % r, p] = c
        ftt = {a: fit({17: {r: D[LI, a, 17, r]['tolerant'] for r in R3}}, lq) for a in 'LPR'}
        for p in LP: mine_all['tolerant', 'seed17', 'crossfit', p] = contrast(ftt[p[0]][0], ftt[p[1]][0], lq)
        print('      tolerant scoring, each at its own best rate: ' + '; '.join('%s-%s %+.2f [%+.2f, %+.2f] %s' % (p[0], p[1], c['point'], c['lo'], c['hi'], c['cls']) for p, c in ((p, mine_all['tolerant', 'seed17', 'crossfit', p]) for p in LP)))
        pred.update({'L2-a': up(con['P', 'L']), 'L2-b': up(con['P', 'R']), 'L2-c': con['R', 'L']['point'] > 0, 'L2-d': best['P'] in (1e-5, 3e-5),
                     'L2-e': all(cnt((LI, a, 17, r)) < cnt((Q, a, 17, r)) for a in 'LPR' for r in R3), 'L2-f': D[LI, 'L', 17, 1e-5]['capped'] >= D[LI, 'P', 17, 1e-5]['capped']})
        need = [(a, best[a]) for a in 'LPR' if (LI, a, 29, best[a]) not in D]; wrong = [k for k in cells if k[2] == 29 and k[3] != best[k[1]]]
        print('    seed-29 rates by the rule: %s; still to run: %s%s' % (best, need or 'none', ('; !! seed-29 cells at other rates: %s' % wrong) if wrong else ''))
        if not need:
            two = {a: fit({s: {best[a]: D[LI, a, s, best[a]]['strict']} for s in (17, 29)}, lq) for a in 'LPR'}
            for p in LP:
                c = contrast(two[p[0]][0], two[p[1]][0], lq); mine_all['strict', 'two', 'crossfit', p] = c
                print('      %-2s - %-2s  %s   (two seeds, at the rate both seeds have)' % (p[0], p[1], show(c)))
    elif g['pass']:
        if (LI, 'L', 17, 1e-5) in D:
            pred['L2-f'] = D[LI, 'L', 17, 1e-5]['capped'] >= D[LI, 'P', 17, 1e-5]['capped']
            c = contrast({17: D[LI, 'P', 17, 1e-5]['strict']}, {17: D[LI, 'L', 17, 1e-5]['strict']}, lq); print('      P - L at 1e-5 alone (not the registered comparison): %s' % show(c))
            if all(len(v) <= 1 for v in s17.values()):   # with one rate per arm the cross-fitted, fixed-rate and whole-test views coincide; compare them with the published step analysis
                ct = contrast({17: D[LI, 'P', 17, 1e-5]['tolerant']}, {17: D[LI, 'L', 17, 1e-5]['tolerant']}, lq)
                for met_, c_ in (('strict', c), ('tolerant', ct)):
                    for kind_ in ('crossfit', 'fixed 1e-05', 'whole'): mine_all[met_, 'seed17', kind_, ('P', 'L')] = c_
        if any(cnt((LI, a, 17, r)) >= cnt((Q, a, 17, r)) for a in 'LPR' for r in s17[a]): pred['L2-e'] = False
        print('    seed-17 cells in: %s (the comparisons need all nine)' % s17)
    print('  predictions decided so far:', {k: pred[k] for k in sorted(pred)}); out['predictions'].update(pred); out['progress']['l2'] = '%d cells' % len(cells)
    files = published(('l2_',))
    def key(path):
        pr = next((tuple(x.split('_minus_')) for x in path if '_minus_' in x and not x.startswith('E')), None); met = next((x for x in ('strict', 'tolerant') if x in path), None)
        if not pr or not met: return None
        view = 'two' if any('two_seed' in x for x in path) else 'seed17' if 'seed17' in path else None
        kind = 'crossfit' if 'crossfit_contrasts' in path else 'whole' if any('full_test' in x for x in path) else next(('fixed ' + x for x in path if re.fullmatch(r'\de-0\d', x)), None) if 'fixed_rate_contrasts' in path else None
        return (met, view, kind, pr) if view and kind else None
    latest = sorted(files, key=lambda f: len(J(f).get('endpoints', {})))[-1:]   # earlier step files are snapshots; they are compared below on their own endpoints
    compare('l2', mine_all, latest, key); compare_predictions('l2', pred, latest)
    # every published step analysis is a snapshot: redo it on exactly the endpoints it lists and compare all of its contrasts
    for f in files:
        pa = J(f); eps = [re.fullmatch(r'([LPR])_s(\d+)_(\de-0\d)', k) for k in pa.get('endpoints', {})]
        if not eps or not all(eps): continue
        have_ = {(m[1], int(m[2]), float(m[3])) for m in eps}; snap = {}
        for met_ in ('strict', 'tolerant'):
            tabs = {a_: {r: D[LI, a_, 17, r][met_] for (x, s_, r) in have_ if x == a_ and s_ == 17} for a_ in 'LPR'}; arms_ = [a_ for a_ in 'LPR' if tabs[a_]]
            ft_ = {a_: fit({17: tabs[a_]}, lq) for a_ in arms_}
            for p_ in LP:
                if p_[0] in ft_ and p_[1] in ft_:
                    snap[met_, 'seed17', 'crossfit', p_] = contrast(ft_[p_[0]][0], ft_[p_[1]][0], lq)
                    snap[met_, 'seed17', 'whole', p_] = contrast({17: tabs[p_[0]][ft_[p_[0]][1][2]]}, {17: tabs[p_[1]][ft_[p_[1]][1][2]]}, lq)
                    for r in sorted(set(tabs[p_[0]]) & set(tabs[p_[1]])): snap[met_, 'seed17', 'fixed %.0e' % r, p_] = contrast({17: tabs[p_[0]][r]}, {17: tabs[p_[1]][r]}, lq)
            two_ = {a_: sorted(r for (x, s_, r) in have_ if x == a_ and s_ == 29 and (a_, 17, r) in have_) for a_ in 'LPR'}
            if all(two_[a_] for a_ in 'LPR'):
                f2_ = {a_: fit({s_: {r: D[LI, a_, s_, r][met_] for r in two_[a_]} for s_ in (17, 29)}, lq) for a_ in 'LPR'}
                for p_ in LP:
                    snap[met_, 'two', 'crossfit', p_] = contrast(f2_[p_[0]][0], f2_[p_[1]][0], lq)
                    snap[met_, 'two', 'whole', p_] = contrast({s_: D[LI, p_[0], s_, f2_[p_[0]][1][2]][met_] for s_ in (17, 29)}, {s_: D[LI, p_[1], s_, f2_[p_[1]][1][2]][met_] for s_ in (17, 29)}, lq)
                    for r in sorted(set(two_[p_[0]]) & set(two_[p_[1]])): snap[met_, 'two', 'fixed %.0e' % r, p_] = contrast({s_: D[LI, p_[0], s_, r][met_] for s_ in (17, 29)}, {s_: D[LI, p_[1], s_, r][met_] for s_ in (17, 29)}, lq)
        theirs = {key(path): node for path, node in find_contrasts(pa) if key(path) is not None}
        dif = [(k, show(snap[k]), theirs[k]['delta_pp'], theirs[k]['classification']) for k in snap if k in theirs and not same(snap[k], theirs[k])]
        miss = [k for k in theirs if k not in snap]
        print('  snapshot %s (%d endpoints): %d published contrasts, %d recomputed on the same endpoints, differ: %s%s' % (f.relative_to(RES), len(have_), len(theirs), sum(k in theirs for k in snap), dif or 'none', ('; not recomputed: %s' % miss) if miss else ''))
        out['compared']['l2_snapshot:' + str(f.relative_to(RES))] = {'published': len(theirs), 'recomputed': sum(k in theirs for k in snap), 'differ': len(dif), 'not_recomputed': len(miss)}

# ---------------------------------------------------------------- S5
def _s5():
    print('\n=== S5: Qwen2.5 0.5B and 3B on GSM8K (seed 17; greedy, sampled in brackets) ===')
    res = {}; pred = {}; mine_all = {}
    qr = sorted({k[4] for k in G if k[:2] == ('gsm8k', Q) and k[3] == 17})
    ref_tab = {l: {r: G['gsm8k', Q, l, 17, r] for r in qr if ('gsm8k', Q, l, 17, r) in G} for l in SH}
    ref3 = {l: fit({17: {r: v for r, v in ref_tab[l].items() if r in (1e-6, 3e-6, 1e-5)}}, order) for l in SH}; mid = contrast(ref3['P'][0], ref3['L'][0], order)
    print('  1.5B reference (Qwen2.5-1.5B-Instruct, seed 17, rates 1e-6/3e-6/1e-5): P - L %s' % show(mid))
    for p in PAIRS: print('      1.5B %-2s - %-2s  %s   (greedy; seed 17)' % (p[0], p[1], show(contrast(ref3[p[0]][0], ref3[p[1]][0], order))))
    print('      1.5B cells (greedy): ' + '; '.join('%s %s' % (l, ' '.join('%.0e: %.2f' % (r, acc(G['gsm8k', Q, l, 17, r])) for r in (1e-6, 3e-6, 1e-5))) for l in SH) + '; sampled seed-17 cells available: %d of 12' % sum(('gsm8k', Q, l, 17, r) in S for l in SH for r in (1e-6, 3e-6, 1e-5)))
    for m, edge, extra, base_rates in ((S05, 1e-5, 3e-5, (1e-6, 3e-6, 1e-5)), (S3, 1e-6, 3e-7, (1e-6, 3e-6, 1e-5))):
        cells = {l: sorted(r for r in (3e-7, 1e-6, 3e-6, 1e-5, 3e-5) if ('gsm8k', m, l, 17, r) in G) for l in SH}; n = sum(len(v) for v in cells.values())
        print('  %s: %d fits published; untuned greedy %s' % (m, n, ('%.2f%% (%d)' % (acc(U[m]), sum(U[m].values()))) if m in U else 'not in yet'))
        if m in U:
            if m == S05 and acc(U[m]) >= 45: pred['S5-j'] = False
            if m == S3 and acc(U[m]) <= 65: pred['S5-j'] = False
        for l in SH:
            if cells[l]: print('    %-2s ' % l + '  '.join('%.0e: %5.2f [%s]' % (r, acc(G['gsm8k', m, l, 17, r]), ('%5.2f' % acc(S['gsm8k', m, l, 17, r])) if ('gsm8k', m, l, 17, r) in S else '  -  ') for r in cells[l]))
        slow = None
        if m == S3 and (S3, 'P', 3e-6) in T and len(T[S3, 'P', 3e-6]) == 3:
            t = T[S3, 'P', 3e-6]; slow = sum(t) > 3000
            print('    3B time rule on P at 3e-6: training %.0f s + greedy %.0f s + sampled %.0f s = %.0f s (limit 3,000) -> %s' % (*t, sum(t), 'restricted to 1e-6 and 3e-6' if slow else 'all three rates'))
        rates = tuple(r for r in base_rates if not (m == S3 and slow and r == 1e-5))
        if m == S3 and slow is None and n: print('    (the 3B time rule is undecided until P at 3e-6 has its sampled evaluation)')
        done = (m != S3 or slow is not None) and all(all(r in cells[l] for r in rates) for l in SH)
        opens = {}
        if done:
            for l in ('P', 'R'):
                c = {r: sum(G['gsm8k', m, l, 17, r].values()) for r in rates}
                opens[l] = not (m == S3 and slow) and c[edge] > max(v for r, v in c.items() if r != edge)
            wait = [l for l in opens if opens[l] and extra not in cells[l]]; stray = [l for l in SH if extra in cells[l] and not opens.get(l)]
            print('    boundary rule: extra %.0e cell opened for %s; still to run: %s%s' % (extra, [l for l in opens if opens[l]] or 'none', wait or 'none', ('; !! unregistered extra cells: %s' % stray) if stray else ''))
            done = not wait
        unexpected = [(l, r) for l in SH for r in cells[l] if r not in rates and r != extra]
        if unexpected: print('    !! cells outside the admitted rates:', unexpected)
        if not done: continue
        v = {}
        for metric, src in (('greedy', G), ('sampled', S)):
            ft = {l: fit({17: {r: src['gsm8k', m, l, 17, r] for r in cells[l]}}, order) for l in SH}; v[metric] = {p: contrast(ft[p[0]][0], ft[p[1]][0], order) for p in PAIRS}; v[metric + '_sel'] = {l: ft[l][1] for l in SH}
            for p, c in v[metric].items(): mine_all[m, metric, p] = c
        for p in PAIRS: print('      %-2s - %-2s  %s   |  sampled %s' % (p[0], p[1], show(v['greedy'][p]), show(v['sampled'][p])))
        print('    selected rates, greedy (even, odd, whole test): %s' % v['greedy_sel']); res[m] = v
    met = lambda c: c['cls'] == 'threshold_met' and c['point'] > 0
    if S05 in res:
        g = res[S05]['greedy']; pred.update({'S5-a': met(g['P', 'L']), 'S5-b': met(g['P', 'R']), 'S5-c': met(g['K8', 'R'])})
        if g['P', 'L']['point'] <= mid['point']: pred['S5-g'] = False      # the trend needs 0.5B above the 1.5B value
        if g['L', 'R']['cls'] != 'below_threshold': pred['S5-h'] = False   # needs both students below the threshold
        for l in SH:   # descriptive: each allocation at its whole-test best rate against the untuned model
            if m_ := U.get(S05): print('      0.5B %-2s at %.0e minus untuned: %s' % (l, res[S05]['greedy_sel'][l][2], show(contrast({17: G['gsm8k', S05, l, 17, res[S05]['greedy_sel'][l][2]]}, {17: m_}, order))))
    if S3 in res:
        for l in SH:
            if m_ := U.get(S3): print('      3B   %-2s at %.0e minus untuned: %s' % (l, res[S3]['greedy_sel'][l][2], show(contrast({17: G['gsm8k', S3, l, 17, res[S3]['greedy_sel'][l][2]]}, {17: m_}, order))))
        g = res[S3]['greedy']; pred.update({'S5-d': met(g['P', 'R']), 'S5-e': met(g['K8', 'R']), 'S5-f': g['P', 'L']['cls'] == 'below_threshold', 'S5-k': sum(res[S3]['greedy_sel'][l][2] <= 3e-6 for l in SH) >= 3})
    if len(res) == 2:
        g0, g3 = res[S05]['greedy'], res[S3]['greedy']
        pred['S5-g'] = g0['P', 'L']['point'] > mid['point'] > g3['P', 'L']['point']; pred['S5-h'] = all(x['L', 'R']['cls'] == 'below_threshold' for x in (g0, g3))
        pred['S5-i'] = all(met(res[m]['sampled'][p]) == met(res[m]['greedy'][p]) for m, p in ((S05, ('P', 'L')), (S05, ('P', 'R')), (S3, ('P', 'R'))))
    if S05 in U and S3 in U: pred['S5-j'] = acc(U[S05]) < 45 and acc(U[S3]) > 65
    print('  predictions decided so far:', {k: pred[k] for k in sorted(pred)}); out['predictions'].update(pred)
    out['progress']['s5'] = '%d fits, %d untuned' % (sum(1 for k in G if k[0] == 'gsm8k' and k[1] in (S05, S3)), len(U))
    files = published(('s5',))
    def key(path):
        m = next((x for x in (S05, S3) if x in path), None); pr = next((tuple(x.split('_minus_')) for x in path if '_minus_' in x), None); met_ = next((x for x in ('greedy', 'sampled') if x in path), None)
        return (m, met_, pr) if m and pr and met_ and 'crossfit_contrasts' in path else None
    compare('s5', mine_all, files, key); compare_predictions('s5', pred, files)

print('published and accepted (Addendum 8): %s; LogiQA cells %d' % (dict(sorted(('%s %s %s' % k, v) for k, v in have.items())), len(idl)))
for name_, fn_ in (('M2', _m2), ('E2', _e2), ('E2 LogiQA', _e2_logiqa), ('L2', _l2), ('S5', _s5)):
    try: fn_()
    except Exception as e_:
        import traceback; print('\n%s: analysis error %r' % (name_, e_)); traceback.print_exc(limit=3)
if len(sys.argv) > 2: json.dump(out, open(sys.argv[2], 'w'), indent=1)
