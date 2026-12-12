"""Independent CPU pre-review of Addendum 7 packet C (M1 on either card) at a given commit.

Usage: python review_a11_addendum7_c.py SRC COMMIT OUT.json BASE_B
  SRC is a checkout of the reviewed commit (run with SRC as the working directory); BASE_B is the accepted packet B commit.
Nothing here uses a GPU or loads a model.
"""
import ast, contextlib, hashlib, io, itertools, json, subprocess, sys, tempfile, zipfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

SRC = Path(sys.argv[1]).resolve(); BASE = sys.argv[4]
REP = SRC / 'reports/p012_20261111'; REVA, REVB, REVC = (REP / f'amendment11_addendum7_review_{x}_v1' for x in 'abc')
from experiments.p012 import a11_addendum7 as reg, a11_grid as grid, a11_addendum6_run as runner, a11_b4 as b4
from operations.p012 import a11_addendum7_exec as entry
H = lambda b: hashlib.sha256(b).hexdigest(); J = lambda p: json.loads(Path(p).read_bytes())
results = []
def check(tag, cond, extra=''):
    results.append((tag, bool(cond))); print('  [%s] %s %s' % ('ok' if cond else 'FAIL', tag, extra)); return bool(cond)
def member(archive, name):
    with zipfile.ZipFile(REP / archive) as z: return z.read(name)
cells = list(reg.registered(grid.Arm)); m1 = [a for a in cells if a.group == 'm1']; seed_of = lambda a: 29 if a.group == 'h5' else 17

print('[1] What changed')
changed = sorted(subprocess.check_output(['git', 'diff', '--name-only', BASE, 'HEAD', '--', 'experiments', 'operations', 'tests', 'analysis'], text=True).split())
check('against the accepted packet B commit only the grid entry, its dispatcher, the Addendum 7 phase entry and one new test file changed',
      changed == ['experiments/p012/a11_addendum6_run.py', 'experiments/p012/a11_grid.py', 'operations/p012/a11_addendum7_exec.py', 'tests/test_p012_a11_addendum7_device.py'], str(changed))
old = {f: subprocess.check_output(['git', 'show', f'{BASE}:{f}'], text=True) for f in changed[:3]}; new = {f: (SRC / f).read_text() for f in changed[:3]}
fn = lambda text: {n.name: n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef)}
g_old, g_new = fn(old['experiments/p012/a11_grid.py']), fn(new['experiments/p012/a11_grid.py'])
diff_fns = sorted(n for n in g_new if n not in g_old or ast.dump(g_old[n]) != ast.dump(g_new[n]))
check('in the grid entry only train_arm, evaluate and main changed, plus the new route_device', diff_fns == ['evaluate', 'main', 'route_device', 'train_arm'] and set(g_old) <= set(g_new), str(diff_fns))
class Default(ast.NodeTransformer):
    """The code with no alternate device requested: route_device(...) is a.device; the M1 same-device guard and the assignment are dropped."""
    def visit_Call(self, n):
        self.generic_visit(n)
        if isinstance(n.func, ast.Name) and n.func.id == 'route_device': return ast.Attribute(ast.Name('a', ast.Load()), 'device', ast.Load())
        return n
    def visit_If(self, n):
        self.generic_visit(n)
        if 'device_index' in ast.dump(n.test): return None
        return n
    def visit_Assign(self, n):
        self.generic_visit(n)
        if len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and n.targets[0].id == 'device': return None
        return n
    def visit_Name(self, n): return ast.Attribute(ast.Name('a', ast.Load()), 'device', ast.Load()) if n.id == 'device' and isinstance(n.ctx, ast.Load) else n
norm = lambda node: ast.unparse(ast.fix_missing_locations(Default().visit(node)))
check('with no alternate device requested, train_arm and evaluate reduce exactly to the packet B code', all(norm(g_new[n]) == ast.unparse(g_old[n]) for n in ('train_arm', 'evaluate')))
d_old, d_new = fn(old['experiments/p012/a11_addendum6_run.py']), fn(new['experiments/p012/a11_addendum6_run.py'])
check('in the dispatcher only the printed device of the admission line changed', sorted(n for n in d_new if ast.dump(d_old[n]) != ast.dump(d_new[n])) == ['dispatch'] and norm(d_new['dispatch']) == ast.unparse(d_old['dispatch']))
check('the generation transport is the reviewed file, and the device table is unchanged', H((SRC / 'operations/p012/a11_gpu_exec.py').read_bytes()) == entry.TRANSPORT_SHA == '9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc'
      and entry.DEVICES == {0: 'GPU-257157fd-d98b-ccdd-4db0-1ccaf0805cfb', 1: 'GPU-21c1fed8-942e-17f2-dbd3-98a2b8009f08'})

print('\n[2] Which cells may take the second card')
ok = True; bad = []
for a in cells:
    for seed, dev, phase in itertools.product((17, 29), (0, 1), ('train', 'greedy', 'sampled')):
        disp = None
        try: disp = reg.disposition(a, seed)
        except ValueError: pass
        want = disp is not None and disp != 'reuse_b0' and (phase != 'sampled' or a.group in ('h5', 'f1')) and (dev == 0 or (a.group == 'm1' and phase != 'sampled'))
        try: argv = entry.route(phase, a, seed, 1, 1, dev); got = ('--addendum7-device' in argv) == (dev == 1) and (argv[argv.index('--addendum7-device') + 1] == '1' if dev == 1 else True)
        except ValueError: got = False
        if got != want: ok = False; bad.append((a.name, seed, dev, phase, got, want))
for dev in (2, -1):
    try: entry.route('train', m1[0], 17, 1, 1, dev); ok = False
    except ValueError: pass
check('entry routes over 70 arms x 2 seeds x 2 cards x 3 phases: card 1 only for M1 training and greedy at seed 17 (never the two reused endpoints, never sampled); card 0 routes as before; other indices refused', ok, str(bad[:3]))
r = [grid.route_device(a, seed_of(a), None) for a in cells]
refused = 0
for a in cells:
    for req in (0, 1, 2):
        try: v = grid.route_device(a, seed_of(a), req); assert a.group == 'm1' and req == 1 and v == 1
        except ValueError: refused += 1
try: grid.route_device(m1[0], 29, 1); refused -= 1000
except ValueError: pass
check('route_device: default is the registered card 0 for all 70 arms; an explicit request is honoured only for M1, card 1, seed 17', r == [0] * 70 and refused == 70 * 3 - len(m1))
with patch('experiments.p012.a11_addendum6_run.dispatch', return_value=True) as admit:
    def run(argv):
        n0 = admit.call_count
        with patch('sys.argv', ['grid', *argv]), contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            try: grid.main(); return admit.call_count == n0 + 1
            except SystemExit: return False
    ok = all(run(['check', a.name, '--seed', str(seed_of(a)), '--addendum7-device', '1']) == (a.group == 'm1') and run(['check', a.name, '--seed', str(seed_of(a))]) for a in cells)
    ok &= not run(['check', m1[0].name, '--seed', '29', '--addendum7-device', '1']) and not run(['check', m1[0].name, '--seed', '17', '--addendum7-device', '0'])
    ok &= not any(run(['check', n, '--addendum7-device', '1']) for n, a in list(grid.arms().items())[:60] if a.group not in reg.GROUPS)
check('through the real argument parser: the flag is accepted only for M1 arms at seed 17; every arm still passes without it; earlier arms refuse it', ok)

print('\n[3] Recipes and checks are unchanged')
tmp = tempfile.TemporaryDirectory(); private = Path(tmp.name)
recA, recB = J(REVA / 'SOURCES.json')['training_recipes'], J(REVB / 'SOURCES.json')['training_recipes']
for a in cells:
    rec = recB if a.group == 'm1' else recA; blob = member(rec[f'{a.model}/p{a.p}_k{a.k}_e{a.e}']['archive'], 'training/inputs/examples.jsonl')
    f = private / (reg.m1 if a.task == 'math' else reg.data).relative_source(a.task, a.p, a.k); f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(blob)
pubA = {(r['arm'], r['seed']): r for r in J(REVA / 'CHECKS.json')['checks']}; pubB = {(r['arm'], r['seed']): r for r in J(REVB / 'CHECKS.json')['checks']}
mine = {a.name: json.loads(json.dumps(runner.describe(a, seed_of(a), private, grid.REPORT, reg))) for a in cells}
check('the 38 packet A rows and the 32 packet B M1 rows regenerated at this commit equal the published ones', all(mine[a.name] == (pubB if a.group == 'm1' else pubA)[a.name, seed_of(a)] for a in cells))
okd = True
for a in m1[:6] + m1[-6:]:
    out = {}
    for dev in (0, 1):
        cmd = [sys.executable, '-m', 'operations.p012.a11_addendum7_exec', 'check', a.name, '--seed', '17', '--device', str(dev), '--references', str(grid.REPORT), '--private', str(private)]
        out[dev] = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
    okd &= out[0] == out[1] and json.loads(out[0]) == mine[a.name]
check('the command-line check of an M1 cell prints the same bytes for card 0 and card 1 (12 cells tried), equal to the packet B row', okd)
pc = J(REVC / 'CHECKS.json')
rows_c = pc['checks'] if isinstance(pc, dict) and 'checks' in pc else pc
flat = json.dumps(pc)
check('packet C CHECKS.json contains every packet B M1 row unchanged', all(json.dumps(pubB[a.name, 17])[1:-1] in flat or pubB[a.name, 17] in (rows_c if isinstance(rows_c, list) else []) for a in m1), str(type(rows_c).__name__))
check('B4 registry and entry are byte-identical to packet B', all(subprocess.check_output(['git', 'show', f'{BASE}:{f}']) == (SRC / f).read_bytes() for f in ('experiments/p012/a11_b4.py', 'operations/p012/a11_addendum7_b4_exec.py', 'experiments/p012/a11_logiqa.py', 'experiments/p012/a11_addendum7.py', 'operations/p012/a11_addendum7_analysis.py', 'operations/p012/a11_addendum7_evidence.py', 'experiments/p012/a11_v1.py')))

print('\n[4] Device plumbing with the launchers replaced by recorders')
from types import SimpleNamespace
calls = []
def fake_train(run, request, mapping, device, role, sha, **kw): calls.append(('train', device, role, request['config']['learning_rate'], request['dataset']['sha256']))
a = next(x for x in m1 if x.model == 'qwen_instruct' and (x.p, x.k, x.e) == (512, 8, 2) and x.lr == 3e-6)
ok = True; err = ''
try:
    for dev in (None, 1):
        args = SimpleNamespace(private=private, d0_stats_sha=None, seed=17, addendum7_device=dev, attempt=1)
        with patch.object(grid, 'train', fake_train), patch.object(grid, 'save', lambda *x, **k: None), patch.object(grid, 'lengths_and_encoder', lambda *x, **k: ({'over_cutoff': 0, 'max_tokens': 1}, None), create=True):
            try: grid.train_arm(a, args, Path(tmp.name) / f'run{dev}', {'git_head': 'x'})
            except Exception as e: err = repr(e)[:200]; ok = False
    ok &= [c[1:3] for c in calls] == [(0, 'GPU-1'), (1, 'GPU-2')] and len({c[3:] for c in calls}) == 1 and calls[0][3] == 3e-6
except Exception as e:
    ok = False; err = repr(e)[:200]
check('train_arm hands the same recipe and data to the launcher on card 0 by default and on card 1 when asked', ok, err + ' ' + str(calls))

n_ok = sum(v for _, v in results); print('\nchecks passed: %d of %d' % (n_ok, len(results)))
json.dump({'reviewed_commit': sys.argv[2], 'checks': [{'check': t, 'passed': v} for t, v in results]}, open(sys.argv[3], 'w'), indent=1)
sys.exit(0 if n_ok == len(results) else 1)
