"""Verify numeric Addendum 7 evidence, including reused endpoints and the V1 draw stream."""
from dataclasses import replace
import json
from pathlib import Path
import re
from zipfile import ZipFile

from experiments.p012 import a11_addendum7 as reg, a11_addendum6 as prior, a11_grid as grid
from experiments.p012.a11_grid_data import read
from operations.p012.a11_addendum4_analysis import greedy, sampled, pct
from operations.p012.a11_addendum6_evidence import within, last_losses, diagnostics

PREVIOUS = "amendment11_addendum6_results_v1"
SHAPES = {**reg.SHAPES, **reg.T2, **{f"p{p}_k{k}_e{e}": (p, k, e) for p, k, e in reg.F1}}


def label(a):
    return {v: k for k, v in SHAPES.items()}[a.p, a.k, a.e]


def unpack(a, seed, paths, science, registry=reg):
    if not re.fullmatch("[0-9a-f]{40}", science):
        raise ValueError("Need full scientific commit")
    cfg, raw = grid.eval_request(replace(a, p=0), None, grid.REPORT)
    path = paths["greedy"]
    correct, spec = registry.validate_greedy(a, seed, path, cfg, raw, science)
    order, values = greedy(path)
    with ZipFile(path) as z:
        loss = last_losses(z, a.p*a.k*a.e//8) if a.p else None
    if sum(values.values()) != correct or len(order) != len(raw.splitlines()):
        raise ValueError("Greedy totals or question count differ")
    scores = {"greedy": values}
    if "sampled" in paths:
        if not registry.samples(a):
            raise ValueError("Unregistered sampled endpoint")
        with ZipFile(paths["sampled"]) as z:
            result = json.loads(z.read("RESULTS.json"))
            gen = json.loads(z.read("evaluation/generation/MANIFEST.json"))
            if (result["arm"] != a.name or gen["code_commit"] != science
                    or result["git"] != {"P012_CODE_COMMIT": science, "git_head": science, "git_status_porcelain": ""}):
                raise ValueError("Wrong sampled arm or checkout")
        scores["sampled"] = sampled(paths["sampled"], spec, order)
    info = {metric: {**diagnostics(paths[metric], loss), "archive_sha256": grid.sha256_file(paths[metric]),
                     "accuracy_pct": pct(scores[metric])} for metric in scores}
    return order, scores, info


def historical(reports, a):
    root = reports / PREVIOUS
    index = read(root / "INDEX.json")
    name = prior.key(a, 17)
    old = prior.historical(a, 17)
    refs = index["endpoints"].get(name, {})
    paths = {k: within(root, ref) for k, ref in refs.items()}
    if old:
        if "greedy" in paths:
            raise ValueError("Historical greedy endpoint redefined")
        paths["greedy"] = within(reports, old)
    order, scores, info = unpack(a, 17, paths, index["science_commit"], prior)
    if info != read(root / "ANALYSIS.json")["endpoints"][name]:
        raise ValueError("Published diagnostics differ")
    return order, scores, info


def load(block, reports, index=None, root=None):
    """Only accepted or subsequently cleared rows may enter the analysis index."""
    order, scores, info = None, {"greedy": {}, "sampled": {}}, {}

    def add(a, seed, payload):
        nonlocal order
        ids, data, meta = payload
        if order is not None and ids != order:
            raise ValueError("Question order changed")
        order = ids
        key = reg.key(a, seed)
        if key in info:
            raise ValueError("Duplicate endpoint")
        info[key] = meta
        for metric, values in data.items():
            scores[metric][a.model, label(a), seed, a.lr] = values

    if block in {"h4", "h5", "t2"}:
        rates = prior.H4_RATES if block != "t2" else (3e-6, 1e-5)
        for m in reg.OTHERS:
            for name, shape in reg.SHAPES.items():
                if block == "t2" and name not in {"P", "K8"}:
                    continue
                for lr in rates:
                    a = grid.Arm("h4", m, "gsm8k", *shape, lr=lr)
                    add(a, 17, historical(reports, a))
    elif block == "f1":
        a = grid.Arm("h3", reg.ANCHOR, "gsm8k", *reg.SHAPES["P"], lr=3e-6)
        add(a, 17, historical(reports, a))
    elif block == "m1":
        for a in reg.registered(grid.Arm):
            if a.group != "m1" or reg.disposition(a, 17) != "reuse_b0":
                continue
            path = within(reports, reg.historical(a, 17))
            with ZipFile(path) as z:
                science = json.loads(z.read("training/MANIFEST.json"))["code_commit"]
            add(a, 17, unpack(a, 17, {"greedy": path}, science))
    if index is not None:
        cells = {reg.key(a, 29 if a.group == "h5" else 17): a for a in reg.registered(grid.Arm)}
        for name, row in index["endpoints"].items():
            if name not in cells:
                raise ValueError("Unregistered Addendum 7 endpoint")
            a = cells[name]
            if a.group != block or row["status"] in {"pending_review", "invalidated"}:
                continue
            seed = 29 if block == "h5" else 17
            mode = reg.disposition(a, seed)
            if row["status"] != "accepted" or mode == "reuse_b0":
                raise ValueError("A fresh endpoint requires a cleared scientific path")
            refs = row["evidence"]
            if set(refs) != ({"greedy", "sampled"} if reg.samples(a) else {"greedy"}):
                raise ValueError("Missing or unexpected evaluation")
            paths = {k: within(root, v) for k, v in refs.items()}
            add(a, seed, unpack(a, seed, paths, row["science_commit"]))
    return order, scores, info
