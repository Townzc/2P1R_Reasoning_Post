"""Independent audit of the 17 amendment-11 endpoints in the minimum delivery (B0, B1, D-G1).

Usage: python audit_a11_min.py PACKETS_DIR [fast|math|all]
  PACKETS_DIR holds one unpacked evidence directory per endpoint (names as in the release;
  the four B0 packets prefixed "b0_"), five unpacked reference packets "ref_tier1_<setting>_s17_v1_<cell>",
  B1_MANIFEST.json, D1_FORECAST.json, and STATS.json of the D0 pools.
Re-scores every response from raw.jsonl with my own extraction; MATH equivalence uses the math-verify library.
Contrasts use the registered paired bootstrap (10,000 resamples, PCG64 seed 20261111, blocks of 128, numpy 2.5.4).
"""
import collections, hashlib, json, math, os, re, sys
from fractions import Fraction
import numpy as np

X = sys.argv[1].rstrip('/') + '/'
STAGE = sys.argv[2] if len(sys.argv) > 2 else 'all'
J = lambda p: json.load(open(p))
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
rows = lambda p: [json.loads(l) for l in open(p) if l.strip()]
TRANSPORT_SHA = '9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc'
LF_COMMIT = '1863f15a7c58'
SCI = {'b0': '0ed61b4d', 'a11': '5fd386d4'}


def last_box(text):
    """Content of the last \\boxed{...}; None if absent or unbalanced. Backslash-escaped braces do not count."""
    starts = [m.end() for m in re.finditer(r'\\boxed\s*\{', text)]
    if not starts:
        return None
    i, depth = starts[-1], 1
    while i < len(text):
        c = text[i]
        if c == '\\':
            i += 2
            continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return text[starts[-1]:i].strip() or None
        i += 1
    return None


def frac(s, strip_percent=False):
    if s is None:
        return None
    s = s.strip().strip('$').strip()
    if strip_percent:
        s = re.sub(r'(?:\\%|%)\s*$', '', s).strip()
    if re.fullmatch(r'[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?', s):
        s = s.replace(',', '')
    m = re.fullmatch(r'\\d?frac\{([+-]?\d+)\}\{([+-]?\d+)\}', s)
    if m:
        s = m[1] + '/' + m[2]
    if not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:/[+-]?\d+)?', s):
        return None
    try:
        return Fraction(s)
    except (ValueError, ZeroDivisionError):
        return None


def gsm_equal(answer, gold):
    g = frac(gold)
    if answer is None or g is None:
        return False, 'none'
    if frac(answer) == g:
        return True, 'numeric'
    if frac(answer, True) == g:
        return True, 'percent'
    return False, 'numeric' if frac(answer, True) is not None else 'non_numeric'


def boot(delta):
    rng = np.random.Generator(np.random.PCG64(20261111)); s = np.empty(10000)
    for a in range(0, 10000, 128):
        b = min(a + 128, 10000); idx = rng.integers(0, len(delta), size=(b - a, len(delta))); s[a:b] = delta[idx].mean(axis=1) * 100
    lo, hi = np.quantile(s, [.025, .975], method='linear')
    return float(delta.mean() * 100), float(lo), float(hi)


def contrast(a, b, ids):
    va = np.array([float(a[i]) for i in ids]); vb = np.array([float(b[i]) for i in ids])
    d, lo, hi = boot(va - vb)
    return dict(delta=round(d, 2), lo=round(lo, 2), hi=round(hi, 2), only_first=int(((va == 1) & (vb == 0)).sum()), only_second=int(((va == 0) & (vb == 1)).sum()))


def cosine_dev(hist, base, U):
    return max(abs(h['learning_rate'] - base * 0.5 * (1 + math.cos(math.pi * h['step'] / U))) for h in hist) / base


def structure(name, kind, P=None, K=1, E=2, family=None, task=None, data_sha=None, protocol='omi2', lr=1e-5):
    """Provenance and dose checks for one packet. Returns a dict of booleans and a few numbers."""
    d = X + name + '/'; out = {}
    trained = os.path.isdir(d + 'training')
    sci = SCI['b0' if kind == 'b0' else 'a11']
    tr = J(d + 'evaluation/TRANSPORT.json')
    out['transport_sha_accepted'] = tr['transport_sha256'] == TRANSPORT_SHA
    out['science_head'] = tr['scientific_git_head'][:8]
    out['science_head_expected'] = tr['scientific_git_head'].startswith(sci)
    gm = J(d + 'evaluation/generation/MANIFEST.json'); gc = J(d + 'evaluation/generation/GENERATION_COMPLETE.json'); cfg = gm['config']
    inp = rows(d + 'evaluation/inputs.jsonl'); raw_path = d + 'evaluation/generation/raw.jsonl'
    out['raw_sha_bound'] = sha(raw_path) == gc['raw_sha256']
    out['input_sha_bound'] = sha(d + 'evaluation/inputs.jsonl') == gm['input_sha256']
    out['labels_sha_bound'] = sha(d + 'scores/labels.jsonl') == J(d + 'scores/MANIFEST.json')['labels_sha256']
    out['eval_code_commit'] = gm['code_commit'].startswith(sci)
    want = dict(protocol=protocol, task=task, n=1, temperature=0.0, top_p=1.0, seed=17, dtype='bfloat16')
    want.update(dict(max_tokens=16384, max_model_len=32768) if protocol != 'omi2' else dict(max_tokens=4096, max_model_len=8192))
    out['eval_config_ok'] = all(cfg.get(k) == v for k, v in want.items())
    out['eval_versions'] = gm['versions']
    if trained:
        man = J(d + 'training/MANIFEST.json'); st = J(d + 'training/checkpoint/trainer_state.json'); U = P * K * E // 8
        hist = [h for h in st['log_history'] if 'loss' in h]
        out['updates'] = st['global_step']
        out['updates_ok'] = st['global_step'] == st['max_steps'] == U == man['dose']['expected_updates'] and [h['step'] for h in hist] == list(range(1, U + 1))
        out['dose_ok'] = (man['dose']['parents'], man['dose']['paths_per_parent'], man['dose']['epochs']) == (P, K, E)
        out['loss_finite'] = all(math.isfinite(h['loss']) for h in hist)
        out['cosine_max_rel_dev'] = float('%.1e' % cosine_dev(hist, lr, U))
        out['loss_first8'] = round(sum(h['loss'] for h in hist[:8]) / 8, 3)
        out['loss_last64'] = round(sum(h['loss'] for h in hist[-64:]) / len(hist[-64:]), 4)
        c = man['effective_config'] if 'effective_config' in man else man['config']
        recipe = dict(per_device_train_batch_size=8, gradient_accumulation_steps=1, learning_rate=lr, num_train_epochs=E, seed=17, data_seed=17,
                      cutoff_len=4096, val_size=0.0, lr_scheduler_type='cosine', finetuning_type='full', template=family, save_strategy='no', warmup_steps=0)
        out['recipe_ok'] = all(c.get(k) == v for k, v in recipe.items())
        out['recipe_diff'] = {k: c.get(k) for k, v in recipe.items() if c.get(k) != v}
        out['lf_commit_ok'] = str(man.get('llamafactory_commit', '')).startswith(LF_COMMIT)
        out['train_versions'] = {k: man['versions'][k] for k in ('torch', 'transformers', 'llamafactory') if k in man['versions']}
        out['launcher_sha'] = man.get('launcher_sha256', '')[:12]
        out['data_sha_ok'] = man['dataset']['sha256'] == data_sha
        ex = d + 'training/inputs/examples.jsonl'
        out['data_file_sha_ok'] = (sha(ex) == data_sha) if os.path.exists(ex) else 'shared'
        if not os.path.exists(ex):
            sd = J(d + 'training/inputs/SHARED_DATA.json'); out['shared_ref_ok'] = sd['sha256'] == data_sha and sd['rows'] == P * K
        out['status_ok'] = J(d + 'training/STATUS.json').get('success') is True
        out['ckpt_bound'] = cfg.get('checkpoint_manifest_sha256') == sha(d + 'training/CHECKPOINT_FILES.json') and cfg.get('training_run_id') == man['run_id']
        if kind != 'b0':
            b = J(d + 'training/A11_BINDING.json')
            out['binding_ok'] = b['git_head'].startswith(sci) and b['git_status_porcelain'] == '' and b['dataset_sha256'] == data_sha
    else:
        out['untrained_model'] = cfg['model']; out['no_training_run'] = 'training_run_id' not in cfg or cfg.get('training_run_id') is None
    raw = rows(raw_path)
    out['rows'] = len(raw)
    out['ids_match_inputs_in_order'] = [r['id'] for r in raw] == [r['id'] for r in inp] and all(r['draw'] == 0 for r in raw)
    out['length_capped'] = sum(r['finish_reason'] == 'length' for r in raw)
    out['cap_flag_consistent'] = all(bool(r['length_capped']) == (r['finish_reason'] == 'length') for r in raw)
    toks = [len(r['token_ids']) for r in raw]; out['mean_output_tokens'] = round(sum(toks) / len(toks), 1)
    return out, raw, inp


def rescore_gsm(name, raw, inp):
    gold = {r['id']: r['gold'] for r in inp}; lab = {l['id']: l for l in rows(X + name + '/scores/labels.jsonl')}
    mine, dis, nonnum = {}, [], []
    for r in raw:
        a = last_box(r['text']); ok, how = gsm_equal(a, gold[r['id']]); mine[r['id']] = ok
        if how == 'non_numeric':
            nonnum.append(r['id'])
        if ok != bool(lab[r['id']]['correct']):
            dis.append((r['id'], a, gold[r['id']], lab[r['id']]['score_path']))
    return mine, {r: bool(l['correct']) for r, l in lab.items()}, dis, len(nonnum)


def show(name, st):
    flags = {k: v for k, v in st.items() if isinstance(v, bool)}
    bad = [k for k, v in flags.items() if not v]
    extra = {k: st[k] for k in ('updates', 'loss_first8', 'loss_last64', 'cosine_max_rel_dev', 'length_capped', 'mean_output_tokens', 'science_head', 'launcher_sha', 'data_file_sha_ok') if k in st}
    print('  %-58s checks %d/%d%s  %s' % (name, len(flags) - len(bad), len(flags), '' if not bad else ' FAILED: ' + ','.join(bad), extra))
    if st.get('recipe_diff'):
        print('      recipe differences:', st['recipe_diff'])


def main_fast():
    print('numpy', np.__version__)
    report = {'packets': {}, 'contrasts': {}}
    stats = J(X + 'STATS.json')['tasks']; b1m = J(X + 'B1_MANIFEST.json')
    # ---------------- B0 and D-G1 (GSM8K) ----------------
    ref_gsm_inputs = sha(X + 'ref_tier1_qwen_instruct_gsm8k_s17_v1_L/evaluation/inputs.jsonl') if os.path.exists(X + 'ref_tier1_qwen_instruct_gsm8k_s17_v1_L/evaluation/inputs.jsonl') else None
    L = {}
    print('\n[B0] platform check, Qwen2.5-1.5B-Instruct, seed 17')
    for task in ('gsm8k', 'math'):
        for cell, P in (('L', 512), ('P', 4096)):
            name = f'b0_{task}_{cell}_evidence'; ref = f'ref_tier1_qwen_instruct_{task}_s17_v1_{cell}'
            refsha = sha(X + ref + '/training/inputs/examples.jsonl')
            st, raw, inp = structure(name, 'b0', P, 1, 2, 'qwen', task, refsha)
            rc = J(X + ref + '/training/MANIFEST.json'); mc = J(X + name + '/training/MANIFEST.json')
            keys = [k for k in rc['config'] if k not in ('dataset_dir', 'output_dir')]
            st['train_config_equals_original'] = all(rc['config'][k] == mc['config'].get(k) for k in keys)
            re_ = J(X + ref + '/evaluation/generation/MANIFEST.json')['config']; me = J(X + name + '/evaluation/generation/MANIFEST.json')['config']
            st['eval_config_equals_original'] = all(re_[k] == me.get(k) for k in re_ if k not in ('model', 'chat_template_file', 'training_run_id', 'checkpoint_manifest_sha256'))
            st['eval_inputs_equal_original'] = sha(X + name + '/evaluation/inputs.jsonl') == J(X + ref + '/evaluation/generation/MANIFEST.json')['input_sha256']
            show(name, st); report['packets'][name] = st
            if task == 'gsm8k':
                mine, theirs, dis, nn = rescore_gsm(name, raw, inp)
                reflab = {l['id']: bool(l['correct']) for l in rows(X + ref + '/scores/labels.jsonl')}
                ids = [r['id'] for r in inp]
                acc, racc = 100 * sum(mine.values()) / len(mine), 100 * sum(reflab.values()) / len(reflab)
                flips = sum(mine[i] != reflab[i] for i in ids)
                print('      re-score: mine %d  theirs %d  disagreements %d (non-numeric answers %d) | accuracy %.2f, original Modal %.2f, difference %+.2f, responses that changed correctness %d of %d' % (
                    sum(mine.values()), sum(theirs.values()), len(dis), nn, acc, racc, acc - racc, flips, len(ids)))
                if dis: print('      disagreements:', dis[:6])
                report['packets'][name].update(my_correct=sum(mine.values()), their_correct=sum(theirs.values()), disagreements=len(dis), accuracy=round(acc, 2), original=round(racc, 2), flips=flips)
    print('\n[D-G1] augmented ladder, Llama-3.2-1B base x GSM8K, seed 17')
    D = {}
    for P, K in ((512, 1), (4096, 1), (16384, 1), (8192, 2), (65536, 1)):
        name = f'a11_d_g1_llama_base_gsm8k_p{P}_k{K}_e2_s17_v1_greedy_v1'
        st, raw, inp = structure(name, 'd', P, K, 2, 'llama3', 'gsm8k', stats['gsm8k']['files'][f'p{P}_k{K}.jsonl']['sha256'])
        st['eval_inputs_equal_main_grid'] = sha(X + name + '/evaluation/inputs.jsonl') == J(X + 'ref_tier1_llama_base_gsm8k_s17_v1_P/evaluation/generation/MANIFEST.json')['input_sha256']
        show(name, st)
        mine, theirs, dis, nn = rescore_gsm(name, raw, inp); D[P, K] = mine
        res = J(X + name + '/RESULTS.json')
        print('      re-score: mine %d  theirs %d  reported %d  disagreements %d (non-numeric answers %d) | accuracy %.2f | among outputs that ended normally %.2f' % (
            sum(mine.values()), sum(theirs.values()), res['all']['correct'], len(dis), nn, 100 * sum(mine.values()) / len(mine),
            100 * sum(mine[r['id']] for r in raw if r['finish_reason'] != 'length') / max(1, sum(r['finish_reason'] != 'length' for r in raw))))
        if dis: print('      disagreements:', dis[:6])
        st.update(my_correct=sum(mine.values()), their_correct=sum(theirs.values()), disagreements=len(dis), accuracy=round(100 * sum(mine.values()) / len(mine), 2)); report['packets'][name] = st
    ids = sorted(D[512, 1])
    refP_raw = rows(X + 'ref_tier1_llama_base_gsm8k_s17_v1_P/evaluation/generation/raw.jsonl'); refP_inp = rows(X + 'ref_tier1_llama_base_gsm8k_s17_v1_P/evaluation/inputs.jsonl')
    refP, refP_theirs, refdis, _ = rescore_gsm('ref_tier1_llama_base_gsm8k_s17_v1_P', refP_raw, refP_inp)
    print('  reference main-grid P (seed 17): my re-score %d, disagreements with its labels %d, accuracy %.2f' % (sum(refP.values()), len(refdis), 100 * sum(refP.values()) / len(refP)))
    acc = {k: 100 * sum(v.values()) / len(v) for k, v in D.items()}
    b = (acc[4096, 1] - acc[512, 1]) / 3
    fc = J(X + 'D1_FORECAST.json')
    print('  D-1: b = %.3f pp per doubling | forecast 16,384: %.2f (frozen file %.2f), observed %.2f, error %+.2f | forecast 65,536: %.2f (frozen file %.2f), observed %.2f, error %+.2f' % (
        b, acc[4096, 1] + 2 * b, fc['linear_prediction_pct']['16384'], acc[16384, 1], acc[16384, 1] - acc[4096, 1] - 2 * b,
        acc[4096, 1] + 4 * b, fc['linear_prediction_pct']['65536'], acc[65536, 1], acc[65536, 1] - acc[4096, 1] - 4 * b))
    print('  D-1 baseline "no further gain" errors: %.2f and %.2f | forecast frozen at %s' % (acc[16384, 1] - acc[4096, 1], acc[65536, 1] - acc[4096, 1], fc['created_utc']))
    for p in (16384, 65536):
        t = J(X + f'a11_d_g1_llama_base_gsm8k_p{p}_k1_e2_s17_v1_greedy_v1/evaluation/TIMING.json')
        print('     evaluation timing record for %d:' % p, {k: t[k] for k in t if 'utc' in k.lower() or 'start' in k.lower() or 'end' in k.lower() or 'finish' in k.lower()})
    print('  per-doubling gain: 512->4096 %.2f | 4096->16384 %.2f | 16384->65536 %.2f' % ((acc[4096, 1] - acc[512, 1]) / 3, (acc[16384, 1] - acc[4096, 1]) / 2, (acc[65536, 1] - acc[16384, 1]) / 2))
    C = {'D-2 augmented 4096 - main-grid P': (D[4096, 1], refP), 'D-3 (8192,2) - (16384,1)': (D[8192, 2], D[16384, 1]),
         '4096 - 512': (D[4096, 1], D[512, 1]), '16384 - 4096': (D[16384, 1], D[4096, 1]), '65536 - 16384': (D[65536, 1], D[16384, 1]), '(8192,2) - 4096': (D[8192, 2], D[4096, 1])}
    for k, (a, bb) in C.items():
        c = contrast(a, bb, ids); report['contrasts'][k] = c
        print('  %-36s %+6.2f [%+6.2f, %+6.2f]  only-first %3d only-second %3d' % (k, c['delta'], c['lo'], c['hi'], c['only_first'], c['only_second']))
    json.dump(report, open(X + 'AUDIT_FAST.json', 'w'), indent=1, default=str)


# ---------------- MATH (B0 math, B1) ----------------
def mv(pair):
    ans, gold = pair
    if ans is None:
        return False
    from math_verify import LatexExtractionConfig, parse, verify
    kw = dict(extraction_config=[LatexExtractionConfig()], fallback_mode='no_fallback')
    try:
        pg = parse('$' + gold + '$', **kw); pa = parse('$' + ans + '$', **kw)
        return bool(pg and pa and verify(pg, pa))
    except Exception:
        return False


def main_math():
    from multiprocessing import Pool
    print('numpy', np.__version__)
    b1m = J(X + 'B1_MANIFEST.json'); report = {'packets': {}, 'contrasts': {}}
    b1sha = lambda n: b1m['files'][str(n)]['sha256']
    packets = []
    for cell, P in (('L', 512), ('P', 4096)):
        packets.append((f'b0_math_{cell}_evidence', 'b0', dict(P=P, K=1, E=2, family='qwen', task='math', data_sha=sha(X + f'ref_tier1_qwen_instruct_math_s17_v1_{cell}/training/inputs/examples.jsonl')), 'omi2'))
    for model, fam in (('qwen_instruct', 'qwen'), ('llama_instruct', 'llama3')):
        packets.append((f'a11_b1_{model}_math_base_s17_v1_greedy_v1', 'b1', dict(family=fam, task='math', protocol='li_release_math500'), 'li'))
        for P, E in ((512, 2), (4096, 2), (512, 16)):
            packets.append((f'a11_b1_{model}_math_p{P}_k1_e{E}_s17_v1_greedy_v1', 'b1', dict(P=P, K=1, E=E, family=fam, task='math', data_sha=b1sha(P), protocol='li_release_math500'), 'li'))
    refs = [('ref_tier1_qwen_instruct_math_s17_v1_L', 'omi2'), ('ref_tier1_qwen_instruct_math_s17_v1_P', 'omi2')]
    loaded = {}
    for name, kind, kw, proto in packets:
        st, raw, inp = structure(name, kind, **kw); loaded[name] = (st, raw, inp, proto)
    for name, proto in refs:
        loaded[name] = ({}, rows(X + name + '/evaluation/generation/raw.jsonl'), rows(X + name + '/evaluation/inputs.jsonl'), proto)
    pairs = set()
    for name, (st, raw, inp, proto) in loaded.items():
        gold = {r['id']: r['gold'] for r in inp}
        for r in raw:
            pairs.add((last_box(r['text']), gold[r['id']]))
    pairs = sorted(p for p in pairs if p[0] is not None)
    print('distinct (answer, gold) pairs to verify:', len(pairs))
    with Pool(2) as pool:
        verdict = dict(zip(pairs, pool.map(mv, pairs, chunksize=200)))
    OUT = {}
    for name, (st, raw, inp, proto) in loaded.items():
        gold = {r['id']: r['gold'] for r in inp}; lab = {l['id']: l for l in rows(X + name + '/scores/labels.jsonl')}
        key = 'correct_exact_or_math_verify' if proto == 'li' else 'correct'
        mine, dis = {}, []
        for r in raw:
            a = last_box(r['text']); g = gold[r['id']]
            ok = a is not None and (verdict[(a, g)] or (proto == 'li' and a.replace(' ', '') == g.replace(' ', '')))
            mine[r['id']] = bool(ok)
            if bool(ok) != bool(lab[r['id']][key]):
                dis.append((r['id'], a, g, lab[r['id']].get('answer'), lab[r['id']].get('correct'), lab[r['id']].get('math_verify_correct')))
        OUT[name] = (mine, {i: bool(l[key]) for i, l in lab.items()}, dis)
        sub = [r['id'] for r in inp if r.get('math500_id') is not None]
        acc = 100 * sum(mine.values()) / len(mine)
        line = '  %-56s mine %4d theirs %4d disagreements %3d | accuracy %.2f' % (name, sum(mine.values()), sum(OUT[name][1].values()), len(dis), acc)
        if sub: line += ' | MATH-500 subset %.1f (%d of %d)' % (100 * sum(mine[i] for i in sub) / len(sub), sum(mine[i] for i in sub), len(sub))
        if st:
            show(name, st)
            res = J(X + name + '/RESULTS.json')
            rep = res['full_primary']['correct'] if 'full_primary' in res else res['all']['correct']
            line += ' | reported %d' % rep
            line += ' | ended normally: %.2f' % (100 * sum(mine[r['id']] for r in raw if r['finish_reason'] != 'length') / max(1, sum(r['finish_reason'] != 'length' for r in raw)))
            st.update(my_correct=sum(mine.values()), their_correct=sum(OUT[name][1].values()), disagreements=len(dis), accuracy=round(acc, 2)); report['packets'][name] = st
        print(line)
        for d in dis[:8]: print('        ', d)
    ids = sorted(OUT['b0_math_L_evidence'][0])
    print('\n[B0 MATH] platform check')
    for cell in ('L', 'P'):
        new, old = OUT[f'b0_math_{cell}_evidence'][1], OUT[f'ref_tier1_qwen_instruct_math_s17_v1_{cell}'][1]
        a, b = 100 * sum(new.values()) / len(new), 100 * sum(old.values()) / len(old)
        print('  %s: A800 %.2f, original Modal %.2f, difference %+.2f, responses that changed correctness %d of %d' % (cell, a, b, a - b, sum(new[i] != old[i] for i in ids), len(ids)))
        report['packets'][f'b0_math_{cell}_evidence'].update(original=round(b, 2), flips=sum(new[i] != old[i] for i in ids))
    print('\n[B1] contrasts on 5,000 problems (labels: official primary metric, which my re-score reproduces up to the listed disagreements)')
    for model in ('qwen_instruct', 'llama_instruct'):
        g = lambda s: OUT[f'a11_b1_{model}_math_{s}_s17_v1_greedy_v1'][1]
        gm = lambda s: OUT[f'a11_b1_{model}_math_{s}_s17_v1_greedy_v1'][0]
        for label, hi, lo in (('P - L', 'p4096_k1_e2', 'p512_k1_e2'), ('R - L', 'p512_k1_e16', 'p512_k1_e2'), ('P - untrained', 'p4096_k1_e2', 'base'), ('L - untrained', 'p512_k1_e2', 'base')):
            c = contrast(g(hi), g(lo), ids); cm = contrast(gm(hi), gm(lo), ids); report['contrasts'][f'{model} {label}'] = dict(official_labels=c, my_labels=cm)
            print('  %-15s %-14s %+6.2f [%+6.2f, %+6.2f]   with my labels %+6.2f [%+6.2f, %+6.2f]' % (model, label, c['delta'], c['lo'], c['hi'], cm['delta'], cm['lo'], cm['hi']))
    c = contrast(OUT['a11_b1_qwen_instruct_math_p512_k1_e2_s17_v1_greedy_v1'][1], OUT['ref_tier1_qwen_instruct_math_s17_v1_L'][1], ids)
    report['contrasts']['qwen_instruct Li-data L - main-grid L'] = c
    print('  %-30s %+6.2f [%+6.2f, %+6.2f]' % ('qwen Li-data L - main-grid L', c['delta'], c['lo'], c['hi']))
    c = contrast(OUT['a11_b1_qwen_instruct_math_p4096_k1_e2_s17_v1_greedy_v1'][1], OUT['ref_tier1_qwen_instruct_math_s17_v1_P'][1], ids)
    report['contrasts']['qwen_instruct Li-data P - main-grid P'] = c
    print('  %-30s %+6.2f [%+6.2f, %+6.2f]' % ('qwen Li-data P - main-grid P', c['delta'], c['lo'], c['hi']))
    json.dump(report, open(X + 'AUDIT_MATH.json', 'w'), indent=1, default=str)


if __name__ == '__main__':
    if STAGE in ('fast', 'all'): main_fast()
    if STAGE in ('math', 'all'): main_math()
