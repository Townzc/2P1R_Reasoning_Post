"""Replay the LogiQA CLI allowlist, B3 bindings and unchanged scorer on CPU."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import subprocess
import sys

from experiments.p012 import a11_l2 as reg, a11_logiqa as b3, a11_b4 as b4
from operations.p012.a11_addendum7_b4_review import equivalent_source, sources, write, MODULE, cell_args, DEVICES


def check(c):
    args = [sys.executable, "-B", "-m", MODULE, "check", *cell_args(c)]
    row = json.loads(subprocess.check_output(args))
    if row != c.check() or row["dose"]["expected_updates"] != {"L": 128, "P": 1024, "R": 1024,
                                                               "E4": 256, "E8": 512}[c.arm]:
        raise ValueError("Configuration or steps differ")
    return row


def packet_b():
    if sources() != b3.read(b4.REVIEW_B / "LOGIQA_SOURCES.json"):
        raise ValueError("B3 training sources changed")
    cells = list(reg.registered())
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(check, cells))
        alt = list(pool.map(check, (replace(c, device=0) for c in cells)))
        old = list(pool.map(check_b4, b4.registered()))
    if alt != [dict(row, physical_index=0) for row in rows]:
        raise ValueError("Unexpected device-dependent difference")
    if old != b3.read(b4.REVIEW_B / "LOGIQA_CHECKS.json")["checks"]:
        raise ValueError("Old B4 check changed")
    counts = Counter(c.block for c in cells)
    if counts != {"l2_1": 2, "l2_2": 4, "l2_3": 3, "l2_4": 9, "e2_logiqa": 2}:
        raise ValueError("Wrong L2 or E2 candidate set")
    write(reg.REVIEW, "CHECKS.json", {"counts": dict(counts), "maximum_l2_4": 3, "devices": DEVICES,
          "alternate_route_only_changes_physical_index": True, "unchanged_b4_checks": len(old),
          "source_comparison": equivalent_source(), "checks": rows})


def check_b4(c):
    return json.loads(subprocess.check_output([sys.executable, "-B", "-m", MODULE, "check", *cell_args(c)]))


if __name__ == "__main__":
    packet_b()
