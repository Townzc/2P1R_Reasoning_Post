"""Independent recount of published Addendum 8 endpoints (per cell; the block analyses are in audit_a8_blocks.py).

Usage: python quick_a8.py SRC CACHE.json [REFS.json]
  SRC is a checkout of the execution branch. For every published cell this re-scores the responses with my own extraction
  (GSM8K) or my extraction plus math-verify 0.8.0 (MATH), recounts the LogiQA choice files, and checks the recipe, training
  file, step count, card, commit, first-step loss and the retirement receipt against the frozen protocol and the three
  verdict conditions. REFS.json holds first-step losses of earlier published runs keyed by "repo|file hash prefix|seed".
"""
import hashlib, json, math, re, subprocess, sys, zipfile
from collections import Counter
from fractions import Fraction
from pathlib import Path

SRC = Path(sys.argv[1]); CACHE = Path(sys.argv[2])
REFS = json.loads(Path(sys.argv[3]).read_text()) if len(sys.argv) > 3 else {}
REP = SRC / 'reports/p012_20261111'; RES = REP / 'amendment11_addendum8_results_v1'
J = lambda p: json.loads(Path(p).read_bytes()); H = lambda b: hashlib.sha256(b).hexdigest()
A, B, C = '39337ea243bcc2fdee166da827f05172081c2d49', '12deec33d9f83ca4728e2a2dca2770f439f60644', '4b02471d4dc3932a9f0bb33c7307e4d2bd5f72dc'
ALLOWED = {'m2': {A, B, C}, 'e2': {A, B, C}, 's5': {C}, 'logiqa': {B, C}}   # verdict conditions: later accepted commits leave the numeric path unchanged
PROTOCOL = '9a5e80486c38bc9c796adfd2612bea408f902f61'
CARDS = {0: 'GPU-257157fd-d98b-ccdd-4db0-1ccaf0805cfb', 1: 'GPU-21c1fed8-942e-17f2-dbd3-98a2b8009f08'}
REPO = {'llama_instruct': ('meta-llama/Llama-3.2-1B-Instruct', '9213176726f574b556790deb65791e0c5aa438b6'),
        'llama_base': ('meta-llama/Llama-3.2-1B', '4e20de36'),
        'qwen_instruct': ('Qwen/Qwen2.5-1.5B-Instruct', '989aa7980e4cf806f80c7fef2b1adb7bc71aa306'),
        'qwen_05b_instruct': ('Qwen/Qwen2.5-0.5B-Instruct', '7ae557604adf67be50417f59c2c2f167def9a775'),
        'qwen_3b_instruct': ('Qwen/Qwen2.5-3B-Instruct', 'aa8e72537993ba99e69dfaafa59ed015b17504d1')}
GSM = {(512, 1): '929ded68', (4096, 1): '3be09142', (512, 8): 'b1aab92b'}
MATH = {(512, 1): '591cdb97', (4096, 1): '06767f89', (512, 8): 'f28e7560'}
LR = {'3em07': 3e-7, '1em06': 1e-6, '3em06': 3e-6, '1em05': 1e-5, '3em05': 3e-5}
M2 = {(m, P, K, E, r) for m in ('llama_instruct', 'qwen_instruct') for (P, K, E) in ((512, 1, 2), (4096, 1, 2), (512, 8, 2), (512, 1, 16)) for r in (1e-6, 3e-6)}
E2 = {('llama_instruct', 'gsm8k', 3e-6), ('llama_base', 'gsm8k', 1e-5), ('qwen_instruct', 'gsm8k', 3e-6), ('llama_instruct', 'math', 3e-6), ('qwen_instruct', 'math', 3e-6)}
S5_RATES = {'qwen_05b_instruct': (1e-6, 3e-6, 1e-5, 3e-5), 'qwen_3b_instruct': (3e-7, 1e-6, 3e-6, 1e-5)}
S5_EXTRA = {'qwen_05b_instruct': 3e-5, 'qwen_3b_instruct': 3e-7}


def git(*a):
    return subprocess.run(['git', '-C', str(SRC), *a], capture_output=True, text=True)

def last_box(text):
    starts = [m.end() for m in re.finditer(r'\\boxed\s*\{', text)]
    if not starts: return None
    i, depth = starts[-1], 1
    while i < len(text):
        c = text[i]
        if c == '\\': i += 2; continue
        if c == '{': depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0: return text[starts[-1]:i].strip() or None
        i += 1
    return None

def frac(s, strip_percent=False):
    if s is None: return None
    s = s.strip().strip('$').strip()
    if strip_percent: s = re.sub(r'(?:\\%|%)\s*$', '', s).strip()
    if re.fullmatch(r'[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?', s): s = s.replace(',', '')
    m = re.fullmatch(r'\\d?frac\{([+-]?\d+)\}\{([+-]?\d+)\}', s)
    if m: s = m[1] + '/' + m[2]
    if not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:/[+-]?\d+)?', s): return None
    try: return Fraction(s)
    except (ValueError, ZeroDivisionError): return None

def gsm_ok(text, gold):
    a, g = last_box(text), frac(gold)
    if a is None or g is None: return False
    return frac(a) == g or frac(a, True) == g

def mv(pair):
    ans, gold = pair
    if ans is None: return False
    from math_verify import LatexExtractionConfig, parse, verify
    kw = dict(extraction_config=[LatexExtractionConfig()], fallback_mode='no_fallback')
    try:
        pg = parse('$' + gold + '$', **kw); pa = parse('$' + ans + '$', **kw)
        return bool(pg and pa and verify(pg, pa))
    except Exception:
        return False

def mv_many(pairs):
    from multiprocessing import Pool
    uniq = sorted({p for p in pairs if p[0] is not None})
    with Pool(2) as pool: verdict = dict(zip(uniq, pool.map(mv, uniq, chunksize=100)))
    return [verdict.get(p, False) for p in pairs]


def receipt(base, name, row, kinds, out, bad):
    """Receipt and retirement record: hashes, phase order on one card, and deletion only after the evidence was public."""
    cell = base / 'cells' / name
    vb = (base / row['receipt']['archive']).read_bytes(); v = json.loads(vb)
    if H(vb) != row['receipt']['sha256']: bad('receipt hash')
    if v['science_commit'] != row['science_commit'] or v['launch'] != row['launch'] or row['launch'] != row.get('clearance'): bad('receipt launch or clearance binding')
    L = row['launch']
    if L['verdict'] != 'accepted' or L['target_commit'] != row['science_commit'] or not L['audit_path'].startswith('audit/claude/2026121'): bad('launch verdict fields')
    ph = v['phase_records']; order = [p for p in ('check', 'train', 'greedy', 'sampled') if p in ph]
    if any(ph[p]['returncode'] != 0 or ph[p]['science'] != row['science_commit'] for p in order): bad('a phase failed or ran at another commit')
    if len({(ph[p]['device'], ph[p]['gpu_uuid']) for p in order}) != 1 or ph[order[0]]['gpu_uuid'] != CARDS.get(ph[order[0]]['device']): bad('phases on different cards')
    if any(ph[a]['completed_utc'] > ph[b]['started_utc'] for a, b in zip(order, order[1:])): bad('phase order')
    out['card'] = ph[order[0]]['device']; out['attempt'] = (v.get('attempt'), max(ph[p].get('eval_attempt', 1) for p in order))
    if row['physical_index'] != out['card'] or row['gpu_uuid'] != CARDS[out['card']]: bad('index card differs from receipt')
    out['started'] = v['started_utc'][:19]; out['completed'] = v['completed_utc'][:19]
    out['train_s'] = ph['train']['wall_seconds'] if 'train' in ph else 0.0
    out['eval_s'] = sum(ph[p]['wall_seconds'] for p in order if p in ('greedy', 'sampled'))
    rp = cell / 'RETIREMENT.json'
    if 'train' not in ph:
        out['retired'] = 'no weights'
        return v
    if not rp.exists():
        out['retired'] = 'not yet'
        return v
    r = J(rp); rc = r['release_commit']
    anc = git('merge-base', '--is-ancestor', rc, 'HEAD').returncode == 0
    blob = git('show', '%s:%s' % (rc, (base / row['receipt']['archive']).relative_to(SRC)))
    t = git('show', '-s', '--format=%cI', rc).stdout.strip()
    import datetime as dt
    tc = dt.datetime.fromisoformat(t).astimezone(dt.timezone.utc) if t else None
    ts = dt.datetime.fromisoformat(r['started_utc'])
    first_unlink = min((dt.datetime.fromisoformat(a['utc']) for a in r['actions'] if a['action'] == 'before_unlink'), default=None)
    if not anc or blob.returncode != 0 or H(blob.stdout.encode()) != row['receipt']['sha256']: bad('retirement release commit does not contain this receipt')
    if tc is None or first_unlink is None or first_unlink < tc or ts < tc: bad('weights deleted before the evidence commit')
    if not (r['commit_verified'] and r['git_tree_and_native_sha256_verified']) or r['checkpoint_manifest_sha256'] != row['checkpoint_manifest_sha256']: bad('retirement verification flags')
    if any(r['published_sha256'].get(k) != row['evidence'][k]['sha256'] for k in kinds) or r['published_sha256'].get('receipt') != row['receipt']['sha256']: bad('retirement published hashes')
    if [a['action'] for a in r['actions']] != ['before_unlink', 'removed'] * len(r['weights']): bad('retirement actions')
    out['retired'] = 'yes (%ds after release commit)' % (first_unlink - tc).total_seconds()
    return v


def numeric(name, row):
    m = re.fullmatch(r'(m2|e2|s5)_(llama_instruct|llama_base|qwen_instruct|qwen_05b_instruct|qwen_3b_instruct)_(gsm8k|math)_(?:base|p(\d+)_k(\d+)_e(\d+)(?:_lr(\w+?))?)_s(\d+)', name)
    grp, model, task, seed = m[1], m[2], m[3], int(m[8]); untuned = m[4] is None
    P, K, E = (0, 1, 2) if untuned else (int(m[4]), int(m[5]), int(m[6])); lr = None if untuned else LR.get(m[7], 1e-5)
    out = {'kind': 'numeric', 'block': grp, 'model': model, 'task': task, 'P': P, 'K': K, 'E': E, 'lr': lr, 'seed': seed, 'issues': []}
    bad = out['issues'].append
    if row['status'] != 'accepted' or row['science_commit'] not in ALLOWED[grp] or row['block'] != grp: bad('index status, commit or block (%s at %s)' % (row['block'], row['science_commit'][:8]))
    # scope: exactly the cells the protocol registers
    if grp == 'm2' and ((model, P, K, E, lr) not in M2 or task != 'math' or seed != 29): bad('outside the M2 registry')
    if grp == 'e2' and ((model, task, lr) not in E2 or (P, K) != (512, 1) or E not in (4, 8) or seed != 17): bad('outside the E2 registry')
    if grp == 's5' and (model not in S5_RATES or task != 'gsm8k' or seed != 17 or (not untuned and ((P, K, E) not in ((512, 1, 2), (4096, 1, 2), (512, 8, 2), (512, 1, 16)) or lr not in S5_RATES[model]
                        or (lr == S5_EXTRA[model] and (P, K, E) not in ((4096, 1, 2), (512, 1, 16)))))): bad('outside the S5 registry')
    nq = 1319 if task == 'gsm8k' else 5000
    gp = RES / row['evidence']['greedy']['archive']; gb = gp.read_bytes()
    if H(gb) != row['evidence']['greedy']['sha256']: bad('greedy archive hash')
    z = zipfile.ZipFile(gp); names = set(z.namelist())
    kinds = [k for k in ('greedy', 'sampled') if k in row['evidence']]
    v = receipt(RES, name, row, kinds, out, bad)
    out['commit'] = row['science_commit'][:8]
    repo, rev = REPO[model]
    if untuned:
        if any(n.startswith('training/') for n in names) or row.get('training_run_id'): bad('untuned cell carries a training record')
        hw = CARDS[out['card']]
    else:
        tm = json.loads(z.read('training/MANIFEST.json')); cfg = tm['config']; st = json.loads(z.read('training/checkpoint/trainer_state.json'))
        steps = P * K * E // 8; losses = [(x['step'], x['loss']) for x in st['log_history'] if 'loss' in x]
        want_sha = (GSM if task == 'gsm8k' else MATH)[P, K]
        if (cfg['learning_rate'], cfg['seed'], cfg['data_seed'], cfg['num_train_epochs']) != (lr, seed, seed, E): bad('recipe lr/seed/epochs')
        if (cfg['per_device_train_batch_size'], cfg['gradient_accumulation_steps'], cfg['lr_scheduler_type'], cfg['finetuning_type']) != (8, 1, 'cosine', 'full'): bad('recipe fixed fields')
        if cfg['model_name_or_path'] != repo or not str(cfg.get('model_revision', '')).startswith(rev): bad('student or revision %s@%s' % (cfg['model_name_or_path'], cfg.get('model_revision')))
        if not tm['dataset']['sha256'].startswith(want_sha) or H(z.read('training/inputs/examples.jsonl')) != tm['dataset']['sha256']: bad('training file')
        if tm['dose']['expected_updates'] != steps or st['global_step'] != steps or [s for s, _ in losses] != list(range(1, steps + 1)) or not all(math.isfinite(x) for _, x in losses): bad('step count or loss log')
        if tm['code_commit'] != row['science_commit'] or tm['run_id'] != row['training_run_id']: bad('training commit or run id')
        if H(z.read('training/MANIFEST.json')) != row['training_manifest_sha256']: bad('training manifest hash')
        tt = json.loads(z.read('training/TIMING.json')); hw = tt['hardware'].split(',')[0]
        if hw != CARDS[out['card']] or tt['device_index'] != out['card'] or not tt['success']: bad('training card ' + hw)
        out['train_peak_mib'] = tt['peak_gpu_memory_MiB_sampled']
        out['first_loss'] = losses[0][1]; out['last64_loss'] = sum(x for _, x in losses[-64:]) / min(64, len(losses)); out['steps'] = steps
        if v['phase_records']['train']['first_loss'] != losses[0][1] or v['phase_records']['train']['training_steps'] != steps or v['phase_records']['train']['seed'] != seed: bad('receipt training fields differ from the trainer log')
        out['data'] = tm['dataset']['sha256'][:8]
        ref = REFS.get('%s|%s|%d' % (repo, tm['dataset']['sha256'][:8], seed))
        if ref:
            out['first_loss_ref'] = ref[0]
            if len(ref) != 1 or abs(losses[0][1] - ref[0]) > 0.0002 + 1e-12: bad('first-step loss %.4f vs earlier published %s' % (losses[0][1], ref))
        elif grp == 'e2': bad('no earlier first-step loss found for an E2 cell')
    tr_ = json.loads(z.read('evaluation/TRANSPORT.json'))
    if tr_['expected_gpu_uuid'] != hw or tr_['physical_index'] != out['card']: bad('evaluation ran on a different card from training')
    gm = json.loads(z.read('evaluation/generation/MANIFEST.json')); inp = [json.loads(l) for l in z.read('evaluation/inputs.jsonl').splitlines()]
    raw = [json.loads(l) for l in z.read('evaluation/generation/raw.jsonl').splitlines()]; lab = [json.loads(l) for l in z.read('scores/labels.jsonl').splitlines()]
    c = gm['config']
    if (c['temperature'], c['n'], c['max_tokens'], c['seed']) != (0.0, 1, 4096, 17) or gm['input_rows'] != nq or gm['code_commit'] != row['science_commit']: bad('greedy config')
    if untuned:
        if c.get('model') != repo or not str(c.get('revision', '')).startswith(rev): bad('untuned student or revision %s@%s' % (c.get('model'), c.get('revision')))
    elif c['training_run_id'] != row['training_run_id'] or c['checkpoint_manifest_sha256'] != row['checkpoint_manifest_sha256'] or H(z.read('training/CHECKPOINT_FILES.json')) != row['checkpoint_manifest_sha256']: bad('greedy checkpoint binding')
    ids = [r['id'] for r in inp]
    if len(ids) != nq or [r['id'] for r in raw] != ids or [r['id'] for r in lab] != ids or any(r['draw'] != 0 for r in raw): bad('greedy ids/order')
    out['input_sha'] = H(z.read('evaluation/inputs.jsonl'))[:12]
    gold = {r['id']: r['gold'] for r in inp}
    out['greedy_labels'] = sum(bool(l['correct']) for l in lab); out['greedy_capped'] = sum(bool(r['length_capped']) for r in raw)
    out['greedy_tokens'] = sum(len(r['token_ids']) for r in raw) / nq
    res = json.loads(z.read('RESULTS.json'))
    if abs(res['primary_accuracy'] - out['greedy_labels'] / nq) > 1e-12: bad('RESULTS accuracy differs from labels')
    out['greedy_eval_s'] = res.get('evaluation_wall_seconds_including_scoring')
    if task == 'gsm8k':
        mine = [gsm_ok(r['text'], gold[r['id']]) for r in raw]; out['greedy_mine'] = sum(mine)
        out['greedy_disagree'] = [r['id'] for r, a, l in zip(raw, mine, lab) if a != bool(l['correct'])]
        out['greedy_disagree_paths'] = sorted({l['score_path'] for a, l in zip(mine, lab) if a != bool(l['correct'])})
    else:
        mine = mv_many([(last_box(r['text']), gold[r['id']]) for r in raw]); out['greedy_mine'] = sum(mine)
        out['greedy_disagree'] = [r['id'] for r, a, l in zip(raw, mine, lab) if a != bool(l['correct'])]
        out['greedy_disagree_paths'] = sorted({str(l.get('score_path')) + (' mine' if a else ' published') for a, l in zip(mine, lab) if a != bool(l['correct'])})
    out['greedy_pct'] = 100 * out['greedy_labels'] / nq
    out['correct_ids_sha'] = H(json.dumps([bool(l['correct']) for l in lab]).encode())[:12]
    if 'sampled' in row['evidence']:
        sp = RES / row['evidence']['sampled']['archive']
        if H(sp.read_bytes()) != row['evidence']['sampled']['sha256']: bad('sampled archive hash')
        z2 = zipfile.ZipFile(sp); gm2 = json.loads(z2.read('evaluation/generation/MANIFEST.json')); c2 = gm2['config']
        raw2 = [json.loads(l) for l in z2.read('evaluation/generation/raw.jsonl').splitlines()]; lab2 = [json.loads(l) for l in z2.read('scores/labels.jsonl').splitlines()]
        if (c2['temperature'], c2['n'], c2['top_p'], c2['max_tokens']) != (0.7, 8, 1.0, 4096) or gm2['code_commit'] != row['science_commit']: bad('sampled config')
        if {k: x for k, x in c2.items() if k not in ('temperature', 'n')} != {k: x for k, x in c.items() if k not in ('temperature', 'n')}: bad('sampled config differs from greedy beyond temperature and draws')
        if z2.read('evaluation/inputs.jsonl') != z.read('evaluation/inputs.jsonl'): bad('sampled inputs differ')
        tr2 = json.loads(z2.read('evaluation/TRANSPORT.json'))
        if tr2['expected_gpu_uuid'] != hw or tr2['physical_index'] != out['card']: bad('sampling ran on a different card')
        pos = {q: i for i, q in enumerate(ids)}
        if len(raw2) != 8 * nq or any(r['sampling_seed'] != 20261203 + 8 * pos[r['id']] + r['draw'] or r['question_position'] != pos[r['id']] for r in raw2): bad('sampling seeds')
        if [(r['id'], r['draw']) for r in raw2] != [(q, d) for d in range(8) for q in ids] or [(l['id'], l['draw']) for l in lab2] != [(r['id'], r['draw']) for r in raw2]: bad('sampled order')
        mine2 = [gsm_ok(r['text'], gold[r['id']]) for r in raw2]
        out['sampled_disagree_paths'] = sorted({l['score_path'] for a_, l in zip(mine2, lab2) if a_ != bool(l['correct'])})
        out['sampled_labels'] = sum(bool(l['correct']) for l in lab2); out['sampled_pct'] = 100 * out['sampled_labels'] / (8 * nq)
        out['sampled_mine'] = sum(mine2); out['sampled_disagree'] = sum(a != bool(l['correct']) for a, l in zip(mine2, lab2))
        res2 = json.loads(z2.read('RESULTS.json'))
        if abs(res2['primary_accuracy'] - out['sampled_labels'] / (8 * nq)) > 1e-12: bad('sampled RESULTS differs from labels')
        out['sampled_capped'] = sum(bool(r['length_capped']) for r in raw2)
        out['sampled_eval_s'] = res2.get('evaluation_wall_seconds_including_scoring')
    elif grp == 's5' and not untuned: bad('sampled evaluation missing')
    return out


def logiqa(name, row):
    m = re.fullmatch(r'(l2_llama3|e2_qwen)_logiqa_(l|p|r|e4|e8)_lr(\w+)_s(\d+)', name); fam, arm, lr, seed = m[1], m[2].upper(), LR[m[3]], int(m[4])
    out = {'kind': 'logiqa', 'family': fam, 'arm': arm, 'lr': lr, 'seed': seed, 'block': row['block'], 'issues': []}; bad = out['issues'].append
    base = RES / 'logiqa'
    cb = (base / row['evidence']['choices']['archive']).read_bytes(); mb = (base / row['evidence']['metrics']['archive']).read_bytes(); meta = json.loads(mb)
    if H(cb) != row['evidence']['choices']['sha256'] or meta['choices_sha256'] != H(cb) or H(mb) != row['evidence']['metrics']['sha256']: bad('choices or metrics hash')
    if row['status'] != 'accepted' or row['science_commit'] not in ALLOWED['logiqa'] or meta['science_commit'] != row['science_commit']: bad('index status or commit')
    want_block = 'e2_logiqa' if fam == 'e2_qwen' else 'l2_4' if seed == 29 else 'l2_1' if (lr == 1e-5 and arm in ('L', 'P')) else 'l2_3' if lr == 3e-5 else 'l2_2'
    if row['block'] != want_block: bad('block %s, expected %s' % (row['block'], want_block))
    if fam == 'e2_qwen' and (arm not in ('E4', 'E8') or lr != 1e-5 or seed != 17): bad('outside the E2 registry')
    if fam == 'l2_llama3' and (arm not in ('L', 'P', 'R') or lr not in (3e-6, 1e-5, 3e-5) or seed not in (17, 29)): bad('outside the L2 registry')
    v = receipt(base, name, row, ['choices', 'metrics'], out, bad)
    rows = [json.loads(l) for l in cb.splitlines()]
    if [r['id'] for r in rows] != ['logiqa/test/%05d' % i for i in range(1572)] or any(set(r) != {'id', 'draw', 'gold', 'strict_prediction', 'recognition_category', 'recognized_letter', 'output_tokens'} or r['draw'] != 0 for r in rows): bad('choice schema or order')
    ok_ = lambda r: r['recognition_category'] != 'length_limit' and r['strict_prediction'] == r['gold']
    strict = sum(ok_(r) for r in rows)
    tol = sum(ok_(r) or (r['recognition_category'] in ('explicit_letter', 'exact_option_text') and r['recognized_letter'] == r['gold']) for r in rows)
    capped = sum(r['recognition_category'] == 'length_limit' for r in rows)
    if any((r['recognition_category'] == 'length_limit') != (r['output_tokens'] == 4096) for r in rows): bad('length-limit rows and token counts disagree')
    s = meta['scores']
    if (strict, tol, capped) != (s['strict_correct'], s['tolerant_correct'], s['length_limit']): bad('recount %s vs published %s' % ((strict, tol, capped), (s['strict_correct'], s['tolerant_correct'], s['length_limit'])))
    steps = {'L': 128, 'P': 1024, 'R': 1024, 'E4': 256, 'E8': 512}[arm]
    if (meta['arm'], meta['learning_rate'], meta['training_seed']) != (arm, lr, seed) or meta['training_steps'] != steps: bad('metadata identity or steps (%s)' % meta['training_steps'])
    if meta['gpu_uuid'] != CARDS[meta['physical_index']] or meta['physical_index'] != out['card']: bad('card')
    repo, rev = REPO['qwen_instruct' if fam == 'e2_qwen' else 'llama_instruct']
    if meta['model'] != repo or meta['revision'] != rev: bad('student or revision')
    if meta['adam_sha256'] != '0f4a912c33a0e2c503d708e2e32e3a23a6aa7c383a963020636f62cbb02960d5' or meta['generation_transport_sha256'] != '9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc': bad('optimizer adapter or transport hash')
    srcs = J(REP / 'amendment11_addendum7_review_b_v1/LOGIQA_SOURCES.json'); src = srcs['L' if arm in ('L', 'R', 'E4', 'E8') else arm]
    if meta['training_file_sha256'] != src['data_sha256'] or meta['evaluation_input_sha256'] != src['evaluation_sha256']: bad('training or test file')
    out['data'] = meta['training_file_sha256'][:8]
    ref = REFS.get('%s|%s|%d' % (repo, meta['training_file_sha256'][:8], seed))
    out.update(first_loss=meta['first_step_loss'], last64_loss=meta['last_64_optimizer_steps_mean_loss'])
    if ref:
        out['first_loss_ref'] = ref[0]
        if abs(meta['first_step_loss'] - ref[0]) > 0.0002 + 1e-12: bad('first-step loss %.4f vs earlier published %s' % (meta['first_step_loss'], ref))
    elif fam == 'e2_qwen': bad('no earlier first-step loss found for the Qwen ladder cell')
    # the four continuation conditions, recomputed from the public choice file (they are read on the P cell at 1e-5, seed 17)
    fin = [r for r in rows if r['recognition_category'] != 'length_limit']; valid = [r for r in fin if r['recognition_category'] == 'valid_box']
    top = Counter(r['strict_prediction'] for r in valid).most_common(1)
    out['gate'] = {'finished_pct': 100 * len(fin) / 1572, 'valid_among_finished_pct': 100 * len(valid) / max(1, len(fin)), 'strict_pct': 100 * strict / 1572,
                   'top_letter': top[0][0] if top else None, 'top_letter_pct': 100 * top[0][1] / max(1, len(valid))}
    g = out['gate']; g['pass'] = g['finished_pct'] >= 80 and g['valid_among_finished_pct'] >= 95 and g['strict_pct'] >= 30 and g['top_letter_pct'] <= 45
    if (len(fin), len(valid)) != (s['finished'], s['finished_valid_box']): bad('finished/valid recount %s vs published %s' % ((len(fin), len(valid)), (s['finished'], s['finished_valid_box'])))
    out.update(strict=strict, tolerant=tol, capped=capped, strict_pct=100 * strict / 1572, mean_tokens=s['mean_output_tokens'],
               train_min=meta['timing']['train']['wall_seconds'] / 60, eval_min=meta['timing']['greedy']['wall_seconds'] / 60, commit=row['science_commit'][:8],
               train_peak_mib=meta['timing']['train']['peak_gpu_memory_MiB_sampled'], letters=dict(Counter(r['strict_prediction'] for r in valid)))
    return out


cache = J(CACHE) if CACHE.exists() else {}
top = J(RES / 'INDEX.json') if (RES / 'INDEX.json').exists() else {'endpoints': {}}
low = J(RES / 'logiqa/INDEX.json') if (RES / 'logiqa/INDEX.json').exists() else {'endpoints': {}}
idx, idb = top['endpoints'], low['endpoints']
head_issues = [n for n, d in (('numeric', top), ('logiqa', low)) if d['endpoints'] and d.get('protocol') != PROTOCOL]
new = []
for name, row in idx.items():
    key = name + ':' + row['evidence']['greedy']['sha256'][:12] + ':' + row['evidence'].get('sampled', {}).get('sha256', '')[:12] + ':' + row['status'] + ':' + str((RES / 'cells' / name / 'RETIREMENT.json').exists())
    if cache.get(name, {}).get('key') != key:
        if row['status'] != 'accepted': cache[name] = {'key': key, 'kind': 'numeric', 'issues': ['status ' + row['status']]}
        else: cache[name] = dict(numeric(name, row), key=key)
        new.append(name)
for name, row in idb.items():
    key = name + ':' + row['evidence']['choices']['sha256'][:12] + ':' + row['status'] + ':' + str((RES / 'logiqa/cells' / name / 'RETIREMENT.json').exists())
    if cache.get(name, {}).get('key') != key:
        if row['status'] != 'accepted': cache[name] = {'key': key, 'kind': 'logiqa', 'issues': ['status ' + row['status']]}
        else: cache[name] = dict(logiqa(name, row), key=key)
        new.append(name)
for gone in [n for n in cache if n not in idx and n not in idb]: cache[gone]['issues'] = cache[gone]['issues'] + ['no longer in the index']
CACHE.write_text(json.dumps(cache, indent=1))

fmt = lambda x: 'untuned' if x is None else '%.0e' % x
num = [v for v in cache.values() if v['kind'] == 'numeric' and 'greedy_pct' in v]
lq = sorted((v for v in cache.values() if v['kind'] == 'logiqa' and 'strict' in v), key=lambda v: (v['family'], v['seed'], v['lr'], v['arm']))
cross = []
# conditions across cells: one commit per student's M2 block; first-step loss equal across rates of the same student, file and seed
for mdl in ('llama_instruct', 'qwen_instruct'):
    cs = {v['commit'] for v in num if v['block'] == 'm2' and v['model'] == mdl}
    if len(cs) > 1: cross.append('M2 %s ran at more than one commit: %s' % (mdl, sorted(cs)))
groups = {}
for v in num:
    if 'first_loss' in v: groups.setdefault((v['model'], v['task'], v['data'], v['seed']), {})[(v['block'], v['P'], v['K'], v['E'], v['lr'])] = v['first_loss']
for v in lq: groups.setdefault((v['family'], 'logiqa', v['data'], v['seed']), {})[(v['block'], v['arm'], v['lr'])] = v['first_loss']
for k, g in groups.items():
    if len(set(g.values())) > 1: cross.append('first-step loss differs within %s: %s' % (k, g))

print('endpoints published: %d numeric, %d LogiQA; newly checked this run: %d' % (len(idx), len(idb), len(new)))
iss = {n: v['issues'] for n, v in cache.items() if v['issues']}
print('issues:', iss if iss else 'none', '| index protocol:', head_issues if head_issues else 'ok', '| across cells:', cross if cross else 'none')
print('first-step loss groups (same student, file, seed): %d with more than one cell, all equal within each group: %s' % (sum(len(g) > 1 for g in groups.values()), not any('first-step' in c for c in cross)))
mm = [v for v in num if v['task'] == 'math']; gg = [v for v in num if v['task'] == 'gsm8k']
if mm: print('MATH re-scored with my extraction and math-verify 0.8.0: %d greedy responses, %d differ %s' % (5000 * len(mm), sum(len(v['greedy_disagree']) for v in mm), sorted({p_ for v in mm for p_ in v['greedy_disagree_paths']})))
if gg: print('GSM8K re-scored with my extraction: %d greedy responses, %d differ; %d sampled responses, %d differ; paths %s' % (
    1319 * len(gg), sum(len(v['greedy_disagree']) for v in gg), sum(8 * 1319 for v in gg if 'sampled_mine' in v), sum(v.get('sampled_disagree', 0) for v in gg),
    sorted({p_ for v in gg for p_ in v.get('greedy_disagree_paths', []) + v.get('sampled_disagree_paths', [])})))
for blk in ('m2', 'e2', 's5'):
    rows = sorted((v for v in num if v['block'] == blk), key=lambda v: (v['task'], v['model'], v['lr'] or 0, v['P'], v['K'], v['E']))
    if not rows: continue
    print('\n%s' % blk.upper())
    for v in rows:
        print('  %-17s %-5s (%4d,%d,%2d) lr %-7s s%d  greedy %5.2f%% (%d)%s  capped %d%s  card %s  commit %s  train %4.0fs eval %4.0fs  %s-%s  retired: %s' % (
            v['model'], v['task'], v['P'], v['K'], v['E'], fmt(v['lr']), v['seed'], v['greedy_pct'], v['greedy_labels'],
            ('  sampled %5.2f%%' % v['sampled_pct']) if 'sampled_pct' in v else '', v['greedy_capped'],
            ('  first loss %.4f%s  final %.3f  peak %d MiB' % (v['first_loss'], (' (ref %.4f)' % v['first_loss_ref']) if 'first_loss_ref' in v else '', v['last64_loss'], v['train_peak_mib'])) if 'first_loss' in v else '',
            v['card'], v['commit'], v['train_s'], v['eval_s'], v['started'][11:16], v['completed'][11:16], v['retired']))
if lq:
    print('\nLogiQA (strict)')
    for v in lq:
        g = v['gate']
        print('  %-9s %-2s lr %s s%d [%s]  strict %5.2f%% (%d)  tolerant %d  at limit %d  first loss %.4f%s  final %.3f  card %d  commit %s  train %.0f min eval %.0f min  %s-%s  retired: %s' % (
            v['family'], v['arm'], fmt(v['lr']), v['seed'], v['block'], v['strict_pct'], v['strict'], v['tolerant'], v['capped'], v['first_loss'],
            (' (ref %.4f)' % v['first_loss_ref']) if 'first_loss_ref' in v else '', v['last64_loss'], v['card'], v['commit'], v['train_min'], v['eval_min'], v['started'][11:16], v['completed'][11:16], v['retired']))
        print('      continuation conditions on this cell: finished %.2f%% (>=80), valid box among finished %.2f%% (>=95), strict %.2f%% (>=30), most frequent letter %s %.2f%% (<=45) -> %s   letters %s' % (
            g['finished_pct'], g['valid_among_finished_pct'], g['strict_pct'], g['top_letter'], g['top_letter_pct'], 'all four hold' if g['pass'] else 'NOT all hold', v['letters']))
