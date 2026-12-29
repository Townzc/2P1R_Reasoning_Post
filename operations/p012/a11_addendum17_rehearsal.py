"""Offline, all inputs and all steps. Synthetic service replies and local Git refs exist only in scratch."""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
import shutil
import socket
import subprocess
from contextlib import ExitStack, closing, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj
from unittest.mock import patch

from operations.p012 import a11_addendum17 as p
from operations.p012.a11_addendum11_pilot_data import Stop
from operations.p012.a11_addendum17 import a, c, check, g, ledger, rel, t6, t8


def future(value):
    return Obj(result=lambda: value)


class Synthetic:
    """Only replace the SDK transport. The renderer, trainer loop, metering and scorer all run."""

    def __init__(self, n):
        self.req = g.template(n)
        self.updates = 0
        self.seeds = []
        self.stem = "tinker://offline-" + n
        self.model_path = self.stem + "/sampler_weights/final"

    def service(self, *, display_name):
        check(
            display_name in (self.req["run_id"], self.req["run_id"] + "_greedy"),
            "Unplanned call",
        )
        return self

    def create_lora_training_client(self, **kwargs):
        check(
            kwargs
            == {
                "base_model": a.M4,
                "rank": 32,
                "seed": 17,
                "train_mlp": True,
                "train_attn": True,
                "train_unembed": True,
            },
            "Adapter changed",
        )
        return future(self)

    def get_info(self):
        return Obj(
            model_dump=lambda mode: {
                "is_lora": True,
                "lora_rank": 32,
                "model_data": {"model_name": a.M4},
            }
        )

    def forward_backward(self, batch, loss_fn):
        import tinker

        check(len(batch) == 8 and loss_fn == "cross_entropy", "Batch changed")
        outputs = []
        for d in batch:
            length = d.model_input.length
            outputs.append(
                {
                    "logprobs": tinker.TensorData(
                        data=[-0.25] * length, dtype="float32", shape=[length]
                    )
                }
            )
        return future(Obj(metrics={}, loss_fn_outputs=outputs))

    def optim_step(self, params):
        lr = a.old.cosine_lr(
            self.req["learning_rate"],
            self.updates,
            self.req["dose"]["expected_updates"],
        )
        check(
            params.learning_rate == lr
            and (
                params.beta1,
                params.beta2,
                params.eps,
                params.weight_decay,
                params.grad_clip_norm,
            )
            == (0.9, 0.999, 1e-8, 0, 1.0),
            "Optimizer changed",
        )
        self.updates += 1
        return future(Obj(metrics={}))

    def save(self, key, name, ttl_seconds):
        check(
            name == "final"
            and ttl_seconds == 60 * 86400
            and self.updates == self.req["dose"]["expected_updates"],
            "Unexpected checkpoint",
        )
        path = self.stem + "/" + key + "/final"
        return future(Obj(path=path, model_dump=lambda mode: {"path": path}))

    def save_state(self, name, ttl_seconds):
        return self.save("weights", name, ttl_seconds)

    def save_weights_for_sampler(self, name, ttl_seconds):
        return self.save("sampler_weights", name, ttl_seconds)

    def create_sampling_client(self, model_path):
        check(model_path == self.model_path, "Wrong sampler")
        return future(self)

    def sample(self, prompt, *, num_samples, sampling_params):
        s = sampling_params
        check(
            num_samples == 1
            and prompt.length <= 4096
            and (s.temperature, s.max_tokens, s.top_k, s.top_p) == (0, 4096, -1, 1)
            and list(s.stop) == [248046],
            "Generation changed",
        )
        self.seeds.append(s.seed)
        seq = Obj(tokens=[15, 248046], stop_reason="stop", sequence_id=str(s.seed))
        return future(Obj(sequences=[seq], prompt_cache_hit_tokens=0))

    def close(self, status):
        return future(None)


def scratch_git(work):
    """An isolated repository without remotes. No synthetic verdict ever enters the project."""

    def git(*args):
        cmd = [
            str(x).replace(str(work) + "/", "") if str(x) != c.ORIGIN else "HEAD"
            for x in args
        ]
        check(
            cmd[0]
            in {
                "init",
                "cat-file",
                "commit",
                "merge-base",
                "diff-tree",
                "log",
                "rev-parse",
                "add",
            },
            "Local Git only",
        )
        env = {
            "PATH": os.environ["PATH"],
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        }
        return subprocess.check_output(
            [
                "git",
                "-c",
                "user.name=Offline",
                "-c",
                "user.email=offline@example.invalid",
                "-c",
                "core.hooksPath=/dev/null",
                *cmd,
            ],
            cwd=work,
            env=env,
            stdin=subprocess.DEVNULL,
        )

    git("init", "-q")
    git("commit", "-qm", "Offline fixture", "--allow-empty")
    return git


def simulate(work, first):
    import tinker

    git = scratch_git(work)
    revision = git("rev-parse", "HEAD").decode().strip()
    clock = dt.datetime(2026, 12, 27, 18, tzinfo=ledger.PST)
    book = work / "mockbook"
    book.mkdir()
    shutil.copyfile(
        ledger.ROOT / "tinker-prices-20261227.html",
        book / "tinker-prices-20261227.html",
    )
    with closing(t8.funds.read_db()) as src:
        rows = [
            row
            for row in src.execute("SELECT * FROM jobs")
            if not row[0].startswith("a11_17_")
        ]
    private = work / "private"
    private.mkdir()
    shutil.copyfile(g.HERE / "math_odd2500.jsonl", private / "math_odd2500.jsonl")
    with ExitStack() as stack:
        for mod, k, v in (
            (ledger, "ROOT", book),
            (ledger, "now", lambda: clock),
            (g, "OUT", work / "output"),
            (g, "HERE", private),
            (a, "RUNS", work / "runs"),
            (t6.reviewed.v2, "PRIVATE", work / "locks"),
            (c, "git", git),
            (c, "refresh", lambda: None),
            (c, "AUDIT", revision),
            (tinker, "ServiceClient", None),
        ):
            stack.enter_context(patch.object(mod, k, v))
        check(
            work in ledger.ROOT.parents
            and work in a.RUNS.parents
            and work in g.OUT.parents,
            "Scratch paths required",
        )
        with closing(ledger.connect()) as db:
            db.executemany("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)", rows)
            check(t6.account.totals(db) == (g.OPENING, 0), "Wrong opening snapshot")
            db.commit()
        with p.registered():
            try:
                g.review(revision)
            except Stop as exc:
                check("Awaiting" in str(exc), "Wrong rejection")
            else:
                raise AssertionError("Missing approval accepted")
            fixture = work / "audit/claude/20990101a" / g.VERDICT
            fixture.parent.mkdir(parents=True)
            fixture.write_bytes(
                rel.encode(
                    {
                        "test_only": True,
                        "verdict": "accepted",
                        "target_commit": revision,
                    }
                )
            )
            git("add", fixture)
            git("commit", "-qm", "Test-only local verdict")
            c.AUDIT = git("rev-parse", "HEAD").decode().strip()
            g.review(revision)
            try:
                p.predecessors(g.template(g.ORDER[2]), revision, first)
            except (FileNotFoundError, Stop):
                pass
            else:
                raise AssertionError("L could bypass R")
            done = []
            updates = answers = 0
            for n in g.ORDER:
                sim = Synthetic(n)
                with patch.object(tinker, "ServiceClient", sim.service):
                    row = p.act("run", revision, n, first)
                check(
                    row == p.act("replay", revision, n, first),
                    "Different offline replay",
                )
                git("add", "--", g.OUT / n)
                git("commit", "-qm", "Offline receipt")
                check(
                    row == p.act("public", revision, n, first),
                    "Different local receipt",
                )
                count = g.N[g.job(n)["task"]]
                check(
                    sim.updates == sim.req["dose"]["expected_updates"]
                    and sorted(sim.seeds) == list(range(17, 17 + count)),
                    "Missing operations",
                )
                updates += sim.updates
                answers += len(sim.seeds)
                done.append(n)
            result = p.act("analyze", revision, None, first)
            with closing(t8.funds.read_db()) as db:
                paid, held = t6.account.totals(db)
                check(
                    held == 0
                    and paid == g.OPENING + p.D(result["uncached_upper_usd"]) <= g.CAP,
                    "Wrong closing snapshot",
                )
            check(
                set(result["decisions"]) == set(p.analysis.predictions())
                and updates == 2304
                and answers == 7638,
                "Incomplete rehearsal",
            )
            return {
                "offline": True,
                "paid_calls": 0,
                "network_calls": 0,
                "updates": updates,
                "answers": answers,
                "held_after_usd": str(held),
                "replayed": done,
                "service": "synthetic",
                "receipt_store": "temporary offline Git",
                "analysis_replayed": True,
                "observations": "synthetic outputs discarded",
                "price_fixture_day": "20261227",
            }


def rehearse():
    os.umask(0o077)
    os.environ.pop("TINKER_API_KEY", None)
    os.environ.update(HF_HUB_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    logging.disable(logging.CRITICAL)
    blocked = []

    def offline(*args, **kwargs):
        blocked.append(1)
        raise AssertionError("Network access denied")

    with ExitStack() as stack:
        for mod, k in (
            (socket.socket, "connect"),
            (socket.socket, "connect_ex"),
            (socket, "create_connection"),
        ):
            stack.enter_context(patch.object(mod, k, offline))
        devnull = stack.enter_context(open(os.devnull, "w"))
        stack.enter_context(redirect_stdout(devnull))
        packet = p.packet()
        first = g.baseline()
        home = stack.enter_context(TemporaryDirectory(dir=g.HERE))
        report = simulate(Path(home).resolve().relative_to(Path.cwd()), first)
        check(not blocked, "Unexpected socket attempt")
        return dict(report, registration_sha256=c.digest(packet["BINDINGS.json"]))


if __name__ == "__main__":
    print(json.dumps(rehearse(), sort_keys=True, indent=2))
