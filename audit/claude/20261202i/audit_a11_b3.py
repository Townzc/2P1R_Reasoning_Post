"""Independent check of the B3 LogiQA screen (two untrained students) from the public packets, seed 17.

Usage: python audit_a11_b3.py PACKETS_DIR PATH/audit_a11_min.py
  PACKETS_DIR holds the four unpacked packets a11_b3_<family>_base_<mode>_s17, zips/ with the archives and receipts,
  SCREEN_<family>.json, TEST_SCHEMA.json, teacher/a9_t0_logiqa_9b_train_n8_v1 (the public teacher pilot packet) and
  A10_9B_INPUT_MANIFEST.json (public record of the teacher's test evaluation).
No LogiQA text is read from or written to disk by this script apart from the model outputs already in the public packets.
"""
import collections, hashlib, importlib.util, json, sys
packets, lib = sys.argv[1], sys.argv[2]
sys.argv = [lib, packets, 'none']
spec = importlib.util.spec_from_file_location('a11min', lib); A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
X, J, sha, rows = A.X, A.J, A.sha, A.rows
MODELS = {'qwen': 'Qwen/Qwen2.5-1.5B-Instruct', 'llama3': 'meta-llama/Llama-3.2-1B-Instruct'}
TEACHER_TEST = (1254, 1572)   # amendment 10, untrained Qwen3.5-9B at 4,096 tokens


def letter(text):
    b = A.last_box(text)
    if b is None:
        return None
    b = b.strip()
    for wrap in ('\\text{', '\\textbf{', '\\mathrm{'):
        if b.startswith(wrap) and b.endswith('}'):
            b = b[len(wrap):-1].strip()
    return b if b in ('A', 'B', 'C', 'D') else None


def packet(family, mode):
    name = f'a11_b3_{family}_base_{mode}_s17'; d = X + name + '/'; st = {}
    receipt = J(X + 'zips/' + name + '.json'); res = J(d + 'RESULTS.json'); comp = J(d + 'evaluation/COMPLETE.json'); tr = J(d + 'evaluation/TRANSPORT.json')
    st['archive_sha_bound'] = sha(X + 'zips/' + name + '.zip') == receipt['evidence_sha256']
    st['results_equal_receipt'] = res == {k: v for k, v in receipt.items() if k != 'evidence_sha256'}
    st['science_head'] = comp['code_commit'].startswith('5fd386d4') and tr['scientific_git_head'].startswith('5fd386d4') and res['evaluation']['code_commit'].startswith('5fd386d4')
    st['transport_sha_accepted'] = tr['transport_sha256'] == A.TRANSPORT_SHA
    st['model_ok'] = comp['model'] == MODELS[family] and comp['arm'] == 'base' and res['train'] is None
    n_q, n_d = (1572, 1) if mode == 'test' else (300, 8)
    st['protocol_ok'] = (comp['questions'], comp['draws'], comp['max_tokens'], comp['seed_base']) == ((1572, 1, 4096, 17) if mode == 'test' else (300, 8, 2048, 9000))
    st['labels_sha_bound'] = sha(d + 'evaluation/labels.jsonl') == comp['labels_sha256']
    lab = rows(d + 'evaluation/labels.jsonl'); out = rows(d + 'evaluation/MODEL_OUTPUTS.jsonl')
    key = [(l['id'], l['draw']) for l in lab]
    st['one_label_per_response'] = len(set(key)) == len(key) == n_q * n_d and all(sorted(dr for i, dr in key if i == q) == list(range(n_d)) for q in list(dict.fromkeys(i for i, _ in key))[:50])
    st['label_logic_ok'] = all(l['gold'] in 'ABCD' and l['prediction'] in (None, 'A', 'B', 'C', 'D') and l['correct'] == ((not l['unfinished']) and l['prediction'] == l['gold']) for l in lab)
    st['counts_match'] = sum(l['correct'] for l in lab) == res['correct'] and len(lab) == res['responses']
    okey = [(r['id'], r['draw']) for r in out]
    st['one_output_per_label_same_order'] = okey == key
    ids = list(dict.fromkeys(i for i, _ in key))
    st['seeds_follow_rule'] = all(r['sampling_seed'] == comp['seed_base'] + ids.index(r['id']) * n_d + r['draw'] for r in out[:400]) and len({r['sampling_seed'] for r in out}) == len(out)
    hidden = [r for r in out if r.get('source_overlap_withheld')]; vis = [r for r in out if not r.get('source_overlap_withheld')]
    st['withheld_count_matches'] = len(hidden) == res['source_overlap_rows_withheld']
    st['unfinished_equals_length_stop'] = all((r['finish_reason'] == 'length') == l['unfinished'] for r, l in zip(out, lab))
    bylab = {(l['id'], l['draw']): l for l in lab}; dis = [(r['id'], r['draw']) for r in vis if (None if r['finish_reason'] == 'length' else letter(r['text'])) != (None if bylab[r['id'], r['draw']]['unfinished'] else bylab[r['id'], r['draw']]['prediction'])]
    st['visible_outputs'] = len(vis); st['visible_rescore_disagreements'] = len(dis)
    ih = J(d + 'evaluation/INPUT_HASHES.json')
    st['input_hash_bound'] = ih['input_file_sha256'] == comp['input_sha256'] and set(ih['id_messages_sha256']) == set(ids)
    flags = {k: v for k, v in st.items() if isinstance(v, bool)}; bad = [k for k, v in flags.items() if not v]
    print('  %-34s checks %d/%d%s | responses %d, public outputs %d (my re-score differs on %d), withheld %d' % (name, len(flags) - len(bad), len(flags), '' if not bad else ' FAILED: ' + ','.join(bad), len(lab), len(vis), len(dis), len(hidden)))
    return st, lab, comp, ih, ids


def per_question(lab):
    c = collections.Counter()
    for l in lab: c[l['id']] += bool(l['correct'])
    return c


def fmt(lab):
    n = len(lab); valid = [l for l in lab if not l['unfinished'] and l['prediction'] is not None]
    d = dict(responses=n, correct=sum(l['correct'] for l in lab), valid_letter=len(valid), missing_box=sum(l['missing_box'] for l in lab),
             invalid_box=sum(l['invalid_or_incomplete_box'] for l in lab), unfinished=sum(l['unfinished'] for l in lab), answer_only=sum(bool(l.get('answer_only')) for l in lab))
    d['accuracy_pct'] = round(100 * d['correct'] / n, 2); d['valid_rate_pct'] = round(100 * len(valid) / n, 2)
    d['accuracy_among_valid_pct'] = round(100 * sum(l['correct'] for l in valid) / len(valid), 2)
    d['predicted_letters'] = dict(sorted(collections.Counter(l['prediction'] for l in valid).items())); d['gold_letters'] = dict(sorted(collections.Counter(l['gold'] for l in lab).items()))
    w = sorted(l['words_before_last_box'] for l in valid if l['words_before_last_box'] is not None); d['median_words_before_box'] = w[len(w) // 2] if w else None
    return d


def main():
    report = {'packets': {}, 'screen': {}, 'format': {}}
    tdir = X + 'teacher/a9_t0_logiqa_9b_train_n8_v1/'; tres = J(tdir + 'score/RESULTS.json'); treq = J(tdir + 'result/REQUEST.json')
    tlab = rows(tdir + 'score/labels.jsonl'); tq = per_question(tlab)
    print('teacher pilot labels bound to its result file:', sha(tdir + 'score/labels.jsonl') == tres['labels_sha256'], '| questions', len(tq), '| teacher correct in at least 4 of 8:', sum(v >= 4 for v in tq.values()))
    major = {q for q, v in tq.items() if v >= 4}
    schema = J(X + 'TEST_SCHEMA.json'); a10 = json.dumps(J(X + 'A10_9B_INPUT_MANIFEST.json'))
    teacher_pct = round(100 * TEACHER_TEST[0] / TEACHER_TEST[1], 2); print('teacher test accuracy (amendment 10): %d/%d = %.2f' % (*TEACHER_TEST, teacher_pct))
    P = {}
    for fam in ('qwen', 'llama3'):
        for mode in ('test', 'pilot'):
            P[fam, mode] = packet(fam, mode); report['packets'][f'{fam}_{mode}'] = P[fam, mode][0]
    cross = {}
    cross['test_input_same_for_both_students'] = P['qwen', 'test'][2]['input_sha256'] == P['llama3', 'test'][2]['input_sha256'] == schema['private_input_sha256']
    cross['test_input_is_the_amendment10_teacher_input'] = P['qwen', 'test'][2]['input_sha256'] in a10
    cross['test_message_hashes_same_for_both_students'] = P['qwen', 'test'][3]['id_messages_sha256'] == P['llama3', 'test'][3]['id_messages_sha256']
    cross['pilot_input_is_the_teacher_pilot_input'] = P['qwen', 'pilot'][2]['input_sha256'] == P['llama3', 'pilot'][2]['input_sha256'] == treq['input_sha256']
    cross['pilot_questions_equal_teacher_questions_in_order'] = P['qwen', 'pilot'][4] == P['llama3', 'pilot'][4] == list(dict.fromkeys(l['id'] for l in tlab))
    cross['pilot_sampling_matches_teacher'] = (treq['temperature'], treq['max_tokens'], treq['seed_base'], treq['n']) == (0.7, 2048, 9000, 8)
    cross['gold_same_across_students_and_teacher'] = {l['id']: l['gold'] for l in P['qwen', 'pilot'][1]} == {l['id']: l['gold'] for l in P['llama3', 'pilot'][1]} == {l['id']: l['gold'] for l in tlab} and {l['id']: l['gold'] for l in P['qwen', 'test'][1]} == {l['id']: l['gold'] for l in P['llama3', 'test'][1]}
    print('cross-checks:', cross); report['cross'] = cross
    print('\nregistered screen (all three required): (a) 30 <= test accuracy <= 70; (b) teacher lead >= 15 points; (c) among questions the teacher gets in >= 4 of 8 draws, student below 4 of 8 on >= 30%')
    for fam in ('qwen', 'llama3'):
        test, pilot = P[fam, 'test'][1], P[fam, 'pilot'][1]
        acc = sum(l['correct'] for l in test) / len(test); gap = 79.77 - 100 * acc; sq = per_question(pilot)
        below = sum(sq[q] < 4 for q in major); frac = below / len(major)
        passed = (0.3 <= acc <= 0.7) and gap >= 15 and frac >= 0.3
        theirs = J(X + f'SCREEN_{fam}.json')
        agree = theirs['accuracy'] == acc and abs(theirs['teacher_gap_pp'] - gap) < 1e-9 and (theirs['teacher_majority'], theirs['student_below_majority']) == (len(major), below) and theirs['passed'] == passed
        print('  %-7s (a) %.2f%% -> %s | (b) lead %.2f -> %s | (c) %d/%d = %.1f%% -> %s | passed %s | execution-side file agrees: %s' % (
            fam, 100 * acc, 0.3 <= acc <= 0.7, gap, gap >= 15, below, len(major), 100 * frac, frac >= 0.3, passed, agree))
        report['screen'][fam] = dict(accuracy_pct=round(100 * acc, 2), a=bool(0.3 <= acc <= 0.7), teacher_lead=round(gap, 2), b=bool(gap >= 15), below=below, majority=len(major), fraction_pct=round(100 * frac, 2), c=bool(frac >= 0.3), passed=bool(passed), agrees=bool(agree))
        f, fp = fmt(test), fmt(pilot); report['format'][fam] = dict(test=f, pilot=fp)
        print('          test : valid boxed letter %d/%d (%.1f%%), no box %d, invalid box %d, unfinished %d | accuracy among valid %.2f%% | predicted %s | gold %s | median words before box %s' % (
            f['valid_letter'], f['responses'], f['valid_rate_pct'], f['missing_box'], f['invalid_box'], f['unfinished'], f['accuracy_among_valid_pct'], f['predicted_letters'], f['gold_letters'], f['median_words_before_box']))
        print('          pilot: valid boxed letter %d/%d (%.1f%%), no box %d, invalid box %d, unfinished %d | accuracy %.2f%% | accuracy among valid %.2f%%' % (
            fp['valid_letter'], fp['responses'], fp['valid_rate_pct'], fp['missing_box'], fp['invalid_box'], fp['unfinished'], fp['accuracy_pct'], fp['accuracy_among_valid_pct']))
        # what the screen would read if only responses with a valid boxed letter counted (descriptive, not registered)
        va = f['accuracy_among_valid_pct']; print('          descriptive: with accuracy counted among valid responses, (a) %.2f -> %s, (b) lead %.2f -> %s' % (va, 30 <= va <= 70, 79.77 - va, 79.77 - va >= 15))
        report['format'][fam]['descriptive_valid_only'] = dict(a=bool(30 <= va <= 70), lead=round(79.77 - va, 2))
    tf = fmt(tlab); print('  teacher pilot: valid boxed letter %d/%d (%.1f%%), accuracy %.2f%%, among valid %.2f%%' % (tf['valid_letter'], tf['responses'], tf['valid_rate_pct'], tf['accuracy_pct'], tf['accuracy_among_valid_pct']))
    report['format']['teacher_pilot'] = tf
    json.dump(report, open(X + 'AUDIT_B3.json', 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
