"""Independent CPU pre-review of Addendum 8 packet A (M2 and the numeric E2 cells) at a given commit.

Usage: python review_a11_addendum8_a.py SRC OUT.json BASE
  SRC is a checkout of the reviewed commit (run with SRC as the working directory); BASE is the accepted Addendum 7 packet C commit.
Nothing here uses a GPU or loads a model.
"""
import ast, contextlib, hashlib, io, itertools, json, re, subprocess, sys, zipfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np

SRC = Path(sys.argv[1]).resolve(); BASE = sys.argv[3]
REP = SRC / 'reports/p012_20261111'; PKT = REP / 'amendment11_addendum8_review_a_v1'
from experiments.p012 import a11_addendum7 as reg7, a11_addendum8 as reg, a11_grid as grid
from operations.p012 import a11_addendum7_exec as entry, a11_addendum8_analysis as analysis
from operations.p012 import a11_addendum7_evidence as prior
H = lambda b: hashlib.sha256(b).hexdigest(); J = lambda p: json.loads(Path(p).read_bytes())
results = []
def check(tag, cond, extra=''):
    results.append((tag, bool(cond))); print('  [%s] %s %s' % ('ok' if cond else 'FAIL', tag, extra)); return bool(cond)
def raises(fn, *a, **k):
    try: fn(*a, **k); return False
    except (ValueError, SystemExit, KeyError): return True

SHAPE = {'L': (512, 1, 2), 'P': (4096, 1, 2), 'K8': (512, 8, 2), 'R': (512, 1, 16)}
# the cells of Addendum 8, written out independently of the registry under review
WANT = {('m2', m, 'math', *s, r, 29) for m in ('llama_instruct', 'qwen_instruct') for r in (1e-6, 3e-6) for s in SHAPE.values()}
WANT |= {('e2', m, t, 512, 1, e, r, 17) for (t, m, r) in (('gsm8k', 'llama_instruct', 3e-6), ('gsm8k', 'llama_base', 1e-5), ('gsm8k', 'qwen_instruct', 3e-6),
                                                        ('math', 'llama_instruct', 3e-6), ('math', 'qwen_instruct', 3e-6)) for e in (4, 8)}
DATA = {('gsm8k', 512, 1): '929ded680eef7305c0c0cce4f06b0843ae2b2420103ff2357c0b64b271ac8c2a',
        ('math', 512, 1): '591cdb97282af217573aa21a912b41bf4e380ca6378db6d87129e0a4f0c01cf3',
        ('math', 4096, 1): '06767f89c8393e7c167e42b04987273f21711e5fe5f14977516f55d12077ffac',
        ('math', 512, 8): 'f28e7560bae02c7055619941b0e9a757bfc3f8402ddb62af316e079587386a77'}
cells = list(reg.registered(grid.Arm)); seed_of = reg.seed_for

print('[1] What changed')
changed = sorted(subprocess.check_output(['git', 'diff', '--name-only', BASE, 'HEAD', '--', 'experiments', 'operations', 'tests', 'analysis'], text=True).split())
expect = ['experiments/p012/a11_addendum6_run.py', 'experiments/p012/a11_addendum8.py', 'experiments/p012/a11_grid.py', 'operations/p012/a11_addendum7_exec.py',
          'operations/p012/a11_addendum8_analysis.py', 'operations/p012/a11_addendum8_exec.py', 'operations/p012/a11_addendum8_review.py',
          'tests/test_p012_a11_addendum7_device.py', 'tests/test_p012_a11_addendum8.py']
check('against the accepted Addendum 7 packet C commit, nine code files changed: three existing execution files, one existing test, five new files', changed == expect, str(changed))
b = J(PKT / 'BINDINGS.json')
check('the packet binds those nine files by hash, and the hashes match the reviewed commit', set(b['source_sha256']) == set(expect) and all(H((SRC / f).read_bytes()) == h for f, h in b['source_sha256'].items())
      and b['protocol_commit'] == reg.PROTOCOL == '9a5e80486c38bc9c796adfd2612bea408f902f61')
fn = lambda text: {n.name: n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef)}
def changed_fns(f):
    o, n = fn(subprocess.check_output(['git', 'show', f'{BASE}:{f}'], text=True)), fn((SRC / f).read_text())
    return sorted(k for k in n if k not in o or ast.dump(o[k]) != ast.dump(n[k])), set(o) <= set(n)
g, keep_g = changed_fns('experiments/p012/a11_grid.py'); d, keep_d = changed_fns('experiments/p012/a11_addendum6_run.py'); e_, keep_e = changed_fns('operations/p012/a11_addendum7_exec.py')
check('functions changed in existing files: grid entry (arms, arm_recipe, dataspec, eval_request, evaluate, main, route_device), dispatcher (describe), phase entry (main, route); none removed',
      g == ['arm_recipe', 'arms', 'dataspec', 'eval_request', 'evaluate', 'main', 'route_device'] and d == ['describe'] and e_ == ['main', 'route'] and keep_g and keep_d and keep_e, str((g, d, e_)))
check('the generation transport is the reviewed file, and the device table is unchanged', H((SRC / 'operations/p012/a11_gpu_exec.py').read_bytes()) == entry.TRANSPORT_SHA == '9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc'
      and entry.DEVICES == {0: 'GPU-257157fd-d98b-ccdd-4db0-1ccaf0805cfb', 1: 'GPU-21c1fed8-942e-17f2-dbd3-98a2b8009f08'})
allarms = grid.arms(); old = [a for a in allarms.values() if a.group not in reg.GROUPS]
ok = all(grid.route_device(a, 17, None) == a.device for a in old) and all(raises(grid.route_device, a, 17, 1) for a in old if a.group != 'm1')
check('arms registered before this packet route exactly as before: default card unchanged, and card 1 still refused for everything except M1 (%d earlier arms)' % len(old), ok and len(allarms) == len(old) + 26)
# every earlier arm keeps its recipe: the new branch in arm_recipe is reached only for the two new groups
src_recipe = ast.unparse(fn((SRC / 'experiments/p012/a11_grid.py').read_text())['arm_recipe'])
check('the new branch of arm_recipe is conditional on the two new groups only', 'if a.group in add8.GROUPS' in src_recipe and reg.GROUPS == {'m2', 'e2'} and not (reg.GROUPS & (reg7.GROUPS | grid.add6.GROUPS)))

print('\n[2] Scope: which cells, seeds and phases are admitted')
got = {(a.group, a.model, a.task, a.p, a.k, a.e, a.lr, seed_of(a)) for a in cells}
check('the registry holds exactly the 26 cells of Addendum 8 (M2 16, numeric E2 10), each with one name', got == WANT and len(cells) == 26 and len({a.name for a in cells}) == 26 and not ({a.name for a in cells} & {a.name for a in old}))
bad = []
for a in cells:
    s = seed_of(a)
    if reg.disposition(a, s) != 'train' or not raises(reg.disposition, a, 46 - s): bad.append(a.name)
    for other in (replace(a, lr=3e-5), replace(a, lr=1e-5 if a.lr != 1e-5 else 3e-6), replace(a, e=1), replace(a, p=1024), replace(a, k=2), replace(a, redraw=1), replace(a, loss_curve=True)):
        if (other.group, other.model, other.task, other.p, other.k, other.e, other.lr, s) not in WANT and not raises(reg.disposition, other, s): bad.append(('variant', other.name))
check('each cell is admitted at its own seed only; other seeds, rates, shapes, redraws and loss-curve variants are refused', not bad, str(bad[:3]))
bad = []
for a in cells:
    s = seed_of(a)
    for seed, dev, phase in itertools.product((17, 29), (0, 1), ('check', 'train', 'greedy', 'sampled')):
        want = seed == s and phase != 'sampled'
        try: argv = entry.route(phase, a, seed, 1, 1, dev, reg); ok = (('--addendum7-device' in argv) == (dev == 1)) and '--sampled' not in argv and argv[argv.index('--seed') + 1] == str(seed) and a.name in argv
        except ValueError: ok = False
        if ok != want: bad.append((a.name, seed, dev, phase))
    if not raises(entry.route, 'train', a, s, 1, 1, 2, reg) or not raises(entry.route, 'train', a, s, 1, 1, 1): bad.append(('device or old registry', a.name))
check('phase entry over 26 cells x 2 seeds x 2 cards x 4 phases: training, greedy and check at the registered seed on either card; sampling always refused; the Addendum 7 entry refuses these cells', not bad, str(bad[:3]))
bad = []
with patch('experiments.p012.a11_addendum6_run.dispatch', return_value=True) as disp:
    for a in cells:
        for flags in (['--seed', str(46 - seed_of(a))], ['--seed', str(seed_of(a)), '--sampled']):
            with patch('sys.argv', ['grid', 'check', a.name, *flags]), contextlib.redirect_stderr(io.StringIO()):
                if not raises(grid.main): bad.append((a.name, flags))
    called = disp.call_count
check('calling the grid entry directly also refuses the wrong seed and sampling for all 26 cells, before any dispatch', not bad and called == 0, str(bad[:2]))
m1 = [a for a in reg7.registered(grid.Arm) if a.group == 'm1']
check('the earlier seed rules are untouched: all 32 registered M1 cells (24 fixed, 8 conditional) still refuse seed 29 through their own registry', len(m1) == 32 and all(raises(reg7.disposition, a, 29) for a in m1))
with patch.object(grid, 'read', return_value={'device_index': 0}):
    from types import SimpleNamespace
    same = all(raises(grid.evaluate, a, SimpleNamespace(seed=seed_of(a), addendum7_device=1), Path('x'), {}) for a in cells)
check('evaluation on a card other than the training card is refused for all 26 cells', same)

print('\n[3] Recipes, data and evaluation settings (CHECKS.json against the reference archives)')
ck = J(PKT / 'CHECKS.json'); rows = {r['arm']: r for r in ck['checks']}; src = J(PKT / 'SOURCES.json')['training_recipes']
check('one check row per cell, and both cards gave identical check payloads', set(rows) == {a.name for a in cells} and len(ck['checks']) == 26 and len(ck['identical_device_checks']) == 2, str(ck['counts']))
bad = []; refcfg = {}
for a in cells:
    r = rows[a.name]; t = r['training']; s = seed_of(a); c = t['config']
    ref_key = '%s/%s/p%d_k%d_e%d' % (a.task, a.model, a.p, a.k, 2 if a.group == 'e2' else a.e)
    ref = src.get(ref_key)
    if ref is None or t['source'] != ref['archive'] or t['source_sha256'] != ref['sha256'] or H((REP / ref['archive']).read_bytes()) != ref['sha256']: bad.append(('source', a.name)); continue
    with zipfile.ZipFile(REP / ref['archive']) as z:
        man = json.loads(z.read('training/MANIFEST.json')); old_cfg = dict(man['config']); data_sha = H(z.read('training/inputs/examples.jsonl'))
    allowed = {'learning_rate', 'seed', 'data_seed'} | ({'num_train_epochs'} if a.group == 'e2' else set())
    diff = {k for k in set(c) | set(old_cfg) if k != 'output_dir' and c.get(k) != old_cfg.get(k)}
    if not diff <= allowed or set(t['actual_differences']) != diff: bad.append(('differences', a.name, sorted(diff)))
    if (c['learning_rate'], c['seed'], c['data_seed'], c['num_train_epochs']) != (a.lr, s, s, a.e): bad.append(('values', a.name))
    if (c['finetuning_type'], c['lr_scheduler_type'], c['per_device_train_batch_size'], c['gradient_accumulation_steps'], c['model_revision']) != ('full', 'cosine', 8, 1, r['revision']): bad.append(('recipe', a.name))
    if t['data']['sha256'] != DATA[a.task, a.p, a.k] or data_sha != DATA[a.task, a.p, a.k] or t['data']['rows'] != a.p * a.k: bad.append(('data', a.name))
    dz = t['dose']
    if (dz['parents'], dz['paths_per_parent'], dz['epochs'], dz['expected_updates'], dz['presentations']) != (a.p, a.k, a.e, a.p * a.k * a.e // 8, a.p * a.k * a.e): bad.append(('dose', a.name))
    gcfg = r['greedy_configuration']
    if (gcfg['temperature'], gcfg['n'], gcfg['max_tokens'], gcfg['seed'], gcfg['protocol'], gcfg['task'], gcfg['top_p'], r['questions']) != (0.0, 1, 4096, 17, 'omi2', a.task, 1.0, 5000 if a.task == 'math' else 1319): bad.append(('greedy', a.name))
    if r['seed'] != s or r['disposition'] != 'train' or r['model'] != grid.MODEL_IDS[a.model]: bad.append(('row', a.name))
check('all 26 recipes equal the main-grid recipe of the same student and task except learning rate and seed (M2) or number of epochs and learning rate (E2); the reference archives are the published ones', not bad, str(bad[:4]))
check('training data: M2 uses the three registered MATH files; every E2 cell uses the 512-question L file of its task; hashes equal the protocol tables and the bytes inside the reference archives',
      not [x for x in bad if x[0] == 'data'] and all(rows[a.name]['training']['data']['sha256'] == DATA[a.task, 512, 1] for a in cells if a.group == 'e2'))
check('update counts: M2 128 / 1,024 / 1,024 / 1,024; E2 256 and 512', sorted({rows[a.name]['training']['dose']['expected_updates'] for a in cells if a.group == 'e2'}) == [256, 512]
      and sorted(rows[a.name]['training']['dose']['expected_updates'] for a in cells if a.group == 'm2') == [128] * 4 + [1024] * 12)
dj = J(PKT / 'DATA.json')
check('DATA.json lists the same hashes and the three pinned model revisions used by Addendum 7', all(dj['files']['%s/p%d_k%d' % k]['sha256'] == v for k, v in DATA.items())
      and {m: v['revision'] for m, v in dj['models'].items()} == {m: grid.model_spec(grid.Arm('x', m, 'gsm8k', 512, 1, 2))['revision'] for m in grid.MODEL_IDS})
check('first-loss smoke rule: a reference within 0.0002 passes, beyond fails, no reference is recorded without a verdict', reg.smoke(.5002, {'a': .5})['pass'] is True and reg.smoke(.50021, {'a': .5})['pass'] is False and reg.smoke(.5, {})['pass'] is None)

print('\n[4] Analysis')
# independent implementation of the registered analysis (same as in my block audit)
def boot(delta):
    delta = np.asarray(delta, dtype=np.float64); rng = np.random.Generator(np.random.PCG64(20261111)); s = np.empty(10000)
    for a in range(0, 10000, 128):
        bb = min(a + 128, 10000); ix = rng.integers(0, len(delta), size=(bb - a, len(delta))); s[a:bb] = delta[ix].mean(axis=1) * 100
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
    fe, fo = select(mean, order[0::2]), select(mean, order[1::2])
    return {s: {q: t[fo if i % 2 == 0 else fe][q] for i, q in enumerate(order)} for s, t in by_seed.items()}
def contrast(fa, fb, order):
    seeds = sorted(fa); dd = [sum(float(fa[s][q]) - float(fb[s][q]) for s in seeds) / len(seeds) for q in order]; pt, lo, hi = boot(dd)
    per = [100 * sum(float(fa[s][q]) - float(fb[s][q]) for q in order) / len(order) for s in seeds]; thr = abs(pt) >= 3 and (lo > 0 or hi < 0)
    if len(seeds) == 1: cls = 'threshold_met' if thr else 'below_threshold'
    elif thr and (all(x > 0 for x in per) or all(x < 0 for x in per)): cls = 'clear'
    elif lo > -3 and hi < 3: cls = 'equivalent'
    else: cls = 'indeterminate'
    return dict(point=pt, lo=lo, hi=hi, cls=cls)
replay = analysis.m1_replay(REP)
check('the analysis code reproduces the published M1 analysis exactly (both students: selected rates, 25 contrasts each, intervals, classifications)', replay['matched'] is True and replay['questions'] == 5000 and replay['endpoints'] == 24)
order, old_scores, _ = analysis.m1_labels(REP)
PAIRS = (('P', 'L'), ('P', 'K8'), ('P', 'R'), ('L', 'R'), ('K8', 'R'))
def mine(scores):
    con = {}
    for m in reg.MODELS:
        ft = {lab: fit({s: {r: scores[m, lab, s, r] for r in (1e-6, 3e-6)} for s in (17, 29)}, order) for lab in SHAPE}
        con[m] = {p: contrast(ft[p[0]], ft[p[1]], order) for p in PAIRS}
    L_, Q_ = con['llama_instruct'], con['qwen_instruct']; up = lambda c: c['cls'] == 'clear' and c['point'] > 0
    close = sum(abs(sum(scores[m, lab, 29, r].values()) - sum(scores[m, lab, 17, r].values())) <= 100 for m in reg.MODELS for lab in SHAPE for r in (1e-6, 3e-6))
    top = max(sum(scores['qwen_instruct', lab, 29, r].values()) for lab in SHAPE for r in (1e-6, 3e-6))
    return con, {'M2-a': up(L_['L', 'R']), 'M2-b': L_['P', 'L']['cls'] == 'equivalent', 'M2-c': L_['P', 'K8']['cls'] == 'equivalent', 'M2-d': up(Q_['L', 'R']), 'M2-e': Q_['P', 'L']['cls'] == 'equivalent',
                 'M2-f': all(up(v[k]) for v in (L_, Q_) for k in (('P', 'R'), ('K8', 'R'))), 'M2-g': close >= 13, 'M2-h': top <= 2446}
def scenario(name):
    sc = dict(old_scores); flip = lambda lab_, n, to: {q: (to if i < n else v) for i, (q, v) in enumerate(lab_.items())}
    for m in reg.MODELS:
        for lab in SHAPE:
            for r in (1e-6, 3e-6): sc[m, lab, 29, r] = dict(old_scores[m, lab, 17, r])
    if name == 'reversed repetition':      # seed 29: R and L exchanged for both students, so the two seeds disagree in sign
        for m in reg.MODELS:
            for r in (1e-6, 3e-6): sc[m, 'L', 29, r], sc[m, 'R', 29, r] = dict(old_scores[m, 'R', 17, r]), dict(old_scores[m, 'L', 17, r])
    if name == 'more problems help':       # seed 29: L and K8 lose 400 correct answers each, P keeps its own
        for m in reg.MODELS:
            for lab in ('L', 'K8'):
                for r in (1e-6, 3e-6):
                    yes = set([q for q, v in old_scores[m, lab, 17, r].items() if v][:400]); sc[m, lab, 29, r] = {q: (False if q in yes else v) for q, v in old_scores[m, lab, 17, r].items()}
    if name == 'repetition catches up':    # seed 29: R equals P
        for m in reg.MODELS:
            for r in (1e-6, 3e-6): sc[m, 'R', 29, r] = dict(old_scores[m, 'P', 17, r])
    if name == 'second seed far off':      # seed 29: every cell loses 150 correct answers (3 points)
        for k in list(sc):
            if k[2] == 29: yes = set([q for q, v in sc[k].items() if v][:150]); sc[k] = {q: (False if q in yes else v) for q, v in sc[k].items()}
    if name == 'Qwen near untuned':        # seed 29: one Qwen cell reaches 2,447 correct (48.94%)
        k = ('qwen_instruct', 'P', 29, 3e-6); no = [q for q, v in sc[k].items() if not v]; need = 2447 - sum(sc[k].values()); add = set(no[:need]); sc[k] = {q: (True if q in add else v) for q, v in sc[k].items()}
    return sc
seen = {}; agree = True; numbers = True
for name in ('second seed identical', 'reversed repetition', 'more problems help', 'repetition catches up', 'second seed far off', 'Qwen near untuned'):
    sc = scenario(name); theirs = analysis.m2(order, sc); con, pred = mine(sc)
    for m in reg.MODELS:
        for p in PAIRS:
            t = theirs['models'][m]['crossfit_contrasts']['%s_minus_%s' % p]; c = con[m][p]
            if max(abs(c['point'] - t['delta_pp']), abs(c['lo'] - t['lower95_pp']), abs(c['hi'] - t['upper95_pp'])) > 1e-9 or c['cls'] != t['classification']: numbers = False
    if theirs['predictions'] != pred: agree = False; print('     differs in', name, {k: (pred[k], theirs['predictions'][k]) for k in pred if pred[k] != theirs['predictions'][k]})
    for k, v in pred.items(): seen.setdefault(k, set()).add(v)
    print('     %-24s %s' % (name, ''.join('T' if pred[k] else 'f' for k in sorted(pred))))
check('M2 two-seed analysis on six scenarios (real seed-17 labels, constructed seed-29 labels): 60 contrasts equal my independent implementation to 1e-9, with the same classifications', numbers)
check('M2 prediction decisions equal mine in all six scenarios, and each of the eight predictions is exercised both ways', agree and all(v == {True, False} for v in seen.values()), str({k: sorted(v) for k, v in seen.items() if v != {True, False}}))
# E2 anchors: the L and R endpoints the ladders will be joined to
anchors = {}
for task, m, rate in reg.E2:
    for lab in ('L', 'R'):
        if task == 'math': anchors[task, m, lab] = 100 * sum(old_scores[m, lab, 17, rate].values()) / 5000
        else:
            a = grid.Arm('h3' if m == reg.ANCHOR else 'h4', m, task, *SHAPE[lab], lr=rate); ids, labels, _ = prior.historical(REP, a); anchors[task, m, lab] = 100 * sum(labels['greedy'].values()) / len(ids)
exp = {('gsm8k', 'llama_instruct'): (49.51, 47.61), ('gsm8k', 'llama_base'): (15.47, 13.50), ('gsm8k', 'qwen_instruct'): (67.02, 65.66), ('math', 'llama_instruct'): (31.18, 24.88), ('math', 'qwen_instruct'): (45.80, 35.28)}
check('E2 joins to the right published endpoints: the L and R accuracies it loads equal the ten values in the Addendum 8 table', all(abs(anchors[t, m, 'L'] - v[0]) < 0.005 and abs(anchors[t, m, 'R'] - v[1]) < 0.005 for (t, m), v in exp.items()),
      str({k: round(v, 2) for k, v in anchors.items()}))
ids = list(range(5000)); mk = lambda n: {q: q < n for q in ids}
lad = lambda c: analysis.ladder(ids, {e: mk(n) for e, n in zip((2, 4, 8, 16), c)}, 3e-6)
r1 = lad((1500, 1400, 1300, 1200)); c = contrast({17: mk(1400)}, {17: mk(1500)}, ids); t = r1['contrasts']['E4_minus_L']
check('E2 ladder: strict decrease requires four strictly falling counts (ties fail), and its paired contrasts equal mine', r1['strictly_decreasing'] and not lad((1500, 1400, 1400, 1200))['strictly_decreasing'] and not lad((1500, 1400, 1300, 1300))['strictly_decreasing']
      and not lad((1500, 1501, 1300, 1200))['strictly_decreasing'] and max(abs(c['point'] - t['delta_pp']), abs(c['lo'] - t['lower95_pp']), abs(c['hi'] - t['upper95_pp'])) < 1e-9 and t['classification'] == c['cls'] and len(r1['contrasts']) == 4)
def e2(mathdrop, gdiffs):
    tables = {'math': {m: {'strictly_decreasing': sd, 'questions': 5000, 'correct': {2: 2000, 4: 2000 - dr}} for m, (sd, dr) in zip(reg.MODELS, mathdrop)},
              'gsm8k': {m: {'questions': 1319, 'correct': {2: 600, 4: 600 + x, 8: 600 + y}} for m, (x, y) in zip(('llama_instruct', 'llama_base', 'qwen_instruct'), gdiffs)}}
    return analysis.e2_predictions(tables)['predictions']
a_ = e2(((True, 75), (True, 75)), ((39, -39), (39, -39), (40, 0))); b_ = e2(((False, 74), (True, 75)), ((40, -40), (0, 0), (0, 0))); c_ = e2(((True, 75), (False, 200)), ((40, 0), (0, 0), (0, 0)))
check('E2 decisions at the boundaries: a 1.5-point drop on MATH counts (75 of 5,000) and 74 does not; within 3 points on GSM8K counts at 39 of 1,319 and not at 40; five of six is enough and four is not',
      a_ == {'E2-a': True, 'E2-b': True, 'E2-c': True, 'E2-g': True} and b_ == {'E2-a': False, 'E2-b': True, 'E2-c': False, 'E2-g': False} and c_ == {'E2-a': True, 'E2-b': False, 'E2-c': True, 'E2-g': True}, str((a_, b_, c_)))

print('\n[5] Packet hygiene')
sums = dict(reversed(l.split(None, 1)) for l in (PKT / 'SHA256SUMS').read_text().splitlines() if l.strip())
check('SHA256SUMS matches every listed packet file', bool(sums) and all(H((PKT / n.strip().lstrip('*')).read_bytes()) == h for n, h in sums.items()), str(len(sums)))
text = b'\n'.join(f.read_bytes() for f in PKT.iterdir() if f.is_file()).decode('utf-8', 'replace')
hits = [p for p in (r'/home/[a-z]', r'/Users/', r'/root/', r'hf_[A-Za-z0-9]{20,}', r'[\w.+-]+@[\w-]+\.(com|edu|cn|org)', r'ssh ', r'password', r'token\s*[:=]') if re.search(p, text)]
check('no user paths, credentials, addresses or tokens in the packet text', not hits, str(hits))
cpu = J(PKT / 'CPU_TESTS.json')
check('the packet reports a CPU-only run with no training or generation', cpu['status'] == 'passed' and cpu['cuda_visible_devices'] == '' and cpu['new_model_training_runs'] == 0 and cpu['new_model_generation_runs'] == 0 and cpu['tests']['failures'] == 0)

n_ok = sum(ok for _, ok in results); print('\n%d of %d checks passed' % (n_ok, len(results)))
json.dump({'commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(), 'base': BASE, 'passed': n_ok, 'total': len(results), 'checks': [{'check': t, 'ok': ok} for t, ok in results]},
          open(sys.argv[2], 'w'), indent=1, ensure_ascii=False)
sys.exit(0 if n_ok == len(results) else 1)
