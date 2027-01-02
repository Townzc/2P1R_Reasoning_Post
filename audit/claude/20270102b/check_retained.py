"""Compare the retained weights and generation streams after the January move with the December inventory.

python check_retained.py CHECKOUT
"""
import json, sys
from pathlib import Path

base = Path(sys.argv[1])/"reports/p012_20261111/amendment11_addendum9_results_v1/verification"
old = json.loads((base/"RELOCATION_20261229/RESUMPTION.json").read_bytes())["retention"]
new = json.loads((base/"RELOCATION_20270102/RETAINED.json").read_bytes())
out = {k: v == old["inventory"]["protected"][k] for k, v in new["matched"].items()}
for k, v in new["shard_checks"].items():
    o = old["full_content_matches"][k]
    out["weights on "+k] = (v["bytes"], v["checkpoints"], v["content_sha256"], v["matched"]) == (o["bytes"], o["checkpoints"], o["ordered_shard_digests_sha256"], o["shards"])
out["total bytes"] = new["total_bytes"] == old["inventory"]["bytes"]
out["passed"] = all(out.values()) and len(new["matched"]) == 3 and len(new["shard_checks"]) == 2
print(json.dumps(out, indent=1))
