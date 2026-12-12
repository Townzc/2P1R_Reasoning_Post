"""Independent CPU pre-review of Addendum 8 packet B (LogiQA: second student L2 and the two E2 cells) at a given commit.

Usage: python review_a11_addendum8_b.py SRC OUT.json BASE_A BASE_C7
  SRC is a checkout of the reviewed commit (run with SRC as the working directory); BASE_A is the accepted Addendum 8 packet A commit;
  BASE_C7 is the accepted Addendum 7 packet C commit. Nothing here uses a GPU, loads a model, or reads private LogiQA text.
"""
import ast, contextlib, copy, hashlib, io, itertools, json, re, subprocess, sys
from collections import Counter
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np

SRC = Path(sys.argv[1]).resolve(); BASE_A, BASE_C7 = sys.argv[3], sys.argv[4]
REP = SRC / 'reports/p012_20261111'; PKT = REP / 'amendment11_addendum8_review_b_v1'; OLDB = REP / 'amendment11_addendum7_review_b_v1'
from experiments.p012 import a11_b4 as b4, a11_l2 as l2, a11_logiqa as b3
from operations.p012 import a11_addendum8_logiqa_analysis as analysis, a11_addendum7_b4_exec as b4exec
old = analysis.old
H = lambda b: hashlib.sha256(b).hexdigest(); J = lambda p: json.loads(Path(p).read_bytes())
results = []
def check(tag, cond, extra=''):
    results.append((tag, bool(cond))); print('  [%s] %s %s' % ('ok' if cond else 'FAIL', tag, extra)); return bool(cond)
def raises(fn, *a, **k):
    try: fn(*a, **k); return False
    except (ValueError, SystemExit, KeyError, LookupError): return True
RATES = (3e-6, 1e-5, 3e-5)
WANT = {(a, r, s, 'llama3') for a in 'LPR' for r in RATES for s in (17, 29)} | {('E4', 1e-5, 17, 'qwen'), ('E8', 1e-5, 17, 'qwen')}
cells = list(l2.registered())

print('[1] What changed')
diff = lambda base: sorted(subprocess.check_output(['git', 'diff', '--name-only', base, 'HEAD', '--', 'experiments', 'operations', 'tests', 'analysis'], text=True).split())
expect = ['experiments/p012/a11_b4.py', 'experiments/p012/a11_l2.py', 'experiments/p012/a11_logiqa.py', 'operations/p012/a11_addendum7_b4_evidence.py', 'operations/p012/a11_addendum7_b4_exec.py',
          'operations/p012/a11_addendum8_logiqa_analysis.py', 'operations/p012/a11_addendum8_logiqa_data.py', 'operations/p012/a11_addendum8_logiqa_review.py', 'operations/p012/a11_b3_addendum5_analysis.py',
          'tests/test_p012_a11_addendum8_logiqa.py']
check('against the accepted packet A commit, ten code files changed, all on the LogiQA side', diff(BASE_A) == expect, str(diff(BASE_A)))
numeric = ['experiments/p012/a11_grid.py', 'experiments/p012/a11_addendum6_run.py', 'experiments/p012/a11_addendum8.py', 'operations/p012/a11_addendum7_exec.py', 'operations/p012/a11_addendum8_exec.py',
           'operations/p012/a11_addendum8_analysis.py', 'operations/p012/a11_gpu_exec.py', 'experiments/p012/training_config.py', 'experiments/p012/a11_addendum7.py', 'experiments/p012/a11_addendum7_math.py']
check('nothing on the numeric path changed since packet A, so M2 and the numeric E2 cells behave identically at this commit', not (set(numeric) & set(expect)) and
      all(subprocess.check_output(['git', 'rev-parse', f'{BASE_A}:{f}'], text=True) == subprocess.check_output(['git', 'rev-parse', f'HEAD:{f}'], text=True) for f in numeric))
b = J(PKT / 'BINDINGS.json')
check('the packet binds the changed files by hash, and the hashes match the reviewed commit', set(b['source_sha256']) >= set(expect) and all(H((SRC / f).read_bytes()) == h for f, h in b['source_sha256'].items()), str(sorted(set(b['source_sha256']) - set(expect))))
fn = lambda text: {n.name: n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.FunctionDef)}
def changed_fns(f):
    o, n = fn(subprocess.check_output(['git', 'show', f'{BASE_A}:{f}'], text=True)), fn((SRC / f).read_text())
    return sorted(k for k in n if k not in o or ast.dump(o[k]) != ast.dump(n[k])), set(o) <= set(n)
ch = {f: changed_fns(f) for f in expect if f in ('experiments/p012/a11_b4.py', 'experiments/p012/a11_logiqa.py', 'operations/p012/a11_addendum7_b4_evidence.py', 'operations/p012/a11_addendum7_b4_exec.py', 'operations/p012/a11_b3_addendum5_analysis.py')}
check('functions changed in existing LogiQA files: B4 registry (dispatch, verify_training, new family), B3 module (full_sft, main), exporter (export, public_choices), entry (adapter, cell_args, main), row check (checked_rows); none removed',
      ch['experiments/p012/a11_b4.py'][0] == ['dispatch', 'family', 'verify_training'] and ch['experiments/p012/a11_logiqa.py'][0] == ['full_sft', 'main'] and ch['operations/p012/a11_addendum7_b4_evidence.py'][0] == ['export', 'public_choices']
      and ch['operations/p012/a11_addendum7_b4_exec.py'][0] == ['adapter', 'cell_args', 'main'] and ch['operations/p012/a11_b3_addendum5_analysis.py'][0] == ['checked_rows'] and all(v[1] for v in ch.values()), str({k.split('/')[-1]: v[0] for k, v in ch.items()}))
check('the AdamW memory adapter, the generation transport, the training cutoff and the decoding limits are the reviewed ones',
      b4.ADAPTER == H((SRC / 'operations/p012/a11_b3_adam_transport.py').read_bytes()) and b4.ADAPTER.startswith('0f4a912c') and b4.ADAPTER.endswith('60d5')
      and H((SRC / 'operations/p012/a11_gpu_exec.py').read_bytes()) == b4exec.TRANSPORT_SHA == '9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc' and b3.TRAINING_CUTOFF == 4352
      and all(subprocess.check_output(['git', 'rev-parse', f'{BASE_C7}:{f}'], text=True) == subprocess.check_output(['git', 'rev-parse', f'HEAD:{f}'], text=True) for f in ('operations/p012/a11_b3_adam_transport.py', 'operations/p012/a11_gpu_exec.py')))
oldcells = list(b4.registered())
same = True
pubmap = {(r['arm'], r['learning_rate'], r['training_seed']): r for r in J(OLDB / 'LOGIQA_CHECKS.json')['checks']}
strip = lambda d: {k: v for k, v in json.loads(json.dumps(d)).items() if k != 'physical_index'}
for c in oldcells:
    was = pubmap.get((c.arm, c.rate, c.seed))
    if was is None or strip(c.check()) != strip(was): same = False
n_old = len(pubmap)
check('the 20 B4 cells of Addendum 7 still produce exactly their published check payloads, and all of them remain Qwen cells', same and len(oldcells) == 20 and all(c.family == 'qwen' for c in oldcells), str(n_old))

print('\n[2] Scope: which cells, students and routes are admitted')
got = {(c.arm, c.rate, c.seed, c.family) for c in cells}
check('the registry holds exactly the 20 candidates of Addendum 8: Llama Instruct L, P, R at three rates and two seeds; Qwen Instruct 4 and 8 epochs at 1e-5, seed 17', got == WANT and len(cells) == 20 and len({c.train_dir for c in cells}) == 20)
blocks = Counter(c.block for c in cells)
check('steps: L2-1 is L and P at 1e-5; L2-2 is R at 1e-5 and three cells at 3e-6; L2-3 is three cells at 3e-5; L2-4 is the nine seed-29 candidates; E2 is two cells',
      blocks == {'l2_1': 2, 'l2_2': 4, 'l2_3': 3, 'l2_4': 9, 'e2_logiqa': 2} and {(c.arm, c.rate) for c in cells if c.block == 'l2_1'} == {('L', 1e-5), ('P', 1e-5)}
      and {(c.arm, c.rate) for c in cells if c.block == 'l2_2'} == {('R', 1e-5), ('L', 3e-6), ('P', 3e-6), ('R', 3e-6)} and [c.arm for c in cells[:5]] == ['L', 'P', 'E4', 'E8', 'R'], str(dict(blocks)))
refuse = [('S4', 3e-6, 17), ('S2', 1e-5, 17), ('L', 1e-6, 17), ('P', 1e-4, 17), ('E4', 1e-5, 29), ('E8', 3e-5, 17), ('E4', 3e-6, 17), ('P', 1e-5, 42), ('K8', 1e-5, 17), ('L', 1e-5, 17, 2)]
check('other arms, rates, seeds and cards are refused by the cell itself', all(raises(l2.Cell, *a) for a in refuse))
bad = []
for c in cells:
    args = b4exec.cell_args(c); other = 'qwen' if c.family == 'llama3' else 'llama3'
    if '--addendum8' not in args: bad.append(('flag', c.name))
    with patch('sys.argv', ['main', 'check', other, *args]), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        if not raises(b3.main): bad.append(('other student admitted', c.name, c.seed))
    with patch('sys.argv', ['main', 'check', c.family, *[x for x in args if x != '--addendum8']]), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        if (c.rate == 1e-5 or c.arm in ('E4', 'E8') or c.family == 'llama3') and not raises(b3.main): bad.append(('legacy route admitted', c.name, c.seed))
check('through the module entry: each cell is admitted only for its own student and only with the explicit Addendum 8 flag; without the flag no Llama cell, no 1e-5 cell and no epoch cell gets through', not bad, str(bad[:3]))
with patch.object(b3, 'read', return_value={}), patch.object(b3, 'read_examples', side_effect=LookupError):
    a_ = raises(b3.full_sft, Path('.'), 'llama3', 'L'); b_ = raises(b3.full_sft, Path('.'), 'llama3', 'L', b4.Cell('L', 3e-6, 17))
    c_ = raises(b3.full_sft, Path('.'), 'qwen', 'E4', l2.Cell('E4', 1e-5, 17)); d_ = raises(b3.full_sft, Path('.'), 'qwen', 'L', l2.Cell('L', 1e-5, 17))
check('the screening exception is confined to the listed Llama cells: Llama without an Addendum 8 cell is refused, a B4 cell cannot carry Llama, the Qwen epoch cells still need the Qwen screening receipt, and student or arm mismatches are refused', a_ and b_ and c_ and d_)

print('\n[3] Continuation gate, second-seed choice and admission')
def sample(finished=1300, valid=1240, correct=472, peak=558):
    out = []
    for i in range(1572):
        letter = 'A' if i < peak else 'BCD'[i % 3]; gold = letter if i < correct else ('B' if letter == 'A' else 'A')
        cat = 'length_limit' if i >= finished else 'valid_box' if i < valid else 'unresolved'
        out.append({'id': f'logiqa/test/{i:05d}', 'draw': 0, 'gold': gold, 'strict_prediction': letter if cat == 'valid_box' else None, 'recognized_letter': None, 'recognition_category': cat, 'output_tokens': 10})
    return out
def my_gate(rows):
    n = len(rows); done = [r for r in rows if r['recognition_category'] != 'length_limit']; val = [r for r in done if r['recognition_category'] == 'valid_box']
    cor = sum(r['strict_prediction'] == r['gold'] for r in done if r['strict_prediction'] is not None); top = max(Counter(r['strict_prediction'] for r in val).values(), default=0)
    return len(done) / n >= .8 - 1e-12 and bool(done) and len(val) / max(len(done), 1) >= .95 - 1e-12 and cor / n >= .3 - 1e-12 and bool(val) and top / max(len(val), 1) <= .45 + 1e-12
grid_ = [dict(finished=f, valid=v, correct=c, peak=p) for f in (1257, 1258, 1300, 1572) for v in (1194, 1195, 1234, 1235, 1240) for c in (471, 472, 600) for p in (555, 556, 558, 559, 400) if v <= f and c <= v and p <= v and c <= p + (v - p)]
agree = all(l2.gate(sample(**k))['continue'] == my_gate(sample(**k)) for k in grid_); both = {l2.gate(sample(**k))['continue'] for k in grid_}
edge = (l2.gate(sample())['continue'], l2.gate(sample(correct=471))['continue'], l2.gate(sample(peak=559))['continue'], l2.gate(sample(finished=1257, valid=1240))['continue'], l2.gate(sample(finished=1258, valid=1240))['continue'],
        l2.gate(sample(valid=1234, peak=555))['continue'], l2.gate(sample(valid=1235, peak=555))['continue'], l2.gate(sample(finished=0, valid=0, correct=0, peak=0))['continue'])
check('the four continuation conditions equal my own reading of Addendum 8 on %d constructed cases, with the thresholds inclusive: 80%% finished, 95%% valid among finished, 30%% strict over all questions, 45%% for the most frequent letter' % len(grid_),
      agree and both == {True, False} and edge == (True, False, False, False, True, False, True, False), str(edge))
# on the real public Qwen evidence the gate's own count must equal the published strict count (length-limit answers never count)
real = True; qp = None
idx = J(REP / 'amendment11_addendum7_results_v1/b4/B4_4_INDEX.json'); n_real = 0
for key, row in idx['endpoints'].items():
    rows = [json.loads(l) for l in (REP / 'amendment11_addendum7_results_v1/b4' / row['evidence']['choices']['archive']).read_bytes().splitlines()] if isinstance(row['evidence']['choices'], dict) else None
    if rows is None: continue
    g = l2.gate(rows); m = re.fullmatch(r'b4_qwen_(l|p|r|s4)_lr(\w+)_s(\d+)', key); n_real += 1
    mine = sum(r['recognition_category'] != 'length_limit' and r['strict_prediction'] == r['gold'] for r in rows)
    if g['strict_correct'] != mine or g['finished'] != sum(r['recognition_category'] != 'length_limit' for r in rows): real = False
    if key == 'b4_qwen_p_lr3em05_s17': qp = g
check('on the %d published Qwen choice files the gate counts strict answers exactly as the registered scorer does; the Qwen P cell would pass all four conditions' % n_real, real and n_real >= 13 and qp is not None and qp['continue'] and qp['strict_correct'] == 790, str(qp and qp['checks']))
check('second-seed rate: the highest strict count, ties to the lower rate, all three seed-17 counts required',
      l2.second_rate({3e-6: 1, 1e-5: 4, 3e-5: 4}) == 1e-5 and l2.second_rate({3e-6: 4, 1e-5: 4, 3e-5: 4}) == 3e-6 and l2.second_rate({3e-6: 1, 1e-5: 2, 3e-5: 3}) == 3e-5 and raises(l2.second_rate, {1e-5: 1, 3e-5: 2}) and raises(l2.second_rate, {3e-6: 0, 1e-5: 0, 3e-5: 1573}))
bad = []
for passing in (True, False):
    rowsP = sample() if passing else sample(correct=471)
    with patch.object(l2, 'completed', return_value=None), patch.object(b3, 'choice_rows', return_value=rowsP), patch.object(b3, 'outcomes', side_effect=lambda private, fam, arm, mode, c: {}):
        for c in cells:
            free = c.block in ('l2_1', 'e2_logiqa')
            if c.seed == 29: continue
            if raises(l2.trigger, c, Path('.'), 'f' * 40) != (not free and not passing): bad.append((passing, c.name))
counts = {3e-6: 500, 1e-5: 520, 3e-5: 520}
def fake_completed(arm, rate, science): return ('cell', arm, rate)
with patch.object(l2, 'completed', side_effect=fake_completed), patch.object(b3, 'choice_rows', return_value=sample()), patch.object(b3, 'outcomes', side_effect=lambda private, fam, arm, mode, c: {i: True for i in range(counts[c[2]])}):
    for c in cells:
        if c.seed == 29 and raises(l2.trigger, c, Path('.'), 'f' * 40) != (c.rate != 1e-5): bad.append(('seed 29', c.name))
with patch.object(l2, 'completed', side_effect=fake_completed), patch.object(b3, 'choice_rows', return_value=sample(correct=471)), patch.object(b3, 'outcomes', side_effect=lambda private, fam, arm, mode, c: {i: True for i in range(counts[c[2]])}):
    if not all(raises(l2.trigger, c, Path('.'), 'f' * 40) for c in cells if c.seed == 29): bad.append('seed 29 after failed gate')
check('admission at run time: L2-1 and the two Qwen epoch cells need no gate; every later Llama cell is refused when the P gate fails; a seed-29 cell runs only at the selected rate and only after the gate passed', not bad, str(bad[:3]))

print('\n[4] Recipes, data and evaluation settings (CHECKS.json against the B3 references)')
ck = J(PKT / 'CHECKS.json'); rows = ck['checks'] if isinstance(ck, dict) and 'checks' in ck else ck
rows = [r for r in (rows if isinstance(rows, list) else rows.values()) if isinstance(r, dict) and 'arm' in r]
key = lambda r: (r['arm'], r['learning_rate'], r['training_seed']); new = {key(r): r for r in rows if r.get('block', '').startswith(('l2', 'e2'))}
srcs = J(OLDB / 'LOGIQA_SOURCES.json'); bad = []
check('one check row per candidate', set(new) == {(c.arm, c.rate, c.seed) for c in cells}, str(len(new)))
for c in cells:
    r = new.get((c.arm, c.rate, c.seed))
    if r is None: bad.append(('missing', c.name)); continue
    ref = srcs['L' if c.family == 'qwen' else c.arm]; cfg = r['config']; oldc = ref['config']
    d = {k for k in set(cfg) | set(oldc) if cfg.get(k) != oldc.get(k)}
    want = ({'model_name_or_path', 'model_revision', 'template'} if c.family == 'llama3' else {'num_train_epochs'}) | ({'seed', 'data_seed'} if c.seed == 29 else set()) | ({'learning_rate'} if c.rate != 1e-5 else set())
    if d != want or set(r['actual_differences']) != want: bad.append(('differences', c.name, sorted(d ^ want)))
    e = {'E4': 4, 'E8': 8}.get(c.arm, {'L': 2, 'P': 2, 'R': 16}.get(c.arm)); p = 4096 if c.arm == 'P' else 512
    if (cfg['learning_rate'], cfg['seed'], cfg['data_seed'], cfg['num_train_epochs'], cfg['cutoff_len'], cfg['finetuning_type'], cfg['lr_scheduler_type'], cfg['per_device_train_batch_size']) != (c.rate, c.seed, c.seed, e, 4352, 'full', 'cosine', 8): bad.append(('values', c.name))
    if (cfg['model_name_or_path'], cfg['template']) != ({'llama3': ('meta-llama/Llama-3.2-1B-Instruct', 'llama3'), 'qwen': ('Qwen/Qwen2.5-1.5B-Instruct', 'qwen')}[c.family]): bad.append(('student', c.name))
    if c.family == 'llama3' and cfg['model_revision'] != '9213176726f574b556790deb65791e0c5aa438b6': bad.append(('revision', c.name))
    if r['data']['sha256'] != ref['data_sha256'] or r['data']['rows'] != p or r['dose']['expected_updates'] != p * e // 8 or r['dose']['epochs'] != e: bad.append(('data or dose', c.name))
    if (r['questions'], r['draws'], r['max_tokens'], r['temperature'], r['evaluation_sha256'], r['adam_sha256']) != (1572, 1, 4096, 0, ref['evaluation_sha256'], b4.ADAPTER): bad.append(('evaluation', c.name))
    if strip(c.check()) != strip(r): bad.append(('regenerated', c.name))
check('Llama cells: the B3 recipe of the same arm with only the student, its pinned revision and its template replaced (plus rate and seed where registered); Qwen epoch cells: the B3 L recipe with only the number of epochs changed', not bad, str(bad[:4]))
check('data and steps: every cell uses the same private training file as the B3 arm it copies (the epoch cells use the L file); updates are 128 / 1,024 / 1,024 for L / P / R and 256 / 512 for the epoch cells; evaluation is the same 1,572 questions, greedy, 4,096-token limit',
      not [x for x in bad if x[0] in ('data or dose', 'evaluation')] and sorted({new[(a, 1e-5, 17)]['dose']['expected_updates'] for a in ('E4', 'E8')}) == [256, 512])
dj = J(PKT / 'DATA.json'); lens = {n: v['length_report'] for n, v in dj['files']['llama3'].items()}
check('with the Llama tokenizer no training example exceeds the 4,352-token cutoff, so nothing is truncated', all(not v['over_training_cutoff'] and v['training_cutoff'] == 4352 for v in lens.values()), str({n: {k: v[k] for k in v if 'max' in k} for n, v in lens.items()}))

print('\n[5] Analysis')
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
rp = analysis.replay()
check('the analysis code reproduces the published final B4 analysis exactly (both metrics, single-seed and two-seed views, fixed-rate and whole-test contrasts, predictions)', rp['matched'] is True and rp['questions'] == 1572 and rp['endpoints'] == 20)
base = old.baseline(); order = old.order_of(base); cnt = lambda v: v['scores']['strict_correct']
check('the LogiQA ladder joins to the right published endpoints at 1e-5, seed 17: L 675, R 729, P 761 of 1,572', (cnt(base['L', 17, 1e-5]), cnt(base['R', 17, 1e-5]), cnt(base['P', 17, 1e-5])) == (675, 729, 761))
def bump(v, delta):
    """A copy of an endpoint with `delta` more (or fewer) strictly correct answers, labels and count kept consistent."""
    w = copy.deepcopy(v); lab = w['labels']['strict']; tol = w['labels']['tolerant']; ids = [q for q in order if lab[q] != (delta > 0)][:abs(delta)]
    for q in ids: lab[q] = delta > 0; tol[q] = delta > 0 or (tol[q] and False)
    w['scores']['strict_correct'] = sum(lab.values()); w['scores']['tolerant_correct'] = sum(tol.values()); return w
L0 = base['L', 17, 1e-5]
def e2(d4, d8):
    return analysis.e2({('E4', 17, 1e-5): bump(L0, d4), ('E8', 17, 1e-5): bump(L0, d8)})['predictions']
t = (e2(0, 32), e2(-1, 31), e2(86, 86), e2(87, 0))
check('LogiQA ladder decisions at the boundaries: not below L allows a tie; +2 points needs 32 of 1,572 and 31 is not enough; not above P allows a tie at 761 and fails at 762',
      t == ({'E2-d': True, 'E2-e': True, 'E2-f': True}, {'E2-d': False, 'E2-e': False, 'E2-f': True}, {'E2-d': True, 'E2-e': True, 'E2-f': True}, {'E2-d': True, 'E2-e': False, 'E2-f': False}), str(t))
qw = analysis.b4_data(); PAIRS = (('P', 'L'), ('P', 'R'), ('R', 'L'))
def build(mod):
    d = {(a, 17, r): copy.deepcopy(qw[a, 17, r]) for a in 'LPR' for r in RATES}; mod(d)
    rowsP = sample() if not d.get('fail_gate') else sample(correct=471); d.pop('fail_gate', None)
    d['P', 17, 1e-5]['gate'] = l2.gate(rowsP); return d
def mine(d):
    ft = {a: fit({17: {r: d[a, 17, r]['labels']['strict'] for r in RATES}}, order) for a in 'LPR'}; con = {p: contrast(ft[p[0]], ft[p[1]], order) for p in PAIRS}
    best = {a: min(RATES, key=lambda r: (-cnt(d[a, 17, r]), r)) for a in 'LPR'}; up = lambda c: c['cls'] == 'threshold_met' and c['point'] > 0
    return con, {'L2-0': True, 'L2-a': up(con['P', 'L']), 'L2-b': up(con['P', 'R']), 'L2-c': con['R', 'L']['point'] > 0, 'L2-d': best['P'] in (1e-5, 3e-5),
                 'L2-e': all(cnt(d[k]) < cnt(qw[k]) for k in [(a, 17, r) for a in 'LPR' for r in RATES]), 'L2-f': d['L', 17, 1e-5]['scores']['length_limit'] >= d['P', 17, 1e-5]['scores']['length_limit']}
def weaker(d):
    for k in list(d): d[k] = bump(d[k], -60)
def swapPL(d):
    for r in RATES: d['P', 17, r], d['L', 17, r] = d['L', 17, r], d['P', 17, r]
def PisR(d):
    for r in RATES: d['R', 17, r] = copy.deepcopy(d['P', 17, r])
def RbelowL(d):
    for r in RATES: d['R', 17, r] = bump(d['L', 17, r], -20)
def Plow(d):
    d['P', 17, 3e-6], d['P', 17, 3e-5] = d['P', 17, 3e-5], d['P', 17, 3e-6]
seen = {}; agree = True; numbers = True
for name, mod in (('copy of Qwen', lambda d: None), ('weaker everywhere', weaker), ('P and L exchanged', swapPL), ('R equals P', PisR), ('R below L', RbelowL), ('P best at the lowest rate', Plow)):
    d = build(mod); theirs = analysis.l2(d); con, pred = mine(d); cross = theirs['metrics']['strict']['seed17']['crossfit_contrasts']
    for p in PAIRS:
        tt = cross['%s_minus_%s' % p]; c = con[p]
        if max(abs(c['point'] - tt['delta_pp']), abs(c['lo'] - tt['lower95_pp']), abs(c['hi'] - tt['upper95_pp'])) > 1e-9 or c['cls'] != tt['classification']: numbers = False
    if theirs['predictions'] != pred: agree = False; print('     differs in', name, {k: (pred.get(k), theirs['predictions'].get(k)) for k in set(pred) | set(theirs['predictions']) if pred.get(k) != theirs['predictions'].get(k)})
    for k, v in pred.items(): seen.setdefault(k, set()).add(v)
    print('     %-26s %s' % (name, ''.join('T' if pred[k] else 'f' for k in sorted(pred))))
check('L2 single-seed analysis on six scenarios built from public choice files: 18 contrasts equal my independent implementation to 1e-9, with the same classifications', numbers)
check('L2 prediction decisions equal mine in all six scenarios, and L2-a to L2-f are each exercised both ways', agree and all(seen[k] == {True, False} for k in seen if k != 'L2-0'), str({k: sorted(v) for k, v in seen.items()}))
two = {k: copy.deepcopy(v) for k, v in qw.items() if k[0] in 'LPR' and k[2] in RATES}
two = {k: v for k, v in two.items() if k[1] == 17 or (k[1] == 29 and k[2] == min(RATES, key=lambda r: (-cnt(qw[k[0], 17, r]), r)))}
missing29 = [a for a in 'LPR' if not any(k[0] == a and k[1] == 29 for k in two)]
for a in missing29:   # Qwen has no seed-29 cell at R's best rate of the three; give the scenario one so the two-seed branch is exercised
    r = min(RATES, key=lambda r: (-cnt(qw[a, 17, r]), r)); two[a, 29, r] = copy.deepcopy(qw[a, 29, 1e-5]) if (a, 29, 1e-5) in qw else copy.deepcopy(qw[a, 17, r])
two['P', 17, 1e-5]['gate'] = l2.gate(sample()); res2 = analysis.l2(two); ok2 = 'two_seed_common_rates' in res2['metrics']['strict']
if ok2:
    v2 = res2['metrics']['strict']['two_seed_common_rates']; ok2 = {'crossfit_contrasts', 'fixed_rate_contrasts', 'full_test_selected_contrasts_descriptive'} <= set(v2)
    for p in PAIRS:
        fa = fit({s: {r: two[p[0], s, r]['labels']['strict'] for r in RATES if (p[0], 17, r) in two and (p[0], 29, r) in two} for s in (17, 29)}, order)
        fb = fit({s: {r: two[p[1], s, r]['labels']['strict'] for r in RATES if (p[1], 17, r) in two and (p[1], 29, r) in two} for s in (17, 29)}, order)
        c = contrast(fa, fb, order); tt = v2['crossfit_contrasts']['%s_minus_%s' % p]
        if max(abs(c['point'] - tt['delta_pp']), abs(c['lo'] - tt['lower95_pp']), abs(c['hi'] - tt['upper95_pp'])) > 1e-9 or c['cls'] != tt['classification']: ok2 = False
check('once the selected seed-29 cells exist, the two-seed view appears with cross-fitted, fixed-rate and whole-test contrasts, and its cross-fitted numbers equal mine', ok2)
dfail = {k: copy.deepcopy(v) for k, v in base.items() if k in (('L', 17, 1e-5), ('P', 17, 1e-5))}; dfail['P', 17, 1e-5]['gate'] = l2.gate(sample(correct=471)); rf = analysis.l2(dfail)
check('a failed gate gives L2-0 false, leaves L2-a to L2-f unadjudicated, and any later Llama endpoint is then an error', rf['predictions'] == {'L2-0': False} and rf['not_adjudicated'] == ['L2-%s' % s for s in 'abcdef']
      and raises(analysis.l2, {**dfail, ('P', 17, 3e-6): dfail['P', 17, 1e-5]}))
check('a seed-29 endpoint at a rate other than the selected one is an error in the analysis', raises(analysis.rate_choices, {**{('P', 17, r): {'scores': {'strict_correct': n}} for r, n in zip(RATES, (500, 510, 505))}, ('P', 29, 3e-5): {}}))

print('\n[6] Packet hygiene and privacy')
sums = dict(reversed(l.split(None, 1)) for l in (PKT / 'SHA256SUMS').read_text().splitlines() if l.strip())
check('SHA256SUMS matches every listed packet file', bool(sums) and all(H((PKT / n.strip().lstrip('*')).read_bytes()) == h for n, h in sums.items()), str(len(sums)))
text = b'\n'.join(f.read_bytes() for f in PKT.iterdir() if f.is_file()).decode('utf-8', 'replace')
hits = [p for p in (r'/home/[a-z]', r'/Users/', r'/root/', r'hf_[A-Za-z0-9]{20,}', r'[\w.+-]+@[\w-]+\.(com|edu|cn|org)', r'ssh ', r'password', r'token\s*[:=]\s*["\']?[A-Za-z0-9]{12,}') if re.search(p, text)]
check('no user paths, credentials, addresses or tokens in the packet text', not hits, str(hits))
def strings(o, key=None):
    if isinstance(o, dict):
        for k, v in o.items(): yield from strings(v, k)
    elif isinstance(o, list):
        for v in o: yield from strings(v, key)
    elif isinstance(o, str) and key != 'command': yield o      # the one descriptive field: the pytest command line
long_strings = [s for f in PKT.iterdir() if f.suffix == '.json' for s in strings(J(f)) if len(s) >= 200]
check('no long free text in the packet JSON files (nothing that could be LogiQA question or answer text)', not long_strings, str([s[:60] for s in long_strings[:2]]))
exp = J(PKT / 'B3_EXPORT_REPLAY.json'); pubfile = REP / 'amendment11_addendum7_results_v1/b4' / idx['endpoints']['b4_qwen_p_lr3em05_s17']['evidence']['choices']['archive']
fields = {k for l in pubfile.read_bytes().splitlines() for k in json.loads(l)}
check('the public choice schema holds only id, draw, gold letter, strict prediction, recognition category, recognised letter and output token count, and the row check refuses any extra field',
      fields == {'id', 'draw', 'gold', 'strict_prediction', 'recognition_category', 'recognized_letter', 'output_tokens'} and exp['matched'] is True and exp['responses'] == 11004
      and raises(old.b3.checked_rows, b'\n'.join(json.dumps(dict(json.loads(l), text='x')).encode() for l in pubfile.read_bytes().splitlines())))
cpu = J(PKT / 'CPU_TESTS.json')
check('the packet reports a CPU-only run with no training or generation', cpu['status'] == 'passed' and cpu.get('new_model_training_runs', 0) == 0 and cpu.get('new_model_generation_runs', 0) == 0 and cpu['tests']['failures'] == 0, str(cpu['tests'].get('passed')))

n_ok = sum(ok for _, ok in results); print('\n%d of %d checks passed' % (n_ok, len(results)))
json.dump({'commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(), 'base_packet_a': BASE_A, 'passed': n_ok, 'total': len(results), 'checks': [{'check': t, 'ok': ok} for t, ok in results]},
          open(sys.argv[2], 'w'), indent=1, ensure_ascii=False)
sys.exit(0 if n_ok == len(results) else 1)
