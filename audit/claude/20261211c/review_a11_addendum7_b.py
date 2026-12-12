"""Independent CPU pre-review of Addendum 7 packet B (M1, B4, two-device routing) at a given commit.

Usage: python review_a11_addendum7_b.py SRC ADDENDUM_7.md COMMIT OUT.json
  SRC is a checkout of the reviewed commit; run with SRC as the working directory.
Nothing here uses a GPU or loads a model, and no LogiQA source text is read (none is public). Expectations are written
from the text of Addendum 7 (revision 1), not from the tests of the reviewed commit.
"""
import ast, contextlib, hashlib, io, itertools, json, re, subprocess, sys, tempfile, zipfile
from collections import Counter
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

SRC = Path(sys.argv[1]).resolve(); PROTOCOL = Path(sys.argv[2]).read_text()
REP = SRC / 'reports/p012_20261111'; REV = REP / 'amendment11_addendum7_review_b_v1'; REVA = REP / 'amendment11_addendum7_review_a_v1'
import numpy as np
from experiments.p012 import a11_addendum7 as reg, a11_grid as grid, a11_addendum6_run as runner, a11_b4 as b4, a11_logiqa as lq
from operations.p012 import a11_addendum7_analysis as ana, a11_addendum7_exec as entry, a11_addendum7_b4_analysis as b4a, a11_addendum7_b4_exec as b4x
from operations.p012 import a11_addendum6_analysis as prev, a11_gpu_exec as transport

H = lambda b: hashlib.sha256(b).hexdigest()
J = lambda p: json.loads(Path(p).read_bytes())
results = []
def check(tag, cond, extra=''):
    results.append((tag, bool(cond))); print('  [%s] %s %s' % ('ok' if cond else 'FAIL', tag, extra)); return bool(cond)
def member(archive, name):
    with zipfile.ZipFile(REP / archive) as z: return z.read(name)

SH = {'L': (512, 1, 2), 'P': (4096, 1, 2), 'K8': (512, 8, 2), 'R': (512, 1, 16)}
ANCHOR, Q = 'llama_instruct', 'qwen_instruct'
RATES = (1e-6, 3e-6, 1e-5)

# ------------------------------------------------------------------ 1. M1 cells
print('\n[1] M1 cells against the text of Addendum 7')
exp = {}
for m in (ANCHOR, Q):
    for lab, s in SH.items():
        for lr in RATES: exp[m, *s, lr] = 'reuse_b0' if (m == Q and lr == 1e-5 and lab in ('L', 'P')) else 'train'
        exp[m, *s, 3e-5] = 'conditional'
cells = [a for a in reg.registered(grid.Arm) if a.group == 'm1']; got = {}
for a in cells:
    got[a.model, a.p, a.k, a.e, a.lr] = reg.disposition(a, 17)
    try: reg.disposition(a, 29); got['bad', a.name] = 29
    except ValueError: pass
check('32 M1 arms on MATH, device 0, seed 17 only: 22 new fits, 8 conditional slots at 3e-5, 2 reused B0 endpoints (Qwen L and P at 1e-5)',
      got == exp and len(cells) == 32 and all(a.task == 'math' and a.device == 0 and not a.loss_curve and not a.redraw for a in cells) and Counter(exp.values()) == {'train': 22, 'conditional': 8, 'reuse_b0': 2})
check('no M1 arm is in the sampling scope', not any(reg.samples(a) for a in cells))
allarms = grid.arms()
check('names: 70 Addendum 7 arms in all, no collision with the 154 earlier arms', len(allarms) == 154 + 70 and len({a.name for a in reg.registered(grid.Arm)}) == 70)
ok = True; bad = []
for a in cells:
    d = exp[a.model, a.p, a.k, a.e, a.lr]
    for seed, phase in itertools.product((17, 29), ('train', 'greedy', 'sampled')):
        want = seed == 17 and phase != 'sampled' and d != 'reuse_b0'
        try: argv = entry.route(phase, a, seed, 1, 1); g = (argv[1].endswith('a11_gpu_exec.py')) == (phase != 'train') and a.name in argv
        except ValueError: g = False
        if g != want: ok = False; bad.append((a.name, seed, phase))
check('entry routes: training and greedy only at seed 17, never sampled; the two reused B0 endpoints cannot be retrained or re-evaluated', ok, str(bad[:3]))
with patch('experiments.p012.a11_addendum6_run.dispatch', return_value=True) as admit:
    def run(argv):
        n0 = admit.call_count
        with patch('sys.argv', ['grid', *argv]), contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            try: grid.main(); return admit.call_count == n0 + 1
            except SystemExit: return False
    ok = all(run(['check', a.name, '--seed', '17']) and not run(['check', a.name, '--seed', '29']) and not run(['eval', a.name, '--seed', '17', '--sampled']) for a in cells)
check('through the real argument parser: M1 arms pass with seed 17, refuse seed 29 and --sampled', ok)

# ------------------------------------------------------------------ 2. M1 data and recipes
print('\n[2] M1 training files and recipes')
table = re.findall(r'\|\s*(GSM8K|MATH)\s*\|\s*\((\d+),(\d+)\)[^|]*\|\s*[\d,]+\s*\|\s*`([0-9a-f]{64})`', PROTOCOL)
proto = {(int(p), int(k)): h for t, p, k, h in table if t == 'MATH'}
check('the three MATH hashes in the code equal the three in the protocol text', proto == reg.m1.HASHES and len(proto) == 3)
src = J(REV / 'SOURCES.json'); rec = src['training_recipes']
blob = {}
for m in (ANCHOR, Q):
    for lab, (p, k, e) in SH.items(): blob[m, p, k, e] = member(rec[f'{m}/p{p}_k{k}_e{e}']['archive'], 'training/inputs/examples.jsonl')
check('each hash is the training file inside the published main-grid archive of that shape, for both students (L and R share one file)',
      all(H(b) == proto[p, k] for (m, p, k, e), b in blob.items()) and len(rec) == 8)
rows = {k: [json.loads(l) for l in blob[ANCHOR, *SH[k]].splitlines()] for k in SH}; lines = {k: blob[ANCHOR, *SH[k]].splitlines(keepends=True) for k in SH}
par = lambda k: list(dict.fromkeys(r['parent_id'] for r in rows[k]))
check('nesting: L is the first 512 rows of P; the first solution of each K8 problem is the L row; K8 has 8 contiguous rows per problem',
      lines['L'] == lines['P'][:512] and lines['K8'][0::8] == lines['L'] and par('K8') == par('L') and len(rows['K8']) == 4096 and len(rows['P']) == 4096 == len(set(par('P'))))
check('every pinned archive hash in SOURCES.json equals the published file (8 recipes, 2 reused greedy endpoints)',
      all(H((REP / v['archive']).read_bytes()) == v['sha256'] for part in ('training_recipes', 'greedy') for v in src[part].values()) and len(src['greedy']) == 2)
data = J(REV / 'DATA.json')
check('host data receipt lists the same three files (hash, bytes, rows)', data['task'] == 'math' and set(data['files']) == {'p512_k1', 'p4096_k1', 'p512_k8'} and all(
    (data['files'][f'p{p}_k{k}']['sha256'], data['files'][f'p{p}_k{k}']['bytes'], data['files'][f'p{p}_k{k}']['rows']) == (proto[p, k], len(blob[ANCHOR, p, k, 2]), p * k) for p, k in proto))
tmp = tempfile.TemporaryDirectory(); private = Path(tmp.name)
for (p, k) in proto:
    f = private / reg.m1.relative_source('math', p, k); f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(blob[ANCHOR, p, k, 2])
published = {(r['arm'], r['seed']): r for r in J(REV / 'CHECKS.json')['checks']}
ok_rows = ok_diff = ok_dose = True; worst = []
for a in cells:
    row = json.loads(json.dumps(runner.describe(a, 17, private, grid.REPORT, reg)))
    ok_rows &= published.get((a.name, 17)) == row
    ref = rec[f'{a.model}/p{a.p}_k{a.k}_e{a.e}']; man = json.loads(member(ref['archive'], 'training/MANIFEST.json')); oldc = dict(man['config'])
    new = grid.arm_recipe(a, grid.model_spec(a), 17)[1]
    if oldc['output_dir'] != new['output_dir'] and oldc['output_dir'].endswith('/checkpoint'): oldc['output_dir'] = 'checkpoint'
    diff = {k for k in set(oldc) | set(new) if oldc.get(k) != new.get(k)}
    if diff != ({'learning_rate'} if a.lr != 1e-5 else set()): ok_diff = False; worst.append((a.name, sorted(diff)))
    ok_diff &= (oldc['seed'], oldc['data_seed'], oldc['learning_rate'], man['model']['repo'], man['model']['revision']) == (17, 17, 1e-5, grid.MODEL_IDS[a.model], grid.model_spec(a)['revision'])
    ok_diff &= (new['per_device_train_batch_size'], new['gradient_accumulation_steps'], new['lr_scheduler_type'], new['finetuning_type']) == (8, 1, 'cosine', 'full')
    u = a.p * a.k * a.e // 8
    ok_dose &= row['training']['dose']['expected_updates'] == u == (128 if (a.p, a.k, a.e) == SH['L'] else 1024) and row['questions'] == 5000 and row['training']['data']['sha256'] == proto[a.p, a.k]
check('my 32 M1 check rows, regenerated from published archives, equal the published CHECKS.json rows', ok_rows and len(published) == 32)
check('each M1 recipe differs from the original 1e-5, seed-17 main-grid recipe of the same student and shape only in learning rate', ok_diff, str(worst[:3]))
check('doses: L 128 updates, P, K8 and R 1,024; evaluation on 5,000 questions', ok_dose)
from operations.p012.a11_addendum7_evidence import load
order_m, scores_m, info_m = load('m1', grid.REPORT)
check('the two reused Qwen B0 endpoints load through the evidence path with 2,158 (L) and 2,174 (P) correct of 5,000', len(order_m) == 5000 and {k[1]: sum(v.values()) for k, v in scores_m['greedy'].items()} == {'L': 2158, 'P': 2174})

# ------------------------------------------------------------------ 3. packet A cells at this commit
print('\n[3] Packet A cells at this commit')
pubA = {(r['arm'], r['seed']): r for r in J(REVA / 'CHECKS.json')['checks']}
recA = J(REVA / 'SOURCES.json')['training_recipes']
shapesA = {}
for a in reg.registered(grid.Arm):
    if a.group != 'm1': shapesA.setdefault((a.p, a.k), member(recA[f'{a.model}/p{a.p}_k{a.k}_e{a.e}']['archive'], 'training/inputs/examples.jsonl'))
for (p, k), b in shapesA.items():
    f = private / reg.data.relative_source('gsm8k', p, k); f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b)
okA = True; nA = 0
for a in reg.registered(grid.Arm):
    if a.group == 'm1': continue
    seed = 29 if a.group == 'h5' else 17; nA += 1
    okA &= pubA.get((a.name, seed)) == json.loads(json.dumps(runner.describe(a, seed, private, grid.REPORT, reg)))
check('the 38 packet A check rows (training and sampling configurations) regenerated at this commit equal those published with packet A', okA and nA == 38)
base = sys.argv[5] if len(sys.argv) > 5 else 'ffc0c32f'
def fsrc(text, name): return next(ast.dump(n) for n in ast.walk(ast.parse(text)) if isinstance(n, ast.FunctionDef) and n.name == name)
oldana = subprocess.check_output(['git', 'show', base + ':operations/p012/a11_addendum7_analysis.py'], text=True); newana = (SRC / 'operations/p012/a11_addendum7_analysis.py').read_text()
check('the H5, F1 and T2 analysis functions are unchanged from the packet A commit', all(fsrc(oldana, n) == fsrc(newana, n) for n in ('h5', 'f1', 't2', 'positive', 'unresolved', 'edges', 'table', 'h4_replay')))

# ------------------------------------------------------------------ 4. M1 conditional rule and analysis
print('\n[4] M1 upper boundary and analysis')
ok = True
for c in itertools.product(range(4), repeat=3):
    counts = dict(zip(RATES, (2100 + v for v in c)))
    ok &= reg.upper_open(counts) == (c[2] > c[0] and c[2] > c[1])
check('3e-5 opens only when the 1e-5 count is strictly above both lower rates (all small cases; ties never open)', ok)


def boot(delta):
    delta = np.asarray(delta, dtype=np.float64); rng = np.random.Generator(np.random.PCG64(20261111)); s = np.empty(10000)
    for a in range(0, 10000, 128):
        b = min(a + 128, 10000); idx = rng.integers(0, len(delta), size=(b - a, len(delta))); s[a:b] = delta[idx].mean(axis=1) * 100
    lo, hi = np.quantile(s, [.025, .975], method='linear'); return float(delta.mean() * 100), float(lo), float(hi)

def my_select(tab, ids):
    best, top = None, None
    for lr in sorted(tab):
        t = sum(tab[lr][q] for q in ids)
        if top is None or t > top: best, top = lr, t
    return best

def my_fit(by_seed, order):
    common = sorted(set.intersection(*(set(t) for t in by_seed.values())))
    mean = {lr: {q: sum(t[lr][q] for t in by_seed.values()) / len(by_seed) for q in order} for lr in common}
    odd, even = order[0::2], order[1::2]
    for_even, for_odd, whole = my_select(mean, odd), my_select(mean, even), my_select(mean, order)
    return {s: {q: t[for_odd if i % 2 == 0 else for_even][q] for i, q in enumerate(order)} for s, t in by_seed.items()}, whole, common

def my_contrast(fa, fb, order):
    seeds = sorted(fa)
    d = [sum(float(fa[s][q]) - float(fb[s][q]) for s in seeds) / len(seeds) for q in order]; point, lo, hi = boot(d)
    per = [100 * sum(float(fa[s][q]) - float(fb[s][q]) for q in order) / len(order) for s in seeds]
    thr = abs(point) >= 3 and (lo > 0 or hi < 0)
    if len(seeds) == 1: cls = 'threshold_met' if thr else 'below_threshold'
    elif thr and (all(x > 0 for x in per) or all(x < 0 for x in per)): cls = 'clear'
    elif lo > -3 and hi < 3: cls = 'equivalent'
    else: cls = 'indeterminate'
    return dict(point=point, lo=lo, hi=hi, cls=cls)

up = lambda c: c['cls'] in ('clear', 'threshold_met') and c['point'] > 0
flat = lambda c: c['cls'] not in ('clear', 'threshold_met')
acc = lambda v: 100 * sum(v.values()) / len(v)
close = lambda t, c: abs(t['delta_pp'] - c['point']) < 1e-9 and abs(t['lower95_pp'] - c['lo']) < 1e-9 and abs(t['upper95_pp'] - c['hi']) < 1e-9 and t['classification'] == c['cls']


def my_m1(G, order):
    con = {}; best = []
    for m in (ANCHOR, Q):
        ft = {}
        for lab in SH:
            tab = {r: G[m, lab, 17, r] for r in RATES}
            c = {r: sum(tab[r].values()) for r in RATES}
            if c[1e-5] > c[1e-6] and c[1e-5] > c[3e-6]: tab[3e-5] = G[m, lab, 17, 3e-5]
            ft[lab] = my_fit({17: tab}, order); best.append(ft[lab][1])
        con[m] = {(a, b): my_contrast(ft[a][0], ft[b][0], order) for a, b in (('P', 'L'), ('L', 'R'), ('P', 'R'))}
    A = lambda m, lab, r: acc(G[m, lab, 17, r])
    trained_q = [acc(v) for (m, lab, s, r), v in G.items() if m == Q]
    p = {'M1-a': A(ANCHOR, 'R', 3e-6) - A(ANCHOR, 'R', 1e-5) >= 3 - 1e-9, 'M1-b': flat(con[ANCHOR]['P', 'L']), 'M1-c': flat(con[ANCHOR]['L', 'R']), 'M1-d': up(con[ANCHOR]['P', 'R']),
         'M1-e': max(trained_q) <= 51.92 - 3 + 1e-9, 'M1-f': flat(con[Q]['P', 'L']),
         'M1-g': (A(Q, 'L', 1e-5) - A(Q, 'R', 1e-5)) - (A(Q, 'L', 3e-6) - A(Q, 'R', 3e-6)) >= 4 - 1e-9, 'M1-h': sum(r < 1e-5 for r in best) >= 6}
    return p, con, best


def synth_m1(rng, level, noise=0.5, n=5000):
    order = ['math/test/%04d' % i for i in range(n)]; ability = rng.normal(0, 1.2, n); G = {}
    def put(m, lab, r):
        z = ability + level(m, lab, r) + rng.normal(0, noise, n); G[m, lab, 17, r] = {q: bool(z[i] > 0) for i, q in enumerate(order)}
    for m in (ANCHOR, Q):
        for lab in SH:
            for r in RATES: put(m, lab, r)
            c = {r: sum(G[m, lab, 17, r].values()) for r in RATES}
            if c[1e-5] > c[1e-6] and c[1e-5] > c[3e-6]: put(m, lab, 3e-5)
    return order, G

mb = {ANCHOR: -0.75, Q: -0.2}
def m_a(m, lab, r):       # low rates best; repetition hurt by a large rate; Qwen far below its untuned level
    return mb[m] + {1e-6: 0.0, 3e-6: 0.03, 1e-5: -0.05, 3e-5: -0.4}[r] + {'L': 0.0, 'P': 0.02, 'K8': 0.01, 'R': -0.02}[lab] + (-0.25 if (lab == 'R' and r == 1e-5) else 0)
def m_b(m, lab, r):       # 1e-5 best everywhere (opens 3e-5); new problems clearly ahead; Qwen above its untuned level
    return mb[m] + (0.45 if m == Q else 0) + {1e-6: -0.2, 3e-6: -0.1, 1e-5: 0.0, 3e-5: 0.05}[r] + {'L': -0.15, 'P': 0.15, 'K8': 0.0, 'R': -0.3}[lab]
def m_c(m, lab, r):       # repetition ahead of everything; nothing depends on the rate
    return mb[m] + {'L': -0.2, 'P': -0.2, 'K8': 0.0, 'R': 0.2}[lab]
allp = allc = True; seen_t = Counter(); seen_f = Counter(); rng = np.random.default_rng(11); opened = []
for tagname, lv in (('A (low rates best)', m_a), ('B (1e-5 best, new problems ahead)', m_b), ('C (repetition ahead, flat in rate)', m_c)):
    order, G = synth_m1(rng, lv); t = ana.m1(order, {'greedy': G, 'sampled': {}}); mine, con, best = my_m1(G, order)
    allp &= t['predictions'] == mine; opened.append(sum(1 for k in G if k[3] == 3e-5))
    for m in (ANCHOR, Q):
        for (a, b), c in con[m].items(): allc &= close(t['models'][m]['crossfit_contrasts'][f'{a}_minus_{b}'], c)
    allc &= t['best_below_1e-5_out_of_8'] == sum(r < 1e-5 for r in best)
    for k, v in mine.items(): (seen_t if v else seen_f)[k] += 1
    print('      %s: true %d of 8; 3e-5 opened for %d cells; best rates %s' % (tagname, sum(mine.values()), opened[-1], best))
    if t['predictions'] != mine: print('        differences:', {k: (t['predictions'][k], mine[k]) for k in mine if t['predictions'][k] != mine[k]})
check('M1-a to M1-h: the reviewed analysis and my separate implementation agree on three synthetic 5,000-question scenarios', allp)
check('M1 cross-fitted contrasts (points, intervals, classes) and the best-rate count agree to 1e-9', allc)
print('      seen both true and false: %d of 8; only true %s; only false %s' % (len([k for k in seen_t if k in seen_f]), sorted(k for k in seen_t if k not in seen_f), sorted(k for k in seen_f if k not in seen_t)))
order, G = synth_m1(np.random.default_rng(2), m_b, n=5000); k = next(k for k in G if k[3] == 3e-5); v = G.pop(k)
t = prev.available(lambda: ana.m1(order, {'greedy': G, 'sampled': {}}))
check('an opened 3e-5 cell that has not been run leaves M1 pending', set(t) == {'pending'})
order, G = synth_m1(np.random.default_rng(3), m_a); G[ANCHOR, 'P', 17, 3e-5] = G[ANCHOR, 'P', 17, 1e-5]
try: ana.m1(order, {'greedy': G, 'sampled': {}}); r = False
except ValueError: r = True
check('a 3e-5 result for a cell whose boundary did not open is refused', r)

# ------------------------------------------------------------------ 5. B4 cells and recipes
print('\n[5] B4 cells against the text of Addendum 7')
bc = list(b4.registered())
want = [('L', 3e-6, 17), ('P', 3e-6, 17), ('R', 3e-6, 17), ('L', 1e-6, 17), ('P', 1e-6, 17), ('R', 1e-6, 17), ('S4', 3e-6, 17), ('S4', 1e-6, 17), ('L', 3e-5, 17), ('P', 3e-5, 17), ('R', 3e-5, 17)]
check('11 fixed cells in protocol order (B4-1: L, P, R at 3e-6 then 1e-6; B4-2: S4 at 3e-6, 1e-6; B4-3: L, P, R at 3e-5), then 9 conditional seed-29 slots',
      [(c.arm, c.rate, c.seed) for c in bc[:11]] == want and Counter(c.block for c in bc) == {'b4_1': 6, 'b4_2': 2, 'b4_3': 3, 'b4_4': 9}
      and sorted((c.arm, c.rate) for c in bc[11:]) == sorted((a, r) for a in 'LPR' for r in (1e-6, 3e-6, 3e-5)) and all(c.seed == 29 for c in bc[11:]))
refused = 0
for arm, rate, seed in [('L', 1e-5, 17), ('S4', 3e-5, 17), ('S4', 3e-6, 29), ('S2', 3e-6, 17), ('P', 3e-7, 17), ('R', 1e-4, 17), ('K8', 3e-6, 17), ('L', 3e-6, 23)]:
    try: b4.Cell(arm, rate, seed)
    except ValueError: refused += 1
check('cells outside the protocol are refused (1e-5 itself, S4 at 3e-5 or seed 29, S2, other rates, other arms, other seeds)', refused == 8)
check('20 distinct training directories and result directories, none shared with a B3 directory', len({c.train_dir for c in bc}) == 20 == len({c.result_dir for c in bc}) and not any('a11_b3_' in c.train_dir.name for c in bc))
srcs = J(REV / 'LOGIQA_SOURCES.json'); pubL = J(REV / 'LOGIQA_CHECKS.json')
refarch = {'L': 'amendment11_b3_corrected_qwen_s17_v1/L.zip', 'P': 'amendment11_b3_corrected_qwen_s17_v1/P.zip', 'R': 'amendment11_b3_corrected_qwen_s17_v1/R.zip', 'S4': 'amendment11_b3_addendum5_v1/seed17/S4.zip'}
ok_ref = ok_cfg = ok_29 = True; why = []
for arm, arch in refarch.items():
    man = json.loads(member(arch, 'training/MANIFEST.json')); s = srcs[arm]
    ok_ref &= (s['archive'], s['sha256'], s['config'], s['dose'], s['data_sha256'], s['length_report']) == (arch, H((REP / arch).read_bytes()), man['config'], man['dose'], man['dataset']['sha256'], man['length_report'])
    ok_ref &= (man['config']['learning_rate'], man['config']['seed'], man['config']['data_seed'], man['config']['cutoff_len'], man['dose']['expected_updates']) == (1e-5, 17, 17, 4352, 128 if arm == 'L' else 1024)
    for c in bc:
        if c.arm != arm: continue
        cfg = c.recipe(); diff = {k for k in set(cfg) | set(man['config']) if cfg.get(k) != man['config'].get(k)}
        if diff != {'learning_rate'} | ({'seed', 'data_seed'} if c.seed == 29 else set()): ok_cfg = False; why.append((c.name, c.seed, sorted(diff)))
        ok_cfg &= (cfg['learning_rate'], cfg['seed'], cfg['data_seed']) == (c.rate, c.seed, c.seed)
        if c.seed == 29:
            m29 = json.loads(member(f'amendment11_b3_addendum5_v1/seed29/{arm}.zip', 'training/MANIFEST.json'))['config']
            ok_29 &= {k for k in set(cfg) | set(m29) if cfg.get(k) != m29.get(k)} == {'learning_rate'} and m29['seed'] == m29['data_seed'] == 29
check('LOGIQA_SOURCES.json equals the four published B3 seed-17 archives (config, dose, data hash, token lengths); they are the 1e-5 runs with cutoff 4,352', ok_ref)
check('each B4 recipe differs from the B3 seed-17 recipe of the same arm only in learning rate (and both seed fields for seed 29)', ok_cfg, str(why[:3]))
check('each seed-29 B4 recipe differs from the published B3 seed-29 run of the same arm only in learning rate', ok_29)
mine_rows = [json.loads(json.dumps(c.check())) for c in bc]
check('my 20 B4 check rows equal the published LOGIQA_CHECKS.json rows; greedy on 1,572 questions, 4,096 new tokens, same engine seed', mine_rows == pubL['checks'] and all(
    (r['questions'], r['draws'], r['max_tokens'], r['temperature'], r['engine_seed'], r['seed_base']) == (1572, 1, 4096, 0, 17, 17) for r in mine_rows))
ld = J(REV / 'LOGIQA_DATA.json')
check('host LogiQA receipt: three private files bound by hash, row count and token lengths to the B3 manifests; no row above the 4,352 cutoff; same test file as B3',
      all(ld['files'][lq.ARMS[a][1]]['sha256'] == srcs[a]['data_sha256'] and ld['files'][lq.ARMS[a][1]]['length_report'] == srcs[a]['length_report'] and not srcs[a]['length_report']['over_training_cutoff'] for a in refarch)
      and len({s['evaluation_sha256'] for s in srcs.values()}) == 1 and ld['evaluation_sha256'] == srcs['L']['evaluation_sha256'] and ld['questions'] == 1572 and len(ld['files']) == 3)

# ------------------------------------------------------------------ 6. LogiQA code path and devices
print('\n[6] LogiQA code path and device routing')
b3head = '085f5ffcce3604ed25d5574d0760fc6c6021a50d'
oldlq = subprocess.check_output(['git', 'show', b3head + ':experiments/p012/a11_logiqa.py'], text=True); newlq = (SRC / 'experiments/p012/a11_logiqa.py').read_text()
fn = lambda text: {n.name: ast.dump(n) for n in ast.parse(text).body if isinstance(n, ast.FunctionDef)}
fo, fnw = fn(oldlq), fn(newlq); changed = sorted(n for n in fnw if fo.get(n) != fnw[n])
check('against the commit that produced the B3 seed-17 runs, only generate, outcomes, choice_rows, full_sft and main changed in the LogiQA runner', changed == ['choice_rows', 'full_sft', 'generate', 'main', 'outcomes'] and set(fo) == set(fnw), str(changed))
def strip_b4(text, name):
    node = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == name); src_ = ast.unparse(node)
    return src_
def default_path(text, name):
    """The function with b4 fixed to None: every `X if b4 else Y` becomes Y, every `if b4:` block is dropped."""
    node = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == name)
    class T(ast.NodeTransformer):
        def visit_IfExp(self, n):
            self.generic_visit(n); return n.orelse if isinstance(n.test, ast.Name) and n.test.id == 'b4' else n
        def visit_If(self, n):
            self.generic_visit(n); return (n.orelse or None) if isinstance(n.test, ast.Name) and n.test.id == 'b4' else n
        def visit_Dict(self, n):
            self.generic_visit(n)
            keep = [(k, v) for k, v in zip(n.keys, n.values) if not (k is None and isinstance(v, ast.Dict) and not v.keys)]
            n.keys, n.values = [k for k, _ in keep], [v for _, v in keep]; return n
        def visit_Call(self, n):
            self.generic_visit(n); n.args = [a for a in n.args if not (isinstance(a, ast.Name) and a.id == 'b4')]; return n
    node = T().visit(node); node.args.args = [a for a in node.args.args if a.arg != 'b4']; node.args.defaults = [d for d in node.args.defaults if not (isinstance(d, ast.Constant) and d.value is None)]
    return ast.unparse(ast.fix_missing_locations(node))
same = {}
for n in ('generate', 'outcomes', 'choice_rows'):
    a_, b_ = default_path(oldlq, n), default_path(newlq, n); same[n] = a_ == b_
check('with no B4 cell passed, generate, outcomes and choice_rows reduce to the B3 code (same model loading, prompts, decoding, scoring)', all(same.values()), str(same))
f_old, f_new = default_path(oldlq, 'full_sft'), default_path(newlq, 'full_sft')
f_new_norm = f_new.replace("device = 0\n", "").replace("device, f'GPU-{device + 1}'", "0, 'GPU-1'")
check('with no B4 cell passed, full_sft reduces to the B3 code apart from naming the device', ''.join(f_old.split()) == ''.join(f_new_norm.split()))
check('the B4 entry pins the B3 AdamW adapter and the generation transport by hash; both files are byte-identical to the reviewed ones',
      H((SRC / 'operations/p012/a11_b3_adam_transport.py').read_bytes()) == b4.ADAPTER == '0f4a912c33a0e2c503d708e2e32e3a23a6aa7c383a963020636f62cbb02960d5'
      and H((SRC / 'operations/p012/a11_gpu_exec.py').read_bytes()) == entry.TRANSPORT_SHA == '9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc' and b4x.ALLOCATOR == 'expandable_segments:True')
dev = J(REV / 'DEVICES.json'); ids = {d['index']: d['uuid'] for d in dev['physical_devices']}
check('device record: one host, two A800 80GB cards with distinct UUIDs equal to the two bound in the entry', dev['hosts'] == 1 and ids == entry.DEVICES and len(set(ids.values())) == 2 and all('A800' in d['name'] and '80GB' in d['name'] for d in dev['physical_devices']))
with patch.object(entry, 'device_uuid', side_effect=lambda i: entry.DEVICES[1 - i]):
    sw = 0
    for i in (0, 1):
        try: entry.verify_device(i)
        except ValueError: sw += 1
with patch.object(transport, 'device_uuid', side_effect=lambda i: entry.DEVICES[i]):
    t_bad = 0
    for i, e in ((0, entry.DEVICES[1]), (1, entry.DEVICES[0]), (2, entry.DEVICES[0])):
        try: transport.bind_numeric_device(i, e)
        except ValueError: t_bad += 1
check('a swapped index/UUID pair is refused by the entry and by the generation transport before any CUDA call; index 2 is refused', sw == 2 and t_bad == 3)
check('numeric grid arms (H5, F1, T2, M1) are registered on device 0 only; B4 cells accept device 0 or 1 and default to 1', all(a.device == 0 for a in reg.registered(grid.Arm)) and all(c.device == 1 for c in bc)
      and replace(bc[0], device=0).train_dir == bc[0].train_dir)

# ------------------------------------------------------------------ 7. B4 seed-29 rule and analysis
print('\n[7] B4 seed-29 rule and analysis')
ok = True; rates4 = (1e-6, 3e-6, 1e-5, 3e-5)
for c in itertools.product(range(3), repeat=4):
    counts = dict(zip(rates4, (700 + v for v in c))); top = max(c); bestr = rates4[c.index(top)]
    ok &= b4.second_rate(counts) == (None if bestr == 1e-5 else bestr)
check('B4-4 picks the strict full-test best of the four seed-17 rates, ties to the lower rate, and nothing when that is 1e-5 (all small cases)', ok)
rep = b4a.replay()
check('replay on the published B3 choices reproduces the published two-seed analysis and the packet copy; at 1e-5 alone the new path gives the same points and intervals',
      rep['matched'] and json.loads(json.dumps(rep)) == J(REV / 'B3_REPLAY.json'))
basel = b4a.baseline(); order_l = b4a.order_of(basel)
check('published baseline: L at 1e-5, seed 17, has 132 responses at the length limit; P has 761 strict correct (48.41%)',
      basel['L', 17, 1e-5]['scores']['length_limit'] == 132 and round(100 * basel['P', 17, 1e-5]['scores']['strict_correct'] / 1572, 2) == 48.41, str({k: basel[k, 17, 1e-5]['scores']['strict_correct'] for k in ('L', 'P', 'R', 'S4')}))


def synth_b4(rng, level, n=1572, second=None):
    ability = rng.normal(0, 1.0, n); order = basel['L', 17, 1e-5]['order']; qs = [q for q, _ in order]; data = dict(basel)
    def put(arm, seed, r):
        z = ability + level(arm, seed, r) + rng.normal(0, 0.5, n); strict = {q: bool(z[i] > 0) for i, q in enumerate(qs)}
        tol = {q: bool(z[i] > -0.05) for i, q in enumerate(qs)}; ll = int(60 + 400 * max(0.0, 0.35 - level(arm, seed, r)) + rng.integers(0, 5))
        data[arm, seed, r] = {'scores': {'strict_correct': sum(strict.values()), 'tolerant_correct': sum(tol.values()), 'length_limit': ll}, 'labels': {'strict': strict, 'tolerant': tol},
                              'finished': set(qs), 'order': order, 'choices_sha256': 'x', 'private_raw_sha256': 'y'}
    for arm in ('L', 'P', 'R'):
        for s in (17, 29): put(arm, s, 1e-5)
        for r in (1e-6, 3e-6, 3e-5): put(arm, 17, r)
    for r in (1e-6, 3e-6, 1e-5): put('S4', 17, r)
    for arm in ('L', 'P', 'R'):
        c = {r: data[arm, 17, r]['scores']['strict_correct'] for r in rates4}; top = max(c.values()); bestr = min(r for r in rates4 if c[r] == top)
        if bestr != 1e-5 and second: put(arm, 29, bestr)
    return qs, data

def my_b4(data, qs):
    lab = lambda arm, s, r: data[arm, s, r]['labels']['strict']
    cand = {arm: ((1e-6, 3e-6, 1e-5) if arm == 'S4' else rates4) for arm in ('L', 'P', 'R', 'S4')}
    ft = {arm: my_fit({17: {r: lab(arm, 17, r) for r in cand[arm]}}, qs) for arm in cand}
    con = {(a, b): my_contrast(ft[a][0], ft[b][0], qs) for a, b in (('P', 'L'), ('P', 'R'), ('R', 'L'), ('S4', 'P'))}
    cnt = lambda arm, r: data[arm, 17, r]['scores']['strict_correct']
    p = {'B4-a': ft['P'][1] in (3e-6, 1e-5), 'B4-b': up(con['P', 'L']), 'B4-c': up(con['P', 'R']), 'B4-d': up(con['R', 'L']), 'B4-e': flat(con['S4', 'P']),
         'B4-f': 100 * (cnt('P', 1e-5) - cnt('P', 3e-5)) / 1572 >= 3 - 1e-9, 'B4-g': data['L', 17, 3e-6]['scores']['length_limit'] < 132}
    two = {}
    for arm in ('L', 'P', 'R'):
        common = [r for r in rates4 if (arm, 29, r) in data]
        two[arm] = my_fit({s: {r: lab(arm, s, r) for r in common} for s in (17, 29)}, qs)
    con2 = {(a, b): my_contrast(two[a][0], two[b][0], qs) for a, b in (('P', 'L'), ('P', 'R'), ('R', 'L'))}
    sel = {}
    for arm in ('L', 'P', 'R'):
        c = {r: cnt(arm, r) for r in rates4}; top = max(c.values()); bestr = min(r for r in rates4 if c[r] == top); sel[arm] = None if bestr == 1e-5 else bestr
    return p, con, con2, sel, {arm: two[arm][2] for arm in two}

lb = {'L': -0.2, 'P': 0.05, 'R': -0.05, 'S4': 0.0}
def l_a(arm, s, r): return lb[arm] + {1e-6: -0.3, 3e-6: -0.05, 1e-5: 0.0, 3e-5: -0.35}[r]                       # 1e-5 best: no second seed needed
def l_b(arm, s, r): return lb[arm] * 2.2 + {1e-6: 0.0, 3e-6: 0.12, 1e-5: 0.0, 3e-5: -0.02}[r]                   # 3e-6 best: seed 29 at 3e-6
def l_c(arm, s, r): return {'L': 0.1, 'P': -0.1, 'R': 0.3, 'S4': -0.5}[arm] + {1e-6: 0.25, 3e-6: 0.1, 1e-5: 0.0, 3e-5: 0.2}[r]   # reverse picture, 1e-6 best
allp = allc = True; st = Counter(); sf = Counter(); rng = np.random.default_rng(5)
def l_d(arm, s, r): return {'L': 0.25, 'P': 0.3, 'R': -0.15, 'S4': 0.3}[arm] + {1e-6: -0.1, 3e-6: 0.0, 1e-5: 0.05, 3e-5: 0.2}[r]   # repetition worst, highest rate best
for tagname, lv in (('A (1e-5 best)', l_a), ('B (3e-6 best, new problems ahead)', l_b), ('C (reverse picture, lowest rate best)', l_c), ('D (repetition worst, highest rate best)', l_d)):
    qs, data = synth_b4(rng, lv, second=True); t = b4a.analyze(data); mine, con, con2, sel, common = my_b4(data, qs)
    allp &= t['predictions'] == mine and {a: v['selected_seed29_rate'] for a, v in t['conditional'].items()} == sel
    S = t['metrics']['strict']
    for (a, b), c in con.items(): allc &= close(S['seed17']['crossfit_contrasts'][f'{a}_minus_{b}'], c)
    for (a, b), c in con2.items(): allc &= close(S['two_seed_common_rates']['crossfit_contrasts'][f'{a}_minus_{b}'], c)
    allc &= all(S['two_seed_common_rates']['arms'][a]['common_rates'] == common[a] for a in common)
    for k, v in mine.items(): (st if v else sf)[k] += 1
    print('      %s: true %d of 7; seed-29 rates %s; two-seed common rates %s' % (tagname, sum(mine.values()), sel, common))
    if t['predictions'] != mine: print('        differences:', {k: (t['predictions'][k], mine[k]) for k in mine if t['predictions'][k] != mine[k]})
check('B4-a to B4-g and the seed-29 selections: the reviewed analysis and my separate implementation agree on four synthetic scenarios built on the published test order', allp)
check('B4 strict cross-fitted contrasts agree to 1e-9, single-seed and two-seed; the two-seed analysis uses exactly the rates both seeds have', allc)
print('      seen both true and false: %d of 7; only true %s; only false %s' % (len([k for k in st if k in sf]), sorted(k for k in st if k not in sf), sorted(k for k in sf if k not in st)))
qs, data = synth_b4(np.random.default_rng(9), l_a, second=False); del data['P', 17, 3e-5]
t = b4a.analyze(data)
check('with P at 3e-5 missing, every prediction that needs the full P grid is pending and B4-g is still decided', all(isinstance(t['predictions'][k], dict) and 'pending' in t['predictions'][k] for k in ('B4-a', 'B4-b', 'B4-c', 'B4-e', 'B4-f')) and t['predictions']['B4-g'] in (True, False))
qs, data = synth_b4(np.random.default_rng(9), l_a, second=False); data['P', 29, 3e-6] = data['P', 29, 1e-5]
try: b4a.analyze(data); r = False
except ValueError: r = True
check('a seed-29 result at a rate the rule did not select is refused', r)

# ------------------------------------------------------------------ 8. nothing private in the packet
print('\n[8] Public packet content')
longs = []
def walk(x, path):
    if isinstance(x, dict):
        for k, v in x.items(): walk(v, path + '/' + str(k))
    elif isinstance(x, list):
        for i, v in enumerate(x): walk(v, path)
    elif isinstance(x, str) and len(x.split()) >= 6: longs.append((path, x))
for f in sorted(REV.glob('*.json')): walk(J(f), f.name)
print('      strings of six or more words in the packet JSON files:', sorted({(p_, x[:70]) for p_, x in longs}))
allowed = {'DEVICES.json/generation_mask', 'DEVICES.json/queues/0', 'CPU_TESTS.json/mode', 'CPU_TESTS.json/tests/command'}
check('the only multi-word strings in the packet JSON files are run descriptions (device mask, queue note, test command); no LogiQA question, option or model output',
      {p_ for p_, _ in longs} <= allowed, str(sorted({p_ for p_, _ in longs} - allowed)))
fields = set()
for f in sorted((REP / 'amendment11_b3_addendum5_v1').rglob('*.jsonl'))[:3]:
    for line in f.read_bytes().splitlines()[:50]: fields |= set(json.loads(line))
check('the public choice schema that B4 will publish has only the seven approved fields', fields == {'id', 'draw', 'gold', 'strict_prediction', 'recognition_category', 'recognized_letter', 'output_tokens'}, str(sorted(fields)))

n_ok = sum(v for _, v in results); print('\nchecks passed: %d of %d' % (n_ok, len(results)))
json.dump({'reviewed_commit': sys.argv[3], 'checks': [{'check': t, 'passed': v} for t, v in results]}, open(sys.argv[4], 'w'), indent=1)
sys.exit(0 if n_ok == len(results) else 1)
