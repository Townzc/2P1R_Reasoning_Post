"""Checks of the revised local packet: the rounding, the kept share, and what its gate refuses.

python probe_v2.py CHECKOUT
"""
import copy, json, math, sys
sys.path.insert(0, sys.argv[1])
import torch
from operations.p012.a11_gsm4b_local import adapter, core, gate, quality

g = lambda s=quality.SEED: torch.Generator().manual_seed(s)
out = {}

# 1. Every result is one of the two neighbours on the grid and the mean is exact.
x = (torch.randn(4000, dtype=torch.float64, generator=g(1))*.02)
many = torch.stack([adapter.stochastic(x, g(s)).double() for s in range(3000)])
lo = torch.where(x.abs().float().to(torch.bfloat16).double() <= x.abs(), x.abs().float().to(torch.bfloat16).double(), 0)
ulp = 2.0**(torch.floor(torch.log2(x.abs())) - 7)
below, above = torch.floor(x/ulp)*ulp, torch.ceil(x/ulp)*ulp
out["only the two neighbours appear"] = bool(((many == below) | (many == above)).all())
p = (x - below)/ulp
z = (many.mean(0) - x)/(ulp*(p*(1-p)/len(many)).sqrt()).clamp_min(1e-300)
out["largest z score of the mean"] = round(float(z[(p > .01) & (p < .99)].abs().max()), 2)
out["mean error in units of the grid"] = float(((many.mean(0) - x)/ulp).mean())

# 2. A fused projection with an update of the size that R makes.  Nearest rounding must be refused.
base = torch.nn.Linear(2560, 1536, bias=False, dtype=torch.bfloat16)
base.weight.data = (torch.randn(1536, 2560, generator=g(2))*.025).to(torch.bfloat16)
layer = adapter.Project(base, [512, 512, 512], g(3))
for b in layer.up:
    b.data = torch.randn(b.shape, generator=g(4))*2e-4
full = torch.cat([b.double() @ a.double() for a, b in zip(layer.down, layer.up)])
good, near = layer.merged(g()), (base.weight.double() + full).to(torch.bfloat16)
share = lambda w: (lambda d, n: d/n)(*layer.retention(w))
out["kept, new rounding"], out["kept, nearest rounding"] = round(share(good), 4), round(share(near), 4)
out["same seed gives the same weights"] = torch.equal(good, layer.merged(g()))

# 3. The gate.
terms = lambda f: {k: [(f, 1.)]*n for k, n in quality.PROJECTIONS.items()}
def refused(arm, t, a=(80401, 20000.), b=(80401, 20000.), edit=None):
    try:
        r = json.loads(core.enc(quality.record(arm, t, a, b)))
        if edit: edit(r)
        quality.check(r, "R"); return False
    except (ValueError, KeyError, TypeError, ZeroDivisionError):
        return True
one = lambda k, f: dict(terms(1.), **{k: [(f, 1.)]*quality.PROJECTIONS[k]})
out["accepts a clean record"] = not refused("R", terms(1.))
out["refuses"] = {
    "kept 0.979 in one group": all(refused("R", one(k, .979)) for k in quality.GROUPS),
    "kept 1.021 in one group": all(refused("R", one(k, 1.021)) for k in quality.GROUPS),
    "loss up by 0.0101": refused("R", terms(1.), b=(80401, 20000.+.0101*80401)),
    "loss down by 0.0101": refused("R", terms(1.), b=(80401, 20000.-.0101*80401)),
    "a missing matrix": refused("R", dict(terms(1.), mlp=[(1., 1.)]*95)),
    "zero update": refused("R", {k: [(0., 0.)]*n for k, n in quality.PROJECTIONS.items()}),
    "the other arm": refused("L", terms(1.)),
    "not a number": refused("R", one("attn", math.nan)),
    "an edited share": refused("R", terms(1.), edit=lambda r: r["retention"]["mlp"].update(fraction=.999)),
    "another rounding": refused("R", terms(1.), edit=lambda r: r.update(rounding="nearest"))}
out["accepts a loss change of 0.0099"] = not refused("R", terms(1.), b=(80401, 20000.+.0099*80401))

# 4. Admission at 61 hours.
def admits(hours):
    s = {k: dict(timings=n, seconds=str(v)) for k, n, v in (("C1", 400, hours*3600-3000), ("note1", 300, 1000), ("B", 72, 1000), ("S1", 24, 1000), ("S2", 0, 0))}
    try:
        gate.decision(dict(cap_hours=62, by_block=s, used_seconds=str(hours*3600)), "2027-01-03T12:00:00-08:00"); return True
    except ValueError:
        return False
out["admission at 60.9, 61, 61.01 hours"] = [admits(h) for h in (60.9, 61, 61.01)]
out["packet"] = gate.PACKET.name
ok = lambda v: all(map(ok, v.values())) if isinstance(v, dict) else v
out["passed"] = (out["only the two neighbours appear"] and out["largest z score of the mean"] < 5 and abs(out["kept, new rounding"]-1) < .02
    and out["kept, nearest rounding"] < .9 and out["same seed gives the same weights"] and out["accepts a clean record"] and ok(out["refuses"])
    and out["accepts a loss change of 0.0099"] and out["admission at 60.9, 61, 61.01 hours"] == [True, True, False])
print(json.dumps(out, indent=1))
