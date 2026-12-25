"""Dry run of the real S1/S2 host path on CPU, from training request to retired weights.

The packet's own tests drive a simulated backend and one validation loser. This script drives HostBackend,
the worker's train() and generate(), the frozen scorer, packaging, verification and retirement. Only these
are replaced: the GPU launcher, LLaMA-Factory, vLLM, tokenizers and the private S2 rows. Generated answers
are archived answers from earlier public runs, so the expected scores are known beforehand.

    python -B rehearse_a11_addendum10.py --out REHEARSAL_A10.json     (from an unpacked tree of the target commit)
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import time
import types
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path.cwd()))
CODE = "3"*40
os.environ["P012_CODE_COMMIT"] = CODE

from operations.p012 import a11_addendum10_budget as budget, a11_addendum10_queue as q

run = q.run
R = Path("reports/p012_20261111")
P1 = R/"amendment11_p1_s17_v1"
sha = lambda b: sha256(b).hexdigest()


def packet(m, t, n):
    return ZipFile(P1/f"a11_p1_{m}_{t}_p{n}_k1_e2_s17_v1_greedy_v1.zip")


def answers(m, t, n):
    z = packet(m, t, n)
    raw = [json.loads(x) for x in z.read("evaluation/generation/raw.jsonl").splitlines()]
    lab = [json.loads(x) for x in z.read("scores/labels.jsonl").splitlines()]
    return dict(raw={r["id"]: r for r in raw}, labels={r["id"]: r for r in lab},
                manifest=json.loads(z.read("evaluation/generation/MANIFEST.json")), inputs=z.read("evaluation/inputs.jsonl"))


def main(out):
    real = run.requests()
    pick = [r for r in real if (r["block"], r["model"], r["n"]) in
            {("S1", "llama_instruct", 32), ("S1", "llama_base", 16)} or r["block"] == "S2" and r["draw"] == 20261203]
    pick = [json.loads(json.dumps(r)) for r in pick]
    source = {"math": answers("llama_instruct", "math", 128), "gsm8k": answers("llama_base", "gsm8k", 128)}
    small = {"math": answers("llama_instruct", "math", 32)}
    blobs = {}
    for r in pick:
        if r["block"] == "S1":
            blobs[r["data_file"]] = packet(r["model"], r["task"], r["n"]).read("training/inputs/examples.jsonl")
            assert sha(blobs[r["data_file"]]) == r["data_sha256"]
        else:  # Private rows are replaced by public rows of the same count.
            blobs[r["data_file"]] = b"".join(packet("llama_instruct", "math", 256).read(
                "training/inputs/examples.jsonl").splitlines(keepends=True)[-r["n"]:])
            r["data_sha256"] = sha(blobs[r["data_file"]])
    groups = []
    for r in pick:
        if run.group(r) not in groups:
            groups.append(run.group(r))

    # Stand-in for holdout500: 500 test questions. Validation answers are mixed to give chosen totals.
    lines = source["math"]["inputs"].splitlines(keepends=True)[:500]
    hold = b"".join(lines)
    ids = [json.loads(x)["id"] for x in lines]
    good = [i for i in ids if source["math"]["labels"][i]["correct"]]
    wrong = [i for i in ids if not source["math"]["labels"][i]["correct"]]
    plan = {(32, 2): (100, 100, 99), (32, 16): (90, 101, 101), (256, 2): (90, 91, 103)}
    winners = {(32, 2): 1e-6, (32, 16): 3e-6, (256, 2): 1e-5}
    endpoint = run.endpoint

    def fake_endpoint(req, phase):
        cfg, name, count, digest = endpoint(req, phase)
        return (cfg, name, count, digest) if phase == "test" else (cfg, name, 500, sha(hold))

    state = dict(req=None, phase=None, launches=[], fail={("validation", pick[3]["run_id"])}, max_live=0)
    expected = {}

    class Tok:
        chat_template = None
        eos_token_id = 0

    class Engine:
        def __init__(self, model, **kw):
            assert Path(model, "model.safetensors").is_file() and kw["seed"] == 17 and kw["max_model_len"] == 8192

        def get_tokenizer(self):
            return Tok()

        def generate(self, prompts, params, use_tqdm):
            req, phase = state["req"], state["phase"]
            assert params.temperature == 0 and params.max_tokens == 4096 and params.n == 1
            src = source[req["task"]] if req["n"] != 32 or req["epochs"] != 2 else small["math"]
            rows = [json.loads(x) for x in (source[req["task"]]["inputs"] if phase == "test" else hold).splitlines()]
            res = []
            if phase == "validation":
                hits = plan[req["n"], req["epochs"]][run.RATES.index(req["lr"])]
                give = dict(zip(ids, good[:hits]+[wrong[k % len(wrong)] for k in range(500-hits)]))
            for row, p in zip(rows, prompts, strict=True):
                a = source["math"]["raw"][row["id"]] if phase == "validation" else src["raw"][row["id"]]
                if phase == "validation":  # Right answer for the first `hits` solvable questions, no box elsewhere.
                    ok = row["id"] in good[:hits]
                    a = a if ok else dict(a, text="no final answer")
                res.append(types.SimpleNamespace(prompt_token_ids=p["prompt_token_ids"], outputs=[types.SimpleNamespace(
                    index=0, finish_reason=a["finish_reason"], token_ids=a["token_ids"], text=a["text"],
                    stop_reason=a.get("stop_reason"))]))
            if phase == "test":
                expected[req["run_id"]] = {i: int(l["correct"]) for i, l in src["labels"].items()}
            return res

    def run_exp(args, callbacks):
        n = len(Path(args["dataset_dir"], "examples.jsonl").read_bytes().splitlines())
        steps = n*args["num_train_epochs"]//args["per_device_train_batch_size"]
        first = state["req"]["first_loss"] or .5
        st = types.SimpleNamespace(max_steps=steps, global_step=0)
        for c in callbacks:
            c.on_train_begin(None, st, None)
        log = []
        for k in range(1, steps+1):
            st.global_step = k
            loss = first if k == 1 else round(first/(1+k/50), 4)
            log.append(dict(step=k, loss=loss))
            for c in callbacks:
                c.on_log(None, st, None, logs=dict(loss=loss))
        ck = Path(args["output_dir"])
        ck.mkdir()
        (ck/"trainer_state.json").write_text(json.dumps(dict(max_steps=steps, global_step=steps, log_history=log)))
        for name in ("model.safetensors", "config.json", "tokenizer.json", "tokenizer_config.json", "generation_config.json"):
            (ck/name).write_text(name+args["output_dir"][-60:])

    class Generation:
        eos_token_id = 0
        from_pretrained = classmethod(lambda cls, p: cls())

    mods = {k: types.ModuleType(k) for k in ("transformers", "vllm", "huggingface_hub", "llamafactory", "llamafactory.extras",
            "llamafactory.extras.misc", "llamafactory.train", "llamafactory.train.tuner")}
    mods["transformers"].GenerationConfig = Generation
    mods["transformers"].TrainerCallback = object
    mods["vllm"].LLM = Engine
    mods["vllm"].SamplingParams = lambda **k: types.SimpleNamespace(**k)
    mods["huggingface_hub"].snapshot_download = lambda *a, **k: "/nonexistent"
    mods["llamafactory.extras.misc"].get_device_count = lambda: 1
    mods["llamafactory.extras.misc"].use_ray = lambda: False
    mods["llamafactory.train.tuner"].run_exp = run_exp
    spec = run.grid.model_spec
    dist = types.SimpleNamespace(read_text=lambda _: json.dumps(dict(vcs_info=dict(commit_id=run.tr.LI_COMMIT))))
    real_dist = run.metadata.distribution
    prompt = lambda row, tok, cfg: source[cfg.task]["raw"][row["id"]]["prompt_token_ids"]
    stops = {}
    for t, s in source.items():
        stops[t] = {k: s["manifest"][k] for k in ("native_eos_ids", "template_terminator_ids", "stop_token_ids")}

    def launch(work, tag, worker, device, name):
        """What the GPU launcher does, with the worker called in this process."""
        act, run_id, phase, attempt = worker[-4:]
        req = next(r for r in pick if r["run_id"] == run_id)
        state.update(req=req, phase=phase)
        state["launches"].append((run_id, phase, attempt))
        fail = (phase, run_id) in state["fail"]
        (work/(tag+".log")).write_text("CUDA out of memory" if fail else "")
        (work/"GPU_MEMORY.csv").write_text("")
        try:
            if fail:
                state["fail"].remove((phase, run_id))
                raise subprocess.CalledProcessError(1, worker)
            assert work == run.path_for(q.ROOT, req, phase, int(attempt))
            if act == "train":
                run.train(q.ROOT, req, work)
            else:
                run.generate(q.ROOT, req, phase, work)
        finally:
            run.save(work/"TIMING.json", dict(phase=tag, device_index=0, wall_seconds=2.5, success=not fail,
                     peak_gpu_memory_MiB_sampled=1, code_commit=CODE))
            state["max_live"] = max(state["max_live"], len(list(q.ROOT.parent.glob("training/a10/*/checkpoint/model.safetensors"))))

    def scorer(cmd, **kw):
        act, run_id, phase, attempt = cmd[-4:]
        assert act == "score"
        run.score(run.path_for(q.ROOT, next(r for r in pick if r["run_id"] == run_id), phase, int(attempt)), phase)

    tmp = TemporaryDirectory()
    root = Path(tmp.name)/"a10"
    root.mkdir()
    for f, b in blobs.items():
        (root/f).parent.mkdir(parents=True, exist_ok=True)
        (root/f).write_bytes(b)
    for t in source:
        d = root.parent/"data"/t
        d.mkdir(parents=True)
        (d/"test.jsonl").write_bytes(source[t]["inputs"])
        (d/"holdout500.jsonl").write_bytes(hold)
    done, stop, problems, rows_seen = [], threading.Event(), [], {}

    def publisher():
        while not stop.is_set():
            for p in sorted((root/"completed").glob("*.json")) if (root/"completed").is_dir() else ():
                if p.stem in done or not p.read_bytes().endswith(b"}\n"):
                    continue
                try:
                    sig = json.loads(p.read_bytes())
                    raw = (root/"archive"/(p.stem+".zip")).read_bytes()
                    rows_seen[p.stem] = q.verify_packet(raw, sig)
                    for bad in ("0"*64,):
                        try:
                            q.retire(root, p.stem, "1"*40, bad, sig["row_sha256"])
                        except ValueError:
                            pass
                        else:
                            problems.append("wrong hash accepted")
                    q.retire(root, p.stem, "1"*40, sig["zip_sha256"], sig["row_sha256"])
                    done.append(p.stem)
                except Exception as e:
                    problems.append(f"{p.stem}: {type(e).__name__}: {e}")
                    (root.parent/"HOLD").write_text("")
                    return
            time.sleep(.1)

    fakes = [patch.dict(sys.modules, mods), patch.object(q, "ROOT", root), patch.object(run, "requests", lambda: pick),
             patch.object(run, "expected_groups", lambda: iter(groups)), patch.object(run, "endpoint", fake_endpoint),
             patch.object(run.grid, "model_spec", lambda a: dict(spec(a), files=[])),
             patch.object(run.grid, "lengths_and_encoder", lambda a, m: lambda r: (100, None)),
             patch.object(run, "verify_versions", lambda v: v), patch.object(run.tr, "enable_determinism", lambda: None),
             patch.object(run.metadata, "distribution", lambda n: dist if n == "llamafactory" else real_dist(n)), patch.object(run, "render_prompt_tokens", prompt),
             patch.object(run, "termination_tokens", lambda tok, eos, fam: stops[state["req"]["task"]]),
             patch.object(q.gate, "admit", lambda gib: None), patch.object(q.gate, "device_uuid", lambda i: "x"),
             patch.object(q.gate, "environment", lambda phase: dict(P012_CODE_COMMIT=CODE, PATH=os.environ["PATH"])),
             patch.object(q.tr, "launch", launch), patch.object(q.subprocess, "run", scorer)]
    for f in fakes:
        f.start()
    thread = threading.Thread(target=publisher, daemon=True)
    thread.start()
    report = {}
    try:
        back = q.HostBackend(root)
        s1 = q.run_block("S1", back)
        gate = [r for r in s1["rows"] if r["n"] == 32]
        # The gate reads one S1 row. It must not open for the archived two-epoch answers.
        low = [dict(gate[0], greedy={i: int(l["correct"]) for i, l in small["math"]["labels"].items()},
                    boxed={i: 1 for i in small["math"]["labels"]})]
        assert q.block_gate("S2", low)["run"] is False
        s2 = q.run_block("S2", back, s1_rows=s1["rows"])
        first = list(state["launches"])
        again = q.run_block("S2", q.HostBackend(root), s1_rows=q.run_block("S1", q.HostBackend(root))["rows"])
        assert state["launches"] == first and again["rows"] == s2["rows"], "Restart repeated finished work"
        stop.set()
        thread.join(30)
        assert not problems, problems
        rows = s1["rows"]+s2["rows"]
        assert len(done) == len(rows) == 11 and {r["run_id"]: r for r in rows} == rows_seen
        for r in rows:
            if r["greedy"] is not None:
                assert r["greedy"] == expected[r["run_id"]], "Scores differ from the archived scores"
        tested = {(r["n"], r["epochs"]): r["lr"] for r in s2["rows"] if r["greedy"] is not None}
        assert tested == winners
        val = {(r["n"], r["epochs"], r["lr"]): r["val_correct"] for r in s2["rows"]}
        assert val == {(*k, lr): h for k, v in plan.items() for lr, h in zip(run.RATES, v)}
        assert not list(root.parent.glob("training/a10/*/checkpoint/model.safetensors")), "Weights left behind"
        used = budget.ledger(root.parent)
        count = {p: sum(x[1] == p for x in first) for p in ("train", "validation", "test")}
        assert count == dict(train=11, validation=10, test=5) and s2["retries"] == [pick[3]["run_id"]]
        assert float(used["used_seconds"]) == 2.5*len(first)
        assert sum(b["failed"] for b in used["by_block"].values()) == 1
        report = dict(passed=True, fits=len(rows), launches=count, injected_failures=1, retries=s2["retries"],
                      most_models_on_disk=state["max_live"], gate=s2["gate"], tested={f"{n}x{e}": lr for (n, e), lr in tested.items()},
                      answers_rescored=sum(len(r["greedy"]) for r in rows if r["greedy"]), restart_repeated_launches=0,
                      weights_left=0, ledger_matches_launches=True)
    except BaseException as e:
        stop.set()
        report = dict(passed=False, error=f"{type(e).__name__}: {e}"[:1500], publisher=problems)
        import traceback
        traceback.print_exc()
    finally:
        for f in reversed(fakes):
            f.stop()
    out.write_text(json.dumps(dict(target_commit="2f087bf449b8df74b1822b4b87e29d2460efd248", **report), indent=2)+"\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", type=Path, required=True)
    main(a.parse_args().out)
