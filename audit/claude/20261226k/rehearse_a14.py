"""CPU rehearsal of the twelve GSM8K fits of packet 14, from the start ticket to retired weights and the B decisions.

  P012_CODE_COMMIT=RELEASE python -B rehearse_a14.py OUTPUT.json [m1-failure]       (from a checkout of the packet)

The packet's queue, worker, C1 training callback, evaluator, scorer, L selection, packaging, verification and retirement run unchanged
on the host's own paths, so this needs a scratch machine: it creates and removes the two host folders below.
Replaced: GPU launcher, LLaMA-Factory, vLLM, tokenizers, the M1 forward pass and the two private holdout files.  Answers, losses and M1
records are the archived ones of a neighbouring C1 rate, so every score, validation count and choice is known beforehand.
"""
import json, math, os, shutil, subprocess, sys, types
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

sys.path[:0] = [os.getcwd()]
from experiments.p012 import scoring
from operations.p012 import a11_addendum14 as b, a11_addendum14_budget as budget, a11_addendum14_evidence as e, a11_addendum14_queue as q, a11_addendum14_runtime as rt, a11_addendum14_analysis as an

tr, ev, evaluator, gate = b.tr, b.ev, b.evaluation, b.gate
HOST, VOLUME, RELEASE = tr.ROOT, gate.TRAIN_VOLUME, os.environ["P012_CODE_COMMIT"]
SOURCE = {"R": 1e-6, "L": 1e-5}                                                         # archived rate that stands in for the new one
digest = lambda x: sha256(x).hexdigest(); c1_id = tr.run_id                                 # the packet swaps tr.run_id while its workers run
SCRATCH = (HOST.parent, VOLUME.parents[1])
if any(p.exists() for p in SCRATCH): sys.exit("The host folders exist here. Use a scratch machine.")


def archived(req, epoch, note=False):
    n = c1_id(req["model"], "gsm8k", req["draw"], req["cell"], SOURCE[req["cell"]])+(f"_step{64*epoch}" if req["cell"] == "R" and epoch < 16 else "")
    return ZipFile(b.C1/("note1/evidence" if note else "evidence")/(n+".zip"))


lines = lambda z, k: [json.loads(x) for x in z.read(k).splitlines()]
names = {}                                                                              # digest of a stand-in file -> registered digest


def world(reqs):
    for p in (HOST, VOLUME, HOST/"note1", HOST/"tmp", b.STATE, HOST.parent/"private/a11_grid_data/gsm8k"): p.mkdir(parents=True, exist_ok=True)
    (HOST/"training").symlink_to(VOLUME); (HOST/"device").write_text("GPU-stand-in\n"); (HOST/"B2.head").write_text(b.B2+"\n"); (HOST/"note1/B3.head").write_text(b.B3+"\n")
    shutil.copy(b.C1/"verification/CONTROL_PASS.json", HOST/"CONTROL_PASS.json")
    for d, (data, _, packet) in tr.S1.items():
        (p,) = [p for p in Path("reports/p012_20261111/amendment11_s1_s17_v1").glob(f"*draw{d}*greedy*.zip") if digest(p.read_bytes()) == packet]
        z = ZipFile(p); f = HOST/"data/gsm8k"/str(d)/"p512_k1.jsonl"; f.parent.mkdir(parents=True); f.write_bytes(z.read("training/inputs/examples.jsonl"))
        (HOST/"data/gsm8k/test.jsonl").write_bytes(z.read("evaluation/inputs.jsonl"))
    # The private validation questions become dummies.  Each stand-in run answers with its archived text or, where that was wrong, with none.
    ids = [r["id"] for r in lines(archived(reqs[0], 16), "validation/scores/labels.jsonl")]
    f = HOST/"data/gsm8k/holdout500.jsonl"; f.write_text("".join(json.dumps(dict(id=i, task="gsm8k", gold="7", problem="stand-in"))+"\n" for i in ids))
    names[digest(f.read_bytes())] = tr.read(tr.DATA)["tasks"]["gsm8k"]["holdout500"]["sha256"]
    f = HOST.parent/"private/a11_grid_data/gsm8k/holdout500_k1.jsonl"; f.write_text("stand-in\n"); names[digest(f.read_bytes())] = tr.read(b.M1/"MASK_qwen_SUMMARY.json")["groups"]["gsm8k_held"]["input_sha256"]


now = {}


class Tok:
    chat_template, eos_token_id = None, 0
    def save_pretrained(self, d): [Path(d, n).write_text(n) for n in ("tokenizer.json", "tokenizer_config.json", "special_tokens_map.json")]


class Model:
    def save_pretrained(self, d, safe_serialization):
        assert safe_serialization; Path(d, "model.safetensors").write_text(now["name"]+str(now["step"])*50); Path(d, "config.json").write_text("{}"); Path(d, "generation_config.json").write_text("{}")


def run_exp(args, callbacks):
    req = now["req"]; steps = req["dose"]["expected_updates"]; lr = args["learning_rate"]; assert lr == req["lr"] and args["seed"] == 17
    old = json.loads(archived(req, 16).read("training/checkpoint/trainer_state.json")); st = types.SimpleNamespace(max_steps=steps, global_step=0); hist = []
    for c in callbacks: c.on_train_begin(None, st, None)
    for k, row in enumerate([r for r in old["log_history"] if "loss" in r], 1):
        st.global_step = now["step"] = k; hist.append(dict(step=k, epoch=row["epoch"], loss=row["loss"], learning_rate=lr*(1+math.cos(math.pi*k/steps))/2))
        for c in callbacks: c.on_log(None, st, None, logs=hist[-1], model=Model(), processing_class=Tok())
    ck = Path(args["output_dir"]); ck.mkdir(); Model().save_pretrained(ck, True); Tok().save_pretrained(ck); (ck/"trainer_state.json").write_text(json.dumps(dict(old, log_history=hist)))
    for n in ("README.md", "training_args.bin", "trainer_log.jsonl"): (ck/n).write_text(n)


class Engine:
    def __init__(self, model, **k): assert Path(model, "model.safetensors").is_file() and k["seed"] == 17 and now["name"].removesuffix("_retry") in model; self.calls = Counter()
    def get_tokenizer(self): return Tok()
    def generate(self, prompts, params, use_tqdm):
        z = archived(now["req"], now["epoch"]); many = isinstance(params, list); one = params[0] if many else params; stage = "sampled" if many else "validation" if len(prompts) == 500 else "greedy"
        log["stages"].append((now["name"], stage)) if not self.calls[stage] else None
        k = self.calls[stage]; self.calls[stage] += 1; n = len(prompts); raw = lines(z, stage+"/generation/raw.jsonl")[k*n:(k+1)*n]; lab = lines(z, stage+"/scores/labels.jsonl")[k*n:(k+1)*n]
        assert one.max_tokens == 4096 and one.temperature == (.7 if many else 0) and (not many or [p.seed for p in params] == [r["sampling_seed"] for r in raw]); out = []
        for p, r, l in zip(prompts, raw, lab, strict=True):
            text = r["text"] if stage != "validation" else r"\boxed{7}" if l["correct"] else "none"
            out.append(types.SimpleNamespace(prompt_token_ids=p["prompt_token_ids"], outputs=[types.SimpleNamespace(index=0, finish_reason=r["finish_reason"], token_ids=r["token_ids"], text=text, stop_reason=r["stop_reason"])]))
        return out


log = dict(launches=[], stages=[], failed=[])


def stamp(folder, phase, ok, commit): (folder/"TIMING.json").write_text(json.dumps(dict(phase=phase, device_index=0, success=ok, wall_seconds=2.5, peak_gpu_memory_MiB_sampled=1, code_commit=commit)))


def launch(folder, tag, command, device, gpu):
    act, name = command[-2:]; assert device == 0 and folder.name == name and command[0] == gate.PY["train" if act == "train" else "eval"]; log["launches"].append((act, name))
    req = json.loads((folder/"REQUEST.json").read_text()) if act == "train" else b.lookup(json.loads((folder/"REQUEST.json").read_text()))
    now.update(req=req, name=name, step=0, epoch=None if act == "train" else json.loads((folder/"REQUEST.json").read_text())["epoch"])
    bad = (act, name) in fail; (folder/(tag+".log")).write_text("torch.OutOfMemoryError: CUDA out of memory" if bad else "")
    try:
        if bad: log["failed"].append(name); raise subprocess.CalledProcessError(1, command)
        rt.train(ev.directory(b.ROOT, "training", name)) if act == "train" else rt.generate(folder, tr.read(folder/"REQUEST.json"), req)
    finally: stamp(folder, tag, not bad, RELEASE)


real_run = subprocess.run


def run(cmd, *a, **k):
    if cmd[0] == "nvidia-smi": return types.SimpleNamespace(stdout=b"", returncode=0)
    if len(cmd) > 2 and cmd[-2] == "score":
        folder = ev.directory(b.ROOT, "evaluations", cmd[-1]); r = tr.read(folder/"REQUEST.json"); rt.score(folder, r, b.lookup(r)); return
    return real_run(cmd, *a, **k)


def gpu(job, phase, module, args):
    assert (phase, module) == ("train", q.note.M1) and args[0] == "forward"; name = job.name; request = json.loads((b.ROOT/"evaluations"/name/"REQUEST.json").read_text()); log["launches"].append(("m1", name))
    if name == m1_fails: raise subprocess.CalledProcessError(1, ["m1"])
    z = archived(b.lookup(request), request["epoch"], note=True); (job/"m1").mkdir()
    for k in z.namelist():
        if k.startswith("m1/"): (job/k).write_bytes(z.read(k))
    stamp(job, "teacher_forcing", True, b.B3)


def events(kind, **f):
    """The collector's checks and the retirement, right after each evidence signal."""
    if kind != "evidence_ready": return
    name = f["name"]; sig = json.loads((b.ROOT/"completed"/(name+".json")).read_text()); data = (b.ROOT/"archive"/(name+".zip")).read_bytes()
    record = e.verify(data, sig, RELEASE, digest(ev.encode(ticket)), HOST/"data"); rows[name] = record["row"]
    try: e.retire(name, "1"*40, "0"*64, sig["row_sha256"])
    except ValueError: pass
    else: raise AssertionError("wrong digest accepted")
    e.retire(name, "1"*40, sig["zip_sha256"], sig["row_sha256"])


reqs = b.requests(); rows, out = {}, Path(sys.argv[1]).resolve(); second = len(sys.argv) > 2
fail = set() if second else {("train", b.run_id(*b.coordinate(reqs[1]))), ("generate", b.endpoint(reqs[2], 4)), ("generate", b.endpoint(reqs[7], 2))}
m1_fails = b.endpoint(reqs[0], 8) if second else None
mods = {k: types.ModuleType(k) for k in ("transformers", "vllm", "huggingface_hub", "llamafactory", "llamafactory.extras", "llamafactory.extras.misc", "llamafactory.train", "llamafactory.train.tuner")}
mods["transformers"].TrainerCallback = object; mods["transformers"].GenerationConfig = type("G", (), dict(eos_token_id=0, from_pretrained=classmethod(lambda c, p: c())))
mods["vllm"].LLM, mods["vllm"].SamplingParams = Engine, lambda **k: types.SimpleNamespace(**k); mods["huggingface_hub"].snapshot_download = lambda *a, **k: "/nonexistent"
mods["llamafactory.extras.misc"].get_device_count = lambda: 1; mods["llamafactory.extras.misc"].use_ray = lambda: False; mods["llamafactory.train.tuner"].run_exp = run_exp
spec, file_sha, byte_sha, dist = tr.model_spec, tr.sha256_file, ev.sha, rt.metadata.distribution
try:
    world(reqs)
    with ExitStack() as s:
        s.enter_context(patch.dict(sys.modules, mods)); swap = lambda o, k, v: s.enter_context(patch.object(o, k, v))
        for m in (tr, evaluator, scoring, e): swap(m, "sha256_file", lambda p: names.get(file_sha(p), file_sha(p)))
        swap(ev, "sha", lambda x: names.get(byte_sha(x), byte_sha(x))); swap(tr, "model_spec", lambda f: dict(spec(f), files=[])); swap(tr, "verify_versions", lambda v: v); swap(evaluator, "verify_versions", lambda v: v)
        swap(tr, "enable_determinism", lambda: None); swap(rt.metadata, "distribution", lambda n: types.SimpleNamespace(read_text=lambda _: json.dumps(dict(vcs_info=dict(commit_id=tr.LI_COMMIT)))) if n == "llamafactory" else dist(n))
        swap(evaluator, "render_prompt_tokens", lambda row, tok, cfg: [1, 2, 3]); stops = {}
        for m, f in tr.FAMILIES.items():
            info = json.loads(archived(next(r for r in reqs if r["model"] == m), 16).read("greedy/generation/MANIFEST.json")); stops[f] = {k: info[k] for k in ("native_eos_ids", "template_terminator_ids", "stop_token_ids")}
        swap(evaluator, "termination_tokens", lambda tok, eos, fam: stops[fam]); swap(gate, "device_uuid", lambda i: "GPU-stand-in"); swap(shutil, "disk_usage", lambda p: types.SimpleNamespace(free=100*2**30))
        swap(q, "launch", launch); swap(subprocess, "run", run); swap(q.note, "gpu", gpu); swap(q, "events", events)
        ticket = dict(block="B", admission=budget.admission("B", 56*3600), audit=dict(verdict="accepted", target_commit=RELEASE), checks=b.check_host(RELEASE)); (b.STATE/"B_START.json").write_bytes(ev.encode(ticket))
        report = dict(scenario="one M1 failure" if second else "three infrastructure failures")
        if second:
            try: q.run()
            except ValueError as error: report["queue stopped at the end with"] = str(error)
            left = [p.relative_to(b.ROOT).as_posix() for p in (b.ROOT/"training").glob("*/checkpoint/model.safetensors")]
            report.update(published=len(rows), weights_kept=left, passed=len(rows) == 29 and left == [f"training/{m1_fails}/checkpoint/model.safetensors"] and "queue stopped at the end with" in report)
        else:
            result = q.run(); seen = Counter(k for k, _ in log["launches"]); time = budget.fit_timings(b.ROOT)
            wrong = [n for n, r in rows.items() for z in [archived(b.lookup({k: r[k] for k in ("model", "task", "draw", "arm", "lr", "epoch", "attempt")}), r["epoch"])] for old in [json.loads(z.read("row.json"))]
                     if r["val_correct"] != old["val_correct"] or r["greedy"] != old["greedy"] or r.get("sampled", old.get("sampled")) != old.get("sampled")]
            best = {}                                                                  # my own rate choice for L
            for r in rows.values():
                if r["arm"] == "L":
                    c = {lr: json.loads((b.C1/"rows"/c1_id(r["model"], "gsm8k", r["draw"], "L", lr)/"2/row.json").read_text())["val_correct"] for lr in (1e-6, 3e-6, 1e-5, *([3e-5] if r["model"] == "qwen_instruct" else []))}
                    c[5e-6] = r["val_correct"]; best[r["model"], r["draw"]] = (min(k for k in c if c[k] == max(c.values())), "sampled" in r)
            order = {n: [s for m, s in log["stages"] if m == n] for n, _ in log["stages"]}
            decisions = an.gsm(list(rows.values()))
            report.update(published=len(rows), launches=dict(seen), retries=result["retries"], failed=log["failed"], rows_that_differ=wrong, timings=len(time), failed_timings=sum(not t["success"] for t in time),
                          L_choice={f"{m} {d}": [lr, s] for (m, d), (lr, s) in best.items()}, stage_orders=sorted({" > ".join(v) for v in order.values()}), decisions=decisions["decisions"], weights_left=len(list((b.ROOT/"training").glob("*/checkpoint/*.safetensors"))))
            report["passed"] = (len(rows) == 30 and not wrong and report["weights_left"] == 0 and all((lr == 5e-6) == s for lr, s in best.values()) and dict(seen) == dict(train=13, generate=32, m1=30) and len(time) == 75
                                and report["failed_timings"] == 3 and all(("sampled" in r) == (r["epoch"] == 16 if r["arm"] == "R" else best[r["model"], r["draw"]][1]) for r in rows.values()))
            (out.parent/"rows_a14.json").write_text(json.dumps(list(rows.values())))
    out.write_text(json.dumps(report, indent=1)+"\n"); print(json.dumps(report, indent=1))
finally:
    for p in SCRATCH: shutil.rmtree(p, ignore_errors=True)
