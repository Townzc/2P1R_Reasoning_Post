import contextlib
from dataclasses import replace
import io
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from experiments.p012 import a11_addendum6 as reg, a11_grid as grid, a11_v1 as v1
from experiments.p012.a11_addendum6_loss import check_loss
from experiments.p012.a11_addendum6_run import dispatch
from operations.p012 import a11_addendum6_analysis as analysis
from operations.p012.a11_addendum6_evidence import coordinate, inventory, last_losses
from operations.p012.a11_addendum6_exec import route


class Addendum6Tests(unittest.TestCase):
    def test_seed_admission_and_routes_through_real_parser(self):
        cells = list(reg.registered(grid.Arm))
        self.assertEqual(len(cells), len({a.name for a in cells}))
        self.assertEqual(len(cells), 72)
        with patch("experiments.p012.a11_addendum6_run.dispatch", return_value=True) as admit:
            for a in cells:
                before = admit.call_count
                with patch("sys.argv", ["grid", "check", a.name, "--seed", "29"]), contextlib.redirect_stderr(io.StringIO()):
                    if a.group == "h3":
                        grid.main()
                        self.assertEqual(admit.call_count, before + 1)
                    else:
                        with self.assertRaises(SystemExit):
                            grid.main()
                        self.assertEqual(admit.call_count, before)
                if reg.samples(a):
                    self.assertIn("--sampled", route("sampled", a, 17, 1, 1))
                else:
                    with self.assertRaises(ValueError):
                        route("sampled", a, 17, 1, 1)
                if reg.disposition(a, 17) in {"retained_h1_h2", "reuse_b0", "untuned"}:
                    with self.assertRaises(ValueError):
                        route("train", a, 17, 1, 1)
        base = grid.Arm("h3", reg.ANCHOR, "gsm8k", *reg.SHAPES["K8"])
        for x in (replace(base, model="llama_base"), replace(base, task="math"), replace(base, lr=3e-5),
                  replace(base, group="t1"), replace(base, p=1024)):
            self.assertFalse(reg.secondary_seed(x))

    def test_conditional_trigger_is_strict_and_per_arm(self):
        self.assertEqual(reg.expansion("h3", {1e-6: 901, 3e-6: 900}), reg.LOW)
        self.assertIsNone(reg.expansion("h3", {1e-6: 900, 3e-6: 900}))
        counts = {r: 900 for r in reg.H4_RATES}
        for r, expected in zip(reg.H4_RATES, (reg.LOW, None, None, reg.HIGH)):
            self.assertEqual(reg.expansion("h4", {**counts, r: 901}), expected)
        self.assertIsNone(reg.expansion("h4", {**counts, 1e-6: 901, 3e-5: 901}))
        with self.assertRaises(ValueError):
            reg.expansion("h4", {1e-6: 912})

    def test_loss_and_disk_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            check_loss(0.15, 2, root, "f"*40)
            self.assertFalse((root / "NONFINITE_LOSS.json").exists())
            with self.assertRaises(FloatingPointError):
                check_loss(float("nan"), 3, root, "f"*40)
            self.assertEqual(json.loads((root / "NONFINITE_LOSS.json").read_bytes())["optimizer_step"], 3)
            (root / "training").mkdir()
            arm = grid.Arm("h4", "qwen_instruct", "gsm8k", 512, lr=reg.HIGH)
            failed = root / "training" / ("a11_" + reg.key(arm, 17) + "_v1")
            failed.mkdir()
            (root / "NONFINITE_LOSS.json").rename(failed / "NONFINITE_LOSS.json")
            with (patch.object(grid, "ROOT", root), patch.object(grid, "provenance", return_value={"git_head": "f"*40}),
                  patch.object(grid, "eval_request", return_value=({}, b"")), patch.object(reg, "check_condition")):
                with self.assertRaisesRegex(ValueError, "retry forbidden"):
                    dispatch(arm, SimpleNamespace(phase="train", sampled=False, seed=17, attempt=2, references=root))
            with patch("shutil.disk_usage", return_value=SimpleNamespace(free=8 * 2**30)):
                reg.check_space("llama_base", root, root)
                with self.assertRaisesRegex(ValueError, "Insufficient"):
                    reg.check_space("qwen_instruct", root, root)

    def test_untuned_worker_hashes_snapshot_and_tuned_worker_binds_manifest(self):
        from experiments.p012.evaluation import EvalConfig
        a = grid.Arm("u1", "llama_instruct", "gsm8k")
        cfg, raw = grid.eval_request(a, None, grid.REPORT)
        cfg = EvalConfig(**cfg)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = root / "tokenizer.json"
            f.write_bytes(b"original")
            files = [{"path": f.name, "bytes": f.stat().st_size, "sha256": grid.sha256_file(f)}]
            model = {**grid.model_spec(a), "files": files}
            with patch("huggingface_hub.snapshot_download", return_value=tmp) as fetch, patch.object(grid, "model_spec", return_value=model):
                path, proof = v1.sampling_weights(cfg, {})
                self.assertEqual((path, proof["files"]), (tmp, files))
                self.assertTrue(fetch.call_args.kwargs["local_files_only"])
                self.assertEqual(fetch.call_args.kwargs["revision"], cfg.revision)
                f.write_bytes(b"changed!")
                with self.assertRaisesRegex(ValueError, "snapshot file"):
                    v1.sampling_weights(cfg, {})
            with self.assertRaisesRegex(ValueError, "revision"):
                v1.sampling_weights(replace(cfg, revision="wrong"), {})
        tuned = replace(cfg, training_run_id="run", checkpoint_manifest_sha256="b"*64)
        spec = {"members_sha256": {"training/MANIFEST.json": "a"*64}}
        proof = {"initialization_revision": tuned.revision, "training_manifest_sha256": "a"*64}
        with patch.object(v1, "verify_checkpoint", return_value=proof):
            self.assertEqual(v1.sampling_weights(tuned, spec), (tuned.model, proof))
            with self.assertRaisesRegex(ValueError, "training cited"):
                v1.sampling_weights(tuned, {"members_sha256": {"training/MANIFEST.json": "0"*64}})

    def test_crossfit_pools_before_selection_and_reuses_rates(self):
        order = ["q7", "q2", "q5", "q1", "q0", "q3"]
        odds = {q: int(i%2 == 0) for i, q in enumerate(order)}
        evens = {q: 1-v for q, v in odds.items()}
        zeros = dict.fromkeys(order, 0)
        ones = dict.fromkeys(order, 1)
        r, t = 1e-6, 3e-6
        fits, _, info = analysis.fit({17: {r: odds, t: evens, 9e-5: ones},
                                      29: {r: zeros, t: ones}}, order)
        self.assertEqual(info["common_rates"], [r, t])
        self.assertEqual(info["selection"]["selected_on_odd_applied_to_even"], r)
        self.assertEqual(info["selection"]["selected_on_even_applied_to_odd"], t)
        self.assertEqual(fits[17], zeros)
        self.assertEqual(fits[29], odds)
        self.assertEqual(info["full_test_upper_bound"]["selected_on_all"], t)

    def test_fresh_and_untuned_sampled_routes_require_a_scored_greedy_packet(self):
        # Synthetic metadata over a published H2 packet exercises admission without running a model.
        source_arm = grid.Arm("h3", reg.ANCHOR, "gsm8k", 512, lr=3e-6)
        source = grid.REPORT / reg.historical(source_arm, 17)["archive"]
        science = "a"*40
        git = {"git_head": science, "P012_CODE_COMMIT": science, "git_status_porcelain": ""}
        cases = ((source_arm, 29), (grid.Arm("u1", reg.ANCHOR, "gsm8k"), 17))
        for a, seed in cases:
            with self.subTest(arm=a.name), tempfile.TemporaryDirectory() as tmp, ZipFile(source) as src:
                root = Path(tmp)
                name = "a11_" + reg.key(a, seed) + "_v1"
                out = root / "runs" / (name + "_greedy_v1/evidence.zip")
                out.parent.mkdir(parents=True)
                base, raw = grid.eval_request(replace(a, p=0), None, grid.REPORT)
                gm = json.loads(src.read("evaluation/generation/MANIFEST.json"))
                gm.update(config=dict(base), code_commit=science)
                score = json.loads(src.read("scores/MANIFEST.json"))
                with ZipFile(out, "w") as z:
                    for field in ("scores/SUMMARY.json", "scores/labels.jsonl", "evaluation/inputs.jsonl",
                                  "evaluation/generation/raw.jsonl"):
                        z.writestr(field,src.read(field))
                    if a.p:
                        tr = json.loads(src.read("training/MANIFEST.json"))
                        tr.update(run_id=name, code_commit=science, config=grid.arm_recipe(a,grid.model_spec(a),seed)[1])
                        ckpt = src.read("training/CHECKPOINT_FILES.json")
                        z.writestr("training/MANIFEST.json",json.dumps(tr))
                        z.writestr("training/CHECKPOINT_FILES.json",ckpt)
                        z.writestr("training/inputs/examples.jsonl",src.read("training/inputs/examples.jsonl"))
                        gm["config"].update(model=str(reg.ROOT/"training"/name/"checkpoint"), training_run_id=name,
                                            checkpoint_manifest_sha256=sha256(ckpt).hexdigest())
                    payload = json.dumps(gm).encode()
                    z.writestr("evaluation/generation/MANIFEST.json",payload)
                    score["generation_manifest_sha256"] = sha256(payload).hexdigest()
                    z.writestr("scores/MANIFEST.json",json.dumps(score))
                    z.writestr("RESULTS.json",json.dumps({"arm":a.name,"git":git}))
                args = SimpleNamespace(phase="eval", sampled=True, seed=seed, attempt=1, eval_attempt=2, references=grid.REPORT)
                (root / "runs" / (name + "_sampled_v1")).mkdir()
                with (patch.object(grid, "ROOT", root), patch.object(grid, "provenance", return_value=git),
                      patch.object(grid, "verify_versions"), patch.object(v1, "evaluate") as worker,
                      contextlib.redirect_stderr(io.StringIO())):
                    self.assertTrue(dispatch(a,args))
                    work, arm, cfg, spec, inputs = worker.call_args.args[:5]
                    self.assertEqual((work.name, arm, inputs), (name + "_sampled_v2",a.name,raw))
                    self.assertEqual((cfg["temperature"],cfg["top_p"],cfg["n"],cfg["seed"]),(.7,1.,8,17))
                    self.assertEqual(spec["archive_sha256"],grid.sha256_file(out))
                    self.assertEqual(cfg["training_run_id"],name if a.p else None)
                    (root / "runs" / (name + "_sampled_v1/RESULTS.json")).write_text("{}")
                    with self.assertRaisesRegex(ValueError, "unsuccessful first attempt"):
                        dispatch(a,args)
                    with self.assertRaises(ValueError):
                        reg.validate_greedy(a,seed,out,base,raw,"b"*40)

    def test_strict_equivalence_and_direction_agreement(self):
        def result(delta, lo, hi, points):
            return analysis.verdict({"abs_delta_at_least_3pp": abs(delta)>=3, "ci_excludes_zero": hi<0 or lo>0,
                                     "lower95_pp": lo, "upper95_pp": hi}, points)
        self.assertEqual(result(3, 1, 5, {17:1,29:5}), "clear")
        self.assertEqual(result(-3, -5, -1, {17:-1,29:-5}), "clear")
        self.assertEqual(result(3, 1, 5, {17:-1,29:7}), "indeterminate")
        self.assertEqual(result(0, -2.99, 2.99, {17:0,29:0}), "equivalent")
        for lo, hi in ((-3,2),(0,3)):
            self.assertEqual(result(0, lo, hi, {17:0,29:0}), "indeterminate")
        self.assertEqual(result(3, 1, 5, {17:3}), "threshold_met")

    def test_registered_boundary_results_and_nonfinite_failure(self):
        model = "llama_base"
        scores = {(model, label, 17, r): {"a": int(r == 3e-5), "b": 0}
                  for label in reg.SHAPES for r in reg.H4_RATES}
        failures = {(model, "K8", 17, reg.HIGH): {"status": "failed_nonfinite_no_retry"}}
        with self.assertRaises(KeyError):
            analysis.core_tables(scores, scores, failures, model, (17,), "greedy")
        for label in ("L", "R", "P"):
            scores[model, label, 17, reg.HIGH] = {"a": 1, "b": 1}
        tabs = analysis.core_tables(scores, scores, failures, model, (17,), "greedy")
        self.assertNotIn(reg.HIGH, tabs["K8"][17])
        self.assertIn(reg.HIGH, tabs["P"][17])
        self.assertNotIn(reg.LOW, tabs["P"][17])
        self.assertFalse(reg.samples(grid.Arm("h3", reg.ANCHOR, "gsm8k", *reg.SHAPES["P"], lr=3e-5)))

    def test_last_64_steps_include_every_optimizer_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.zip"
            for skipped in (False, True):
                losses = [{"step": s, "loss": s} for s in range(1,129) if not skipped or s != 66]
                with ZipFile(path, "w") as z:
                    z.writestr("training/checkpoint/trainer_state.json", json.dumps({"global_step":128,"log_history":losses}))
                with ZipFile(path) as z:
                    if skipped:
                        with self.assertRaises(ValueError):
                            last_losses(z,128)
                    else:
                        self.assertEqual(last_losses(z,128),96.5)

    def test_all_frozen_predictions_and_scope_on_synthetic_labels(self):
        order = [f"q{i}" for i in range(48)]
        greedy, sampled = {}, {}
        # Identical arms tie every rate, opening no conditional cells. Sampling stays in scope.
        for a, seed in inventory().values():
            if a.lr in (reg.LOW, reg.HIGH):
                continue
            coord = coordinate(a, seed)
            greedy[coord] = {q: i%2 == 1 for i, q in enumerate(order)}
            if reg.samples(a) and a.lr != 3e-5:
                sampled[coord] = dict.fromkeys(order, .375)
        report = analysis.analyze(order, {"greedy":greedy,"sampled":sampled}, {}, {})
        pred = report["predictions"]
        self.assertEqual(len(pred),24)
        self.assertTrue(all(type(v) is bool for v in pred.values()))
        self.assertEqual({k for k,v in pred.items() if v}, {"H3-b","H3-c","H3-d","H3-f","H3-g","H3-h",
                                                            "T1-a","T1-c","H4-e","H4-f"})
        self.assertEqual(report["metrics"]["sampled"]["h4_qwen_instruct"], {"scope":"greedy_only"})
        t = report["metrics"]["sampled"]["t1"]["problem_solution"]
        self.assertEqual(t["arms"]["S4"]["common_rates"], [3e-6])
        self.assertNotIn("S4_minus_K8", t["fixed_rate_contrasts"].get(1e-5,{}))
        del sampled[reg.ANCHOR, "K8", 29, 3e-6]
        self.assertIn("pending", analysis.analyze(order, {"greedy":greedy,"sampled":sampled}, {}, {})["predictions"]["H3-g"])

    def test_new_bindings_refuse_a_changed_byte(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for shape, (archive,digest) in reg.data.ARCHIVES.items():
                packet = grid.REPORT / archive
                self.assertEqual(grid.sha256_file(packet), digest)
                with ZipFile(packet) as z:
                    blob = z.read("training/inputs/examples.jsonl")
                path = base / reg.data.relative_source(*shape)
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(blob)
                self.assertEqual(reg.data.bound_data(base,*shape)[1]["rows"],4096)
                path.write_bytes(blob+b"\n")
                with self.assertRaises(ValueError):
                    reg.data.bound_data(base,*shape)


if __name__ == "__main__":
    unittest.main()
