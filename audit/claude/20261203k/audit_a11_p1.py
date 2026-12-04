"""Independent audit of the eighteen P1 endpoints (Addendum 4, block P1): untuned students and 16- to 256-problem prefixes
for Qwen2.5-1.5B-Instruct x MATH, Llama-3.2-1B-Instruct x MATH and Llama-3.2-1B base x GSM8K.

Usage: python audit_a11_p1.py PACKETS PATH/audit_a11_min.py B0_MATH_L_PACKET [gsm|math|all]
  PACKETS holds the unpacked packets, zips/ with archives and public summaries, routing/ with the published receipts,
  DATA.json (the prefix index of the Addendum 4 review), the execution-side analysis as CODEX_P1_ANALYSIS.json and the
  main-grid reference packets ref_tier1_<model>_<task>_s17_v1_<L|P>.
Shared functions come from audit_a11_min.py. MATH equivalence uses the math-verify library with my own answer extraction.
"""
import collections, importlib.util, json, os, sys
packets, lib, B0L = sys.argv[1], sys.argv[2], sys.argv[3].rstrip('/') + '/'
STAGE = sys.argv[4] if len(sys.argv) > 4 else 'all'
sys.argv = [lib, packets, 'none']
spec = importlib.util.spec_from_file_location('a11min', lib); A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
import numpy as np
X, J, sha, rows = A.X, A.J, A.sha, A.rows
SCIENCE = '7351c9bbe051ab61687efa10514bc371eab16404'; A.SCI['a11'] = SCIENCE[:8]
REVIEW = '75b14bb61c8a34124b4f7b069d46b3e53b9710ea'; UUID = 'GPU-e6300cae-5615-6753-3742-c29004cc54de'
SETTINGS = {'qwen_instruct_math': ('qwen', 'math'), 'llama_instruct_math': ('llama3', 'math'), 'llama_base_gsm8k': ('llama3', 'gsm8k')}
SIZES = (0, 16, 32, 64, 128, 256)
DATA = J(X + 'DATA.json')['prefixes']; CODEX = J(X + 'CODEX_P1_ANALYSIS.json')
pname = lambda s, P: f'a11_p1_{s}_' + ('base' if P == 0 else f'p{P}_k1_e2') + '_s17_v1_greedy_v1'
labels_of = lambda d: {l['id']: bool(l['correct']) for l in rows(d + '/scores/labels.jsonl')}


def checks(s, P):
    family, task = SETTINGS[s]; name = pname(s, P); d = X + name + '/'
    data_sha = DATA[task]['files'][f'p{P}_k1.jsonl']['sha256'] if P else None
    st, raw, inp = A.structure(name, 'p1', P or None, 1, 2, family, task, data_sha)
    res = J(d + 'RESULTS.json'); labs = rows(d + 'scores/labels.jsonl'); term = J(d + 'TERMINATION.json'); summ = J(X + 'zips/' + name + '.json'); gm = J(d + 'evaluation/generation/MANIFEST.json')
    ref = J(X + f'ref_tier1_{s}_s17_v1_L/evaluation/generation/MANIFEST.json'); refman = J(X + f'ref_tier1_{s}_s17_v1_L/training/MANIFEST.json')
    st['results_match_labels'] = res['all']['correct'] == sum(bool(l['correct']) for l in labs) and len(labs) == len(raw) == res['all']['responses']
    st['termination_hashes_bound'] = term['raw_sha256'] == sha(d + 'evaluation/generation/raw.jsonl') and term['labels_sha256'] == sha(d + 'scores/labels.jsonl')
    st['cap_count_matches'] = term['all']['length_cap_count'] == st['length_capped'] == res['all']['length_cap_count']
    st['mean_tokens_matches'] = abs(res['mean_output_tokens'] - sum(len(r['token_ids']) for r in raw) / len(raw)) < 1e-6
    st['public_summary_matches'] = summ['result'] == res and summ['evidence_sha256'] == sha(X + 'zips/' + name + '.zip') and summ['arm'] == res['arm'] == name[4:].replace('_s17_v1_greedy_v1', '')
    # evaluation request equals the main-grid request of this setting
    skip = {'model', 'training_run_id', 'checkpoint_manifest_sha256', 'chat_template_file', 'revision'}
    st['eval_request_equals_main_grid'] = sha(d + 'evaluation/inputs.jsonl') == ref['input_sha256'] and {k: v for k, v in gm['config'].items() if k not in skip} == {k: v for k, v in ref['config'].items() if k not in skip} and gm['chat_template_sha256'] == ref['chat_template_sha256']
    # routing receipts and device
    tr = J(d + 'evaluation/TRANSPORT.json'); te = J(d + 'evaluation/TIMING.json'); ok = True; times = {}
    for phase in (('train', 'eval') if P else ('eval',)):
        f = X + f'routing/{name}_{phase}.json'; r = J(f); times[phase] = r['started_utc']
        ok &= sha(f) == summ['phase_route_sha256'][phase] and r['physical_index'] == 0 and r['gpu_uuid'] == UUID and r['scientific_commit'] == SCIENCE and r['clean_checkout'] is True and r['code_review'] == REVIEW and r['phase'] == phase and r['arm'] == res['arm'] and r['argc'][-2:] == ['--seed', '17']
        if phase == 'eval': ok &= r['transport_sha256'] == A.TRANSPORT_SHA
    st['routing_receipts_ok'] = bool(ok) and (not P or times['train'] < times['eval']) and set(summ['phase_route_sha256']) == set(times)
    st['single_card_device'] = tr['physical_index'] == 0 == te['device_index'] and tr['expected_gpu_uuid'] == UUID and UUID in te['hardware'] and tr['worker_cuda_visible_devices'] == '0'
    if P:
        man = J(d + 'training/MANIFEST.json'); tt = J(d + 'training/TIMING.json')
        st['run_id_ok'] = man['run_id'] == name.replace('_greedy_v1', '')
        st['same_base_model_as_main_grid'] = man['model']['repo'] == refman['model']['repo'] and man['model']['revision'] == refman['model']['revision']
        c, rc = man.get('effective_config', man['config']), refman.get('effective_config', refman['config'])
        st['recipe_equals_main_grid_L'] = {k for k in set(c) | set(rc) if c.get(k) != rc.get(k)} <= {'dataset', 'dataset_dir', 'output_dir', 'model_name_or_path', 'max_samples'}
        st['prefix_is_first_rows_of_main_grid_file'] = open(d + 'training/inputs/examples.jsonl', 'rb').read() == b''.join(open(X + f'ref_tier1_{s}_s17_v1_L/training/inputs/examples.jsonl', 'rb').readlines()[:P])
        st['train_device'] = tt['device_index'] == 0 and UUID in tt['hardware'] and tt['success']
        st['checkpoint_manifest_in_summary'] = summ['checkpoint_manifest_sha256'] == sha(d + 'training/CHECKPOINT_FILES.json')
        st['train_seconds'] = round(tt['wall_seconds'], 1)
    else:
        st['untuned_is_the_same_base_snapshot'] = gm['config']['model'] == refman['model']['repo'] and gm['config']['revision'] == refman['model']['revision'] and gm['config'].get('training_run_id') is None
    cx = CODEX['settings'][s]['curve'][str(P)]
    st['execution_side_row_matches'] = (cx['correct'], cx['length_cap_count'], cx['normally_ended'], cx['normally_ended_correct'], cx['rows'], cx['updates'], cx['archive_sha256']) == (
        res['all']['correct'], st['length_capped'], res['all']['normally_terminated_count'], res['all']['normally_terminated_correct'], P, P // 4, summ['evidence_sha256']) and cx['training_file_sha256'] == data_sha
    lab = {l['id']: bool(l['correct']) for l in labs}
    normal = [r['id'] for r in raw if r['finish_reason'] != 'length']
    st.update(reported=res['all']['correct'], normal=len(normal), normal_correct=sum(lab[i] for i in normal), capped_correct=sum(lab[r['id']] for r in raw if r['finish_reason'] == 'length'),
              no_box_among_normal=sum(A.last_box(r['text']) is None for r in raw if r['finish_reason'] != 'length'), loops=term['all']['loop_count'], capped_loops=term['all']['capped_loop_count'], eval_started=times['eval'])
    return st, raw, inp, lab


def table(s, per):
    print('  problems | updates | correct | accuracy | at limit | of which loops | correct at limit | accuracy among normally ended | normally ended without a box | mean tokens | last training loss')
    for P, (st, n) in per.items():
        print('  %8s | %7s | %7d | %7.2f%% | %4d (%.1f%%) | %4s | %4s | %.2f%% | %4s | %7s | %s' % (P, st.get('updates', 0), st['reported'], 100 * st['reported'] / n, st['length_capped'], 100 * st['length_capped'] / n,
              st.get('capped_loops', '-'), st.get('capped_correct', '-'), 100 * st['normal_correct'] / st['normal'], st.get('no_box_among_normal', '-'), st['mean_output_tokens'], st.get('loss_last64', '-')))


def refrow(s, a):
    d = X + f'ref_tier1_{s}_s17_v1_{a}'; raw = rows(d + '/evaluation/generation/raw.jsonl'); lab = labels_of(d); normal = [r for r in raw if r['finish_reason'] != 'length']
    return dict(reported=sum(lab.values()), length_capped=len(raw) - len(normal), normal=len(normal), normal_correct=sum(lab[r['id']] for r in normal), capped_correct=sum(lab[r['id']] for r in raw if r['finish_reason'] == 'length'),
                no_box_among_normal=sum(A.last_box(r['text']) is None for r in normal), mean_output_tokens=round(sum(len(r['token_ids']) for r in raw) / len(raw), 1), updates=128 if a == 'L' else 1024,
                loss_last64=round(sum(h['loss'] for h in [x for x in J(d + '/training/checkpoint/trainer_state.json')['log_history'] if 'loss' in x][-64:]) / 64, 4)), lab


def pc(tag, a, b, ids, store):
    c = A.contrast(a, b, ids); store[tag] = c
    print('  %-52s %+6.2f [%+6.2f, %+6.2f]' % (tag, c['delta'], c['lo'], c['hi'])); return c


def analyse(s, L, report):
    n = len(next(iter(L.values()))); ids = sorted(L[0]); C = {}
    print('  paired contrasts:')
    for hi, lo in ((512, 128), (512, 64), (512, 256), (128, 64), (64, 32), (32, 16), (16, 0), (512, 0), (4096, 0), (4096, 512), (4096, 128)):
        pc(f'{hi} - {lo}', L[hi], L[lo], ids, C)
    report['contrasts'][s] = C; return C


def run_gsm():
    report = {'packets': {}, 'contrasts': {}}; s = 'llama_base_gsm8k'
    print('\n[Llama-3.2-1B base x GSM8K] control setting'); per = {}; L = {}
    for P in SIZES:
        st, raw, inp, lab = checks(s, P); name = pname(s, P)
        mine, theirs, dis, nn = A.rescore_gsm(name, raw, inp)
        st.update(my_correct=sum(mine.values()), their_correct=sum(theirs.values()), disagreements=len(dis)); A.show(name, st)
        print('      re-score: mine %d official %d disagreements %d' % (st['my_correct'], st['their_correct'], len(dis)))
        report['packets'][name] = st; per[P] = (st, len(raw)); L[P] = theirs
    for a, P in (('L', 512), ('P', 4096)):
        r, lab = refrow(s, a); per[P] = (r, 1319); L[P] = lab
    table(s, per); C = analyse(s, L, report)
    d = C['512 - 128']; print('  P1-d (512 - 128 >= 3 and the interval excludes zero): %s' % (d['delta'] >= 3 and d['lo'] > 0))
    # the 128-problem run: answers present but generation does not stop
    for P in (64, 128, 256):
        raw = rows(X + pname(s, P) + '/evaluation/generation/raw.jsonl'); cap = [r for r in raw if r['finish_reason'] == 'length']
        boxed = sum(A.last_box(r['text']) is not None for r in cap); first = sorted(r['text'].find('\\boxed') for r in cap if '\\boxed' in r['text'])
        print('  %d problems: at limit %d, of which contain a boxed answer %d; median character position of the first box %s' % (P, len(cap), boxed, first[len(first) // 2] if first else '-'))
    report['p1d'] = bool(d['delta'] >= 3 and d['lo'] > 0)
    json.dump(report, open(X + 'AUDIT_P1_gsm.json', 'w'), indent=1, default=str)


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
    report = {'packets': {}, 'contrasts': {}, 'predictions': {}}; loaded = {}
    for s in ('qwen_instruct_math', 'llama_instruct_math'):
        for P in SIZES:
            st, raw, inp, lab = checks(s, P); loaded[s, P] = (st, raw, inp, lab)
    pairs = set()
    for (s, P), (st, raw, inp, lab) in loaded.items():
        gold = {r['id']: r['gold'] for r in inp}; pairs |= {(A.last_box(r['text']), gold[r['id']]) for r in raw}
    pairs = sorted(p for p in pairs if p[0] is not None); print('distinct (answer, gold) pairs to verify:', len(pairs), flush=True)
    with Pool(2) as pool:
        verdict = dict(zip(pairs, pool.map(mv, pairs, chunksize=200)))
    for s in ('qwen_instruct_math', 'llama_instruct_math'):
        print('\n[%s]' % s); per = {}; L = {}
        for P in SIZES:
            st, raw, inp, lab = loaded[s, P]; name = pname(s, P); gold = {r['id']: r['gold'] for r in inp}; dis = []; mine = 0
            for r in raw:
                a = A.last_box(r['text']); ok = a is not None and verdict[(a, gold[r['id']])]; mine += bool(ok)
                if bool(ok) != lab[r['id']]: dis.append((r['id'], a, gold[r['id']], lab[r['id']]))
            st.update(my_correct=mine, their_correct=sum(lab.values()), disagreements=len(dis)); A.show(name, st)
            print('      re-score: mine %d official %d disagreements %d %s' % (mine, sum(lab.values()), len(dis), dis[:2] if dis else ''))
            report['packets'][name] = st; per[P] = (st, 5000); L[P] = lab
        for a, P in (('L', 512), ('P', 4096)):
            r, lab = refrow(s, a); per[P] = (r, 5000); L[P] = lab
        table(s, per); C = analyse(s, L, report)
        if s == 'qwen_instruct_math':
            b0 = labels_of(B0L.rstrip('/')); ids = sorted(b0); extra = {}
            print('  with the 512-problem run trained on the same host (B0):')
            for tag, a_, b_ in (('512 (same host) - 64', b0, L[64]), ('512 (same host) - 128', b0, L[128]), ('0 - 512 (same host)', L[0], b0), ('512 (same host) - 512 (main grid)', b0, L[512])):
                pc(tag, a_, b_, ids, extra)
            C.update(extra)
            b, c = C['512 - 64'], C['512 - 0']
            report['predictions']['P1-b'] = bool(b['delta'] <= 2.5); report['predictions']['P1-c'] = bool(-c['delta'] >= 3)
            report['predictions']['P1-b same host'] = bool(extra['512 (same host) - 64']['delta'] <= 2.5); report['predictions']['P1-c same host'] = bool(extra['0 - 512 (same host)']['delta'] >= 3)
            print('  P1-b (512 - 64 <= +2.5): %s; with the same-host 512 run: %s | P1-c (untuned - 512 >= 3): %s; with the same-host 512 run: %s' % (report['predictions']['P1-b'], report['predictions']['P1-b same host'], report['predictions']['P1-c'], report['predictions']['P1-c same host']))
        else:
            a = C['512 - 128']; report['predictions']['P1-a'] = bool(-a['delta'] >= -2.5)
            print('  P1-a (128 - 512 >= -2.5): %s' % report['predictions']['P1-a'])
        up = C['512 - 128']; report['predictions'][s + ' rises from 128 to 512 (>= 3, interval excludes 0)'] = bool(up['delta'] >= 3 and up['lo'] > 0)
    cx = CODEX['predictions']; print('\nexecution-side prediction record:', json.dumps(cx)[:600])
    json.dump(report, open(X + 'AUDIT_P1_math.json', 'w'), indent=1, default=str)


if __name__ == '__main__':
    print('numpy', np.__version__)
    if STAGE in ('gsm', 'all'): run_gsm()
    if STAGE in ('math', 'all'): run_math()
