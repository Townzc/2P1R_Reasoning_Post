"""Quick independent recount of published Addendum 7 endpoints (numbers only; not the full structural audit).

Usage: python quick_a7.py SRC CACHE.json
  SRC is a checkout of the execution branch. Re-scores every GSM8K response with my own extraction, recounts the LogiQA
  choice files, and checks seeds, recipes, step counts, devices and first-step losses against the frozen protocol.
  MATH endpoints are recounted from labels here and re-scored separately with math-verify.
"""
import hashlib, json, math, re, sys, zipfile
from fractions import Fraction
from pathlib import Path

SRC = Path(sys.argv[1]); CACHE = Path(sys.argv[2])
REP = SRC / 'reports/p012_20261111'; RES = REP / 'amendment11_addendum7_results_v1'
J = lambda p: json.loads(Path(p).read_bytes()); H = lambda b: hashlib.sha256(b).hexdigest()
COMMITS = {'ffc0c32fc8fbe6e51270bd3164952d3b7ff54567', 'ac69f89b9192043998736c4c16b0ef2594337c6e', 'fedc82205a8dfcaa3679e8ac7dfd342e4d88125f'}
CARDS = {0: 'GPU-257157fd-d98b-ccdd-4db0-1ccaf0805cfb', 1: 'GPU-21c1fed8-942e-17f2-dbd3-98a2b8009f08'}
GSM = {(512, 1): '929ded68', (1024, 1): 'b25e4be8', (2048, 1): '7414d474', (4096, 1): '3be09142', (512, 8): 'b1aab92b', (1024, 4): '64d6e6ef', (2048, 2): '87463ef6',
       (512, 4): '990754e7', (4096, 2): '76e0eab7', (4096, 4): 'dbe2b845'}
MATH = {(512, 1): '591cdb97', (4096, 1): '06767f89', (512, 8): 'f28e7560'}
REF = {('llama_instruct', 'gsm8k', 4096, 1, 17): 0.4926, ('llama_instruct', 'gsm8k', 2048, 1, 17): 0.6648, ('qwen_instruct', 'math', 512, 1, 17): 0.5463, ('qwen_instruct', 'math', 4096, 1, 17): 0.5636}
REF_B4 = {('L', 17): 1.1939, ('R', 17): 1.1939, ('P', 17): 1.2560, ('S4', 17): 1.4396, ('L', 29): 1.4308, ('R', 29): 1.4308, ('P', 29): 1.3951}
LR = {'3em07': 3e-7, '1em06': 1e-6, '3em06': 3e-6, '1em05': 1e-5, '3em05': 3e-5}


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


def numeric(name, row):
    m = re.fullmatch(r'(h5|f1|t2|m1)_(llama_instruct|llama_base|qwen_instruct)_(gsm8k|math)_p(\d+)_k(\d+)_e(\d+)(?:_lr(\w+?))?_s(\d+)', name)
    grp, model, task, P, K, E, lr, seed = m[1], m[2], m[3], int(m[4]), int(m[5]), int(m[6]), LR.get(m[7], 1e-5), int(m[8])
    out = {'kind': 'numeric', 'block': grp, 'model': model, 'task': task, 'P': P, 'K': K, 'E': E, 'lr': lr, 'seed': seed, 'issues': []}
    bad = out['issues'].append
    if row['status'] != 'accepted' or row['science_commit'] not in COMMITS or row['block'] != grp: bad('index status, commit or block')
    if seed != (29 if grp == 'h5' else 17): bad('seed outside protocol')
    nq = 1319 if task == 'gsm8k' else 5000
    gp = RES / row['evidence']['greedy']['archive']; gb = gp.read_bytes()
    if H(gb) != row['evidence']['greedy']['sha256']: bad('greedy archive hash')
    z = zipfile.ZipFile(gp)
    tm = json.loads(z.read('training/MANIFEST.json')); cfg = tm['config']; st = json.loads(z.read('training/checkpoint/trainer_state.json'))
    steps = P * K * E // 8; losses = [(x['step'], x['loss']) for x in st['log_history'] if 'loss' in x]
    want_sha = (GSM if task == 'gsm8k' else MATH)[P, K]
    if (cfg['learning_rate'], cfg['seed'], cfg['data_seed'], cfg['num_train_epochs']) != (lr, seed, seed, E): bad('recipe lr/seed/epochs')
    if (cfg['per_device_train_batch_size'], cfg['gradient_accumulation_steps'], cfg['lr_scheduler_type'], cfg['finetuning_type']) != (8, 1, 'cosine', 'full'): bad('recipe fixed fields')
    if not tm['dataset']['sha256'].startswith(want_sha) or H(z.read('training/inputs/examples.jsonl')) != tm['dataset']['sha256']: bad('training file')
    if tm['dose']['expected_updates'] != steps or st['global_step'] != steps or [s for s, _ in losses] != list(range(1, steps + 1)) or not all(math.isfinite(v) for _, v in losses): bad('step count or loss log')
    if tm['code_commit'] != row['science_commit'] or tm['run_id'] != row['training_run_id']: bad('training commit or run id')
    out['commit'] = row['science_commit'][:8]
    hw = json.loads(z.read('training/TIMING.json'))['hardware'].split(',')[0]
    if hw not in ((CARDS[0], CARDS[1]) if grp == 'm1' else (CARDS[0],)): bad('training card ' + hw)
    out['card'] = 0 if hw == CARDS[0] else 1
    tr_ = json.loads(z.read('evaluation/TRANSPORT.json'))
    if tr_['expected_gpu_uuid'] != hw or tr_['physical_index'] != out['card']: bad('evaluation ran on a different card from training')
    out['first_loss'] = losses[0][1]; out['last64_loss'] = sum(v for _, v in losses[-64:]) / min(64, len(losses)); out['steps'] = steps
    ref = REF.get((model, task, P, K, seed))
    if ref is not None:
        out['first_loss_ref'] = ref
        if abs(losses[0][1] - ref) > 0.0002 + 1e-12: bad('first-step loss %.4f vs reference %.4f' % (losses[0][1], ref))
    gm = json.loads(z.read('evaluation/generation/MANIFEST.json')); inp = [json.loads(l) for l in z.read('evaluation/inputs.jsonl').splitlines()]
    raw = [json.loads(l) for l in z.read('evaluation/generation/raw.jsonl').splitlines()]; lab = [json.loads(l) for l in z.read('scores/labels.jsonl').splitlines()]
    c = gm['config']
    if (c['temperature'], c['n'], c['max_tokens'], c['seed']) != (0.0, 1, 4096, 17) or gm['input_rows'] != nq or gm['code_commit'] != row['science_commit']: bad('greedy config')
    if c['training_run_id'] != row['training_run_id'] or c['checkpoint_manifest_sha256'] != row['checkpoint_manifest_sha256'] or H(z.read('training/CHECKPOINT_FILES.json')) != row['checkpoint_manifest_sha256']: bad('greedy checkpoint binding')
    ids = [r['id'] for r in inp]
    if len(ids) != nq or [r['id'] for r in raw] != ids or [r['id'] for r in lab] != ids or any(r['draw'] != 0 for r in raw): bad('greedy ids/order')
    out['input_sha'] = H(z.read('evaluation/inputs.jsonl'))[:12]
    gold = {r['id']: r['gold'] for r in inp}
    out['greedy_labels'] = sum(bool(l['correct']) for l in lab); out['greedy_capped'] = sum(bool(r['length_capped']) for r in raw)
    out['greedy_tokens'] = sum(len(r['token_ids']) for r in raw) / nq
    res = json.loads(z.read('RESULTS.json'))
    if abs(res['primary_accuracy'] - out['greedy_labels'] / nq) > 1e-12: bad('RESULTS accuracy differs from labels')
    if task == 'gsm8k':
        mine = [gsm_ok(r['text'], gold[r['id']]) for r in raw]; out['greedy_mine'] = sum(mine)
        out['greedy_disagree'] = [r['id'] for r, a, l in zip(raw, mine, lab) if a != bool(l['correct'])]
        out['greedy_disagree_paths'] = sorted({l['score_path'] for a, l in zip(mine, lab) if a != bool(l['correct'])})
    else:   # MATH: my extraction of the last box, then math-verify 0.8.0 (the version the published scorer pins)
        mine = mv_many([(last_box(r['text']), gold[r['id']]) for r in raw]); out['greedy_mine'] = sum(mine)
        out['greedy_disagree'] = [r['id'] for r, a, l in zip(raw, mine, lab) if a != bool(l['correct'])]
        out['greedy_disagree_paths'] = sorted({str(l.get('score_path')) + (' mine' if a else ' published') for a, l in zip(mine, lab) if a != bool(l['correct'])})
    out['greedy_pct'] = 100 * out['greedy_labels'] / nq
    if 'sampled' in row['evidence']:
        sp = RES / row['evidence']['sampled']['archive']
        if H(sp.read_bytes()) != row['evidence']['sampled']['sha256']: bad('sampled archive hash')
        z2 = zipfile.ZipFile(sp); gm2 = json.loads(z2.read('evaluation/generation/MANIFEST.json')); c2 = gm2['config']
        raw2 = [json.loads(l) for l in z2.read('evaluation/generation/raw.jsonl').splitlines()]; lab2 = [json.loads(l) for l in z2.read('scores/labels.jsonl').splitlines()]
        if (c2['temperature'], c2['n'], c2['top_p'], c2['max_tokens']) != (0.7, 8, 1.0, 4096) or gm2['code_commit'] != row['science_commit']: bad('sampled config')
        if {k: v for k, v in c2.items() if k not in ('temperature', 'n')} != {k: v for k, v in c.items() if k not in ('temperature', 'n')}: bad('sampled config differs from greedy beyond temperature and draws')
        if z2.read('evaluation/inputs.jsonl') != z.read('evaluation/inputs.jsonl'): bad('sampled inputs differ')
        pos = {q: i for i, q in enumerate(ids)}
        if len(raw2) != 8 * nq or any(r['sampling_seed'] != 20261203 + 8 * pos[r['id']] + r['draw'] or r['question_position'] != pos[r['id']] for r in raw2): bad('sampling seeds')
        # the archives store draw 0 for every question, then draw 1, and so on; labels follow the same order
        if [(r['id'], r['draw']) for r in raw2] != [(q, d) for d in range(8) for q in ids] or [(l['id'], l['draw']) for l in lab2] != [(r['id'], r['draw']) for r in raw2]: bad('sampled order')
        mine2 = [gsm_ok(r['text'], gold[r['id']]) for r in raw2] if task == 'gsm8k' else None
        if mine2 is not None: out['sampled_disagree_paths'] = sorted({l['score_path'] for a_, l in zip(mine2, lab2) if a_ != bool(l['correct'])})
        out['sampled_labels'] = sum(bool(l['correct']) for l in lab2); out['sampled_pct'] = 100 * out['sampled_labels'] / (8 * nq)
        if mine2 is not None: out['sampled_mine'] = sum(mine2); out['sampled_disagree'] = sum(a != bool(l['correct']) for a, l in zip(mine2, lab2))
        res2 = json.loads(z2.read('RESULTS.json'))
        if abs(res2['primary_accuracy'] - out['sampled_labels'] / (8 * nq)) > 1e-12: bad('sampled RESULTS differs from labels')
        out['sampled_capped'] = sum(bool(r['length_capped']) for r in raw2)
    elif grp in ('h5', 'f1'): bad('sampled evaluation missing')
    return out


def logiqa(name, row):
    m = re.fullmatch(r'b4_qwen_(l|p|r|s4)_lr(\w+)_s(\d+)', name); arm, lr, seed = m[1].upper(), LR[m[2]], int(m[3])
    out = {'kind': 'logiqa', 'arm': arm, 'lr': lr, 'seed': seed, 'issues': []}; bad = out['issues'].append
    cb = (RES / 'b4' / row['evidence']['choices']['archive']).read_bytes(); meta = J(RES / 'b4' / row['evidence']['metrics']['archive'])
    if H(cb) != row['evidence']['choices']['sha256'] or meta['choices_sha256'] != H(cb): bad('choices hash')
    if row['status'] != 'accepted' or row['science_commit'] != 'ac69f89b9192043998736c4c16b0ef2594337c6e' or meta['science_commit'] != row['science_commit']: bad('index status or commit')
    rows = [json.loads(l) for l in cb.splitlines()]
    if [r['id'] for r in rows] != ['logiqa/test/%05d' % i for i in range(1572)] or any(set(r) != {'id', 'draw', 'gold', 'strict_prediction', 'recognition_category', 'recognized_letter', 'output_tokens'} or r['draw'] != 0 for r in rows): bad('choice schema or order')
    # registered B3 rule: a response that reached the length limit is wrong even if a boxed letter appears in it
    ok_ = lambda r: r['recognition_category'] != 'length_limit' and r['strict_prediction'] == r['gold']
    strict = sum(ok_(r) for r in rows)
    tol = sum(ok_(r) or (r['recognition_category'] in ('explicit_letter', 'exact_option_text') and r['recognized_letter'] == r['gold']) for r in rows)
    capped = sum(r['recognition_category'] == 'length_limit' for r in rows)
    if any((r['recognition_category'] == 'length_limit') != (r['output_tokens'] == 4096) for r in rows): bad('length-limit rows and token counts disagree')
    s = meta['scores']
    if (strict, tol, capped) != (s['strict_correct'], s['tolerant_correct'], s['length_limit']): bad('recount %s vs published %s' % ((strict, tol, capped), (s['strict_correct'], s['tolerant_correct'], s['length_limit'])))
    if (meta['arm'], meta['learning_rate'], meta['training_seed']) != (arm, lr, seed) or meta['training_steps'] != (128 if arm == 'L' else 1024): bad('metadata identity or steps')
    if meta['gpu_uuid'] != CARDS[meta['physical_index']]: bad('card')
    srcs = J(REP / 'amendment11_addendum7_review_b_v1/LOGIQA_SOURCES.json')
    if meta['training_file_sha256'] != srcs[arm]['data_sha256'] or meta['evaluation_input_sha256'] != srcs[arm]['evaluation_sha256']: bad('training or test file')
    ref = REF_B4[arm, seed]; out.update(first_loss=meta['first_step_loss'], first_loss_ref=ref, last64_loss=meta['last_64_optimizer_steps_mean_loss'])
    if abs(meta['first_step_loss'] - ref) > 0.0002 + 1e-12: bad('first-step loss %.4f vs reference %.4f' % (meta['first_step_loss'], ref))
    out.update(strict=strict, tolerant=tol, capped=capped, strict_pct=100 * strict / 1572, card=meta['physical_index'], mean_tokens=s['mean_output_tokens'],
               train_min=meta['timing']['train']['wall_seconds'] / 60, eval_min=meta['timing']['greedy']['wall_seconds'] / 60)
    return out


cache = J(CACHE) if CACHE.exists() else {}
idx = J(RES / 'INDEX.json')['endpoints'] if (RES / 'INDEX.json').exists() else {}
idb = J(RES / 'b4/INDEX.json')['endpoints'] if (RES / 'b4/INDEX.json').exists() else {}
new = []
for name, row in idx.items():
    key = name + ':' + row['evidence']['greedy']['sha256'][:12] + ':' + row['evidence'].get('sampled', {}).get('sha256', '')[:12] + ':' + row['status']
    if cache.get(name, {}).get('key') != key:
        if row['status'] != 'accepted': cache[name] = {'key': key, 'kind': 'numeric', 'issues': ['status ' + row['status']]}
        else: cache[name] = dict(numeric(name, row), key=key)
        new.append(name)
for name, row in idb.items():
    key = name + ':' + row['evidence']['choices']['sha256'][:12] + ':' + row['status']
    if cache.get(name, {}).get('key') != key:
        if row['status'] != 'accepted': cache[name] = {'key': key, 'kind': 'logiqa', 'issues': ['status ' + row['status']]}
        else: cache[name] = dict(logiqa(name, row), key=key)
        new.append(name)
CACHE.write_text(json.dumps(cache, indent=1))

print('endpoints published: %d numeric, %d LogiQA; newly checked this run: %d' % (len(idx), len(idb), len(new)))
iss = {n: v['issues'] for n, v in cache.items() if v['issues']}
print('issues:', iss if iss else 'none')
fmt = lambda x: '%.0e' % x
num = [v for v in cache.values() if v['kind'] == 'numeric' and 'greedy_pct' in v]
dis = sum(len(v.get('greedy_disagree', [])) for v in num if v['task'] == 'gsm8k'); n_g = sum(1319 if v['task'] == 'gsm8k' else 0 for v in num); n_s = sum(8 * 1319 for v in num if 'sampled_mine' in v)
mm = [v for v in num if v['task'] == 'math']
if mm: print('MATH re-scored with my extraction and math-verify 0.8.0: %d greedy responses, %d differ %s' % (5000 * len(mm), sum(len(v['greedy_disagree']) for v in mm), sorted({p_ for v in mm for p_ in v['greedy_disagree_paths']})))
print('GSM8K re-scored with my extraction: %d greedy responses, %d differ; %d sampled responses, %d differ' % (n_g, dis, n_s, sum(v.get('sampled_disagree', 0) for v in num)))
print('  score paths of the differing responses (expected: only the math-verify fallback, i.e. an unevaluated expression inside the box):', sorted({p_ for v in num for p_ in v.get('greedy_disagree_paths', []) + v.get('sampled_disagree_paths', [])}))
for blk in ('f1', 'h5', 't2', 'm1'):
    rows = sorted((v for v in num if v['block'] == blk), key=lambda v: (v['model'], v['lr'], -v['P'] * 0, v['P'], v['K'], v['E']))
    if not rows: continue
    print('\n%s' % blk.upper())
    for v in rows:
        print('  %-14s (%4d,%d,%2d) lr %s s%d  greedy %5.2f%% (%d)%s  capped %d  first loss %.4f%s  final loss %.3f  card %s  commit %s' % (
            v['model'], v['P'], v['K'], v['E'], fmt(v['lr']), v['seed'], v['greedy_pct'], v['greedy_labels'],
            ('  sampled %5.2f%%' % v['sampled_pct']) if 'sampled_pct' in v else '', v['greedy_capped'], v['first_loss'],
            (' (ref %.4f)' % v['first_loss_ref']) if 'first_loss_ref' in v else '', v['last64_loss'], v.get('card', '?'), v.get('commit', '?')))
lq = sorted((v for v in cache.values() if v['kind'] == 'logiqa' and 'strict' in v), key=lambda v: (v['seed'], v['lr'], v['arm']))
if lq:
    print('\nB4 (LogiQA, strict)')
    for v in lq:
        print('  %-2s lr %s s%d  strict %5.2f%% (%d)  tolerant %d  at limit %d  first loss %.4f (ref %.4f)  final loss %.3f  card %d  train %.0f min, eval %.0f min' % (
            v['arm'], fmt(v['lr']), v['seed'], v['strict_pct'], v['strict'], v['tolerant'], v['capped'], v['first_loss'], v['first_loss_ref'], v['last64_loss'], v['card'], v['train_min'], v['eval_min']))
h5 = {}
for v in num:
    if v['block'] == 'h5': h5.setdefault((v['model'], v['P'], v['K'], v['E']), {})[v['lr']] = v['first_loss']
odd = {k: v for k, v in h5.items() if len(set(v.values())) > 1}
print('\nH5 first-step loss across rates of the same student and shape: %d groups with more than one rate, %d disagree %s' % (sum(len(v) > 1 for v in h5.values()), len(odd), odd if odd else ''))
