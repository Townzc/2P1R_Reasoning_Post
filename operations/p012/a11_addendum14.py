"""Addendum 14. The two additional GSM8K rates have a separate registry from C1."""

from __future__ import annotations

from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from experiments.p012 import a11_addendum9 as tr
from experiments.p012 import a11_addendum9_eval as evaluation
from operations.p012 import a11_addendum9_analysis as orig
from operations.p012 import a11_addendum9_evidence as ev
from operations.p012 import a11_addendum9_gate as gate
from operations.p012 import a11_addendum13_common as c
from operations.p012.a11_addendum9_evidence import encode, require, sha

PARENT = "dae1966348eded0da90ebbe424825b29b53349a9"
PROTOCOL = "daad8a1dc62dd6cc4e96d9766c14b02d33447b27"
NOTE = "b862e54f8cdc1e52ce8f0cd733581dab0f784d36"
TEXTS = (
    (PROTOCOL, "audit/claude/20261226f/P012_AMENDMENT_11_ADDENDUM_14.md"),
    (NOTE, "audit/claude/20261226g/ADDENDUM_14_NOTE_1.md"),
)
B2 = "045c27ce9eb8794df9bc498198eb8d8eadd26226"
B3 = "c3e5de696306aa9ddc0a64a247a16afb23a7a6c8"
CONTROL = "733a65a02f8834ef43142e52c8174b5255e88d6b97694742713b534bede251f8"
S1 = "2f087bf449b8df74b1822b4b87e29d2460efd248"
C1 = c.ROOT / "amendment11_addendum9_results_v1"
M1 = c.ROOT / "amendment11_addendum9_review_b_v3"
SMALL = c.ROOT / "amendment11_addendum10_review_v1"
REVIEW = c.ROOT / "amendment11_addendum14_review_v1"
OUT = c.ROOT / "amendment11_addendum14_results_v1"
ROOT = gate.TRAIN_VOLUME / "a14"
STATE = tr.ROOT / "a14"
SOURCES = [
    Path("operations/p012/a11_addendum14" + s + ".py")
    for s in ("", "_analysis", "_runtime", "_queue", "_dispatch", "_evidence", "_budget")
]
TEST = Path("tests/test_p012_a11_addendum14.py")
QI, LI = tr.FAMILIES
TASK = "gsm8k"
DRAWS = tr.DRAWS
LR = {"R": 3e-7, "L": 5e-6}
EPOCHS = orig.EPOCHS
EXTRA = {(LI, "K8"): 3e-7, (QI, "K8"): 3e-7, (QI, "L"): 3e-5}


def rates(model, arm, *, expanded=True):
    require(model in tr.FAMILIES and arm in orig.ARMS, "Unknown GSM8K group")
    base = list(tr.RATES[TASK])
    if (model, arm) in EXTRA:
        base.append(EXTRA[model, arm])
    if expanded and arm in LR:
        base.append(LR[arm])
    return sorted(base)


def order():
    return [(m, TASK, d, k, LR[k]) for k in ("R", "L") for m in (QI, LI) for d in DRAWS]


def run_id(model, task, draw, cell, lr, attempt=1):
    require(
        (model, task, draw, cell, lr) in order() and type(attempt) is int and attempt in (1, 2),
        "Outside Addendum 14",
    )
    tag = format(lr, ".0e").replace("-", "m")
    return f"a11_a14_{model}_{task}_{draw}_{cell.lower()}_lr{tag}_s17_v{attempt}"


def endpoint(req, epoch, attempt=1):
    require(epoch in EPOCHS[req["cell"]], "Unregistered epoch")
    name = run_id(*coordinate(req), attempt)
    return name + (f"_step{64 * epoch}" if req["cell"] == "R" and epoch < 16 else "")


def coordinate(s):
    return tuple(s[k] for k in ("model", "task", "draw", "cell", "lr"))


def trial(req, epoch, attempt):
    endpoint(req, epoch, attempt)
    return dict(
        model=req["model"],
        task=TASK,
        draw=req["draw"],
        arm=req["cell"],
        lr=req["lr"],
        epoch=epoch,
        attempt=attempt,
    )


def lookup(request):
    found = [
        req for req in requests() if trial_key(req) == (request["model"], request["draw"], request["arm"])
    ]
    require(
        len(found) == 1 and trial(found[0], request["epoch"], request["attempt"]) == request,
        "Wrong evaluation request",
    )
    return found[0]


def trial_key(req):
    return req["model"], req["draw"], req["cell"]


def control(path):
    proof = tr.read(path)
    require(
        tr.sha256_file(path) == CONTROL
        and proof["pass"] is True
        and proof["code_commit"] == B2
        and proof["steps"] == 128
        and proof["tolerance"] == 0.0002,
        "Original deterministic control changed",
    )
    return proof


@lru_cache(None)
def recipe_files():
    return tr.read(evaluation.REVIEW / "CHECKS.json")


def recipe(item):
    model, task, d, k, lr = item
    name = run_id(*item)
    parent = lr if k == "R" else 3e-6
    (previous,) = [s for s in recipe_files() if coordinate(s) == (model, task, d, k, parent)]
    require(
        previous["disposition"] == ("conditional" if k == "R" else "train")
        and previous["data"]["sha256"] == tr.S1[d][0]
        and previous["config"]["learning_rate"] == parent
        and not previous["is_control_pair"]
        and previous["dose"] == tr.grid_dose(k)
        and previous["s1_first_loss"] is None
        and previous["intermediate_steps"] == (list(tr.SNAPSHOTS) if k == "R" else []),
        "Unexpected C1 template",
    )
    change = dict(previous["actual_differences"]["learning_rate"], requested=lr)
    result = dict(
        previous,
        run_id=name,
        lr=lr,
        disposition="addendum14",
        config=dict(previous["config"], learning_rate=lr),
        actual_differences={"learning_rate": change},
    )
    del result["historical_manifest_sha256"]
    return result


def old_key(model, draw, k, lr, epoch):
    return f"{model}/{draw}/{k}/{lr}/{epoch}"


def old_rows():
    rows = {}
    for p in sorted((C1 / "rows").glob("a11_c1_det_*_gsm8k_*/*/row.json")):
        raw = ev.blob(p)
        row = tr.read(p)
        m, d, k, lr, e = [row[f] for f in ("model", "draw", "arm", "lr", "epoch")]
        source = tr.run_id(m, TASK, d, k, lr, row["attempt"])
        ep = source + (f"_step{e * 64}" if k == "R" and e < 16 else "")
        sig = tr.read(C1 / "bindings" / (ep + ".json"))
        key = old_key(m, d, k, lr, e)
        require(
            p == C1 / "rows" / source / str(e) / "row.json"
            and row["task"] == TASK
            and key not in rows
            and sig["code_commit"] == B2
            and sig["row_sha256"] == sha(raw)
            and sig["name"] == ep,
            "Original C1 binding changed",
        )
        rows[key] = dict(
            row_sha256=sha(raw), endpoint=ep, val_correct=orig.checked_count(row["val_correct"])
        )
    expected = {
        old_key(m, d, k, lr, e)
        for m in tr.FAMILIES
        for d in DRAWS
        for k in orig.ARMS
        for lr in rates(m, k, expanded=False)
        for e in EPOCHS[k]
    }
    require(set(rows) == expected and len(rows) == 135, "C1 GSM8K completeness")
    for m in tr.FAMILIES:
        for k in orig.ARMS:
            p = C1 / "decisions" / f"gsm8k_{m}_{k}.json"
            stamp = tr.read(p)
            require(
                stamp["cell"] == k
                and stamp["model"] == m
                and stamp["task"] == TASK
                and stamp["draw"] == DRAWS[0]
                and stamp["extra_lr"]
                == EXTRA.get((m, k))
                == orig.outer_rate(TASK, stamp["validation_correct"]),
                "C1 expansion changed",
            )
    return rows


def l_counts(req, observed, prior):
    require(req["cell"] == "L" and req["lr"] == LR["L"], "Unexpected L comparison")
    m, d = req["model"], req["draw"]
    opts = {
        v: orig.checked_count(prior[old_key(m, d, "L", v, 2)]["val_correct"])
        for v in rates(m, "L", expanded=False)
    }
    opts[LR["L"]] = orig.checked_count(observed)
    return opts


def l_decision(req, count):
    opts = l_counts(req, count, tr.read(REVIEW / "C1_GSM.json"))
    chosen = orig.best(opts)
    return dict(
        model=req["model"],
        draw=req["draw"],
        validation_correct={str(k): opts[k] for k in sorted(opts)},
        winner=chosen,
        sample=chosen == LR["L"],
    )


def stages(req, epoch, decision):
    require(epoch in EPOCHS[req["cell"]], "Invalid evaluation stage")
    if req["cell"] == "L":
        require(
            decision == l_decision(req, decision["validation_correct"][str(LR["L"])]),
            "Unbound validation selector",
        )
        sampled = decision["sample"]
    else:
        require(decision is None, "No selection gate on R")
        sampled = epoch == 16
    return ["validation", "greedy"] + (["sampled"] if sampled else [])


def requests():
    return [recipe(i) for i in order()]


def native(req):
    require(req == recipe(coordinate(req)), "Changed registration")
    with replace(tr, "run_id", run_id):
        actual = tr.describe(*coordinate(req))
    require(dict(actual, disposition="addendum14") == req, "Native inputs or recipe differ")


@contextmanager
def replace(obj, field, value):
    old = getattr(obj, field)
    try:
        setattr(obj, field, value)
        yield
    finally:
        setattr(obj, field, old)


def dependencies():
    names = [
        "9_evidence",
        "9_gate",
        "9_analysis",
        "9_publish",
        "10_queue",
        "10_dispatch",
        "10_budget",
        "10_reporting",
        "10_uptime",
        "13_common",
        "11_pilot_data",
    ]
    paths = {Path("operations/p012/a11_addendum" + n + ".py") for n in names}
    paths.update(
        Path("operations/p012/a11_" + n + ".py") for n in ("note1_verify", "note1_queue", "gpu_exec")
    )
    paths.update(
        [
            Path("experiments/p012/" + n + ".py")
            for n in (
                "a11_addendum9",
                "a11_addendum9_eval",
                "a11_note1_m1",
                "a11_v1",
                "checkpoints",
                "scoring",
                "training_config",
                "local_b0",
                "evaluation",
            )
        ]
    )
    for folder in (evaluation.REVIEW, M1, SMALL):
        file = folder / "BINDINGS.json"
        paths.add(file)
        data = tr.read(file)
        for k in ("source_sha256", "input_sha256"):
            for path, digest in data[k].items():
                require(tr.sha256_file(Path(path)) == digest, "Prior packet drift")
                paths.add(Path(path))
    paths.update(
        Path("experiments/p012/" + key + ".py")
        for key in (
            "__init__",
            "vendor/__init__",
            "vendor/li_math",
            "training_inputs",
            "data_pool",
            "freeze_grid",
            "a11_grid_data",
            "a11_addendum4_data",
            "a11_addendum6_data",
            "a11_addendum6",
            "a11_addendum7_data",
            "a11_addendum7_math",
            "a11_addendum7",
            "a11_s5",
            "a11_addendum8",
            "judge_collection",
            "termination_summary",
            "tinker_lora",
            "a11_addendum9_t12",
        )
    )
    for family in tr.FAMILIES.values():
        paths.add(Path("experiments/p012/templates") / (family + ".jinja"))
        paths.add(c.ROOT / "c1" / (tr.model_spec(family)["repo"].replace("/", "__") + "_FILES.json"))
    return sorted(paths)


def packet():
    from operations.p012 import a11_addendum14_analysis as analysis
    from operations.p012 import a11_addendum14_budget as budget

    deps = dependencies()
    old = old_rows()
    control(C1 / "verification/CONTROL_PASS.json")
    c.anchored(
        PARENT,
        [
            *deps,
            C1 / "verification/CONTROL_PASS.json",
            *sorted((C1 / "rows").glob("a11_c1_det_*_gsm8k_*/*/row.json")),
        ],
    )
    requests14 = requests()
    jobs = []
    for req in requests14:
        family = tr.FAMILIES[req["model"]]
        ep = tr.read(evaluation.REVIEW / "ENDPOINTS.json")[req["model"] + "_gsm8k"]
        mask = tr.read(M1 / f"MASK_{family}_SUMMARY.json")["groups"]
        jobs.append(
            dict(
                run_id=req["run_id"],
                data_sha256=req["data"]["sha256"],
                test_sha256=ep["test_sha256"],
                validation_sha256=tr.read(tr.DATA)["tasks"][TASK]["holdout500"]["sha256"],
                m1={k: mask[k] for k in (f"gsm8k_{req['draw']}", "gsm8k_held")},
                model_revision=req["model_revision"],
                admission="explicit R at 3e-7 under Addendum 14"
                if req["cell"] == "R"
                else "new L registration at 5e-6",
                boundary_expansion=False,
                samples="eight on epoch 16 only"
                if req["cell"] == "R"
                else "eight iff chosen by validation",
                endpoints=[endpoint(req, e) for e in EPOCHS[req["cell"]]],
            )
        )
    files = {
        k + ".json": encode(v)
        for k, v in (
            ("REQUESTS", requests14),
            ("ADMISSIONS", jobs),
            ("C1_GSM", old),
            ("ORDER", budget.rules()),
            ("PREDICTIONS", analysis.predictions()),
        )
    }
    return c.freeze(
        files,
        SOURCES + [TEST, *deps],
        parent=PARENT,
        protocols=[c.source(*item) for item in TEXTS],
        control_sha256=CONTROL,
        training_parent=B2,
        m1_parent=B3,
        s1_parent=S1,
        review="VERDICT_ADDENDUM14.json",
    )


def verify(release):
    files = packet()
    c.verify_files(REVIEW, files)
    c.anchored(
        release,
        [*SOURCES, TEST, *dependencies(), *(REVIEW / k for k in [*files, "README.md", "CPU_TESTS.json"])],
    )
    c.git("merge-base", "--is-ancestor", PARENT, release)
    return dict(
        release=release,
        bindings_sha256=tr.sha256_file(REVIEW / "BINDINGS.json"),
        fits=len(requests()),
        endpoints=30,
    )


def check_host(release):
    c.full(release)
    bindings = tr.read(REVIEW / "BINDINGS.json")
    for f, digest in bindings["dependencies"].items():
        require(tr.sha256_file(Path(f)) == digest, "Deployed source drift")
    for name, digest in bindings["files"].items():
        require(tr.sha256_file(REVIEW / name) == digest, "Deployed registration drift")
    require(
        requests() == tr.read(REVIEW / "REQUESTS.json") and tr.execution_commit() == release,
        "Unexpected runner release",
    )
    control(tr.ROOT / "CONTROL_PASS.json")
    require(
        (tr.ROOT / "B2.head").read_text().strip() == B2
        and (tr.ROOT / "note1/B3.head").read_text().strip() == B3,
        "C1 or M1 revision changed",
    )
    return dict(
        release=release,
        bindings_sha256=tr.sha256_file(REVIEW / "BINDINGS.json"),
        fits=len(requests()),
        endpoints=30,
    )
