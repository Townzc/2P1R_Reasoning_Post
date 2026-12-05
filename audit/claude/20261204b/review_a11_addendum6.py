"""Independent CPU pre-review of the Addendum 6 paths at a given commit (cells, seeds, data, recipes, sampling, analysis).

Usage: python review_a11_addendum6.py SRC ADDENDUM_6.md OLD_V1.py V1_LLAMA.zip V1_QWEN.zip [quick]
  SRC is an export of the reviewed commit holding experiments/p012, operations/p012, analysis/ and, under
  reports/p012_20261111/, the review package, amendment11_grid_review_v1/, c1/ and every archive named by SOURCES.json.
  Run with SRC as the working directory. ADDENDUM_6.md is the frozen protocol text; OLD_V1.py is the sampled-evaluation
  worker at the previously reviewed head; the two zips are published V1 sampled packets (one per chat-template family).
Nothing here uses a GPU or loads a model. The expectations are written from the text of Addendum 6, not from the tests
of the reviewed commit. The analysis is compared with a separate implementation of section 4 and section 5 on synthetic
question-level scores.
"""
import ast, contextlib, hashlib, io, itertools, json, re, sys, tempfile, zipfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

SRC = Path(sys.argv[1]).resolve(); PROTOCOL = Path(sys.argv[2]).read_text(); OLD_V1 = Path(sys.argv[3]).read_text()
V1_PACKETS = {'llama3': sys.argv[4], 'qwen': sys.argv[5]}; QUICK = len(sys.argv) > 6
REP = SRC / 'reports/p012_20261111'; REV = REP / 'amendment11_addendum6_review_v1'
import numpy as np
from experiments.p012 import a11_addendum6 as reg, a11_grid as grid, a11_v1 as v1, a11_addendum6_run as runner
from operations.p012 import a11_addendum6_analysis as ana, a11_addendum6_exec as entry

H = lambda b: hashlib.sha256(b).hexdigest()
J = lambda p: json.loads(Path(p).read_bytes())
results = []
def check(tag, cond, extra=''):
    results.append((tag, bool(cond))); print('  [%s] %s %s' % ('ok' if cond else 'FAIL', tag, extra)); return bool(cond)
def member(archive, name):
    with zipfile.ZipFile(REP / archive) as z: return z.read(name)

SH = {'L': (512, 1, 2), 'P': (4096, 1, 2), 'K8': (512, 8, 2), 'R': (512, 1, 16)}
ANCHOR = 'llama_instruct'

# ------------------------------------------------------------------ 1. cells, seeds, dispositions, sampling scope
print('\n[1] Registered cells against the text of Addendum 6')
exp = {}
for lab, s in SH.items():
    exp[ANCHOR, *s, 1e-6, 17] = ('h3', 'train', True)
    for lr in (3e-6, 1e-5): exp[ANCHOR, *s, lr, 17] = ('h3', 'retained_h1_h2', True)
    for lr in (1e-6, 3e-6, 1e-5): exp[ANCHOR, *s, lr, 29] = ('h3', 'train', True)
    for seed in (17, 29): exp[ANCHOR, *s, 3e-7, seed] = ('h3', 'conditional', True)
    for m in ('llama_base', 'qwen_instruct'):
        for lr in (1e-6, 3e-6, 1e-5, 3e-5):
            exp[m, *s, lr, 17] = ('h4', 'reuse_b0' if (m == 'qwen_instruct' and lr == 1e-5 and lab in ('L', 'P')) else 'train', False)
        for lr in (3e-7, 1e-4): exp[m, *s, lr, 17] = ('h4', 'conditional', False)
for s in ((2048, 2, 2), (1024, 4, 2)):
    for lr in (3e-6, 1e-5): exp[ANCHOR, *s, lr, 17] = ('t1', 'train', lr == 3e-6)
for s in ((2048, 1, 4), (1024, 1, 8)): exp[ANCHOR, *s, 3e-6, 17] = ('t1', 'train', True)
for m in (ANCHOR, 'qwen_instruct'): exp[m, 0, 1, 2, 1e-5, 17] = ('u1', 'untuned', True)

cells = list(reg.registered(grid.Arm)); got = {}
for a in cells:
    for seed in (17, 29):
        if seed == 17 or reg.secondary_seed(a):
            got[a.model, a.p, a.k, a.e, a.lr, seed] = (a.group, reg.disposition(a, seed), bool(reg.samples(a)))
check('72 registered arms with unique names, all GSM8K, device 0, no loss-curve flag', len(cells) == 72 == len({a.name for a in cells}) and all(a.task == 'gsm8k' and a.device == 0 and not a.loss_curve and not a.redraw for a in cells))
check('every (arm, seed) cell, its disposition and its sampling scope equal the protocol table', got == exp, '%d cells' % len(got))
if got != exp:
    print('    only in code:', sorted(set(got.items()) - set(exp.items()))[:6]); print('    only in protocol:', sorted(set(exp.items()) - set(got.items()))[:6])
from collections import Counter
cnt = Counter(v[1] for v in got.values()); print('      dispositions:', dict(cnt))
check('52 new unconditional fits, 24 conditional slots, 8 retained, 2 reused, 2 untuned', (cnt['train'], cnt['conditional'], cnt['retained_h1_h2'], cnt['reuse_b0'], cnt['untuned']) == (52, 24, 8, 2, 2))
samp = [k for k, v in got.items() if v[2]]; cond_s = [k for k in samp if got[k][1] == 'conditional']
check('30 unconditional sampled endpoints (24 H3, 2 U1, 4 T1) and 8 conditional ones', len(samp) - len(cond_s) == 30 and len(cond_s) == 8 and Counter(got[k][0] for k in samp if k not in cond_s) == {'h3': 24, 'u1': 2, 't1': 4})
allarms = grid.arms(); old_names = [n for n, a in allarms.items() if a.group not in reg.GROUPS]
check('new names do not collide with earlier arms; earlier arms keep their count', len(allarms) == len(old_names) + 72)
old_tree = ast.parse(Path(sys.argv[3]).with_name('a11_grid_at_1acd97b9.py').read_text()) if Path(sys.argv[3]).with_name('a11_grid_at_1acd97b9.py').exists() else None
if old_tree:
    def fsrc(tree, name): return next(ast.dump(n) for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    new_tree = ast.parse((SRC / 'experiments/p012/a11_grid.py').read_text())
    same = {n: fsrc(old_tree, n) == fsrc(new_tree, n) for n in ('model_spec', 'lengths_and_encoder', 'loss_sets', 'losses', 'evaluate', 'write_evidence', 'provenance')}
    check('grid functions outside the declared diff are unchanged (AST-identical)', all(same.values()), str({k: v for k, v in same.items() if not v}))

# ------------------------------------------------------------------ 2. routes and the real parser
print('\n[2] Phase routes and seed admission')
ok = True; bad = []
for a in cells:
    for seed in (17, 29):
        admissible = seed == 17 or (a.group == 'h3')
        disp = reg.disposition(a, seed)
        want = {'train': admissible and disp in ('train', 'conditional'), 'greedy': admissible and disp not in ('retained_h1_h2', 'reuse_b0'),
                'sampled': admissible and (a.model, a.p, a.k, a.e, a.lr, seed) in exp and exp[a.model, a.p, a.k, a.e, a.lr, seed][2]}
        for phase, w in want.items():
            try:
                argv = entry.route(phase, a, seed, 1, 1); g = True
                g &= (argv[1].endswith('a11_gpu_exec.py') and argv[2:4] == ['a11_grid', 'eval']) if phase != 'train' else argv[1:4] == ['-m', 'experiments.p012.a11_grid', 'train']
                g &= ('--sampled' in argv) == (phase == 'sampled') and argv[argv.index('--seed') + 1] == str(seed) and a.name in argv
            except ValueError:
                g = False
            if g != w: ok = False; bad.append((a.name, seed, phase, g, w))
check('train / greedy / sampled routes are admitted exactly for the registered cells (72 arms x 2 seeds x 3 phases)', ok, str(bad[:4]))
check('the entry pins the generation transport accepted earlier', entry.TRANSPORT_SHA == '9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc' and H((SRC / 'operations/p012/a11_gpu_exec.py').read_bytes()) == entry.TRANSPORT_SHA)
ok = True
with patch('experiments.p012.a11_addendum6_run.dispatch', return_value=True) as admit:
    for a in cells:
        for extra, should in ((['--seed', '29'], a.group == 'h3'), (['--sampled'], bool(reg.samples(a)))):
            n0 = admit.call_count
            with patch('sys.argv', ['grid', 'check', a.name, *extra]), contextlib.redirect_stderr(io.StringIO()):
                try: grid.main(); went = admit.call_count == n0 + 1
                except SystemExit: went = False
            ok &= went == should
    for name in old_names[:40]:
        with patch('sys.argv', ['grid', 'check', name, '--sampled']), contextlib.redirect_stderr(io.StringIO()):
            try: grid.main(); ok = False
            except SystemExit: pass
            except Exception: pass
check('through the real argument parser: seed 29 only for H3 arms, --sampled only inside the sampling scope and never for earlier arms', ok)

# ------------------------------------------------------------------ 3. data
print('\n[3] Training files')
table = dict(re.findall(r'\|\s*\((\d+,\d+)\)[^|]*\|\s*[\d,]+\s*\|\s*`([0-9a-f]{64})`', PROTOCOL))
proto = {tuple(int(x) for x in k.split(',')): v for k, v in table.items()}
check('seven hashes in the code equal the seven in the protocol text', proto == reg.data.HASHES and len(proto) == 7)
src = J(REV / 'SOURCES.json'); rec = src['training_recipes']
members = {(512, 1): 'tier1_llama_instruct_gsm8k_s17_v1/L_evidence.zip', (4096, 1): 'tier1_llama_instruct_gsm8k_s17_v1/P_evidence.zip',
           (512, 8): 'tier1_llama_instruct_gsm8k_s17_v1/K8_evidence.zip', (1024, 4): 'tier1_llama_instruct_gsm8k_s17_v1/K4_evidence.zip',
           (2048, 2): 'a8_b03_llama_instruct_gsm8k_p2048_k2_e2_s17_20261114_v1_results/evidence.zip',
           (2048, 1): 'amendment11_e1_s17_v1/a11_e1_llama_instruct_gsm8k_p2048_k1_e4_s17_v1_greedy_v1.zip',
           (1024, 1): 'amendment11_e1_s17_v1/a11_e1_llama_instruct_gsm8k_p1024_k1_e8_s17_v1_greedy_v1.zip'}
blob = {k: member(v, 'training/inputs/examples.jsonl') for k, v in members.items()}
check('each registered hash is the training file inside a published archive of that shape', all(H(blob[k]) == proto[k] for k in proto))
rows = {k: [json.loads(l) for l in b.splitlines()] for k, b in blob.items()}; lines = {k: b.splitlines(keepends=True) for k, b in blob.items()}
par = lambda k: list(dict.fromkeys(r['parent_id'] for r in rows[k]))
order = par((4096, 1))
check('problem order: every file uses the first P problems of the 4,096-problem order', all(par(k) == order[:k[0]] for k in proto))
check('row counts: P x K rows, exactly K per problem, rows of a problem contiguous', all(len(rows[k]) == k[0] * k[1] and [r['parent_id'] for r in rows[k]] == [p for p in order[:k[0]] for _ in range(k[1])] for k in proto))
first = lambda k, n, P: [l for i, l in enumerate(lines[k]) if i % k[1] < n and i // k[1] < P]
check('nesting: the single-solution files are prefixes of one another', all(lines[a, 1] == lines[4096, 1][:a] for a in (512, 1024, 2048)))
check('nesting: first solution of K8, K4 and K2 rows is the single-solution row of that problem', first((512, 8), 1, 512) == lines[512, 1] and first((1024, 4), 1, 1024) == lines[1024, 1] and first((2048, 2), 1, 2048) == lines[2048, 1])
check('nesting: first two solutions of K4 equal K2 on the first 1,024 problems; first four of K8 equal K4 on the first 512', first((1024, 4), 2, 1024) == first((2048, 2), 2, 1024) and first((512, 8), 4, 512) == first((1024, 4), 4, 512))
check('no row above the 4,096-token limit for either tokenizer family', all(max(r['training_tokens'][f] for r in rows[k]) <= 4096 for k in proto for f in ('llama3', 'qwen')))
check('the 12 main-grid recipe archives (three students x L, P, K8, R) carry the same four training files', all(
    H(member(rec[f'{m}/p{p}_k{k}_e{e}']['archive'], 'training/inputs/examples.jsonl')) == proto[p, k] for m in (ANCHOR, 'llama_base', 'qwen_instruct') for p, k, e in SH.values()))
check('every pinned archive hash in SOURCES.json equals the published file', all(H((REP / v['archive']).read_bytes()) == v['sha256'] for part in ('greedy', 'training_recipes') for v in src[part].values()))
data = J(REV / 'DATA.json')['files']
check('host data receipt lists the same seven files (hash, bytes, rows)', all((data[f'p{p}_k{k}']['sha256'], data[f'p{p}_k{k}']['bytes'], data[f'p{p}_k{k}']['rows']) == (proto[p, k], len(blob[p, k]), p * k) for p, k in proto))
tmp = tempfile.TemporaryDirectory(); private = Path(tmp.name)
for (p, k), b in blob.items():
    f = private / reg.data.relative_source(p, k); f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b)
ok = all(reg.data.bound_data(private, p, k)[1]['sha256'] == proto[p, k] for p, k in proto)
f = private / reg.data.relative_source(2048, 2); b = f.read_bytes(); f.write_bytes(b[:1000] + bytes([b[1000] ^ 1]) + b[1001:])
try: reg.data.bound_data(private, 2048, 2); ok = False
except ValueError: pass
f.write_bytes(b)
check('the data binding accepts the seven files and refuses a one-bit change', ok)

# ------------------------------------------------------------------ 4. recipes and CPU check rows
print('\n[4] Training recipes and the 88 check rows')
published = {(r['arm'], r['seed']): r for r in J(REV / 'CHECKS.json')['checks']}
mine = {}; ok_rows = True; ok_diff = True; ok_dose = True; worst = []
for a in cells:
    for seed in (17, 29):
        if (a.model, a.p, a.k, a.e, a.lr, seed) not in exp: continue
        row = json.loads(json.dumps(runner.describe(a, seed, private, grid.REPORT))); mine[a.name, seed] = row
        ok_rows &= published.get((a.name, seed)) == row
        if not a.p: continue
        ref = rec[f'{a.model}/p{a.p}_k{a.k}_e{a.e}']; man = json.loads(member(ref['archive'], 'training/MANIFEST.json')); old = dict(man['config'])
        new = grid.arm_recipe(a, grid.model_spec(a), seed)[1]
        if old['output_dir'] != new['output_dir'] and old['output_dir'].endswith('/checkpoint'): old['output_dir'] = 'checkpoint'
        diff = {k for k in set(old) | set(new) if old.get(k) != new.get(k)}
        want = ({'learning_rate'} if a.lr != old['learning_rate'] else set()) | ({'seed', 'data_seed'} if seed != 17 else set())
        if diff != want: ok_diff = False; worst.append((a.name, seed, sorted(diff)))
        ok_diff &= (old['seed'], old['data_seed'], man['model']['repo']) == (17, 17, grid.MODEL_IDS[a.model]) and (new['learning_rate'], new['seed'], new['data_seed'], new['num_train_epochs']) == (a.lr, seed, seed, a.e)
        ok_diff &= (new['per_device_train_batch_size'], new['gradient_accumulation_steps'], new['lr_scheduler_type'], new['finetuning_type'], new['cutoff_len'], new.get('warmup_steps', 0)) == (8, 1, 'cosine', 'full', 4096, 0)
        d = man['dose']; ok_dose &= (d['parents'], d['paths_per_parent'], d['epochs'], d['expected_updates']) == (a.p, a.k, a.e, a.p * a.k * a.e // 8) and man['dataset']['sha256'] == proto[a.p, a.k]
        ok_dose &= row['training']['dose']['expected_updates'] == (128 if (a.p, a.k, a.e) == SH['L'] else 1024)
check('my 88 check rows, regenerated from published archives, equal the published CHECKS.json rows', ok_rows and set(mine) == set(published), '%d rows' % len(mine))
check('each requested recipe differs from the original recipe of the same student and shape only in learning rate (and the two seed fields for seed 29)', ok_diff, str(worst[:3]))
check('doses: L has 128 updates, every other trained shape 1,024; reference archives have the same shape and file', ok_dose)
h2 = json.loads(member('amendment11_h2_s17_v1/a11_h2_llama_instruct_gsm8k_p512_k1_e2_lr3em06_s17_v1_greedy_v1.zip', 'training/MANIFEST.json'))['config']
new = grid.arm_recipe(grid.Arm('h3', ANCHOR, 'gsm8k', 512, 1, 2, lr=3e-6), grid.model_spec(grid.Arm('h3', ANCHOR, 'gsm8k', 512)), 29)[1]
d = {k: (h2.get(k), new.get(k)) for k in set(h2) | set(new) if h2.get(k) != new.get(k)}
print('      requested recipe of the new seed-29 L cell at 3e-6 versus the H2 seed-17 run on the same host:', d)
check('against the H2 run the only differences are the two seed fields and the dataset label', set(d) == {'seed', 'data_seed', 'dataset'})

# ------------------------------------------------------------------ 5. sampling
print('\n[5] Sampled evaluation')
ident = {'model', 'revision', 'training_run_id', 'checkpoint_manifest_sha256', 'chat_template_file'}
ok_cfg = True; ok_v1 = True; n_s = 0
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
check('38 sampled requests; each differs from its greedy request only in temperature (0.7) and draws (8)', ok_cfg and n_s == 38, '%d requests' % n_s)
check('each sampled request equals the configuration recorded in a published V1 packet of the same template family, apart from the model identity fields; same template bytes', ok_v1)
fn = lambda text, name: next(ast.dump(n) for n in ast.walk(ast.parse(text)) if isinstance(n, ast.FunctionDef) and n.name == name)
new_v1 = (SRC / 'experiments/p012/a11_v1.py').read_text()
same = {n: fn(OLD_V1, n) == fn(new_v1, n) for n in ('sampled_config', 'sample_seed', 'generate_draws', 'question_scores', 'evaluate')}
check('seed rule, draw generation, per-question scoring and the evaluate wrapper are unchanged from the reviewed V1 worker', all(same.values()), str(same))
check('draw seeds are 20261203 + 8 x position + draw, all distinct over 1,319 x 8', len({v1.sample_seed(i, 8, d) for i in range(1319) for d in range(8)}) == 10552 and all(v1.sample_seed(i, 8, d) == 20261203 + 8 * i + d for i in (0, 1, 777, 1318) for d in range(8)))
check('same seed rule string as the published V1 packets', v1.SEED_RULE == v1cfg['llama3']['seed_rule'] == v1cfg['qwen']['seed_rule'])
w = fn(new_v1, 'run_worker'); wo = fn(OLD_V1, 'run_worker')
print('      run_worker changed (expected: weights come from sampling_weights):', w != wo)

# ------------------------------------------------------------------ 6. boundary rule
print('\n[6] Conditional learning rates')
ok = True
for x, y in itertools.product(range(898, 903), repeat=2):
    ok &= reg.expansion('h3', {1e-6: x, 3e-6: y}) == (3e-7 if x > y else None)
for c in itertools.product(range(3), repeat=4):
    counts = dict(zip((1e-6, 3e-6, 1e-5, 3e-5), (900 + v for v in c))); m = max(c)
    want = 3e-7 if (c[0] == m and c.count(m) == 1) else (1e-4 if (c[3] == m and c.count(m) == 1) else None)
    ok &= reg.expansion('h4', counts) == want
check('H3 opens 3e-7 only when 1e-6 is strictly above 3e-6; H4 opens 3e-7 or 1e-4 only on a strict maximum at that edge (all small cases)', ok)

# ------------------------------------------------------------------ 7. analysis: replay and an independent implementation
print('\n[7] Analysis')
replay = ana.h2_replay(grid.REPORT)
check('replay of the twelve H1/H2 endpoints equals the published H2 analysis and the packet copy', replay['matched'] and json.loads(json.dumps(replay)) == J(REV / 'H2_REPLAY.json'))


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
    odd, even = order[0::2], order[1::2]                      # one-based odd and even positions
    for_even, for_odd, whole = my_select(mean, odd), my_select(mean, even), my_select(mean, order)
    fitted = {s: {q: t[for_odd if i % 2 == 0 else for_even][q] for i, q in enumerate(order)} for s, t in by_seed.items()}
    return fitted, (for_even, for_odd, whole), {s: t[whole] for s, t in by_seed.items()}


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


def my_predictions(G, S, order, failures):
    acc = lambda m, l, s, r: 100 * sum(G[m, l, s, r].values()) / len(order)
    def table(vals, m, seeds, metric):
        out = {}
        for lab in SH:
            base = (1e-6, 3e-6, 1e-5) if m == ANCHOR else (1e-6, 3e-6, 1e-5, 3e-5)
            c = {r: sum(G[m, lab, 17, r].values()) for r in ((1e-6, 3e-6) if m == ANCHOR else base)}
            top = max(c.values()); best = [r for r in c if c[r] == top]
            extra = 3e-7 if best == [1e-6] else (1e-4 if (m != ANCHOR and best == [3e-5]) else None)
            out[lab] = {}
            for s in seeds:
                rates = list(base) + ([3e-5] if (m == ANCHOR and s == 17 and metric == 'greedy') else [])
                if extra is not None and (m, lab, s, extra) not in failures: rates.append(extra)
                out[lab][s] = {r: vals[m, lab, s, r] for r in rates}
        return out
    def tuned(vals, m, seeds, metric):
        t = table(vals, m, seeds, metric); f = {lab: my_fit(t[lab], order) for lab in SH}
        return {(a, b): my_contrast(f[a][0], f[b][0]) for a, b in (('P', 'L'), ('P', 'K8'), ('P', 'R'), ('L', 'R'), ('K8', 'R'))}, {lab: f[lab][1] for lab in SH}
    h3g, h3sel = tuned(G, ANCHOR, (17, 29), 'greedy'); h3s, _ = tuned(S, ANCHOR, (17, 29), 'sampled')
    b, q = 'llama_base', 'qwen_instruct'; hb, selb = tuned(G, b, (17,), 'greedy'); hq, selq = tuned(G, q, (17,), 'greedy')
    fixed = lambda x, y: my_contrast({s: G[ANCHOR, x, s, 1e-5] for s in (17, 29)}, {s: G[ANCHOR, y, s, 1e-5] for s in (17, 29)})['cls'] == 'clear'
    u = my_contrast({17: G[ANCHOR, 'L', 17, 3e-6]}, {17: G[ANCHOR, 'U', 17, 0]})
    line = [acc(ANCHOR, l, 17, 3e-6) for l in ('P', 'S2', 'S4', 'K8')]
    p = {'H3-a': acc(ANCHOR, 'L', 17, 3e-6) > acc(ANCHOR, 'L', 17, 1e-6), 'H3-b': acc(ANCHOR, 'R', 17, 1e-6) >= acc(ANCHOR, 'R', 17, 3e-6),
         'H3-c': all(abs(acc(ANCHOR, l, 17, 1e-6) - acc(ANCHOR, l, 17, 3e-6)) <= 3 for l in ('P', 'K8')),
         'H3-d': acc(ANCHOR, 'K8', 29, 3e-6) - acc(ANCHOR, 'P', 29, 3e-6) >= -3,
         'H3-e': h3g['P', 'L']['cls'] == 'clear', 'H3-f': h3g['P', 'K8']['cls'] != 'clear', 'H3-g': h3s['P', 'K8']['cls'] == 'equivalent',
         'H3-h': h3g['L', 'R']['cls'] != 'clear', 'H3-i': h3g['P', 'R']['cls'] == 'clear', 'H3-j': h3g['K8', 'R']['cls'] == 'clear',
         'H3-k': fixed('P', 'K8') and fixed('L', 'R'),
         'U1-a': u['point'] >= 3 and (u['lo'] > 0 or u['hi'] < 0),
         'U1-b': acc(q, 'U', 17, 0) < max(acc(q, 'L', 17, r) for r in (1e-6, 3e-6, 1e-5, 3e-5)),
         'T1-a': max(line) - min(line) <= 3.5, 'T1-b': acc(ANCHOR, 'S4', 17, 1e-5) - acc(ANCHOR, 'K8', 17, 1e-5) >= 3,
         'T1-c': acc(ANCHOR, 'P', 17, 3e-6) - acc(ANCHOR, 'E8', 17, 3e-6) <= 6,
         'H4-a': sum(selb[l][2] >= 1e-5 for l in SH) >= 3, 'H4-b': hb['P', 'L']['cls'] == 'threshold_met', 'H4-c': hb['P', 'K8']['cls'] == 'threshold_met',
         'H4-d': hb['K8', 'R']['cls'] == 'threshold_met', 'H4-e': sum(selq[l][2] <= 3e-6 for l in SH) >= 3,
         'H4-f': hq['P', 'K8']['cls'] == 'below_threshold', 'H4-g': hq['P', 'R']['cls'] == 'threshold_met',
         'H4-h': all(acc(q, l, 17, 3e-5) < acc(q, l, 17, 1e-5) for l in SH)}
    return p, h3g, h3s, hb, hq, h3sel, selb, selq


def synthetic(rng, n, scenario):
    order = ['gsm8k/test/%04d' % i for i in range(n)]; ability = rng.normal(0, 1.2, n)
    def cell(level, noise=0.6):
        z = ability + level + rng.normal(0, noise, n); p = 1 / (1 + np.exp(-2.2 * z))
        draws = rng.random((n, 8)) < p[:, None]
        return {q: bool(p[i] > 0.5) for i, q in enumerate(order)}, {q: float(draws[i].mean()) for i, q in enumerate(order)}
    G, S, failures = {}, {}, {}
    lv = scenario['level']
    def put(m, lab, s, r, sampled):
        g, sm = cell(lv(m, lab, s, r), scenario.get('noise', 0.6)); G[m, lab, s, r] = g
        if sampled: S[m, lab, s, r] = sm
    for lab in SH:
        for s in (17, 29):
            for r in (1e-6, 3e-6, 1e-5): put(ANCHOR, lab, s, r, True)
        put(ANCHOR, lab, 17, 3e-5, False)
        for m in ('llama_base', 'qwen_instruct'):
            for r in (1e-6, 3e-6, 1e-5, 3e-5): put(m, lab, 17, r, False)
    for lab in ('S2', 'S4', 'E4', 'E8'):
        put(ANCHOR, lab, 17, 3e-6, True); put(ANCHOR, lab, 17, 1e-5, False)
    for m in (ANCHOR, 'qwen_instruct'): put(m, 'U', 17, 0, True)
    for lab in SH:                                                   # open the boundaries the rule opens
        c = {r: sum(G[ANCHOR, lab, 17, r].values()) for r in (1e-6, 3e-6)}
        if c[1e-6] > c[3e-6]:
            for s in (17, 29): put(ANCHOR, lab, s, 3e-7, True)
        for m in ('llama_base', 'qwen_instruct'):
            c = [sum(G[m, lab, 17, r].values()) for r in (1e-6, 3e-6, 1e-5, 3e-5)]; top = max(c)
            if c[0] == top and c.count(top) == 1: put(m, lab, 17, 3e-7, False)
            if c[3] == top and c.count(top) == 1:
                if scenario.get('fail_high') and m == 'llama_base' and not failures: failures[m, lab, 17, 1e-4] = {'status': 'failed_nonfinite_no_retry'}
                else: put(m, lab, 17, 1e-4, False)
    return order, G, S, failures


def compare(tagname, order, G, S, failures):
    theirs = ana.analyze(order, {'greedy': G, 'sampled': S}, {}, failures)
    mine_p, h3g, h3s, hb, hq, h3sel, selb, selq = my_predictions(G, S, order, failures)
    okp = theirs['predictions'] == mine_p
    V = theirs['metrics']; okc = True; oks = True
    for view, my in (('h3_pooled', h3g), ('h4_llama_base', hb), ('h4_qwen_instruct', hq)):
        for (a, b), c in my.items():
            t = V['greedy'][view]['crossfit_contrasts'][f'{a}_minus_{b}']
            okc &= abs(t['delta_pp'] - c['point']) < 1e-9 and abs(t['lower95_pp'] - c['lo']) < 1e-9 and abs(t['upper95_pp'] - c['hi']) < 1e-9 and t['classification'] == c['cls']
    for (a, b), c in h3s.items():
        t = V['sampled']['h3_pooled']['crossfit_contrasts'][f'{a}_minus_{b}']
        okc &= abs(t['delta_pp'] - c['point']) < 1e-9 and abs(t['lower95_pp'] - c['lo']) < 1e-9 and abs(t['upper95_pp'] - c['hi']) < 1e-9 and t['classification'] == c['cls']
    for view, sel in (('h3_pooled', h3sel), ('h4_llama_base', selb), ('h4_qwen_instruct', selq)):
        for lab, (for_even, for_odd, whole) in sel.items():
            t = V['greedy'][view]['arms'][lab]
            oks &= (t['selection']['selected_on_odd_applied_to_even'], t['selection']['selected_on_even_applied_to_odd'], t['full_test_upper_bound']['selected_on_all']) == (for_even, for_odd, whole)
    classes = Counter(c['cls'] for c in list(h3g.values()) + list(h3s.values())); single = Counter(c['cls'] for c in list(hb.values()) + list(hq.values()))
    opened = sorted({(k[0], k[1], k[3]) for k in G if k[3] in (3e-7, 1e-4)})
    print('      %s: predictions true %d of 24; two-seed classes %s; single-seed %s; boundary cells opened %d; failed %d' % (tagname, sum(mine_p.values()), dict(classes), dict(single), len(opened), len(failures)))
    return okp, okc, oks, mine_p, theirs


rng = np.random.default_rng(6)
base = {ANCHOR: 0.0, 'llama_base': -1.2, 'qwen_instruct': 0.8}
arm = {'L': -0.15, 'P': 0.12, 'K8': 0.14, 'R': -0.22, 'S2': 0.12, 'S4': 0.10, 'E4': 0.05, 'E8': -0.05, 'U': -0.5}
def lv_a(m, lab, s, r):       # tuned-rate picture: small arm effects at low rates, large at 1e-5 and above
    scale = {3e-7: 0.6, 1e-6: 0.9, 3e-6: 1.0, 1e-5: 2.6, 3e-5: 4.0, 1e-4: 5.0, 0: 1.0}[r]
    shift = {3e-7: -0.10, 1e-6: -0.03, 3e-6: 0.0, 1e-5: -0.12, 3e-5: -0.6, 1e-4: -1.0, 0: 0.0}[r]
    if m == 'llama_base': shift = {3e-7: -1.2, 1e-6: -0.8, 3e-6: -0.4, 1e-5: 0.0, 3e-5: 0.12, 1e-4: 0.2, 0: 0.0}[r]
    return base[m] + shift + arm[lab] * (scale if lab != 'U' else 1)
def lv_b(m, lab, s, r):       # everything nearly equal: equivalence and ties, lowest rate best for the anchor
    return base[m] + {3e-7: 0.06, 1e-6: 0.04, 3e-6: 0.0, 1e-5: -0.02, 3e-5: -0.04, 1e-4: -0.5, 0: 0.0}[r] + 0.01 * (lab == 'P')
def lv_c(m, lab, s, r):       # seeds disagree in direction for the anchor; qwen best at the lowest rate
    sign = 1 if s == 17 else -1
    return base[m] + sign * arm[lab] * 1.5 + ({1e-6: 0.1, 3e-6: 0.0, 1e-5: -0.1, 3e-5: -0.3, 3e-7: 0.15, 1e-4: -1, 0: 0}[r] if m == 'qwen_instruct' else 0)
arm_e = {'L': 0.0, 'P': 0.45, 'K8': -0.25, 'R': -0.45, 'S2': 0.40, 'S4': 0.35, 'E4': 0.0, 'E8': -0.60}
def lv_e(m, lab, s, r):       # the reverse picture: large arm effects at every rate, lowest rate best for some anchor arms, untuned students on top
    if lab == 'U': return base[m] + (0.3 if m == ANCHOR else 1.0)
    if m == ANCHOR:
        shift = {3e-7: 0.0, 1e-6: {'L': 0.15, 'R': -0.2}.get(lab, 0.5), 3e-6: 0.0, 1e-5: -0.1, 3e-5: -0.5}[r]
        return shift + arm_e[lab]
    if m == 'llama_base': return base[m] + {3e-7: 0.0, 1e-6: 0.3, 3e-6: 0.1, 1e-5: 0.0, 3e-5: -0.2, 1e-4: -1.0}[r]
    return base[m] + {3e-7: -1.0, 1e-6: -0.3, 3e-6: -0.2, 1e-5: -0.1, 3e-5: 0.2, 1e-4: 0.25}[r] + {'P': 0.5, 'K8': -0.3, 'R': 0.5, 'L': 0.0}[lab]
scen = [('A (arm effects, 1,319 questions)', 1319, {'level': lv_a}), ('B (near equality, strongly paired)', 1319, {'level': lv_b, 'noise': 0.05}),
        ('C (seeds disagree)', 600, {'level': lv_c}), ('D (upper boundary with one nonfinite failure)', 600, {'level': lv_a, 'fail_high': True}),
        ('E (reverse picture)', 800, {'level': lv_e, 'noise': 0.3})]
if QUICK: scen = scen[2:]
allp = allc = alls = True; seen_true = Counter(); seen_false = Counter()
for tagname, n, sc in scen:
    order, G, S, failures = synthetic(rng, n, sc)
    okp, okc, oks, mp, theirs = compare(tagname, order, G, S, failures); allp &= okp; allc &= okc; alls &= oks
    for k, v in mp.items(): (seen_true if v else seen_false)[k] += 1
    if not okp: print('        prediction differences:', {k: (theirs['predictions'][k], mp[k]) for k in mp if theirs['predictions'][k] != mp[k]})
check('all 24 predictions: the reviewed analysis and my separate implementation agree on every synthetic scenario', allp)
check('cross-fitted contrasts (points, intervals, classes) agree to 1e-9 for the pooled anchor (greedy and sampled) and both single-seed students', allc)
check('odd / even and whole-test selections agree for every arm', alls)
both = [k for k in seen_true if k in seen_false]
print('      predictions seen both true and false across the scenarios: %d of 24' % len(both))
print('      only ever true:', sorted(k for k in seen_true if k not in seen_false), '| only ever false:', sorted(k for k in seen_false if k not in seen_true))

order, G, S, failures = synthetic(np.random.default_rng(1), 300, {'level': lv_a})
del G[ANCHOR, 'K8', 29, 1e-6]
t = ana.analyze(order, {'greedy': G, 'sampled': S}, {}, failures)
check('a missing registered endpoint leaves the dependent results pending instead of dropping the rate', 'pending' in t['metrics']['greedy']['h3_pooled'] and 'pending' in t['predictions']['H3-f'] and t['predictions']['H3-a'] in (True, False))

n_ok = sum(v for _, v in results); print('\nchecks passed: %d of %d' % (n_ok, len(results)))
json.dump({'checks': [{'check': t, 'passed': v} for t, v in results]}, open('REVIEW_A6.json', 'w'), indent=1)
sys.exit(0 if n_ok == len(results) else 1)
