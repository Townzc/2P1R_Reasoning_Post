"""Qwen3.5-4B with LoRA, two seeds: the same three allocations at the default learning rate and at the rates that validation chose.

    python -B default_and_own_rates_4b.py CHECKOUT OUTPUT.json        (needs numpy; reads published answers only)

L: 512 questions x 2 passes.  R: the same 512 x 16 passes.  P: 4,096 x 2 passes.  Default rate 4.905e-4 for all three.  Chosen rates:
GSM8K R 4.905e-6, P and L 1.635e-4; MATH R 4.905e-6, P 4.905e-5, L 1.635e-4 (validation on seed 17, reused for seed 29).
Each question is averaged over seeds 17 and 29; intervals resample questions 10,000 times.
"""
import json, sys, zipfile
from pathlib import Path
import numpy as np

ROOT = Path(sys.argv[1])/"reports/p012_20261111"; T8, T4 = ROOT/"amendment11_addendum15_results_v1", ROOT/"amendment11_addendum11_results_v1"


def rows(f): return np.array([int(json.loads(x)["correct"]) for x in (f/"greedy.jsonl").read_text().splitlines()], float)


def first(name):
    with zipfile.ZipFile(ROOT/f"tinker_lora_qwen3_5_4b_{name}_v1/evidence.zip") as z: L = [json.loads(x) for x in z.read("scores/labels.jsonl").decode().splitlines()]
    L.sort(key=lambda r: r["id"]); assert [int(r["id"].rsplit("/", 1)[1]) for r in L] == list(range(len(L))); return np.array([int(r["correct"]) for r in L], float)


def interval(d):
    g = np.random.Generator(np.random.PCG64(20261217)); n = len(d)
    lo, hi = np.quantile([d[g.integers(0, n, n)].mean()*100 for _ in range(10000)], [.025, .975]); return [round(100*d.mean(), 2), round(lo, 2), round(hi, 2)]


CHOSEN = dict(gsm8k=dict(R=T8/"a11_16_t8_4b_gsm8k_r_lr4905em9_s17", P=T4/"a11_11_t4_4b_gsm8k_p_lr1635em7_s17", L=T4/"a11_11_t4_4b_gsm8k_l_lr1635em7_s17"),
              math=dict(R=T8/"a11_16_t8_4b_math_r_lr4905em9_s17", P=T4/"a11_11_t4_4b_math_p_lr4905em8_s17", L=T4/"a11_11_t4_4b_math_l_lr1635em7_s17"))
out = {}
for task in CHOSEN:
    seeds = dict(default={a: (first(f"{task}_{a.lower()}_s17"), rows(T4/f"a11_11_t5_4b_gsm8k_{a.lower()}_s29") if task == "gsm8k" else first(f"math_{a.lower()}_s29")) for a in "LPR"},
                 chosen={a: (rows(CHOSEN[task][a]), rows(T8/f"a11_15_t8_4b_{task}_{a.lower()}_selected_s29")) for a in "LPR"})
    m = {k: {a: (x+y)/2 for a, (x, y) in v.items()} for k, v in seeds.items()}
    out[task] = {k: dict(test_pct={a: round(100*x.mean(), 2) for a, x in m[k].items()}, by_seed={a: [round(100*x.mean(), 2) for x in seeds[k][a]] for a in "LPR"},
                         P_minus_R=interval(m[k]["P"]-m[k]["R"]), L_minus_R=interval(m[k]["L"]-m[k]["R"]), P_minus_L=interval(m[k]["P"]-m[k]["L"])) for k in m}
    out[task]["chosen_minus_default"] = {a: interval(m["chosen"][a]-m["default"][a]) for a in "LPR"}
Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
for t, v in out.items():
    for k in ("default", "chosen"): print(t, k, v[k]["test_pct"], "P-R", v[k]["P_minus_R"], "L-R", v[k]["L_minus_R"], "P-L", v[k]["P_minus_L"])
