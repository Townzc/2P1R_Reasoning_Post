"""Independent audit of the eight H2 endpoints (Addendum 4, block H2): Llama-3.2-1B-Instruct x GSM8K,
L and K8 at 3e-6 / 1e-5 / 3e-5 and P, R at 1e-5, all rerun on the single A800. The four H1 endpoints
(P and R at 3e-6 and 3e-5, audited earlier) complete the twelve-cell table.

Usage: python audit_a11_h2.py PACKETS PATH/audit_a11_min.py H1_PACKETS MAIN_DATA.json ADD4_DATA.json
  PACKETS holds the eight unpacked packets, zips/ with archives, public summaries and H2_ANALYSIS.json, routing/ with the
  published receipts, and the main-grid seed-17 reference packets ref_L, ref_P, ref_K8, ref_R of this setting.
Set A11_E1_PACKETS to the folder with the unpacked E1 packets of this setting to add section 8 (same-platform epoch and
equal-budget comparisons). Every response is re-scored with my own extraction. Contrasts use the registered paired bootstrap
(10,000 resamples, PCG64 seed 20261111, numpy 2.5.4).
"""
import importlib.util, json, sys
packets, lib, H1, MAIN, ADD4 = sys.argv[1:6]
sys.argv = [lib, packets, 'none']
spec = importlib.util.spec_from_file_location('a11min', lib); A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
import numpy as np
X, J, sha, rows = A.X, A.J, A.sha, A.rows
H1 = H1.rstrip('/') + '/'
SCIENCE = '7351c9bbe051ab61687efa10514bc371eab16404'; A.SCI['a11'] = SCIENCE[:8]
REVIEW = '75b14bb61c8a34124b4f7b069d46b3e53b9710ea'; UUID = 'GPU-e6300cae-5615-6753-3742-c29004cc54de'
main = J(MAIN)['tasks']['gsm8k']; k8 = J(ADD4)['h2_k8']; CODEX = J(X + 'zips/H2_ANALYSIS.json')
SHAPE = {'L': (512, 1, 2), 'P': (4096, 1, 2), 'K8': (512, 8, 2), 'R': (512, 1, 16)}
DATA = {'L': main['p512_k1.jsonl']['sha256'], 'P': main['p4096_k1.jsonl']['sha256'], 'K8': k8['sha256'], 'R': main['p512_k1.jsonl']['sha256']}
RATES = (3e-6, 1e-5, 3e-5); tag = lambda lr: '' if lr == 1e-5 else '_lr' + format(lr, '.0e').replace('-', 'm')


def pname(arm, lr):
    P, K, E = SHAPE[arm]
    group = 'h1' if arm in ('P', 'R') and lr != 1e-5 else 'h2'
    return f'a11_{group}_llama_instruct_gsm8k_p{P}_k{K}_e{E}{tag(lr)}_s17_v1_greedy_v1'


fails = []; n_checks = 0; correct = {}; ids = None; total_rescored = 0; disagreements = []
print('== 1. Structure, provenance and re-scoring of the eight H2 packets ==')
for arm in SHAPE:
    for lr in RATES:
        name = pname(arm, lr); P, K, E = SHAPE[arm]
        if '_h1_' in name:
            raw = rows(H1 + name + '/evaluation/generation/raw.jsonl'); inp = rows(H1 + name + '/evaluation/inputs.jsonl')
            gold = {r['id']: r['gold'] for r in inp}
            correct[arm, lr] = {r['id']: A.gsm_equal(A.last_box(r['text']), gold[r['id']])[0] for r in raw}
            continue
        d = X + name + '/'
        st, raw, inp = A.structure(name, 'h2', P, K, E, 'llama3', 'gsm8k', DATA[arm], lr=lr)
        res = J(d + 'RESULTS.json'); labs = rows(d + 'scores/labels.jsonl'); term = J(d + 'TERMINATION.json'); summ = J(X + 'zips/' + name + '.json')
        gm = J(d + 'evaluation/generation/MANIFEST.json'); man = J(d + 'training/MANIFEST.json')
        ref = J(X + f'ref_{arm}/evaluation/generation/MANIFEST.json'); refman = J(X + f'ref_{arm}/training/MANIFEST.json')
        st['results_match_labels'] = res['all']['correct'] == sum(bool(l['correct']) for l in labs) and len(labs) == len(raw) == res['all']['responses'] == 1319
        st['termination_hashes_bound'] = term['raw_sha256'] == sha(d + 'evaluation/generation/raw.jsonl') and term['labels_sha256'] == sha(d + 'scores/labels.jsonl')
        st['cap_count_matches'] = term['all']['length_cap_count'] == st['length_capped'] == res['all']['length_cap_count']
        st['public_summary_matches'] = summ['result'] == res and summ['evidence_sha256'] == sha(X + 'zips/' + name + '.zip') and summ['arm'] == res['arm'] == name[4:].replace('_s17_v1_greedy_v1', '')
        st['summary_commits'] = summ['science_commit'] == SCIENCE and summ['review'] == REVIEW
        skip = {'model', 'training_run_id', 'checkpoint_manifest_sha256', 'chat_template_file', 'revision'}
        st['eval_request_equals_main_grid'] = sha(d + 'evaluation/inputs.jsonl') == ref['input_sha256'] and {k: v for k, v in gm['config'].items() if k not in skip} == {k: v for k, v in ref['config'].items() if k not in skip} and gm['chat_template_sha256'] == ref['chat_template_sha256']
        tr = J(d + 'evaluation/TRANSPORT.json'); te = J(d + 'evaluation/TIMING.json'); tt = J(d + 'training/TIMING.json'); ok = True; times = {}
        for phase in ('train', 'eval'):
            f = X + f'routing/{name}_{phase}.json'; r = J(f); times[phase] = r['started_utc']
            ok &= sha(f) == summ['phase_route_sha256'][phase] and r['physical_index'] == 0 and r['gpu_uuid'] == UUID and r['scientific_commit'] == SCIENCE and r['clean_checkout'] is True and r['code_review'] == REVIEW and r['phase'] == phase and r['arm'] == res['arm'] and r['argc'][-2:] == ['--seed', '17']
            if phase == 'eval': ok &= r['transport_sha256'] == A.TRANSPORT_SHA
        st['routing_receipts_ok'] = bool(ok) and times['train'] < times['eval']
        st['single_card_device'] = tr['physical_index'] == 0 == te['device_index'] == tt['device_index'] and tr['expected_gpu_uuid'] == UUID and UUID in te['hardware'] and UUID in tt['hardware'] and tt['success']
        st['run_id_ok'] = man['run_id'] == name.replace('_greedy_v1', '')
        st['same_base_model_as_main_grid'] = man['model']['repo'] == refman['model']['repo'] == 'meta-llama/Llama-3.2-1B-Instruct' and man['model']['revision'] == refman['model']['revision']
        c, rc = man.get('effective_config', man['config']), refman.get('effective_config', refman['config'])
        diff = {k for k in set(c) | set(rc) if c.get(k) != rc.get(k)}
        st['recipe_equals_main_grid_cell'] = diff <= ({'dataset', 'dataset_dir', 'output_dir', 'model_name_or_path', 'max_samples'} | ({'learning_rate'} if lr != 1e-5 else set()))
        st['training_file_equals_main_grid_file'] = sha(d + 'training/inputs/examples.jsonl') == sha(X + f'ref_{arm}/training/inputs/examples.jsonl') == DATA[arm]
        st['checkpoint_manifest_in_summary'] = summ['checkpoint_manifest_sha256'] == sha(d + 'training/CHECKPOINT_FILES.json')
        mine, theirs, dis, nonnum = A.rescore_gsm(name, raw, inp); total_rescored += len(raw); disagreements += [(name, x) for x in dis]
        st['rescore_total_matches'] = sum(mine.values()) == res['all']['correct'] or len(dis) > 0
        correct[arm, lr] = mine; ids = [r['id'] for r in raw]
        flags = {k: v for k, v in st.items() if isinstance(v, bool)}; n_checks += len(flags); fails += [(name, k) for k, v in flags.items() if not v]
        A.show(name, st)
        print('      recipe keys that differ from the main-grid cell:', sorted(diff), '| train s', round(tt['wall_seconds']), '| rescored', sum(mine.values()), 'reported', res['all']['correct'], '| disagreements', len(dis))
print('checks passed: %d of %d; failures: %s' % (n_checks - len(fails), n_checks, fails or 'none'))
print('responses re-scored: %d; label disagreements: %d %s' % (total_rescored, len(disagreements), disagreements[:5]))
assert all(set(v) == set(ids) for v in correct.values())

print('\n== 2. Twelve-cell table (my scoring), accuracy % ==')
acc = {k: 100 * sum(v.values()) / len(v) for k, v in correct.items()}
print('  arm | ' + ' | '.join('%g' % lr for lr in RATES))
for arm in SHAPE:
    print('  %-3s | ' % arm + ' | '.join('%.2f (%d)' % (acc[arm, lr], sum(correct[arm, lr].values())) for lr in RATES))
cx_ok = True
for arm in SHAPE:
    for lr in RATES:
        e = CODEX['endpoints'][arm]
        row = e.get('%g' % lr) or e.get(format(lr, '.0e').replace('e-0', 'e-0')) or e.get(str(lr))
        if row is None:
            cx_ok = None; continue
        got = row.get('correct') if isinstance(row, dict) else None
        cx_ok = cx_ok and (got == sum(correct[arm, lr].values()))
print('execution-side per-cell correct counts equal mine:', cx_ok, '| keys seen:', list(CODEX['endpoints']['L'].keys())[:6])

print('\n== 3. Same-rate contrasts (pp, 95% interval) ==')
PAIRS = (('P', 'L'), ('P', 'K8'), ('P', 'R'), ('L', 'R'), ('K8', 'R'))
mine_same = {}
for lr in RATES:
    for a, b in PAIRS:
        c = A.contrast(correct[a, lr], correct[b, lr], ids); mine_same[lr, a, b] = c
        cx = CODEX['same_rate_contrasts'][[k for k in CODEX['same_rate_contrasts'] if float(k) == lr][0]][f'{a}_minus_{b}']
        agree = abs(cx['delta_pp'] - c['delta']) < 0.006 and abs(cx['lower95_pp'] - c['lo']) < 0.006 and abs(cx['upper95_pp'] - c['hi']) < 0.006
        print('  %g  %-2s - %-2s  %+6.2f [%+6.2f, %+6.2f]  execution side equal: %s' % (lr, a, b, c['delta'], c['lo'], c['hi'], agree))

print('\n== 4. Cross-fitted learning-rate selection (odd / even positions; ties to the smaller rate) ==')
pos = {q: i + 1 for i, q in enumerate(ids)}; odd = [q for q in ids if pos[q] % 2 == 1]; even = [q for q in ids if pos[q] % 2 == 0]
best = lambda arm, part: max(RATES, key=lambda lr: (sum(correct[arm, lr][q] for q in part), -lr))
cf = {}; sel = {}
for arm in SHAPE:
    so, se = best(arm, odd), best(arm, even); sel[arm] = (so, se)
    cf[arm] = {q: correct[arm, (se if pos[q] % 2 == 1 else so)][q] for q in ids}
    cxs = CODEX['crossfit_selections'][arm]
    print('  %-3s selected on odd -> even: %g; on even -> odd: %g; cross-fitted accuracy %.2f%%; full-test best %g; execution side equal: %s' % (
        arm, so, se, 100 * sum(cf[arm].values()) / len(ids), best(arm, ids), (cxs['selected_on_odd_applied_to_even'], cxs['selected_on_even_applied_to_odd']) == (so, se) and (len(odd), len(even)) == (cxs['odd_questions'], cxs['even_questions'])))
for a, b in PAIRS:
    c = A.contrast(cf[a], cf[b], ids); cx = CODEX['crossfit_contrasts'][f'{a}_minus_{b}']
    agree = abs(cx['delta_pp'] - c['delta']) < 0.006 and abs(cx['lower95_pp'] - c['lo']) < 0.006 and abs(cx['upper95_pp'] - c['hi']) < 0.006
    print('  cross-fitted %-2s - %-2s  %+6.2f [%+6.2f, %+6.2f]  noticeable: %s  inside +-3: %s  execution side equal: %s' % (a, b, c['delta'], c['lo'], c['hi'], abs(c['delta']) >= 3 and (c['lo'] > 0 or c['hi'] < 0), c['lo'] > -3 and c['hi'] < 3, agree))

print('\n== 5. A800 minus original platform at 1e-5 (same data, same seed) ==')
old = {}
for arm in SHAPE:
    raw = rows(X + f'ref_{arm}/evaluation/generation/raw.jsonl'); gold = {r['id']: r['gold'] for r in rows(X + f'ref_{arm}/evaluation/inputs.jsonl')}
    old[arm] = {r['id']: A.gsm_equal(A.last_box(r['text']), gold[r['id']])[0] for r in raw}
    c = A.contrast(correct[arm, 1e-5], old[arm], ids); cx = CODEX['new_minus_old_at_1e-5'][arm]
    print('  %-3s A800 %.2f  original %.2f  diff %+5.2f [%+5.2f, %+5.2f]  changed questions %d  execution side equal: %s' % (
        arm, acc[arm, 1e-5], 100 * sum(old[arm].values()) / len(ids), c['delta'], c['lo'], c['hi'], c['only_first'] + c['only_second'], abs(cx['delta_pp'] - c['delta']) < 0.006))

print('\n== 6. Registered predictions (Addendum 4) ==')
h2a = all(abs(acc[arm, 1e-5] - 100 * sum(old[arm].values()) / len(ids)) <= 2.0 for arm in SHAPE)
h2b = acc['R', 3e-6] >= acc['L', 3e-6]
c = mine_same[3e-5, 'L', 'R']; h2c = c['delta'] >= 3 and c['lo'] > 0
c = A.contrast(cf['P'], cf['R'], ids); h2d = c['delta'] >= 3 and c['lo'] > 0
c = A.contrast(cf['P'], cf['K8'], ids); h2e = c['delta'] >= 3 and c['lo'] > 0
verdict = {'H2-a': h2a, 'H2-b': h2b, 'H2-c': h2c, 'H2-d': h2d, 'H2-e': h2e}
print('  mine:', verdict, '| execution side:', CODEX['predictions'], '| equal:', verdict == CODEX['predictions'])

print('\n== 7. Descriptive: termination and output length per cell ==')
for arm in SHAPE:
    for lr in RATES:
        name = pname(arm, lr); base = (H1 if '_h1_' in name else X) + name
        raw = rows(base + '/evaluation/generation/raw.jsonl'); cap = sum(r['finish_reason'] == 'length' for r in raw); nobox = sum(A.last_box(r['text']) is None for r in raw)
        fin = [r for r in raw if r['finish_reason'] != 'length']; cr = correct[arm, lr]
        print('  %-3s %g  at limit %3d  no box %3d  accuracy among finished %.2f%%  mean tokens %.0f' % (arm, lr, cap, nobox, 100 * sum(cr[r['id']] for r in fin) / len(fin), sum(len(r['token_ids']) for r in raw) / len(raw)))
json.dump({'accuracy_pct': {f'{a}@{lr:g}': round(v, 4) for (a, lr), v in acc.items()}, 'selected': {a: list(v) for a, v in sel.items()}, 'predictions': verdict,
           'checks': n_checks, 'failed': fails, 'rescored': total_rescored, 'label_disagreements': len(disagreements)}, open(X + 'AUDIT_H2.json', 'w'), indent=1)


import os
E1 = os.environ.get('A11_E1_PACKETS')
if E1:
    print('\n== 8. Same-platform E1 comparisons with the H2 endpoints at 1e-5 ==')
    E1 = E1.rstrip('/') + '/'
    def e1(P, E):
        n = f'a11_e1_llama_instruct_gsm8k_p{P}_k1_e{E}_s17_v1_greedy_v1'; raw = rows(E1 + n + '/evaluation/generation/raw.jsonl'); gold = {r['id']: r['gold'] for r in rows(E1 + n + '/evaluation/inputs.jsonl')}
        return {r['id']: A.gsm_equal(A.last_box(r['text']), gold[r['id']])[0] for r in raw}
    L, Pc, R = correct['L', 1e-5], correct['P', 1e-5], correct['R', 1e-5]
    cx = CODEX['new_platform_E1_comparisons']
    for E in (1, 4, 8):
        v = e1(512, E); c = A.contrast(v, L, ids); print('  %2d epochs  %d/1319 %.2f%%  minus 2 epochs %+5.2f [%+5.2f, %+5.2f]' % (E, sum(v.values()), 100 * sum(v.values()) / 1319, c['delta'], c['lo'], c['hi']))
    c = A.contrast(R, L, ids); print('  16 epochs  %d/1319 %.2f%%  minus 2 epochs %+5.2f [%+5.2f, %+5.2f]' % (sum(R.values()), 100 * sum(R.values()) / 1319, c['delta'], c['lo'], c['hi']))
    line = [('4096', Pc), ('2048', e1(2048, 4)), ('1024', e1(1024, 8)), ('512', R)]
    for (na, a), (nb, b) in zip(line[1:], line[:-1]):
        c = A.contrast(a, b, ids); print('  equal budget %5s problems %.2f%%  minus preceding %+5.2f [%+5.2f, %+5.2f]' % (na, 100 * sum(a.values()) / 1319, c['delta'], c['lo'], c['hi']))
    c = A.contrast(e1(2048, 4), L, ids); print('  (2048,1,4) - L  %+5.2f [%+5.2f, %+5.2f]' % (c['delta'], c['lo'], c['hi']))
    c = A.contrast(e1(512, 16), R, ids); print("  E1 R' - H2 R   %+5.2f [%+5.2f, %+5.2f]" % (c['delta'], c['lo'], c['hi']))
    print('  execution side keys:', {k: (v if not isinstance(v, (dict, list)) else '...') for k, v in cx.items()})
    print('  execution side epoch table:', json.dumps(cx['fixed_512_epochs_accuracy_pct'])[:300]); print('  execution side equal budget:', json.dumps(cx['equal_budget_accuracy_pct'])[:300])
