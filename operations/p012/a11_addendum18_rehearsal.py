"""Offline rehearsal with the registered private data, real renderer and scorer, and a disposable ledger."""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
import socket
import sqlite3
from contextlib import ExitStack, closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from types import SimpleNamespace as Obj
from unittest.mock import patch

from operations.p012 import a11_addendum17_rehearsal as old
from operations.p012 import a11_addendum17_v2_runtime as runtime
from operations.p012 import a11_addendum18 as runner
from operations.p012 import a11_addendum18_analysis as analysis
from operations.p012 import a11_addendum18_ledger as book
from operations.p012 import a11_addendum18_plan as p
from operations.p012 import a11_addendum18_transport as sdk

check = p.check


def done(value):
    return Obj(result=lambda **kw: value)


class MockSDK:
    def __init__(self, n, clock):
        self.n = n
        self.clock = clock
        self.sessions = {}
        self.states = {}
        self.served = []
        self.retired = 0

    def service(self, display_name):
        number = len(self.sessions)
        check(display_name == self.n + "_a" + str(number), "Unexpected session")
        client = Client(self, number)
        self.sessions[client.sid] = client
        return client

    def get_session(self, sid):
        return done(Obj(training_run_ids=[self.sessions[sid].model]))

    def get_training_run(self, model):
        return done(
            Obj(
                training_run_id=model,
                base_model=p.a.M4,
                is_lora=True,
                lora_rank=32,
                last_request_time=self.clock - dt.timedelta(hours=1),
                corrupted=False,
            )
        )

    def get_weights_info_by_tinker_path(self, uri):
        from tinker.types.optimizer import AdamOptimizerConfig

        check(uri in self.states, "Unknown private checkpoint")
        return done(
            Obj(
                base_model=p.a.M4,
                is_lora=True,
                lora_rank=32,
                train_mlp=True,
                train_attn=True,
                train_unembed=True,
                optimizer_config=AdamOptimizerConfig() if "/weights/" in uri else None,
            )
        )

    def list_checkpoints(self, model):
        cps = [
            Obj(
                tinker_path=uri,
                checkpoint_type="training" if "/weights/" in uri else "sampler",
                size_bytes=300,
                public=False,
            )
            for uri in self.states
            if uri.startswith("tinker://" + model + "/")
        ]
        return done(Obj(checkpoints=cps))

    def delete_checkpoint_from_tinker_path(self, uri):
        check(
            "/weights/step_" in uri
            and uri in self.states
            and sum("/weights/" in v for v in self.states) == 3,
            "Unexpected state deletion",
        )
        del self.states[uri]
        self.retired += 1
        return done(None)

    def export(self, rest, sid):
        from perfetto.protos.perfetto.trace.perfetto_trace_pb2 import Trace

        check(rest is self, "Different evidence source")
        trace = Trace()
        for i, (name, fields) in enumerate(self.sessions[sid].events):
            for mode in (1, 2):
                packet = trace.packet.add()
                packet.timestamp = i * 100 + mode
                event = packet.track_event
                event.type = mode
                event.track_uuid = 1
                if mode == 2:
                    continue
                event.name = name
                for k, v in fields.items():
                    field = event.debug_annotations.add()
                    field.name = k
                    if isinstance(v, str):
                        field.string_value = v
                    else:
                        field.uint_value = v
        return trace.SerializeToString()


class Client(old.Synthetic):
    def __init__(self, api, attempt):
        super().__init__(p.old.ORDER[p.ORDER.index(api.n)])
        self.req = p.request(api.n)
        self.api = api
        self.sid = "offline" + str(attempt)
        self.attempt = attempt
        self.events = []
        self.mutex = Lock()
        self.model = self.sid + ":train:0"
        self.holder = Obj(get_session_id=lambda: self.sid)

    def emit(self, label, **attrs):
        with self.mutex:
            fields = dict(
                request_id="fake" + str(len(self.events)),
                model_id=self.model,
                base_model=p.a.M4,
                **attrs,
            )
            self.events.append((label, fields))
            if label == "FwdBwdRequest" and self.updates == 33 and self.attempt == 0:
                self.events.append((label + " [IN-FLIGHT]", fields.copy()))

    def create_lora_training_client(self, **kw):
        self.emit("CreateModelRequest")
        return super().create_lora_training_client(**kw)

    def create_training_client_from_state_with_optimizer(self, path):
        self.updates = self.api.states[path]
        check(self.updates in (832, 64), "Wrong restore offset")
        self.emit("LoadWeightsRequest")
        return done(self)

    def get_info(self):
        return Obj(
            model_dump=lambda mode: dict(
                model_id=self.model,
                is_lora=True,
                lora_rank=32,
                model_data=dict(model_name=p.a.M4),
                optimizer_config=dict(type="adamw"),
            )
        )

    def forward_backward(self, batch, loss_fn):
        self.emit("FwdBwdRequest", token_count=sum(d.model_input.length for d in batch))
        if self.req["cell"] == "R" and self.attempt == 0 and self.updates == 862:
            raise ConnectionError("offline connection lost")
        return super().forward_backward(batch, loss_fn)

    def save(self, key, name, ttl_seconds):
        check(
            self.updates % 64 == 0
            and ttl_seconds == (60 if name == "final" else 7) * 86400,
            "Wrong save",
        )
        uri = f"tinker://{self.model}/{key}/{name}"
        check(uri not in self.api.states, "Duplicate save")
        self.api.states[uri] = self.updates
        self.emit(
            "SaveWeightsRequest" if key == "weights" else "SaveWeightsForSamplerRequest"
        )
        if self.req["cell"] == "L" and self.attempt == 0 and self.updates == 64:
            raise TimeoutError("offline lost save receipt")
        return done(Obj(path=uri))

    def optim_step(self, params):
        self.emit("OptimStepRequest")
        return super().optim_step(params)

    def create_sampling_client(self, model_path):
        check(
            self.api.states[model_path] == self.req["dose"]["expected_updates"]
            and model_path.endswith("/sampler_weights/final"),
            "Wrong final sampler",
        )
        return done(self)

    def sample(self, prompt, *, num_samples, sampling_params):
        self.emit("sample one", prompt_length=prompt.length, max_tokens=4096)
        if (
            self.req["cell"] == "R"
            and self.attempt == 1
            and sampling_params.seed == 154
        ):
            raise ConnectionError("offline lost sample")
        self.api.served.append(sampling_params.seed)
        return super().sample(
            prompt, num_samples=num_samples, sampling_params=sampling_params
        )

    def close(self, status):
        return done(None)


def simulate(work, db, prev):
    import tinker

    fixed = dt.datetime(2026, 12, 29, 7, 30, tzinfo=p.ledger.PST)
    quote = json.loads(p.t8.funds.job(db, p.old.MATH)[6])
    evidence = work / "out"
    scratch = work / "scratch"
    proof = dict(revision="b" * 40, audit_file="offline", sha256="e" * 64)
    rev = "f" * 40
    header = {}
    stats = []
    recoveries = 0
    credit_left = p.D("2.30")
    with patch.object(p, "OUT", evidence), patch.object(p, "HERE", scratch):
        book.schema(db, work / "run.sqlite")
        for n in p.ORDER:
            layout = p.layout(n)
            data = sdk.Data(layout)
            api = MockSDK(n, fixed)
            gate = p.gate(layout.req, rev, proof)
            prior = header.get(p.ORDER[0])
            for number in range(5):
                credit = dict(
                    source="portal",
                    run_id=n,
                    release=rev,
                    attempt=number,
                    as_of=fixed.isoformat(),
                    balance_usd=str(credit_left),
                )
                runner.admit(
                    db,
                    layout.req,
                    gate,
                    prev,
                    prior,
                    credit,
                    "recover" if number else "run",
                    fixed,
                    quote,
                )
                j = book.Journal(db, layout, gate)
                if number:
                    check(
                        p.D(credit["balance_usd"])
                        < j.cover
                        + (
                            p.D(p.request(p.ORDER[1])["reserve_usd"])
                            if n == p.ORDER[0]
                            else p.D(0)
                        )
                        or n == p.ORDER[1],
                        "Not a challenging R balance",
                    )
                    recoveries += 1
                j.enable(credit, fixed)
                with (
                    patch.object(tinker, "ServiceClient", api.service),
                    patch.object(tinker, "RestClient", lambda api=api: api),
                    patch.object(p.t8.windows, "export", api.export),
                ):
                    try:
                        runtime.execute(j, sdk.Transport(layout, data))
                    except (ConnectionError, TimeoutError):
                        credit_left = p.D("2.30") - (j.paid - p.START) - j.state.cost()
                        continue
                break
            expected = 2 if n == p.ORDER[0] else 1
            check(
                j.state.complete
                and number == expected
                and len(api.states) == 3
                and sorted(api.served) == list(range(17, 17 + p.N)),
                "Incomplete interruption exercise",
            )
            runner.trace_replay(db, layout)
            j = book.Journal(db, layout, gate)
            files, res = runtime.release(j, data, fixed.isoformat())
            j.seal(res)
            p.t8.old.safe(evidence / n, files)
            again = runner.finish(db, layout, gate, data)
            check(again == (files, res), "Private reconstruction differs")
            header[n] = res
            credit_left = p.D("2.30") - (j.paid - p.START) - j.state.cost()
            rec = j.state.report()
            if n == p.ORDER[0]:
                check(
                    rec["comparisons"][0]["count"] == 30
                    and rec["comparisons"][0]["mae"] == 0
                    and rec["attempts"][1]["missing_seeds"] == [154]
                    and rec["attempts"][2]["submitted_samples"] == p.N - 143,
                    "Incorrect partial wave or repeated steps",
                )
            stats.append(
                dict(
                    run_id=n,
                    train_steps=j.state.step,
                    answers=len(j.state.answers),
                    recoveries=number,
                    retired_states=api.retired,
                    markers=sum(x["markers"] for x in rec["trace_checks"]),
                    verified_overlap=sum(x["count"] for x in rec["comparisons"]),
                    upper_usd=rec["costs_usd"],
                )
            )
        z = analysis.compare(evidence, header)
        check(
            z == analysis.compare(evidence, header) and analysis.document(z),
            "Analysis differs",
        )
        paid, held = p.t6.account.totals(db)
        check(
            held == 0 and str(paid) == z["cumulative_including_math_usd"],
            "Simulation accounting",
        )
        return dict(
            offline=True,
            paid_calls=0,
            network_calls=0,
            analysis_replayed=True,
            replayed=list(header),
            held_after_usd=str(held),
            simulated_cumulative_usd=str(paid),
            updates=sum(x["train_steps"] for x in stats),
            answers=sum(x["answers"] for x in stats),
            falling_balance_recoveries=recoveries,
            scenarios=stats,
            faults=[
                "R after 862 updates, next forward missing",
                "R interrupted wave, seed 154 missing",
                "L step 64 save receipt lost",
            ],
        )


def rehearse():
    os.umask(0o077)
    os.environ.pop("TINKER_API_KEY", None)
    os.environ.update(HF_HUB_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    logging.disable(logging.CRITICAL)
    blocked = []

    def offline(*a, **kw):
        blocked.append(1)
        raise AssertionError("Unexpected network request")

    with ExitStack() as stack:
        for obj, key in (
            (socket.socket, "connect"),
            (socket.socket, "connect_ex"),
            (socket, "create_connection"),
        ):
            stack.enter_context(patch.object(obj, key, offline))
        prev = p.verify_previous()
        temp = stack.enter_context(TemporaryDirectory(dir=p.HERE))
        db = stack.enter_context(closing(sqlite3.connect(":memory:")))
        with closing(p.t8.funds.read_db()) as src:
            src.backup(db)
        # Restore the pre-Addendum-18 snapshot in memory only for later repeatable replays.
        check(
            db.execute("PRAGMA database_list").fetchall() == [(0, "main", "")],
            "No live ledger writes",
        )
        db.execute("DROP TABLE IF EXISTS a18")
        db.execute("DELETE FROM jobs WHERE id IN (?,?)", p.ORDER)
        db.commit()
        result = simulate(Path(temp), db, prev)
        check(not blocked, "Network was attempted")
        return dict(
            result, registration_sha256=p.c.digest(runner.packet()["BINDINGS.json"])
        )


if __name__ == "__main__":
    print(json.dumps(rehearse(), indent=2, sort_keys=True))
