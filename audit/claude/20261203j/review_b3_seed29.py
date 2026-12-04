"""Independent CPU pre-review of the two B3 seed-29 candidates (Addendum 5, block A), and a check of the output-length backfill.

Usage: python review_b3_seed29.py SCI TR PACKETS SITE TOKENS OLD_SCIENCE_FILE
  SCI      clean checkout of the science candidate (experiments/ and operations/ present)
  TR       clean checkout of the transport candidate (operations/ present)
  PACKETS  the three audited seed-17 packets, unpacked as L/, P/, R/
  SITE     directory with torch 2.5.1 and pyyaml
  TOKENS   the published seed-17 files with output lengths (L_choices.jsonl, P_choices.jsonl, R_choices.jsonl, TOKEN_MANIFEST.json)
  OLD_SCIENCE_FILE  experiments/p012/a11_logiqa.py as it was at the previously accepted science head
CPU only, no model, no LogiQA text. Tests that need the host layout create and remove a scratch /p012 directory.
"""
import ast, collections, hashlib, json, os, shutil, statistics, subprocess, sys, tempfile
from pathlib import Path
SCI, TR, PK, SITE, TOK, OLDFILE = (Path(a).resolve() for a in sys.argv[1:7])
SCIENCE, ROUTER, OLD_SCIENCE = '8c4bce33aa89dd596a53e8dfe4648456285a227a', '8311d86c3b9d0ffdf51ad8629a9915d04998e828', '085f5ffcce3604ed25d5574d0760fc6c6021a50d'
ADAPTER_SHA, ENTRY_SHA, GPU_EXEC_SHA = '0f4a912c33a0e2c503d708e2e32e3a23a6aa7c383a963020636f62cbb02960d5', '7a4880775af19dc0b89828ea627d2cc9d66e6db81fd9c1d2b6bf50d54586ff6c', '9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc'
ENTRY = TR / 'operations/p012/a11_b3_seed29_transport.py'
H = lambda b: hashlib.sha256(b).hexdigest(); J = lambda p: json.loads(Path(p).read_bytes())
ok_all = []
def check(tag, cond, extra=''):
    ok_all.append(bool(cond)); print('  [%s] %s %s' % ('ok' if cond else 'FAIL', tag, extra)); return bool(cond)
git = lambda d, *a: subprocess.check_output(['git', '-C', str(d), *a], text=True).strip()

print('[1] identity of the two candidates')
check('science checkout is the candidate commit and clean', git(SCI, 'rev-parse', 'HEAD') == SCIENCE and not git(SCI, 'status', '--porcelain', '--untracked-files=all'))
check('transport checkout is the candidate commit and clean', git(TR, 'rev-parse', 'HEAD') == ROUTER and not git(TR, 'status', '--porcelain', '--untracked-files=all'))
check('science candidate changes one file relative to the accepted head', git(SCI, 'diff', '--name-only', OLD_SCIENCE, SCIENCE).splitlines() == ['experiments/p012/a11_logiqa.py'] and git(SCI, 'rev-parse', SCIENCE + '^') == OLD_SCIENCE)
check('transport candidate adds one file and leaves the memory adapter and the device transport untouched', git(TR, 'diff', '--name-status', '0e483b014484e6e1313f68e91f2c3cef46c35347', ROUTER).split() == ['A', 'operations/p012/a11_b3_seed29_transport.py']
      and H((TR / 'operations/p012/a11_b3_adam_transport.py').read_bytes()) == ADAPTER_SHA and H((TR / 'operations/p012/a11_gpu_exec.py').read_bytes()) == GPU_EXEC_SHA and H(ENTRY.read_bytes()) == ENTRY_SHA)

print('\n[2] science candidate')
old_src, new_src = OLDFILE.read_text(), (SCI / 'experiments/p012/a11_logiqa.py').read_text()
def parts(src):
    body = ast.parse(src).body
    return {n.name: ast.dump(n) for n in body if isinstance(n, ast.FunctionDef)}, [ast.dump(n) for n in body if not isinstance(n, ast.FunctionDef)]
(of, oo), (nf, no) = parts(old_src), parts(new_src)
changed = sorted(k for k in nf if of.get(k) != nf[k])
check('only seven functions differ; every other function and every module-level statement is unchanged', set(of) == set(nf) and oo == no and changed == sorted(['training_dir', 'result_dir', 'generate', 'outcomes', 'choice_rows', 'full_sft', 'main']), str(changed))
sys.path.insert(0, str(SITE)); sys.path.insert(0, str(SCI)); os.environ['P012_CODE_COMMIT'] = SCIENCE
sys.dont_write_bytecode = True
from experiments.p012 import a11_logiqa as lg
from unittest.mock import patch
import io, contextlib, yaml
man = {a: J(PK / a / 'training/MANIFEST.json') for a in 'LPR'}; good = True; names = True
for a in 'LPR':
    cell, data = lg.ARMS[a]; m = man[a]
    for seed in (17, 29):
        cfg = lg.training_config(m['model']['repo'], m['model']['revision'], 'qwen', data, 'inputs', 'checkpoint', seed, cell); cfg['cutoff_len'] = lg.TRAINING_CUTOFF
        diff = sorted(k for k in set(cfg) | set(m['config']) if cfg.get(k) != m['config'].get(k))
        good &= diff == ([] if seed == 17 else ['data_seed', 'seed']) and cfg['seed'] == cfg['data_seed'] == seed
    good &= lg.grid_dose(cell) == m['dose'] and data == m['dataset']['name']
    names &= lg.training_dir('qwen', a).name == m['run_id'] and lg.training_dir('qwen', a, 29).name == m['run_id'][:-2] + '29' and lg.result_dir('qwen', a, 'test').name == f'a11_b3_qwen_{a.lower()}_test_s17' and lg.result_dir('qwen', a, 'test', 29).name == f'a11_b3_qwen_{a.lower()}_test_s29'
check('training request: with seed 17 it equals the audited request exactly; with seed 29 only the two seed fields differ; dose and data file unchanged', good)
check('run directories: seed-17 names equal the audited run names; seed-29 names differ only in the suffix', names)
def route(argv):
    rec = {}
    with tempfile.TemporaryDirectory() as t, patch.object(lg, 'ROOT', Path(t)), patch.object(lg, 'full_sft', lambda *a: rec.update(full_sft=a)), patch.object(lg, 'generate', lambda *a: rec.update(generate=a)), \
            patch.object(lg, 'launch', lambda work, phase, cmd, dev, role: rec.update(launch=(Path(work).name, phase, cmd[1:], dev, role, Path(work).is_dir()))), patch.object(sys, 'argv', ['a11_logiqa.py', *argv, '--private', 'p', '--assets', 'a']), contextlib.redirect_stderr(io.StringIO()):
        try: lg.main()
        except SystemExit as e: rec['exit'] = e.code
    return rec
r = [route(['train', 'qwen', '--arm', a, '--training-seed', '29']) for a in 'LPR']
check('train with seed 29 reaches the trainer with seed 29 for L, P and R', [x.get('full_sft') for x in r] == [(Path('p'), 'qwen', a, 29) for a in 'LPR'])
r = [route(['train', 'qwen', '--arm', a]) for a in ('L', 'P', 'R', 'S2', 'S4')]
check('without the option every arm, including S2 and S4, still trains with seed 17', [x.get('full_sft') for x in r] == [(Path('p'), 'qwen', a, 17) for a in ('L', 'P', 'R', 'S2', 'S4')])
r = route(['worker', 'qwen', '--arm', 'P', '--training-seed', '29']); check('evaluation worker receives the checkpoint seed', r.get('generate') == (Path('p'), 'qwen', 'P', 'test', 29))
r = route(['infer', 'qwen', '--arm', 'R', '--training-seed', '29']); L = r.get('launch')
check('evaluation launcher uses a seed-29 result directory and passes the seed on to the worker', L is not None and L[0] == 'a11_b3_qwen_r_test_s29' and L[1] == 'evaluation' and L[2][:5] == ['-m', 'experiments.p012.a11_logiqa', 'worker', 'qwen', '--arm'] and L[2][-6:-4] == ['--training-seed', '29'] and L[3:] == (0, 'GPU-1', True), str(L))
r = route(['infer', 'qwen', '--arm', 'R']); check('evaluation without the option keeps the seed-17 directory', r.get('launch', [None])[0] == 'a11_b3_qwen_r_test_s17')
bad = [['train', 'qwen', '--arm', 'S2'], ['train', 'qwen', '--arm', 'S4'], ['train', 'llama3', '--arm', 'L'], ['infer', 'qwen', '--arm', 'base'], ['infer', 'qwen', '--arm', 'L', '--mode', 'pilot'], ['check', 'qwen'], ['screen', 'qwen'], ['extension', 'qwen'], ['worker', 'llama3', '--arm', 'P']]
rej = [route(b + ['--training-seed', '29']) for b in bad] + [route(['train', 'qwen', '--arm', 'L', '--training-seed', '31'])]
check('ten unregistered uses of a second seed are refused before anything runs', all(x == {'exit': 2} for x in rej))
with tempfile.TemporaryDirectory() as t, patch.object(lg, 'ROOT', Path(t)):
    def proof(seed_dir, body):
        d = lg.result_dir('qwen', 'L', 'test', seed_dir); d.mkdir(parents=True); (d / 'COMPLETE.json').write_text(json.dumps(body))
    proof(29, {'model': lg.MODELS['qwen'], 'arm': 'L', 'mode': 'test'}); proof(17, {'model': lg.MODELS['qwen'], 'arm': 'L', 'mode': 'test', 'training_seed': 29}); msgs = []
    for s in (29, 17):
        try: lg.outcomes(Path(t), 'qwen', 'L', 'test', s); msgs.append(None)
        except Exception as e: msgs.append(str(e))
check('scoring refuses an evaluation whose recorded checkpoint seed differs from the requested one', msgs == ['Evaluation belongs to a different training seed'] * 2, str(msgs))

print('\n[3] transport candidate')
import importlib.util
sp = importlib.util.spec_from_file_location('seed29_route', ENTRY); rt = importlib.util.module_from_spec(sp); sp.loader.exec_module(rt)
check('entry pins the science candidate, the reviewed adapter hash and exactly the three registered cells', (rt.SCIENCE, rt.ADAPTER_SHA, rt.STEPS) == (SCIENCE, ADAPTER_SHA, {'L': 128, 'P': 1024, 'R': 1024}))
def seed29(a):
    m = man[a]; run = Path('/p012/training') / (m['run_id'][:-2] + '29')
    eff = dict(m['effective_config'], seed=29, data_seed=29, dataset_dir=str(run / 'inputs'), output_dir=str(run / 'checkpoint'))
    return run, dict(m, effective_config=eff, code_commit=SCIENCE, run_id=run.name), yaml.safe_load(yaml.safe_dump(eff, sort_keys=False))
pos = True; neg = 0; neg_total = 0
for a in 'LPR':
    run, m29, cfg = seed29(a); pos &= rt.checked_run(cfg, run, m29) == man[a]['dose']['expected_updates']
    variants = [({'seed': 17}, {}), ({'data_seed': 17}, {}), ({'per_device_train_batch_size': 4}, {}), ({'gradient_accumulation_steps': 2}, {}), ({'cutoff_len': 4096}, {}), ({'optim': 'adamw_torch_fused'}, {}), ({'finetuning_type': 'lora'}, {}), ({'template': 'llama3'}, {}),
                ({}, {'code_commit': OLD_SCIENCE}), ({}, {'run_id': man[a]['run_id']}), ({}, {'cell': 'S2'}), ({}, {'dose': dict(m29['dose'], expected_updates=64)})]
    for c_over, m_over in variants:
        c2 = dict(cfg, **c_over); m2 = dict(m29, **m_over); m2['effective_config'] = dict(m2['effective_config'], **c_over); neg_total += 1
        try: rt.checked_run(c2, run, m2)
        except ValueError: neg += 1
    for label, args in (('config differs from manifest', (dict(cfg, learning_rate=3e-5), run, m29)), ('seed-17 directory', (cfg, Path('/p012/training') / man[a]['run_id'], m29)), ('other root', (cfg, Path('/tmp') / run.name, m29))):
        neg_total += 1
        try: rt.checked_run(*args)
        except ValueError: neg += 1
check('the run check accepts the three seed-29 runs after a YAML round trip and returns 128, 1,024, 1,024', pos)
check('the run check refuses every altered configuration, manifest or directory', neg == neg_total, f'{neg} of {neg_total}')
env = dict(os.environ, P012_CODE_COMMIT=SCIENCE, P012_ADAM_TRANSPORT_COMMIT=ROUTER, PYTHONDONTWRITEBYTECODE='1'); env.pop('PYTORCH_CUDA_ALLOC_CONF', None)
HARNESS = r'''
import sys, json, os, runpy
from pathlib import Path
site, sci, entry, argv = sys.argv[1], sys.argv[2], sys.argv[3], json.loads(sys.argv[4])
sys.path.insert(0, site); sys.path.insert(0, str(Path(entry).parent))     # the script directory comes first when a script is run directly
sys.path.insert(0, sci); from experiments.p012 import a11_logiqa, local_b0; sys.path.pop(0)
calls = {}
a11_logiqa.full_sft = lambda *a: calls.update(full_sft=[str(x) for x in a])
local_b0.launch = lambda work, phase, cmd, dev, role: calls.update(inner=[str(work), phase, cmd, dev, role, os.environ.get('PYTORCH_CUDA_ALLOC_CONF')])
sys.argv = [entry] + argv
runpy.run_path(entry, run_name='__main__')
work = Path('/p012/training/a11_b3_qwen_l_s29'); trainer = str(Path(sys.executable).with_name('llamafactory-cli'))
local_b0.launch(work, 'training', [trainer, 'train', str(work / 'config.yaml')], 0, 'GPU-1')
refused = 0
for bad in (('evaluation', [trainer, 'train', str(work / 'config.yaml')], 0), ('training', [trainer, 'train', str(work / 'config.yaml')], 1), ('training', [trainer, 'train', 'other.yaml'], 0)):
    try: local_b0.launch(work, bad[0], bad[1], bad[2], 'GPU-1')
    except ValueError: refused += 1
print(json.dumps(dict(calls, refused=refused, adapter=sys.modules['a11_b3_adam_transport'].__file__, argv_seen=sys.argv[1:])))
'''
def launcher(argv, cwd=SCI, env=env):
    p = subprocess.run([sys.executable, '-I', '-B', '-c', HARNESS, str(SITE), str(SCI), str(ENTRY), json.dumps(argv)], cwd=cwd, env=env, capture_output=True, text=True)
    return p.returncode, (json.loads(p.stdout.strip().splitlines()[-1]) if p.returncode == 0 and p.stdout.strip() else None), p.stderr.strip().splitlines()[-1:] or ['']
allok = True
for a in 'LPR':
    code, out, err = launcher(['train', 'qwen', '--arm', a, '--private', 'p', '--assets', 'a'])
    allok &= code == 0 and out['full_sft'] == ['p', 'qwen', a, '29'] and out['inner'][1:] == ['training', [sys.executable, str(ENTRY), '--worker', '/p012/training/a11_b3_qwen_l_s29/config.yaml'], 0, 'GPU-1', 'expandable_segments:True'] \
        and out['refused'] == 3 and out['adapter'] == str(TR / 'operations/p012/a11_b3_adam_transport.py') and out['argv_seen'][-2:] == ['--training-seed', '29']
check('run as on the host (both checkouts clean, declared commits set): the entry passes its guards, loads the hash-checked adapter from its own directory, selects seed 29 and hands the trainer command to its worker with the allocator option; other phases, devices or commands are refused', allok)
cases = {'explicit seed 17': (['train', 'qwen', '--arm', 'L', '--training-seed', '17', '--private', 'p', '--assets', 'a'], SCI, env, 'This entry selects training seed 29'),
         'explicit seed in one token': (['train', 'qwen', '--arm', 'L', '--training-seed=29', '--private', 'p', '--assets', 'a'], SCI, env, 'This entry selects training seed 29'),
         'another student': (['train', 'llama3', '--arm', 'L', '--private', 'p', '--assets', 'a'], SCI, env, 'Expected the Qwen B3 training entry'),
         'another phase': (['infer', 'qwen', '--arm', 'L', '--private', 'p', '--assets', 'a'], SCI, env, 'Expected the Qwen B3 training entry'),
         'S2 through this entry': (['train', 'qwen', '--arm', 'S2', '--private', 'p', '--assets', 'a'], SCI, env, 'SystemExit'),
         'previous science commit declared': (['train', 'qwen', '--arm', 'L', '--private', 'p', '--assets', 'a'], SCI, dict(env, P012_CODE_COMMIT=OLD_SCIENCE), 'Checkout and declared commit must agree'),
         'started from another checkout': (['train', 'qwen', '--arm', 'L', '--private', 'p', '--assets', 'a'], TR, env, 'Checkout and declared commit must agree'),
         'wrong transport commit declared': (['train', 'qwen', '--arm', 'L', '--private', 'p', '--assets', 'a'], SCI, dict(env, P012_ADAM_TRANSPORT_COMMIT='0e483b014484e6e1313f68e91f2c3cef46c35347'), 'Checkout and declared commit must agree')}
res = {}
for name, (argv, cwd, e, want) in cases.items():
    p = subprocess.run([sys.executable, '-I', '-B', '-c', HARNESS, str(SITE), str(SCI), str(ENTRY), json.dumps(argv)], cwd=cwd, env=e, capture_output=True, text=True)
    res[name] = p.returncode != 0 and (want in p.stderr or (want == 'SystemExit' and p.returncode == 2)) and 'full_sft' not in p.stdout
check('eight misuses of the entry stop before any training starts', all(res.values()), str([k for k, v in res.items() if not v]))
# worker path on a scratch host layout: a stand-in trainer runs under the real hook context
made = not Path('/p012').exists(); wres = {}
if made:
    try:
        WORKER = r'''
import sys, json, runpy, importlib.metadata as md
from pathlib import Path
site, entry, cfg, mode = sys.argv[1:5]
sys.path.insert(0, site); sys.path.insert(0, str(Path(entry).parent))
def fake_trainer():
    if mode == 'adamw':
        import torch
        w = torch.nn.Parameter(torch.ones(3)); opt = torch.optim.AdamW([w], lr=1e-5); (w.sum()).backward(); opt.step()
    return None
class EP:
    group, name = 'console_scripts', 'llamafactory-cli'
    def load(self): return fake_trainer
class Dist:
    entry_points = [EP()]
real = md.distribution
md.distribution = lambda name: Dist() if name == 'llamafactory' else real(name)   # only the trainer lookup is replaced
sys.argv = [entry, '--worker', cfg]
runpy.run_path(entry, run_name='__main__')
'''
        for mode, a in (('none', 'L'), ('adamw', 'P')):
            run, m29, cfg = seed29(a); run.mkdir(parents=True); (run / 'config.yaml').write_text(yaml.safe_dump(m29['effective_config'], sort_keys=False)); (run / 'MANIFEST.json').write_text(json.dumps(m29))
            p = subprocess.run([sys.executable, '-I', '-B', '-c', WORKER, str(SITE), str(ENTRY), str(run / 'config.yaml'), mode], cwd=SCI, env=dict(env, PYTORCH_CUDA_ALLOC_CONF='expandable_segments:True'), capture_output=True, text=True)
            rec = J(run / 'ADAM_STATE_TRANSPORT.json') if (run / 'ADAM_STATE_TRANSPORT.json').exists() else None
            wres[mode] = (p.returncode, (p.stderr.strip().splitlines() or [''])[-1], rec)
        p = subprocess.run([sys.executable, '-I', '-B', '-c', WORKER, str(SITE), str(ENTRY), str(Path('/p012/training/a11_b3_qwen_r_s29') / 'config.yaml'), 'none'], cwd=SCI, env=env, capture_output=True, text=True); wres['no allocator option'] = (p.returncode, (p.stderr.strip().splitlines() or [''])[-1], None)
    finally:
        shutil.rmtree('/p012', ignore_errors=True)
    n, a_ = wres['none'], wres['adamw']; base = dict(science_commit=SCIENCE, adapter_commit=ROUTER, adapter_sha256=ADAPTER_SHA, entry_sha256=ENTRY_SHA, training_seed=29, allocator='expandable_segments:True')
    check('worker with a trainer that makes no update: the run is reported incomplete and the receipt is still written with both hashes, the seed and the expected dose', n[0] != 0 and 'Incomplete B3 AdamW update count' in n[1] and n[2] is not None and all(n[2].get(k) == v for k, v in base.items()) and (n[2]['optimizer_steps'], n[2]['expected_steps']) == (0, 128), str(n[1]))
    check('worker with a trainer that takes one AdamW step on the CPU: the hook is active around the trainer and stops on the unexpected device', a_[0] != 0 and 'Unexpected moment device' in a_[1] and a_[2] is not None and (a_[2]['optimizer_steps'], a_[2]['expected_steps']) == (1, 1024), str(a_[1]))
    check('worker without the allocator option refuses to start', wres['no allocator option'][0] != 0 and ('PYTORCH_CUDA_ALLOC_CONF' in wres['no allocator option'][1] or 'allocator' in wres['no allocator option'][1]), wres['no allocator option'][1])
else:
    print('  (skipped the worker test: /p012 already exists here)')
check('the checkouts are still clean after these runs', not git(SCI, 'status', '--porcelain', '--untracked-files=all') and not git(TR, 'status', '--porcelain', '--untracked-files=all'))

print('\n[4] output lengths added to the audited seed-17 records')
tm = J(TOK / 'TOKEN_MANIFEST.json'); allrows = {}
for a in 'LPR':
    new = (TOK / f'{a}_choices.jsonl').read_bytes(); old = (PK / a / 'evaluation/CHOICES.jsonl').read_bytes(); res_ = J(PK / a / 'RESULTS.json')
    rows = [json.loads(l) for l in new.splitlines()]; stripped = b''.join((json.dumps({k: v for k, v in r.items() if k != 'output_tokens'}, separators=(',', ':')) + '\n').encode() for r in rows)
    e = tm[a]; capped = [r for r in rows if r['recognition_category'] == 'length_limit']
    check(f'{a}: removing the new field reproduces the audited file byte for byte; hashes in the manifest bind the audited archive and the private original', stripped == old and e['old_choices_sha256'] == H(old) == res_['choices_sha256'] and e['choices_sha256'] == H(new) and e['private_raw_sha256'] == res_['private_raw_sha256']
          and e['original_private_archive_sha256'] == res_['private_archive_sha256'] and all(type(r['output_tokens']) is int and 0 < r['output_tokens'] <= 4096 for r in rows))
    check(f'{a}: every answer at the length limit has exactly 4,096 tokens', all(r['output_tokens'] == 4096 for r in capped), 'finished answers with 4,096 tokens: %d' % sum(r['output_tokens'] == 4096 and r['recognition_category'] != 'length_limit' for r in rows))
    allrows[a] = rows
print('  arm | total tokens | mean | min | max || finished answers: median, 90th, 99th percentile, longest | finished with at least 3,000 tokens | 3,500')
for a, rows in allrows.items():
    t = [r['output_tokens'] for r in rows]; f = sorted(r['output_tokens'] for r in rows if r['recognition_category'] != 'length_limit'); q = lambda p: f[min(len(f) - 1, int(p * len(f)))]
    print('  %s | %d | %.2f | %d | %d || %d, %d, %d, %d | %d | %d' % (a, sum(t), sum(t) / len(t), min(t), max(t), q(.5), q(.9), q(.99), f[-1], sum(x >= 3000 for x in f), sum(x >= 3500 for x in f)))
print('  strict accuracy of finished answers by output length:')
bins = ((0, 600), (600, 900), (900, 1300), (1300, 2000), (2000, 3000), (3000, 4097))
for a, rows in allrows.items():
    cells = []
    for lo, hi in bins:
        g = [r for r in rows if r['recognition_category'] != 'length_limit' and lo <= r['output_tokens'] < hi]
        cells.append('%d-%d: %s (n=%d)' % (lo, hi - 1, ('%.0f%%' % (100 * sum(r['strict_prediction'] == r['gold'] for r in g) / len(g))) if g else '-', len(g)))
    print('     %s  %s' % (a, ' | '.join(cells)))
print('\nchecks passed: %d of %d' % (sum(ok_all), len(ok_all)))
