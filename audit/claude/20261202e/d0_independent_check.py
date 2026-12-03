"""Independent check of the A11 D0 training files from the published rows.

Usage: python d0_independent_check.py DATA_DIR STATS_JSON REPO_DIR
  DATA_DIR   reports/p012_20261111/amendment11_d0_data_v1 at 665cb03d (three .jsonl.gz streams)
  STATS_JSON reports/p012_20261111/amendment11_d0_review_v1/STATS.json at 84638a44
  REPO_DIR   a clone that contains commit 665cb03d (test sets and main-grid P packets are read with git show)
Does not use the builder or the materializer. Standard library only.
"""
import gzip, hashlib, io, json, re, subprocess, sys, unicodedata, zipfile
from collections import Counter
from statistics import median

D, STATS, REPO = sys.argv[1:4]
stats = json.load(open(STATS))
print('STATS.json sha256:', hashlib.sha256(open(STATS, 'rb').read()).hexdigest())

def norm(t): return unicodedata.normalize('NFKC', t).strip()
def ngrams(t):
    w = re.findall(r'\w+', norm(t).casefold())
    return {' '.join(w[i:i+13]) for i in range(max(0, len(w)-12))}
def last_boxed(text):
    m = list(re.finditer(r'\\boxed\s*\{', text))
    if not m: return None
    start = m[-1].end(); depth = 1
    for i in range(start, len(text)):
        esc = (len(text[:i]) - len(text[:i].rstrip('\\'))) % 2 == 1
        if not esc and text[i] == '{': depth += 1
        elif not esc and text[i] == '}':
            depth -= 1
            if depth == 0: return text[start:i].strip() or None
    return None
def num(s):
    try: return float(s.replace(',', '').replace('$', '').replace('\\%', '').replace('%', '').strip())
    except Exception: return None
def git_bytes(path): return subprocess.check_output(['git', '-C', REPO, 'show', path])

for task, r in stats['tasks'].items():
    c = Counter(r['counts'])
    rows_ok = c['source_rows'] == (c['exact_test_rows'] + c['13gram_test_rows'] + c['main_pool_or_holdout_rows']
              + c['incorrect_or_missing_box_solutions'] + c['duplicate_solutions'] + c['over_length_solutions'] + c['usable_solutions'])
    q_ok = c['distinct_questions'] == (c['exact_test_questions'] + c['13gram_test_questions'] + c['main_pool_or_holdout_questions']
              + c['under_two_usable_questions'] + c['eligible_questions'])
    print(task, 'row accounting holds:', rows_ok, '| question accounting holds:', q_ok, '| eligible', c['eligible_questions'], 'top', r['top'])

P = '665cb03d:reports/p012_20261111/'
gsm_test = [json.loads(l)['problem'] for l in git_bytes(P + 'amendment8_A_results_review_v1/inputs/gsm8k1319.jsonl').decode().splitlines() if l]
z = zipfile.ZipFile(io.BytesIO(git_bytes(P + 'tier1_qwen_instruct_math_s17_v1/L_evidence.zip')))
math_test = [json.loads(l)['problem'] for l in json.loads(z.read('evaluation/REQUEST.json'))['input_jsonl'].splitlines() if l]
zp = zipfile.ZipFile(io.BytesIO(git_bytes(P + 'tier1_qwen_instruct_math_s17_v1/P_evidence.zip')))
main_math = [json.loads(l) for l in zp.read('training/inputs/examples.jsonl').splitlines()]
zg = zipfile.ZipFile(io.BytesIO(git_bytes(P + 'tier1_qwen_instruct_gsm8k_s17_v1/P_evidence.zip')))
main_gsm = [json.loads(l) for l in zg.read('training/inputs/examples.jsonl').splitlines()]
r0 = main_gsm[0]; i0 = r0['problem'].index(r0['raw_problem']); PRE, POST = r0['problem'][:i0], r0['problem'][i0+len(r0['raw_problem']):]
TEST = {'gsm8k': gsm_test, 'math': math_test}; MAIN = {'gsm8k': main_gsm, 'math': main_math}

for task in ('gsm8k', 'math'):
    first = gzip.open(f'{D}/{task}_first.jsonl.gz', 'rb').read().splitlines(keepends=True)
    second = gzip.open(f'{D}/{task}_second.jsonl.gz', 'rb').read().splitlines(keepends=True) if task == 'gsm8k' else []
    files = stats['tasks'][task]['files']
    print(f'\n== {task}: first-solution rows {len(first)}, second-solution rows {len(second)}')
    for name, spec in files.items():
        n, k = map(int, re.match(r'p(\d+)_k(\d)', name).groups())
        data = b''.join(first[:n]) if k == 1 else b''.join(a + b for a, b in zip(first[:n], second[:n]))
        ok = hashlib.sha256(data).hexdigest() == spec['sha256'] and data.count(b'\n') == spec['rows'] == n * k
        print('  %-18s rows %6d  rebuilt hash %s' % (name, n * k, 'MATCHES STATS' if ok else 'DIFFERS'))
    rows = [json.loads(l) for l in first]; rows2 = [json.loads(l) for l in second]
    ids = [r['parent_id'] for r in rows]
    bad = Counter()
    for r in rows + rows2:
        key = norm(r['raw_problem'])
        if r['parent_id'] != task + '/' + hashlib.sha256(key.encode()).hexdigest(): bad['parent_id'] += 1
        if r['solution_hash'] != hashlib.sha256(norm(r['solution']).encode()).hexdigest(): bad['solution_hash'] += 1
        if r['problem'] != PRE + r['raw_problem'] + POST: bad['prompt_wrapper'] += 1
        if r['task'] != task: bad['task'] += 1
        if max(r['training_tokens'].values()) > 4096: bad['over_4096'] += 1
        if set(r['training_tokens']) != {'qwen', 'llama3'}: bad['token_families'] += 1
    print('  unique parents:', len(set(ids)) == len(ids), '| field checks failing:', dict(bad) or 'none')
    if rows2:
        print('  second solutions follow the first 8,192 parents in order:', all(a['parent_id'] == b['parent_id'] for a, b in zip(rows, rows2)),
              '| always a different solution:', all(a['solution_hash'] != b['solution_hash'] for a, b in zip(rows, rows2)))
    res = Counter()
    for r in rows + rows2:
        a, g = last_boxed(r['solution']), str(r['gold'])
        if a is None: res['no_box'] += 1
        elif a.strip() == g.strip() or (num(a) is not None and num(a) == num(g)): res['equal'] += 1
        else: res['needs_symbolic_check'] += 1
    print('  answer check:', dict(res))
    tkeys = {norm(t) for t in TEST[task]}; tgrams = set().union(*(ngrams(t) for t in TEST[task]))
    exact = sum(norm(r['raw_problem']) in tkeys for r in rows); gram = sum(bool(ngrams(r['raw_problem']) & tgrams) for r in rows)
    print('  exact test matches:', exact, '| share a 13-gram with a test problem:', gram,
          '| overlap with the 4,096 main-grid training parents:', len({r['parent_id'] for r in MAIN[task]} & set(ids)))
    for fam in ('qwen', 'llama3'):
        print('  median supervised tokens (%s) at 512/4096/16384/65536:' % fam,
              [median(r['supervised_tokens'][fam] for r in rows[:n]) for n in (512, 4096, 16384, 65536)],
              '| reported:', [files[f'p{n}_k1.jsonl']['supervised_token_median'][fam] for n in (512, 4096, 16384, 65536)])
    print('  main-grid P median supervised tokens (reported):', stats['tasks'][task]['main_P_supervised_token_median'])
