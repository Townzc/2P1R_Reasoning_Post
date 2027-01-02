"""How much of a small LoRA update survives the merge into bfloat16 that the local packet evaluates.

python probe_merge.py CHECKOUT
Uses the packet's own Project class and its merged() routine.  The base matrix is normal with a given standard
deviation and lies on the bfloat16 grid, as a downloaded checkpoint does.  The output-side factor is moved by Adam
under the registered cosine rates.  Its gradient has mean SNR and unit noise, so SNR sets how steadily a weight moves.
kept = <merged - base, update> / <update, update>.  One means the evaluated model holds the whole update.
"""
import json, math, sys
sys.path.insert(0, sys.argv[1])
import torch
from operations.p012.a11_gsm4b_local import adapter, core

D, OUT, R = 2560, 512, 32


def moved(arm, snr, g):
    n, peak = core.STEPS[arm], core.RATES[arm]
    sign = torch.where(torch.rand(OUT, R, generator=g) < .5, -1., 1.)
    b = m = v = torch.zeros(OUT, R)
    for k in range(n):
        grad = snr*sign + torch.randn(OUT, R, generator=g)
        m, v = .9*m + .1*grad, .999*v + .001*grad*grad
        lr = peak*(1 + math.cos(math.pi*k/n))/2
        b = b - lr*(m/(1 - .9**(k+1)))/((v/(1 - .999**(k+1))).sqrt() + 1e-8)
    return b


def unbiased(weight, update, g):
    """Round to a neighbour at random with probability given by the distance, so that the mean is exact."""
    full = weight.double() + update.double()
    near = full.float().to(torch.bfloat16)
    step = torch.where(full > near.double(), 1, -1).to(torch.int16)
    bits = near.view(torch.int16)
    away = torch.where(near < 0, bits - step, bits + step).view(torch.bfloat16)
    p = ((full - near.double())/(away.double() - near.double())).clamp(0, 1)
    return torch.where(torch.rand(full.shape, generator=g, dtype=torch.float64) < p, away, near)


rows = []
for std in (.01, .02, .03):
    for snr in (0., .1, .3, 1.):
        for arm in ("R", "L"):
            g = torch.Generator().manual_seed(17)
            base = torch.nn.Linear(D, OUT, bias=False, dtype=torch.bfloat16)
            base.weight.data = (torch.randn(OUT, D, generator=g)*std).to(torch.bfloat16)
            layer = adapter.Project(base, [OUT], g)
            layer.up[0].data = moved(arm, snr, g)
            weight = base.weight.data
            update = layer.up[0].data.double() @ layer.down[0].data.double()
            keep = lambda w: float(((w.double() - weight.double())*update).sum()/(update*update).sum())
            rows.append(dict(base_std=std, snr=snr, arm=arm, update_rms=float(update.pow(2).mean().sqrt()),
                             kept_by_packet=round(keep(layer.merged()), 3), kept_unbiased=round(keep(unbiased(weight, update, g)), 3)))
            print(json.dumps(rows[-1]))
