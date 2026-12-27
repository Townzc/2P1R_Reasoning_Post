"""CPU-only A14 checks. Disposable fixtures never publish or start a model."""

from __future__ import annotations

import copy
import json
import math
import subprocess as sp
import tempfile
from decimal import Decimal as D
from pathlib import Path
from unittest import TestCase, mock
from zipfile import ZipFile

from operations.p012 import a11_addendum14 as b
from operations.p012 import a11_addendum14_analysis as q
from operations.p012 import a11_addendum14_budget as budget
from operations.p012 import a11_addendum14_dispatch as d
from operations.p012 import a11_addendum14_evidence as e
from operations.p012 import a11_addendum14_runtime as rt
from operations.p012.a11_addendum14 import DRAWS, LI, QI, encode, orig, sha, tr


def fake_labels(model, score, kind):
    return {
        (draw, k, lr, epoch): score
        for draw in DRAWS
        for k in orig.ARMS
        for lr in b.rates(model, k)
        for epoch in orig.EPOCHS[k]
        if k != kind
    }


def old_packet(req, epoch, parent):
    """Exercise evidence parsing on real archived bytes with a simulated new registration."""
    name = b.endpoint(req, epoch)
    attempt = 1
    request = b.trial(req, epoch, attempt)
    old = tr.run_id(req["model"], "gsm8k", req["draw"], req["cell"], parent)
    if epoch < 16 and req["cell"] == "R":
        old += f"_step{64 * epoch}"

    def read(f):
        return json.loads(files[f])

    with ZipFile(b.C1 / "evidence" / (old + ".zip")) as z:
        files = {k: z.read(k) for k in z.namelist()}
    with ZipFile(b.C1 / "note1/evidence" / (old + ".zip")) as z:
        files.update({k: z.read(k) for k in z.namelist() if k.startswith("m1/")})
    row = read("row.json")
    row.update(request)
    decision = b.l_decision(req, row["val_correct"]) if req["cell"] == "L" else None
    if decision is not None:
        files["SELECTION.json"] = encode(decision)
    stages = b.stages(req, epoch, decision)
    if "sampled" not in stages:
        row.pop("sampled", None)
        files = {k: v for k, v in files.items() if not k.startswith("sampled/")}
    files["row.json"] = encode(row)
    files["REQUEST.json"] = encode(request)
    rev = b.PARENT
    ticket = "b" * 64
    manifest = read("training/MANIFEST.json")
    manifest.update(
        run_id=name,
        c1=req,
        config=req["config"],
        control_commit=b.B2,
        control_sha256=b.CONTROL,
        authority=b.PROTOCOL,
        code_commit=rev,
        admission_sha256=ticket,
        registration_sha256=tr.sha256_file(b.REVIEW / "REQUESTS.json"),
        entry_sha256=tr.sha256_file(Path(rt.__file__)),
        boundary_sha256=None,
    )
    files["training/MANIFEST.json"] = encode(manifest)
    files["training/STATUS.json"] = encode(dict(run_id=name, success=True))
    path = "training/checkpoint/trainer_state.json"
    state = read(path)
    for x in state["log_history"]:
        if "learning_rate" in x:
            x["learning_rate"] = req["lr"] * (1 + math.cos(math.pi * x["step"] / state["max_steps"])) / 2
    files[path] = encode(state)
    for k in ("TIMING.json", "training/TIMING.json"):
        files[k] = encode(dict(read(k), code_commit=rev))
    for s in stages:
        k = s + "/generation/MANIFEST.json"
        m = read(k)
        m.update(code_commit=rev)
        m["config"].update(model="checkpoint:" + name, training_run_id=name)
        m["checkpoint_verification"]["training_run_id"] = name
        files[k] = encode(m)
        f = s + "/scores/MANIFEST.json"
        files[f] = encode(dict(read(f), code_commit=rev, generation_manifest_sha256=sha(files[k])))
    ckpt = "training/CHECKPOINT_FILES.json"
    ck_hash = sha(files[ckpt])
    shards = {x["path"]: x["sha256"] for x in read(ckpt) if b.ev.SHARD.fullmatch(x["path"])}
    files["M1_TIMING.json"] = encode(dict(success=True, wall_seconds=4.0, code_commit=b.B3))
    files["M1_SOURCE.json"] = encode(
        dict(run=name, checkpoint_manifest_sha256=ck_hash, shards=shards, code_commit=b.B3)
    )
    sig = dict(
        run=name,
        name=name,
        protocol=b.PROTOCOL,
        admission_sha256=ticket,
        code_commit=rev,
        checkpoint_manifest_sha256=ck_hash,
        training_manifest_sha256=manifest["native_manifest_sha256"],
        row_file="row.json",
        row_sha256=sha(files["row.json"]),
        endpoints=stages,
        members_sha256={k: sha(v) for k, v in files.items()},
    )
    return files, sig, rev, ticket


class Registration(TestCase):
    def test_panel(self):
        jobs = b.requests()
        self.assertEqual(len(jobs), 12)
        self.assertEqual([r["cell"] for r in jobs], list("R" * 6 + "L" * 6))
        names = set()
        for req in jobs:
            arm = req["cell"]
            self.assertEqual(req["lr"], 3e-7 if arm == "R" else 5e-6)
            self.assertEqual(req["disposition"], "addendum14")
            self.assertEqual(req["dose"]["expected_updates"], 1024 if arm == "R" else 128)
            self.assertEqual(req["data"]["sha256"], tr.S1[req["draw"]][0])
            for epoch in b.EPOCHS[arm]:
                self.assertEqual(req, b.lookup(b.trial(req, epoch, 1)))
                names.add(b.endpoint(req, epoch))
        self.assertEqual(len(names), 30)
        self.assertEqual(len(b.old_rows()), 135)
        self.assertEqual(b.old_rows(), tr.read(b.REVIEW / "C1_GSM.json"))
        self.assertEqual(b.control(b.C1 / "verification/CONTROL_PASS.json")["code_commit"], b.B2)
        self.assertEqual(len(q.predictions()), 14)

    def test_grid_intact(self):
        self.assertEqual(len(list(tr.registered())), 240)
        self.assertEqual(b.rates(QI, "L"), [1e-6, 3e-6, 5e-6, 1e-5, 3e-5])
        self.assertEqual(b.rates(LI, "L"), [1e-6, 3e-6, 5e-6, 1e-5])
        self.assertEqual(b.rates(LI, "R"), [3e-7, 1e-6, 3e-6, 1e-5])
        self.assertEqual(b.rates(QI, "K8"), [3e-7, 1e-6, 3e-6, 1e-5])
        for bad in [("L", 3e-7), ("P", 5e-6), ("R", 3e-6), ("K8", 3e-7)]:
            with self.assertRaises(ValueError):
                b.run_id(QI, "gsm8k", DRAWS[0], *bad)
        with self.assertRaises(ValueError):
            tr.run_id(LI, "gsm8k", DRAWS[0], "L", 5e-6)
        with self.assertRaises(ValueError):
            b.run_id(QI, "gsm8k", DRAWS[0], "L", 5e-6, 3)

    def test_native_binding(self):
        for req in b.requests():
            with b.replace(
                tr,
                "inspect_data",
                lambda *a: (
                    {k: req["data"][k] for k in ("rows", "bytes", "sha256")},
                    {tr.FAMILIES[req["model"]]: req["length_report"]},
                    512,
                    {1},
                ),
            ):
                b.native(req)
                with self.assertRaises(ValueError):
                    b.native(dict(req, lr=9e-5))

    def test_l_ties(self):
        qi = b.requests()[6]
        li = b.requests()[9]
        self.assertTrue(b.l_decision(qi, 405)["sample"])
        self.assertFalse(b.l_decision(qi, 404)["sample"])
        self.assertFalse(b.l_decision(li, 317)["sample"])
        self.assertTrue(b.l_decision(li, 318)["sample"])
        self.assertEqual(b.stages(qi, 2, b.l_decision(qi, 405)), ["validation", "greedy", "sampled"])
        self.assertEqual(b.stages(li, 2, b.l_decision(li, 300)), ["validation", "greedy"])
        with self.assertRaises(ValueError):
            b.stages(qi, 2, dict(b.l_decision(qi, 400), sample=True))
        with self.assertRaises(ValueError):
            b.l_decision(qi, True)

    def test_lazy_sampling_gate(self):
        base = {"validation": 1, "greedy": 2, "sampled": 3}
        for count in (402, 405):
            events = []
            with (
                mock.patch.object(
                    rt, "labels", side_effect=lambda *args: events.append("count") or {"v": count}
                ),
                mock.patch.object(rt, "save", side_effect=lambda *args: events.append("frozen")),
            ):
                for stage, _ in rt.Stages(base, b.requests()[6], Path(".")).items():
                    events.append(stage)
            self.assertEqual(
                events,
                ["validation", "count", "frozen", "greedy"] + (["sampled"] if count == 405 else []),
            )
        for e0 in (2, 4, 8, 16):
            self.assertEqual("sampled" in b.stages(b.requests()[0], e0, None), e0 == 16)

    def test_holdout_only(self):
        counts = fake_labels(QI, 350, None)
        chosen = q.choices(QI, counts)
        self.assertEqual(chosen[DRAWS[0], "R*"], (DRAWS[0], "R", 3e-7, 2))
        self.assertEqual(chosen[DRAWS[0], "R"], (DRAWS[0], "R", 3e-7, 16))
        counts[DRAWS[0], "R", 1e-6, 4] = 500
        self.assertEqual(q.choices(QI, counts)[DRAWS[0], "R*"][3], 4)
        counts.popitem()
        with self.assertRaises(ValueError):
            q.choices(QI, counts)


class CostAndHandoff(TestCase):
    def test_limits(self):
        for hours, drop in (
            ("58.2", []),
            ("58.20001", ["S1"]),
            ("59.7", ["S1"]),
            ("59.701", ["S1", "B"]),
            ("62.1", ["S1", "B"]),
        ):
            v = budget.admission("B", D(hours) * 3600)
            self.assertEqual(v["cancelled"], drop)
            self.assertFalse(v["in_flight_stop"])
        first = budget.admission("B", 58 * 3600)
        self.assertTrue(budget.admission("S1", D("60.5") * 3600, first)["admit"])
        self.assertFalse(budget.admission("S1", D("60.50001") * 3600, first)["admit"])
        self.assertFalse(
            budget.admission("S1", D("59.5") * 3600, budget.admission("B", 59 * 3600))["admit"]
        )
        with self.assertRaises(ValueError):
            budget.admission("S2", 1)
        with self.assertRaises(ValueError):
            budget.admission("S1", 100)

    def test_failed_attempt_not_free(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i in range(2):
                folder = root / "training" / ("a11_a14_fixture_v" + str(i + 1))
                folder.mkdir(parents=True)
                (folder / "TIMING.json").write_bytes(
                    encode(dict(device_index=0, success=bool(i), phase="training", wall_seconds=30 + i))
                )
            self.assertEqual(sum(D(v["seconds"]) for v in budget.fit_timings(root)), 61)
            (root / "training/a11_a14_fixture_v2_step512").mkdir()
            self.assertEqual(len(budget.fit_timings(root)), 2)
            (root / "measurements/a11_a14_incomplete").mkdir(parents=True)
            with self.assertRaises(ValueError):
                budget.fit_timings(root)

    def test_boundary(self):
        by = {
            k: dict(timings=n, seconds=str(n))
            for k, n in (("S1", 0), ("S2", 0), ("B", 0), ("C1", 300), ("note1", 120))
        }
        raw = dict(by_block=by, revision=b.PROTOCOL, cap_hours=62, used_seconds="420")
        first = budget.boundary("B", raw)
        self.assertTrue(first["admission"]["admit"])
        with self.assertRaises(ValueError):
            budget.boundary("S1", raw, first["admission"])
        by["B"] = dict(timings=72, seconds="72")
        raw["used_seconds"] = "492"
        self.assertTrue(budget.boundary("S1", raw, first["admission"])["admission"]["admit"])
        with self.assertRaises(ValueError):
            budget.boundary("B", raw)
        by["S2"]["timings"] = 1
        with self.assertRaises(ValueError):
            budget.boundary("S1", raw, first["admission"])

    def test_no_duplicate_after_lost_ack(self):
        answers = [dict(status="ready"), sp.CalledProcessError(255, ["ssh"]), dict(status="running")]
        with (
            mock.patch.object(d, "rpc", side_effect=answers) as rpc,
            mock.patch.object(d.d.time, "sleep"),
        ):
            status = d.launch(dict(checks=dict(release=b.PARENT), block="B"))
        self.assertEqual(status["status"], "running")
        self.assertEqual([call.args[1] for call in rpc.call_args_list], ["snapshot", "start", "snapshot"])
        with self.assertRaises(ValueError):
            d.state_file("S2", "START")


class PredictionsAndReceipts(TestCase):
    def test_held_out_math_calibration(self):
        rows, refs = q.original("math", LI)
        points = {k[1:]: q.math_point(row, refs[k]) for k, row in rows.items() if k[0] == DRAWS[1]}
        group = q.predict_group(LI, DRAWS[1], points)
        self.assertEqual(len(points), 27)
        self.assertAlmostEqual(q.mae(group["errors"], "by_G"), 0.6170388417450603, places=9)
        self.assertAlmostEqual(q.mae(group["errors"], "by_steps"), 1.1, places=9)
        self.assertEqual([group[k] for k in ("na_gap_pp", "nc_pp", "nf_pp")], [-0.18, 10.08, 11.2])

    def test_interpolation(self):
        table = [(0.1, 10), (0.1, 30), (10, 40)]
        self.assertAlmostEqual(q.log_g(table, 1.0), 30.0)
        self.assertEqual(q.log_g(table, 0.1), 20)
        for target in (0.099, 11):
            with self.assertRaises(ValueError):
                q.log_g(table, target)

    def test_n_line(self):
        groups = [
            dict(
                model=m,
                draw=d,
                checks={"N-a": True, "N-c": True, "N-f": True, "N-g": True},
                errors=[dict(test=10, by_G=11, by_steps=12) for _ in range(2)],
            )
            for m in (LI, QI)
            for d in DRAWS
            if (m, d) != (LI, DRAWS[0])
        ]
        summary = dict(
            P_minus_R=dict(delta_pp=-3),
            L_minus_R=dict(classification="equivalent"),
            fixed_3e_minus7={
                k: dict(pooled=dict(classification="equivalent")) for k in ("P_minus_R", "K8_minus_R")
            },
        )
        panel = {m: copy.deepcopy(summary) for m in (LI, QI)}
        groups[0]["checks"]["N-a"] = False
        self.assertTrue(all(q.n_flags(groups, panel)[0].values()))
        groups[1]["checks"]["N-a"] = False
        groups[1]["checks"]["N-g"] = None
        panel[QI]["P_minus_R"]["delta_pp"] = 3.0
        for g in groups:
            for p in g["errors"]:
                p["by_G"] = 11.5
        flags, _ = q.n_flags(groups, panel)
        self.assertFalse(flags["N-a"])
        self.assertFalse(flags["N-b"])
        self.assertFalse(flags["N-d"])
        self.assertIsNone(flags["N-g"])
        with self.assertRaises(ValueError):
            q.n_flags(groups[:-1], panel)

    def test_b_line_and_scope(self):
        def pooled(cls, x):
            return dict(pooled=dict(classification=cls, delta_pp=x))

        item = dict(
            selection={"R": {k: dict(lr=3e-7) for k in DRAWS}},
            paired={k: dict(within=True) for k in DRAWS},
            greedy=dict(
                contrasts={
                    "P_minus_R": pooled("clear", 3),
                    "L_minus_R": pooled("indeterminate", 1),
                    "L_minus_R*": pooled("indeterminate", -1.5),
                }
            ),
            fixed_3e_minus7={"K8_minus_R": pooled("equivalent", 0)},
        )
        panel = {m: copy.deepcopy(item) for m in (LI, QI)}
        panel[LI]["paired"][DRAWS[0]]["within"] = False
        for d0 in DRAWS[:2]:
            panel[QI]["selection"]["R"][d0]["lr"] = 1e-5
        self.assertTrue(all(q.b_flags(panel).values()))
        panel[QI]["selection"]["R"][DRAWS[2]]["lr"] = 1e-5
        panel[QI]["paired"][DRAWS[1]]["within"] = False
        panel[QI]["greedy"]["contrasts"].update(
            {
                "P_minus_R": pooled("clear", -3),
                "L_minus_R": pooled("clear", 3),
                "L_minus_R*": pooled("indeterminate", -1.5001),
            }
        )
        panel[QI]["fixed_3e_minus7"]["K8_minus_R"] = pooled("indeterminate", 0)
        self.assertFalse(any(q.b_flags(panel).values()))
        interpretation = q.interpretation(dict.fromkeys(q.predictions(), True))
        self.assertTrue(interpretation["short_only"])
        self.assertFalse(interpretation["general_explanation_of_long_reasoning"])

    def test_joint_packet_and_partial_loss(self):
        for job, epoch, lr in (
            (b.requests()[0], 16, 1e-6),
            (b.requests()[4], 8, 3e-6),
            (b.requests()[6], 2, 1e-5),
            (b.requests()[9], 2, 1e-6),
        ):
            files, sig, rev, ticket = old_packet(job, epoch, lr)
            record = e.validate(files, sig, rev, ticket)
            self.assertEqual(set(record["m1"]), {"held", "train"})
            self.assertEqual("sampled" in record["row"], "sampled" in sig["endpoints"])
            with self.assertRaises(ValueError):
                e.validate(files, sig, rev, "a" * 64)
            removed = "m1/gsm8k_held.jsonl"
            del files[removed]
            del sig["members_sha256"][removed]
            with self.assertRaises(ValueError):
                e.validate(files, sig, rev, ticket)
