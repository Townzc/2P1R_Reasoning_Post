"""Independent reconstruction of Addendum 8 comparisons from public question labels.

Run with NumPy 2.5.4. No imports from the training or analysis implementation.
"""
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from zipfile import ZipFile

import numpy as np

REPORTS = Path("reports/p012_20261111")
OLD = REPORTS / "amendment11_addendum7_results_v1"
RESULTS = REPORTS / "amendment11_addendum8_results_v1"
PREV = REPORTS / "amendment11_addendum6_results_v1"
A6 = REPORTS / "amendment11_addendum6_review_v1"
PKT = REPORTS / "amendment11_addendum7_review_b_v1"
B3 = REPORTS / "amendment11_b3_addendum5_v1"
GSM = ("llama_base", "qwen_instruct")
MATH = ("llama_instruct", "qwen_instruct")
ALLOCS = {"p512_k1_e2": "L", "p4096_k1_e2": "P", "p512_k8_e2": "K8",
          "p512_k1_e16": "R", "p512_k1_e4": "E4", "p512_k1_e8": "E8"}
RATES = (1e-6, 3e-6, 1e-5)
ARMS = ("L", "P", "K8", "R")
TOL = 2e-11


def read(path):
    return json.loads(path.read_bytes())


def check(condition, message):
    if not condition:
        raise ValueError(message)


def near(value, reference, description):
    check(abs(value - reference) <= TOL, description)


def resolve(root, row):
    name = root / row["archive"]
    check(name.resolve().is_relative_to(root.resolve()), "external reference")
    check(hashlib.sha256(name.read_bytes()).hexdigest() == row["sha256"], "digest mismatch")
    return name


class Labels:
    def __init__(self, n):
        self.n = n
        self.order = None
        self.values = {}
        self.capped = {}

    def add(self, coordinates, ids, numbers):
        check(coordinates not in self.values, "duplicate endpoint")
        check(len(ids) == len(set(ids)) == len(numbers) == self.n, "bad number of questions")
        if self.order is None:
            self.order = ids
        check(self.order == ids, "different question ordering")
        self.values[coordinates] = np.asarray(numbers, dtype=float)

    def numeric(self, key, metric, path):
        parsed = re.fullmatch(r"(?:h[34]|m[12]|s5|e2)_(\w+?)_(?:gsm8k|math)_(p\d+_k\d+_e\d+|base)(?:_lr(\dem\d+))?_s(17|29)", key)
        check(parsed is not None, "unexpected key")
        model, shape, lr, seed = parsed.groups()
        arm = ALLOCS.get(shape, shape)
        rate = float((lr or "1em05").replace("m", "-"))
        if shape == "base":
            rate = 0.0
        draws = 8 if metric == "sampled" else 1
        with ZipFile(path) as z:
            ids = [json.loads(row)["id"] for row in z.open("evaluation/inputs.jsonl")]
            responses = defaultdict(dict)
            for line in z.open("scores/labels.jsonl"):
                row = json.loads(line)
                record = responses[row["id"]]
                check(row["draw"] not in record and type(row["correct"]) is bool, "invalid draw")
                record[row["draw"]] = row["correct"]
        check(set(responses) == set(ids), "unpaired labels")
        check(all(set(row) == set(range(draws)) for row in responses.values()), "wrong sample size")
        self.add((model, arm, metric, int(seed), rate), ids, [sum(responses[q].values()) / draws for q in ids])

    def logiqa(self, arm, seed, rate, data, model="qwen_instruct"):
        rows = [json.loads(row) for row in data.splitlines()]
        ids, strict, tolerant = [], [], []
        capped = 0
        for row in rows:
            ids.append(row["id"])
            category = row["recognition_category"]
            capped += category == "length_limit"
            primary = category != "length_limit" and row["strict_prediction"] == row["gold"]
            relaxed = category in {"explicit_letter", "exact_option_text"} and row["recognized_letter"] == row["gold"]
            strict.append(primary)
            tolerant.append(primary or relaxed)
        self.capped[model, arm, seed, rate] = capped
        for metric, v in [("strict", strict), ("tolerant", tolerant)]:
            self.add((model, arm, metric, seed, rate), ids, v)


def drawcheck(delta):
    """Recompute the 10,000 joint draws in 250-row batches and interpolate ordered quantiles explicitly."""
    n = len(delta)
    pcg = np.random.default_rng(20261111)
    sampled = np.empty(10000)
    for start in range(0, 10000, 250):
        idx = pcg.integers(n, size=(250, n))
        sampled[start:start+250] = np.sum(delta[idx], axis=1) / n * 100
    digest = hashlib.sha256(sampled.astype("<f8").tobytes()).hexdigest()
    values = np.sort(sampled)
    low = values[249] * .025 + values[250] * .975
    high = values[9749] * .975 + values[9750] * .025
    return digest, low, high


class Rebuild:
    def __init__(self, db):
        self.db = db
        self.perm = np.argsort(db.order)
        self.n = db.n
        self.checks = 0
        self.draws = {}
        self.fits = 0

    def compare(self, a, b, seeds, ref):
        check(a.shape == b.shape == (len(seeds), self.n), "unpaired observations")
        d = a - b
        difference = np.sum(d, axis=0)[self.perm] / len(seeds)
        point = 100 * difference.sum() / self.n
        token = difference.tobytes()
        if token not in self.draws:
            self.draws[token] = drawcheck(difference)
        digest, low, high = self.draws[token]
        check(ref["draws_sha256"] == digest, "different bootstrap draws")
        for x, name in [(point, "delta_pp"), (low, "lower95_pp"), (high, "upper95_pp")]:
            near(x, ref[name], name)
        check(ref["n_questions"] == self.n, "paired question count")
        ci = low > 0 or high < 0
        big = abs(point) >= 3
        check(ref["ci_excludes_zero"] == ci and ref["abs_delta_at_least_3pp"] == big, "threshold")
        changes = d.sum(axis=1) * 100 / self.n
        for seed, change in zip(seeds, changes):
            near(change, ref["seed_delta_pp"][str(seed)], "by seed")
        if len(seeds) == 1:
            result = "threshold_met" if ci and big else "below_threshold"
        elif big and ci and np.prod(changes) > 0:
            result = "clear"
        else:
            result = "equivalent" if low > -3 and high < 3 else "indeterminate"
        check(ref["classification"] == result, "classification")
        self.checks += 1
        return result, float(point)

    def table(self, ref, model, arms, metric, seeds, rates, pairs):
        check(set(ref["arms"]) == set(arms), "arm list")
        rows, selected, upper = {}, {}, {}
        for arm in arms:
            record = ref["arms"][arm]
            available = [{r for m, a, t, s, r in self.db.values if (m, a, t, s) == (model, arm, metric, seed)}
                         for seed in seeds]
            common = set.intersection(*available)
            if rates:
                check(common >= set(rates), "missing rates")
                common = set(rates)
            options = sorted(common)
            check(record["common_rates"] == options, "incorrect candidate rates")
            values = np.array([[self.db.values[model, arm, metric, seed, lr] for seed in seeds] for lr in options])
            totals = values.sum(axis=1)
            odd = totals[:, ::2].sum(axis=1).argmax()
            even = totals[:, 1::2].sum(axis=1).argmax()
            overall = totals.sum(axis=1).argmax()
            heldout = values[odd].copy()
            heldout[:, ::2] = values[even, :, ::2]
            pick = record["selection"]
            check((pick["odd_questions"], pick["even_questions"]) == ((self.n+1)//2, self.n//2), "split sizes")
            check(pick["selected_on_odd_applied_to_even"] == options[odd], "selection on odd")
            check(pick["selected_on_even_applied_to_odd"] == options[even], "selection on even")
            near(100 * heldout.mean(), record["crossfit_accuracy_pct"], "held-out accuracy")
            bound = record["full_test_upper_bound"]
            check(bound["selected_on_all"] == options[overall], "full-test rate")
            near(100 * values[overall].mean(), bound["accuracy_pct"], "maximum accuracy")
            rows[arm] = dict(zip(options, values))
            selected[arm], upper[arm] = heldout, values[overall]
            self.fits += 1
        check(set(ref["crossfit_contrasts"]) == {a + "_minus_" + b for a, b in pairs}, "paired contrast list")
        tests = {}
        for a, b in pairs:
            key = a + "_minus_" + b
            tests[a, b] = self.compare(selected[a], selected[b], seeds, ref["crossfit_contrasts"][key])
            self.compare(upper[a], upper[b], seeds, ref["full_test_selected_contrasts_descriptive"][key])
            expected = {float(lr) for lr, comparisons in ref["fixed_rate_contrasts"].items() if key in comparisons}
            check(expected == rows[a].keys() & rows[b].keys(), "fixed-rate list")
            for lr in sorted(expected):
                self.compare(rows[a][lr], rows[b][lr], seeds, ref["fixed_rate_contrasts"][str(lr)][key])
        return tests

    def receipt(self):
        return dict(questions=self.n, response_vectors=len(self.db.values), rate_selections=self.fits,
                    matched_contrasts=self.checks, distinct_draw_digests=len({v[0] for v in self.draws.values()}))


MAIN_PAIRS = [("P", "L"), ("P", "K8"), ("P", "R"), ("L", "R"), ("K8", "R")]
LOGIC_PAIRS = [("P", "L"), ("P", "R"), ("R", "L")]


def met(tests, left, right):
    cls, delta = tests[left, right]
    return cls in ("clear", "threshold_met") and delta > 0


def below(tests, left, right):
    return tests[left, right][0] in ("equivalent", "indeterminate", "below_threshold")


LLAMA, QWEN = MATH
SMALL, LARGE = "qwen_05b_instruct", "qwen_3b_instruct"
NUMERIC_LADDERS = (("gsm8k", LLAMA, 3e-6), ("gsm8k", "llama_base", 1e-5), ("gsm8k", QWEN, 3e-6),
                   ("math", LLAMA, 3e-6), ("math", QWEN, 3e-6))
LR_LOGIC = (3e-6, 1e-5, 3e-5)
LOGIC = ("L", "P", "R")
EPOCHS = {2: "L", 4: "E4", 8: "E8", 16: "R"}


def historical_math():
    db = Labels(5000)
    for key, ref in read(PKT / "SOURCES.json")["greedy"].items():
        db.numeric(key, "greedy", resolve(REPORTS, ref))
    for key, row in read(OLD / "M1_INDEX.json")["endpoints"].items():
        check(row["status"] == "accepted", "prior MATH review status")
        db.numeric(key, "greedy", resolve(OLD, row["evidence"]["greedy"]))
    check(len(db.values) == 24, "M1 inventory")
    return db


def historical_gsm():
    db = Labels(1319)
    new = read(PREV / "INDEX.json")["endpoints"]
    old = read(A6 / "SOURCES.json")["greedy"]
    for key in sorted(set(old) | set(new)):
        if not key.endswith("_s17"):
            continue
        anchor = "_p512_k1_e2" in key or "_p512_k1_e16" in key
        if not (key.startswith("h4_qwen_instruct_") or anchor and
                (key.startswith("h4_llama_base_") and "_lr" not in key or
                 key.startswith("h3_llama_instruct_") and "_lr3em06_" in key)):
            continue
        path = resolve(REPORTS, old[key]) if key in old else resolve(PREV, new[key]["greedy"])
        db.numeric(key, "greedy", path)
    check(len(db.values) == 20, "H3/H4 inventory")
    return db


def numeric(block, index):
    banks = {}
    if block in ("m2", "e2"):
        banks["math"] = historical_math()
    if block in ("s5", "e2"):
        banks["gsm8k"] = historical_gsm()
    for key, row in read(index)["endpoints"].items():
        check(row["status"] == "accepted" and row["block"] == block, "review status or block")
        db = banks["math" if "_math_" in key else "gsm8k"]
        for metric, ref in row["evidence"].items():
            db.numeric(key, metric, resolve(index.parent, ref))
    return banks


def historical_logiqa():
    db = Labels(1572)
    folder = B3 / "seed17"
    manifest = read(folder / "TOKEN_MANIFEST.json")
    for arm in LOGIC:
        data = (folder / manifest[arm]["file"]).read_bytes()
        db.logiqa(arm, 17, 1e-5, data)
    b4 = OLD / "b4"
    for row in read(b4 / "B4_4_INDEX.json")["endpoints"].values():
        meta = read(resolve(b4, row["evidence"]["metrics"]))
        if meta["training_seed"] == 17 and meta["arm"] in LOGIC and meta["learning_rate"] in LR_LOGIC:
            db.logiqa(meta["arm"], 17, meta["learning_rate"], resolve(b4, row["evidence"]["choices"]).read_bytes())
    check(len(db.values) == 18, "prior LogiQA sweep")
    return db


def sum_correct(db, model, arm, rate, metric="greedy", seed=17):
    return int(db.values[model, arm, metric, seed, rate].sum())


def check_m2(audit, doc):
    outcomes = {}
    close = 0
    qmax = 0
    for model in MATH:
        view = doc["models"][model]
        outcomes[model] = audit.table(view, model, ARMS, "greedy", (17, 29), (1e-6, 3e-6), MAIN_PAIRS)
        for arm in ARMS:
            near(sum_correct(audit.db, model, arm, 1e-5) / 50, view["seed17_1e-5_descriptive_pct"][arm], "M1 1e-5")
            for r in (1e-6, 3e-6):
                rec = view["by_cell"][arm][str(r)]
                a, b = (sum_correct(audit.db, model, arm, r, seed=s) for s in (17, 29))
                check(rec["correct"] == {"17": a, "29": b}, "counts by seed")
                check(rec["accuracy_pct"] == {"17": a/50, "29": b/50}, "accuracy by seed")
                near(rec["seed29_minus_17_pp"], (b-a)/50, "seed difference")
                check(rec["within_2pp"] == (abs(b-a) <= 100), "2 pp threshold")
                close += int(abs(b-a) <= 100)
                if model == QWEN:
                    qmax = max(qmax, b)
    check(close == doc["within_2pp_out_of_16"] and qmax/50 == doc["qwen_seed29_max_pct"], "M2 aggregate counts")
    a, b = outcomes[LLAMA], outcomes[QWEN]
    return {"M2-a": met(a, "L", "R"), "M2-b": a["P", "L"][0] == "equivalent",
            "M2-c": a["P", "K8"][0] == "equivalent", "M2-d": met(b, "L", "R"),
            "M2-e": b["P", "L"][0] == "equivalent",
            "M2-f": all(met(t, x, "R") for t in (a, b) for x in ("P", "K8")),
            "M2-g": close >= 13, "M2-h": qmax <= 2446}


def check_ladder(audit, v, model, metric, rate):
    check((v["rate"], v["questions"], v["seed"]) == (rate, audit.n, 17), "ladder conditions")
    vectors = {e: audit.db.values[model, arm, metric, 17, rate] for e, arm in EPOCHS.items()}
    counts = {e: int(row.sum()) for e, row in vectors.items()}
    down = all(counts[i] > counts[2*i] for i in (2, 4, 8))
    check(v["strictly_decreasing"] == down, "strict decline")
    for e, correct in counts.items():
        check(v["correct"][str(e)] == correct, "ladder count")
        near(v["accuracy_pct"][str(e)], 100 * correct / audit.n, "ladder accuracy")
    for e in (4, 8):
        for a in (2, 16):
            ref = v["contrasts"][f"E{e}_minus_{EPOCHS[a]}"]
            audit.compare(vectors[e][None, :], vectors[a][None, :], [17], ref)
    check(len(v["contrasts"]) == 4, "ladder comparison count")
    return counts, down


def check_e2(audits, doc):
    math_rows = []
    close = 0
    for task, model, r in NUMERIC_LADDERS:
        audit = audits[task]
        counts, down = check_ladder(audit, doc["tables"][task][model], model, "greedy", r)
        if task == "math":
            math_rows.append((down, counts[2] - counts[4] >= 75))
        else:
            close += sum(abs(counts[e] - counts[2]) * 100 <= 3 * audit.n for e in (4, 8))
    check(close == doc["gsm8k_within_3pp_out_of_6"], "GSM8K count")
    return {"E2-a": math_rows[0][0], "E2-b": math_rows[1][0], "E2-c": all(x[1] for x in math_rows),
            "E2-g": close >= 5}


def check_e2_logiqa(audit, doc):
    check_ladder(audit, doc["tolerant"], QWEN, "tolerant", 1e-5)
    n, _ = check_ladder(audit, doc["strict"], QWEN, "strict", 1e-5)
    p = sum_correct(audit.db, QWEN, "P", 1e-5, "strict")
    return {"E2-d": min(n[4], n[8]) >= n[2], "E2-e": n[8] - n[2] >= math.ceil(.02 * audit.n),
            "E2-f": max(n[4], n[8]) <= p}


def logiqa(index):
    db = historical_logiqa()
    gate = None
    for key, row in read(index)["endpoints"].items():
        check(row["status"] == "accepted", "uncleared LogiQA row")
        meta = read(resolve(index.parent, row["evidence"]["metrics"]))
        arm, seed, rate = meta["arm"], meta["training_seed"], meta["learning_rate"]
        data = resolve(index.parent, row["evidence"]["choices"]).read_bytes()
        model = LLAMA if key.startswith("l2_") else QWEN
        db.logiqa(arm, seed, rate, data, model)
        if (model, arm, seed, rate) == (LLAMA, "P", 17, 1e-5):
            rows = list(map(json.loads, data.splitlines()))
            ended = [v for v in rows if v["recognition_category"] != "length_limit"]
            preds = [r["strict_prediction"] for r in ended if r["recognition_category"] == "valid_box"]
            hist = {l: preds.count(l) for l in "ABCD"}
            correct = sum_correct(db, LLAMA, "P", 1e-5, "strict")
            n, f, v = db.n, len(ended), len(preds)
            checks = {"finished_at_least_80pct": f >= math.ceil(.8*n),
                      "valid_among_finished_at_least_95pct": f > 0 and v*100 >= f*95,
                      "strict_at_least_30pct": correct*100 >= 30*n,
                      "max_letter_among_valid_at_most_45pct": v > 0 and 100*max(hist.values()) <= 45*v}
            gate = {"arm": "P", "rate": 1e-5, "seed": 17, "questions": n, "finished": f, "valid": v,
                    "strict_correct": correct, "valid_letters": hist, "checks": checks, "continue": all(checks.values())}
    return db, gate


def check_l2(block, audit, gate, doc):
    db = audit.db
    step = int(block[-1])
    expected = {("L", 17, 1e-5), ("P", 17, 1e-5)}
    if step >= 2:
        expected.add(("R", 17, 1e-5))
        expected.update((a, 17, 3e-6) for a in LOGIC)
    if step >= 3:
        expected.update((a, 17, 3e-5) for a in LOGIC)
    check(read(RESULTS / "logiqa/l2_1/GATE.json")["gate"] == gate == doc["gate"], "P continuation decision")
    check(step == 1 or gate["continue"], "continuation after a failed gate")
    decisions = {"L2-0": gate["continue"]}
    if not gate["continue"]:
        check(set(doc["not_adjudicated"]) == {"L2-"+s for s in "abcdef"}, "conditional decision")
    arms = LOGIC if step > 1 else LOGIC[:2]
    pairs = LOGIC_PAIRS if step > 1 else LOGIC_PAIRS[:1]
    checks = {}
    for metric in ("strict", "tolerant"):
        views = doc["metrics"][metric]
        checks[metric] = audit.table(views["seed17"], LLAMA, arms, metric, [17], None, pairs)
        if step == 4:
            audit.table(views["two_seed_common_rates"], LLAMA, LOGIC, metric, [17, 29], None, pairs)
        else:
            check("two_seed_common_rates" not in views, "premature two-seed table")
    if step >= 3:
        best, less = {}, True
        for a in LOGIC:
            c = {r: sum_correct(db, LLAMA, a, r, "strict") for r in LR_LOGIC}
            best[a] = max(LR_LOGIC, key=c.get)
            check(doc["conditional"][a]["selected_seed29_rate"] == best[a], "second seed rate")
            for r in LR_LOGIC:
                n = sum_correct(db, QWEN, a, r, "strict")
                check(doc["seed17_qwen_strict_correct"][a][str(r)] == n, "shared Qwen score")
                check(doc["conditional"][a]["seed17_strict_correct"][str(r)] == c[r], "shared Llama score")
                less &= c[r] < n
            if step == 4:
                expected.add((a, 29, best[a]))
        primary = checks["strict"]
        decisions.update({"L2-a": met(primary, "P", "L"), "L2-b": met(primary, "P", "R"),
                          "L2-c": primary["R", "L"][1] > 0, "L2-d": best["P"] >= 1e-5, "L2-e": less,
                          "L2-f": db.capped[LLAMA, "L", 17, 1e-5] >= db.capped[LLAMA, "P", 17, 1e-5]})
    check({(a, s, r) for m, a, t, s, r in db.values if m == LLAMA} == expected, "L2 step inventory")
    return decisions


def trial(index, doc):
    key = "s5_qwen_3b_instruct_gsm8k_p4096_k1_e2_lr3em06_s17"
    row = read(index)["endpoints"][key]
    with ZipFile(resolve(index.parent, row["evidence"]["greedy"])) as z:
        train = json.loads(z.read("training/TIMING.json"))["wall_seconds"]
        greedy = json.loads(z.read("RESULTS.json"))["evaluation_wall_seconds_including_scoring"]
    with ZipFile(resolve(index.parent, row["evidence"]["sampled"])) as z:
        sampled = json.loads(z.read("RESULTS.json"))["evaluation_wall_seconds_including_scoring"]
    seconds = train + greedy + sampled
    check(doc["time_trial"] == {"training_seconds": train, "greedy_seconds": greedy, "sampled_seconds": sampled,
                                "limit_seconds": 3000, "total_seconds": seconds, "two_rates_only": seconds > 3000},
          "3B time rule")
    return seconds > 3000


def check_s5(audit, doc, slow):
    db = audit.db
    all_runs = {}
    bases = {}
    for m in (SMALL, QWEN, LARGE):
        v = doc["models"][m]
        if m == QWEN:
            all_runs[m, "greedy"] = audit.table(v["greedy"], m, ARMS, "greedy", [17], None, MAIN_PAIRS)
            continue
        bases[m] = 100*sum_correct(db, m, "base", 0.0) / db.n
        near(bases[m], v["untuned_greedy_pct"], "untuned greedy")
        for a in ARMS:
            rates = set(RATES[:2] if m == LARGE and slow else RATES)
            counts = {r: sum_correct(db, m, a, r) for r in rates}
            edge, extra = (1e-5, 3e-5) if m == SMALL else (1e-6, 3e-7)
            trigger = (a in ("P", "R") and len(rates) == 3 and counts[edge] == max(counts.values())
                       and list(counts.values()).count(counts[edge]) == 1)
            check(v["boundary_decisions"][a] == {"greedy_correct": {str(k): n for k, n in counts.items()},
                                                "extra_rate": extra if trigger else None}, "boundary decision")
            if trigger:
                rates.add(extra)
            for t in ("greedy", "sampled"):
                actual = {r for student, arm, metric, s, r in db.values if (student, arm, metric) == (m, a, t)}
                check(actual == rates, "S5 rate inventory")
                for r in rates:
                    near(100*db.values[m, a, t, 17, r].mean(), v["pct_by_rate"][t][a][str(r)], "per-rate score")
            near(v["greedy"]["arms"][a]["crossfit_accuracy_pct"] - bases[m],
                 v["crossfit_greedy_minus_untuned_pp"][a], "difference from untuned")
        for t in ("greedy", "sampled"):
            all_runs[m, t] = audit.table(v[t], m, ARMS, t, [17], None, MAIN_PAIRS)
    small, medium, large = [all_runs[m, "greedy"] for m in (SMALL, QWEN, LARGE)]
    cmp = [(SMALL, "L"), (SMALL, "R"), (LARGE, "R")]
    picks = doc["models"][LARGE]["greedy"]["arms"].values()
    return {"S5-a": met(small, "P", "L"), "S5-b": met(small, "P", "R"), "S5-c": met(small, "K8", "R"),
            "S5-d": met(large, "P", "R"), "S5-e": met(large, "K8", "R"), "S5-f": below(large, "P", "L"),
            "S5-g": small["P", "L"][1] > medium["P", "L"][1] > large["P", "L"][1],
            "S5-h": all(below(z, "L", "R") for z in (small, large)),
            "S5-i": all(met(all_runs[m, "greedy"], "P", b) == met(all_runs[m, "sampled"], "P", b) for m, b in cmp),
            "S5-j": bases[SMALL] < 45 and bases[LARGE] > 65,
            "S5-k": sum(p["full_test_upper_bound"]["selected_on_all"] <= 3e-6 for p in picks) >= 3}


def verify(block):
    log = block.startswith("l2_") or block == "e2_logiqa"
    root = RESULTS / "logiqa" if log else RESULTS
    index = root / (block.upper() + "_INDEX.json")
    path = root / block / "ANALYSIS.json"
    doc = read(path)
    check(doc["block"] == block and doc["protocol"] == read(index)["protocol"], "protocol or block")
    if log:
        db, gate = logiqa(index)
        audit = Rebuild(db)
        audits = {"logiqa": audit}
        preds = check_e2_logiqa(audit, doc) if block == "e2_logiqa" else check_l2(block, audit, gate, doc)
    else:
        audits = {task: Rebuild(bank) for task, bank in numeric(block, index).items()}
        if block == "e2":
            preds = check_e2(audits, doc)
        elif block == "s5":
            preds = check_s5(audits["gsm8k"], doc, trial(index, doc))
        else:
            check(block == "m2", "block")
            preds = check_m2(audits["math"], doc)
    check(preds == doc["predictions"], "frozen predictions differ")
    return {"analysis_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "index_sha256": hashlib.sha256(index.read_bytes()).hexdigest(),
            "tasks": {task: audit.receipt() for task, audit in audits.items()},
            "matched_contrasts": sum(a.checks for a in audits.values()),
            "predictions_checked": len(preds)}


if __name__ == "__main__":
    index_files = [*RESULTS.glob("*_INDEX.json"), *(RESULTS / "logiqa").glob("*_INDEX.json")]
    blocks = sys.argv[1:] or sorted(path.stem[:-6].lower() for path in index_files)
    check(blocks, "no completed blocks")
    print(json.dumps({name: verify(name) for name in blocks}, indent=2, sort_keys=True))
