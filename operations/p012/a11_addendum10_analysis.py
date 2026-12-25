"""Exploratory S1 and S2 only. No C1 decision reads this module.

Rows are registered requests (block, model, task, draw, n, epochs, lr,
solution, seed, run_id) plus val_correct, greedy and boxed. The last two
are ID -> 0/1 dictionaries for a full test, absent or None for validation
losers. The S1 val_correct field is absent or None. Epochs are plural.
Run 'references' to rebuild the portable, text-free old S1 control labels.
Run 'analyze ROWS.json' on complete blocks only.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from operations.p012 import a11_addendum9_analysis as c1

PROTOCOL = "2148643bb16ea609d878d9f5c991c7838e053ecb"
AMENDMENT = "27effac9ae6d74ac5d65e482621fa743a0519352"
DOCUMENT_SHA = "9d6f8f18d06ebf18fc355fa04ce54acd7fce00dd082a0365c8e08a20eff0efa8"
REVIEW = c1.REPORTS/"amendment11_addendum10_review_v1"
REFERENCE_SHA = "ce5e188a736bd9812156bcda795689c1a154e4b6eae4140598e5aa7ec51c5c0e"
LI = "llama_instruct"
TASKS = {LI: "math", "qwen_instruct": "math", "llama_base": "gsm8k"}
SIZES = (16, 32, 64, 128)
RATES = (1e-6, 3e-6, 1e-5)
S2_CELLS = ((32, 2), (32, 16), (256, 2))
OLD = tuple((m, n, e) for m in TASKS for n, e in
            [*((n, 2) for n in (*SIZES, 256, 512)), (512, 16)])
PREDICTIONS = {
    "S1-a": (80, "Llama Instruct MATH, both N16 and N32 gain at least 3 pp from 16 vs 2 epochs."),
    "S1-b": (70, "Llama Instruct MATH, N128 loses accuracy at 16 vs 2 epochs."),
    "S1-c": (70, "For at least two students, mean gain at N16/32 exceeds mean gain at N128/512 by at least 5 pp."),
    "S1-d": (65, "Llama Instruct MATH N32 gains at least 20 pp in extractable answers and at most 2 pp in accuracy among them."),
    "S1-e": (70, "At least seven of nine 8N two-epoch controls match or beat N at 16 epochs."),
    "S2-a": (70, "At N32 the pooled 16 minus 2 epoch difference is clear under Addendum 9 section 2.6."),
    "S2-b": (75, "Pooled N256 at 2 epochs exceeds N32 at 16 epochs."),
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, indent=2, allow_nan=False, ensure_ascii=False)+"\n").encode()


def pct(x, n):
    return 100*x/n if n else None


def summary(row):
    total = len(row["greedy"])
    correct = sum(row["greedy"].values())
    boxed = sum(row["boxed"].values())
    return dict(questions=total, correct=correct, boxed=boxed, accuracy_pct=pct(correct, total),
                boxed_pct=pct(boxed, total), accuracy_among_boxed_pct=pct(correct, boxed))


def archive_path(model, n, epochs):
    task = TASKS[model]
    if n == 512:
        return c1.REPORTS/f"tier1_{model}_{task}_s17_v1"/("L_evidence.zip" if epochs == 2 else "R_evidence.zip")
    return c1.REPORTS/"amendment11_p1_s17_v1"/f"a11_p1_{model}_{task}_p{n}_k1_e2_s17_v1_greedy_v1.zip"


def extract_archive(model, n, epochs):
    """Retain the archived correctness calls and recompute last-box extraction from native text."""
    from experiments.p012.evaluation import extract_answer
    path = archive_path(model, n, epochs)
    task = TASKS[model]
    with ZipFile(path) as z:
        require(len(set(z.namelist())) == len(z.namelist()), "Duplicate archive member")
        training = json.loads(z.read("training/MANIFEST.json"))["config"]
        gen = z.read("evaluation/generation/MANIFEST.json")
        manifest = json.loads(gen)
        cfg = manifest["config"]
        done = json.loads(z.read("evaluation/generation/GENERATION_COMPLETE.json"))
        score = json.loads(z.read("scores/MANIFEST.json"))
        totals = json.loads(z.read("scores/SUMMARY.json"))
        test = z.read("evaluation/inputs.jsonl")
        raw = z.read("evaluation/generation/raw.jsonl")
        labels = z.read("scores/labels.jsonl")
        require((training["learning_rate"], training["num_train_epochs"], training["seed"]) == (1e-5, epochs, 17)
                and len(z.read("training/inputs/examples.jsonl").splitlines()) == n, "Old training dose changed")
        require((cfg["protocol"], cfg["task"], cfg["n"], cfg["temperature"], cfg["max_tokens"]) ==
                ("omi2", task, 1, 0, 4096) and done["requests"] == done["draws"] == c1.N[task],
                "Wrong reference evaluation")
        require(digest(test) == manifest["input_sha256"] == score["input_sha256"]
                and digest(raw) == done["raw_sha256"] == score["raw_sha256"]
                and digest(gen) == score["generation_manifest_sha256"]
                and digest(labels) == score["labels_sha256"], "Old score chain mismatch")
    ids, codes = [], []
    for a, b, line in zip(test.splitlines(), raw.splitlines(), labels.splitlines(), strict=True):
        uid = json.loads(a)["id"]
        response, label = json.loads(b), json.loads(line)
        require(type(uid) is str and uid == response["id"] == label["id"] and
                response["draw"] == label["draw"] == 0 and type(label["correct"]) is bool, "Unpaired old evidence")
        boxed = extract_answer(response["text"], "omi2") is not None
        require(boxed == (label["answer"] is not None) and (boxed or not label["correct"]), "Box extraction drift")
        ids.append(uid)
        codes.append(str(int(boxed) + int(label["correct"])))
    require(len(set(ids)) == len(ids) == c1.N[task] and codes.count("2")/len(ids) == totals["accuracy"],
            "Incomplete old data or inconsistent summary")
    return ids, dict(model=model, task=task, n=n, epochs=epochs, lr=1e-5, seed=17, archive=str(path),
                     sha256=digest(path.read_bytes()), raw_sha256=digest(raw), labels_sha256=digest(labels),
                     test_sha256=digest(test), labels="".join(codes))


def extract_references():
    ids, tests, rows = {}, {}, []
    audit = json.loads((REVIEW/"DATA_CHECKS.json").read_bytes())
    approved = {(r["model"], r["n"], r["epochs"]): r for r in audit["s1_controls"]}
    require(len(approved) == len(audit["s1_controls"]) == len(OLD), "Missing old data controls")
    for key in OLD:
        order, row = extract_archive(*key)
        task = row["task"]
        require(all(approved[key][k] == v for k,v in row.items() if k != "labels") and
                row["test_sha256"] == audit["endpoints"][task]["test_sha256"],
                "Different old or new task bindings")
        require(order == ids.setdefault(task, order) and row["test_sha256"] == tests.setdefault(task, row["test_sha256"]),
                "Different reference test order or bytes")
        rows.append(row)
    return dict(protocol=PROTOCOL, coding="One digit per test ID in order. 0 missing box, 1 boxed wrong, 2 boxed correct.",
                ids=ids, rows=rows)


def load_references():
    path = REVIEW/"REFERENCES.json"
    binary = path.read_bytes()
    require(digest(binary) == REFERENCE_SHA, "Changed historical S1 evidence")
    doc = json.loads(binary)
    result = {}
    for row in doc["rows"]:
        ids = doc["ids"][row["task"]]
        labels = dict(zip(ids, row["labels"], strict=True))
        result[row["model"], row["n"], row["epochs"]] = dict(
            greedy={q:int(v == "2") for q, v in labels.items()}, boxed={q:int(v != "0") for q, v in labels.items()})
    require(set(result) == set(OLD), "Wrong old control set")
    return result


def select_rate(counts):
    require(len(counts) == 3, "Three validation counts required")
    values = {float(lr):c1.checked_count(n) for lr, n in counts.items()}
    require(set(values) == set(RATES), "Validation grid mismatch")
    return c1.best(values)


def labels(row, ids):
    for key in ("greedy", "boxed"):
        values = row.get(key)
        require(isinstance(values, dict) and values.keys() == ids and all(
            type(x) in (int, bool) and x in (0, 1) for x in values.values()), "Unpaired or invalid "+key)
    require(all(row["greedy"][q] <= row["boxed"][q] for q in ids), "Correct answer without extractable box")


def _s1_key(row):
    key = row["model"], row["n"]
    require(row["block"] == "S1" and key[0] in TASKS and TASKS[key[0]] == row["task"] and
            key[1] in SIZES and row["draw"] is None and row["solution"] == "main" and
            row["epochs"] == 16 and row["seed"] == 17 and row["lr"] == 1e-5 and row.get("val_correct") is None,
            "Unregistered S1 result")
    return key


def s2_gate(rows, references=None):
    """Section 5 fixes one comparison. S1-a and the N16 outcome never enter this decision."""
    candidates = [row for row in rows if row["block"] == "S1" and _s1_key(row) == (LI, 32)]
    if not candidates:
        return dict(run=False, reason="pending_n32")
    require(len(candidates) == 1, "Duplicate S1 gate cell")
    ref = (references if references is not None else load_references())[LI, 32, 2]
    baseline, selected = ref["greedy"], candidates[0]
    require(len(baseline) == 5000, "Incomplete S1 gate reference")
    labels(selected, baseline.keys())
    a, b = sum(selected["greedy"].values()), sum(baseline.values())
    passed = a-b >= 150
    return dict(run=passed, reason="n32_ge_3pp" if passed else "n32_lt_3pp", n=32, questions=5000,
                correct_2=b, correct_16=a, threshold_correct=b+150, delta_pp=pct(a-b, 5000))


def _bootstrap(pairs, ids, *, conditional=False):
    """Resample identical question indices for all terms, preserving each arm's own box denominator."""
    import numpy as np
    masks = []
    weights = []
    for row, sign in pairs:
        good = np.array([int(row["greedy"][q]) for q in ids], dtype=np.int32)
        weights.append(sign*good)
        if conditional:
            masks.append(np.array([int(row["boxed"][q]) for q in ids], dtype=np.int32))
    n = len(ids)
    total = sum(weights)
    if not conditional and len(pairs) == 2:
        return c1.bootstrap(total)
    rng = np.random.Generator(np.random.PCG64(c1.SEED))
    stats = np.empty(c1.REPLICATES, dtype=np.float64)
    point = pct(int(total.sum()), n)
    if conditional:
        point = (float(100*sum(Fraction(int(w.sum()), int(m.sum())) for w, m in zip(weights, masks, strict=True)))
                 if all(m.any() for m in masks) else None)
    for i in range(0, len(stats), 128):
        chunk = stats[i:i+128]
        index = rng.integers(0, n, size=(len(chunk), n))
        if conditional:
            with np.errstate(divide="ignore", invalid="ignore"):
                chunk[:] = sum(w[index].sum(axis=1)/m[index].sum(axis=1) for w, m in zip(weights, masks, strict=True))*100
        else:
            chunk[:] = total[index].sum(axis=1)*100/n
    finite = stats[np.isfinite(stats)]
    lo, hi = (map(float, np.quantile(finite, [.025, .975], method="linear"))
              if len(finite) else (None, None))
    return dict(n_questions=n, delta_pp=point, lower95_pp=lo, upper95_pp=hi,
                ci_excludes_zero=None if lo is None else lo > 0 or hi < 0,
                undefined_replicates=len(stats)-len(finite), draws_sha256=digest(finite.astype("<f8").tobytes()))


def paired(left, right):
    ids = sorted(right["greedy"])
    require(left["greedy"].keys() == right["greedy"].keys(), "Unpaired test IDs")
    return dict(accuracy=_bootstrap([(left, 1), (right, -1)], ids),
                boxed=c1.bootstrap([int(left["boxed"][q])-int(right["boxed"][q]) for q in ids]),
                accuracy_among_boxed=_bootstrap([(left, 1), (right, -1)], ids, conditional=True))


def s1_analysis(rows, refs):
    cells = dict(refs)
    require(len(rows) == 12 and {_s1_key(row) for row in rows} == {(m,n) for m in TASKS for n in SIZES},
            "Expect the twelve unique S1 fits")
    for row in rows:
        m, n = _s1_key(row)
        labels(row, refs[m, n, 2]["greedy"].keys())
        cells[m, n, 16] = row
    models, small_advantages = {}, {}
    more_questions_win = 0
    for m, task in TASKS.items():
        levels, changes, more, gains = {}, {}, {}, {}
        for n in (*SIZES, 256, 512):
            levels[n] = {e:summary(cells[m,n,e]) for e in (2, 16) if (m,n,e) in cells}
            if n == 256:
                continue
            changes[n] = paired(cells[m,n,16], cells[m,n,2])
            gains[n] = levels[n][16]["correct"] - levels[n][2]["correct"]
            if n <= 64:
                more[n] = paired(cells[m,8*n,2], cells[m,n,16])
                more_questions_win += more[n]["accuracy"]["delta_pp"] >= 0
        advantage = Fraction(100*(gains[16]+gains[32]-gains[128]-gains[512]), 2*c1.N[task])
        small_advantages[m] = advantage >= 5
        models[m] = dict(task=task, levels=levels, repeat_minus_two=changes, more_questions_minus_repeat=more,
                         small_minus_large_gain_pp=float(advantage))
    li = models[LI]
    gain = {n:v["accuracy"]["delta_pp"] for n, v in li["repeat_minus_two"].items()}
    a, b = li["levels"][32][16], li["levels"][32][2]
    box_test = None
    if a["boxed"] and b["boxed"]:
        rise = Fraction(a["correct"], a["boxed"])-Fraction(b["correct"], b["boxed"])
        box_test = a["boxed"]-b["boxed"] >= 1000 and 100*rise <= 2
    verdict = {"S1-a": min(gain[16],gain[32]) >= 3, "S1-b": gain[128] < 0,
               "S1-c": sum(small_advantages.values()) >= 2, "S1-d": box_test, "S1-e": more_questions_win >= 7}
    return dict(models=models, students_at_least_5pp=sum(small_advantages.values()),
                more_questions_noninferior_count=more_questions_win), verdict


def select_tests(rows, ids):
    selected, decisions = {}, []
    groups = defaultdict(dict)
    expected = {(d,n,e) for d in c1.DRAWS for n,e in S2_CELLS}
    for row in rows:
        key = row["draw"], row["n"], row["epochs"]
        require(row["block"] == "S2" and row["task"] == "math" and row["model"] == LI and
                row["seed"] == 17 and row["solution"] == "main"
                and key in expected and row["lr"] not in groups[key], "Duplicate or unregistered selection cell")
        groups[key][row["lr"]] = row
    require(set(groups) == expected, "Missing validation groups")
    for key, group in sorted(groups.items()):
        counts = {rate:r["val_correct"] for rate, r in sorted(group.items())}
        chosen = select_rate(counts)
        for rate, row in group.items():
            if rate == chosen:
                labels(row, ids)
                selected[key] = row
            else:
                require(row.get("greedy") is None and row.get("boxed") is None, "A validation loser was tested")
        decisions.append(dict(coordinates=key, val_correct=counts, selected_lr=chosen,
                              run_id=selected[key]["run_id"], **summary(selected[key])))
    return selected, decisions


def s2_analysis(rows, ids):
    selected, decisions = select_tests(rows, ids)
    order = sorted(ids)

    def compare(left, right):
        diff = {}
        for d in c1.DRAWS:
            a, b = selected[d,*left]["greedy"], selected[d,*right]["greedy"]
            diff[d] = [int(a[q])-int(b[q]) for q in order]
        return c1.contrast(diff, 1)

    gain, more = compare((32,16),(32,2)), compare((256,2),(32,16))
    pooled = {f"{n}x{e}":pct(sum(sum(selected[d,n,e]["greedy"].values()) for d in c1.DRAWS),
                            len(order)*len(c1.DRAWS)) for n,e in S2_CELLS}
    result = dict(selection=decisions, pooled_accuracy_pct=pooled,
                  repeat_minus_two=gain, more_questions_minus_repeat=more,
                  more_questions_minus_two=compare((256,2),(32,2)))
    return result, {"S2-a": gain["pooled"]["classification"] == "clear", "S2-b": more["pooled"]["delta_pp"] > 0}


def interpret(verdict, s2):
    """Section 9 affects wording only. It cannot override the fixed section 5 gate."""
    notes = []
    if not verdict["S1-a"]:
        notes.append("Leave the discrepancy with prior results unexplained. Drop the proposed mechanism.")
    if verdict.get("S2-a") is False:
        notes.append("Keep S1 in the appendix as a single-run observation.")
    elif verdict["S1-a"]:
        if verdict["S1-d"] is False:
            notes.append("Report the size pattern only. Do not attribute it to answer formatting.")
        elif verdict["S1-b"] and verdict["S1-d"] and verdict.get("S2-a") and (
                s2["repeat_minus_two"]["pooled"]["delta_pp"] > 0):
            notes.append("The within-pipeline reversal is consistent with a transition as the short run learns "
                         "to finish answers. This does not establish a mechanism for another study.")
        else:
            notes.append("No registered explanation is established by these results.")
    return dict(guidance=notes, main_c1_figure_or_claims_changed=False,
                s1_limit="Only trends. Do not interpret individual S1 changes below 3 pp.",
                selection_rule="Section 5 alone controls S2 admission, including if S1-a fails on N16.")


def analyze(rows, references=None):
    """Analyze all completed S1 fits and any complete, conditionally admitted S2 block."""
    from experiments.p012.a11_addendum10_data import grid_rows, identity
    registry = {spec["run_id"]:spec for spec in (identity(*cell) for cell in grid_rows())}
    refs = references if references is not None else load_references()
    grouped = {"S1":[], "S2":[]}
    seen = set()
    for row in rows:
        require(row["block"] in grouped and row["run_id"] in registry and all(
                row[k] == v for k, v in registry[row["run_id"]].items() if k not in ("steps", "data_file"))
                and row["run_id"] not in seen, "Unregistered block or duplicate run")
        seen.add(row["run_id"])
        grouped[row["block"]].append(row)
    gates = {"S2":s2_gate(grouped["S1"], refs)}
    for block, gate in gates.items():
        require(gate["run"] or not grouped[block], "Ineligible "+block+" results")
    answer, verdict = s1_analysis(grouped["S1"], refs)
    blocks = {"S1":answer}
    if grouped["S2"]:
        blocks["S2"], other = s2_analysis(grouped["S2"], refs[LI,32,2]["greedy"].keys())
        verdict.update(other)
    predictions = {}
    for key, (confidence, statement) in PREDICTIONS.items():
        block = key[:2]
        status = ("evaluated" if verdict.get(key) is not None else "undefined_conditional_accuracy"
                  if block in blocks else "awaiting_results" if gates[block]["run"] else "not_admitted")
        predictions[key] = dict(confidence_pct=confidence, statement=statement, status=status, holds=verdict.get(key))
    return dict(protocol=PROTOCOL, amendment=AMENDMENT, review="pending", scope="exploratory", gates=gates, blocks=blocks,
                bootstrap=dict(replicates=c1.REPLICATES, seed=c1.SEED, unit="paired test question"),
                predictions=predictions, interpretation=interpret(verdict, blocks.get("S2")))


def reference_check(doc):
    """Exercise real paired 512 comparisons without treating any new run as observed."""
    refs = load_references()
    counts = {model:{f"{n}x{e}":summary(refs[m,n,e]) for m,n,e in OLD if m == model} for model in TASKS}
    deltas = {model:paired(refs[model,512,16], refs[model,512,2]) for model in TASKS}
    return dict(protocol=PROTOCOL, amendment=AMENDMENT, protocol_sha256=DOCUMENT_SHA, scope="Historical checks only",
                references_sha256=digest(encode(doc)), archives=len(doc["rows"]),
                paired_responses=sum(len(x["labels"]) for x in doc["rows"]),
                replicates=c1.REPLICATES, seed=c1.SEED, old_cells=counts, old_n512_repeat_minus_two=deltas,
                s2_required_correct=counts[LI]["32x2"]["correct"]+150, s2_gate=s2_gate([],refs))


def registration():
    return dict(protocol=PROTOCOL, amendment=AMENDMENT, protocol_sha256=DOCUMENT_SHA,
                scope="Exploratory. Each conditional block is judged only when admitted.",
                predictions={key:dict(confidence_pct=p, statement=text) for key,(p,text) in PREDICTIONS.items()},
                s2_gate="Section 5, Llama Instruct MATH N32 only. Section 9 governs interpretation.",
                s2_a="Clear in either direction as defined in Addendum 9. Section 9 support requires positive direction.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("references", "analyze"))
    parser.add_argument("rows", nargs="?", type=Path)
    args = parser.parse_args()
    if args.mode == "references":
        doc = extract_references()
        raw = encode(doc)
        require(digest(raw) == REFERENCE_SHA, "Re-extracted historical rows differ")
        REVIEW.mkdir(exist_ok=True)
        (REVIEW/"REFERENCES.json").write_bytes(raw)
        (REVIEW/"PREDICTIONS.json").write_bytes(encode(registration()))
        result = reference_check(doc)
        (REVIEW/"ANALYSIS_CHECKS.json").write_bytes(encode(result))
        print(json.dumps({k:result[k] for k in ("archives","paired_responses","references_sha256","s2_required_correct")}))
    else:
        if args.rows is None:
            parser.error("Supply a results JSON array")
        rows = json.loads(args.rows.read_bytes())
        print(encode(analyze(rows)).decode(), end="")


if __name__ == "__main__":
    main()
