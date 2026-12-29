"""Check every C1 run on MATH published so far, also when its group is incomplete.

python -B check_c1_cells.py CHECKOUT OUT.json MODEL DRAW [DRAW ...]
Uses the per-run checks of ../20261226k/review_c1_math_block.py (settings, data, learning rates step by step, labels counted
again).  It then compares recipe, questions and code version with the first group, and says whether the run still memorizes
(training loss of pass 16 below half of pass 2).
"""
import json, sys, zipfile
from pathlib import Path

root, out, model, draws = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], [int(d) for d in sys.argv[4:]]
sys.path.insert(0, str(Path(__file__).resolve().parent.parent/"20261226k"))
sys.argv = ["review", str(root), str(out), model, *map(str, draws)]
import review_c1_math_block as r

find = lambda d: sorted((r.C1/"rows").glob(f"a11_c1_det_{model}_math_{d}_*/*/row.json"))
first = [r.one(f) for f in find(r.ALL[0])]
got = [r.one(f) for d in draws for f in find(d)]
bad = [b for g in got for b in g[2]]
if {g[3] for g in got} != {g[3] for g in first}: bad.append("questions, code version or model revision differ from the first group")
if {g[5] for g in got if g[5]} != {g[5] for g in first if g[5]}: bad.append("recipe differs from the first group")
rows = []
for key, row, *_ in got:
    d, arm, lr, epoch = key
    item = dict(draw=d, arm=arm, lr=lr, passes=epoch, validation=row["val_correct"], test=100*sum(row["greedy"].values())/len(row["greedy"]))
    name = f"a11_c1_det_{model}_math_{d}_{arm.lower()}_lr{lr:.0e}".replace("e-", "em")+"_s17_v1"
    archive = r.C1/f"evidence/{name}.zip"
    if not archive.is_file(): archive = archive.with_name(f"{name}_step{64*epoch}.zip")          # the run is still being scored
    with zipfile.ZipFile(archive) as z:
        loss = [h["loss"] for h in json.loads(z.read("training/checkpoint/trainer_state.json"))["log_history"] if "loss" in h]
        item["first_loss"] = loss[0]
    if arm == "R" and epoch == 16: item["pass 16 / pass 2"] = sum(loss[960:1024])/sum(loss[64:128])
    note = r.C1/"note1/rows"/((name if arm != "R" or epoch == 16 else f"{name}_step{64*epoch}")+".json")
    item["measured"] = note.is_file(); rows.append(item)
starts = {}
for x in rows: starts.setdefault((x["draw"], "L and R" if x["arm"] in "LR" else x["arm"]), set()).add(x["first_loss"])
if any(len(v) != 1 for v in starts.values()): bad.append("runs on the same data start from different losses")
order = "LPKR"; rows.sort(key=lambda x: (x["draw"], order.index(x["arm"][0]), -x["lr"], x["passes"]))
out.write_text(json.dumps(dict(model=model, draws=draws, runs=len(rows), problems=bad, rows=rows), indent=1)+"\n")
print(len(rows), "checkpoints, problems:", bad)
for x in rows: print(x["draw"], f"{x['arm']:3s} {x['lr']:.0e} pass {x['passes']:2d}  validation {x['validation']}  test {x['test']:.2f}", *(f"  pass 16 / pass 2 {x[k]:.2f}" for k in x if k.startswith("pass 16")), "" if x["measured"] else "  (Note 1 missing)")
