"""Independent audit of the twelve E1 endpoints (epoch series, equal-budget series, repeat run with loss recording), seed 17.

Usage: python audit_a11_e1.py PACKETS_DIR PATH/audit_a11_min.py [gsm8k|math|all]
  PACKETS_DIR holds the twelve unpacked E1 packets, the six main-grid reference packets ref_tier1_<model>_<task>_s17_v1_{L,P,R},
  MAIN_DATA.json (frozen index of main-grid data files) and the execution-side analysis as CODEX_E1_ANALYSIS.json.
Shared functions come from audit_a11_min.py. MATH equivalence uses the math-verify library with my own answer extraction.
"""
import hashlib, importlib.util, itertools, json, math, os, sys
packets, lib = sys.argv[1], sys.argv[2]
STAGE = sys.argv[3] if len(sys.argv) > 3 else 'all'
sys.argv = [lib, packets, 'none']
spec = importlib.util.spec_from_file_location('a11min', lib); A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
import numpy as np
X, J, sha, rows = A.X, A.J, A.sha, A.rows
SET = {'gsm8k': ('llama_instruct', 'llama3', 'meta-llama/Llama-3.2-1B-Instruct'), 'math': ('qwen_instruct', 'qwen', 'Qwen/Qwen2.5-1.5B-Instruct')}
CELLS = ((512, 1), (512, 4), (512, 8), (512, 16), (2048, 4), (1024, 8))
EVAL_KEYS = {'do_eval', 'eval_strategy', 'eval_on_start', 'eval_dataset', 'per_device_eval_batch_size', 'prediction_loss_only'}


def name_of(task, P, E):
    return f'a11_e1_{SET[task][0]}_{task}_p{P}_k1_e{E}_s17_v1_greedy_v1'


def ref_of(task, arm):
    return f'ref_tier1_{SET[task][0]}_{task}_s17_v1_{arm}'


def cfg_of(man):
    return man.get('effective_config') or man['config']


def provenance(task):
    model, fam, repo = SET[task]; main = J(X + 'MAIN_DATA.json')['tasks'][task]; out = {}
    refman = J(X + ref_of(task, 'L') + '/training/MANIFEST.json'); refcfg = cfg_of(refman)
    refgm = J(X + ref_of(task, 'L') + '/evaluation/generation/MANIFEST.json')
    Prows = [json.loads(l)['parent_id'] for l in open(X + ref_of(task, 'P') + '/training/inputs/examples.jsonl')]
    for arm, P in (('L', 512), ('R', 512), ('P', 4096)):
        ok = sha(X + ref_of(task, arm) + '/training/inputs/examples.jsonl') == main[f'p{P}_k1.jsonl']['sha256']
        print('  main-grid %s training file equals the frozen p%d_k1 file: %s' % (arm, P, ok))
    for P, E in CELLS:
        name = name_of(task, P, E); d = X + name + '/'
        st, raw, inp = A.structure(name, 'e1', P, 1, E, fam, task, main[f'p{P}_k1.jsonl']['sha256'])
        man = J(d + 'training/MANIFEST.json'); c = cfg_of(man); gm = J(d + 'evaluation/generation/MANIFEST.json'); cfg = gm['config']
        st['student_ok'] = c['model_name_or_path'] == repo == refcfg['model_name_or_path'] and c.get('model_revision') == refcfg.get('model_revision') == cfg.get('revision')
        vary = ('dataset_dir', 'output_dir', 'num_train_epochs', 'max_samples', 'dataset')
        diff = {k: (refcfg.get(k), c.get(k)) for k in set(refcfg) | set(c) if k not in vary and k not in EVAL_KEYS and refcfg.get(k) != c.get(k)}
        st['train_config_equals_main_grid'] = not diff
        if diff: print('      training config differs from main-grid L:', diff)
        extra = {k for k in c if k in EVAL_KEYS and c.get(k) != refcfg.get(k)}
        loss_run = os.path.exists(d + 'training/NLL.json')
        st['loss_recording_only_in_repeat_run'] = (loss_run == (P == 512 and E == 16)) and ((EVAL_KEYS - {'per_device_eval_batch_size'} <= extra <= EVAL_KEYS) if loss_run else not extra)
        if extra and not loss_run: print('      unexpected evaluation keys:', {k: c[k] for k in extra})
        st['eval_inputs_equal_main_grid'] = sha(d + 'evaluation/inputs.jsonl') == refgm['input_sha256']
        skip = ('model', 'chat_template_file', 'training_run_id', 'checkpoint_manifest_sha256')
        ediff = {k: (refgm['config'].get(k), cfg.get(k)) for k in set(refgm['config']) | set(cfg) if k not in skip and refgm['config'].get(k) != cfg.get(k)}
        st['eval_config_equals_main_grid'] = not ediff
        if ediff: print('      evaluation config differs from main-grid L:', ediff)
        st['chat_template_equals_main_grid'] = gm.get('chat_template_sha256') == refgm.get('chat_template_sha256') and gm.get('stop_token_ids') == refgm.get('stop_token_ids')
        ids = [json.loads(l)['parent_id'] for l in open(d + 'training/inputs/examples.jsonl')]
        st['rows_are_prefix_of_P_file'] = ids == Prows[:P] and len(set(ids)) == P
        res = J(d + 'RESULTS.json'); term = J(d + 'TERMINATION.json'); labs = rows(d + 'scores/labels.jsonl')
        st['results_match_labels'] = res['all']['correct'] == sum(bool(l['correct']) for l in labs) == term['all']['correct'] and res['all']['responses'] == len(raw) == len(labs)
        st['cap_count_matches'] = term['all']['length_cap_count'] == st['length_capped']
        st['termination_hashes_bound'] = term['raw_sha256'] == sha(d + 'evaluation/generation/raw.jsonl') and term['labels_sha256'] == sha(d + 'scores/labels.jsonl')
        summ = J(X + 'zips/' + name + '.json')
        st['public_summary_matches'] = summ['correct'] == res['all']['correct'] and summ['public_archive_sha256'] == sha(X + 'zips/' + name + '.zip') and summ['completed_updates'] == st['updates']
        hist = [h for h in J(d + 'training/checkpoint/trainer_state.json')['log_history'] if 'loss' in h]
        st['first_step_loss'] = round(hist[0]['loss'], 4); st['loops'] = term['all']['loop_count']
        st['train_seconds'] = round(J(d + 'training/TIMING.json')['wall_seconds'], 1)
        A.show(name, st)
        out[P, E] = (st, raw, inp)
    f = {a: round([h for h in J(X + ref_of(task, a) + '/training/checkpoint/trainer_state.json')['log_history'] if 'loss' in h][0]['loss'], 4) for a in ('L', 'R', 'P')}
    print('  first-step training loss (same first batch expected for all 512-problem runs): new runs', {k: v[0]['first_step_loss'] for k, v in out.items()}, '| main grid', f)
    return out


def nll_check(task, theirs):
    name = name_of(task, 512, 16); d = X + name + '/'
    st = J(d + 'training/checkpoint/trainer_state.json'); b = J(d + 'training/NLL_BUCKETS.json'); curve = J(d + 'training/NLL.json')
    ev = {}
    for h in st['log_history']:
        for k, v in h.items():
            if k.startswith('eval_') and k.endswith('_loss'):
                assert ev.setdefault((h['step'], k[5:-5]), v) == v
    steps = sorted({s for s, _ in ev}); res = {}
    res['evaluations_at_start_and_each_epoch'] = steps == list(range(0, 1025, 64)) and all((s, k) in ev for s in steps for k in b)
    res['bucket_names_consistent'] = all(int(k.split('_t')[1]) * v['rows'] == v['target_tokens'] and k.startswith(v['group'] + '_t') for k, v in b.items())
    res['rows'] = {g: sum(v['rows'] for v in b.values() if v['group'] == g) for g in ('train', 'held')}
    res['target_tokens'] = {g: sum(v['target_tokens'] for v in b.values() if v['group'] == g) for g in ('train', 'held')}
    res['rows_ok'] = res['rows'] == {'train': 512, 'held': 500}
    mine = []
    for s in steps:
        row = {'epoch': s // 64}
        for g in ('train', 'held'):
            w = {k: v['target_tokens'] for k, v in b.items() if v['group'] == g}
            row[g] = math.fsum(ev[s, k] * n for k, n in w.items()) / sum(w.values())
            r = {k: v['rows'] for k, v in b.items() if v['group'] == g}
            row[g + '_per_example'] = math.fsum(ev[s, k] * n for k, n in r.items()) / sum(r.values())
        mine.append(row)
    res['equals_packet_curve'] = all(abs(m['train'] - c['train_nll_per_target_token']) < 1e-12 and abs(m['held'] - c['held_nll_per_target_token']) < 1e-12 and m['epoch'] == c['epoch'] for m, c in zip(mine, curve)) and len(curve) == 17
    res['equals_execution_analysis'] = all(abs(m['train'] - c['train_nll_per_target_token']) < 1e-12 and abs(m['held'] - c['held_nll_per_target_token']) < 1e-12 for m, c in zip(mine, theirs['loss_curve']))
    held = [m['held'] for m in mine]; imin = held.index(min(held))
    res.update(held_min_epoch=imin, held_min=round(held[imin], 4), held_epoch16=round(held[16], 4), rise_pct=round(100 * (held[16] / held[imin] - 1), 2))
    res['E1-b'] = imin <= 4 and held[16] >= 1.1 * held[imin]
    res['E1-b_agrees'] = res['E1-b'] == theirs['E1-b'] and imin == theirs['held_minimum_epoch']
    hpe = [m['held_per_example'] for m in mine]; res['held_min_epoch_per_example_weighting'] = hpe.index(min(hpe))
    hist = [h for h in st['log_history'] if 'loss' in h]
    print('  [%s] loss curve (eval mode, per target token). "logged" is the mean of the 64 training-step losses during that epoch.' % name)
    print('     epoch   train    held   logged-train')
    sandwiched = True
    for m in mine:
        e = m['epoch']; lg = None
        if e >= 1:
            lg = sum(h['loss'] for h in hist[64 * (e - 1):64 * e]) / 64
            sandwiched &= mine[e - 1]['train'] + 0.02 >= lg >= m['train'] - 0.02
        print('     %5d  %.4f  %.4f   %s' % (e, m['train'], m['held'], '' if lg is None else '%.4f' % lg))
    res['logged_training_loss_lies_between_boundary_values'] = bool(sandwiched)
    # do the train buckets hold the training rows? match bucket file hashes for buckets of one, two or three rows
    ex = [json.loads(l) for l in open(d + 'training/inputs/examples.jsonl')]
    line = [(json.dumps({'problem': r['problem'], 'solution': r['solution']}, ensure_ascii=False) + '\n').encode() for r in ex]
    want = {v['sha256']: (k, v['rows']) for k, v in b.items() if v['group'] == 'train'}
    found = {}
    for i, l in enumerate(line):
        h = hashlib.sha256(l).hexdigest()
        if h in want and want[h][1] == 1: found[want[h][0]] = (i,)
    used = {i for t in found.values() for i in t}
    rest = [i for i in range(len(line)) if i not in used]
    for i, j in itertools.combinations(rest, 2):
        h = hashlib.sha256(line[i] + line[j]).hexdigest()
        if h in want: found[want[h][0]] = (i, j)
    used = {i for t in found.values() for i in t}
    # triples: use matched rows to map solution length to target tokens, then try only rows whose length fits the bucket
    known = [(len(ex[i]['solution']), int(k.split('_t')[1])) for k, t in found.items() for i in t]
    ratio = np.median([c / n for c, n in known])
    for k, v in b.items():
        if v['group'] == 'train' and v['rows'] == 3 and k not in found:
            n = int(k.split('_t')[1])
            for window in (0.2, 0.4, 0.8):
                cand = [i for i in range(len(line)) if i not in used and abs(len(ex[i]['solution']) / ratio - n) <= window * n]
                for t in itertools.combinations(cand, 3):
                    if hashlib.sha256(line[t[0]] + line[t[1]] + line[t[2]]).hexdigest() == v['sha256']:
                        found[k] = t; used |= set(t); break
                if k in found: break
    small = [k for k, v in b.items() if v['group'] == 'train' and v['rows'] <= 3]
    res['train_buckets_up_to_3_rows'] = len(small); res['of_which_reproduced_from_training_file'] = sum(k in found for k in small)
    res['training_rows_confirmed_in_buckets'] = len(used)
    res['train_bucket_check_ok'] = res['of_which_reproduced_from_training_file'] == len(small)
    print('     train buckets with at most 3 rows: %d, reproduced byte-for-byte from the training file: %d (covering %d of 512 training rows)' % (len(small), res['of_which_reproduced_from_training_file'], len(used)))
    print('     ', {k: v for k, v in res.items() if k not in ('rows', 'target_tokens')}, res['rows'], res['target_tokens'])
    # repeat run versus the original R run: per-step training loss
    ref = [h for h in J(X + ref_of(task, 'R') + '/training/checkpoint/trainer_state.json')['log_history'] if 'loss' in h]
    a_ = np.array([h['loss'] for h in hist]); r_ = np.array([h['loss'] for h in ref])
    res['per_step_loss_vs_original_R'] = dict(n=len(a_), mean_abs_diff=round(float(np.abs(a_ - r_).mean()), 5), max_abs_diff=round(float(np.abs(a_ - r_).max()), 4), corr=round(float(np.corrcoef(a_, r_)[0, 1]), 5),
                                              mean_abs_diff_first_epoch=round(float(np.abs(a_[:64] - r_[:64]).mean()), 5))
    print('     per-step training loss, repeat run vs original R:', res['per_step_loss_vs_original_R'])
    res['curve'] = [{k: round(v, 4) if isinstance(v, float) else v for k, v in m.items()} for m in mine]
    return res


def analyse(task, L, theirs, pk):
    """L[(P,E)] and L['L'|'P'|'R'] are {id: bool}. Registered contrasts and verdicts."""
    ids = sorted(L['L']); n = len(ids); acc = lambda k: 100 * sum(L[k].values()) / n; out = {}
    series = {1: (512, 1), 2: 'L', 4: (512, 4), 8: (512, 8), 16: 'R'}
    pct = {e: acc(k) for e, k in series.items()}; best = [e for e, v in pct.items() if v == max(pct.values())]
    out['fixed_512'] = {e: round(v, 2) for e, v in pct.items()}; out['best_epochs'] = best
    out['E1-a'] = bool(set(best) & {2, 4}) and pct[8] < pct[2] and pct[16] < pct[2]
    budget = ['P', (2048, 4), (1024, 8), 'R']; bp = [acc(k) for k in budget]
    out['equal_budget'] = [round(v, 2) for v in bp]; out['E1-c'] = all(b - a <= 1 for a, b in zip(bp, bp[1:]))
    print('  fixed 512 problems, epochs 1/2/4/8/16: %s | best %s | E1-a %s' % (' / '.join('%.2f' % pct[e] for e in (1, 2, 4, 8, 16)), best, out['E1-a']))
    print('  equal budget 4096x2 / 2048x4 / 1024x8 / 512x16: %s | E1-c %s' % (' / '.join('%.2f' % v for v in bp), out['E1-c']))
    C = {'1 epoch - 2 epochs': ((512, 1), 'L'), '4 epochs - 2 epochs': ((512, 4), 'L'), '8 epochs - 2 epochs': ((512, 8), 'L'), '16 epochs - 2 epochs (original R - L)': ('R', 'L'),
         '8 epochs - 4 epochs': ((512, 8), (512, 4)), '16 epochs - 8 epochs': ('R', (512, 8)),
         'repeat run - original R': ((512, 16), 'R'), 'repeat run - L': ((512, 16), 'L'),
         '(2048,1,4) - P': ((2048, 4), 'P'), '(1024,1,8) - (2048,1,4)': ((1024, 8), (2048, 4)), 'R - (1024,1,8)': ('R', (1024, 8)),
         '(2048,1,4) - L': ((2048, 4), 'L'), '(1024,1,8) - L': ((1024, 8), 'L'), '(2048,1,4) - (512,1,4)': ((2048, 4), (512, 4)), '(1024,1,8) - (512,1,8)': ((1024, 8), (512, 8)), 'P - L': ('P', 'L')}
    out['contrasts'] = {}
    for k, (a, b) in C.items():
        c = A.contrast(L[a], L[b], ids); out['contrasts'][k] = c
        print('  %-40s %+6.2f [%+6.2f, %+6.2f]' % (k, c['delta'], c['lo'], c['hi']))
    # termination by epoch
    print('  length-capped responses and accuracy among normally ended outputs:')
    for e, k in series.items():
        t = pk['termination'][k]
        print('     %2d epochs: capped %4d (%.1f%%), accuracy among normally ended %.2f, mean output tokens %.0f' % (e, t['capped'], 100 * t['capped'] / n, t['normal_accuracy'], t['mean_tokens']))
        out.setdefault('termination', {})[e] = t
    # agreement with the execution-side file
    ok = all(abs(theirs['fixed_512_epochs'][str(e)] - pct[e]) < 1e-9 for e in pct) and theirs['best_epochs'] == best and theirs['E1-a'] == out['E1-a'] and theirs['E1-c'] == out['E1-c']
    ok &= all(abs(a - b) < 1e-9 for a, b in zip(theirs['equal_budget_accuracy_pct'], bp))
    for key, c in zip(('(2048,1,4) - P', '(1024,1,8) - (2048,1,4)', 'R - (1024,1,8)'), theirs['consecutive_equal_budget_changes']):
        m = out['contrasts'][key]; ok &= (round(c['delta_pp'], 2), round(c['lower95_pp'], 2), round(c['upper95_pp'], 2)) == (m['delta'], m['lo'], m['hi'])
    c = theirs['R_prime_minus_R']; m = out['contrasts']['repeat run - original R']
    ok &= (round(c['delta_pp'], 2), round(c['lower95_pp'], 2), round(c['upper95_pp'], 2)) == (m['delta'], m['lo'], m['hi'])
    ok &= theirs['R_prime']['correct'] == sum(L[512, 16].values()) and theirs['original_R']['correct'] == sum(L['R'].values())
    out['execution_analysis_agrees'] = bool(ok); print('  execution-side analysis agrees on accuracies, verdicts and the four paired contrasts it reports:', ok)
    return out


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


def run(task):
    theirs = J(X + 'CODEX_E1_ANALYSIS.json')['results'][SET[task][0] + '_' + task]
    print('\n[E1] %s x %s, seed 17' % (SET[task][2], task)); report = {'packets': {}}
    pk = provenance(task); L = {}; mineL = {}
    items = [((P, E), name_of(task, P, E)) for P, E in CELLS] + [(a, ref_of(task, a)) for a in ('L', 'P', 'R')]
    loaded = {k: (rows(X + n + '/evaluation/generation/raw.jsonl'), rows(X + n + '/evaluation/inputs.jsonl'), {l['id']: l for l in rows(X + n + '/scores/labels.jsonl')}, n) for k, n in items}
    if task == 'math':
        from multiprocessing import Pool
        pairs = set()
        for raw, inp, lab, n in loaded.values():
            gold = {r['id']: r['gold'] for r in inp}
            pairs |= {(A.last_box(r['text']), gold[r['id']]) for r in raw}
        pairs = sorted(p for p in pairs if p[0] is not None); print('  distinct (answer, gold) pairs to verify:', len(pairs))
        with Pool(2) as pool:
            verdict = dict(zip(pairs, pool.map(mv, pairs, chunksize=200)))
    for k, (raw, inp, lab, n) in loaded.items():
        gold = {r['id']: r['gold'] for r in inp}; theirs_lab = {i: bool(l['correct']) for i, l in lab.items()}
        if task == 'gsm8k':
            mine, _, dis, nn = A.rescore_gsm(n, raw, inp)
        else:
            mine, dis = {}, []
            for r in raw:
                a = A.last_box(r['text']); g = gold[r['id']]; ok = a is not None and verdict[(a, g)]; mine[r['id']] = bool(ok)
                if bool(ok) != theirs_lab[r['id']]: dis.append((r['id'], a, g, theirs_lab[r['id']]))
        L[k], mineL[k] = theirs_lab, mine
        normal = [r['id'] for r in raw if r['finish_reason'] != 'length']
        pk.setdefault('termination', {})[k] = dict(capped=len(raw) - len(normal), normal_accuracy=round(100 * sum(theirs_lab[i] for i in normal) / len(normal), 2),
                                                   mean_tokens=round(sum(len(r['token_ids']) for r in raw) / len(raw), 1))
        print('  %-62s mine %4d theirs %4d disagreements %2d | accuracy (official labels) %.2f' % (n, sum(mine.values()), sum(theirs_lab.values()), len(dis), 100 * sum(theirs_lab.values()) / len(theirs_lab)))
        for x in dis[:6]: print('        ', x)
        if isinstance(k, tuple):
            st = pk[k][0]; st.update(my_correct=sum(mine.values()), their_correct=sum(theirs_lab.values()), disagreements=len(dis), accuracy=round(100 * sum(theirs_lab.values()) / len(theirs_lab), 2)); report['packets'][n] = st
        else:
            report.setdefault('references', {})[n] = dict(my_correct=sum(mine.values()), their_correct=sum(theirs_lab.values()), disagreements=len(dis))
    report['analysis'] = analyse(task, L, theirs, pk)
    if any(sum(L[k][i] != mineL[k][i] for i in L[k]) for k in L):
        print('  the same analysis with my own labels:'); report['analysis_my_labels'] = analyse(task, mineL, theirs, pk)
    report['loss_curve'] = nll_check(task, theirs)
    json.dump(report, open(X + f'AUDIT_E1_{task}.json', 'w'), indent=1, default=str)


if __name__ == '__main__':
    print('numpy', np.__version__)
    for t in ('gsm8k', 'math'):
        if STAGE in (t, 'all'): run(t)
