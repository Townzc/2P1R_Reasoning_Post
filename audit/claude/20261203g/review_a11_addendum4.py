"""Independent CPU pre-review of the Addendum 4 execution paths at a given commit.

Usage: python review_a11_addendum4.py SRC [OLD_ARMS.json]
  OLD_ARMS.json is the list of arm names printed by the grid launcher at the previously accepted science head.
  SRC is an export of the reviewed commit holding experiments/, tests/test_p012_a11_addendum4.py and, under
  reports/p012_20261111/, the review package, amendment11_grid_review_v1/, c1/, the main-grid evidence archives of the
  settings involved and the thirteen greedy archives named by V1_CHECKPOINTS.json.
Nothing here uses a GPU or loads a model. Checks are written from the specification in Addendum 4, not from the tests.
"""
import collections, hashlib, json, os, subprocess, sys, tempfile, zipfile
from pathlib import Path

OLD = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
RESULT = Path('REVIEW_ADDENDUM4_CPU.json').resolve()  # written in the directory the script is started from
SRC = Path(sys.argv[1]).resolve(); REP = SRC / 'reports/p012_20261111'; REV = REP / 'amendment11_addendum4_review_v1'
H = lambda b: hashlib.sha256(b).hexdigest()
J = lambda p: json.loads(Path(p).read_bytes())
out = {'data': {}, 'v1': {}, 'code': {}}
ok_all = []
def check(tag, cond, extra=''):
    ok_all.append(bool(cond)); print('  [%s] %s %s' % ('ok' if cond else 'FAIL', tag, extra)); return bool(cond)
def member(archive, name):
    with zipfile.ZipFile(REP / archive) as z: return z.read(name)

# ---------------------------------------------------------------- 1. P1 prefixes
print('\n[1] P1 training prefixes')
data = J(REV / 'DATA.json'); main = J(REP / 'amendment11_grid_review_v1/MAIN_DATA.json')['tasks']
SETTINGS = {'gsm8k': ['llama_base'], 'math': ['qwen_instruct', 'llama_instruct']}
for task, models in SETTINGS.items():
    src = [member(f'tier1_{m}_{task}_s17_v1/L_evidence.zip', 'training/inputs/examples.jsonl') for m in models]
    check(f'{task}: main-grid L training file is the same for {models}', len({H(s) for s in src}) == 1)
    s = src[0]; spec = data['prefixes'][task]
    check(f'{task}: source hash equals the L archive file and the registered p512_k1 file', H(s) == spec['source']['sha256'] == main[task]['p512_k1.jsonl']['sha256'], H(s)[:12])
    for m in models:
        man = json.loads(member(f'tier1_{m}_{task}_s17_v1/L_evidence.zip', 'training/MANIFEST.json'))
        check(f'{task}/{m}: the L archive manifest binds this file', man['dataset']['sha256'] == H(s))
    lines = s.split(b'\n'); assert lines[-1] == b''; lines = [l + b'\n' for l in lines[:-1]]
    rows = [json.loads(l) for l in lines]
    check(f'{task}: 512 rows, 512 distinct problems', len(rows) == 512 and len({r['parent_id'] for r in rows}) == 512)
    prev = b''
    for n in (16, 32, 64, 128, 256):
        f = (REV / 'prefixes' / task / f'p{n}_k1.jsonl').read_bytes(); want = b''.join(lines[:n]); e = spec['files'][f'p{n}_k1.jsonl']
        good = f == want and (e['rows'], e['bytes'], e['sha256']) == (n, len(f), H(f)) and f.startswith(prev); prev = f
        check(f'{task}: p{n} equals the first {n} rows byte for byte, index entry matches, nested', good)
    fam = {'qwen_instruct': 'qwen', 'llama_instruct': 'llama3', 'llama_base': 'llama3'}
    keys = sorted(rows[0]); print('      row keys:', keys)
    for m in models:
        tok = [r['training_tokens'][fam[m]] for r in rows]
        print('      %s/%s training tokens per row: full 512 mean %.0f max %d | ' % (task, m, sum(tok) / 512, max(tok)) +
              ', '.join('first %d mean %.0f max %d' % (n, sum(tok[:n]) / n, max(tok[:n])) for n in (16, 32, 64, 128, 256)))
        check(f'{task}/{m}: no row above the 4,096-token limit', max(tok) <= 4096)
    # is the frozen order related to anything visible in the rows? (a sorted file would make small prefixes unrepresentative)
    ids = [r['parent_id'] for r in rows]; tok = [r['training_tokens'][fam[models[0]]] for r in rows]
    def rank_corr(x):
        import statistics as st
        rx = {v: i for i, v in enumerate(sorted(range(len(x)), key=lambda i: x[i]))}; a = [rx[i] for i in range(len(x))]; b = list(range(len(x)))
        return st.correlation(a, b)
    print('      rank correlation of file position with: training tokens %+.3f; parent id (string order) %+.3f' % (rank_corr(tok), rank_corr(ids)))
    meta = [k for k in ('subject', 'type', 'level', 'category') if k in rows[0]]
    for k in meta:
        full = collections.Counter(r[k] for r in rows)
        print('      %s: full 512 %s' % (k, dict(sorted(full.items(), key=lambda kv: str(kv[0])))))
        for n in (16, 32, 64, 128, 256):
            print('          first %3d %s' % (n, dict(sorted(collections.Counter(r[k] for r in rows[:n]).items(), key=lambda kv: str(kv[0])))))
    out['data'][task] = dict(source=H(s), keys=keys)

# ---------------------------------------------------------------- 2. H2 data
print('\n[2] H2 training data (Llama-3.2-1B-Instruct x GSM8K)')
T = 'tier1_llama_instruct_gsm8k_s17_v1/'
ex = {c: member(T + f'{c}_evidence.zip', 'training/inputs/examples.jsonl') for c in ('L', 'P', 'K8', 'R')}
k8 = data['h2_k8']
check('K8: DATA.json binds the file inside the original K8 archive', (k8['sha256'], k8['bytes'], k8['rows']) == (H(ex['K8']), len(ex['K8']), 4096) and k8['archive_sha256'] == H((REP / T / 'K8_evidence.zip').read_bytes()))
check('L and R: registered p512_k1 file equals the original L and R archive files', main['gsm8k']['p512_k1.jsonl']['sha256'] == H(ex['L']) == H(ex['R']))
check('P: registered p4096_k1 file equals the original P archive file', main['gsm8k']['p4096_k1.jsonl']['sha256'] == H(ex['P']))
rk = [json.loads(l) for l in ex['K8'].splitlines()]; rl = [json.loads(l) for l in ex['L'].splitlines()]
per = collections.defaultdict(list)
for r in rk: per[r['parent_id']].append(r['solution'])
check('K8: 512 problems x 8 distinct solutions, same 512 problems as L', len(per) == 512 and all(len(v) == 8 == len(set(v)) for v in per.values()) and set(per) == {r['parent_id'] for r in rl})
check('K8 and L rows carry llama3 token counts within 4,096', all('llama3' in r['training_tokens'] and r['training_tokens']['llama3'] <= 4096 for r in rk + rl))
for c in ('L', 'P', 'K8', 'R'):
    man = json.loads(member(T + f'{c}_evidence.zip', 'training/MANIFEST.json')); cfg = man.get('effective_config', man['config'])
    print('      original %-2s: cell %s, dose %s, lr %s, seed %s, epochs %s' % (c, man['cell'], man['dose']['expected_updates'], cfg['learning_rate'], cfg['seed'], cfg['num_train_epochs']))

# ---------------------------------------------------------------- 3. V1 bindings
print('\n[3] V1 checkpoint bindings')
v1 = J(REV / 'V1_CHECKPOINTS.json')
want = {'b0_l': 'amendment11_b0_results_v1/gsm8k_L_evidence.zip', 'b0_p': 'amendment11_b0_results_v1/gsm8k_P_evidence.zip'}
for d in (20261203, 20261204, 20261205):
    want[f's1_{d}'] = f'amendment11_s1_s17_v1/a11_s1_qwen_instruct_gsm8k_p512_k1_e2_draw{d}_s17_v{2 if d == 20261205 else 1}_greedy_v1.zip'
for s in (17, 29):
    for n in (512, 4096, 16384): want[f'd_g1_{n}_s{s}'] = f'amendment11_d_g1_s{s}_v1/a11_d_g1_llama_base_gsm8k_p{n}_k1_e2_s{s}_v1_greedy_v1.zip'
for n in (512, 65536): want[f'd_m1_{n}'] = f'amendment11_d_m1_s17_v1/a11_d_m1_qwen_instruct_math_p{n}_k1_e2_s17_v1_greedy_v1.zip'
check('the thirteen endpoints are those listed in Addendum 4 section 3', {k: v['archive'] for k, v in v1.items()} == want)
tmpl = {f: H((SRC / f'experiments/p012/templates/{f}.jinja').read_bytes()) for f in ('qwen', 'llama3')}
total = 0; seeds_ok = True
for key, e in v1.items():
    a = e['archive']; z = zipfile.ZipFile(REP / a); g = json.loads(z.read('evaluation/generation/MANIFEST.json')); cfg = g['config']
    tm = z.read('training/MANIFEST.json'); tman = json.loads(tm); cv = g['checkpoint_verification']; res = json.loads(z.read('RESULTS.json'))
    labels = [json.loads(l) for l in z.read('scores/labels.jsonl').splitlines()]
    good = (e['archive_sha256'] == H((REP / a).read_bytes()) and e['greedy_config'] == cfg and e['training_run_id'] == tman['run_id'] == cfg['training_run_id']
            and e['checkpoint_manifest_sha256'] == cfg['checkpoint_manifest_sha256'] == H(z.read('training/CHECKPOINT_FILES.json'))
            and all(e['members_sha256'][n] == H(z.read(n)) for n in e['members_sha256']) and e['questions'] == g['input_rows'] == len(labels)
            and e['draws'] == (8 if cfg['task'] == 'gsm8k' else 4) and e['template_sha256'] == g['chat_template_sha256'] == tmpl[cfg['template_family']])
    # what the worker will compare on the host: the retained run's own manifest hash and base revision, as recorded when the greedy run loaded it
    host = cv['training_manifest_sha256'] == H(tm) and cv['checkpoint_manifest_sha256'] == e['checkpoint_manifest_sha256'] and cv['initialization_revision'] == cfg['revision'] and cfg['model'] == f"/p012/training/{e['training_run_id']}/checkpoint"
    greedy = (cfg['protocol'], cfg['temperature'], cfg['n'], cfg['top_p'], cfg['top_k'], cfg['max_tokens'], cfg['max_model_len'], cfg['seed'], cfg['dtype']) == ('omi2', 0.0, 1, 1.0, -1, 4096, 8192, 17, 'bfloat16') and cfg['batch_size'] >= e['questions'] and not cfg['stop_strings']
    n = e['questions'] * e['draws']; total += n
    s = {20261203 + i * e['draws'] + j for i in range(e['questions']) for j in range(e['draws'])}; seeds_ok &= len(s) == n and min(s) == 20261203 and max(s) == 20261203 + n - 1
    check('%-14s binding %s | host-side manifest hash recorded at greedy time matches the public copy %s | greedy protocol %s | greedy accuracy %.2f' % (
        key, good, host, greedy, 100 * sum(bool(l['correct']) for l in labels) / len(labels)), good and host and greedy)
    out['v1'][key] = dict(run=e['training_run_id'], greedy_correct=sum(bool(l['correct']) for l in labels), questions=e['questions'], draws=e['draws'])
check('sampled responses in total: %d (11 x 1,319 x 8 + 2 x 5,000 x 4 = 156,072)' % total, total == 156072)
check('seed rule gives one distinct seed per question and draw within every endpoint', seeds_ok)

# ---------------------------------------------------------------- 4. code paths on CPU
print('\n[4] code paths (CPU)')
env = dict(os.environ, P012_CODE_COMMIT='0' * 40, PYTHONPATH=str(SRC))
r = subprocess.run([sys.executable, '-m', 'unittest', 'tests.test_p012_a11_addendum4', '-v'], cwd=SRC, env=env, capture_output=True, text=True)
tail = r.stderr.strip().splitlines()[-4:]; print('      repository tests:', ' | '.join(tail)); check('the four repository tests pass here', r.returncode == 0)
sys.path.insert(0, str(SRC)); os.chdir(SRC); os.environ['P012_CODE_COMMIT'] = '0' * 40
from experiments.p012 import a11_grid as grid, a11_v1 as V, a11_addendum4_data as add4
from experiments.p012.training_config import training_config, grid_dose
arms = grid.arms(); p1 = [a for a in arms.values() if a.group == 'p1']; h2 = [a for a in arms.values() if a.group == 'h2']
check('P1 arms: 3 settings x (untrained + 16, 32, 64, 128, 256)', sorted((a.model, a.task, a.p, a.k, a.e, a.lr) for a in p1) == sorted((m, t, p, 1, 2, 1e-5) for m, t in (('qwen_instruct', 'math'), ('llama_instruct', 'math'), ('llama_base', 'gsm8k')) for p in (0, 16, 32, 64, 128, 256)))
check('H2 arms: L and K8 at three rates, P and R at 1e-5, all Llama Instruct x GSM8K', sorted((a.model, a.task, a.p, a.k, a.e, a.lr) for a in h2) ==
      sorted([('llama_instruct', 'gsm8k', 512, k, 2, lr) for k in (1, 8) for lr in (3e-6, 1e-5, 3e-5)] + [('llama_instruct', 'gsm8k', 4096, 1, 2, 1e-5), ('llama_instruct', 'gsm8k', 512, 1, 16, 1e-5)]))
old = json.load(open(OLD)) if OLD else None  # arm names listed by the previously accepted grid launcher
if old is not None:
    added = sorted(set(arms) - set(old))
    check('no earlier arm was renamed or removed (%d before, %d now); the %d additions are exactly the P1 and H2 arms' % (len(old), len(arms), len(added)), not set(old) - set(arms) and added == sorted(a.name for a in p1 + h2))
ref = training_config('m', 'r', 'llama3', 'd', 'i', 'o', 17, 'L'); same = True; doses = {}
for a in p1 + h2:
    if not a.p: continue
    cell = grid.SHAPES[a.p, a.k, a.e]; c = training_config('m', 'r', 'llama3', 'd', 'i', 'o', 17, cell); d = grid_dose(cell); doses[a.name] = d['expected_updates']
    diff = {k for k in c if c[k] != ref[k]}
    same &= diff <= {'num_train_epochs', 'max_samples'} and d['expected_updates'] == a.p * a.k * a.e // 8 and (d['parents'], d['paths_per_parent'], d['epochs']) == (a.p, a.k, a.e)
check('training recipe of every new cell equals the main-grid L recipe except epochs (R only); doses = P x K x E / 8', same, str(sorted(set(doses.values()))))
print('      recipe: batch %s, lr %s (overridden per arm), schedule %s, warmup %s/%s, full fine-tuning %s, cutoff %s, save %s' % (ref['per_device_train_batch_size'], ref['learning_rate'], ref['lr_scheduler_type'], ref['warmup_ratio'], ref['warmup_steps'], ref['finetuning_type'], ref['cutoff_len'], ref['save_strategy']))
# data routing of each trained arm, using a private directory rebuilt from the original archives
with tempfile.TemporaryDirectory() as t:
    priv = Path(t); (priv / 'a11_grid_data/gsm8k').mkdir(parents=True); (priv / 'c6_frozen_v1/gsm8k').mkdir(parents=True)
    (priv / 'a11_grid_data/gsm8k/p512_k1.jsonl').write_bytes(ex['L']); (priv / 'a11_grid_data/gsm8k/p4096_k1.jsonl').write_bytes(ex['P']); (priv / 'c6_frozen_v1/gsm8k/K8.jsonl').write_bytes(ex['K8'])
    route = True
    for a in p1 + h2:
        if not a.p: continue
        path, spec = grid.dataspec(a, priv, None); b = path.read_bytes()
        expect = (REV / 'prefixes' / a.task / f'p{a.p}_k1.jsonl').read_bytes() if a.group == 'p1' else ex['K8'] if a.k == 8 else ex['P'] if a.p == 4096 else ex['L']
        route &= b == expect and spec['rows'] == a.p * a.k and spec['sha256'] == H(b)
    check('every trained P1 and H2 arm reads exactly the intended bytes', route)
# untrained and trained greedy requests equal the main-grid reference requests
eq = True
for a in p1 + h2:
    cfg, raw = grid.eval_request(grid.replace(a, p=0), None, grid.REPORT)
    refz = J(REP / 'amendment11_grid_review_v1/EVALUATION_SOURCES.json')[a.model + '_' + a.task]
    g = json.loads(member(refz['path'], 'evaluation/generation/MANIFEST.json'))
    skip = {'model', 'training_run_id', 'checkpoint_manifest_sha256', 'chat_template_file'}
    eq &= H(raw) == g['input_sha256'] and {k: v for k, v in cfg.items() if k not in skip} == {k: v for k, v in g['config'].items() if k not in skip} and H(Path(cfg['chat_template_file']).read_bytes()) == g['chat_template_sha256'] and cfg['model'] == grid.MODEL_IDS[a.model]
check('greedy request of every P1 and H2 arm equals the main-grid request of its setting (inputs, template, limits)', eq)
# V1 configuration: differs from the greedy configuration only in temperature and draws
vc = True
for key, e in v1.items():
    raw = member(e['archive'], 'evaluation/inputs.jsonl'); c = V.sampled_config(e, raw)
    vc &= {k for k in c if c[k] != e['greedy_config'][k]} - {'chat_template_file'} == {'temperature', 'n'} and (c['temperature'], c['top_p'], c['n'], c['max_tokens']) == (0.7, 1.0, e['draws'], 4096)
check('sampled configuration differs from greedy only in temperature (0.7) and draws; top-p 1.0 and the 4,096-token limit are kept', vc)
check('seed function matches the frozen rule', all(V.sample_seed(i, d, j) == 20261203 + i * d + j for d in (4, 8) for i in (0, 1, 1318, 4999) for j in range(d)))
# end-to-end on CPU: fabricate a sampled run from real greedy outputs and pass it through the worker's writer, the original scorer and the per-question step
from types import SimpleNamespace
from experiments.p012.evaluation import EvalConfig, sha256_file
from experiments.p012.scoring import score_generation
e = v1['d_g1_512_s17']; z = zipfile.ZipFile(REP / e['archive']); raw_in = z.read('evaluation/inputs.jsonl'); greedy_rows = [json.loads(l) for l in z.read('evaluation/generation/raw.jsonl').splitlines()]
gman = json.loads(z.read('evaluation/generation/MANIFEST.json')); rows = [json.loads(l) for l in raw_in.split(b'\n') if l]; byid = {r['id']: r for r in greedy_rows}
class Engine:  # draw j returns the real greedy text for even j and an answerless text for odd j, so every question must score exactly half of its greedy verdict
    def generate(self, prompts, params, use_tqdm):
        res = []
        for p, q, row in zip(prompts, params, rows, strict=True):
            g = byid[row['id']]; j = (q.seed - 20261203) % 8
            res.append(SimpleNamespace(prompt_token_ids=p['prompt_token_ids'], outputs=[SimpleNamespace(index=0, token_ids=g['token_ids'], text=g['text'] if j % 2 == 0 else 'no answer', finish_reason=g['finish_reason'], stop_reason=g['stop_reason'])]))
        return res
with tempfile.TemporaryDirectory() as t:
    work = Path(t); inp = work / 'inputs.jsonl'; inp.write_bytes(raw_in); gen = work / 'generation'; gen.mkdir()
    cfg = EvalConfig(**V.sampled_config(e, raw_in)); prompts = [{'prompt_token_ids': byid[r['id']]['prompt_token_ids']} for r in rows]
    term = {'stop_token_ids': gman['stop_token_ids']}
    (gen / 'MANIFEST.json').write_text(json.dumps({'config': V.asdict(cfg), 'input_sha256': sha256_file(inp), 'input_rows': len(rows)}))
    V.generate_draws(cfg, rows, prompts, Engine(), SimpleNamespace, term, gen)
    (gen / 'GENERATION_COMPLETE.json').write_text(json.dumps({'requests': len(rows), 'draws': len(rows) * cfg.n, 'raw_sha256': sha256_file(gen / 'raw.jsonl')}))
    sc = score_generation(inp, gen, work / 'scores'); recs = [json.loads(l) for l in (gen / 'raw.jsonl').open()]
    per = V.question_scores([r['id'] for r in rows], map(json.loads, (work / 'scores/labels.jsonl').open()), cfg.n)
    acc = sum(r['p'] for r in per) / len(rows); greedy_ok = {l['id']: bool(l['correct']) for l in map(json.loads, z.read('scores/labels.jsonl').splitlines())}
    good = (len(recs) == 1319 * 8 and sc['responses'] == 1319 * 8 and sc['draws_per_question'] == 8 and acc == sc['accuracy'] and all(r['p'] == (0.5 if greedy_ok[r['id']] else 0.0) for r in per)
            and [r['id'] for r in per] == [r['id'] for r in rows] and all(r['sampling_seed'] == 20261203 + r['question_position'] * 8 + r['draw'] and rows[r['question_position']]['id'] == r['id'] for r in recs)
            and all(r['length_capped'] == byid[r['id']]['length_capped'] and r['stopped_on_terminator'] == byid[r['id']]['stopped_on_terminator'] for r in recs))
    check('end to end on CPU (1,319 questions x 8 draws through the worker writer, the original scorer and the per-question step): counts, seeds, order, stop flags and per-question fractions are right; mean of fractions equals the scorer accuracy exactly', good, 'accuracy %.4f = half of greedy %.4f' % (acc, sum(greedy_ok.values()) / 1319))
out['passed'] = all(ok_all); out['checks'] = len(ok_all); out['failed'] = ok_all.count(False)
print('\nchecks passed: %d of %d' % (sum(ok_all), len(ok_all)))
json.dump(out, open(RESULT, 'w'), indent=1)
