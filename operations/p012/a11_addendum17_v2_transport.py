"""The T4 model interface with checkpointed Adam state and one request per test question."""

from __future__ import annotations

import importlib
import re

from operations.p012 import a11_addendum17_v2_plan as p
from operations.p012.a11_addendum17_v2_state import train_name, train_path

check = p.check


class Data:
    """Validate both files and all renderer widths before any paid request."""

    def __init__(self, layout):
        req = layout.req
        check(req == p.request(req["run_id"]), "Unbound data")
        p.a.verify_sources()
        bound = p.g.binding(p.g.template(req["run_id"]))
        old = p.a.old
        tokenizer, renderer = old.load_renderer(
            dict(model=p.a.M4, asset=bound["asset"], learning_rate=p.a.ORIGINAL[p.a.M4])
        )
        self.tokenizer = tokenizer
        order = [old.epoch_order(512, 17, e) for e in range(16)]
        check(p.c.digest(p.rel.encode(order)) == p.ORDER_SHA, "Torch shuffle changed")
        train = old.read_rows(bound["dataset"])
        self.rows = old.read_rows(bound["evaluations"]["greedy"])
        check(
            len(train) == 512
            and len(self.rows) == p.N
            and list(renderer.get_stop_sequences()) == [p.STOP],
            "Wrong layout or terminator",
        )
        self.datums = []
        widths = []
        for row in train:
            d, detail = old.rendered_datum(row, tokenizer, renderer)
            self.datums.append(d)
            widths.append(
                [d.model_input.length, detail["prompt_tokens"], detail["target_tokens"]]
            )
        self.prompts = []
        for row in self.rows:
            messages = old.generation_messages(row)
            prompt = renderer.build_generation_prompt(messages)
            ids = tokenizer.apply_chat_template(
                messages,
                add_generation_prompt=True,
                enable_thinking=False,
                return_dict=False,
            )
            check(
                prompt.to_ints() == ids and len(ids) <= 4096, "Prompt or context drift"
            )
            self.prompts.append(prompt)
        measured = [x.length for x in self.prompts]
        check(
            measured == layout.prompts
            and p.c.digest(p.rel.encode(dict(training=widths, prompts=measured)))
            == p.WIDTH_SHA,
            "Different training inputs or test panel",
        )

    def score(self, i, ids):
        text = self.tokenizer.decode(ids, skip_special_tokens=False)
        label = p.a.scoring.label_response(text, self.rows[i]["gold"], "omi2", "gsm8k")
        check(
            type(label["correct"]) is bool and not label["needs_judge"],
            "Unexpected judge or score",
        )
        return label


def info_ok(result):
    check(
        result["model_data"]["model_name"] == p.a.M4
        and result["is_lora"] is True
        and result["lora_rank"] == 32
        and (result.get("optimizer_config") or {}).get("type") == "adamw",
        "Wrong model, rank or optimizer",
    )


def weights_ok(info, optimizer):
    check(
        info.base_model == p.a.M4
        and info.is_lora
        and info.lora_rank == 32
        and info.train_attn
        and info.train_mlp
        and info.train_unembed,
        "Wrong adapter",
    )
    if optimizer:
        check(
            type(info.optimizer_config).__name__ == "AdamOptimizerConfig",
            "Missing Adam optimizer state",
        )


def verify_training_events(events, t, layout, intent):
    """Retain all ordinary request identity, timing, count, order and batch-width checks."""
    model = t["model"]
    if model is None:
        check(not events, "Training events in a sampling-only session")
        return
    ids = [row[3]["request_id"] for row in events]
    check(
        events
        and all(ids)
        and len(set(ids)) == len(ids)
        and all(
            e[3]["model_id"] == model and e[3]["base_model"] == p.a.M4 for e in events
        ),
        "Training request identity mismatch",
    )
    first = "LoadWeightsRequest" if t["source"] else "CreateModelRequest"
    expected = [first]
    widths = []
    for step in t["sent"]:
        expected.extend(["FwdBwdRequest", "OptimStepRequest"])
        widths.append(layout.batches[step - 1][1])
        if step in t["saves"]:
            expected.append("SaveWeightsRequest")
    if t["sampler"]:
        expected.append("SaveWeightsForSamplerRequest")
    names = [e[2] for e in events]
    allowed = [expected]
    if len(t["sent"]) > len(t["received"]):
        allowed.extend([expected[:-1], expected[:-2]])
    if intent:
        allowed.append(
            expected
            + [
                "SaveWeightsForSamplerRequest"
                if "/sampler_weights/" in intent
                else "SaveWeightsRequest"
            ]
        )
    check(names in allowed, "Inconsistent training, optimizer or checkpoint trace")
    boundary = events[0][0]
    i = 0
    for begin, end, kind, attrs in events[1:]:
        if kind == "FwdBwdRequest":
            check(
                begin >= boundary and attrs["token_count"] == widths[i],
                "Batch width or order changed",
            )
            boundary = end
            i += 1
        elif kind == "OptimStepRequest":
            boundary = max(boundary, end)
        else:
            check(begin >= boundary, "Early save")
            boundary = end
    check(len(t["received"]) <= i <= len(t["sent"]), "Missing forwards")


def verify_interruption(raw, s):
    t = s.active
    ev, markers = p.clean_trace(p.t8.windows.early_events(raw))
    sampling = [e for e in ev if e[2].startswith("sample ")]
    train = [e for e in ev if not e[2].startswith("sample ")]
    verify_training_events(train, t, s.layout, s.intent)
    if t["calls"]:
        evidence = p.t8.rec.check_sampling(sampling, t["calls"], t["replies"])
    else:
        check(not sampling, "Unjournaled sampling")
        evidence = None
    return dict(
        attempt=len(s.tries) - 1,
        trace_sha256=p.c.digest(raw),
        markers=markers,
        training_spans=len(train),
        sampling=evidence,
    )


class Transport:
    """One SDK session per connection. Access only checkpoints created by this run."""

    def __init__(self, layout, data):
        self.sdk = importlib.import_module("tinker")
        self.layout = layout
        self.data = data
        self.rest = self.sdk.RestClient()
        self.service = self.client = self.sampler = None

    def connect(self, s):
        key = s.layout.req["run_id"]
        self.service = self.sdk.ServiceClient(display_name=f"{key}_a{len(s.tries)}")
        sid = self.service.holder.get_session_id()
        if s.sampler:
            self._metadata(s.sampler, False)
            self.start_sampling(s.sampler)
            return sid, None, False
        step, path = s.last
        if step:
            self._metadata(path, True)
            self.client = self.service.create_training_client_from_state_with_optimizer(
                path
            ).result()
        else:
            self.client = self.service.create_lora_training_client(
                base_model=p.a.M4,
                rank=32,
                seed=17,
                train_mlp=True,
                train_attn=True,
                train_unembed=True,
            ).result()
        info = self.client.get_info().model_dump(mode="json")
        info_ok(info)
        check(info["model_id"].rsplit(":", 2)[0] == sid, "Model session mismatch")
        return sid, info["model_id"], bool(step)

    def _metadata(self, uri, optimizer):
        info = self.rest.get_weights_info_by_tinker_path(uri).result(timeout=60)
        weights_ok(info, optimizer)

    def interrupted(self, j):
        """Read-only provider evidence before any retry. Recover a save with a lost receipt."""
        s = j.state
        t = s.active
        sid = t["session"]
        model = t["model"]
        if model:
            session = self.rest.get_session(sid).result(timeout=60)
            run = self.rest.get_training_run(model).result(timeout=60)
            check(
                model in session.training_run_ids
                and run.training_run_id == model
                and not run.corrupted
                and run.base_model == p.a.M4
                and run.is_lora
                and run.lora_rank == 32,
                "Wrong or corrupted session",
            )
            p.t8.rec.quiet(
                int(run.last_request_time.timestamp() * 1e9),
                int(p.ledger.now().timestamp() * 1e9),
            )
            if s.intent:
                cps = self.rest.list_checkpoints(model).result(timeout=60).checkpoints
                hit = [x for x in cps if x.tinker_path == s.intent]
                if hit:
                    check(
                        len(hit) == 1
                        and hit[0].size_bytes > 0
                        and not hit[0].public
                        and hit[0].checkpoint_type
                        == ("training" if s.save_due else "sampler"),
                        "Invalid checkpoint after lost receipt",
                    )
                    self._metadata(s.intent, s.save_due)
                    j.append("saved", step=s.step, uri=s.intent, optimizer=s.save_due)
        raw = p.t8.windows.export(self.rest, sid)
        proof = verify_interruption(raw, s)
        dest = p.HERE / "traces" / j.name / (proof["trace_sha256"] + ".bin")
        check(
            not any(x.is_symlink() for x in (dest, *dest.parents)),
            "Linked private trace",
        )
        dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if dest.exists():
            check(dest.read_bytes() == raw, "Interrupt trace collision")
        else:
            with dest.open("xb") as f:
                f.write(raw)
        return proof

    def update(self, step):
        from tinker_cookbook.supervised.common import compute_mean_nll

        indices, width, target = self.layout.batches[step - 1]
        original = [self.data.datums[i] for i in indices]
        batch, n = p.a.old.normalize_batch(original)
        check(
            n == target and sum(d.model_input.length for d in batch) == width,
            "Training batch changed",
        )
        fw = self.client.forward_backward(batch, loss_fn="cross_entropy")
        opt = self.client.optim_step(
            self.sdk.AdamParams(
                learning_rate=self.layout.lr(step),
                beta1=0.9,
                beta2=0.999,
                eps=1e-8,
                weight_decay=0,
                grad_clip_norm=1.0,
            )
        )
        result = fw.result()
        opt.result()
        check(len(result.loss_fn_outputs) == 8, "Incomplete training output")
        return float(
            compute_mean_nll(
                [x["logprobs"] for x in result.loss_fn_outputs],
                [d.loss_fn_inputs["weights"] for d in batch],
            )
        )

    def save(self, step, training):
        if training:
            name = train_name(step, self.layout.total)
            path = (
                self.client.save_state(
                    name, ttl_seconds=(60 if name == "final" else 7) * 86400
                )
                .result()
                .path
            )
        else:
            path = (
                self.client.save_weights_for_sampler("final", ttl_seconds=60 * 86400)
                .result()
                .path
            )
        self._metadata(path, training)
        return path

    def prune(self, uri, s):
        """Idempotent, scoped to an obsolete 64-step state from this exact journal."""
        check(
            len(s.kept) == 3
            and (s.kept[0][1] == uri)
            and all(x[0] > s.kept[0][0] for x in s.kept[1:])
            and s.kept[0] in s.saves
            and s.kept[0][0] < self.layout.total,
            "Unexpected retirement",
        )
        candidates = [t["model"] for t in s.tries if s.kept[0][0] in t["saves"]]
        check(
            len(candidates) == 1
            and uri == train_path(candidates[0], s.kept[0][0], s.layout.total)
            and re.fullmatch(r"tinker://[^/]+/weights/step_[0-9]{4}", uri),
            "Refuse any unrelated state",
        )
        self._metadata(s.kept[-1][1], True)
        self._metadata(s.kept[-2][1], True)

        def listing():
            return (
                self.rest.list_checkpoints(candidates[0]).result(timeout=60).checkpoints
            )

        matches = [x for x in listing() if x.tinker_path == uri]
        if matches:
            check(
                len(matches) == 1
                and matches[0].checkpoint_type == "training"
                and not matches[0].public
                and matches[0].size_bytes > 0,
                "Unverified old state",
            )
            self.rest.delete_checkpoint_from_tinker_path(uri).result(timeout=60)
        check(all(x.tinker_path != uri for x in listing()), "Retirement not confirmed")

    def start_sampling(self, path):
        if self.sampler is None:
            self.sampler = self.service.create_sampling_client(model_path=path).result()

    def sample(self, i):
        prompt = self.data.prompts[i]
        response = self.sampler.sample(
            prompt,
            num_samples=1,
            sampling_params=self.sdk.SamplingParams(
                max_tokens=p.MAX_TOKENS,
                temperature=0.0,
                top_p=1.0,
                top_k=-1,
                seed=17 + i,
                stop=[p.STOP],
            ),
        ).result()
        (seq,) = response.sequences
        return dict(
            index=i, seed=17 + i, tokens=list(seq.tokens), reason=str(seq.stop_reason)
        )

    def close(self, ok):
        if self.service is not None:
            self.service.close(status="success" if ok else "errored").result(timeout=45)
