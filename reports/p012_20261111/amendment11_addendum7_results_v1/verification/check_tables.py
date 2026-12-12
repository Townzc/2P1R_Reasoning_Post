"""Independent reconstruction of Addendum 7 comparisons from public question labels.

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
RESULTS = REPORTS / "amendment11_addendum7_results_v1"
PREV = REPORTS / "amendment11_addendum6_results_v1"
A6 = REPORTS / "amendment11_addendum6_review_v1"
PKT = REPORTS / "amendment11_addendum7_review_b_v1"
B3 = REPORTS / "amendment11_b3_addendum5_v1"
GSM = ("llama_base", "qwen_instruct")
MATH = ("llama_instruct", "qwen_instruct")
ALLOCS = {"p512_k1_e2": "L", "p4096_k1_e2": "P", "p512_k8_e2": "K8",
          "p512_k1_e16": "R", "p2048_k2_e2": "S2", "p1024_k4_e2": "S4"}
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
        parsed = re.fullmatch(r"(?:h[345]|t2|m1|f1)_(\w+?)_(?:gsm8k|math)_(p\d+_k\d+_e\d+)(?:_lr(\dem\d+))?_s(17|29)", key)
        check(parsed is not None, "unexpected key")
        model, shape, lr, seed = parsed.groups()
        arm = ALLOCS.get(shape, shape)
        rate = float((lr or "1em05").replace("m", "-"))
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

    def logiqa(self, arm, seed, rate, data):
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
        self.capped[arm, seed, rate] = capped
        for metric, v in [("strict", strict), ("tolerant", tolerant)]:
            self.add(("qwen_instruct", arm, metric, seed, rate), ids, v)


def numeric(block, index=None):
    db = Labels(5000 if block == "m1" else 1319)
    if block in ("h5", "f1", "t2", "h4"):
        old = read(PREV / "INDEX.json")["endpoints"]
        historical = read(A6 / "SOURCES.json")["greedy"]
        for key in sorted(old.keys() | historical.keys()):
            if block == "f1":
                if key != "h3_llama_instruct_gsm8k_p4096_k1_e2_lr3em06_s17":
                    continue
                db.numeric(key, "sampled", resolve(PREV, old[key]["sampled"]))
                continue
            if not key.startswith("h4_") or not key.endswith("_s17"):
                continue
            if block == "t2" and (not ("_p4096_k1_e2" in key or "_p512_k8_e2" in key)
                                  or "_lr1em06" in key or "_lr3em05" in key):
                continue
            path = resolve(REPORTS, historical[key]) if key in historical else resolve(PREV, old[key]["greedy"])
            db.numeric(key, "greedy", path)
    if block == "m1":
        for key, row in read(PKT / "SOURCES.json")["greedy"].items():
            db.numeric(key, "greedy", resolve(REPORTS, row))
    if index:
        for key, row in read(index)["endpoints"].items():
            if row["block"] != block:
                continue
            check(row["status"] == "accepted", "uncleared endpoint")
            for metric, item in row["evidence"].items():
                db.numeric(key, metric, resolve(index.parent, item))
    return db


def logiqa(index=None):
    db = Labels(1572)
    for seed in [17, 29]:
        for arm in (["L", "P", "R", "S4"] if seed == 17 else ["L", "P", "R"]):
            folder = B3 / f"seed{seed}"
            if seed == 17 and arm != "S4":
                data = (folder / read(folder / "TOKEN_MANIFEST.json")[arm]["file"]).read_bytes()
            else:
                with ZipFile(folder / (arm + ".zip")) as z:
                    data = z.read("evaluation/CHOICES.jsonl")
            db.logiqa(arm, seed, 1e-5, data)
    if index:
        for row in read(index)["endpoints"].values():
            check(row["status"] == "accepted", "uncleared endpoint")
            ref = row["evidence"]
            meta = read(resolve(index.parent, ref["metrics"]))
            db.logiqa(meta["arm"], meta["training_seed"], meta["learning_rate"],
                      resolve(index.parent, ref["choices"]).read_bytes())
    return db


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


def check_h5(audit, doc):
    data = audit.db.values
    pooled, drawn = [], []
    agreement, lower = 0, 0
    for m in GSM:
        view = doc["models"][m]
        pooled.append(audit.table(view["greedy"], m, ARMS, "greedy", [17, 29], RATES, MAIN_PAIRS))
        drawn.append(audit.table(view["sampled"], m, ARMS, "sampled", [29], RATES, MAIN_PAIRS))
        for a in ARMS:
            chosen = [max(RATES, key=lambda r: data[m, a, "greedy", s, r].sum()) for s in (17, 29)]
            check(chosen == [view["best_by_seed"][a][s] for s in ("17", "29")], "H5 best rate")
            agreement += chosen[0] == chosen[1]
            near(100 * data[m, a, "greedy", 17, 3e-5].mean(), view["seed17_3e-5_descriptive_pct"][a], "upper rate")
            for r in RATES:
                diff = (data[m, a, "sampled", 29, r] - data[m, a, "greedy", 29, r]).mean()
                near(100 * diff, view["sampled_minus_greedy_pp"][a][str(r)], "sampled gap")
                lower += int(diff < 0)
    check(agreement == doc["same_best_out_of_8"] and lower == doc["sampled_lower_out_of_24"], "H5 totals")
    b, q = pooled
    return [met(b, "P", "K8"), below(b, "L", "R"), met(q, "P", "K8"), q["P", "K8"][0] == "equivalent",
            met(q, "K8", "R"), all(met(v, "P", "R") for v in pooled), below(q, "L", "R"), agreement >= 6,
            met(drawn[0], "P", "K8"), met(drawn[1], "P", "K8"), below(drawn[1], "L", "R"), lower >= 20]


def check_f1(audit, doc):
    frozen = {"p2048_k1_e2": (52.83, 52.83, 54.40), "p512_k4_e2": (52.75, 48.05, 54.28),
              "p4096_k1_e1": (55.22, 55.22, 54.40), "p4096_k1_e4": (53.58, 53.58, 54.40),
              "p4096_k2_e2": (55.93, 53.58, 54.40), "p4096_k4_e2": (57.46, 52.75, 54.40)}

    def vec(arm, metric):
        return audit.db.values["llama_instruct", arm, metric, 17, 3e-6]

    errors = {}
    for arm, targets in frozen.items():
        observed = vec(arm, "greedy").mean() * 100
        errors[arm] = observed - np.array(targets)
        report = doc["cells"][arm]
        near(observed, report["greedy_pct"], "F1 greedy")
        near(vec(arm, "sampled").mean() * 100, report["sampled_pct"], "F1 sampled")
        check(bool(abs(errors[arm][0]) <= 4) == report["hit"], "F1 hit")
        for col, source in enumerate(("formula", "repeat", "nearest")):
            near(errors[arm][col], report["errors_pp"][source], "F1 error")
            near(targets[col], report["frozen_predictions_pct"][source], "F1 control")
    all_rmse = np.sqrt(np.square(list(errors.values())).mean(axis=0))
    multi_rmse = np.sqrt(np.square([v for name, v in errors.items() if "_k1_" not in name]).mean(axis=0))
    for i, source in enumerate(("formula", "repeat", "nearest")):
        near(all_rmse[i], doc["rmse_pp"][source], "F1 all RMSE")
        near(multi_rmse[i], doc["rmse_k_gt_1_pp"][source], "F1 multiple RMSE")
    a, b = [vec(name, "sampled")[None, :] for name in ("p4096_k4_e2", "P")]
    record = doc["sampled_4096_4_minus_P"]
    audit.compare(a, b, [17], record)
    return [sum(abs(x[0]) <= 4 for x in errors.values()) >= 5, abs(errors["p4096_k1_e1"][0]) <= 4,
            all_rmse[0] < all_rmse[2], multi_rmse[0] < multi_rmse[1], record["lower95_pp"] > 0 and a.sum() > b.sum()]


def check_t2(audit, doc):
    from itertools import combinations
    arms = ("P", "S2", "S4", "K8")
    b, q = [audit.table(doc["models"][m], m, arms, "greedy", [17], (3e-6, 1e-5), list(combinations(arms, 2)))
            for m in GSM]
    return [below(b, "P", "S2"), b["S4", "K8"][1] >= 0, below(q, "P", "S2"), met(q, "P", "S4")]


def check_m1(audit, doc):
    counts = {(m, a, r): int(x.sum()) for (m, a, t, s, r), x in audit.db.values.items()}
    early = 0
    for m in MATH:
        for a in ARMS:
            triggered = counts[m, a, 1e-5] > max(counts[m, a, 1e-6], counts[m, a, 3e-6])
            check(triggered == ((m, a, 3e-5) in counts), "M1 conditional mismatch")
            z = doc["upper_bound_decisions"][m][a]
            check(z["open_3e-5"] == triggered and z["correct"] == {str(r): counts[m, a, r] for r in RATES},
                  "M1 decision table")
            options = sorted(r for model, arm, r in counts if model == m and arm == a)
            early += max(options, key=lambda r: counts[m, a, r]) < 1e-5
    x, y = MATH
    best = max(v for (m, _, _), v in counts.items() if m == y)
    near(best / 50, doc["qwen_best_trained_pct"], "Qwen maximum")
    check(doc["best_below_1e-5_out_of_8"] == early, "M1 rate count")
    l, q = [audit.table(doc["models"][m], m, ARMS, "greedy", [17], None, MAIN_PAIRS) for m in MATH]
    gap = [counts[y, "L", r] - counts[y, "R", r] for r in [1e-5, 3e-6]]
    return [counts[x, "R", 3e-6] - counts[x, "R", 1e-5] >= 150, below(l, "P", "L"),
            below(l, "L", "R"), met(l, "P", "R"), best <= 2446, below(q, "P", "L"),
            gap[0] - gap[1] >= 200, early >= 6]


def check_b4(audit, doc, complete=True):
    tables = {}
    for metric in ("strict", "tolerant"):
        for name, arms, seeds, pairs in [
                ("seed17", ("L", "P", "R", "S4"), [17], LOGIC_PAIRS + [("S4", "P"), ("S4", "L")]),
                ("two_seed_common_rates", ("L", "P", "R"), [17, 29], LOGIC_PAIRS)]:
            tables[metric, name] = audit.table(doc["metrics"][metric][name], "qwen_instruct", arms, metric, seeds, None, pairs)
    if not complete:
        return []
    counts = {(a, s, r): int(x.sum()) for (_, a, t, s, r), x in audit.db.values.items() if t == "strict"}
    check({r for a, s, r in counts if a == "S4" and s == 17} == set(RATES), "S4 rates")
    best = {}
    for a in ("L", "P", "R"):
        full = RATES + (3e-5,)
        check({r for arm, s, r in counts if arm == a and s == 17} == set(full), "B4 fixed coverage")
        best[a] = max(full, key=lambda r: counts[a, 17, r])
        check({r for arm, s, r in counts if arm == a and s == 29} == {1e-5, best[a]}, "B4 second seed")
        report = doc["conditional"][a]
        check(report["strict_correct"] == {str(r): counts[a, 17, r] for r in full}, "B4 conditional counts")
        check(report["selected_seed29_rate"] == (None if best[a] == 1e-5 else best[a]), "B4 second seed rate")
    s = tables["strict", "seed17"]
    return [best["P"] in (3e-6, 1e-5), met(s, "P", "L"), met(s, "P", "R"), met(s, "R", "L"),
            below(s, "S4", "P"), counts["P", 17, 1e-5] - counts["P", 17, 3e-5] >= 48,
            audit.db.capped["L", 17, 3e-6] < 132]


def verify(block):
    folder = RESULTS / "b4" if block.startswith("b4_") else RESULTS
    source = folder / (block.upper() + "_INDEX.json")
    doc = read(folder / block / "ANALYSIS.json")
    if block.startswith("b4_"):
        audit = Rebuild(logiqa(source))
        results = check_b4(audit, doc, block == "b4_4")
    else:
        audit = Rebuild(numeric(block, source))
        results = {"h5": check_h5, "f1": check_f1, "t2": check_t2, "m1": check_m1}[block](audit, doc)
    votes = {block[:2].upper() + "-" + chr(97+i): bool(v) for i, v in enumerate(results)}
    if votes:
        check(votes == doc["predictions"], "prediction mismatch for " + block)
    return {**audit.receipt(), "prediction_decisions_matched": len(votes),
            "analysis_sha256": hashlib.sha256((folder / block / "ANALYSIS.json").read_bytes()).hexdigest()}


if __name__ == "__main__":
    check(np.__version__ == "2.5.4", "requires NumPy 2.5.4")
    blocks = sys.argv[1:] or ["h5", "f1", "t2", "m1", "b4_1", "b4_2", "b4_3", "b4_4"]
    print(json.dumps({block: verify(block) for block in blocks}, indent=2))
