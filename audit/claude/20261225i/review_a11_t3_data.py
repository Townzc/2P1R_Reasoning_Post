"""Independent check of the T3 formal data and requests (target 2e8b8a069).

Run from a full checkout of the target commit, in the T3 pilot environment:
    python -B review_a11_t3_data.py CHECKOUT OUTPUT.json
Nothing from operations/ or experiments/ is imported. Teacher response text is private, so the
thinking set is checked through the attempt ledger, token counts and prompt prefixes only.
"""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

ROOT = Path(sys.argv[1])
R = ROOT/"reports/p012_20261111"
DATA, REV, T0 = R/"amendment11_addendum11_t3_data_v1", R/"amendment11_addendum11_review_v1", R/"amendment11_addendum9_t0_v1"
KEYS = ("concise_512", "long_512", "thinking_512", "concise_4096")
PRICE = dict(teacher=("0.30", "0.807", "1.463"), student=("0.15", "0.50", "0.75"))

enc = lambda x: (json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False)+"\n").encode()
fp = lambda x: sha256(enc(x)).hexdigest()
fsha = lambda p: sha256(Path(p).read_bytes()).hexdigest()
load = lambda p: json.loads(Path(p).read_bytes())
rows = lambda p: [json.loads(x) for x in Path(p).read_bytes().splitlines()]


def usd(kind, pre=0, out=0, train=0):
    return sum(D(n)*D(p) for n, p in zip((pre, out, train), PRICE[kind]))/1_000_000


results, facts = {}, {}
def check(name, ok, **more):
    results[name] = dict(passed=bool(ok), **more)


# 1. Hashes.
bind = load(DATA/"BINDINGS.json")
bad = [k for k, v in bind["code_sha256"].items() if fsha(ROOT/k) != v]
bad += [k for k, v in bind["files_sha256"].items() if fsha(DATA/k) != v]
check("bindings", not bad and bind["released_order"] == ["t3_untuned", "t3_concise_l_s17", "t3_long_l_s17",
      "t3_thinking_l_s17", "t3_concise_r_s17", "t3_long_r_s17"], files=len(bind["code_sha256"])+len(bind["files_sha256"]))

# 2. Selection, recomputed from the attempt ledger and the pilot.
t0 = {k: rows(T0/(k+".jsonl")) for k in ("long", "concise")}
order = [r["parent_id"] for r in t0["long"]]
number = {r["parent_id"]: r["provenance"]["question_number"] for r in t0["long"]}
assert order == [r["parent_id"] for r in t0["concise"]] and len(set(order)) == 4096
pilot, calls = load(REV/"PILOT.json")["generation"]["attempts"], rows(DATA/"TEACHER_CALLS.jsonl")
tries = {}
for a in pilot+calls:
    tries.setdefault(a["index"], []).append(a)
common, last, problems = [], 0, []
for rank, uid in enumerate(order, 1):
    if len(common) == 512:
        break
    a = tries.pop(number[uid], [])
    ok = [x["state"] == "accepted" for x in a]
    if [x["attempt"] for x in a] != list(range(1, len(a)+1)) or any(ok[:-1]) or not a or (not ok[-1] and len(a) != 4):
        problems.append(rank)
    if ok and ok[-1]:
        common.append(uid)
    last = rank
problems += [f"unused {k}" for k in tries]
problems += [a["rank"] for a in calls if a["seed"] != 30000+4*a["index"]+a["attempt"] or a["uid"] != order[a["rank"]-1]
             or a["index"] != number[a["uid"]] or a["tokens"] > 10240 or (a["state"] == "accepted" and a["stop_reason"] != "stop")]
man = {k: rows(DATA/(k+".jsonl")) for k in KEYS}
check("selection", not problems and all([r["uid"] for r in man[k]] == common for k in KEYS[:3]), through_rank=last,
      skipped=last-512, new_attempts=len(calls), states=dict(Counter(a["state"] for a in calls)))
rest = [u for u in order if u not in set(common)]
check("concise_4096_order", [r["uid"] for r in man["concise_4096"]] == common+rest and man["concise_4096"][:512] == man["concise_512"],
      remainder=len(rest))
check("ranks", all(order[r["t0_rank"]-1] == r["uid"] and number[r["uid"]] == r["source_index"] for k in KEYS for r in man[k]))

# 3. Render every short rewrite and every common long answer again with the Inkling-2 renderer.
from tml_renderers import renderers, tinker as tt
from tinker_cookbook.messages import TrainOnWhat
from tinker_cookbook.third_party.tml_renderers_compat import tinker_messages_to_message_list, tinker_messages_to_sft_message_list
ink = renderers.Inkling2()


def render(problem, text):
    user = dict(role="user", content=problem)
    prefix = tt.token_spans_to_tinker_model_input(ink.render_for_completion(tinker_messages_to_message_list([user]))[0]).to_ints()
    example, = ink.render_for_sft(tinker_messages_to_sft_message_list([user, dict(role="assistant", content=text)],
                                                                      TrainOnWhat.ALL_ASSISTANT_MESSAGES))
    ids, mask = tt.training_example_to_tinker_model_input_and_weights(example)
    ids = ids.to_ints()
    assert ids[:len(prefix)] == prefix and list(mask) == [0.]*len(prefix)+[1.]*(len(ids)-len(prefix))
    assert ids[len(prefix):] == [200001, 200004, *ink.tokenizer.encode_ordinary(text), 200010, 200006]
    return dict(ids=ids, prefix=len(prefix))


text = {k: {r["parent_id"]: r for r in v} for k, v in t0.items()}
prefix_of, wrong, digest = {}, 0, {}
for key in ("concise_4096", "long_512"):
    items = []
    for r in man[key]:
        src = text[key.split("_")[0]][r["uid"]]
        x = render(src["problem"], src["solution"])
        ids, k = x["ids"], x["prefix"]
        prefix_of[r["uid"]] = (fp(ids[:k]), k)
        wrong += not (r["tokens"] == len(ids) and r["prefix_tokens"] == k and r["supervised_tokens"] == len(ids)-k and
                      r["sequence_sha256"] == fp(x) and r["prefix_sha256"] == fp(ids[:k]) and r["target_sha256"] == fp(ids[k:]))
        items.append(x)
    digest[key] = fp(items)
    if key == "concise_4096":
        digest["concise_512"] = fp(items[:512])
report = load(DATA/"DATA.json")
check("rendered_again", wrong == 0 and all(report["datasets"][k]["dataset_sha256"] == v for k, v in digest.items()), sequences=4608)

# 4. The thinking set: same prompts, lengths, and the accepted response for each parent.
kept = {a["index"]: a for a in pilot+calls if a["state"] == "accepted"}
gap = Counter(kept[r["source_index"]]["tokens"]-r["teacher_tokens"] for r in man["thinking_512"])
check("thinking_set", all((r["prefix_sha256"], r["prefix_tokens"]) == prefix_of[r["uid"]] and r["tokens"] <= 8192
      and r["tokens"] == r["prefix_tokens"]+r["supervised_tokens"] for r in man["thinking_512"]) and set(gap) <= {0, 1},
      longest=max(r["tokens"] for r in man["thinking_512"]), returned_minus_counted_tokens=dict(gap))
totals = {}
for k in KEYS:
    d = report["datasets"][k]
    totals[k] = dict(rows=len(man[k]), tokens=sum(r["tokens"] for r in man[k]), supervised=sum(r["supervised_tokens"] for r in man[k]),
                     longest=max(r["tokens"] for r in man[k]))
    totals[k]["agrees"] = (d["rows"], d["sequence_tokens"], d["supervised_tokens"], d["max_sequence_tokens"], d["manifest_sha256"]) == \
        (*list(totals[k].values())[:4], fsha(DATA/(k+".jsonl")))
check("totals", all(v["agrees"] for v in totals.values()), datasets=totals)

# 5. Teacher cost and admissions.
bill = usd("teacher", sum(a["prefill"] for a in calls), sum(a["tokens"] for a in calls))
waves = load(DATA/"TEACHER_BUDGET.json")
by = {}
for a in calls:
    by.setdefault(a["reservation"], []).append(a)
ok = list(by) == [w["id"] for w in waves]
for w in waves:
    a = by[w["id"]]
    f = usd("teacher", sum(x["prefill"] for x in a), 10240*len(a))
    ok &= D(w["forecast_usd"]) == f and D(w["reserved_usd"]) == f*D("1.5") and len(a) <= 64 and \
        D(w["uncached_upper_usd"]) == usd("teacher", sum(x["prefill"] for x in a), sum(x["tokens"] for x in a)) and \
        D(w["prior_paid_usd"])+D(w["prior_reserved_usd"])+D(w["reserved_usd"]) <= 280
check("teacher_cost", ok and bill == D(report["new_uncached_upper_usd"]), usd=str(bill), waves=len(waves))
paid = D(waves[-1]["prior_paid_usd"])+D(waves[-1]["uncached_upper_usd"])
held = D(waves[-1]["prior_reserved_usd"])

# 6. Requests: grid, doses, order of examples, learning rate settings, reservations.
import torch
jobs, ev = load(DATA/"REQUESTS.json"), load(REV/"EVALUATION.json")
want = {}
for seed, phase in ((17, 1), (29, 2)):
    for kind, arms in (("concise", "LRP"), ("long", "LR"), ("thinking", "LR")):
        for arm in arms:
            want[f"t3_{kind}_{arm.lower()}_s{seed}"] = (kind, arm, seed, phase, 4096 if arm == "P" else 512, 16 if arm == "R" else 2)
pre = sum(q["prefill"] for q in ev["questions"])
evaluate = usd("student", pre, 1000*16384)
errors, plan = [], {}
if set(jobs) != set(want)|{"t3_untuned"}:
    errors.append("grid")
for name, j in jobs.items():
    train = D(0)
    if name in want:
        kind, arm, seed, phase, n, epochs = want[name]
        s, t = j["spec"], j["training"]
        d = totals[f"{kind}_{n}"]
        index = [i for e in range(epochs) for i in torch.randperm(n, generator=torch.Generator().manual_seed(seed+e)).tolist()]
        train = usd("student", train=epochs*d["tokens"])
        o = t["optimizer"]
        if (s["solution_type"], s["arm"], s["seed"], s["phase"], s["n"], s["epochs"], s["data_key"], s["expected_steps"]) != \
                (kind, arm, seed, phase, n, epochs, f"{kind}_{n}", n*epochs//8):
            errors.append(name+" spec")
        if (t["order_sha256"], t["sequence_tokens"], t["input_tokens"], t["target_tokens"], D(t["train_upper_usd"]), t["dataset_sha256"]) != \
                (fp(index), epochs*d["tokens"], epochs*(d["tokens"]-n), epochs*d["supervised"], train,
                 report["datasets"][f"{kind}_{n}"]["dataset_sha256"]):
            errors.append(name+" training")
        if (o["lr"], o["rank"], o["batch_size"], o["schedule"], o["warmup_steps"], o["adam"]) != \
                (0.0004725, 32, 8, "cosine", 0, dict(beta1=.9, beta2=.999, eps=1e-8, grad_clip_norm=1, weight_decay=0)):
            errors.append(name+" optimizer")
    if j["sampling"] != dict(max_tokens=16384, stop=[200006], temperature=.7, top_k=-1, top_p=1.0) or \
            j["evaluation_sha256"] != fp(ev) or j["questions"] != 1000 or \
            D(j["forecast_usd"]) != train+evaluate or D(j["reservation_usd"]) != D("1.5")*(train+evaluate):
        errors.append(name+" evaluation or budget")
    plan[name] = train
check("requests", not errors, errors=errors, jobs=len(jobs))
check("released", {k for k, j in jobs.items() if j["active_order"]} == set(bind["released_order"]))

# 7. Facts for the review: the size of the bill, and how the common 512 differ from the skipped questions.
six = bind["released_order"]
facts["paid_after_teacher_usd"], facts["still_reserved_usd"] = str(paid), str(held)
facts["training_usd"] = {k: float(v) for k, v in plan.items()}
facts["evaluation_ceiling_usd_per_job"] = float(evaluate)
facts["six_jobs"] = dict(training=float(sum(plan[k] for k in six)), ceiling=float(sum(plan[k]+evaluate for k in six)))
facts["all_fifteen"] = dict(training=float(sum(plan.values())), ceiling=float(sum(v+evaluate for v in plan.values())))
short = {r["uid"]: r["supervised_tokens"] for r in man["concise_4096"]}
skipped = [u for u in order[:last] if u not in set(common)]
mean = lambda us: sum(short[u] for u in us)/len(us)
facts["mean_short_rewrite_tokens"] = dict(common_512=mean(common), skipped=mean(skipped), beyond_last_rank=mean(order[last:]))
facts["supervised_tokens_relative_to_short"] = {k: totals[k]["supervised"]/totals["concise_512"]["supervised"] for k in KEYS[:3]}

out = dict(target="2e8b8a069aab028db5b5bcb3dfe04fe0a64ca156", passed=all(v["passed"] for v in results.values()), checks=results, facts=facts)
Path(sys.argv[2]).write_bytes((json.dumps(out, indent=1, ensure_ascii=False)+"\n").encode())
print(json.dumps(out, indent=1, ensure_ascii=False))
