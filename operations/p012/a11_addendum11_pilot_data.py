"""CPU-only T3 bindings, token checks and price arithmetic. No Tinker client is created."""
from __future__ import annotations

from decimal import Decimal
from hashlib import sha256
import importlib.metadata as metadata
import json
from pathlib import Path
from random import Random

from experiments.p012 import a11_addendum9_t12 as source
from experiments.p012 import tinker_lora as old
from experiments.p012.evaluation import last_boxed, prompt_text, score_answer, sha256_file

PROTOCOL = "27effac9ae6d74ac5d65e482621fa743a0519352"
BASE = source.PRIVATE/"a11/addendum11"
WORK = BASE/"pilot"
TEACHER = "Qwen/Qwen3.5-9B"
STUDENT = "thinkingmachines/Inkling-2-Mini-Base"
TSTOP, SSTOP = 248046, 200006
STEPS, BATCH, LIMIT, CONTEXT, LR = 8, 8, 16384, 8192, 0.0004725
PRICING = "https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/"
PRICES = {"teacher":dict(prefill=0.30, sample=0.807), "student":dict(prefill=0.15, sample=0.50, train=0.75)}
VERSIONS = {"tinker":"0.43.0", "tinker-cookbook":"0.9.0", "tml-renderers":"0.5.3",
            "transformers":"5.27.1", "torch":"2.16.0", "math-verify":"0.9.0", "sympy":"1.14.0"}
ASSETS = source.ASSETS/"Qwen__Qwen3.5-9B"
TOKENIZER_SHA = "5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42"
CHAT_SHA = "a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715"
ORDER = source.PRIVATE/"a11/addendum9/t0/sources.jsonl"
ORDER_SHA = "22d7607c4e0a49328647e763ecd6519a6eb6fa0557c815d745a2c7167c4c4426"


class Stop(Exception):
    """Only explicitly safe messages may be printed by the entry point."""


def check(ok, why):
    if not ok:
        raise Stop(why)


def encode(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",",":"))+"\n").encode()


def fingerprint(obj):
    return sha256(encode(obj)).hexdigest()


def cost(model, prefill=0, sample=0, train=0):
    amounts = dict(prefill=prefill, sample=sample, train=train)
    check(all(type(n) is int and n >= 0 for n in amounts.values()), "Unexpected token count")
    return sum((Decimal(str(PRICES[model][k])) * v for k,v in amounts.items() if v), Decimal(0))/1_000_000


def inputs():
    lines = source.jsonl(source.checked(ORDER, ORDER_SHA))
    long, short = [source.jsonl(source.checked(*source.FROZEN[k])) for k in ("long","concise")]
    check(len(lines) == 6123 and len(long) == len(short) == 512, "T0 inventory changed")
    joined = []
    for row, brief in zip(long[:64], short[:64], strict=True):
        index = row["provenance"]["question_number"]
        orig = lines[index-1]
        check(all(orig[k] == row[k] == brief[k] for k in ("parent_id","problem","raw_problem","gold")) and
              orig["problem"] == prompt_text(orig["raw_problem"], "omi2"), "T0 parent or prompt mismatch")
        joined.append(dict(index=index, uid=orig["parent_id"], problem=orig["problem"], gold=orig["gold"],
                           concise=brief["solution"], long=row["solution"]))
    indices = [x["index"] for x in joined]
    check(indices == sorted(set(indices)), "Duplicate or unordered T0 parents")
    tests = source.jsonl(source.checked(*source.MATH[5000]))
    primary = [r for r in tests if r["math500_id"] is not None]
    rest = [r for r in tests if r["math500_id"] is None]
    check((len(primary),len(rest)) == (500,4500), "MATH-500 split changed")
    chosen = primary + Random(20261225).sample(rest, 500)
    check(len({r["id"] for r in chosen}) == 1000, "Duplicate test question")
    # No test labels are retained or used to judge pilot outputs.
    return joined, [dict(uid=r["id"], problem=prompt_text(r["problem"],"omi2"), seed=20261225+i)
                    for i,r in enumerate(chosen)]


class Format:
    def __init__(self):
        from tml_renderers import renderers
        from tinker_cookbook.hyperparam_utils import get_lr
        from transformers import AutoTokenizer
        check(all(metadata.version(k) == pin for k,pin in VERSIONS.items()), "T3 environment changed")
        check(get_lr(STUDENT) == LR, "Cookbook learning rate changed")
        source.checked(ASSETS/"tokenizer.json", TOKENIZER_SHA)
        source.checked(ASSETS/"chat_template.jinja", CHAT_SHA)
        self.hf = AutoTokenizer.from_pretrained(str(ASSETS), local_files_only=True)
        self.teacher = renderers.Qwen35(enable_thinking=True)
        self.student = renderers.Inkling2()
        check(self.teacher.stop() == [TSTOP] and self.student.stop() == [SSTOP], "Unexpected stop IDs")

    def prompt(self, problem, teacher=False):
        from tml_renderers import tinker as tt
        from tinker_cookbook.third_party.tml_renderers_compat import tinker_messages_to_message_list
        renderer = self.teacher if teacher else self.student
        msg = [dict(role="user",content=problem)]
        spans, _ = renderer.render_for_completion(tinker_messages_to_message_list(msg))
        ids = tt.token_spans_to_tinker_model_input(spans).to_ints()
        if teacher:
            expected = self.hf.apply_chat_template(msg, add_generation_prompt=True, enable_thinking=True,
                                                   return_dict=False)
            check(ids == expected and ids[-2:] == [248068,198], "Qwen35 thinking prefix mismatch")
        check(len(ids)+LIMIT <= 65536, "Prompt too long")
        return ids

    def training(self, problem, body, thinking=None):
        from tml_renderers import tinker as tt
        from tinker_cookbook.third_party.tml_renderers_compat import tinker_messages_to_sft_message_list
        from tinker_cookbook.messages import TrainOnWhat
        content = body if thinking is None else [dict(type="thinking",thinking=thinking),dict(type="text",text=body)]
        history = [dict(role="user", content=problem), dict(role="assistant", content=content)]
        messages = tinker_messages_to_sft_message_list(history, TrainOnWhat.ALL_ASSISTANT_MESSAGES)
        example, = self.student.render_for_sft(messages)
        model_input, mask = tt.training_example_to_tinker_model_input_and_weights(example)
        ids = model_input.to_ints()
        prefix = self.prompt(problem)
        n = len(prefix)
        check(ids[:n] == prefix and ids[-2:] == [200010,SSTOP] and
              mask == [0.] * n + [1.] * (len(ids)-n), "Inkling prefix, assistant span or stop drift")
        target = [200001,200004,*self.student.tokenizer.encode_ordinary(body),200010,SSTOP]
        if thinking is not None:
            target = [200001,200008,*self.student.tokenizer.encode_ordinary(thinking),200010,*target]
        check(ids[n:] == target, "Inkling typed assistant output changed")
        return dict(ids=ids, prefix=n)

    def judge(self, row, raw):
        tokens = raw["tokens"]
        if raw["stop_reason"] != "stop":
            return "length", None
        # Qwen's generation prefix supplies the one opening tag.
        payload = tokens[:-1] if tokens[-1:] == [TSTOP] else tokens
        text = self.teacher.tokenizer.decode(payload)
        if ("<think>" in text or text.count("</think>") != 1 or "<|im_" in text or "<|endoftext|>" in text):
            return "markers", None
        thinking, body = (part.strip() for part in text.split("</think>"))
        if not thinking or not body:
            return "empty", None
        if not score_answer(last_boxed(body),row["gold"],"math"):
            return "answer", None
        item = self.training(row["problem"],body,thinking)
        if len(item["ids"]) > CONTEXT:
            return "too_long", None
        return "accepted", item


def datum(item):
    """Shift once and retain all sampled assistant tokens, including end-of-sampling."""
    import tinker
    ids, n = item["ids"], item["prefix"]
    check(n >= 1 and n < len(ids) <= CONTEXT and ids[-1] == SSTOP, "Invalid SFT span")
    data = dict(target_tokens=tinker.TensorData(data=ids[1:],dtype="int64",shape=[len(ids)-1]),
                weights=tinker.TensorData(data=[0.]*(n-1)+[1.]*(len(ids)-n),dtype="float32",shape=[len(ids)-1]))
    return tinker.Datum(model_input=tinker.ModelInput.from_ints(ids[:-1]), loss_fn_inputs=data)


def batch(items):
    check(len(items) == BATCH, "Incomplete pilot batch")
    values, count = old.normalize_batch([datum(x) for x in items])
    check(abs(sum(sum(v.loss_fn_inputs["weights"].data) for v in values)-1) < 1e-5, "Loss weights drift")
    return values, int(count)


def parameters(seed, teacher=False):
    return dict(seed=seed,max_tokens=LIMIT,temperature=.7,top_p=1.,top_k=-1,stop=[TSTOP if teacher else SSTOP])


def prepare():
    rows, tests = inputs()
    fmt = Format()
    # Bind exact inputs and seeds, never write private prompts in a public receipt.
    checks, cards = [], []
    for r in rows:
        r["prompt"] = fmt.prompt(r["problem"],True)
        r["short"] = fmt.training(r["problem"],r["concise"])
        example = fmt.training(r["problem"],r["long"],"Synthetic parity check.")
        check(len(r["short"]["ids"]) <= CONTEXT, "Overlength concise parent")
        checks.append(dict(uid=r["uid"],source_index=r["index"],teacher_prompt_sha256=fingerprint(r["prompt"]),
                           teacher_prefill=len(r["prompt"]),short_sha256=fingerprint(r["short"]),
                           short_tokens=len(r["short"]["ids"]),long_tokens=len(fmt.training(r["problem"],r["long"])["ids"]),example_sha256=fingerprint(example),
                           seeds=[30000+4*r["index"]+a for a in range(1,5)]))
    for i in range(0,64,BATCH):
        batch([r["short"] for r in rows[i:i+BATCH]])
    for r in tests:
        r["prompt"] = fmt.prompt(r["problem"])
        cards.append(dict(uid=r["uid"], seed=r["seed"], prefix_sha256=fingerprint(r["prompt"]),
                          prefill=len(r["prompt"])))
    max_prefill = 4*sum(len(r["prompt"]) for r in rows)
    max_training = 64*CONTEXT+sum(len(r["short"]["ids"]) for r in rows)
    max_student = 2*sum(len(r["prompt"]) for r in tests[:20])
    # The sampled training subset can repeat short rows, so bound those by their maximum.
    max_training = max(max_training, 64*(CONTEXT+max(len(r["short"]["ids"]) for r in rows)))
    caps = {"teacher":cost("teacher",max_prefill,256*LIMIT),
            "training":cost("student",train=max_training),"evaluation":cost("student",max_student,40*LIMIT)}
    bound = sum(caps.values())
    check(bound <= 5, "Pilot maximum exceeds five dollars")
    plan = dict(protocol=PROTOCOL, versions=VERSIONS, source_sha256=sha256_file(Path(__file__)),
                order_sha256=ORDER_SHA, solutions_sha256={k:pin for k,(_,pin) in source.FROZEN.items()},
                math_sha256=source.MATH[5000][1], teacher=TEACHER, student=STUDENT, lr=LR,
                student_renderer=fmt.student.to_config(),teacher_renderer=fmt.teacher.to_config(),
                pricing=PRICING,prices_per_million=PRICES, max_usd=str(bound),caps={k:str(v) for k,v in caps.items()},
                max_attempts=4, pilot_parents=checks, eval_ids=cards, pilot_evaluations_per_adapter=20,
                pilot_optimization=dict(seed=17,rank=32,steps=STEPS,batch=BATCH,schedule="cosine",warmup_steps=0),
                parity_checks=128, teacher_parameters=parameters(30005,True),
                student_parameters=parameters(tests[0]["seed"]))
    return plan, fmt, rows, tests
