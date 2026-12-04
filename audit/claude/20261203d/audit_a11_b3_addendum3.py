"""Independent check of the corrected B3 screen (Amendment 11, Addendum 3) from the public six-field files.

Usage: python audit_a11_b3_addendum3.py SCREEN_DIR PACKETS_DIR
  SCREEN_DIR holds <family>/{test,pilot}.jsonl and <family>/SCREEN.json for qwen and llama3.
  PACKETS_DIR holds the four original screening packets a11_b3_<family>_base_<mode>_s17 (audited earlier) and
  teacher/a9_t0_logiqa_9b_train_n8_v1 (public teacher pilot labels).
The files contain question IDs, draw indices and letters only. No LogiQA text is read or written.
"""
import collections, hashlib, json, sys
S, P = sys.argv[1].rstrip('/') + '/', sys.argv[2].rstrip('/') + '/'
rows = lambda p: [json.loads(l) for l in open(p) if l.strip()]
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
FIELDS = {'id', 'draw', 'gold', 'strict_prediction', 'recognition_category', 'recognized_letter'}
RECOGNISED = {'explicit_letter', 'exact_option_text'}; UNBOXED = RECOGNISED | {'conflicting', 'unresolved'}
CLASSIFIER = 'd6c29b5d2c3a35dd68c7f58935354505e6c141437c7618894e25ac20229a24a1'


def tolerant(r):
    """Addendum 3, section 2: strict-correct, or finished and unboxed with exactly one recognised choice equal to gold."""
    if r['recognition_category'] == 'length_limit':
        return False
    if r['recognition_category'] == 'valid_box':
        return r['strict_prediction'] == r['gold']
    if r['recognition_category'] in RECOGNISED:
        return r['recognized_letter'] == r['gold']
    return False


def load(family, mode):
    six = rows(S + f'{family}/{mode}.jsonl'); d = P + f'a11_b3_{family}_base_{mode}_s17/'
    lab = rows(d + 'evaluation/labels.jsonl'); comp = json.load(open(d + 'evaluation/COMPLETE.json')); st = {}
    st['six_fields_only'] = all(set(r) == FIELDS for r in six)
    st['same_responses_same_order_as_audited_labels'] = [(r['id'], r['draw']) for r in six] == [(l['id'], l['draw']) for l in lab]
    st['gold_and_strict_prediction_equal_audited_labels'] = all(r['gold'] == l['gold'] and r['strict_prediction'] == l['prediction'] for r, l in zip(six, lab))
    def expected(l):
        if l['unfinished']: return {'length_limit'}
        if l['missing_box']: return UNBOXED
        return {'valid_box'} if l['prediction'] is not None else {'invalid_box'}
    st['category_consistent_with_audited_labels'] = all(r['recognition_category'] in expected(l) for r, l in zip(six, lab))
    st['letter_only_when_recognised'] = all((r['recognized_letter'] in tuple('ABCD')) == (r['recognition_category'] in RECOGNISED) and (r['recognized_letter'] is None or r['recognized_letter'] in tuple('ABCD')) for r in six)
    st['strict_correct_equals_audited'] = sum(r['recognition_category'] == 'valid_box' and r['strict_prediction'] == r['gold'] for r in six) == sum(l['correct'] for l in lab)
    st['tolerant_never_removes_strict_credit'] = all(tolerant(r) for r, l in zip(six, lab) if l['correct'])
    return six, lab, comp, st


def main():
    tlab = rows(P + 'teacher/a9_t0_logiqa_9b_train_n8_v1/score/labels.jsonl'); tq = collections.Counter()
    for l in tlab: tq[l['id']] += bool(l['correct'])
    qualified = [q for q in dict.fromkeys(l['id'] for l in tlab) if tq[q] >= 4]
    tsha = sha(P + 'teacher/a9_t0_logiqa_9b_train_n8_v1/score/labels.jsonl')
    print('teacher pilot: %d questions, correct in at least 4 of 8 draws: %d' % (len(tq), len(qualified)))
    report = {}
    for family in ('qwen', 'llama3'):
        rec = json.load(open(S + f'{family}/SCREEN.json')); out = {}
        for mode in ('test', 'pilot'):
            six, lab, comp, st = load(family, mode)
            ev = rec['evidence'][mode]
            st['receipt_binds_public_file'] = ev['choices_sha256'] == sha(S + f'{family}/{mode}.jsonl') and ev['rows'] == len(six)
            st['receipt_binds_audited_outputs'] = (ev['raw_sha256'], ev['labels_sha256'], ev['input_sha256']) == (comp['raw_sha256'], comp['labels_sha256'], comp['input_sha256']) and comp['labels_sha256'] == sha(P + f'a11_b3_{family}_base_{mode}_s17/evaluation/labels.jsonl')
            cat = collections.Counter(r['recognition_category'] for r in six)
            rc = [r for r in six if r['recognition_category'] in RECOGNISED]
            out[mode] = dict(checks=st, rows=len(six), categories=dict(cat), strict_correct=sum(l['correct'] for l in lab), tolerant_correct=sum(tolerant(r) for r in six),
                             recognised=len(rc), recognised_correct=sum(r['recognized_letter'] == r['gold'] for r in rc), recognised_letters=dict(sorted(collections.Counter(r['recognized_letter'] for r in rc).items())))
            bad = [k for k, v in st.items() if not v]
            print('  %-7s %-5s checks %d/%d%s | rows %d | %s' % (family, mode, len(st) - len(bad), len(st), '' if not bad else ' FAILED ' + ','.join(bad), len(six), dict(cat)))
            print('                strict correct %d | recognised unboxed choices %d, of which correct %d (letters %s) | tolerant correct %d' % (out[mode]['strict_correct'], len(rc), out[mode]['recognised_correct'], out[mode]['recognised_letters'], out[mode]['tolerant_correct']))
            out[mode]['six'] = six
        test, pilot = out['test'].pop('six'), out['pilot'].pop('six')
        acc = sum(tolerant(r) for r in test) / len(test); lead = 79.77 - 100 * acc
        per = collections.Counter()
        for r in pilot: per[r['id']] += tolerant(r)
        ids_ok = set(r['id'] for r in pilot) == set(tq) and len(test) == 1572 and len({r['id'] for r in test}) == 1572 and all(r['draw'] == 0 for r in test)
        below = sum(per[q] < 4 for q in qualified); frac = below / len(qualified)
        a, b, c = 0.3 <= acc <= 0.7, lead >= 15, frac >= 0.3; passed = a and b and c
        agree = (rec['test_correct'], rec['test_questions'], rec['teacher_majority'], rec['student_below_majority'], rec['passed']) == (sum(tolerant(r) for r in test), len(test), len(qualified), below, passed) \
            and abs(rec['accuracy'] - acc) < 1e-12 and abs(rec['teacher_gap_pp'] - lead) < 1e-9 and rec['criteria_passed'] == {'a_prime': a, 'b_prime': b, 'c_prime': c} \
            and rec['classifier_sha256'] == CLASSIFIER and rec['teacher_pilot_labels_sha256'] == tsha and rec['rule'] == 'P012 A11 B3 Addendum 3 corrected screen'
        strict_below = None
        print('  %-7s (a\') %d/%d = %.2f%% -> %s | (b\') lead %.2f -> %s | (c\') %d/%d = %.2f%% -> %s | passed %s | ids as expected %s | receipt agrees %s' % (
            family, sum(tolerant(r) for r in test), len(test), 100 * acc, a, lead, b, below, len(qualified), 100 * frac, c, passed, ids_ok, agree))
        out.update(a_prime=round(100 * acc, 2), lead=round(lead, 2), below=below, qualified=len(qualified), c_prime=round(100 * frac, 2), passed=bool(passed), ids_ok=bool(ids_ok), receipt_agrees=bool(agree))
        report[family] = out
    json.dump(report, open(S + 'AUDIT_B3_ADDENDUM3.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
