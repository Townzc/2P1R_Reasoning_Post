"""Nonpaying full-pair simulation with the real offline renderer, score function and resampling."""

from __future__ import annotations

import tempfile
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

from . import analysis, inputs, phase, quality, worker
from . import core as c
from . import gate as g


def proof():
    target = "a" * 40
    verdict = c.enc({"target_commit": target, "verdict": "accepted", "packet": g.PACKET.name})
    ticket = {
        "family": c.FAMILY,
        "environment": g.ENV,
        "input_sha256": c.BOUND,
        "target": target,
        "code_sha256": {},
        "approval": {
            "revision": "1" * 40,
            "path": "audit/claude/test/" + g.VERDICT,
            "sha256": c.sha(verdict),
            "raw": verdict.decode(),
        },
    }
    costs = {"C1": (457, 160200), "note1": (315, 28080), "B": (72, 8280), "S1": (24, 5400), "S2": (0, 0)}
    prior = {
        "cap_hours": 62,
        "by_block": {k: {"timings": n, "seconds": str(t)} for k, (n, t) in costs.items()},
        "used_seconds": str(sum(t for n, t in costs.values())),
    }
    return {
        "ticket": ticket,
        "prior": prior,
        "base": str(g.BASE),
        "scratch": str(g.SCRATCH),
        "decision": g.decision(prior, "2027-01-02T18:00:00+00:00"),
    }


class Engine:
    def __init__(self, arm):
        self.arm = arm
        self.count = 0

    def generate(self, reqs, sampling_params, use_tqdm):
        answers = []
        for req, param in zip(reqs, sampling_params, strict=True):
            c.need(param == phase.sample_kwargs(self.count), "Seed or decoding changed")
            seq = Obj(
                token_ids=[15 if self.arm == "R" else 16, c.EOS], finish_reason="stop", stop_reason=c.EOS
            )
            answers.append(Obj(finished=True, prompt_token_ids=req["prompt_token_ids"], outputs=[seq]))
            self.count += 1
        return answers


def synthetic(root, arm, stage, fd):
    x = c.read(root.parent / "private" / "local4_private.json")
    work = root / arm
    if stage == "train":
        trace = []
        for i, lr in enumerate(x["rates"][arm]):
            b = x["batches"][i]
            n = sum(len(x["training"][j][0]) - x["training"][j][1] for j in b)
            trace.append(
                {
                    "step": i + 1,
                    "lr": lr,
                    "order_sha256": c.sha(c.enc(b)),
                    "targets": n,
                    "loss": 1.0 / (1 + i / 512),
                    "grad_norm": 0.4,
                }
            )
        (work / "train.jsonl").write_bytes(b"".join(map(c.enc, trace)))
        states = []
        for k in range(64, c.STEPS[arm] + 1, 64):
            token = c.enc([arm, k])
            (work / f"state-{k}.pt").write_bytes(token)
            states.append({"step": k, "bytes": len(token), "sha256": c.sha(token)})
        terms = {k: [(1.0, 1.0)] * v for k, v in quality.PROJECTIONS.items()}
        c.write(work / "MERGE.json", quality.record(arm, terms, (80401, 31000.0), (80401, 31042.0)))
        keys = set(c.read(g.PACKET / "BASE.json")) | {"local-output-head.safetensors"}
        result = {
            "arm": arm,
            "phase": stage,
            "counts": c.ADAPTER,
            "fused_delta": True,
            "states": states,
            "trace_sha256": c.digest(work / "train.jsonl"),
            "merge_sha256": c.digest(work / "MERGE.json"),
            "merged": {k: c.sha(k.encode()) for k in keys},
        }
    else:
        result = phase.generate(work, arm, x["prompts"], Engine(arm), dict)
    c.write(work / f"{stage}.json", dict(result, environment=g.ENV[stage]))


def exercise(x, data):
    start = proof()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "private").mkdir()
        c.write(tmp / "private" / "local4_private.json", x)
        root = tmp / c.FAMILY
        events = worker.run(root, start, -1, child=synthetic)
        c.write(root / "DONE.json", {"accounting": worker.accounting(start, events, True), "uptime": {}})
        files = analysis.replay(root, start["ticket"], x, data)
        c.need(files == analysis.replay(root, start["ticket"], x, data), "Nondeterministic scoring")
        dest = tmp / "public"
        for name, raw in files.items():
            (dest / name).parent.mkdir(parents=True, exist_ok=True)
            (dest / name).write_bytes(raw)
        comparison = analysis.public_replay(dest)
        c.need(comparison["pooled"] is False, "Pooling prohibited")
        for failed in g.PHASES:
            interrupted = tmp / ("failure_" + "_".join(failed))

            def stop(path, a, s, fd, failed=failed):
                if (a, s) == failed:
                    raise ConnectionError

            try:
                worker.run(interrupted, start, -1, child=stop, verify=lambda *args: None)
            except ConnectionError:
                audit = worker.accounting(start, worker.timings(interrupted), False)
                c.need(
                    audit["failed_processes"] == 1
                    and len(audit["timings"]) == g.PHASES.index(failed) + 1
                    and not (interrupted / "DONE.json").exists()
                    and (interrupted / "active.json").exists(),
                    "Failure not counted and retained",
                )
                try:
                    worker.run(interrupted, start, -1, child=stop, verify=lambda *args: None)
                except FileExistsError:
                    pass
                else:
                    raise AssertionError("Duplicate launch accepted")
            else:
                raise AssertionError("Failure ignored")
    return {
        "offline": True,
        "network_calls": 0,
        "paid_calls": 0,
        "accelerator_processes": 0,
        "inputs_sha256": c.BOUND,
        "renderer": "original",
        "scorer": "original",
        "optimizer": "simulated",
        "outputs": "synthetic",
        "answers": 2 * c.N,
        "updates": sum(c.STEPS.values()),
        "order": g.PHASES,
        "replayed_twice": True,
        "private_replay": True,
        "public_replay": True,
        "costed_failure_scenarios": 4,
        "duplicate_refusals": 4,
    }


def main():
    with patch("socket.socket.connect", inputs.blocked):
        x, data = inputs.render()
        return exercise(x, data)


if __name__ == "__main__":
    print(c.enc(main()).decode(), end="")
