"""Independent audit of the three trained B3 endpoints (Qwen2.5-1.5B-Instruct on LogiQA: L, P, R) under Addendum 3.

Usage: python audit_a11_b3_final.py PACKETS PATH/audit_a11_min.py SCREEN_SIX SCREEN_PACKET REFERENCE_PACKET
  PACKETS       unpacked L/, P/, R/, zips/, routing/, mem/ (the memory-review folder), the public summaries L.json, P.json, R.json,
                ANALYSIS.json, CLOSEOUT.json and ADDENDUM1_LENGTHS.jsonl
  SCREEN_SIX    the six-field test file of the untuned student from the corrected screen (audited earlier)
  SCREEN_PACKET the untuned student's original screening test packet (audited earlier)
  REFERENCE_PACKET a main-recipe Qwen packet from the same host, for the recipe comparison
The packets hold question IDs, letters, categories, hashes and training logs. Generated text, prompts and LogiQA text are
not public, so the step from generated text to a letter cannot be repeated here; everything downstream of it is recomputed.
"""
import collections, importlib.util, json, math, sys
X, lib, SIX, SCREEN, REF = sys.argv[1].rstrip('/') + '/', sys.argv[2], sys.argv[3], sys.argv[4].rstrip('/') + '/', sys.argv[5].rstrip('/') + '/'
sys.argv = [lib, X, 'none']
spec = importlib.util.spec_from_file_location('a11min', lib); A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
import numpy as np
J, sha, rows = A.J, A.sha, A.rows
SCIENCE, ADAPTER = '085f5ffcce3604ed25d5574d0760fc6c6021a50d', '0f4a912c33a0e2c503d708e2e32e3a23a6aa7c383a963020636f62cbb02960d5'
UUID = 'GPU-e6300cae-5615-6753-3742-c29004cc54de'
ARMS = {'L': dict(data='p512_k1', P=512, E=2, U=128), 'P': dict(data='p4096_k1', P=4096, E=2, U=1024), 'R': dict(data='p512_k1', P=512, E=16, U=1024)}
FIELDS = {'id', 'draw', 'gold', 'strict_prediction', 'recognition_category', 'recognized_letter'}
RECOGNISED = {'explicit_letter', 'exact_option_text'}; UNBOXED = RECOGNISED | {'conflicting', 'unresolved'}; CATS = UNBOXED | {'valid_box', 'invalid_box', 'length_limit'}
LETTERS = tuple('ABCD')


def strict(r):
    return r['recognition_category'] != 'length_limit' and r['strict_prediction'] == r['gold']


def tolerant(r):
    """Addendum 3, section 2: strict-correct, or finished and unboxed with exactly one recognised choice equal to gold."""
    return strict(r) or (r['recognition_category'] in RECOGNISED and r['recognized_letter'] == r['gold'])


def metrics(six):
    fin = [r for r in six if r['recognition_category'] != 'length_limit']
    return dict(total=len(six), strict_correct=sum(map(strict, six)), tolerant_correct=sum(map(tolerant, six)), finished=len(fin),
                finished_valid_box=sum(r['recognition_category'] == 'valid_box' for r in six), finished_unboxed=sum(r['recognition_category'] in UNBOXED for r in six), length_limit=len(six) - len(fin))


def check_arm(arm, base_six, lengths, ref, close):
    d = X + arm + '/'; a = ARMS[arm]; st = {}
    six = rows(d + 'evaluation/CHOICES.jsonl'); res = J(d + 'RESULTS.json'); comp = J(d + 'evaluation/COMPLETE.json'); scomp = J(SCREEN + 'evaluation/COMPLETE.json')
    # responses
    st['six_fields_only'] = all(set(r) == FIELDS for r in six)
    st['1572_distinct_greedy_responses'] = len(six) == 1572 == len({r['id'] for r in six}) and all(r['draw'] == 0 for r in six)
    st['same_questions_order_and_gold_as_untuned_screen'] = [(r['id'], r['gold']) for r in six] == [(r['id'], r['gold']) for r in base_six]
    st['categories_registered'] = all(r['recognition_category'] in CATS for r in six)
    st['letter_only_when_recognised'] = all((r['recognized_letter'] in LETTERS) == (r['recognition_category'] in RECOGNISED) for r in six)
    st['valid_box_has_one_letter'] = all((r['strict_prediction'] in LETTERS) for r in six if r['recognition_category'] == 'valid_box') and all(r['strict_prediction'] is None for r in six if r['recognition_category'] in UNBOXED | {'invalid_box'})
    m = metrics(six)
    st['scores_recomputed_equal_archive'] = all(res['scores'][k] == v for k, v in m.items()) and abs(res['scores']['strict_accuracy_pct'] - 100 * m['strict_correct'] / 1572) < 1e-9
    st['choices_hash_bound'] = sha(d + 'evaluation/CHOICES.jsonl') == res['choices_sha256']
    summ = J(X + arm + '.json')
    st['public_summary_equals_archive'] = {k: v for k, v in summ.items() if k != 'public_archive_sha256'} == res and summ['public_archive_sha256'] == sha(X + 'zips/' + arm + '.zip')
    # evaluation
    st['same_test_inputs_as_untuned_screen'] = comp['input_sha256'] == scomp['input_sha256'] == res['test_input_sha256']
    st['evaluation_settings'] = (comp['questions'], comp['draws'], comp['max_tokens'], comp['seed_base'], comp['mode'], comp['arm'], comp['model']) == (1572, 1, 4096, 17, 'test', arm, 'Qwen/Qwen2.5-1.5B-Instruct') and comp['max_tokens'] == scomp['max_tokens']
    st['private_hashes_bound'] = comp['raw_sha256'] == res['private_raw_sha256'] and comp['labels_sha256'] == res['original_strict_labels_sha256']
    tr = J(d + 'evaluation/TRANSPORT.json'); te = J(d + 'evaluation/TIMING.json'); tt = J(d + 'training/TIMING.json')
    st['evaluation_code_and_transport'] = comp['code_commit'] == SCIENCE == tr['scientific_git_head'] and tr['transport_sha256'] == A.TRANSPORT_SHA and tr['original_worker_argv'][2:7] == ['experiments.p012.a11_logiqa', 'worker', 'qwen', '--arm', arm]
    st['single_card_device'] = tr['physical_index'] == 0 == tt['device_index'] == te['device_index'] and tr['expected_gpu_uuid'] == UUID and UUID in tt['hardware'] and UUID in te['hardware'] and tt['success'] and te['success']
    # training
    man = J(d + 'training/MANIFEST.json'); ts = J(d + 'training/checkpoint/trainer_state.json'); hist = [h for h in ts['log_history'] if 'loss' in h]; refman = J(REF + 'training/MANIFEST.json')
    c, rc = man['effective_config'], refman.get('effective_config', refman['config'])
    diff = {k for k in set(c) | set(rc) if c.get(k) != rc.get(k)}
    st['recipe_equals_main_grid_except_cutoff_and_epochs'] = diff <= {'dataset', 'dataset_dir', 'output_dir', 'cutoff_len', 'num_train_epochs'} and (c['cutoff_len'], c['num_train_epochs'], c['learning_rate'], c['per_device_train_batch_size'], c['gradient_accumulation_steps'], c['seed'], c['data_seed'], c['template']) == (4352, a['E'], 1e-5, 8, 1, 17, 17, 'qwen')
    st['same_base_model_snapshot'] = man['model']['repo'] == refman['model']['repo'] == 'Qwen/Qwen2.5-1.5B-Instruct' and man['model']['revision'] == refman['model']['revision'] and man['model']['files'] == refman['model']['files']
    st['code_and_versions'] = man['code_commit'] == SCIENCE and man['run_id'] == f'a11_b3_qwen_{arm.lower()}_s17' and man['cell'] == arm and man['versions'] == refman['versions'] and man['llamafactory_commit'] == refman['llamafactory_commit'] and man['launcher_sha256'] == refman['launcher_sha256']
    L = lengths[a['data'] + '.jsonl']
    st['training_file_is_the_amendment10_file'] = man['dataset']['sha256'] == L['sha256'] == res['training_file_sha256'] and man['dataset']['rows'] == L['rows'] == a['P'] and man['dataset']['name'] == a['data']
    st['length_report'] = (man['length_report']['maximum_full_tokens'], man['length_report']['over_training_cutoff'], man['length_report']['training_cutoff']) == (L['maximum_full_tokens'], 0, 4352)
    st['dose'] = (man['dose']['parents'], man['dose']['paths_per_parent'], man['dose']['epochs'], man['dose']['expected_updates']) == (a['P'], 1, a['E'], a['U'])
    st['updates'] = ts['global_step'] == ts['max_steps'] == a['U'] == res['training_steps'] and [h['step'] for h in hist] == list(range(1, a['U'] + 1)) and all(math.isfinite(h['loss']) for h in hist)
    st['cosine_schedule'] = A.cosine_dev(hist, 1e-5, a['U']) < 1e-6
    st['checkpoint_manifest_bound'] = sha(d + 'training/CHECKPOINT_FILES.json') == res['checkpoint_manifest_sha256']
    ck = J(d + 'training/CHECKPOINT_FILES.json'); files = ck['files'] if isinstance(ck, dict) and 'files' in ck else ck
    weights = sum(f['bytes'] for f in files if str(f['path']).endswith('.safetensors'))
    st['weights_are_float32_full_model'] = abs(weights - 4 * 1543714304) < 2 ** 20
    # memory transport
    ad = J(d + 'training/ADAM_STATE_TRANSPORT.json'); gp = J(d + 'routing/GPU_PARITY.json'); ram = J(d + 'routing/HOST_RAM.json')
    st['adam_transport_receipt'] = (ad['optimizer_steps'], ad['expected_steps'], ad['largest_parked_tensors'], ad['largest_parked_bytes'], ad['adapter_sha256'], ad['science_commit'], ad['allocator']) == (a['U'], a['U'], 676, 12349714432, ADAPTER, SCIENCE, 'expandable_segments:True') and ad == res['adam_transport']
    st['gpu_parity_66_of_66'] = (gp['device'], gp['bitwise_matches'], gp['optimizer_steps']) == ('cuda', 66, 6) and gp['torch'].startswith('2.5.1+cu') and sha(d + 'routing/GPU_PARITY.json') == res['gpu_parity_sha256'] == sha(X + 'mem/GPU_PARITY.json')
    st['host_ram_checked'] = ram['effective_available_bytes'] >= ram['required_bytes'] >= 32 * 2 ** 30 and sha(d + 'routing/HOST_RAM.json') == res['host_ram_sha256']
    ok = True
    for phase in ('train', 'eval'):
        r = J(d + f'routing/{phase}.json')
        ok &= sha(d + f'routing/{phase}.json') == res['routing_sha256'][phase] == sha(X + f'routing/{arm}_{phase}.json')
        ok &= r['physical_index'] == 0 and r['gpu_uuid'] == UUID and r['scientific_head'] == SCIENCE and r['arm'] == arm and r['seed'] == 17 and r['clean_worktrees'] is True
    rt = J(d + 'routing/train.json'); ok &= rt['actual_entry'] == 'a11_b3_adam_transport.py train qwen' and rt['adam_transport_sha256'] == ADAPTER
    st['routing_receipts'] = bool(ok)
    st['all_arms_through_the_same_entry'] = rt['actual_entry'] == 'a11_b3_adam_transport.py train qwen'
    if arm == 'L':
        mr = J(d + 'routing/MEMORY_RETRY.json'); a1 = J(d + 'routing/ATTEMPT1.json')
        st['one_documented_retry_from_frozen_snapshot'] = rt['attempt'] == 2 and mr['retry'] == 1 and mr['initialization'] == 'original frozen snapshot' and a1 == J(X + 'mem/ATTEMPT1.json') and a1['completed_updates'] == 10 and a1['final_checkpoint'] is False and a1['evaluated'] is False and mr == res['memory_retry']
    else:
        st['first_attempt_no_retry'] = rt['attempt'] == 1 and res['memory_retry'] == J(X + 'L/routing/MEMORY_RETRY.json')  # P and R carry L's retry record only as context
    e = next(x for x in close['retained_endpoint_hashes'] if x['arm'] == arm)
    st['archive_hash_in_closeout'] = e['public_archive_sha256'] == sha(X + 'zips/' + arm + '.zip') and e['checkpoint_manifest_sha256'] == res['checkpoint_manifest_sha256'] and e['private_archive_sha256'] == res['private_archive_sha256']
    info = dict(metrics=m, loss_first8=round(sum(h['loss'] for h in hist[:8]) / 8, 4), loss_last64=round(sum(h['loss'] for h in hist[-64:]) / 64, 4), train_seconds=round(tt['wall_seconds'], 1), seconds_per_update=round(tt['wall_seconds'] / a['U'], 2),
                train_peak_MiB=tt['peak_gpu_memory_MiB_sampled'], eval_seconds=round(te['wall_seconds'], 1), categories=dict(collections.Counter(r['recognition_category'] for r in six)),
                predicted=dict(sorted(collections.Counter(r['strict_prediction'] for r in six if r['recognition_category'] == 'valid_box').items())), hist=hist)
    return st, six, info


def boot_pair(a, b, ids):
    c = A.contrast(a, b, ids); return c


def main():
    print('numpy', np.__version__)
    base = rows(SIX); lengths = {r['file']: r for r in rows(X + 'ADDENDUM1_LENGTHS.jsonl') if r['family'] == 'qwen'}; ref = None; close = J(X + 'CLOSEOUT.json')
    report = {'arms': {}}; S = {}; INFO = {}
    print('\n[1] provenance, dose and bookkeeping')
    for arm in ARMS:
        st, six, info = check_arm(arm, base, lengths, ref, close); S[arm] = six; INFO[arm] = info
        bad = [k for k, v in st.items() if v is not True]
        print('  %s: checks %d/%d%s | updates %d | loss first 8 %.4f, last 64 %.4f | training %.0f s (%.2f s per update) | sampled peak %d MiB' % (
            arm, len(st) - len(bad), len(st), '' if not bad else ' FAILED ' + ', '.join(bad), ARMS[arm]['U'], info['loss_first8'], info['loss_last64'], info['train_seconds'], info['seconds_per_update'], info['train_peak_MiB']))
        report['arms'][arm] = dict(checks=st, **{k: v for k, v in info.items() if k != 'hist'})
    ids = [r['id'] for r in base]
    print('\n[2] scores recomputed from the six-field records')
    gold = collections.Counter(r['gold'] for r in base); print('  gold letters:', dict(sorted(gold.items())), '| most common %.1f%%' % (100 * max(gold.values()) / 1572))
    untuned = metrics(base)
    table = {'untuned': (untuned, base)}; table.update({a: (INFO[a]['metrics'], S[a]) for a in ARMS})
    for name, (m, six) in table.items():
        fin = [r for r in six if r['recognition_category'] != 'length_limit']
        pred = collections.Counter(r['strict_prediction'] for r in six if r['recognition_category'] == 'valid_box')
        print('  %-8s strict %4d (%.2f%%) | tolerant %4d (%.2f%%) | finished %4d, of which valid box %4d (%.1f%%), unboxed %3d | at length limit %3d (%.1f%%) | strict accuracy among finished %.2f%%, tolerant %.2f%% | boxed letters %s' % (
            name, m['strict_correct'], 100 * m['strict_correct'] / 1572, m['tolerant_correct'], 100 * m['tolerant_correct'] / 1572, m['finished'], m['finished_valid_box'], 100 * m['finished_valid_box'] / m['finished'], m['finished_unboxed'],
            m['length_limit'], 100 * m['length_limit'] / 1572, 100 * m['strict_correct'] / m['finished'], 100 * m['tolerant_correct'] / m['finished'], dict(sorted(pred.items()))))
    lab = {name: {k: {r['id']: f(r) for r in six} for k, f in (('strict', strict), ('tolerant', tolerant))} for name, (m, six) in table.items()}
    fin = {name: {r['id'] for r in six if r['recognition_category'] != 'length_limit'} for name, (m, six) in table.items()}
    print('\n[3] paired contrasts (registered bootstrap)')
    C = {}
    def pc(tag, a, b, use=None):
        use = ids if use is None else use; c = A.contrast(a, b, use); C[tag] = dict(c, n=len(use))
        print('  %-64s %+6.2f [%+6.2f, %+6.2f]  (n = %d; only first %d, only second %d)' % (tag, c['delta'], c['lo'], c['hi'], len(use), c['only_first'], c['only_second'])); return c
    for hi, lo in (('P', 'L'), ('R', 'L'), ('P', 'R')):
        for k in ('strict', 'tolerant'): pc(f'{hi} - {lo}, {k}', lab[hi][k], lab[lo][k])
    for a in ARMS:
        pc(f'{a} strict - untuned tolerant', lab[a]['strict'], lab['untuned']['tolerant']); pc(f'{a} tolerant - untuned tolerant', lab[a]['tolerant'], lab['untuned']['tolerant'])
    print('  on questions that both arms finished:')
    for hi, lo in (('P', 'L'), ('R', 'L'), ('P', 'R'), ('L', 'untuned'), ('P', 'untuned'), ('R', 'untuned')):
        both = [i for i in ids if i in fin[hi] and i in fin[lo]]; pc(f'  {hi} - {lo}, tolerant, both finished', lab[hi]['tolerant'], lab[lo]['tolerant'], both)
    print('  split of the strict difference into finishing more answers and accuracy among finished answers:')
    for hi, lo in (('P', 'L'), ('R', 'L')):
        m1, m0 = INFO[hi]['metrics'], INFO[lo]['metrics']; f1, f0 = m1['finished'] / 1572, m0['finished'] / 1572; a1, a0 = 100 * m1['strict_correct'] / m1['finished'], 100 * m0['strict_correct'] / m0['finished']
        print('     %s - %s = %+.2f: finishing %+.2f, accuracy among finished %+.2f' % (hi, lo, 100 * (m1['strict_correct'] - m0['strict_correct']) / 1572, (f1 - f0) * (a0 + a1) / 2, (a1 - a0) * (f0 + f1) / 2))
    print('  what the other arms did on the questions one arm left unfinished:')
    for a in ARMS:
        cap = [i for i in ids if i not in fin[a]]
        print('     %s unfinished %3d: ' % (a, len(cap)) + '; '.join('%s finished %d, correct %d' % (b, sum(i in fin[b] for i in cap), sum(lab[b]['tolerant'][i] for i in cap)) for b in list(ARMS) + ['untuned'] if b != a))
    print('\n[4] registered predictions (Addendum 3, section 4)')
    pl, rl = C['P - L, strict'], C['R - L, strict']
    fmt = all(100 * INFO[a]['metrics']['finished_valid_box'] >= 95 * INFO[a]['metrics']['finished'] for a in ARMS)
    pred = {'B3-1': pl['delta'] >= 3 and pl['lo'] > 0, 'B3-2': rl['delta'] <= -3 and rl['hi'] < 0, 'B3-3': fmt, 'B3-4': 100 * INFO['L']['metrics']['strict_correct'] >= 46 * 1572,
            'B3-5': all(10 * INFO[a]['metrics']['length_limit'] <= 1572 for a in ('L', 'P'))}
    an = J(X + 'ANALYSIS.json'); pcn = an['paired_contrasts']
    same = lambda c, t: (c['delta'], c['lo'], c['hi']) == (round(t['delta_pp'], 2), round(t['lower95_pp'], 2), round(t['upper95_pp'], 2))
    agree = an['predictions'] == pred and all(same(C[f'{hi} - {lo}, {k}'], pcn[f'{hi}_minus_{lo}'][k]) for hi, lo in (('P', 'L'), ('R', 'L')) for k in ('strict', 'tolerant')) and all(an['scores'][a][k] == v for a in ARMS for k, v in INFO[a]['metrics'].items())
    for k, v in pred.items(): print('  %s: %s' % (k, 'met' if v else 'unmet'))
    print('  R - L is positive with an interval above zero: %s' % (rl['delta'] >= 3 and rl['lo'] > 0))
    print('  execution-side analysis agrees (scores, four intervals, five verdicts): %s | its S2/S4 decision: %s' % (agree, an['train_S2_S4']))
    print('\n[5] training loss')
    for a in ARMS:
        h = INFO[a]['hist']; U = ARMS[a]['U']; seg = lambda lo, hi: sum(x['loss'] for x in h[lo:hi]) / (hi - lo)
        parts = ', '.join('%d-%d: %.4f' % (lo + 1, hi, seg(lo, hi)) for lo, hi in ((0, 64), (64, 128)) + (((192, 256), (448, 512), (960, 1024)) if U == 1024 else ()))
        print('  %s mean loss over updates %s' % (a, parts))
    report.update(untuned=untuned, contrasts=C, predictions=pred, agrees=bool(agree))
    json.dump(report, open(X + 'AUDIT_B3_FINAL.json', 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
