"""Independent audit of the five D-G2 endpoints (Qwen2.5-1.5B-Instruct x GSM8K, augmented pool, seed 17).

Usage: python audit_a11_dg2_full.py PACKETS_DIR PATH/audit_a11_min.py [EXECUTION_ANALYSIS.json]
  PACKETS_DIR holds the five unpacked D-G2 packets, the frozen forecast as D1_FORECAST_G2.json, STATS.json of the D0 pools,
  the two main-grid reference packets ref_tier1_qwen_instruct_gsm8k_s17_v1_{L,P}, the two B0 replays b0_gsm8k_{L,P}_evidence,
  and the five D-G1 packets with the same cells (to confirm both students trained on the same files).
Shared functions (answer extraction, GSM8K comparison, provenance checks, registered bootstrap) come from audit_a11_min.py.
"""
import importlib.util, json, sys
packets, lib = sys.argv[1], sys.argv[2]
THEIRS = sys.argv[3] if len(sys.argv) > 3 else None
sys.argv = [lib, packets, 'none']
spec = importlib.util.spec_from_file_location('a11min', lib); A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
import numpy as np
X, J, sha, rows = A.X, A.J, A.sha, A.rows
CELLS = ((512, 1), (4096, 1), (16384, 1), (8192, 2), (65536, 1))
name_of = lambda P, K: f'a11_d_g2_qwen_instruct_gsm8k_p{P}_k{K}_e2_s17_v1_greedy_v1'
MODEL, REVISION = 'Qwen/Qwen2.5-1.5B-Instruct', '989aa7980e4cf806f80c7fef2b1adb7bc71aa306'


def labels_of(name):
    return {l['id']: bool(l['correct']) for l in rows(X + name + '/scores/labels.jsonl')}


def main():
    print('numpy', np.__version__)
    report = {'packets': {}, 'contrasts': {}, 'forecast': {}}
    stats = J(X + 'STATS.json')['tasks']
    print('STATS.json sha256', sha(X + 'STATS.json'))
    refP, refL = 'ref_tier1_qwen_instruct_gsm8k_s17_v1_P', 'ref_tier1_qwen_instruct_gsm8k_s17_v1_L'
    ref_inputs = J(X + refP + '/evaluation/generation/MANIFEST.json')['input_sha256']
    b0_eval = J(X + 'b0_gsm8k_P_evidence/evaluation/generation/MANIFEST.json')
    b0_train = J(X + 'b0_gsm8k_P_evidence/training/MANIFEST.json')
    D, OFF = {}, {}
    print('\n[D-G2] augmented ladder, Qwen2.5-1.5B-Instruct x GSM8K, seed 17')
    for P, K in CELLS:
        name = name_of(P, K); d = X + name + '/'
        data_sha = stats['gsm8k']['files'][f'p{P}_k{K}.jsonl']['sha256']
        st, raw, inp = A.structure(name, 'd', P, K, 2, 'qwen', 'gsm8k', data_sha)
        man = J(d + 'training/MANIFEST.json'); gm = J(d + 'evaluation/generation/MANIFEST.json'); cfg = gm['config']
        c = man['effective_config']
        st['student_ok'] = c['model_name_or_path'] == MODEL and c['model_revision'] == REVISION and cfg['revision'] == REVISION
        st['d0_stats_bound'] = J(d + 'training/A11_BINDING.json')['d0_stats_sha256'] == sha(X + 'STATS.json') == J(d + 'training/inputs/SHARED_DATA.json')['d0_stats_sha256']
        st['eval_inputs_equal_main_grid'] = sha(d + 'evaluation/inputs.jsonl') == ref_inputs
        skip = ('model', 'chat_template_file', 'training_run_id', 'checkpoint_manifest_sha256')
        st['eval_config_equals_b0'] = all(b0_eval['config'][k] == cfg.get(k) for k in b0_eval['config'] if k not in skip)
        st['chat_template_equals_b0'] = gm['chat_template_sha256'] == b0_eval['chat_template_sha256'] and gm['stop_token_ids'] == b0_eval['stop_token_ids']
        st['eval_versions_equal_b0'] = gm['versions'] == b0_eval['versions']
        bc = b0_train.get('effective_config') or b0_train['config']
        vary = ('dataset_dir', 'output_dir', 'max_samples', 'dataset')
        diff = {k: (bc.get(k), c.get(k)) for k in set(bc) | set(c) if k not in vary and bc.get(k) != c.get(k)}
        st['train_config_equals_b0'] = not diff
        if diff: print('      training config differs from the B0 P packet:', diff)
        st['train_versions_equal_b0'] = {k: man['versions'].get(k) for k in ('torch', 'transformers', 'llamafactory')} == {k: b0_train['versions'].get(k) for k in ('torch', 'transformers', 'llamafactory')}
        st['max_samples_ok'] = c['max_samples'] >= P * K
        g1 = X + f'a11_d_g1_llama_base_gsm8k_p{P}_k{K}_e2_s17_v1_greedy_v1/training/MANIFEST.json'
        st['same_file_as_d_g1'] = J(g1)['dataset']['sha256'] == man['dataset']['sha256']
        st['gpu2'] = J(d + 'evaluation/TRANSPORT.json')['physical_index'] == 1 and J(d + 'training/TIMING.json')['device_index'] == 1
        tt = J(d + 'training/TIMING.json'); st['train_seconds'] = round(tt['wall_seconds'], 1); st['train_peak_mib'] = tt['peak_gpu_memory_MiB_sampled']
        mine, theirs, dis, nn = A.rescore_gsm(name, raw, inp); D[P, K], OFF[P, K] = mine, theirs
        res = J(d + 'RESULTS.json'); term = J(d + 'TERMINATION.json')
        st['results_match_labels'] = res['all']['correct'] == sum(theirs.values()) == term['all']['correct'] and res['all']['responses'] == len(raw)
        st['cap_count_matches'] = term['all']['length_cap_count'] == st['length_capped']
        st['termination_hashes_bound'] = term['raw_sha256'] == sha(d + 'evaluation/generation/raw.jsonl') and term['labels_sha256'] == sha(d + 'scores/labels.jsonl')
        summ = J(X + 'zips/' + name + '.json')
        st['public_summary_matches'] = summ['correct'] == res['all']['correct'] and summ['public_archive_sha256'] == sha(X + 'zips/' + name + '.zip') and summ['completed_updates'] == st['updates']
        A.show(name, st)
        normal = [r['id'] for r in raw if r['finish_reason'] != 'length']
        print('      re-score: mine %d  theirs %d  reported %d  disagreements %d (non-numeric answers %d) | accuracy %.2f | among outputs that ended normally %.2f | loops reported %d | train %.0f s, %.3f s per update' % (
            sum(mine.values()), sum(theirs.values()), res['all']['correct'], len(dis), nn, 100 * sum(mine.values()) / len(mine),
            100 * sum(mine[i] for i in normal) / len(normal), term['all']['loop_count'], tt['wall_seconds'], tt['wall_seconds'] / st['updates']))
        if dis: print('      disagreements:', dis[:8])
        st.update(my_correct=sum(mine.values()), their_correct=sum(theirs.values()), disagreements=len(dis), accuracy=round(100 * sum(mine.values()) / len(mine), 2))
        report['packets'][name] = st
    ids = sorted(D[512, 1])
    # references: main grid on the original platform, and the B0 replay on this machine
    R = {}
    for tag, n in (('main-grid P (original platform)', refP), ('main-grid L (original platform)', refL), ('main-grid P (B0 replay, this machine)', 'b0_gsm8k_P_evidence'), ('main-grid L (B0 replay, this machine)', 'b0_gsm8k_L_evidence')):
        mine, theirs, dis, _ = A.rescore_gsm(n, rows(X + n + '/evaluation/generation/raw.jsonl'), rows(X + n + '/evaluation/inputs.jsonl')); R[tag] = mine
        print('  reference %-40s my re-score %d, disagreements with its labels %d, accuracy %.2f' % (tag, sum(mine.values()), len(dis), 100 * sum(mine.values()) / len(mine)))
    acc = {k: 100 * sum(v.values()) / len(v) for k, v in D.items()}
    fc = J(X + 'D1_FORECAST_G2.json'); b = (acc[4096, 1] - acc[512, 1]) / 3
    f16, f65 = acc[4096, 1] + 2 * b, acc[4096, 1] + 4 * b
    anchors_ok = all(fc['anchors'][str(P)]['correct'] == sum(OFF[P, 1].values()) and fc['anchors'][str(P)]['labels_sha256'] == sha(X + name_of(P, 1) + '/scores/labels.jsonl') for P in (512, 4096))
    print('\n  D-1: anchors in the frozen file match the two packets: %s | b = %.4f pp per doubling (frozen %.4f)' % (anchors_ok, b, fc['b_pp_per_doubling']))
    print('  D-1: forecast 16,384 = %.2f (frozen %.2f), observed %.2f, error %+.2f, band +-%s | "no further gain" forecast %.2f, error %+.2f' % (
        f16, fc['linear_prediction_pct']['16384'], acc[16384, 1], acc[16384, 1] - f16, fc['registered_half_band_pp'], acc[4096, 1], acc[16384, 1] - acc[4096, 1]))
    print('  D-1: forecast 65,536 = %.2f (frozen %.2f), observed %.2f, error %+.2f, band +-%s | "no further gain" forecast %.2f, error %+.2f | forecast frozen at %s' % (
        f65, fc['linear_prediction_pct']['65536'], acc[65536, 1], acc[65536, 1] - f65, fc['registered_half_band_pp'], acc[4096, 1], acc[65536, 1] - acc[4096, 1], fc['frozen_utc']))
    print('  per-doubling gain: 512->4096 %.2f | 4096->16384 %.2f | 16384->65536 %.2f | 512->65536 %.2f' % (
        (acc[4096, 1] - acc[512, 1]) / 3, (acc[16384, 1] - acc[4096, 1]) / 2, (acc[65536, 1] - acc[16384, 1]) / 2, (acc[65536, 1] - acc[512, 1]) / 7))
    report['forecast'] = dict(anchors_ok=anchors_ok, b=round(b, 4), forecast_16384=round(f16, 2), observed_16384=round(acc[16384, 1], 2), error_16384=round(acc[16384, 1] - f16, 2),
                              flat_error_16384=round(acc[16384, 1] - acc[4096, 1], 2), forecast_65536=round(f65, 2), observed_65536=round(acc[65536, 1], 2),
                              error_65536=round(acc[65536, 1] - f65, 2), flat_error_65536=round(acc[65536, 1] - acc[4096, 1], 2), frozen_utc=fc['frozen_utc'])
    # formula v1, group C (amendment 8 coefficients): descriptive
    a_, b_, c_ = 66.79, 1.23, 0.04
    print('  formula v1, group C (frozen in amendment 8), descriptive:')
    for P, K in CELLS:
        pred = a_ + b_ * np.log2(P / 512) + c_ * np.log2(K)
        print('     (%d,%d,2): predicted %.2f, observed %.2f, error %+.2f' % (P, K, pred, acc[P, K], acc[P, K] - pred))
    C = {'D-2 augmented 4096 - main-grid P (original platform)': (D[4096, 1], R['main-grid P (original platform)']),
         'D-3 (8192,2) - (16384,1)': (D[8192, 2], D[16384, 1]),
         'augmented 4096 - main-grid P (B0 replay)': (D[4096, 1], R['main-grid P (B0 replay, this machine)']),
         'augmented 512 - main-grid L (original platform)': (D[512, 1], R['main-grid L (original platform)']),
         'augmented 512 - main-grid L (B0 replay)': (D[512, 1], R['main-grid L (B0 replay, this machine)']),
         '4096 - 512': (D[4096, 1], D[512, 1]), '16384 - 4096': (D[16384, 1], D[4096, 1]), '16384 - 512': (D[16384, 1], D[512, 1]),
         '(8192,2) - 4096': (D[8192, 2], D[4096, 1]), '(8192,2) - 512': (D[8192, 2], D[512, 1]),
         '65536 - 16384': (D[65536, 1], D[16384, 1]), '65536 - 4096': (D[65536, 1], D[4096, 1]), '65536 - 512': (D[65536, 1], D[512, 1]),
         '65536 - (8192,2)': (D[65536, 1], D[8192, 2])}
    print()
    for k, (x, y) in C.items():
        c = A.contrast(x, y, ids); report['contrasts'][k] = c
        print('  %-52s %+6.2f [%+6.2f, %+6.2f]  only-first %3d only-second %3d' % (k, c['delta'], c['lo'], c['hi'], c['only_first'], c['only_second']))
    if THEIRS:
        t = J(THEIRS); ok = True
        print('\n  comparison with the execution-side analysis file:')
        for (P, K) in CELLS:
            e = t['endpoints'][f'p{P}_k{K}_e2']; same = e['correct'] == sum(D[P, K].values()) and e['completed_updates'] == report['packets'][name_of(P, K)]['updates']
            ok &= same; print('     endpoint (%d,%d,2): correct and updates agree: %s' % (P, K, same))
        pairs = [('D-2 augmented 4096 - main-grid P (original platform)', t['D-2']['contrast']), ('D-3 (8192,2) - (16384,1)', t['D-3']['contrast']),
                 ('16384 - 4096', t['additional_paired_contrasts']['16384_minus_4096']), ('16384 - 512', t['additional_paired_contrasts']['16384_minus_512'])]
        for k, c in pairs:
            m = report['contrasts'][k]; same = (round(c['delta_pp'], 2), round(c['lower95_pp'], 2), round(c['upper95_pp'], 2)) == (m['delta'], m['lo'], m['hi'])
            ok &= same; print('     %-52s agree to 0.01: %s' % (k, same))
        for p, f, o in (('16384', f16, acc[16384, 1]), ('65536', f65, acc[65536, 1])):
            x = t['D-1']['targets'][p]; same = abs(x['linear_prediction_pct'] - f) < 1e-9 and abs(x['observed_pct'] - o) < 1e-9 and abs(x['flat_absolute_error_pp'] - abs(o - acc[4096, 1])) < 1e-9 and x['hit'] == (abs(o - f) <= 4)
            ok &= same; print('     D-1 at %s: forecast, observed, flat error and hit agree: %s' % (p, same))
        ok &= t['D-2']['passed'] == (abs(report['contrasts'][pairs[0][0]]['delta']) <= 3) and t['D-3']['passed'] is True
        print('     all agree:', ok); report['execution_analysis_agrees'] = bool(ok)
    json.dump(report, open(X + 'AUDIT_DG2_FULL.json', 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
