"""The reconciliation against my own arithmetic, with Tinker's real response types.

    cd CHECKOUT && python -B probe_note2_bill.py OUTPUT.json
Random hourly bills go through the installed package's own JSON output, then through the packet's statement(). No network.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
import json
import math
from pathlib import Path
import random
import sys

sys.path[:0] = ["."]
from tinker.cli.commands.billing import BillingUsageOutput, CurrentCheckpointStorageUsageOutput
from tinker.types import BillingUsageResponse, CurrentCheckpointStorageUsageResponse
from operations.p012 import a11_addendum12_note2_bill as bill

H = timedelta(hours=1)
START = datetime(2026, 12, 25, 13, tzinfo=timezone.utc)
END = datetime(2027, 1, 4, 8, tzinfo=timezone.utc)                             # midnight Pacific
as_json = lambda x: json.loads(json.dumps(x), parse_float=D)                   # what the packet's cli() returns


def make(rng, hours, open_sessions, null=None):
    rows, mine, paid_storage = [], 0., 0.
    for h in range(hours):
        a = START+h*H
        for s in [f"s{k}" for k in range(rng.randint(1, 4))]+[x for x, since in open_sessions.items() if h >= since]+[None]:
            for kind in ("training", "sampling_prefill", "sampling_sample"):
                if kind == "sampling_prefill":
                    info = dict(type=kind, cached=rng.random() < .5, token_count=rng.randint(1, 10**6))
                else:
                    info = dict(type=kind, token_count=rng.randint(1, 10**7))
                fee = round(rng.uniform(0, 3), 9)
                rows.append(dict(bucket_start=a, bucket_end=a+H, session_id=s, base_model="m", estimated_cost_usd=fee, event_info=info))
                mine += fee if s not in open_sessions else 0
        rows.append(dict(bucket_start=a, bucket_end=a+H, session_id=rng.choice(["s0", *open_sessions]) if open_sessions else "s0", event_info=dict(type="checkpoint", count=3)))
        fee = round(rng.uniform(.001, .1), 9)
        rows.append(dict(bucket_start=a, bucket_end=a+H, estimated_cost_usd=fee, event_info=dict(type="storage", free=False, gigabyte_hours=5.5)))
        rows.append(dict(bucket_start=a, bucket_end=a+H, estimated_cost_usd=None, event_info=dict(type="storage", free=True, gigabyte_hours=1.5)))
        mine += fee
    if null:
        k = rng.choice([i for i, r in enumerate(rows) if r["event_info"]["type"] == null and not r["event_info"].get("free") and r.get("session_id") not in open_sessions])
        rows[k]["estimated_cost_usd"] = None
    rng.shuffle(rows)
    return rows, mine


rng, n, worst, refused = random.Random(4), 0, 0., {}
for _ in range(300):
    hours = rng.randint(2, 40)
    opened = {f"open{k}": rng.randrange(1, hours) for k in range(rng.choice((0, 1, 2)))}
    rows, mine = make(rng, hours, opened)
    monthly = [round(rng.uniform(0, 20), 6) for _ in range(rng.randint(1, 3))]
    usage = as_json(BillingUsageOutput(BillingUsageResponse(data=rows)).to_dict())
    store = as_json(CurrentCheckpointStorageUsageOutput(CurrentCheckpointStorageUsageResponse(effective_rate_usd_per_gigabyte_month=.1,
                    data=[dict(checkpoint_count=1, size_bytes=1, size_gigabytes=1., estimated_monthly_cost_usd=x) for x in monthly])).to_dict())
    settled = D(str(round(rng.uniform(100, 150), 6)))
    stop = START+hours*H
    got = bill.statement(usage, store, stop=stop, settled=settled, latest_closed=stop-H/2, opened={k: START+v*H for k, v in opened.items()}, sessions={k: [k] for k in opened})
    total = mine+sum(monthly)*((END-stop).total_seconds()/3600)/720
    worst = max(worst, abs(float(got["bill_usd"])-total), abs(float(got["difference_usd"])-(total-float(settled))))
    diff = total-float(settled)
    want = 288 if diff <= 1 else math.floor(289-diff)
    if want >= 0:
        assert bill.limit(got) == want, (diff, want, bill.limit(got)); n += 1
for kind in ("training", "sampling_sample", "sampling_prefill", "storage"):
    rows, _ = make(rng, 5, {}, null=kind)
    try:
        bill.statement(as_json(BillingUsageOutput(BillingUsageResponse(data=rows)).to_dict()), store, stop=START+5*H, settled=D(1), latest_closed=START+4*H, opened={}, sessions={})
        refused[kind] = "accepted"
    except bill.sp.SubprocessError:
        raise
    except Exception as e:
        refused[kind] = str(e)
assert bill.START == START and bill.END == END
out = dict(random_bills=300, limits_compared=n, largest_difference_usd=worst, one_unpriced_row=refused)
Path(sys.argv[1]).write_text(json.dumps(out, indent=1)+"\n")
print(json.dumps(out, indent=1))
