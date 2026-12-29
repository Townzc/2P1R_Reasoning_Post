"""What does the registered ledger do with a run that a power cut left without its timing file?

python probe_ledger_leftover.py CHECKOUT OUT.json
"""
import importlib.util, json, sys, tempfile
from pathlib import Path

spec = importlib.util.spec_from_file_location("budget", Path(sys.argv[1])/"operations/p012/a11_addendum10_budget.py")
budget = importlib.util.module_from_spec(spec); spec.loader.exec_module(budget)
NAME = "a11_c1_det_qwen_instruct_math_20261203_k8_lr1em05_s17_v1"


def world(root, where, files=("GPU_MEMORY.csv", "training.log")):
    """One finished run with its evaluation, one Note 1 job, and the leftover folder at the given place."""
    for folder, phase in (("training/a11_c1_done", "training"), ("evaluations/a11_c1_done", "generation"), ("note1/jobs/a11_c1_done/teacher_forcing", "teacher_forcing")):
        p = root/folder; p.mkdir(parents=True)
        (p/"TIMING.json").write_text(json.dumps(dict(device_index=0, success=True, phase=phase, wall_seconds=3600.0)))
    if where:
        p = root/where; p.mkdir(parents=True)
        for f in files: (p/f).write_text("x")


out = {}
for label, where in {"no leftover": None,
                     "left under its own name": "training/"+NAME,
                     "renamed in place, same beginning": "training/"+NAME+"_interrupted_20261227",
                     "renamed in place, other beginning": "training/interrupted_20261227_"+NAME,
                     "moved to a new folder beside training": "interrupted_20261227/"+NAME,
                     "evaluation left, renamed in place": "evaluations/interrupted_"+NAME,
                     "measurement left, renamed in place": "note1/jobs/"+NAME+"/interrupted"}.items():
    with tempfile.TemporaryDirectory() as t:
        world(Path(t), where)
        try:
            v = budget.ledger(Path(t), strict=True); out[label] = f"passes, {v['used_hours']:.1f} hours"
        except ValueError as e:
            out[label] = "stops: "+str(e)
print(json.dumps(out, indent=1)); Path(sys.argv[2]).write_text(json.dumps(out, indent=1)+"\n")
