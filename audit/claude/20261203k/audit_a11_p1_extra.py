"""P1, further analysis and bookkeeping (after audit_a11_p1.py): separating "states a boxed final answer" from "gets it right",
and the checkpoint retirement records.

Usage: python audit_a11_p1_extra.py PACKETS PATH/audit_a11_min.py RETIRED_DIR
Uses the official labels (re-scored independently in audit_a11_p1.py). Exploratory: none of this was registered.
"""
import importlib.util, json, os, sys
packets, lib, RET = sys.argv[1], sys.argv[2], sys.argv[3].rstrip('/') + '/'
sys.argv = [lib, packets, 'none']
spec = importlib.util.spec_from_file_location('a11min', lib); A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
X, J, sha, rows = A.X, A.J, A.sha, A.rows
SETTINGS = ('qwen_instruct_math', 'llama_instruct_math', 'llama_base_gsm8k'); SIZES = (0, 16, 32, 64, 128, 256, 512, 4096)
def folder(s, P):
    return X + (f'ref_tier1_{s}_s17_v1_' + ('L' if P == 512 else 'P') if P >= 512 else f'a11_p1_{s}_' + ('base' if P == 0 else f'p{P}_k1_e2') + '_s17_v1_greedy_v1')
out = {}
for s in SETTINGS:
    D = {}
    for P in SIZES:
        d = folder(s, P); raw = rows(d + '/evaluation/generation/raw.jsonl'); lab = {l['id']: bool(l['correct']) for l in rows(d + '/scores/labels.jsonl')}
        D[P] = dict(lab=lab, boxed={r['id'] for r in raw if A.last_box(r['text']) is not None}, ended={r['id'] for r in raw if r['finish_reason'] != 'length'})
    ids = sorted(D[0]['lab']); n = len(ids); out[s] = {}
    print('\n[%s]' % s)
    print('  problems | accuracy | states a boxed answer | accuracy among those | ends normally with a box | accuracy among those')
    for P in SIZES:
        x = D[P]; b = x['boxed']; eb = x['boxed'] & x['ended']; c = sum(x['lab'].values())
        out[s][P] = dict(accuracy=round(100 * c / n, 2), boxed=len(b), acc_boxed=round(100 * sum(x['lab'][i] for i in b) / max(1, len(b)), 2), ended_boxed=len(eb), acc_ended_boxed=round(100 * sum(x['lab'][i] for i in eb) / max(1, len(eb)), 2))
        o = out[s][P]; print('  %8d | %6.2f%% | %4d (%.1f%%) | %6.2f%% | %4d (%.1f%%) | %6.2f%%' % (P, o['accuracy'], o['boxed'], 100 * o['boxed'] / n, o['acc_boxed'], o['ended_boxed'], 100 * o['ended_boxed'] / n, o['acc_ended_boxed']))
    print('  same questions, both runs state a boxed answer (paired; reference run = 512 problems):')
    for P in (0, 16, 32, 64, 128, 256, 4096):
        both = [i for i in ids if i in D[P]['boxed'] and i in D[512]['boxed']]
        if len(both) < 50: print('     %4d vs 512: only %d common questions' % (P, len(both))); continue
        c = A.contrast(D[512]['lab'], D[P]['lab'], both); out[s][f'512-{P} common'] = dict(c, n=len(both))
        print('     512 - %-4d on %4d common questions: %+6.2f [%+6.2f, %+6.2f]   (accuracy there: %.2f%% vs %.2f%%)' % (P, len(both), c['delta'], c['lo'], c['hi'], 100 * sum(D[512]['lab'][i] for i in both) / len(both), 100 * sum(D[P]['lab'][i] for i in both) / len(both)))
print('\n[checkpoint retirement records]')
recs = sorted(os.listdir(RET)); good = True; late = True
for f in recs:
    r = J(RET + f); name = r['run_name'] + '_greedy_v1'; d = X + name + '/'
    ck = J(d + 'training/CHECKPOINT_FILES.json'); files = {x['path']: x for x in (ck['files'] if isinstance(ck, dict) else ck)}
    good &= r['run_name'].startswith('a11_p1_') and r['checkpoint_manifest_sha256'] == sha(d + 'training/CHECKPOINT_FILES.json') and r['evidence_sha256'] == sha(X + 'zips/' + name + '.zip') and r['tier'] == 'published_p1' \
        and all(files[w['path']]['sha256'] == w['sha256'] and files[w['path']]['bytes'] == w['bytes'] for w in r['weights']) and r['weight_bytes'] == sum(w['bytes'] for w in r['weights'])
    te = J(d + 'evaluation/TIMING.json'); ev = J(X + f'routing/{name}_eval.json')['started_utc']
    late &= r['started_utc'] > ev
print('  %d records, all for P1 runs; each binds the checkpoint manifest, the evidence archive and the weight files of its packet: %s | each retirement began after that run\'s evaluation had started: %s' % (len(recs), good, late))
print('  retired weight bytes in total: %.1f GiB' % (sum(J(RET + f)['weight_bytes'] for f in recs) / 2 ** 30))
json.dump(out, open(X + 'AUDIT_P1_extra.json', 'w'), indent=1, default=str)
