"""What the credit left after the interrupted MATH run can still buy.

    python remaining_budget.py REPOSITORY REVISION OUTPUT.json        (needs numpy; published files only)

Costs: finished runs of the same recipe (9B: T5, seed 29) and the forecast of the accepted Addendum 17 packet (4B, second draw).
Interrupted run: tokens of the published diagnostic record.  Real credit: ledger before Addendum 17 plus the balance the owner read on December 28.
Curves: training loss per epoch of the 9B and the 4B student at their default rates.  Precision: L minus R of the 9B at the default rate, seed 17 and 29.
"""
import io, json, subprocess, sys, zipfile
import numpy as np

REPO, REV, OUT = sys.argv[1:4]; B = "reports/p012_20261111/"; T5 = B+"amendment11_addendum11_results_v1/"
show = lambda p: subprocess.run(["git", "-C", REPO, "show", f"{REV}:{p}"], check=True, capture_output=True).stdout
load = lambda p: json.loads(show(p)); lines = lambda b: [json.loads(x) for x in b.decode().splitlines()]
stop = load(B+"amendment11_addendum17_results_v1/diagnostics/MATH_R_STOP_20261229.json"); fc = {c["run_id"]: float(c["forecast_usd"]) for c in load(B+"amendment11_addendum17_review_v1/FORECAST.json")["cells"]}
lost = stop["train_tokens"]*float(stop["posted_rate_per_million_train_usd"])/1e6; assert abs(lost-float(stop["estimated_training_usd"])) < 1e-8
before, balance = 281.313119047, 7.56; paid, limit = before+lost, before+balance
nine = {a: float(load(T5+f"a11_11_t5_9b_gsm8k_{a}_s29/RESULT.json")["accounting"]["upper_usd"]) for a in "lpr"}
get = lambda t, a: next(v for k, v in fc.items() if f"_{t}_{a}_" in k)
plans = {"9B R, then 4B GSM8K pair": [("9B GSM8K R", nine["r"]), ("4B GSM8K R", get("gsm8k", "r")), ("4B GSM8K L", get("gsm8k", "l"))], "4B MATH pair": [("4B MATH R", get("math", "r")), ("4B MATH L", get("math", "l"))],
         "all four runs of Addendum 17": [(k, v) for k, v in fc.items()]}
out = dict(lost_usd=round(lost, 6), paid_usd=round(paid, 6), real_credit_left_usd=round(limit-paid, 2), plans={})
for name, runs in plans.items():
    p, rows = paid, []
    for r, c in runs: p += c; rows.append(dict(run=r, forecast_usd=round(c, 3), total_after_usd=round(p, 3)))
    out["plans"][name] = dict(runs=rows, cost_usd=round(p-paid, 2), credit_left_usd=round(limit-p, 2))
step = np.arange(1024); lr = (1+np.cos(np.pi*step/1024))/2; out["share_of_the_summed_rate_spent_by_step_862"] = round(float(lr[:862].sum()/lr.sum()), 4)
loss = lambda f: np.array([x["loss"] for x in lines(show(T5+f+"/TRAIN.jsonl"))]).reshape(16, 64).mean(1)
out["loss_by_epoch_at_default_rate"] = {k: [round(float(x), 4) for x in loss(f"a11_11_t5_{k}_gsm8k_r_s29")[:8]] for k in ("4b", "9b")}
ok = lambda f: np.array([int(x["correct"]) for x in lines(show(T5+f+"/greedy.jsonl"))], float); d = ok("a11_11_t5_9b_gsm8k_l_s29")-ok("a11_11_t5_9b_gsm8k_r_s29"); p = ok("a11_11_t5_9b_gsm8k_l_s29")-ok("a11_11_t5_9b_gsm8k_p_s29")
g = np.random.Generator(np.random.PCG64(20261217)); ci = lambda v: [round(float(x), 2) for x in np.quantile([v[g.integers(0, len(v), len(v))].mean()*100 for _ in range(10000)], [.025, .975])]
out["9B seed 29, default rate"] = dict(L=round(100*ok("a11_11_t5_9b_gsm8k_l_s29").mean(), 2), R=round(100*ok("a11_11_t5_9b_gsm8k_r_s29").mean(), 2), L_minus_R=round(100*d.mean(), 2), interval=ci(d), interval_of_two_similar_runs_L_minus_P=ci(p))
open(OUT, "w").write(json.dumps(out, indent=1)+"\n"); print(json.dumps(out, indent=1))
