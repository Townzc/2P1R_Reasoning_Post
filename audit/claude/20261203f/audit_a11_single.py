"""Independent audit of the seven single-A800 endpoints: D-G1 at seed 29 (512, 4,096, 16,384 problems) and D-M2 at seed 17
(512, 4,096, 16,384, 65,536 problems).

Usage: python audit_a11_single.py PACKETS_DIR PATH/audit_a11_min.py [gsm|math|all]
  PACKETS_DIR holds the seven unpacked packets, zips/ with archives and public summaries, routing_g1/ and routing_m2/ with the
  published routing receipts, INDEX.json and TIMELINE.json of the results folder, the execution-side files as CODEX_*.json,
  STATS.json of the D0 pools, the seed-17 D-G1 packets, and main-grid reference packets ref_tier1_<model>_<task>_s17_v1_<arm>.
Shared functions come from audit_a11_min.py. MATH equivalence uses the math-verify library with my own answer extraction.
"""
import importlib.util, json, os, sys, zipfile
packets, lib = sys.argv[1], sys.argv[2]
STAGE = sys.argv[3] if len(sys.argv) > 3 else 'all'
sys.argv = [lib, packets, 'none']
spec = importlib.util.spec_from_file_location('a11min', lib); A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
import numpy as np
X, J, sha, rows = A.X, A.J, A.sha, A.rows
IDX = J(X + 'INDEX.json'); INDEX = {(e['group'], e['seed'], e['training_problems']): e for e in IDX['endpoints']}
UUID = 'GPU-e6300cae-5615-6753-3742-c29004cc54de'
ROUTING_HEAD, ROUTING_SHA = '0acd401e', '86109539c3571ff55c470755c6a900eb35285b3b8d1c95ac148c6f12b9b7af7e'
FAM = {'llama_base': 'llama3', 'llama_instruct': 'llama3'}


def checks(name, group, P, model, task, data_sha, seed):
    st, raw, inp = A.structure(name, 'd', P, 1, 2, FAM[model], task, data_sha)
    d = X + name + '/'
    if seed != 17:
        st['recipe_ok'] = st.get('recipe_diff') == {'seed': seed, 'data_seed': seed}
        if st['recipe_ok']: st['recipe_diff'] = {}
    man = J(d + 'training/MANIFEST.json'); res = J(d + 'RESULTS.json'); labs = rows(d + 'scores/labels.jsonl')
    reported = res['full_primary']['correct'] if 'full_primary' in res else res['all']['correct']
    st['run_id_ok'] = man['run_id'] == name.replace('_greedy_v1', '') and man['run_id'].endswith(f'_s{seed}_v1')
    st['results_match_labels'] = reported == sum(bool(l['correct']) for l in labs) and len(labs) == len(raw)
    term = J(d + 'TERMINATION.json')
    st['termination_hashes_bound'] = term['raw_sha256'] == sha(d + 'evaluation/generation/raw.jsonl') and term['labels_sha256'] == sha(d + 'scores/labels.jsonl')
    st['cap_count_matches'] = term['all']['length_cap_count'] == st['length_capped']
    summ = J(X + 'zips/' + name + '.json'); e = INDEX[group, seed, P]
    st['public_summary_matches'] = summ['correct'] == reported and summ['public_archive_sha256'] == sha(X + 'zips/' + name + '.zip') and summ['completed_updates'] == st['updates']
    st['index_matches'] = e['correct'] == reported and e['total'] == len(raw) and e['public_archive_sha256'] == summ['public_archive_sha256'] and e['steps'] == st['updates'] and e['archive'].endswith(name + '.zip')
    # single-card routing: one A800 at physical index 0, identified by its UUID, in every record that names a device
    tr = J(d + 'evaluation/TRANSPORT.json'); tt = J(d + 'training/TIMING.json'); te = J(d + 'evaluation/TIMING.json')
    st['single_card_device'] = tr['physical_index'] == 0 == tt['device_index'] == te['device_index'] and tr['expected_gpu_uuid'] == UUID and UUID in tt['hardware'] and UUID in te['hardware'] and tr['worker_cuda_visible_devices'] == '0'
    ok = True
    for phase in ('train', 'eval'):
        inside = d + f'routing/{phase}.json'; pub = X + f'routing_{"g1" if group == "d_g1" else "m2"}/{P}_{phase}.json'; r = J(inside)
        ok &= sha(inside) == sha(pub) == e['routing'][phase]['sha256']
        ok &= r['routing_head'].startswith(ROUTING_HEAD) and r['routing_sha256'] == ROUTING_SHA and r['transport_sha256'] == A.TRANSPORT_SHA and r['scientific_head'].startswith(A.SCI['a11'])
        ok &= r['physical_index'] == 0 and r['gpu_uuid'] == UUID and r['seed'] == seed and r['phase'] == phase and r['attempt'] == 1 and name.startswith('a11_' + r['arm'])
    st['routing_receipts_ok'] = bool(ok)
    st['d0_stats_bound'] = J(d + 'training/A11_BINDING.json')['d0_stats_sha256'] == sha(X + 'STATS.json') == IDX['d0_stats_sha256']
    st['train_seconds'] = round(tt['wall_seconds'], 1); st['train_peak_MiB'] = tt['peak_gpu_memory_MiB_sampled']; st['reported'] = reported
    return st, raw, inp, {l['id']: bool(l['correct']) for l in labs}


def term_stats(raw, lab):
    normal = [r['id'] for r in raw if r['finish_reason'] != 'length']; capped = [r['id'] for r in raw if r['finish_reason'] == 'length']
    return dict(capped=len(capped), normal_accuracy=round(100 * sum(lab[i] for i in normal) / len(normal), 2), capped_correct=sum(lab[i] for i in capped),
                mean_tokens=round(sum(len(r['token_ids']) for r in raw) / len(raw), 1), no_box=sum(A.last_box(r['text']) is None for r in raw))


def pc(tag, a, b, ids, store):
    c = A.contrast(a, b, ids); store[tag] = c
    print('  %-58s %+6.2f [%+6.2f, %+6.2f]' % (tag, c['delta'], c['lo'], c['hi'])); return c


def same(c, t):
    return (c['delta'], c['lo'], c['hi']) == (round(t['delta_pp'], 2), round(t['lower95_pp'], 2), round(t['upper95_pp'], 2))


def raw_written(name):
    z = zipfile.ZipFile(X + 'zips/' + name + '.zip'); dt = {i.filename: i.date_time for i in z.infolist()}
    return '%04d-%02d-%02d %02d:%02d:%02d' % dt['evaluation/generation/raw.jsonl']


def timeline(group, seed):
    ev = {(e['arm'], e['phase'], e['state']): e['recorded_utc'] for e in J(X + 'TIMELINE.json')['phase_events'] if e['group'] == group and e['seed'] == seed}
    return ev


def run_gsm():
    report = {'packets': {}, 'd_g1': {}}
    stats = J(X + 'STATS.json')['tasks']['gsm8k']['files']
    print('\n[D-G1 seed 29] augmented GSM8K ladder, Llama-3.2-1B base')
    ref_inputs = J(X + 'ref_tier1_llama_base_gsm8k_s17_v1_P/evaluation/generation/MANIFEST.json')['input_sha256']
    S = {17: {}, 29: {}}
    for P in (512, 4096, 16384):
        name = f'a11_d_g1_llama_base_gsm8k_p{P}_k1_e2_s29_v1_greedy_v1'; s17 = name.replace('_s29_', '_s17_')
        st, raw, inp, lab = checks(name, 'd_g1', P, 'llama_base', 'gsm8k', stats[f'p{P}_k1.jsonl']['sha256'], 29)
        st['eval_inputs_equal_main_grid'] = sha(X + name + '/evaluation/inputs.jsonl') == ref_inputs
        m29 = J(X + name + '/training/MANIFEST.json'); m17 = J(X + s17 + '/training/MANIFEST.json')
        st['same_data_and_inputs_as_seed17'] = m29['dataset']['sha256'] == m17['dataset']['sha256'] and sha(X + name + '/evaluation/inputs.jsonl') == sha(X + s17 + '/evaluation/inputs.jsonl')
        c29 = m29.get('effective_config', m29.get('config')); c17 = m17.get('effective_config', m17.get('config'))
        st['config_differs_from_seed17_only_in_seed'] = {k for k in set(c29) | set(c17) if c29.get(k) != c17.get(k)} <= {'seed', 'data_seed', 'output_dir', 'dataset_dir'}
        mine, theirs, dis, nn = A.rescore_gsm(name, raw, inp)
        h = [x for x in J(X + name + '/training/checkpoint/trainer_state.json')['log_history'] if 'loss' in x]
        h17 = [x for x in J(X + s17 + '/training/checkpoint/trainer_state.json')['log_history'] if 'loss' in x]
        st.update(my_correct=sum(mine.values()), their_correct=sum(theirs.values()), disagreements=len(dis), accuracy=round(100 * sum(theirs.values()) / len(theirs), 2), **term_stats(raw, theirs))
        st['first_step_loss'] = h[0]['loss']; st['first_step_loss_seed17'] = h17[0]['loss']
        A.show(name, st)
        print('      re-score: mine %d official %d disagreements %d | accuracy %.2f | capped %d | first-step loss %.4f (seed 17: %.4f) | raw outputs written (host clock) %s' % (
            st['my_correct'], st['their_correct'], len(dis), st['accuracy'], st['capped'], h[0]['loss'], h17[0]['loss'], raw_written(name)))
        report['packets'][name] = st; S[29][P] = theirs
        S[17][P] = {l['id']: bool(l['correct']) for l in rows(X + s17 + '/scores/labels.jsonl')}
    ids = sorted(S[29][512]); acc = {s: {P: 100 * sum(v.values()) / len(v) for P, v in S[s].items()} for s in S}
    # D-1 at seed 29
    fc = J(X + 'CODEX_G1S29_FORECAST.json'); pub = J(X + 'CODEX_G1S29_PUBLICATION.json'); ev = timeline('d_g1', 29)
    b = (acc[29][4096] - acc[29][512]) / 3; f16 = acc[29][4096] + 2 * b
    anchors = all(fc['anchors'][str(P)]['correct'] == sum(S[29][P].values()) and fc['anchors'][str(P)]['labels_sha256'] == sha(X + f'a11_d_g1_llama_base_gsm8k_p{P}_k1_e2_s29_v1_greedy_v1/scores/labels.jsonl') for P in (512, 4096))
    frozen_ok = abs(fc['linear_prediction_pct']['16384'] - f16) < 1e-3 and fc['registered_half_band_pp'] == 4
    start16 = ev[('d_g1_llama_base_gsm8k_p16384_k1_e2', 'train', 'starting')]
    order_ok = fc['frozen_utc'] < pub['verified_utc'] < start16
    print('  seed 29 accuracy 512 / 4096 / 16384: %s | b = %+.3f per doubling | anchors match the frozen file: %s | forecast reproduces: %s' % (' / '.join('%.2f' % acc[29][P] for P in (512, 4096, 16384)), b, anchors, frozen_ok))
    print('  forecast frozen %s, verified on the remote branch %s, 16,384 training recorded as starting %s -> order holds: %s' % (fc['frozen_utc'][:19], pub['verified_utc'][:19], start16[:19], order_ok))
    hit = abs(acc[29][16384] - f16) <= 4; flat_in = abs(acc[29][16384] - acc[29][4096]) <= 4
    print('  D-1 at 16,384 (seed 29): linear forecast %.2f, observed %.2f, error %+.2f, hit (+-4): %s | flat forecast %.2f, error %+.2f, inside band: %s' % (f16, acc[29][16384], acc[29][16384] - f16, hit, acc[29][4096], acc[29][16384] - acc[29][4096], flat_in))
    C = {}
    refP = {l['id']: bool(l['correct']) for l in rows(X + 'ref_tier1_llama_base_gsm8k_s17_v1_P/scores/labels.jsonl')}
    d2 = pc('D-2 seed-29 augmented 4096 - main-grid P (seed 17)', S[29][4096], refP, ids, C)
    for P in (512, 4096, 16384): pc(f'seed 29 - seed 17 at {P}', S[29][P], S[17][P], ids, C)
    t = J(X + 'CODEX_D_G1_REPLICATION.json')['results']; agree = same(d2, t['D-2_seed29']['contrast_vs_original_seed17_P'])
    out = {}
    for hi, lo in ((4096, 512), (16384, 4096), (16384, 512)):
        per = {s: np.array([float(S[s][hi][i]) - float(S[s][lo][i]) for i in ids]) for s in (17, 29)}
        cs = {s: A.contrast(S[s][hi], S[s][lo], ids) for s in (17, 29)}
        d, l, h = A.boot((per[17] + per[29]) / 2); m = dict(delta=round(d, 2), lo=round(l, 2), hi=round(h, 2))
        notice = abs(m['delta']) >= 3 and (m['lo'] > 0 or m['hi'] < 0) and (cs[17]['delta'] > 0) == (cs[29]['delta'] > 0)
        out[f'{hi}-{lo}'] = dict(seed17=cs[17], seed29=cs[29], mean=m, noticeable=bool(notice))
        print('  %5d - %-5d seed 17 %+6.2f [%+6.2f, %+6.2f] | seed 29 %+6.2f [%+6.2f, %+6.2f] | seed mean %+6.2f [%+6.2f, %+6.2f] | noticeable %s' % (
            hi, lo, *(cs[17][k] for k in ('delta', 'lo', 'hi')), *(cs[29][k] for k in ('delta', 'lo', 'hi')), m['delta'], m['lo'], m['hi'], notice))
    x = t['16384_minus_512']; agree &= same(out['16384-512']['seed17'], x['by_seed']['17']) and same(out['16384-512']['seed29'], x['by_seed']['29']) and same(out['16384-512']['mean'], x['seed_mean']) and x['noticeable'] == out['16384-512']['noticeable']
    agree &= all(t['scores'][str(P)][str(s)]['correct'] == sum(S[s][P].values()) for P in (512, 4096, 16384) for s in (17, 29))
    agree &= t['D-1_seed29']['hit'] == hit and abs(t['D-1_seed29']['linear_prediction_pct'] - f16) < 1e-3 and t['D-2_seed29']['passed'] == (abs(d2['delta']) <= 3)
    mean = {P: (acc[17][P] + acc[29][P]) / 2 for P in (512, 4096, 16384)}
    print('  two-seed mean accuracy 512 / 4096 / 16384: %s | per-doubling gain 512->4096 %.2f, 4096->16384 %.2f' % (' / '.join('%.2f' % mean[P] for P in mean), (mean[4096] - mean[512]) / 3, (mean[16384] - mean[4096]) / 2))
    mb = (mean[4096] - mean[512]) / 3
    print('  two-seed mean: linear forecast at 16,384 from the mean anchors %.2f, observed %.2f, error %+.2f' % (mean[4096] + 2 * mb, mean[16384], mean[16384] - mean[4096] - 2 * mb))
    print('  execution-side replication file agrees (scores, D-1, D-2, 16384 - 512 per seed and seed mean): %s' % agree)
    report['d_g1'] = dict(accuracy={str(s): {str(P): round(v, 2) for P, v in a.items()} for s, a in acc.items()}, b=round(b, 3), forecast=round(f16, 2), anchors_ok=bool(anchors), frozen_ok=bool(frozen_ok),
                          order_ok=bool(order_ok), hit=bool(hit), flat_inside=bool(flat_in), contrasts=C, ladder=out, mean={str(P): round(v, 2) for P, v in mean.items()}, agrees=bool(agree))
    json.dump(report, open(X + 'AUDIT_SINGLE_gsm.json', 'w'), indent=1, default=str)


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


def run_math():
    from multiprocessing import Pool
    report = {'packets': {}, 'd_m2': {}}
    stats = J(X + 'STATS.json')['tasks']['math']['files']
    print('\n[D-M2] augmented MATH ladder, Llama-3.2-1B-Instruct, seed 17'); DM = {}; L = {}
    ref_inputs = J(X + 'ref_tier1_llama_instruct_math_s17_v1_P/evaluation/generation/MANIFEST.json')['input_sha256']
    for P in (512, 4096, 16384, 65536):
        name = f'a11_d_m2_llama_instruct_math_p{P}_k1_e2_s17_v1_greedy_v1'
        st, raw, inp, lab = checks(name, 'd_m2', P, 'llama_instruct', 'math', stats[f'p{P}_k1.jsonl']['sha256'], 17)
        st['eval_inputs_equal_main_grid'] = sha(X + name + '/evaluation/inputs.jsonl') == ref_inputs
        st.update(term_stats(raw, lab)); report['packets'][name] = st; L[name] = (raw, inp, lab); DM[P] = name
    for a in ('L', 'P'):
        n = f'ref_tier1_llama_instruct_math_s17_v1_{a}'
        L[n] = (rows(X + n + '/evaluation/generation/raw.jsonl'), rows(X + n + '/evaluation/inputs.jsonl'), {l['id']: bool(l['correct']) for l in rows(X + n + '/scores/labels.jsonl')})
    pairs = set()
    for n, (raw, inp, lab) in L.items():
        gold = {r['id']: r['gold'] for r in inp}; pairs |= {(A.last_box(r['text']), gold[r['id']]) for r in raw}
    pairs = sorted(p for p in pairs if p[0] is not None); print('  distinct (answer, gold) pairs to verify:', len(pairs), flush=True)
    with Pool(2) as pool:
        verdict = dict(zip(pairs, pool.map(mv, pairs, chunksize=200)))
    for n in sorted(L):
        raw, inp, lab = L[n]; gold = {r['id']: r['gold'] for r in inp}; dis = []; mine = 0
        for r in raw:
            a = A.last_box(r['text']); ok = a is not None and verdict[(a, gold[r['id']])]; mine += bool(ok)
            if bool(ok) != lab[r['id']]: dis.append((r['id'], a, gold[r['id']], lab[r['id']]))
        if n in report['packets']:
            st = report['packets'][n]; st.update(my_correct=mine, their_correct=sum(lab.values()), disagreements=len(dis), accuracy=round(100 * sum(lab.values()) / len(lab), 2)); A.show(n, st)
        print('      %-58s mine %4d official %4d disagreements %2d | accuracy %.2f' % (n, mine, sum(lab.values()), len(dis), 100 * sum(lab.values()) / len(lab)))
        for x in dis[:3]: print('          ', x)
    ids = sorted(L[DM[512]][2]); lab = lambda n: L[n][2]
    print('\n[D-M2] analysis'); acc = {P: 100 * sum(lab(DM[P]).values()) / 5000 for P in DM}
    fc = J(X + 'CODEX_M2_FORECAST.json'); pub = J(X + 'CODEX_M2_PUBLICATION.json'); ev = timeline('d_m2', 17)
    b = (acc[4096] - acc[512]) / 3; f16, f65 = acc[4096] + 2 * b, acc[4096] + 4 * b
    anchors = all(fc['anchors'][str(P)]['correct'] == sum(lab(DM[P]).values()) and fc['anchors'][str(P)]['labels_sha256'] == sha(X + DM[P] + '/scores/labels.jsonl') for P in (512, 4096))
    frozen_ok = abs(fc['linear_prediction_pct']['16384'] - f16) < 1e-3 and abs(fc['linear_prediction_pct']['65536'] - f65) < 1e-3 and fc['registered_half_band_pp'] == 2.5
    start16 = ev[('d_m2_llama_instruct_math_p16384_k1_e2', 'train', 'starting')]; order_ok = fc['frozen_utc'] < pub['verified_utc'] < start16
    print('  accuracy 512 / 4096 / 16384 / 65536: %s | b = %+.4f per doubling | anchors match the frozen file: %s | forecasts reproduce: %s' % (' / '.join('%.2f' % acc[P] for P in DM), b, anchors, frozen_ok))
    print('  forecast frozen %s, verified on the remote branch %s, 16,384 training recorded as starting %s -> order holds: %s' % (fc['frozen_utc'][:19], pub['verified_utc'][:19], start16[:19], order_ok))
    for P, f in ((16384, f16), (65536, f65)):
        print('  D-1 at %d: linear forecast %.2f, observed %.2f, error %+.2f, hit (+-2.5): %s | flat forecast %.2f, error %+.2f, inside band: %s' % (P, f, acc[P], acc[P] - f, abs(acc[P] - f) <= 2.5, acc[4096], acc[P] - acc[4096], abs(acc[P] - acc[4096]) <= 2.5))
    C = {}
    d2 = pc('D-2 augmented 4096 - main-grid P', lab(DM[4096]), lab('ref_tier1_llama_instruct_math_s17_v1_P'), ids, C)
    for a_, b_ in ((65536, 512), (65536, 4096), (65536, 16384), (16384, 4096), (16384, 512), (4096, 512)): pc(f'{a_} - {b_}', lab(DM[a_]), lab(DM[b_]), ids, C)
    pc('augmented 512 - main-grid L', lab(DM[512]), lab('ref_tier1_llama_instruct_math_s17_v1_L'), ids, C)
    pc('main-grid P - main-grid L', lab('ref_tier1_llama_instruct_math_s17_v1_P'), lab('ref_tier1_llama_instruct_math_s17_v1_L'), ids, C)
    t = J(X + 'CODEX_D_M2_ANALYSIS.json'); tt = t['D-1']['targets']
    agree = same(d2, t['D-2']['contrast']) and all(t['endpoints'][f'p{P}_k1_e2']['correct'] == sum(lab(DM[P]).values()) for P in DM)
    agree &= tt['16384']['hit'] == (abs(acc[16384] - f16) <= 2.5) and tt['65536']['hit'] == (abs(acc[65536] - f65) <= 2.5) and t['D-2']['passed'] == (abs(d2['delta']) <= 3)
    print('  execution-side analysis agrees (endpoints, D-1 hits, D-2): %s' % agree)
    print('  truncation by ladder size:')
    for P in DM:
        s = report['packets'][DM[P]]
        print('     %6d problems: capped %4d (%.1f%%), accuracy among normally ended %.2f, no boxed answer %d, mean output tokens %.0f, last-64 training loss %.4f, train peak %d MiB, raw written %s' % (
            P, s['capped'], s['capped'] / 50, s['normal_accuracy'], s['no_box'], s['mean_tokens'], s['loss_last64'], s['train_peak_MiB'], raw_written(DM[P])))
    # decomposition of 65,536 - 512 into finishing more answers and accuracy among finished answers
    s0, s1 = report['packets'][DM[512]], report['packets'][DM[65536]]
    f0, f1 = 1 - s0['capped'] / 5000, 1 - s1['capped'] / 5000; a0, a1 = s0['normal_accuracy'], s1['normal_accuracy']
    fin = (f1 - f0) * (a0 + a1) / 2; qual = (a1 - a0) * (f0 + f1) / 2
    print('  65,536 - 512 = %+.2f: from finishing more answers %+.2f, from accuracy among finished answers %+.2f (capped answers correct: %d and %d)' % (acc[65536] - acc[512], fin, qual, s0['capped_correct'], s1['capped_correct']))
    for a in ('L', 'P'):
        raw, inp, lb = L[f'ref_tier1_llama_instruct_math_s17_v1_{a}']; ts = term_stats(raw, lb)
        print('     main-grid %s: accuracy %.2f, capped %d (%.1f%%), accuracy among normally ended %.2f, mean output tokens %.0f' % (a, 100 * sum(lb.values()) / 5000, ts['capped'], ts['capped'] / 50, ts['normal_accuracy'], ts['mean_tokens']))
    report['d_m2'] = dict(accuracy={str(P): round(v, 2) for P, v in acc.items()}, b=round(b, 4), forecast={'16384': round(f16, 2), '65536': round(f65, 2)}, anchors_ok=bool(anchors), frozen_ok=bool(frozen_ok), order_ok=bool(order_ok),
                          hit_16384=bool(abs(acc[16384] - f16) <= 2.5), hit_65536=bool(abs(acc[65536] - f65) <= 2.5), flat_error={'16384': round(acc[16384] - acc[4096], 2), '65536': round(acc[65536] - acc[4096], 2)},
                          contrasts=C, decomposition=dict(finishing=round(fin, 2), finished_accuracy=round(qual, 2)), agrees=bool(agree))
    json.dump(report, open(X + 'AUDIT_SINGLE_math.json', 'w'), indent=1, default=str)


if __name__ == '__main__':
    print('numpy', np.__version__)
    if STAGE in ('gsm', 'all'): run_gsm()
    if STAGE in ('math', 'all'): run_math()
