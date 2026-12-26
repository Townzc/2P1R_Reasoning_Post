"""Qwen3.5-4B, LoRA, the same 512 training questions: accuracy next to the summed learning rate G and the last-pass training loss.

    python -B same_problems_4b.py CHECKOUT OUTPUT.json          (public files only)
G is the sum of the logged learning rates. The last-pass loss is weighted by target tokens and measured before each update.
Llama-3.2-1B-Instruct on MATH (first draw, full fine-tuning) is listed for comparison, from 20261226f/FIRST_DRAW_MATH_LLAMA.json.
"""
import json
from math import cos, pi
from pathlib import Path
import sys
from zipfile import ZipFile

R = Path(sys.argv[1])/"reports/p012_20261111"
T4 = R/"amendment11_addendum11_results_v1"
load = lambda p: json.loads(Path(p).read_bytes())
lines = lambda b: [json.loads(x) for x in b.splitlines()]
test = dict(math="MATH5000", gsm8k="GSM8K1319")


def describe(trace):
    last = trace[-64:]
    n = sum(r["target_tokens"] for r in last)
    return dict(G=sum(r["learning_rate"] for r in trace), last_pass_loss=round(sum(r["loss"]*r["target_tokens"] for r in last)/n, 4))


rows = []
for task in ("math", "gsm8k"):
    for arm, passes in (("l", 2), ("r", 16)):
        old = R/f"tinker_lora_qwen3_5_4b_{task}_{arm}_s17_v1"
        trace = lines(ZipFile(old/"evidence.zip").read("training/train_loss.jsonl"))
        scores = load(old/"RESULTS.json")
        accuracy = next(v["accuracy"] for v in scores.values() if isinstance(v, dict) and v.get("responses") in (5000, 1319))
        prior = load(T4/f"a11_11_t4_4b_{task}_{arm}_prior_s17/RESULT.json")["evaluations"]["holdout500"]["correct"]
        rows.append(dict(task=task, arm=arm.upper(), passes=passes, rate=trace[0]["learning_rate"], **describe(trace), test=round(100*accuracy, 2), validation=prior))
        for tag in ("1635em7", "4905em8"):
            f = T4/f"a11_11_t4_4b_{task}_{arm}_lr{tag}_s17"
            trace, ev = lines((f/"TRAIN.jsonl").read_bytes()), load(f/"RESULT.json")["evaluations"]
            rows.append(dict(task=task, arm=arm.upper(), passes=passes, rate=trace[0]["learning_rate"], **describe(trace),
                             test=round(100*ev["greedy"]["accuracy"], 2), validation=ev["holdout500"]["correct"]))
summed = lambda rate, steps: rate*sum((1+cos(pi*i/steps))/2 for i in range(steps))
best = {t: max((r for r in rows if r["task"] == t and r["arm"] == "L"), key=lambda r: r["validation"]) for t in test}
new = summed(1.635e-5, 1024)
small = load(Path(__file__).resolve().parents[1]/"20261226f/FIRST_DRAW_MATH_LLAMA.json")["table"]
out = dict(rows=rows, best_L_on_validation=best, G_of_R_at_1635e_8=new,
           G_of_R_over_best_L={t: {f"{r['rate']:.3g}": round(r["G"]/best[t]["G"], 2) for r in rows if r["task"] == t and r["arm"] == "R"} |
                               {"1.63e-05": round(new/best[t]["G"], 2)} for t in best},
           llama_1b_math_R_after_16_passes={k.split()[1]: v["test"] for k, v in small.items() if k.startswith("R ") and k.endswith("e16")},
           llama_1b_math_L={k.split()[1]: v["test"] for k, v in small.items() if k.startswith("L ")},
           llama_1b_G_of_R_over_best_L={k: round(16*float(k)*.5/(2*3e-6*.5), 2) for k in ("3e-06", "1e-06", "3e-07")})
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
for r in rows:
    print(r)
print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))
