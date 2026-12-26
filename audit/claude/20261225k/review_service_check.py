"""The step-64 restore check, looked at in more detail.  python -B review_service_check.py REPO OUTPUT.json"""
import json
import subprocess
import sys

import numpy as np

REPO, REV = sys.argv[1], "0d68e1b86116c57fdf95391c3ae4e200a54f7c69"
BASE = "reports/p012_20261111/"
CHECK, REF = BASE+"amendment11_addendum11_t3_recovery_v1/service_check/", BASE+"amendment11_addendum11_t3_results_v1/t3_concise_l_s17/"
show = lambda p: subprocess.run(["git", "-C", REPO, "show", f"{REV}:{p}"], capture_output=True, check=True).stdout
rows = lambda p: [json.loads(x) for x in show(p).splitlines()]
repeat, ref = rows(CHECK+"TRAINING.jsonl"), rows(REF+"TRAINING.jsonl")
same = all(a[k] == b[k] for a, b in zip(repeat, ref, strict=True) for k in ("step", "row_indices", "lr", "tokens", "target_tokens"))
a, b = (np.array([r["loss"] for r in x]) for x in (repeat, ref))
w, d = np.array([r["target_tokens"] for r in ref]), a-b
mae = lambda i, j: float(np.abs(d[i-1:j]).mean())
windows = np.array([mae(i, i+14) for i in range(2, 51)])               # all 15-step windows that end by step 64
mean = lambda x, i, j: round(float((x[i:j]*w[i:j]).sum()/w[i:j].sum()), 4)
published = json.loads(show(CHECK+"ACCEPTANCE.json"))
out = dict(same_batches_and_rates=same, before_50_64=mae(50, 64), after_66_80=mae(66, 80), limit=max(3*mae(50, 64), .002),
           passed=mae(66, 80) <= max(3*mae(50, 64), .002), published_passed=published["passed"], first_step_that_differs=int(np.flatnonzero(d)[0])+1,
           largest_difference=dict(step=int(np.abs(d).argmax())+1, loss=round(float(np.abs(d).max()), 4)),
           windows_before_restore=dict(low=round(float(windows.min()), 4), median=round(float(np.median(windows)), 4), high=round(float(windows.max()), 4),
                                       share_at_least_after=round(float((windows >= mae(66, 80)).mean()), 2)),
           mean_loss_by_epoch=dict(reference=[mean(b, 0, 64), mean(b, 64, 128)], repeat=[mean(a, 0, 64), mean(a, 64, 128)]),
           repeat_minus_reference_by_8_steps=[round(float(d[i:i+8].mean()), 4) for i in range(0, 128, 8)])
with open(sys.argv[2], "w") as f:
    f.write(json.dumps(out, indent=1)+"\n")
print(json.dumps(out, indent=1))
