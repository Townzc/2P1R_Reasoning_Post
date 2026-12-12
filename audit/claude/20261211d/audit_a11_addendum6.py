"""Independent recount and re-analysis of the Addendum 6 release (H3, U1, T1, H4) from the published archives.

Usage: python quick_a6.py SRC OUT.json
Re-scores every GSM8K response with my own extraction, checks recipes, step counts, seeds and sampling streams, compares each
endpoint with the published ANALYSIS.json, and recomputes the cross-fitted contrasts and the 24 predictions with a separate
implementation of Addendum 6 sections 4 and 5 (registered bootstrap: 10,000 resamples, PCG64 seed 20261111, numpy 2.5.4).
"""
import hashlib, json, math, re, sys, zipfile
from collections import Counter
from fractions import Fraction
from pathlib import Path
import numpy as np

SRC = Path(sys.argv[1]); REP = SRC / 'reports/p012_20261111'; RES = REP / 'amendment11_addendum6_results_v1'
J = lambda p: json.loads(Path(p).read_bytes()); H = lambda b: hashlib.sha256(b).hexdigest()
SCIENCE = '0b780449f8b186b219151d4c3ec4c64dadb51067'
GSM = {(512, 1): '929ded68', (1024, 1): 'b25e4be8', (2048, 1): '7414d474', (4096, 1): '3be09142', (512, 8): 'b1aab92b', (1024, 4): '64d6e6ef', (2048, 2): '87463ef6'}
LAB = {(512, 1, 2): 'L', (4096, 1, 2): 'P', (512, 8, 2): 'K8', (512, 1, 16): 'R', (2048, 2, 2): 'S2', (1024, 4, 2): 'S4', (2048, 1, 4): 'E4', (1024, 1, 8): 'E8'}
SH = {k: v for v, k in LAB.items() if k in ('L', 'P', 'K8', 'R')}
LR = {'3em07': 3e-7, '1em06': 1e-6, '3em06': 3e-6, '3em05': 3e-5, '1em04': 1e-4}
ANCHOR = 'llama_instruct'
results = []
def check(tag, cond, extra=''):
    results.append((tag, bool(cond))); print('  [%s] %s %s' % ('ok' if cond else 'FAIL', tag, extra)); return bool(cond)


def last_box(text):
    starts = [m.end() for m in re.finditer(r'\\boxed\s*\{', text)]
    if not starts: return None
    i, depth = starts[-1], 1
    while i < len(text):
        c = text[i]
        if c == '\\': i += 2; continue
        if c == '{': depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0: return text[starts[-1]:i].strip() or None
        i += 1
    return None

def frac(s, strip_percent=False):
    if s is None: return None
    s = s.strip().strip('$').strip()
    if strip_percent: s = re.sub(r'(?:\\%|%)\s*$', '', s).strip()
    if re.fullmatch(r'[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?', s): s = s.replace(',', '')
    m = re.fullmatch(r'\\d?frac\{([+-]?\d+)\}\{([+-]?\d+)\}', s)
    if m: s = m[1] + '/' + m[2]
    if not re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:/[+-]?\d+)?', s): return None
    try: return Fraction(s)
    except (ValueError, ZeroDivisionError): return None

def gsm_ok(text, gold):
    a, g = last_box(text), frac(gold)
    if a is None or g is None: return False
    return frac(a) == g or frac(a, True) == g


def parse(name):
    m = re.fullmatch(r'(h3|h4|t1)_(llama_instruct|llama_base|qwen_instruct)_gsm8k_p(\d+)_k(\d+)_e(\d+)(?:_lr(\w+))?_s(\d+)', name)
    if m: return m[1], m[2], LAB[int(m[3]), int(m[4]), int(m[5])], (int(m[3]), int(m[4]), int(m[5])), LR.get(m[6], 1e-5), int(m[7])
    m = re.fullmatch(r'u1_(llama_instruct|qwen_instruct)_gsm8k_base_s17', name)
    return 'u1', m[1], 'U', None, 0, 17

idx = J(RES / 'INDEX.json'); hist = J(REP / 'amendment11_addendum6_review_v1/SOURCES.json')['greedy']; pub = J(RES / 'ANALYSIS.json')
G, S, diag = {}, {}, {}; order = None; n_g = n_s = dis_g = dis_s = 0; paths = Counter(); issues = []; first = {}; cards = Counter(); new_fits = 0
def load_greedy(name, path, sha, fresh):
    global order, n_g, dis_g, new_fits
    grp, model, lab, shape, lr, seed = parse(name); b = path.read_bytes()
    if H(b) != sha: issues.append((name, 'greedy archive hash'))
    z = zipfile.ZipFile(path); inp = [json.loads(l) for l in z.read('evaluation/inputs.jsonl').splitlines()]; ids = [r['id'] for r in inp]
    raw = [json.loads(l) for l in z.read('evaluation/generation/raw.jsonl').splitlines()]; labs = [json.loads(l) for l in z.read('scores/labels.jsonl').splitlines()]
    if order is None: order = ids
    if ids != order or [r['id'] for r in raw] != ids or [l['id'] for l in labs] != ids or len(ids) != 1319: issues.append((name, 'greedy ids or order'))
    gm = json.loads(z.read('evaluation/generation/MANIFEST.json')); c = gm['config']
    if (c['temperature'], c['n'], c['max_tokens']) != (0.0, 1, 4096): issues.append((name, 'greedy config'))
    gold = {r['id']: r['gold'] for r in inp}; mine = [gsm_ok(r['text'], gold[r['id']]) for r in raw]
    n_g += len(raw); d = [(a, l) for a, l in zip(mine, labs) if a != bool(l['correct'])]; dis_g += len(d); paths.update(l['score_path'] for _, l in d)
    G[model, lab, seed, lr] = {l['id']: bool(l['correct']) for l in labs}
    info = {'acc': 100 * sum(bool(l['correct']) for l in labs) / 1319, 'capped': sum(bool(r['length_capped']) for r in raw), 'nobox': sum(last_box(r['text']) is None for r in raw)}
    if shape:
        tm = json.loads(z.read('training/MANIFEST.json')); cfg = tm['config']; st = json.loads(z.read('training/checkpoint/trainer_state.json'))
        steps = shape[0] * shape[1] * shape[2] // 8; losses = [(x['step'], x['loss']) for x in st['log_history'] if 'loss' in x]
        if (cfg['learning_rate'], cfg['seed'], cfg['data_seed'], cfg['num_train_epochs']) != (lr, seed, seed, shape[2]): issues.append((name, 'recipe'))
        if (cfg['per_device_train_batch_size'], cfg['gradient_accumulation_steps'], cfg['lr_scheduler_type'], cfg['finetuning_type']) != (8, 1, 'cosine', 'full'): issues.append((name, 'recipe fixed fields'))
        if not tm['dataset']['sha256'].startswith(GSM[shape[0], shape[1]]) or H(z.read('training/inputs/examples.jsonl')) != tm['dataset']['sha256']: issues.append((name, 'training file'))
        if tm['dose']['expected_updates'] != steps or st['global_step'] != steps or [s for s, _ in losses] != list(range(1, steps + 1)) or not all(math.isfinite(v) for _, v in losses): issues.append((name, 'steps or loss log'))
        if fresh:
            new_fits += 1
            if tm['code_commit'] != SCIENCE or gm['code_commit'] != SCIENCE: issues.append((name, 'science commit ' + tm['code_commit'][:8]))
            cards[json.loads(z.read('training/TIMING.json'))['hardware'].split(',')[0]] += 1
        first.setdefault((model, shape[0], shape[1], seed), set()).add(losses[0][1]); info['last64'] = sum(v for _, v in losses[-64:]) / 64
        if c.get('checkpoint_manifest_sha256') != H(z.read('training/CHECKPOINT_FILES.json')): issues.append((name, 'checkpoint binding'))
    diag.setdefault(name, {})['greedy'] = info
    return ids, dict(c, _template=gm['chat_template_sha256'])

def load_sampled(name, path, sha):
    global n_s, dis_s
    grp, model, lab, shape, lr, seed = parse(name)
    if H(path.read_bytes()) != sha: issues.append((name, 'sampled archive hash'))
    z = zipfile.ZipFile(path); inp = [json.loads(l) for l in z.read('evaluation/inputs.jsonl').splitlines()]; ids = [r['id'] for r in inp]; pos = {q: i for i, q in enumerate(ids)}
    raw = [json.loads(l) for l in z.read('evaluation/generation/raw.jsonl').splitlines()]; labs = [json.loads(l) for l in z.read('scores/labels.jsonl').splitlines()]
    gm = json.loads(z.read('evaluation/generation/MANIFEST.json')); c = dict(gm['config'], _template=gm['chat_template_sha256'])
    if (c['temperature'], c['n'], c['top_p'], c['max_tokens']) != (0.7, 8, 1.0, 4096): issues.append((name, 'sampled config'))
    if ids != order or len(raw) != 10552 or any(r['sampling_seed'] != 20261203 + 8 * pos[r['id']] + r['draw'] for r in raw): issues.append((name, 'sampling seeds'))
    if [(r['id'], r['draw']) for r in raw] != [(q, d) for d in range(8) for q in ids] or [(l['id'], l['draw']) for l in labs] != [(r['id'], r['draw']) for r in raw]: issues.append((name, 'sampled order'))
    gold = {r['id']: r['gold'] for r in inp}; mine = [gsm_ok(r['text'], gold[r['id']]) for r in raw]
    n_s += len(raw); d = [(a, l) for a, l in zip(mine, labs) if a != bool(l['correct'])]; dis_s += len(d); paths.update(l['score_path'] for _, l in d)
    f = Counter()
    for l in labs: f[l['id']] += bool(l['correct'])
    S[model, lab, seed, lr] = {q: f[q] / 8 for q in ids}
    diag.setdefault(name, {})['sampled'] = {'acc': 100 * sum(f.values()) / 10552, 'capped': sum(bool(r['length_capped']) for r in raw)}
    return c

print('[1] Archives, recipes, sampling streams')
gcfg = {}
for name, v in hist.items(): gcfg[name] = load_greedy(name, REP / v['archive'], v['sha256'], False)[1]
for name, v in idx['endpoints'].items():
    if 'greedy' in v: gcfg[name] = load_greedy(name, RES / v['greedy']['archive'], v['greedy']['sha256'], True)[1]
for name, v in idx['endpoints'].items():
    if 'sampled' in v:
        c = load_sampled(name, RES / v['sampled']['archive'], v['sampled']['sha256']); g = gcfg[name]
        # chat_template_file is the path of the checkout that ran the evaluation; the template bytes are compared by hash instead
        skip = ('temperature', 'n', 'chat_template_file')
        if {k: x for k, x in c.items() if k not in skip} != {k: x for k, x in g.items() if k not in skip}: issues.append((name, 'sampled request differs from greedy beyond temperature and draws'))
check('%d greedy archives (%d from this release, %d earlier) and %d sampled archives: hashes, question order, decoding settings, recipes, step counts, loss logs, checkpoint bindings, draw seeds' % (
    len(G), sum('greedy' in v for v in idx['endpoints'].values()), len(hist), len(S)), not issues and idx['science_commit'] == SCIENCE, str(issues[:5]))
check('54 trainings in this release (52 fixed and the two conditional P cells at 3e-7), all at the reviewed commit 0b780449', new_fits == 54, '%d; cards %s' % (new_fits, dict(cards)))
check('first-step loss is identical within every group of runs sharing student, training file and seed', all(len(v) == 1 for v in first.values()), '%d groups' % len(first))
print('      re-scored with my extraction: %d greedy responses, %d differ; %d sampled responses, %d differ; score paths of the differing ones: %s' % (n_g, dis_g, n_s, dis_s, dict(paths)))
check('every response where my extraction disagrees was credited by the math-verify fallback (an unevaluated expression in the box); none the other way round', set(paths) <= {'math_verify_fallback'})

print('\n[2] Endpoint numbers against the published ANALYSIS.json')
bad = []
for name, d in diag.items():
    for metric, v in d.items():
        p = pub['endpoints'][name][metric]
        if abs(p['accuracy_pct'] - v['acc']) > 1e-9 or p['length_cap_count'] != v['capped'] or (metric == 'greedy' and p['no_boxed_answer_count'] != v['nobox']) or ('last64' in v and abs(p['last_64_optimizer_steps_mean_loss'] - v['last64']) > 1e-9):
            bad.append((name, metric))
check('accuracy, length-capped count, no-box count and final training loss of all %d evaluations equal the published values' % sum(len(d) for d in diag.values()), not bad and set(diag) == set(pub['endpoints']), str(bad[:4]))


def boot(delta):
    delta = np.asarray(delta, dtype=np.float64); rng = np.random.Generator(np.random.PCG64(20261111)); s = np.empty(10000)
    for a in range(0, 10000, 128):
        b = min(a + 128, 10000); ix = rng.integers(0, len(delta), size=(b - a, len(delta))); s[a:b] = delta[ix].mean(axis=1) * 100
    lo, hi = np.quantile(s, [.025, .975], method='linear'); return float(delta.mean() * 100), float(lo), float(hi)

def my_select(tab, ids):
    best, top = None, None
    for lr in sorted(tab):
        t = sum(tab[lr][q] for q in ids)
        if top is None or t > top: best, top = lr, t
    return best

def my_fit(by_seed):
    common = sorted(set.intersection(*(set(t) for t in by_seed.values())))
    mean = {lr: {q: sum(t[lr][q] for t in by_seed.values()) / len(by_seed) for q in order} for lr in common}
    odd, even = order[0::2], order[1::2]
    for_even, for_odd, whole = my_select(mean, odd), my_select(mean, even), my_select(mean, order)
    return {s: {q: t[for_odd if i % 2 == 0 else for_even][q] for i, q in enumerate(order)} for s, t in by_seed.items()}, (for_even, for_odd, whole)

def my_contrast(fa, fb):
    seeds = sorted(fa)
    d = [sum(float(fa[s][q]) - float(fb[s][q]) for s in seeds) / len(seeds) for q in order]; point, lo, hi = boot(d)
    per = [100 * sum(float(fa[s][q]) - float(fb[s][q]) for q in order) / len(order) for s in seeds]
    thr = abs(point) >= 3 and (lo > 0 or hi < 0)
    if len(seeds) == 1: cls = 'threshold_met' if thr else 'below_threshold'
    elif thr and (all(x > 0 for x in per) or all(x < 0 for x in per)): cls = 'clear'
    elif lo > -3 and hi < 3: cls = 'equivalent'
    else: cls = 'indeterminate'
    return dict(point=point, lo=lo, hi=hi, cls=cls)

PAIRS = (('P', 'L'), ('P', 'K8'), ('P', 'R'), ('L', 'R'), ('K8', 'R'))
acc = lambda m, l, s, r: 100 * sum(G[m, l, s, r].values()) / 1319
def table(vals, m, seeds, metric):
    out = {}
    for lab in SH:
        base = (1e-6, 3e-6, 1e-5) if m == ANCHOR else (1e-6, 3e-6, 1e-5, 3e-5)
        c = {r: sum(G[m, lab, 17, r].values()) for r in ((1e-6, 3e-6) if m == ANCHOR else base)}
        top = max(c.values()); best = [r for r in c if c[r] == top]
        extra = 3e-7 if best == [1e-6] else (1e-4 if (m != ANCHOR and best == [3e-5]) else None)
        out[lab] = {}
        for s in seeds:
            rates = list(base) + ([3e-5] if (m == ANCHOR and s == 17 and metric == 'greedy') else []) + ([extra] if extra is not None else [])
            out[lab][s] = {r: vals[m, lab, s, r] for r in rates}
    return out
def tuned(vals, m, seeds, metric):
    t = table(vals, m, seeds, metric); f = {lab: my_fit(t[lab]) for lab in SH}
    return {(a, b): my_contrast(f[a][0], f[b][0]) for a, b in PAIRS}, {lab: f[lab][1] for lab in SH}

print('\n[3] Cross-fitted contrasts with my separate implementation')
B, Q = 'llama_base', 'qwen_instruct'
h3g, sel3 = tuned(G, ANCHOR, (17, 29), 'greedy'); h3s, _ = tuned(S, ANCHOR, (17, 29), 'sampled'); hb, selb = tuned(G, B, (17,), 'greedy'); hq, selq = tuned(G, Q, (17,), 'greedy')
V = pub['metrics']; okc = oks = True
close = lambda t, c: abs(t['delta_pp'] - c['point']) < 1e-9 and abs(t['lower95_pp'] - c['lo']) < 1e-9 and abs(t['upper95_pp'] - c['hi']) < 1e-9 and t['classification'] == c['cls']
for metric, view, my in (('greedy', 'h3_pooled', h3g), ('sampled', 'h3_pooled', h3s), ('greedy', 'h4_llama_base', hb), ('greedy', 'h4_qwen_instruct', hq)):
    for (a, b), c in my.items(): okc &= close(V[metric][view]['crossfit_contrasts'][f'{a}_minus_{b}'], c)
for view, sel in (('h3_pooled', sel3), ('h4_llama_base', selb), ('h4_qwen_instruct', selq)):
    for lab, (fe, fo, whole) in sel.items():
        t = V['greedy'][view]['arms'][lab]
        oks &= (t['selection']['selected_on_odd_applied_to_even'], t['selection']['selected_on_even_applied_to_odd'], t['full_test_upper_bound']['selected_on_all']) == (fe, fo, whole)
check('the 20 cross-fitted contrasts (anchor greedy and sampled over two seeds; Llama base and Qwen Instruct on one seed) equal the published points, intervals and classes to 1e-9', okc)
check('odd-half, even-half and whole-test learning-rate selections equal the published ones for all 12 arms', oks)
fixed = lambda x, y: my_contrast({s: G[ANCHOR, x, s, 1e-5] for s in (17, 29)}, {s: G[ANCHOR, y, s, 1e-5] for s in (17, 29)})
fx = {('P', 'K8'): fixed('P', 'K8'), ('L', 'R'): fixed('L', 'R')}
u = my_contrast({17: G[ANCHOR, 'L', 17, 3e-6]}, {17: G[ANCHOR, 'U', 17, 0]})
line = [acc(ANCHOR, l, 17, 3e-6) for l in ('P', 'S2', 'S4', 'K8')]
mine = {'H3-a': acc(ANCHOR, 'L', 17, 3e-6) > acc(ANCHOR, 'L', 17, 1e-6), 'H3-b': acc(ANCHOR, 'R', 17, 1e-6) >= acc(ANCHOR, 'R', 17, 3e-6),
        'H3-c': all(abs(acc(ANCHOR, l, 17, 1e-6) - acc(ANCHOR, l, 17, 3e-6)) <= 3 for l in ('P', 'K8')), 'H3-d': acc(ANCHOR, 'K8', 29, 3e-6) - acc(ANCHOR, 'P', 29, 3e-6) >= -3,
        'H3-e': h3g['P', 'L']['cls'] == 'clear', 'H3-f': h3g['P', 'K8']['cls'] != 'clear', 'H3-g': h3s['P', 'K8']['cls'] == 'equivalent', 'H3-h': h3g['L', 'R']['cls'] != 'clear',
        'H3-i': h3g['P', 'R']['cls'] == 'clear', 'H3-j': h3g['K8', 'R']['cls'] == 'clear', 'H3-k': fx['P', 'K8']['cls'] == 'clear' and fx['L', 'R']['cls'] == 'clear',
        'U1-a': u['point'] >= 3 and (u['lo'] > 0 or u['hi'] < 0), 'U1-b': acc(Q, 'U', 17, 0) < max(acc(Q, 'L', 17, r) for r in (1e-6, 3e-6, 1e-5, 3e-5)),
        'T1-a': max(line) - min(line) <= 3.5, 'T1-b': acc(ANCHOR, 'S4', 17, 1e-5) - acc(ANCHOR, 'K8', 17, 1e-5) >= 3, 'T1-c': acc(ANCHOR, 'P', 17, 3e-6) - acc(ANCHOR, 'E8', 17, 3e-6) <= 6,
        'H4-a': sum(selb[l][2] >= 1e-5 for l in SH) >= 3, 'H4-b': hb['P', 'L']['cls'] == 'threshold_met', 'H4-c': hb['P', 'K8']['cls'] == 'threshold_met', 'H4-d': hb['K8', 'R']['cls'] == 'threshold_met',
        'H4-e': sum(selq[l][2] <= 3e-6 for l in SH) >= 3, 'H4-f': hq['P', 'K8']['cls'] == 'below_threshold', 'H4-g': hq['P', 'R']['cls'] == 'threshold_met',
        'H4-h': all(acc(Q, l, 17, 3e-5) < acc(Q, l, 17, 1e-5) for l in SH)}
check('all 24 predictions come out as published (20 supported; H3-b, T1-c, H4-a, H4-f not)', mine == pub['predictions'] and sum(mine.values()) == 20, str({k: (mine[k], pub['predictions'][k]) for k in mine if mine[k] != pub['predictions'][k]}))
check('every supported directional prediction has the intended sign', all(c['point'] > 0 for c in (h3g['P', 'L'], h3g['P', 'R'], h3g['K8', 'R'], fx['P', 'K8'], fx['L', 'R'], hb['P', 'L'], hb['P', 'K8'], hb['K8', 'R'], hq['P', 'R'])))

print('\n      Llama Instruct x GSM8K, each allocation at its own best rate (pp, 95% interval):')
for (a, b) in PAIRS:
    g, s = h3g[a, b], h3s[a, b]; print('        %-2s - %-2s  greedy %+6.2f [%+5.2f, %+5.2f] %-13s  sampled %+6.2f [%+5.2f, %+5.2f] %s' % (a, b, g['point'], g['lo'], g['hi'], g['cls'], s['point'], s['lo'], s['hi'], s['cls']))
for nm, hh in (('Llama base', hb), ('Qwen Instruct', hq)):
    print('      %s (seed 17):' % nm, '; '.join('%s-%s %+.2f [%+.2f, %+.2f] %s' % (a, b, c['point'], c['lo'], c['hi'], c['cls']) for (a, b), c in hh.items()))
print('      fixed 1e-5 (two seeds): P-K8 %+.2f [%+.2f, %+.2f]; L-R %+.2f [%+.2f, %+.2f]' % (fx['P', 'K8']['point'], fx['P', 'K8']['lo'], fx['P', 'K8']['hi'], fx['L', 'R']['point'], fx['L', 'R']['lo'], fx['L', 'R']['hi']))
n_ok = sum(v for _, v in results); print('\nchecks passed: %d of %d' % (n_ok, len(results)))
json.dump({'release': 'amendment11_addendum6_results_v1', 'science_commit': SCIENCE, 'greedy_responses_rescored': n_g, 'greedy_differ': dis_g, 'sampled_responses_rescored': n_s, 'sampled_differ': dis_s,
           'checks': [{'check': t, 'passed': v} for t, v in results]}, open(sys.argv[2], 'w'), indent=1)
sys.exit(0 if n_ok == len(results) else 1)
