"""Independent audit of the 24 overnight endpoints (G1, S1, H1 at seed 17; B1 at seed 29; D-M1 at seed 17).

Usage: python audit_a11_overnight.py PACKETS_DIR PATH/audit_a11_min.py [gsm|math|all]
  PACKETS_DIR holds the 24 unpacked packets, zips/ with archives and public summaries, INDEX.json, the execution-side analysis
  files as CODEX_*.json, MAIN_DATA.json, STATS.json, B1_MANIFEST.json, li_math_vendor.py, the seed-17 B1 packets, and the
  main-grid reference packets ref_tier1_<model>_<task>_s17_v1_<arm>.
Shared functions come from audit_a11_min.py. MATH equivalence uses the math-verify library with my own answer extraction.
"""
import importlib.util, json, math, os, sys, zipfile
packets, lib = sys.argv[1], sys.argv[2]
STAGE = sys.argv[3] if len(sys.argv) > 3 else 'all'
sys.argv = [lib, packets, 'none']
spec = importlib.util.spec_from_file_location('a11min', lib); A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
import numpy as np
X, J, sha, rows = A.X, A.J, A.sha, A.rows
INDEX = {e['endpoint']: e for e in J(X + 'INDEX.json')['endpoints']}
FAM = {'llama_base': 'llama3', 'llama_instruct': 'llama3', 'qwen_instruct': 'qwen'}


def checks(name, kind, P, K, E, model, task, data_sha, protocol='omi2', lr=1e-5, seed=17, attempt=1, device=0):
    st, raw, inp = A.structure(name, kind, P, K, E, FAM[model], task, data_sha, protocol=protocol, lr=lr)
    d = X + name + '/'
    if seed != 17:
        st['recipe_ok'] = st.get('recipe_diff') == {'seed': seed, 'data_seed': seed}
        if st['recipe_ok']: st['recipe_diff'] = {}
    man = J(d + 'training/MANIFEST.json'); res = J(d + 'RESULTS.json'); labs = rows(d + 'scores/labels.jsonl')
    key = 'correct' if protocol == 'omi2' else 'correct_exact_or_math_verify'
    reported = res['full_primary']['correct'] if 'full_primary' in res else res['all']['correct']
    st['run_id_ok'] = man['run_id'] == name.replace('_greedy_v1', '') and man['run_id'].endswith(f'_s{seed}_v{attempt}')
    st['results_match_labels'] = reported == sum(bool(l[key]) for l in labs) and len(labs) == len(raw)
    term = J(d + 'TERMINATION.json')
    st['termination_hashes_bound'] = term['raw_sha256'] == sha(d + 'evaluation/generation/raw.jsonl') and term['labels_sha256'] == sha(d + 'scores/labels.jsonl')
    st['cap_count_matches'] = term['all']['length_cap_count'] == st['length_capped']
    summ = J(X + 'zips/' + name + '.json')
    st['public_summary_matches'] = summ['correct'] == reported and summ['public_archive_sha256'] == sha(X + 'zips/' + name + '.zip') and summ['completed_updates'] == st['updates']
    st['index_matches'] = INDEX[name]['correct'] == reported and INDEX[name]['total'] == len(raw) and INDEX[name]['public_sha256'] == summ['public_archive_sha256']
    tr = J(d + 'evaluation/TRANSPORT.json'); tt = J(d + 'training/TIMING.json'); te = J(d + 'evaluation/TIMING.json')
    st['registered_device'] = tr['physical_index'] == device == tt['device_index'] == te['device_index']
    st['train_seconds'] = round(tt['wall_seconds'], 1); st['reported'] = reported
    return st, raw, inp, {l['id']: bool(l[key]) for l in labs}


def term_stats(raw, lab):
    normal = [r['id'] for r in raw if r['finish_reason'] != 'length']
    return dict(capped=len(raw) - len(normal), normal_accuracy=round(100 * sum(lab[i] for i in normal) / len(normal), 2), mean_tokens=round(sum(len(r['token_ids']) for r in raw) / len(raw), 1))


def ref_gsm(name):
    mine, theirs, dis, _ = A.rescore_gsm(name, rows(X + name + '/evaluation/generation/raw.jsonl'), rows(X + name + '/evaluation/inputs.jsonl'))
    print('  reference %-46s my re-score %d, official %d, disagreements %d' % (name, sum(mine.values()), sum(theirs.values()), len(dis)))
    return theirs


def pc(tag, a, b, ids, store):
    c = A.contrast(a, b, ids); store[tag] = c
    print('  %-58s %+6.2f [%+6.2f, %+6.2f]' % (tag, c['delta'], c['lo'], c['hi'])); return c


def same(c, t):
    return (c['delta'], c['lo'], c['hi']) == (round(t['delta_pp'], 2), round(t['lower95_pp'], 2), round(t['upper95_pp'], 2))


def gsm_packet(name, kind, P, K, E, model, data_sha, report, **kw):
    st, raw, inp, lab = checks(name, kind, P, K, E, model, 'gsm8k', data_sha, **kw)
    mine, theirs, dis, nn = A.rescore_gsm(name, raw, inp)
    st.update(my_correct=sum(mine.values()), their_correct=sum(theirs.values()), disagreements=len(dis), accuracy=round(100 * sum(theirs.values()) / len(theirs), 2), **term_stats(raw, theirs))
    A.show(name, st)
    print('      re-score: mine %d official %d disagreements %d | accuracy %.2f | capped %d | first-step loss %.4f' % (st['my_correct'], st['their_correct'], len(dis), st['accuracy'], st['capped'],
          [h for h in J(X + name + '/training/checkpoint/trainer_state.json')['log_history'] if 'loss' in h][0]['loss']))
    report['packets'][name] = st
    return theirs


def run_gsm():
    report = {'packets': {}, 'g1': {}, 's1': {}, 'h1': {}}
    main = J(X + 'MAIN_DATA.json')['tasks']['gsm8k']
    # ---------------- G1
    print('\n[G1] Llama-3.2-1B base x GSM8K, intermediate P x K cells, seed 17')
    Pfile = [json.loads(l) for l in open(X + 'ref_tier1_llama_base_gsm8k_s17_v1_P/training/inputs/examples.jsonl')]
    order = [r['parent_id'] for r in Pfile]; G = {}
    frozen = {(1024, 2): (24.12, 26.11, 26.05), (1024, 8): (30.22, 36.19, 31.69), (2048, 4): (32.21, 36.19, 34.60), (2048, 8): (35.26, 41.23, 37.42)}
    for (P, K) in frozen:
        name = f'a11_g1_llama_base_gsm8k_p{P}_k{K}_e2_s17_v1_greedy_v1'
        G[P, K] = gsm_packet(name, 'g1', P, K, 2, 'llama_base', main[f'p{P}_k{K}.jsonl']['sha256'], report)
        ex = [json.loads(l) for l in open(X + name + '/training/inputs/examples.jsonl')]
        parents = list(dict.fromkeys(r['parent_id'] for r in ex)); per = {}
        for r in ex: per.setdefault(r['parent_id'], []).append(r['solution'])
        nested = parents == order[:P] and all(len(v) == K and len(set(v)) == K for v in per.values()) and all(per[r['parent_id']][0] == r['solution'] for r in Pfile[:P])
        report['packets'][name]['nested_in_P_file_first_solution_shared'] = bool(nested)
        print('      first %d problems of the P file, %d distinct solutions each, first solution shared with the P file: %s' % (P, K, nested))
    ids = sorted(G[1024, 2]); acc = {k: 100 * sum(v.values()) / len(v) for k, v in G.items()}
    names = ('first formula', 'new solution = new problem', 'second formula'); err = {n: [] for n in names}
    for k in frozen:
        for n, p in zip(names, frozen[k]): err[n].append(acc[k] - p)
        print('  (%d,%d,2): observed %.2f | errors: first %+.2f, solution=problem %+.2f, second %+.2f' % (*k, acc[k], *(acc[k] - p for p in frozen[k])))
    rmse = {n: math.sqrt(sum(e * e for e in v) / 4) for n, v in err.items()}; mae = {n: sum(map(abs, v)) / 4 for n, v in err.items()}; within = {n: sum(abs(e) <= 4 for e in v) for n, v in err.items()}
    g1a = within['second formula'] == 4; g1b = rmse['second formula'] == min(rmse.values())
    for n in names: print('  %-28s MAE %.2f RMSE %.2f within +-4: %d/4' % (n, mae[n], rmse[n], within[n]))
    t = J(X + 'CODEX_G1_ANALYSIS.json')['results']; tk = dict(zip(names, ('first_formula', 'new_solution_equals_new_problem', 'second_formula')))
    agree = all(abs(t['predictors'][tk[n]]['rmse_pp'] - rmse[n]) < 1e-4 and t['predictors'][tk[n]]['within_4pp'] == within[n] for n in names) and t['G1-a'] == g1a and t['G1-b'] == g1b
    print('  G1-a %s | G1-b %s | execution-side analysis agrees: %s' % (g1a, g1b, agree))
    report['g1'] = dict(accuracy={str(k): round(v, 2) for k, v in acc.items()}, errors={n: [round(e, 2) for e in v] for n, v in err.items()}, rmse={n: round(v, 2) for n, v in rmse.items()},
                        within=within, G1a=bool(g1a), G1b=bool(g1b), agrees=bool(agree), contrasts={})
    refP = ref_gsm('ref_tier1_llama_base_gsm8k_s17_v1_P'); refL = ref_gsm('ref_tier1_llama_base_gsm8k_s17_v1_L')
    dg = lambda s: {l['id']: bool(l['correct']) for l in rows(X + f'a11_d_g1_llama_base_gsm8k_{s}_e2_s17_v1_greedy_v1/scores/labels.jsonl')}
    C = report['g1']['contrasts']
    pc('(2048,4) - (1024,8)   [8,192 examples each]', G[2048, 4], G[1024, 8], ids, C)
    pc('(2048,8) - (2048,4)   [doubling solutions at 2,048]', G[2048, 8], G[2048, 4], ids, C)
    pc('(1024,8) - (1024,2)   [4x solutions at 1,024]', G[1024, 8], G[1024, 2], ids, C)
    pc('(2048,8) - main-grid P (4096,1)   [4x examples]', G[2048, 8], refP, ids, C)
    pc('(2048,8) - augmented (16384,1)   [16,384 examples each]', G[2048, 8], dg('p16384_k1'), ids, C)
    pc('(2048,8) - augmented (8192,2)   [16,384 examples each]', G[2048, 8], dg('p8192_k2'), ids, C)
    pc('(1024,2) - main-grid L (512,1)', G[1024, 2], refL, ids, C)
    # ---------------- S1
    print('\n[S1] redraws of the 512-problem subset, cell (512,1,2), seed 17')
    ts = J(X + 'CODEX_S1_ANALYSIS.json')['results']
    for model, refname in (('llama_base', 'ref_tier1_llama_base_gsm8k_s17_v1_L'), ('qwen_instruct', 'ref_tier1_qwen_instruct_gsm8k_s17_v1_L')):
        orig = refL if model == 'llama_base' else ref_gsm(refname)
        orig_parents = {json.loads(l)['parent_id'] for l in open(X + refname + '/training/inputs/examples.jsonl')}
        S = {'original': orig}; ov = {}; agree = True; C = {}
        for draw in (20261203, 20261204, 20261205):
            attempt = 2 if (model, draw) == ('qwen_instruct', 20261205) else 1
            name = f'a11_s1_{model}_gsm8k_p512_k1_e2_draw{draw}_s17_v{attempt}_greedy_v1'
            S[draw] = gsm_packet(name, 's1', 512, 1, 2, model, main[f's1_{draw}.jsonl']['sha256'], report, attempt=attempt)
            pr = [json.loads(l)['parent_id'] for l in open(X + name + '/training/inputs/examples.jsonl')]
            ov[draw] = len(set(pr) & orig_parents); report['packets'][name]['overlap_with_original'] = ov[draw]; report['packets'][name]['distinct_problems'] = len(set(pr))
            c = pc(f'{model} draw {draw} - original L (overlap {ov[draw]}/512)', S[draw], orig, ids, C)
            x = ts[model]['samples'][str(draw)]; agree &= same(c, x['contrast_vs_original']) and x['overlap_with_original'] == ov[draw] and x['correct'] == sum(S[draw].values())
        accs = {k: 100 * sum(v.values()) / len(v) for k, v in S.items()}; rng = max(accs.values()) - min(accs.values())
        ok = rng <= 4; agree &= abs(ts[model]['range_pp'] - rng) < 1e-4 and ts[model]['within_4pp'] == ok and ts[model]['samples']['original']['correct'] == sum(orig.values())
        print('  %s: original / three redraws = %s | range %.2f | S1 %s | execution-side analysis agrees: %s' % (model, ' / '.join('%.2f' % v for v in accs.values()), rng, ok, agree))
        report['s1'][model] = dict(accuracy={str(k): round(v, 2) for k, v in accs.items()}, range=round(rng, 2), met=bool(ok), overlap=ov, agrees=bool(agree), contrasts=C)
    # failed first attempt of the last Qwen redraw: compare its trainer log with the successful retry
    fl = [json.loads(l) for l in open(X + 'CODEX_S1_FAILED_TRAINER_LOG.jsonl') if l.strip()]; fl = [r for r in fl if 'loss' in r and 'current_steps' in r]
    ok2 = [h for h in J(X + 'a11_s1_qwen_instruct_gsm8k_p512_k1_e2_draw20261205_s17_v2_greedy_v1/training/checkpoint/trainer_state.json')['log_history'] if 'loss' in h]
    dmax = max(abs(a['loss'] - b['loss']) for a, b in zip(fl, ok2)) if len(fl) == len(ok2) else None
    print('  failed first attempt (Qwen, draw 20261205): %d logged steps; largest loss difference from the retry %s; first-step loss %.4f vs %.4f' % (len(fl), dmax, fl[0]['loss'], ok2[0]['loss']))
    report['s1']['failed_attempt'] = dict(steps=len(fl), max_loss_diff=dmax)
    # ---------------- H1
    print('\n[H1] learning rate, Llama-3.2-1B-Instruct x GSM8K, seed 17')
    H = {}; th = J(X + 'CODEX_H1_ANALYSIS.json')['results']
    for lr, tag in ((3e-6, 'lr3em06'), (3e-5, 'lr3em05')):
        for cell, P, E in (('P', 4096, 2), ('R', 512, 16)):
            name = f'a11_h1_llama_instruct_gsm8k_p{P}_k1_e{E}_{tag}_s17_v1_greedy_v1'
            H[lr, cell] = gsm_packet(name, 'h1', P, 1, E, 'llama_instruct', main[f'p{P}_k1.jsonl']['sha256'], report, lr=lr)
    R = {a: ref_gsm(f'ref_tier1_llama_instruct_gsm8k_s17_v1_{a}') for a in ('L', 'P', 'R')}
    C = {}; agree = True; met = True
    for lr, key in ((3e-6, '3e-6'), (3e-5, '3e-5')):
        c = pc(f'P - R at {key}', H[lr, 'P'], H[lr, 'R'], ids, C); ok = abs(c['delta']) >= 3 and (c['lo'] > 0 or c['hi'] < 0) and c['delta'] > 0; met &= ok
        agree &= same(c, th[key]['P_minus_R']) and th[key]['passed'] == ok
    pc('P - R at 1e-5 (main grid)', R['P'], R['R'], ids, C)
    for lr, key in ((3e-6, '3e-6'), (3e-5, '3e-5')):
        pc(f'P at {key} - P at 1e-5', H[lr, 'P'], R['P'], ids, C); pc(f'R at {key} - R at 1e-5', H[lr, 'R'], R['R'], ids, C); pc(f'R at {key} - L at 1e-5', H[lr, 'R'], R['L'], ids, C)
    print('  H1 %s | execution-side analysis agrees: %s' % (met, agree))
    for (lr, cell), v in H.items():
        st = report['packets'][f'a11_h1_llama_instruct_gsm8k_p{4096 if cell == "P" else 512}_k1_e{2 if cell == "P" else 16}_{"lr3em06" if lr == 3e-6 else "lr3em05"}_s17_v1_greedy_v1']
        print('     lr %g %s: accuracy %.2f, last-64 training loss %.4f, capped %d, mean output tokens %.0f' % (lr, cell, st['accuracy'], st['loss_last64'], st['capped'], st['mean_tokens']))
    report['h1'] = dict(met=bool(met), agrees=bool(agree), contrasts=C)
    json.dump(report, open(X + 'AUDIT_OVERNIGHT_gsm.json', 'w'), indent=1, default=str)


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
    report = {'packets': {}, 'b1': {}, 'd_m1': {}}
    stats = J(X + 'STATS.json')['tasks']['math']['files']; b1m = J(X + 'B1_MANIFEST.json')['files']
    L = {}  # name -> (raw, inp, official labels, protocol)
    print('\n[D-M1] augmented MATH ladder, Qwen2.5-1.5B-Instruct, seed 17'); DM = {}
    ref_inputs = J(X + 'ref_tier1_qwen_instruct_math_s17_v1_P/evaluation/generation/MANIFEST.json')['input_sha256']
    for P in (512, 4096, 16384, 65536):
        name = f'a11_d_m1_qwen_instruct_math_p{P}_k1_e2_s17_v1_greedy_v1'
        st, raw, inp, lab = checks(name, 'd', P, 1, 2, 'qwen_instruct', 'math', stats[f'p{P}_k1.jsonl']['sha256'], device=1)
        st['eval_inputs_equal_main_grid'] = sha(X + name + '/evaluation/inputs.jsonl') == ref_inputs
        st['d0_stats_bound'] = J(X + name + '/training/A11_BINDING.json')['d0_stats_sha256'] == sha(X + 'STATS.json')
        st.update(term_stats(raw, lab)); report['packets'][name] = st; L[name] = (raw, inp, lab, 'omi2'); DM[P] = name
    print('[B1 seed 29] Li et al. data, MATH 5,000'); B = {}
    for model in ('qwen_instruct', 'llama_instruct'):
        for cell, P, E in (('L', 512, 2), ('P', 4096, 2), ('R', 512, 16)):
            name = f'a11_b1_{model}_math_p{P}_k1_e{E}_s29_v1_greedy_v1'
            st, raw, inp, lab = checks(name, 'b1', P, 1, E, model, 'math', b1m[str(P)]['sha256'], protocol='li_release_math500', seed=29)
            s17 = f'a11_b1_{model}_math_p{P}_k1_e{E}_s17_v1_greedy_v1'
            st['same_data_and_inputs_as_seed17'] = J(X + name + '/training/MANIFEST.json')['dataset']['sha256'] == J(X + s17 + '/training/MANIFEST.json')['dataset']['sha256'] and sha(X + name + '/evaluation/inputs.jsonl') == sha(X + s17 + '/evaluation/inputs.jsonl')
            c29 = J(X + name + '/training/MANIFEST.json')['effective_config']; c17 = J(X + s17 + '/training/MANIFEST.json')['effective_config']
            st['config_differs_from_seed17_only_in_seed'] = {k for k in set(c29) | set(c17) if c29.get(k) != c17.get(k)} <= {'seed', 'data_seed', 'output_dir', 'dataset_dir'}
            st.update(term_stats(raw, lab)); report['packets'][name] = st; L[name] = (raw, inp, lab, 'li'); B[model, cell, 29] = name
            L[s17] = (rows(X + s17 + '/evaluation/generation/raw.jsonl'), rows(X + s17 + '/evaluation/inputs.jsonl'), {l['id']: bool(l['correct_exact_or_math_verify']) for l in rows(X + s17 + '/scores/labels.jsonl')}, 'li'); B[model, cell, 17] = s17
        b = f'a11_b1_{model}_math_base_s17_v1_greedy_v1'
        L[b] = (rows(X + b + '/evaluation/generation/raw.jsonl'), rows(X + b + '/evaluation/inputs.jsonl'), {l['id']: bool(l['correct_exact_or_math_verify']) for l in rows(X + b + '/scores/labels.jsonl')}, 'li'); B[model, 'base', 0] = b
    for a in ('L', 'P'):
        n = f'ref_tier1_qwen_instruct_math_s17_v1_{a}'
        L[n] = (rows(X + n + '/evaluation/generation/raw.jsonl'), rows(X + n + '/evaluation/inputs.jsonl'), {l['id']: bool(l['correct']) for l in rows(X + n + '/scores/labels.jsonl')}, 'omi2')
    new = set(DM.values()) | {v for k, v in B.items() if k[2] == 29} | {f'ref_tier1_qwen_instruct_math_s17_v1_{a}' for a in ('L', 'P')}
    pairs = set()
    for n in new:
        raw, inp, lab, proto = L[n]; gold = {r['id']: r['gold'] for r in inp}
        pairs |= {(A.last_box(r['text']), gold[r['id']]) for r in raw}
    pairs = sorted(p for p in pairs if p[0] is not None); print('  distinct (answer, gold) pairs to verify:', len(pairs))
    with Pool(2) as pool:
        verdict = dict(zip(pairs, pool.map(mv, pairs, chunksize=200)))
    sys.path.insert(0, X); import li_math_vendor
    for n in sorted(new):
        raw, inp, lab, proto = L[n]; gold = {r['id']: r['gold'] for r in inp}; dis = []; mine = 0; explained = 0
        for r in raw:
            a = A.last_box(r['text']); g = gold[r['id']]
            ok = a is not None and (verdict[(a, g)] or (proto == 'li' and a.replace(' ', '') == g.replace(' ', '')))
            mine += bool(ok)
            if bool(ok) != lab[r['id']]:
                dis.append((r['id'], a, g, lab[r['id']]))
                if proto == 'li' and lab[r['id']] and a is not None:
                    try: explained += bool(li_math_vendor.is_equiv(a, g))
                    except Exception: pass
        if n in report['packets']:
            st = report['packets'][n]; st.update(my_correct=mine, their_correct=sum(lab.values()), disagreements=len(dis), explained_by_frozen_exact_rule=explained, accuracy=round(100 * sum(lab.values()) / len(lab), 2)); A.show(n, st)
        print('      %-58s mine %4d official %4d disagreements %2d (official-correct under the frozen exact rule: %d) | accuracy %.2f' % (n, mine, sum(lab.values()), len(dis), explained, 100 * sum(lab.values()) / len(lab)))
        for x in dis[:3]: print('          ', x)
    ids = sorted(L[DM[512]][2]); lab = lambda n: L[n][2]
    # ---------------- D-M1 analysis
    print('\n[D-M1] analysis'); acc = {P: 100 * sum(lab(DM[P]).values()) / 5000 for P in DM}
    fc = J(X + 'CODEX_D1_FORECAST.json'); b = (acc[4096] - acc[512]) / 3; f16, f65 = acc[4096] + 2 * b, acc[4096] + 4 * b
    anchors = all(fc['anchors'][str(P)]['correct'] == sum(lab(DM[P]).values()) and fc['anchors'][str(P)]['labels_sha256'] == sha(X + DM[P] + '/scores/labels.jsonl') for P in (512, 4096))
    frozen_ok = abs(fc['linear_prediction_pct']['16384'] - f16) < 1e-3 and abs(fc['linear_prediction_pct']['65536'] - f65) < 1e-3 and fc['registered_half_band_pp'] == 2.5
    print('  accuracy 512 / 4096 / 16384 / 65536: %s | b = %+.4f per doubling | anchors match the frozen file: %s, frozen forecasts reproduce: %s (frozen %s)' % (' / '.join('%.2f' % acc[P] for P in DM), b, anchors, frozen_ok, fc['frozen_utc']))
    for P, f in ((16384, f16), (65536, f65)):
        print('  D-1 at %d: linear forecast %.2f, observed %.2f, error %+.2f, hit (+-2.5): %s | flat forecast %.2f, error %+.2f, inside band: %s' % (P, f, acc[P], acc[P] - f, abs(acc[P] - f) <= 2.5, acc[4096], acc[P] - acc[4096], abs(acc[P] - acc[4096]) <= 2.5))
    C = {}
    d2 = pc('D-2 augmented 4096 - main-grid P', lab(DM[4096]), lab('ref_tier1_qwen_instruct_math_s17_v1_P'), ids, C)
    mx = pc('65536 - 512', lab(DM[65536]), lab(DM[512]), ids, C)
    for a_, b_ in ((65536, 4096), (65536, 16384), (16384, 4096), (16384, 512), (4096, 512)): pc(f'{a_} - {b_}', lab(DM[a_]), lab(DM[b_]), ids, C)
    pc('augmented 512 - main-grid L', lab(DM[512]), lab('ref_tier1_qwen_instruct_math_s17_v1_L'), ids, C)
    t = J(X + 'CODEX_D_M1_ANALYSIS.json'); tt = t['D-1']['targets']
    agree = same(d2, t['D-2']['contrast']) and same(mx, t['max_minus_512']['contrast']) and all(t['endpoints'][f'p{P}_k1_e2']['correct'] == sum(lab(DM[P]).values()) for P in DM)
    agree &= tt['16384']['hit'] == (abs(acc[16384] - f16) <= 2.5) and tt['65536']['hit'] == (abs(acc[65536] - f65) <= 2.5) and t['D-2']['passed'] == (abs(d2['delta']) <= 3)
    print('  execution-side analysis agrees (endpoints, D-1 hits, D-2, 65536 - 512): %s' % agree)
    print('  truncation by ladder size:')
    for P in DM:
        s = report['packets'][DM[P]]; print('     %6d problems: capped %4d (%.1f%%), accuracy among normally ended %.2f, mean output tokens %.0f, last-64 training loss %.4f' % (P, s['capped'], s['capped'] / 50, s['normal_accuracy'], s['mean_tokens'], s['loss_last64']))
    for P in DM:
        z = zipfile.ZipFile(X + 'zips/' + DM[P] + '.zip'); dt = {i.filename: i.date_time for i in z.infolist()}
        print('     %6d problems: raw outputs written (host clock, UTC+8) %04d-%02d-%02d %02d:%02d:%02d' % (P, *dt['evaluation/generation/raw.jsonl']))
    report['d_m1'] = dict(accuracy={str(P): round(v, 2) for P, v in acc.items()}, b=round(b, 4), forecast={'16384': round(f16, 2), '65536': round(f65, 2)}, anchors_ok=bool(anchors), frozen_ok=bool(frozen_ok),
                          hit_16384=bool(abs(acc[16384] - f16) <= 2.5), hit_65536=bool(abs(acc[65536] - f65) <= 2.5), flat_error={'16384': round(acc[16384] - acc[4096], 2), '65536': round(acc[65536] - acc[4096], 2)}, contrasts=C, agrees=bool(agree))
    # ---------------- B1 seed 29 analysis
    print('\n[B1] seed 29 and two-seed means (official primary labels)'); tb = J(X + 'CODEX_B1_REPLICATION.json')['results']; agree = True
    for model in ('qwen_instruct', 'llama_instruct'):
        g = lambda cell, s: lab(B[model, cell, s]); base = lab(B[model, 'base', 0]); out = {}
        print('  %s: accuracy seed 17 / seed 29: L %.2f / %.2f, P %.2f / %.2f, R %.2f / %.2f, untrained %.2f' % (model, *(100 * sum(g(c, s).values()) / 5000 for c in 'LPR' for s in (17, 29)), 100 * sum(base.values()) / 5000))
        for tag, hi, lo in (('P-L', 'P', 'L'), ('R-L', 'R', 'L'), ('P-base', 'P', None), ('L-base', 'L', None)):
            per = {}
            for s in (17, 29):
                a_ = g(hi, s); b_ = g(lo, s) if lo else base; per[s] = np.array([float(a_[i]) - float(b_[i]) for i in ids]); c = A.contrast(a_, b_, ids); out[f'{tag} seed {s}'] = c
            d, lo95, hi95 = A.boot((per[17] + per[29]) / 2); m = dict(delta=round(d, 2), lo=round(lo95, 2), hi=round(hi95, 2)); out[f'{tag} seed mean'] = m
            same_sign = (out[f'{tag} seed 17']['delta'] > 0) == (out[f'{tag} seed 29']['delta'] > 0)
            noticeable = abs(m['delta']) >= 3 and (m['lo'] > 0 or m['hi'] < 0) and same_sign
            print('     %-7s seed 17 %+6.2f [%+6.2f, %+6.2f] | seed 29 %+6.2f [%+6.2f, %+6.2f] | mean %+6.2f [%+6.2f, %+6.2f] | same sign %s | noticeable %s' % (
                tag, *(out[f'{tag} seed 17'][k] for k in ('delta', 'lo', 'hi')), *(out[f'{tag} seed 29'][k] for k in ('delta', 'lo', 'hi')), m['delta'], m['lo'], m['hi'], same_sign, noticeable))
            if tag in tb[model]['paired_contrasts']:
                x = tb[model]['paired_contrasts'][tag]
                agree &= same(out[f'{tag} seed 17'], x['by_seed']['17']) and same(out[f'{tag} seed 29'], x['by_seed']['29']) and same(m, x['seed_mean']) and x['noticeable'] == noticeable
        agree &= all(tb[model]['scores'][c][str(s)]['full_primary']['correct'] == sum(g(c, s).values()) for c in 'LPR' for s in (17, 29))
        report['b1'][model] = out
    print('  execution-side replication file agrees (scores, per-seed and seed-mean contrasts, noticeable flags): %s' % agree); report['b1']['agrees'] = bool(agree)
    json.dump(report, open(X + 'AUDIT_OVERNIGHT_math.json', 'w'), indent=1, default=str)


if __name__ == '__main__':
    print('numpy', np.__version__)
    if STAGE in ('gsm', 'all'): run_gsm()
    if STAGE in ('math', 'all'): run_math()
