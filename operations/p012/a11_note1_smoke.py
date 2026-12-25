"""Exact step-one loss checks for original C1 fits. No weights or data are read."""
from __future__ import annotations

import argparse
from decimal import Decimal
from functools import wraps
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import stat
from zipfile import BadZipFile, ZipFile

from experiments.p012 import a11_addendum9 as tr

B2 = Path(__file__).resolve().parents[2] / tr.REPORT / "amendment11_addendum9_review_b_v2/CHECKS.json"
CHECKS = "8e6f5682bb902a090c0ebcb668cea24d2050fc6c48575053a3e41d366f195ed9"
SCIENCE = "045c27ce9eb8794df9bc498198eb8d8eadd26226"
LAUNCHER = "fbcc513b3c21900a6d84c13f88b3fd6ded96d1a73b7f835e3dc94c2bf68dbdc7"
STATUS, MANIFEST, SMOKE, STATE = "STATUS.json", "MANIFEST.json", "SMOKE.json", "checkpoint/trainer_state.json"
MEMBERS = (STATUS, MANIFEST, SMOKE, STATE)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def read(path):
    require(stat.S_ISREG(path.lstat().st_mode), "Missing or aliased C1 evidence")
    return path.read_bytes()


def clean_errors(check):
    """Do not send host filenames or untrusted evidence keys to the caller."""
    @wraps(check)
    def verify(*args, **kwargs):
        try:
            return check(*args, **kwargs)
        except (OSError, BadZipFile, KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Missing or invalid C1 evidence ({type(exc).__name__})") from None
    return verify


def registry():
    raw = read(B2)
    require(digest(raw) == CHECKS, "Unrecognized C1 registration")
    registered = {}
    for spec in json.loads(raw):
        spec.pop("historical_manifest_sha256")
        name = spec["run_id"]
        registered[name] = registered[name[:-1] + "2"] = spec
    return registered


def group(spec):
    # L and R are registered on the same p512_k1 bytes. Group by the
    # registration so a corrupt manifest cannot escape this comparison.
    return spec["model"], spec["task"], spec["draw"], spec["data"]["sha256"]


def record(run, spec, files, bound_manifest=None):
    status = json.loads(files[STATUS])
    require(status == dict(run_id=run, success=True) and status["success"] is True, "Unsuccessful C1 fit")
    manifest = json.loads(files[MANIFEST])
    require(manifest["run_id"] == run and manifest["c1"] == spec and manifest["control_only"] is False
            and manifest["code_commit"] == SCIENCE and manifest["launcher_sha256"] == LAUNCHER
            and manifest["protocol"] == tr.PROTOCOL and manifest["package_a_sha256"] == tr.DATA_SHA
            and manifest["config"] == spec["config"] and manifest["cell"] == spec["cell"]
            and manifest["dataset"] == spec["data"] and manifest["dose"] == spec["dose"]
            and manifest["deterministic_torch"] is True and manifest["deterministic_cudnn"] is True
            and manifest["deterministic_env"] == tr.DETERMINISTIC_ENV, "C1 registration mismatch: " + run)
    if bound_manifest is not None:
        require(bound_manifest == manifest["native_manifest_sha256"], "Unbound original C1 manifest")
    # Parse the logged decimals without floating-point rounding. The historical
    # tolerance for S1 does not apply to any comparison between C1 fits.
    smoke = json.loads(files[SMOKE], parse_float=Decimal)
    state = json.loads(files[STATE], parse_float=Decimal)
    count = spec["dose"]["expected_updates"]
    require(state["max_steps"] == count, "Incorrect C1 training horizon")
    value = tr.losses(state, count)[0]
    require(type(value) is Decimal and value.is_finite() and value >= 0
            and type(smoke["observed"]) is Decimal and smoke["observed"] == value,
            "C1 SMOKE and trainer_state first loss disagree: " + run)
    ref = spec["s1_first_loss"]
    require(smoke["tolerance"] == tr.TOLERANCE and (
        (ref is None and smoke["s1"] is None and smoke["passed"] is None)
        or (ref is not None and smoke["s1"] == Decimal(str(ref)) and smoke["passed"] is True
            and abs(value - smoke["s1"]) <= tr.TOLERANCE)), "C1 historical S1 check failed: " + run)
    return dict(run=run, arm=spec["cell"], lr=spec["lr"], first_loss=str(value),
                manifest_sha256=bound_manifest or digest(files[MANIFEST]),
                trainer_state_sha256=digest(files[STATE]), smoke_sha256=digest(files[SMOKE]))


def compare(rows, registered, minimum):
    require(len(rows) >= max(minimum, 1), "Too few completed original C1 fits")
    unique = set()
    groups = {}
    for row in sorted(rows, key=lambda r: r["run"]):
        spec = registered[row["run"]]
        require(spec["run_id"] not in unique, "Duplicate successful C1 fit")
        unique.add(spec["run_id"])
        peers = groups.setdefault(group(spec), [])
        if peers and Decimal(row["first_loss"]) != Decimal(peers[0]["first_loss"]):
            raise ValueError(f"C1 step-one loss mismatch: {peers[0]['run']}={peers[0]['first_loss']}, "
                             f"{row['run']}={row['first_loss']}")
        peers.append(row)
    result = [dict(model=m, task=t, draw=d, data_sha256=h, first_loss=peers[0]["first_loss"], runs=peers)
              for (m,t,d,h), peers in sorted(groups.items())]
    return dict(passed=True, fits=len(rows), groups=result, comparisons=len(rows)-len(groups),
                code_commit=SCIENCE, checks_sha256=CHECKS)


@clean_errors
def verify_host(root: Path, run: str | None = None, minimum: int = 0) -> dict:
    """On completion pass run to scan only the matching model, draw and data.

    Without run, scan every original fit. Controls, intermediate copies and
    reconstruction jobs are outside the registered directory allowlist.
    """
    registered = registry()
    require(run is None or run in registered, "Unregistered C1 run")
    rows = []
    for folder in (root / "training").iterdir():
        name = folder.name
        if name not in registered:
            continue
        spec = registered[name]
        if run and group(spec) != group(registered[run]):
            continue
        require(stat.S_ISDIR(folder.lstat().st_mode), "Aliased original C1 run")
        status = read(folder / STATUS)
        parsed = json.loads(status)
        if parsed == dict(run_id=name, success=False) and parsed["success"] is False:
            continue
        require(stat.S_ISDIR((folder / "checkpoint").lstat().st_mode), "Aliased C1 checkpoint")
        files = {STATUS: status, **{k: read(folder / k) for k in (MANIFEST, SMOKE, STATE)}}
        rows.append(record(name, spec, files))
    require(run is None or any(r["run"] == run for r in rows), "Missing completed C1 fit")
    return compare(rows, registered, minimum)


@clean_errors
def verify_published(base: Path, minimum: int = 0) -> dict:
    """Replay exactly one bound final endpoint per published original fit."""
    registered = registry()
    rows = []
    archives = {p.stem: p for p in (base / "evidence").glob("a11_c1_det_*.zip")}
    bindings = {p.stem: p for p in (base / "bindings").glob("a11_c1_det_*.json")}
    for name in sorted(archives.keys() | bindings.keys()):
        run = name.removesuffix("_retry")
        if run not in registered:
            source, _, step = run.rpartition("_step")
            require(source in registered and registered[source]["cell"] == "R" and step in ("128","256","512"),
                    "Unregistered published C1 fit")
            continue
        require(name in bindings and name in archives, "Incomplete C1 binding")
        sig = json.loads(read(bindings[name]))
        blob = read(archives[name])
        require(sig["run"] == run and sig["name"] == name and sig["code_commit"] == SCIENCE
                and sig["protocol"] == tr.PROTOCOL
                and sig["zip_bytes"] == len(blob) and sig["zip_sha256"] == digest(blob), "C1 archive mismatch")
        with ZipFile(BytesIO(blob)) as archive:
            require(len(archive.namelist()) == len(set(archive.namelist())), "Duplicate archive member")
            files = {k: archive.read("training/" + k) for k in MEMBERS}
        require(all(sig["members_sha256"]["training/" + k] == digest(v) for k,v in files.items()),
                "C1 training evidence digest mismatch")
        rows.append(record(run, registered[run], files, sig["training_manifest_sha256"]))
    return compare(rows, registered, minimum)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("host", "published"))
    parser.add_argument("path", type=Path)
    parser.add_argument("--run")
    parser.add_argument("--minimum", type=int, default=0)
    args = parser.parse_args()
    if args.mode == "published":
        require(args.run is None, "Use --run only with host")
        result = verify_published(args.path, args.minimum)
    else:
        result = verify_host(args.path, args.run, args.minimum)
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
