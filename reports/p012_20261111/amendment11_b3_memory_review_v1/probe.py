"""Compare every update with native AdamW on synthetic data."""
import argparse
from contextlib import nullcontext
import json
import torch
from operations.p012.a11_b3_adam_transport import MOMENTS, park_adam_moments


def run(device, parking):
    torch.manual_seed(17)
    model = torch.nn.Linear(48, 16, device=device)
    torch.manual_seed(41)
    inputs = [torch.randn(8, n, 48, device=device) for n in (31, 5, 53, 18, 41, 12)]
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-5, weight_decay=0.0)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=len(inputs))
    runs = []
    with (park_adam_moments(device, len(inputs)) if parking else nullcontext({})) as stats:
        for i, batch in enumerate(inputs):
            optimizer.zero_grad()
            loss = model(batch).square().mean()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            schedule.step()
            tensors = [loss]
            for param in model.parameters():
                state = optimizer.state[param]
                moments = [state[k] for k in MOMENTS]
                expected_device = "cpu" if parking and i + 1 < len(inputs) else device
                assert all(m.device.type == expected_device for m in moments)
                tensors.extend([param, param.grad, state["step"], *moments])
            runs.append([t.detach().cpu().clone() for t in tensors])
    return runs, stats


def bytes_view(tensor):
    return tensor.reshape(-1).contiguous().view(torch.uint8)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("device", choices=("cpu", "cuda"))
    device = parser.parse_args().device
    baseline, _ = run(device, False)
    replay, receipt = run(device, True)
    assert len(replay) == len(baseline) == receipt["optimizer_steps"] == 6
    assert receipt["largest_parked_tensors"] == 4 and receipt["largest_parked_bytes"] == 6272
    matched = 0
    for one, two in zip(baseline, replay, strict=True):
        for a, b in zip(one, two, strict=True):
            assert a.dtype == b.dtype and a.shape == b.shape and torch.equal(bytes_view(a), bytes_view(b))
            matched += 1
    assert matched == 66
    print(json.dumps({"device": device, "torch": torch.__version__, "bitwise_matches": matched, **receipt}))
