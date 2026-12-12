"""Independent CPU pre-review of Addendum 8 packet C (S5: Qwen2.5 0.5B and 3B on GSM8K, sampling on either card) at a given commit.

Usage: python review_a11_addendum8_c.py SRC OUT.json BASE_B SCRATCH
  SRC is a clean checkout of the reviewed commit (run with SRC as the working directory); BASE_B is the accepted packet B commit;
  SCRATCH is an empty directory. Nothing here uses a GPU or loads a model.
"""
import ast, hashlib, itertools, json, os, re, subprocess, sys
from collections import Counter
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

SRC = Path(sys.argv[1]).resolve(); BASE_B = sys.argv[3]; SCRATCH = Path(sys.argv[4])
REP = SRC / 'reports/p012_20261111'; PKT = REP / 'amendment11_addendum8_review_c_v1'
from experiments.p012 import a11_addendum8 as reg, a11_grid as grid, a11_s5 as s5, a11_v1 as v1
from operations.p012 import a11_addendum7_exec as entry, a11_addendum8_s5_analysis as analysis, a11_addendum7_evidence as evidence
H = lambda b: hashlib.sha256(b).hexdigest(); J = lambda p: json.loads(Path(p).read_bytes())
results = []
def check(tag, cond, extra=''):
    results.append((tag, bool(cond))); print('  [%s] %s %s' % ('ok' if cond else 'FAIL', tag, extra)); return bool(cond)
def raises(fn, *a, **k):
    try: fn(*a, **k); return False
    except (ValueError, SystemExit, KeyError, LookupError): return True
SHAPE = {'L': (512, 1, 2), 'P': (4096, 1, 2), 'K8': (512, 8, 2), 'R': (512, 1, 16)}; SMALL, LARGE = 'qwen_05b_instruct', 'qwen_3b_instruct'
REV = {SMALL: ('Qwen/Qwen2.5-0.5B-Instruct', '7ae557604adf67be50417f59c2c2f167def9a775'), LARGE: ('Qwen/Qwen2.5-3B-Instruct', 'aa8e72537993ba99e69dfaafa59ed015b17504d1')}
WANT = {(m, 0, 1, 2, 1e-5) for m in REV} | {(m, *s, r) for m in REV for s in SHAPE.values() for r in (1e-6, 3e-6, 1e-5)} | {(m, *SHAPE[l], x) for m, x in ((SMALL, 3e-5), (LARGE, 3e-7)) for l in ('P', 'R')}
GSM = {(512, 1): '929ded680eef7305c0c0cce4f06b0843ae2b2420103ff2357c0b64b271ac8c2a', (4096, 1): '3be09142476d2a07aef9a5f98e4bfa0236056e81540728a0f09aaad8063ee377', (512, 8): 'b1aab92b26e9b6b2906192458fcd052d940198fb3f875edea8cf4f5933e90a00'}
cells = list(s5.registered(grid.Arm)); allreg = list(reg.registered(grid.Arm)); ab = [a for a in allreg if a.group in ('m2', 'e2')]
env = dict(os.environ, CUDA_VISIBLE_DEVICES='')

print('[1] What changed')
changed = sorted(subprocess.check_output(['git', 'diff', '--name-only', BASE_B, 'HEAD', '--', 'experiments', 'operations', 'tests', 'analysis'], text=True).split())
expect = ['experiments/p012/a11_addendum6_run.py', 'experiments/p012/a11_addendum8.py', 'experiments/p012/a11_grid.py', 'experiments/p012/a11_s5.py', 'operations/p012/a11_addendum7_evidence.py',
          'operations/p012/a11_addendum7_exec.py', 'operations/p012/a11_addendum8_review.py', 'operations/p012/a11_addendum8_s5_analysis.py', 'operations/p012/a11_addendum8_s5_review.py', 'tests/test_p012_a11_addendum8_s5.py']
check('against the accepted packet B commit, ten code files changed; the LogiQA side is untouched', changed == expect and not [f for f in changed if 'logiqa' in f or 'b4' in f or 'l2' in f], str(changed))
b = J(PKT / 'BINDINGS.json')
check('the packet binds the changed files by hash, and the hashes match the reviewed commit', set(b['source_sha256']) >= set(expect) and all(H((SRC / f).read_bytes()) == h for f, h in b['source_sha256'].items()))
fn = lambda text: {n.name: n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.FunctionDef)}
def changed_fns(f):
    o, n = fn(subprocess.check_output(['git', 'show', f'{BASE_B}:{f}'], text=True)), fn((SRC / f).read_text())
    return sorted(k for k in n if k not in o or ast.dump(o[k]) != ast.dump(n[k])), set(o) <= set(n)
ch = {f: changed_fns(f) for f in expect if not f.endswith(('a11_s5.py', 's5_analysis.py', 's5_review.py', 'addendum8_s5.py'))}
check('functions changed in existing files: grid entry (eval_request, model_spec), dispatcher (describe, dispatch), Addendum 8 registry (seven functions, one new), evidence loader (unpack), phase entry (route), packet A generator (check); none removed',
      ch['experiments/p012/a11_grid.py'][0] == ['eval_request', 'model_spec'] and ch['experiments/p012/a11_addendum6_run.py'][0] == ['describe', 'dispatch']
      and ch['experiments/p012/a11_addendum8.py'][0] == ['check_condition', 'disposition', 'greedy_packet', 'recipe_key', 'recipe_source', 'registered', 'samples', 'source_arm']
      and ch['operations/p012/a11_addendum7_evidence.py'][0] == ['unpack'] and ch['operations/p012/a11_addendum7_exec.py'][0] == ['route'] and ch['operations/p012/a11_addendum8_review.py'][0] == ['check'] and all(v[1] for v in ch.values()),
      str({k.split('/')[-1]: v[0] for k, v in ch.items()}))
check('the generation transport is the reviewed file, and the device table is unchanged', H((SRC / 'operations/p012/a11_gpu_exec.py').read_bytes()) == entry.TRANSPORT_SHA == '9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc'
      and entry.DEVICES == {0: 'GPU-257157fd-d98b-ccdd-4db0-1ccaf0805cfb', 1: 'GPU-21c1fed8-942e-17f2-dbd3-98a2b8009f08'})
def regenerate(module, args, paths):
    """Run the execution side's own packet generator on this commit and report which committed packet files change."""
    r = subprocess.run([sys.executable, '-B', '-W', 'ignore', '-m', module, *args], env=env, capture_output=True, text=True)
    out = subprocess.check_output(['git', 'status', '--short', '--', *paths], text=True).split('\n'); diffs = {}
    for line in filter(None, out):
        f = line[3:]; new = (SRC / f).read_bytes(); oldb = subprocess.check_output(['git', 'show', f'HEAD:{f}']); diffs[f] = (new, oldb)
    subprocess.check_call(['git', 'checkout', '-q', '--', *paths]); return r.returncode, diffs
(SCRATCH / 'c').mkdir(parents=True, exist_ok=True); (SCRATCH / 'a').mkdir(parents=True, exist_ok=True)
rc_c, d_c = regenerate('operations.p012.a11_addendum8_s5_review', ['--private', str(SCRATCH / 'c')], ['reports/p012_20261111/amendment11_addendum8_review_c_v1'])
check('running the packet generator on this commit reproduces packet C byte for byte (30 check rows, 28 sampling requests, recipe sources)', rc_c == 0 and not d_c, str(sorted(d_c)))
rc_a, d_a = regenerate('operations.p012.a11_addendum8_review', ['--private', str(SCRATCH / 'a')], ['reports/p012_20261111/amendment11_addendum8_review_a_v1'])
check('under this commit the 26 packet A check rows (M2 and numeric E2) regenerate byte for byte, so those cells behave as reviewed', rc_a == 0 and not d_a, str(sorted(d_a)))
rc_b, d_b = regenerate('operations.p012.a11_addendum8_logiqa_review', [], ['reports/p012_20261111/amendment11_addendum8_review_b_v1'])
def strip_ast(raw):
    d = json.loads(raw); d.get('source_comparison', {}).pop('matching_ast_sha256', None); return d
only_ast = all(f.endswith('CHECKS.json') and strip_ast(n) == strip_ast(o) for f, (n, o) in d_b.items())
check('under this commit the 20 packet B check rows regenerate identically; the only differing block is a table of syntax-tree hashes that depends on the Python version (3.12 on the host, 3.13 here)', rc_b == 0 and only_ast, str(sorted(d_b)))

print('\n[2] Scope: which cells, seeds, phases and cards are admitted')
got = {(a.model, a.p, a.k, a.e, a.lr) for a in cells}
disp = Counter(reg.disposition(a, 17) for a in cells)
check('the registry holds exactly the S5 cells of Addendum 8: per student one untuned evaluation, 12 fixed fits and 2 possible boundary fits (30 names in all)', got == WANT and len(cells) == 30 and len({a.name for a in cells}) == 30 and all(a.task == 'gsm8k' and a.group == 's5' for a in cells))
cond = {(a.model, a.lr) for a in cells if reg.disposition(a, 17) == 'conditional'}
check('dispositions: 2 untuned, 20 unconditional fits, 8 conditional (the four boundary fits, and the four 3B fits at 1e-5 that the time rule can cancel)', disp == {'untuned': 2, 'train': 20, 'conditional': 8} and cond == {(SMALL, 3e-5), (LARGE, 3e-7), (LARGE, 1e-5)}, str(dict(disp)))
bad = []
for a in cells:
    for seed, dev, phase in itertools.product((17, 29), (0, 1), ('check', 'train', 'greedy', 'sampled')):
        want = seed == 17 and (bool(a.p) or phase in ('greedy', 'check'))
        try: argv = entry.route(phase, a, seed, 1, 1, dev, reg); ok = (('--addendum7-device' in argv) == (dev == 1)) and (('--sampled' in argv) == (phase == 'sampled')) and a.name in argv
        except ValueError: ok = False
        if ok != want: bad.append((a.name, seed, dev, phase))
    if not raises(entry.route, 'train', a, 17, 1, 1, 0): bad.append(('old registry', a.name))
    for other in (replace(a, task='math'), replace(a, lr=3e-5 if a.model == LARGE else 3e-7), replace(a, model='qwen_instruct'), replace(a, redraw=1)):
        if (other.model, other.p, other.k, other.e, other.lr) not in WANT or other.task != 'gsm8k' or other.redraw:
            if not raises(reg.disposition, other, 17): bad.append(('variant', other.name))
check('phase entry over 30 cells x 2 seeds x 2 cards x 4 phases: seed 17 only; fits may train, greedy-evaluate and sample on either card; untuned models get greedy only; other tasks, rates and models are refused', not bad, str(bad[:3]))
bad = []
for a in ab:
    s = reg.seed_for(a)
    if reg.disposition(a, s) != 'train' or reg.samples(a) or not raises(reg.disposition, a, 46 - s) or not raises(entry.route, 'sampled', a, s, 1, 1, 0, reg): bad.append(a.name)
check('M2 and the numeric E2 cells are unchanged in this registry: same 26 cells, same seeds, still no sampling', len(ab) == 26 and not bad and Counter(a.group for a in ab) == {'m2': 16, 'e2': 10})
with patch.object(grid, 'read', return_value={'device_index': 0}):
    same = all(raises(grid.evaluate, a, SimpleNamespace(seed=17, addendum7_device=1), Path('x'), {}) for a in cells if a.p)
check('greedy evaluation on a card other than the training card is refused for all 28 fits', same)

print('\n[3] Boundary fits, the 3B time rule and admission order')
edge = {SMALL: 1e-5, LARGE: 1e-6}; ok = True
for m in REV:
    for lab in SHAPE:
        for c in itertools.product((500, 501, 502), repeat=3):
            counts = dict(zip((1e-6, 3e-6, 1e-5), c)); mine = (s5.EXTRA[m] if lab in ('P', 'R') and counts[edge[m]] > max(v for r, v in counts.items() if r != edge[m]) else None)
            if s5.boundary(m, lab, counts) != mine: ok = False
check('boundary rule equals my reading on all 216 count patterns: only P or R, only when the edge rate is strictly best (0.5B: 1e-5 -> 3e-5; 3B: 1e-6 -> 3e-7); ties do not open a fit',
      ok and s5.boundary(LARGE, 'P', {3e-6: 1, 1e-6: 2}, True) is None and raises(s5.boundary, SMALL, 'P', {3e-6: 1, 1e-6: 2}) and raises(s5.boundary, SMALL, 'P', {3e-6: 1, 1e-6: 2}, True))
check('3B time rule: training plus greedy plus sampled evaluation strictly above 3,000 seconds restricts 3B to 1e-6 and 3e-6; exactly 3,000 does not; invalid timings are refused',
      s5.time_rule(1800, 400, 800)['two_rates_only'] is False and s5.time_rule(1800, 400, 800.001)['two_rates_only'] is True and raises(s5.time_rule, 100, 200, 0) and raises(s5.time_rule, 100, 200, float('nan')))
pilot = grid.Arm('s5', LARGE, 'gsm8k', *SHAPE['P'], lr=3e-6)
class Fake:
    """Stand-in for the registry: which greedy archives exist and how many answers each has right."""
    def __init__(self, counts, have_pilot): self.counts, self.have_pilot = counts, have_pilot
    def greedy_packet(self, a, seed, references, runs, attempt=None):
        if a == pilot and not self.have_pilot: raise ValueError('no pilot archive')
        if a != pilot and (a.model, a.p, a.k, a.e, a.lr) not in self.counts: raise ValueError('no archive')
        return Path('greedy.zip')
    def validate_greedy(self, a, seed, packet, cfg, raw, science): return self.counts.get((a.model, a.p, a.k, a.e, a.lr), 600), {'training_run_id': 'run'}
class Runs:
    def __init__(self, n): self.n = n
    def glob(self, pattern): return [Path('s%d.zip' % i) for i in range(self.n)]
def admitted(a, slow=False, have_pilot=True, counts=None):
    with patch.object(s5, 'trial_timing', return_value={'two_rates_only': slow}):
        return not raises(s5.gate, a, None, Runs(1 if have_pilot else 0), None, None, 'f' * 40, Fake(counts or {}, have_pilot))
bad = []
for a in cells:
    if not a.p:
        if not admitted(a, have_pilot=False): bad.append(('untuned', a.name)); continue
        continue
    full = a.p * a.k * a.e == 8192; extra = a.lr == s5.EXTRA[a.model]
    if a.model == SMALL and not extra and not admitted(a, have_pilot=False): bad.append(('0.5B needs no pilot', a.name))
    if a.model == LARGE and a != pilot and not extra:
        needs = full or a.lr == 1e-5
        if admitted(a, have_pilot=False) == needs: bad.append(('pilot first', a.name))
        if admitted(a, slow=True) != (a.lr != 1e-5): bad.append(('slow', a.name))
        if not admitted(a, slow=False): bad.append(('fast', a.name))
    if a == pilot and not admitted(a, have_pilot=False): bad.append(('pilot itself', a.name))
    if extra:
        best = {(a.model, a.p, a.k, a.e, r): n for r, n in zip((1e-6, 3e-6, 1e-5), ((601, 600, 600) if a.model == LARGE else (600, 600, 601)))}
        tie = {k: 600 for k in best}
        if not admitted(a, counts=best) or admitted(a, counts=tie) or admitted(a, counts={}) or (a.model == LARGE and admitted(a, slow=True, counts=best)): bad.append(('boundary', a.name))
check('admission at run time: 0.5B fits and the 3B short fits at 1e-6 and 3e-6 need nothing; every other 3B fit waits for the P fit at 3e-6 with both evaluations; a slow trial cancels the 3B fits at 1e-5 and the 3B boundary fits; a boundary fit needs all three counts and a strict maximum at the edge', not bad, str(bad[:4]))
def launch(work, phase, command, device, role): return (phase, device, role)
tm = lambda dev: patch.object(s5, 'read', return_value={'device_index': dev})
with tm(1): w = s5.sample_launcher(1, Path('t'), Path('g'), launch); fwd = w(None, 'generation', [], 0, 'GPU-1'); refuse_other = raises(w, None, 'training', [], 0, 'GPU-1') and raises(w, None, 'generation', [], 1, 'GPU-2')
with tm(0): mismatch = raises(s5.sample_launcher, 1, Path('t'), Path('g'), launch); w0 = s5.sample_launcher(0, Path('t'), Path('g'), launch); fwd0 = w0(None, 'generation', [], 0, 'GPU-1')
check('sampling follows the fit: it is launched on the card that trained and greedy-evaluated the cell (either card), refuses a card that differs from them, and forwards only the unmodified V1 generation request', fwd == ('generation', 1, 'GPU-2') and fwd0 == ('generation', 0, 'GPU-1') and refuse_other and mismatch and raises(s5.sample_launcher, 2, Path('t'), Path('g'), launch))
check('storage reserve before each fit: 15 GiB for 3B and 4 GiB for 0.5B on the training volume, plus 3 GiB for evaluation', 'required = (15 if model == LARGE else 4) * 2**30' in (SRC / 'experiments/p012/a11_s5.py').read_text() and 'eval_bytes = 3 * 2**30' in (SRC / 'experiments/p012/a11_s5.py').read_text())

print('\n[4] Students, recipes, data and evaluation settings')
c1 = {m: J(REP / 'c1' / (REV[m][0].replace('/', '__') + '_FILES.json')) for m in REV}; c15 = J(REP / 'c1/Qwen__Qwen2.5-1.5B-Instruct_FILES.json'); fh = lambda d: {x['path']: x['sha256'] for x in d['files']}
tok = ('tokenizer_config.json', 'tokenizer.json', 'merges.txt', 'vocab.json')
check('both new students are pinned to one revision each, with a file inventory; their four tokenizer files (which carry the chat template) are byte-identical to the Qwen2.5-1.5B-Instruct ones already in use',
      all((c1[m]['repo'], c1[m]['revision']) == REV[m] == (s5.REPOS[m], s5.REVISIONS[m]) and all(fh(c1[m])[t] == fh(c15)[t] for t in tok) and any(p.endswith('.safetensors') for p in fh(c1[m])) for m in REV)
      and all(grid.Arm('s5', m, 'gsm8k').family == 'qwen' for m in REV))
mb = J(PKT / 'MODEL_BINDINGS.json')
check('licences recorded: 0.5B under Apache 2.0, 3B under the Qwen research licence, each bound to the hash of the LICENSE file in the snapshot', mb[SMALL]['license'] == 'Apache License 2.0' and 'RESEARCH' in mb[LARGE]['license'].upper()
      and all(mb[m]['license_sha256'] == fh(c1[m])['LICENSE'] and mb[m]['files'] == c1[m]['files'] for m in REV), str({m: mb[m]['license'] for m in REV}))
ck = J(PKT / 'CHECKS.json'); rows = {r['arm']: r for r in ck['checks']}; src = J(PKT / 'SOURCES.json')['training_recipes']; bad = []
check('one check row per cell; both cards give identical payloads', set(rows) == {a.name for a in cells} and ck['counts'] == {'train': 20, 'conditional': 8, 'untuned': 2} and ck['identical_device_checks'] == [0, 1])
import zipfile
for a in cells:
    r = rows[a.name]; g = r['greedy_configuration']
    if (g['temperature'], g['n'], g['max_tokens'], g['seed'], g['protocol'], g['task'], g['top_p'], g['template_family'], r['questions'], r['seed'], r['model'], r['revision']) != (0.0, 1, 4096, 17, 'omi2', 'gsm8k', 1.0, 'qwen', 1319, 17, *REV[a.model]): bad.append(('greedy', a.name))
    if not a.p:
        if r['training'] is not None or 'sampling_configuration' in r or r['model_identity'] != 'pinned_hub' or (g['model'], g['revision']) != REV[a.model]: bad.append(('untuned', a.name))
        continue
    t = r['training']; c = t['config']; ref = src['gsm8k/%s/p%d_k%d_e%d' % (a.model, a.p, a.k, a.e)]
    with zipfile.ZipFile(REP / ref['archive']) as z: man = json.loads(z.read('training/MANIFEST.json')); data_sha = H(z.read('training/inputs/examples.jsonl'))
    oldc = dict(man['config']); d = {k for k in set(c) | set(oldc) if k != 'output_dir' and c.get(k) != oldc.get(k)}
    want = {'model_name_or_path', 'model_revision'} | ({'learning_rate'} if a.lr != 1e-5 else set())
    if d != want or set(t['actual_differences']) != want or 'qwen_instruct' not in ref['archive'] or H((REP / ref['archive']).read_bytes()) != ref['sha256'] or oldc['model_name_or_path'] != 'Qwen/Qwen2.5-1.5B-Instruct': bad.append(('differences', a.name, sorted(d ^ want)))
    if (c['model_name_or_path'], c['model_revision'], c['template'], c['learning_rate'], c['seed'], c['data_seed'], c['num_train_epochs'], c['finetuning_type'], c['lr_scheduler_type'], c['per_device_train_batch_size']) != (*REV[a.model], 'qwen', a.lr, 17, 17, a.e, 'full', 'cosine', 8): bad.append(('values', a.name))
    if t['data']['sha256'] != GSM[a.p, a.k] or data_sha != GSM[a.p, a.k] or t['dose']['expected_updates'] != a.p * a.k * a.e // 8: bad.append(('data or dose', a.name))
    sc = r['sampling_configuration']
    if (sc['temperature'], sc['top_p'], sc['n'], sc['max_tokens'], sc['protocol'], sc['template_family'], sc['top_k']) != (0.7, 1.0, 8, 4096, 'omi2', 'qwen', -1) or {k: v for k, v in sc.items() if k not in ('temperature', 'n')} != {k: v for k, v in g.items() if k not in ('temperature', 'n')}: bad.append(('sampling', a.name))
check('all 28 recipes equal the main-grid Qwen2.5-1.5B-Instruct recipe of the same shape except the student, its revision and the learning rate; same three GSM8K training files; full fine-tuning, cosine, batch 8, seed 17', not [x for x in bad if x[0] in ('differences', 'values', 'data or dose')], str(bad[:3]))
check('evaluation: greedy on 1,319 questions for all 30 cells with the Qwen template; the two untuned models are evaluated from the pinned snapshots, greedy only; each fit also gets 8 draws at temperature 0.7, top-p 1.0, otherwise identical to its greedy request',
      not [x for x in bad if x[0] in ('greedy', 'untuned', 'sampling')], str(bad[:3]))
sm = J(PKT / 'SAMPLING.json'); seeds = [v1.sample_seed(i, 8, j) for i in range(1319) for j in range(8)]; oldA = J(REP / 'amendment11_addendum7_review_a_v1/SAMPLING.json')
ident = {'model', 'revision', 'training_run_id', 'checkpoint_manifest_sha256'}
check('sampling is the V1 and H5 procedure: same implementation hashes, the same 10,552 ordered seeds (20261203 + 8 x question position + draw), and every request equal to the V1 and H5 requests apart from which checkpoint is sampled',
      seeds == list(range(20261203, 20261203 + 10552)) and sm['ordered_seed_sha256'] == H(json.dumps(seeds, separators=(',', ':')).encode()) == oldA['ordered_seed_sha256'] and sm['implementation'] == oldA['implementation'] and len(sm['requests']) == 28
      and all(set(v['changed_vs_h5']) <= ident and all(v['requested'][k] == v['v1'][k] == v['h5'][k] for k in v['requested'] if k not in ident) for v in sm['requests'].values()))
oc = J(PKT / 'OFFLINE_CACHE.json')
check('the host reports both snapshots loadable offline in the training and evaluation environments, with the expected sizes (0.5B: 24 layers, width 896; 3B: 36 layers, width 2,048) and the shared vocabulary',
      all(oc[e][m]['revision'] == REV[m][1] and oc[e][m]['vocab'] == 151665 for e in ('train', 'eval') for m in REV) and (oc['train'][SMALL]['layers'], oc['train'][SMALL]['hidden_size'], oc['train'][LARGE]['layers'], oc['train'][LARGE]['hidden_size']) == (24, 896, 36, 2048))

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
def fit(tab, order):
    fe, fo = select(tab, order[0::2]), select(tab, order[1::2]); return {q: tab[fo if i % 2 == 0 else fe][q] for i, q in enumerate(order)}
def contrast(fa, fb, order):
    pt, lo, hi = boot([float(fa[q]) - float(fb[q]) for q in order]); thr = abs(pt) >= 3 and (lo > 0 or hi < 0); return dict(point=pt, lo=lo, hi=hi, cls='threshold_met' if thr else 'below_threshold')
PAIRS = (('P', 'L'), ('P', 'K8'), ('P', 'R'), ('L', 'R'), ('K8', 'R'))
rp = analysis.h5_replay(REP)
check('the analysis code reproduces the Qwen part of the published H5 analysis exactly, greedy and sampled', rp['matched'] is True and rp['questions'] == 1319 and rp['verified_qwen_endpoints'] == 28, str(rp['verified_qwen_endpoints']))
order, ref = analysis.h4_reference(REP); mid = ref['greedy']['crossfit_contrasts']['P_minus_L']
check('the 1.5B reference for the size trend is the published seed-17 analysis: P - L = +6.44', abs(mid['delta_pp'] - 6.44) < 0.005 and mid['classification'] == 'threshold_met', '%.3f' % mid['delta_pp'])
# end to end on stand-in labels: the published Qwen 1.5B seed-29 cells (greedy and 8-draw fractions) play the part of a new student
_, sc, _ = evidence.load('h5', REP, J(REP / 'amendment11_addendum7_results_v1/H5_INDEX.json'), REP / 'amendment11_addendum7_results_v1')
def stand_in(swap=None, drop=None):
    pts = {m_: {lab: {r: dict(sc[m_]['qwen_instruct', lab, 29, r]) for r in (1e-6, 3e-6, 1e-5)} for lab in SHAPE} for m_ in ('greedy', 'sampled')}
    if swap:
        for m_ in pts: pts[m_][swap[0]], pts[m_][swap[1]] = pts[m_][swap[1]], pts[m_][swap[0]]
    return pts
untuned = {q: i % 2 == 0 for i, q in enumerate(order)}; numbers = True
for swap in (None, ('P', 'L'), ('P', 'R')):
    pts = stand_in(swap)
    for lab in ('P', 'R'):                      # give the stand-in whatever boundary fit its own counts open, so the view is admissible
        counts = {r: sum(pts['greedy'][lab][r].values()) for r in (1e-6, 3e-6, 1e-5)}; add = s5.boundary(SMALL, lab, counts)
        if add:
            for m_ in pts: pts[m_][lab][add] = dict(pts[m_][lab][1e-5])
    view = analysis.model_view(SMALL, order, pts, untuned, False)
    for m_ in ('greedy', 'sampled'):
        ft = {lab: fit(pts[m_][lab], order) for lab in SHAPE}
        for p in PAIRS:
            c = contrast(ft[p[0]], ft[p[1]], order); t = view[m_]['crossfit_contrasts']['%s_minus_%s' % p]
            if max(abs(c['point'] - t['delta_pp']), abs(c['lo'] - t['lower95_pp']), abs(c['hi'] - t['upper95_pp'])) > 1e-9 or c['cls'] != t['classification']: numbers = False
extra_cell = {m_: {lab: dict(v) for lab, v in stand_in()[m_].items()} for m_ in ('greedy', 'sampled')}
for m_ in extra_cell: extra_cell[m_]['K8'][3e-5] = dict(extra_cell[m_]['K8'][1e-5])
check('S5 single-seed view on three stand-in students built from published cells: 30 contrasts (greedy and 8-draw) equal my independent implementation to 1e-9, with the same classifications; a cell at an unregistered rate is refused',
      numbers and raises(analysis.model_view, SMALL, order, extra_cell, untuned, False))
def models(sPL=7, sPR=8, sK=6, sLR=1, lPR=5, lK=4, lPL=1, lLR=1, mid_=6.44, samp=(7, 8, 5), unt=(35, 75), best=(1e-6, 3e-6, 3e-6, 1e-5)):
    st = lambda v: {'delta_pp': v, 'classification': 'threshold_met' if abs(v) >= 3 else 'below_threshold'}
    arms = {lab: {'full_test_upper_bound': {'selected_on_all': r}} for lab, r in zip(SHAPE, best)}
    g = lambda PL, PR, K, LR: {'crossfit_contrasts': {'P_minus_L': st(PL), 'P_minus_R': st(PR), 'K8_minus_R': st(K), 'L_minus_R': st(LR)}, 'arms': arms}
    return {SMALL: {'greedy': g(sPL, sPR, sK, sLR), 'sampled': g(samp[0], samp[1], 0, 0), 'untuned_greedy_pct': unt[0]}, 'qwen_instruct': {'greedy': g(mid_, 0, 0, 0)},
            LARGE: {'greedy': g(lPL, lPR, lK, lLR), 'sampled': g(0, samp[2], 0, 0), 'untuned_greedy_pct': unt[1]}}
base = analysis.predictions(models()); keys = ['S5-%s' % x for x in 'abcdefghijk']
flips = {'S5-a': dict(sPL=-7, samp=(-7, 8, 5)), 'S5-b': dict(sPR=2, samp=(7, 2, 5)), 'S5-c': dict(sK=-6), 'S5-d': dict(lPR=-5, samp=(7, 8, -5)), 'S5-e': dict(lK=2.9), 'S5-f': dict(lPL=-4), 'S5-g': dict(lPL=6.44),
         'S5-h': dict(sLR=-3), 'S5-i': dict(samp=(7, 8, 2)), 'S5-j': dict(unt=(45, 75)), 'S5-k': dict(best=(1e-5, 1e-5, 3e-6, 3e-7))}
okp = base == {k: True for k in keys} and all(analysis.predictions(models(**kw))[k_] is False for k_, kw in flips.items())
dirn = (analysis.predictions(models(sPL=-7, samp=(-7, 8, 5)))['S5-a'] is False and analysis.predictions(models(sPR=2, samp=(7, 2, 5)))['S5-b'] is False and analysis.predictions(models(lPR=-5, samp=(7, 8, -5)))['S5-d'] is False
        and analysis.predictions(models(lPL=-4))['S5-f'] is False and analysis.predictions(models(lPL=6.44))['S5-g'] is False and analysis.predictions(models(lPL=2.9))['S5-f'] is True)
check('S5 prediction decisions: all eleven come out as registered on constructed inputs, each exercised both ways; a difference in the wrong direction never counts as reaching the threshold; the size trend and the untuned levels use strict comparisons', okp and dirn, str(base))

print('\n[6] Packet hygiene')
sums = dict(reversed(l.split(None, 1)) for l in (PKT / 'SHA256SUMS').read_text().splitlines() if l.strip())
check('SHA256SUMS matches every listed packet file', bool(sums) and all(H((PKT / n.strip().lstrip('*')).read_bytes()) == h for n, h in sums.items()), str(len(sums)))
text = b'\n'.join(f.read_bytes() for f in PKT.iterdir() if f.is_file()).decode('utf-8', 'replace')
hits = [p for p in (r'/home/[a-z]', r'/Users/', r'/root/', r'hf_[A-Za-z0-9]{20,}', r'[\w.+-]+@[\w-]+\.(com|edu|cn|org)', r'ssh ', r'password', r'token\s*[:=]\s*["\']?[A-Za-z0-9]{12,}') if re.search(p, text)]
check('no user paths, credentials, addresses or access tokens in the packet text', not hits, str(hits))
cpu = J(PKT / 'CPU_TESTS.json')
check('the packet reports a CPU-only run with no training or generation', cpu['status'] == 'passed' and cpu['cuda_visible_devices'] == '' and cpu['new_model_training_runs'] == 0 and cpu['new_model_generation_runs'] == 0 and cpu['tests']['failures'] == 0, str(cpu['tests']['passed']))

n_ok = sum(ok for _, ok in results); print('\n%d of %d checks passed' % (n_ok, len(results)))
json.dump({'commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(), 'base_packet_b': BASE_B, 'passed': n_ok, 'total': len(results), 'checks': [{'check': t, 'ok': ok} for t, ok in results]},
          open(sys.argv[2], 'w'), indent=1, ensure_ascii=False)
sys.exit(0 if n_ok == len(results) else 1)
