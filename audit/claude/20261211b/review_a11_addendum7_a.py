"""Independent CPU pre-review of Addendum 7 packet A (H5, F1, T2) at a given commit.

Usage: python review_a11_addendum7_a.py SRC ADDENDUM_7.md V1_LLAMA.zip V1_QWEN.zip
  SRC is a checkout of the reviewed commit; run with SRC as the working directory.
Nothing here uses a GPU or loads a model. Expectations are written from the text of Addendum 7 (revision 1), not from
the tests of the reviewed commit. The analysis is compared with a separate implementation on synthetic scores.
"""
import contextlib, hashlib, io, itertools, json, re, sys, tempfile, zipfile
from collections import Counter
from math import log2, sqrt
from pathlib import Path
from unittest.mock import patch

SRC = Path(sys.argv[1]).resolve(); PROTOCOL = Path(sys.argv[2]).read_text()
V1_PACKETS = {'llama3': sys.argv[3], 'qwen': sys.argv[4]}
REP = SRC / 'reports/p012_20261111'; REV = REP / 'amendment11_addendum7_review_a_v1'
import numpy as np
from experiments.p012 import a11_addendum7 as reg, a11_addendum6 as reg6, a11_grid as grid, a11_v1 as v1, a11_addendum6_run as runner
from operations.p012 import a11_addendum7_analysis as ana, a11_addendum7_exec as entry

H = lambda b: hashlib.sha256(b).hexdigest()
J = lambda p: json.loads(Path(p).read_bytes())
results = []
def check(tag, cond, extra=''):
    results.append((tag, bool(cond))); print('  [%s] %s %s' % ('ok' if cond else 'FAIL', tag, extra)); return bool(cond)
def member(archive, name):
    with zipfile.ZipFile(REP / archive) as z: return z.read(name)

SH = {'L': (512, 1, 2), 'P': (4096, 1, 2), 'K8': (512, 8, 2), 'R': (512, 1, 16)}
ANCHOR, B, Q = 'llama_instruct', 'llama_base', 'qwen_instruct'
F1 = [(2048, 1, 2), (512, 4, 2), (4096, 1, 1), (4096, 1, 4), (4096, 2, 2), (4096, 4, 2)]
T2 = {'S2': (2048, 2, 2), 'S4': (1024, 4, 2)}

# ------------------------------------------------------------------ 1. cells, seeds, sampling scope
print('\n[1] Registered cells against the text of Addendum 7 (revision 1)')
exp = {}
for m in (B, Q):
    for lr in (1e-6, 3e-6, 1e-5):
        for s in SH.values(): exp[m, *s, lr, 29] = ('h5', True)
    for lr in (3e-6, 1e-5):
        for s in T2.values(): exp[m, *s, lr, 17] = ('t2', False)
for s in F1: exp[ANCHOR, *s, 3e-6, 17] = ('f1', True)
cells = list(reg.registered(grid.Arm)); got = {}
for a in cells:
    for seed in (17, 29):
        try: reg.disposition(a, seed); got[a.model, a.p, a.k, a.e, a.lr, seed] = (a.group, bool(reg.samples(a)))
        except ValueError: pass
check('38 registered arms with unique names, all GSM8K, device 0, no loss-curve or redraw flag',
      len(cells) == 38 == len({a.name for a in cells}) and all(a.task == 'gsm8k' and a.device == 0 and not a.loss_curve and not a.redraw for a in cells))
check('every admitted (arm, seed) cell and its sampling scope equal the protocol: H5 24 at seed 29, F1 6 and T2 8 at seed 17', got == exp, '%d cells' % len(got))
if got != exp:
    print('    only in code:', sorted(set(got.items()) - set(exp.items()))[:6]); print('    only in protocol:', sorted(set(exp.items()) - set(got.items()))[:6])
check('30 sampled endpoints: 24 H5 and 6 F1; none in T2', Counter(v[0] for v in got.values() if v[1]) == {'h5': 24, 'f1': 6})
order_h5 = [(a.model, a.lr, (a.p, a.k, a.e)) for a in cells if a.group == 'h5']
want_order = [(m, lr, s) for m in (B, Q) for lr in (3e-6, 1e-6, 1e-5) for s in SH.values()]
check('H5 registration order is the execution order of the protocol (student, then 3e-6, 1e-6, 1e-5, then L, P, K8, R)', order_h5 == want_order)
allarms = grid.arms(); old = {n: a for n, a in allarms.items() if a.group not in reg.GROUPS}
check('new names do not collide with earlier arms (earlier registry keeps all of its arms)', len(allarms) == len(old) + 38 and len(old) > 100, '%d earlier arms' % len(old))
h4 = [a for a in old.values() if a.group == 'h4']
check('the H5 arms are separate objects from the H4 arms of the same shape and rate (own names, own run directories)',
      all(reg.key(a, 29) != reg6.key(b, 17) and reg.key(a, 29) != reg6.key(b, 29) for a in cells if a.group == 'h5' for b in h4) and len(h4) >= 32)

# ------------------------------------------------------------------ 2. routes and the real parser
print('\n[2] Phase routes and seed admission')
ok = True; bad = []
for a in cells:
    for seed in (17, 29):
        adm = (a.model, a.p, a.k, a.e, a.lr, seed) in exp
        want = {'train': adm, 'greedy': adm, 'sampled': adm and exp[a.model, a.p, a.k, a.e, a.lr, seed][1]}
        for phase, w in want.items():
            try:
                argv = entry.route(phase, a, seed, 1, 1); g = True
                g &= (argv[1].endswith('a11_gpu_exec.py') and argv[2:4] == ['a11_grid', 'eval']) if phase != 'train' else argv[1:4] == ['-m', 'experiments.p012.a11_grid', 'train']
                g &= ('--sampled' in argv) == (phase == 'sampled') and argv[argv.index('--seed') + 1] == str(seed) and a.name in argv
            except ValueError:
                g = False
            if g != w: ok = False; bad.append((a.name, seed, phase, g, w))
check('train / greedy / sampled routes are admitted exactly for the registered cells (38 arms x 2 seeds x 3 phases)', ok, str(bad[:4]))
check('the entry pins the generation transport accepted earlier, byte-identical', entry.TRANSPORT_SHA == '9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc' and H((SRC / 'operations/p012/a11_gpu_exec.py').read_bytes()) == entry.TRANSPORT_SHA)
ok = True; why = []
with patch('experiments.p012.a11_addendum6_run.dispatch', return_value=True) as admit:
    def run(argv):
        n0 = admit.call_count
        with patch('sys.argv', ['grid', *argv]), contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            try: grid.main(); return admit.call_count == n0 + 1
            except SystemExit: return False
    for a in cells:
        s_ok, s_bad = (29, 17) if a.group == 'h5' else (17, 29)
        for argv, should in ((['check', a.name, '--seed', str(s_ok)], True), (['check', a.name, '--seed', str(s_bad)], False),
                             (['check', a.name], a.group != 'h5'),
                             (['eval', a.name, '--seed', str(s_ok), '--sampled'], a.group in ('h5', 'f1')),
                             (['train', a.name, '--seed', str(s_ok), '--sampled'], False)):
            if run(argv) != should: ok = False; why.append((argv, should))
    passed_registry = all(c.args[2] is reg for c in admit.call_args_list)
    n_before = admit.call_count
    for b in h4:
        if run(['check', b.name, '--seed', '29']): ok = False; why.append((b.name, 'h4 seed 29'))
    for name, b in list(old.items()):
        if b.group in reg6.GROUPS: continue
        if run(['check', name, '--sampled']): ok = False; why.append((name, 'sampled'))
    six = [c for c in admit.call_args_list[n_before:]]
check('through the real argument parser: H5 only with seed 29, F1 and T2 only with seed 17, --sampled only for H5 and F1 evaluations', ok, str(why[:4]))
check('the dispatcher receives the Addendum 7 registry for these arms; H4 arms still refuse seed 29; earlier arms still refuse --sampled', passed_registry and ok)

# ------------------------------------------------------------------ 3. data
print('\n[3] Training files')
table = re.findall(r'\|\s*(GSM8K|MATH)\s*\|\s*\((\d+),(\d+)\)[^|]*\|\s*[\d,]+\s*\|\s*`([0-9a-f]{64})`', PROTOCOL)
proto_new = {(int(p), int(k)): h for t, p, k, h in table if t == 'GSM8K'}
check('the three new GSM8K hashes in the code equal the three in the protocol text; the other seven are those of Addendum 6',
      len(proto_new) == 3 and all(reg.data.HASHES['gsm8k'][k] == v for k, v in proto_new.items()) and
      {k: v for k, v in reg.data.HASHES['gsm8k'].items() if k not in proto_new} == reg6.data.HASHES and len(reg6.data.HASHES) == 7)
proto = dict(reg.data.HASHES['gsm8k'])
src = J(REV / 'SOURCES.json'); rec = src['training_recipes']
tier = 'tier1_llama_instruct_gsm8k_s17_v1/%s_evidence.zip'
members = {(512, 1): tier % 'L', (4096, 1): tier % 'P', (512, 8): tier % 'K8', (1024, 4): tier % 'K4',
           (2048, 2): rec[f'{B}/p2048_k2_e2']['archive'], (2048, 1): rec[f'{ANCHOR}/p2048_k1_e2']['archive'],
           (512, 4): rec[f'{ANCHOR}/p512_k4_e2']['archive'], (4096, 2): rec[f'{ANCHOR}/p4096_k2_e2']['archive'], (4096, 4): rec[f'{ANCHOR}/p4096_k4_e2']['archive'],
           (1024, 1): 'amendment11_e1_s17_v1/a11_e1_llama_instruct_gsm8k_p1024_k1_e8_s17_v1_greedy_v1.zip'}
blob = {k: member(v, 'training/inputs/examples.jsonl') for k, v in members.items()}
check('each of the ten registered hashes is the training file inside a published archive of that shape', all(H(blob[k]) == proto[k] for k in proto) and set(blob) == set(proto))
rows = {k: [json.loads(l) for l in b.splitlines()] for k, b in blob.items()}; lines = {k: b.splitlines(keepends=True) for k, b in blob.items()}
par = lambda k: list(dict.fromkeys(r['parent_id'] for r in rows[k]))
order = par((4096, 1))
check('problem order: every file uses the first P problems of the 4,096-problem order', all(par(k) == order[:k[0]] for k in proto))
check('row counts: P x K rows, exactly K per problem, rows of a problem contiguous', all(len(rows[k]) == k[0] * k[1] and [r['parent_id'] for r in rows[k]] == [p for p in order[:k[0]] for _ in range(k[1])] for k in proto))
first = lambda k, n, P: [l for i, l in enumerate(lines[k]) if i % k[1] < n and i // k[1] < P]
check('nesting of the three new files: (512,4) is the first four solutions of K8; (4096,2) and (4096,4) start with the single-solution row; '
      '(4096,2) equals (2048,2) on the first 2,048 problems; (4096,4) equals (1024,4) on the first 1,024 and its first two solutions equal (4096,2)',
      first((512, 8), 4, 512) == lines[512, 4] and first((4096, 2), 1, 4096) == lines[4096, 1] and first((4096, 4), 1, 4096) == lines[4096, 1]
      and first((4096, 2), 2, 2048) == lines[2048, 2] and first((4096, 4), 4, 1024) == lines[1024, 4] and first((4096, 4), 2, 4096) == lines[4096, 2]
      and first((512, 4), 1, 512) == lines[512, 1])
check('no row above the 4,096-token limit for either tokenizer family', all(max(r['training_tokens'][f] for r in rows[k]) <= 4096 for k in proto for f in ('llama3', 'qwen')))
check('every pinned archive hash in SOURCES.json equals the published file', all(H((REP / v['archive']).read_bytes()) == v['sha256'] for v in rec.values()), '%d recipes' % len(rec))
data = J(REV / 'DATA.json')
check('host data receipt: protocol e1002b92, the same ten files (hash, bytes, rows)', data['protocol'].startswith('e1002b92') and set(data['files']) == {f'p{p}_k{k}' for p, k in proto}
      and all((data['files'][f'p{p}_k{k}']['sha256'], data['files'][f'p{p}_k{k}']['bytes'], data['files'][f'p{p}_k{k}']['rows']) == (proto[p, k], len(blob[p, k]), p * k) for p, k in proto))
tmp = tempfile.TemporaryDirectory(); private = Path(tmp.name)
for (p, k), b in blob.items():
    f = private / reg.data.relative_source('gsm8k', p, k); f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b)
ok = all(reg.data.bound_data(private, a)[1]['sha256'] == proto[a.p, a.k] for a in cells)
f = private / reg.data.relative_source('gsm8k', 4096, 4); b = f.read_bytes(); f.write_bytes(b[:1000] + bytes([b[1000] ^ 1]) + b[1001:])
try: reg.data.bound_data(private, next(a for a in cells if (a.p, a.k) == (4096, 4))); ok = False
except ValueError: pass
f.write_bytes(b)
check('the data binding accepts the files of all 38 arms and refuses a one-bit change', ok)

# ------------------------------------------------------------------ 4. recipes and CPU check rows
print('\n[4] Training recipes and the 38 check rows')
published = {(r['arm'], r['seed']): r for r in J(REV / 'CHECKS.json')['checks']}
mine = {}; ok_rows = ok_diff = ok_dose = True; worst = []; upd = Counter()
for a in cells:
    seed = 29 if a.group == 'h5' else 17
    row = json.loads(json.dumps(runner.describe(a, seed, private, grid.REPORT, reg))); mine[a.name, seed] = row
    ok_rows &= published.get((a.name, seed)) == row
    ref = rec[f'{a.model}/p{a.p}_k{a.k}_e{a.e}']; man = json.loads(member(ref['archive'], 'training/MANIFEST.json')); oldc = dict(man['config'])
    new = grid.arm_recipe(a, grid.model_spec(a), seed)[1]
    if oldc['output_dir'] != new['output_dir'] and oldc['output_dir'].endswith('/checkpoint'): oldc['output_dir'] = 'checkpoint'
    diff = {k for k in set(oldc) | set(new) if oldc.get(k) != new.get(k)}
    want = ({'learning_rate'} if a.lr != oldc['learning_rate'] else set()) | ({'seed', 'data_seed'} if seed != 17 else set())
    if diff != want: ok_diff = False; worst.append((a.name, seed, sorted(diff)))
    ok_diff &= (oldc['seed'], oldc['data_seed'], oldc['learning_rate'], man['model']['repo'], man['model']['revision']) == (17, 17, 1e-5, grid.MODEL_IDS[a.model], grid.model_spec(a)['revision'])
    ok_diff &= (new['learning_rate'], new['seed'], new['data_seed'], new['num_train_epochs']) == (a.lr, seed, seed, a.e)
    ok_diff &= (new['per_device_train_batch_size'], new['gradient_accumulation_steps'], new['lr_scheduler_type'], new['finetuning_type'], new['cutoff_len'], new.get('warmup_steps', 0)) == (8, 1, 'cosine', 'full', 4096, 0)
    d = man['dose']; u = a.p * a.k * a.e // 8; upd[a.group, u] += 1
    ok_dose &= (d['parents'], d['paths_per_parent'], d['epochs'], d['expected_updates']) == (a.p, a.k, a.e, u) and man['dataset']['sha256'] == proto[a.p, a.k]
    ok_dose &= row['training']['dose']['expected_updates'] == u and row['training']['data']['sha256'] == proto[a.p, a.k] and row['model'] == grid.MODEL_IDS[a.model]
check('my 38 check rows, regenerated from published archives, equal the published CHECKS.json rows', ok_rows and set(mine) == set(published), '%d rows' % len(mine))
check('each requested recipe differs from the original 1e-5, seed-17 recipe of the same student and shape only in learning rate (and the two seed fields for seed 29); batch 8, cosine, full fine-tuning',
      ok_diff, str(worst[:3]))
check('doses equal P x K x E / 8 and the reference archives have the same shape and file', ok_dose, str(dict(sorted(upd.items()))))
check('update counts: H5 6 x 128 and 18 x 1,024; T2 8 x 1,024; F1 512, 512, 512, 2,048, 2,048, 4,096',
      upd == {('h5', 128): 6, ('h5', 1024): 18, ('t2', 1024): 8, ('f1', 512): 3, ('f1', 2048): 2, ('f1', 4096): 1})

# ------------------------------------------------------------------ 5. sampling
print('\n[5] Sampled evaluation')
ident = {'model', 'revision', 'training_run_id', 'checkpoint_manifest_sha256', 'chat_template_file'}
ok_cfg = ok_v1 = True; n_s = 0
v1cfg = {fam: json.loads(zipfile.ZipFile(p).read('evaluation/generation/MANIFEST.json')) for fam, p in V1_PACKETS.items()}
for (name, seed), row in mine.items():
    a = allarms[name]
    if 'sampling_configuration' not in row:
        ok_cfg &= not reg.samples(a); continue
    n_s += 1; g, s = row['greedy_configuration'], row['sampling_configuration']
    ok_cfg &= {k for k in set(g) | set(s) if g.get(k) != s.get(k)} == {'temperature', 'n'} and (s['temperature'], s['n'], s['top_p'], s['top_k'], s['seed'], s['max_tokens'], s['max_model_len']) == (0.7, 8, 1.0, -1, 17, 4096, 8192)
    ref = v1cfg[a.family]['config']
    ok_v1 &= {k: v for k, v in s.items() if k not in ident} == {k: v for k, v in ref.items() if k not in ident}
    ok_v1 &= H((SRC / 'experiments/p012/templates' / (a.family + '.jinja')).read_bytes()) == v1cfg[a.family]['chat_template_sha256']
check('30 sampled requests; each differs from its greedy request only in temperature (0.7) and draws (8)', ok_cfg and n_s == 30, '%d requests' % n_s)
check('each sampled request equals the configuration recorded in a published V1 packet of the same template family, apart from the model identity fields; same template bytes', ok_v1)
check('draw seeds are 20261203 + 8 x position + draw, all distinct over 1,319 x 8', len({v1.sample_seed(i, 8, d) for i in range(1319) for d in range(8)}) == 10552 and all(v1.sample_seed(i, 8, d) == 20261203 + 8 * i + d for i in (0, 1, 777, 1318) for d in range(8)))
check('same seed rule string as the published V1 packets', v1.SEED_RULE == v1cfg['llama3']['seed_rule'] == v1cfg['qwen']['seed_rule'])
samp = J(REV / 'SAMPLING.json')
check('packet SAMPLING.json lists the same 30 requests', len(samp['requests']) == 30 and all(samp['requests'][reg.key(allarms[n], s)]['requested'] == r['sampling_configuration'] for (n, s), r in mine.items() if 'sampling_configuration' in r))

# ------------------------------------------------------------------ 6. first-step loss helper
print('\n[6] First-step loss comparison')
r1 = reg.smoke(0.4926, {'x': 0.4928}); r2 = reg.smoke(0.4926, {'x': 0.49281}); r3 = reg.smoke(0.4926, {}); r4 = reg.smoke(0.4926, {'x': 0.4926, 'y': 0.4930})
check('tolerance 0.0002 inclusive; any reference outside it fails; no reference gives no verdict', r1['pass'] is True and r2['pass'] is False and r3['pass'] is None and r4['pass'] is False)

# ------------------------------------------------------------------ 7. analysis
print('\n[7] Analysis')
replay = ana.h4_replay(grid.REPORT)
check('replay of the 32 H4 seed-17 endpoints equals the published Addendum 6 analysis and the packet copy', replay['matched'] and json.loads(json.dumps(replay)) == J(REV / 'H4_REPLAY.json') and len(replay['endpoints']) == 32)
table_txt = re.findall(r'\|\s*\((\d+),(\d+),(\d+)\)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|', PROTOCOL)
frozen = {(int(p), int(k), int(e)): (float(a), float(b), float(c)) for p, k, e, a, b, c in table_txt}
check('the six frozen F1 forecasts and both control columns in the code equal the protocol table', frozen == ana.FROZEN_F1 and len(frozen) == 6)
co = dict(a=49.697, b=1.567, c=1.529, s=-0.821)
fm = lambda p, k, e, c=None: co['a'] + co['b'] * log2(p / 512) + (co['c'] if c is None else c) * log2(k) + co['s'] * log2(e / 2)
gap = max(max(abs(fm(*s) - frozen[s][0]), abs(fm(*s, c=co['s']) - frozen[s][1])) for s in frozen)
check('the frozen forecasts and the c = s control are the rule at the frozen coefficients, up to the rounding of the three-decimal coefficients (within 0.01); the code scores against the frozen table',
      ana.COEFFICIENTS == co and gap < 0.01, 'largest gap %.4f pp' % gap)
near = {(2048, 1, 2): 'P', (512, 4, 2): 'K8', (4096, 1, 1): 'P', (4096, 1, 4): 'P', (4096, 2, 2): 'P', (4096, 4, 2): 'P'}
anchors = {'L': 49.70, 'P': 54.40, 'K8': 54.28, 'R': 47.23}
check('the nearest-anchor column is the two-seed 3e-6 anchor named in the protocol (K8 for (512,4,2), P for the rest)', all(frozen[s][2] == anchors[near[s]] for s in frozen))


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
    return {s: {q: t[for_odd if i % 2 == 0 else for_even][q] for i, q in enumerate(order)} for s, t in by_seed.items()}, (for_even, for_odd, whole)


def my_contrast(fa, fb):
    seeds = sorted(fa); qs = sorted(fa[seeds[0]])
    d = [sum(float(fa[s][q]) - float(fb[s][q]) for s in seeds) / len(seeds) for q in qs]; point, lo, hi = boot(d)
    per = [100 * sum(float(fa[s][q]) - float(fb[s][q]) for q in qs) / len(qs) for s in seeds]
    thr = abs(point) >= 3 and (lo > 0 or hi < 0)
    if len(seeds) == 1: cls = 'threshold_met' if thr else 'below_threshold'
    elif thr and (all(x > 0 for x in per) or all(x < 0 for x in per)): cls = 'clear'
    elif lo > -3 and hi < 3: cls = 'equivalent'
    else: cls = 'indeterminate'
    return dict(point=point, lo=lo, hi=hi, cls=cls)

up = lambda c: c['cls'] in ('clear', 'threshold_met') and c['point'] > 0          # A - B reaches the bar with A higher
flat = lambda c: c['cls'] not in ('clear', 'threshold_met')                        # the bar is reached in neither direction
acc = lambda v: 100 * sum(v.values()) / len(v)
RATES = (1e-6, 3e-6, 1e-5)


def my_h5(G, S, order):
    out = {}; same = 0; lower = 0; con = {}
    for m in (B, Q):
        fit2 = {lab: my_fit({s: {r: G[m, lab, s, r] for r in RATES} for s in (17, 29)}, order) for lab in SH}
        fit1 = {lab: my_fit({29: {r: S[m, lab, 29, r] for r in RATES}}, order) for lab in SH}
        con[m, 'g'] = {(a, b): my_contrast(fit2[a][0], fit2[b][0]) for a, b in (('P', 'L'), ('P', 'K8'), ('P', 'R'), ('L', 'R'), ('K8', 'R'))}
        con[m, 's'] = {(a, b): my_contrast(fit1[a][0], fit1[b][0]) for a, b in (('P', 'L'), ('P', 'K8'), ('P', 'R'), ('L', 'R'), ('K8', 'R'))}
        for lab in SH:
            same += my_select({r: G[m, lab, 17, r] for r in RATES}, order) == my_select({r: G[m, lab, 29, r] for r in RATES}, order)
            lower += sum(acc(S[m, lab, 29, r]) < acc(G[m, lab, 29, r]) for r in RATES)
    bg, qg, bs, qs = con[B, 'g'], con[Q, 'g'], con[B, 's'], con[Q, 's']
    p = {'H5-a': up(bg['P', 'K8']), 'H5-b': flat(bg['L', 'R']), 'H5-c': up(qg['P', 'K8']), 'H5-d': qg['P', 'K8']['cls'] == 'equivalent',
         'H5-e': up(qg['K8', 'R']), 'H5-f': up(bg['P', 'R']) and up(qg['P', 'R']), 'H5-g': flat(qg['L', 'R']), 'H5-h': same >= 6,
         'H5-i': up(bs['P', 'K8']), 'H5-j': up(qs['P', 'K8']), 'H5-k': flat(qs['L', 'R']), 'H5-l': lower >= 20}
    return p, con, same, lower


def my_f1(G, S, order):
    lab = lambda s: 'p%d_k%d_e%d' % s
    err = {s: [acc(G[ANCHOR, lab(s), 17, 3e-6]) - t for t in frozen[s]] for s in F1}
    rm = lambda cells, j: sqrt(sum(err[s][j] ** 2 for s in cells) / len(cells))
    multi = [s for s in F1 if s[1] > 1]
    c = my_contrast({17: S[ANCHOR, lab((4096, 4, 2)), 17, 3e-6]}, {17: S[ANCHOR, 'P', 17, 3e-6]})
    return {'F1-a': sum(abs(err[s][0]) <= 4 for s in F1) >= 5, 'F1-b': abs(err[4096, 1, 1][0]) <= 4, 'F1-c': rm(F1, 0) < rm(F1, 2),
            'F1-d': rm(multi, 0) < rm(multi, 1), 'F1-e': c['point'] > 0 and (c['lo'] > 0 or c['hi'] < 0)}, (rm(F1, 0), rm(F1, 1), rm(F1, 2), rm(multi, 0), rm(multi, 1)), c, len(multi)


def my_t2(G, order):
    con = {}
    for m in (B, Q):
        ft = {lab: my_fit({17: {r: G[m, lab, 17, r] for r in (3e-6, 1e-5)}}, order) for lab in ('P', 'S2', 'S4', 'K8')}
        con[m] = {(a, b): my_contrast(ft[a][0], ft[b][0]) for a, b in (('P', 'S2'), ('P', 'S4'), ('S4', 'K8'))}
    return {'T2-a': flat(con[B]['P', 'S2']), 'T2-b': con[B]['S4', 'K8']['point'] >= 0, 'T2-c': flat(con[Q]['P', 'S2']), 'T2-d': up(con[Q]['P', 'S4'])}, con


def synthetic(rng, n, level, noise=0.6, sampled_shift=-0.08):
    order = ['gsm8k/test/%04d' % i for i in range(n)]; ability = rng.normal(0, 1.2, n); G, S = {}, {}
    def put(m, lab, s, r, sampled):
        z = ability + level(m, lab, s, r) + rng.normal(0, noise, n); p = 1 / (1 + np.exp(-2.2 * z))
        G[m, lab, s, r] = {q: bool(p[i] > 0.5) for i, q in enumerate(order)}
        if sampled:
            ps = 1 / (1 + np.exp(-2.2 * (z + sampled_shift))); draws = rng.random((n, 8)) < ps[:, None]
            S[m, lab, s, r] = {q: float(draws[i].mean()) for i, q in enumerate(order)}
    for m in (B, Q):
        for lab in SH:
            for r in (1e-6, 3e-6, 1e-5, 3e-5): put(m, lab, 17, r, False)
            for r in RATES: put(m, lab, 29, r, True)
        for lab in T2:
            for r in (3e-6, 1e-5): put(m, lab, 17, r, False)
    put(ANCHOR, 'P', 17, 3e-6, True)
    for s in F1: put(ANCHOR, 'p%d_k%d_e%d' % s, 17, 3e-6, True)
    return order, G, S


base = {ANCHOR: 0.0, B: -1.2, Q: 0.8}
arm = {'L': -0.15, 'P': 0.14, 'K8': 0.02, 'R': -0.2, 'S2': 0.12, 'S4': 0.05}
shift = {1e-6: -0.05, 3e-6: 0.0, 1e-5: -0.06, 3e-5: -0.5}
f1_lv = {'P': 0.0, 'p2048_k1_e2': -0.05, 'p512_k4_e2': -0.06, 'p4096_k1_e1': 0.02, 'p4096_k1_e4': -0.03, 'p4096_k2_e2': 0.05, 'p4096_k4_e2': 0.12}
def lv_a(m, lab, s, r):       # new problems clearly ahead of new solutions and of repetition; best rate in the middle
    if m == ANCHOR: return f1_lv[lab]
    return base[m] + shift[r] + arm[lab] * (2.2 if m == B else 1.6)
def lv_b(m, lab, s, r):       # everything nearly equal, strongly paired: equivalence and ties
    if m == ANCHOR: return 0.0
    return base[m] + shift[r] * 0.2 + 0.005 * (lab == 'P')
def lv_c(m, lab, s, r):       # the two seeds disagree in direction and in the best rate; sampled above greedy
    if m == ANCHOR: return {'P': 0.3}.get(lab, -0.9 if 'k4' in lab or 'k2' in lab else -0.2)
    sign = 1 if s == 17 else -1
    return base[m] + sign * arm[lab] * 1.8 + (shift[r] if s == 17 else -shift[r])
def lv_d(m, lab, s, r):       # the reverse picture: repetition and new solutions on top, lowest rate best
    if m == ANCHOR: return {'P': 0.0, 'p4096_k4_e2': -0.5, 'p4096_k2_e2': -0.4, 'p512_k4_e2': 0.4}.get(lab, 0.6)
    return base[m] + {1e-6: 0.15, 3e-6: 0.0, 1e-5: -0.2, 3e-5: -0.6}[r] + {'L': -0.3, 'P': -0.25, 'K8': 0.2, 'R': 0.25, 'S2': 0.3, 'S4': 0.35}[lab]
f1_fit = {'P': 0.15, 'p2048_k1_e2': 0.095, 'p512_k4_e2': 0.093, 'p4096_k1_e1': 0.176, 'p4096_k1_e4': 0.121, 'p4096_k2_e2': 0.2, 'p4096_k4_e2': 0.32}
def lv_f(m, lab, s, r):       # the rule holds for the anchor; for the other students four solutions fall below eight
    if m == ANCHOR: return f1_fit[lab]
    return base[m] + shift[r] + {'L': -0.3, 'P': 0.3, 'K8': 0.2, 'R': -0.25, 'S2': 0.3, 'S4': -0.1}[lab]
scen = [('F (rule holds, four solutions below eight)', 1319, dict(level=lv_f, noise=0.3)), ('A (new problems ahead)', 1319, dict(level=lv_a)), ('B (near equality, strongly paired)', 1319, dict(level=lv_b, noise=0.05, sampled_shift=-0.3)),
        ('C (seeds disagree, sampled above greedy)', 700, dict(level=lv_c, sampled_shift=0.25)), ('D (reverse picture)', 900, dict(level=lv_d, noise=0.3)),
        ('E (new problems ahead, small test set)', 400, dict(level=lv_a, noise=0.9))]
rng = np.random.default_rng(7); allp = allc = True; seen_t = Counter(); seen_f = Counter()
for tagname, n, kw in scen:
    order, G, S = synthetic(rng, n, **kw); scores = {'greedy': G, 'sampled': S}
    t5, tf, tt = ana.h5(order, scores), ana.f1(order, scores), ana.t2(order, scores)
    m5, con, same, lower = my_h5(G, S, order); mf, rms, cf, nm = my_f1(G, S, order); mt, cont = my_t2(G, order)
    okp = t5['predictions'] == m5 and tf['predictions'] == mf and tt['predictions'] == mt
    okc = t5['same_best_out_of_8'] == same and t5['sampled_lower_out_of_24'] == lower and nm == 3
    close = lambda t, c: abs(t['delta_pp'] - c['point']) < 1e-9 and abs(t['lower95_pp'] - c['lo']) < 1e-9 and abs(t['upper95_pp'] - c['hi']) < 1e-9 and t['classification'] == c['cls']
    for m in (B, Q):
        for (a, b), c in con[m, 'g'].items(): okc &= close(t5['models'][m]['greedy']['crossfit_contrasts'][f'{a}_minus_{b}'], c)
        for (a, b), c in con[m, 's'].items(): okc &= close(t5['models'][m]['sampled']['crossfit_contrasts'][f'{a}_minus_{b}'], c)
        for (a, b), c in cont[m].items(): okc &= close(tt['models'][m]['crossfit_contrasts'][f'{a}_minus_{b}'], c)
    okc &= close(tf['sampled_4096_4_minus_P'], cf)
    okc &= all(abs(x - y) < 1e-9 for x, y in zip(rms, (tf['rmse_pp']['formula'], tf['rmse_pp']['repeat'], tf['rmse_pp']['nearest'], tf['rmse_k_gt_1_pp']['formula'], tf['rmse_k_gt_1_pp']['repeat'])))
    allp &= okp; allc &= okc; mine_all = {**m5, **mf, **mt}
    for k, v in mine_all.items(): (seen_t if v else seen_f)[k] += 1
    cls2 = Counter(c['cls'] for m in (B, Q) for c in con[m, 'g'].values()); cls1 = Counter(c['cls'] for m in (B, Q) for c in con[m, 's'].values())
    print('      %s: true %d of 21; two-seed classes %s; sampled single-seed %s; same best rate %d/8; sampled lower %d/24' % (tagname, sum(mine_all.values()), dict(cls2), dict(cls1), same, lower))
    if not okp: print('        differences:', {k: v for k, v in {**t5['predictions'], **tf['predictions'], **tt['predictions']}.items() if v != mine_all[k]})
check('all 21 predictions (H5-a to H5-l, F1-a to F1-e, T2-a to T2-d): the reviewed analysis and my separate implementation agree on every synthetic scenario', allp)
check('cross-fitted contrasts (points, intervals, classes), the two H5 counts and the F1 errors agree to 1e-9', allc)
both = sorted(k for k in seen_t if k in seen_f)
print('      predictions seen both true and false across the scenarios: %d of 21' % len(both))
print('      only ever true:', sorted(k for k in seen_t if k not in seen_f), '| only ever false:', sorted(k for k in seen_f if k not in seen_t))

order, G, S = synthetic(np.random.default_rng(1), 300, lv_a)
del G[Q, 'K8', 29, 1e-6]
from operations.p012 import a11_addendum6_analysis as prev
t = prev.available(lambda: ana.h5(order, {'greedy': G, 'sampled': S}))
check('a missing registered endpoint leaves the block pending instead of dropping the rate', set(t) == {'pending'})

n_ok = sum(v for _, v in results); print('\nchecks passed: %d of %d' % (n_ok, len(results)))
json.dump({'reviewed_commit': sys.argv[5] if len(sys.argv) > 5 else None, 'checks': [{'check': t, 'passed': v} for t, v in results]}, open(sys.argv[6] if len(sys.argv) > 6 else 'REVIEW_A7A.json', 'w'), indent=1)
sys.exit(0 if n_ok == len(results) else 1)
