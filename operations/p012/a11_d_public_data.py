"""Store D's shared training rows once and reference them from public evidence."""

import argparse
from contextlib import ExitStack
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import zipfile


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(2**20), b""):
            h.update(data)
    return h.hexdigest()


def pack(work, destination):
    stats = json.loads((work / "STATS.json").read_text())
    destination.mkdir(parents=True, exist_ok=False)
    inventory = {"d0_stats_sha256": digest(work / "STATS.json"), "tasks": {}}
    for task, details in stats["tasks"].items():
        files = {}
        if details["top"]:
            name = f"p{details['top']}_k1.jsonl"
            files["first"] = name
        if "p8192_k2.jsonl" in details["files"]:
            files["second"] = "p8192_k2.jsonl"
        archive = {}
        for order, name in files.items():
            src = work / task / name
            if digest(src) != details["files"][name]["sha256"]:
                raise ValueError("D training file changed")
            dst = destination / f"{task}_{order}.jsonl.gz"
            rows = 0
            with (
                src.open("rb") as inp,
                dst.open("xb") as file,
                gzip.GzipFile(filename="", mode="wb", fileobj=file, mtime=0, compresslevel=7) as out,
            ):
                for i, line in enumerate(inp):
                    if order == "first" or i % 2 == 1:
                        out.write(line)
                        rows += 1
            archive[order] = {
                "path": dst.name,
                "sha256": digest(dst),
                "bytes": dst.stat().st_size,
                "rows": rows,
            }
        inventory["tasks"][task] = {"streams": archive, "training_files": details["files"]}
    (destination / "INDEX.json").write_text(json.dumps(inventory, indent=2) + "\n")


def materialize(shared, task, name, destination):
    spec = json.loads((shared / "INDEX.json").read_text())["tasks"][task]
    entry = spec["training_files"][name]
    count, k = map(int, name.removesuffix(".jsonl")[1:].split("_k"))
    with ExitStack() as ctx:
        streams = []
        for order in ("first", "second") if k == 2 else ("first",):
            item = spec["streams"][order]
            path = shared / item["path"]
            if digest(path) != item["sha256"]:
                raise ValueError("Shared data digest mismatch")
            streams.append(ctx.enter_context(gzip.open(path, "rb")))
        out = ctx.enter_context(destination.open("xb"))
        h = hashlib.sha256()
        for _ in range(count):
            for stream in streams:
                line = stream.readline()
                if not line.endswith(b"\n"):
                    raise ValueError("Incomplete shared stream")
                out.write(line)
                h.update(line)
        if count * k != entry["rows"] or h.hexdigest() != entry["sha256"]:
            raise ValueError("Materialized file differs from frozen D0 data")


def endpoint(private_zip, shared, task, name, public_zip):
    index = json.loads((shared / "INDEX.json").read_text())
    binding = index["tasks"][task]["training_files"][name]
    key = "training/inputs/examples.jsonl"
    with zipfile.ZipFile(private_zip) as src, zipfile.ZipFile(public_zip, "x", zipfile.ZIP_DEFLATED) as dest:
        if src.namelist().count(key) != 1:
            raise ValueError("Expected one training input")
        with src.open(key) as inp:
            h = hashlib.sha256()
            count = 0
            for row in inp:
                h.update(row)
                count += 1
            if count != binding["rows"] or h.hexdigest() != binding["sha256"]:
                raise ValueError("Endpoint data binding mismatch")
        for info in src.infolist():
            if info.filename == key:
                continue
            with src.open(info) as inp, dest.open(info, "w") as out:
                shutil.copyfileobj(inp, out)
        dest.writestr(
            "training/inputs/SHARED_DATA.json",
            json.dumps(
                {
                    "dataset": task + "/" + name,
                    "shared_directory": "reports/p012_20261111/amendment11_d0_data_v1",
                    "shared_index_sha256": digest(shared / "INDEX.json"),
                    "d0_stats_sha256": index["d0_stats_sha256"],
                    **binding,
                },
                indent=2,
            )
            + "\n",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command, names, fn in (
        ("pack", ("work", "destination"), pack),
        ("materialize", ("shared", "task", "name", "destination"), materialize),
        ("endpoint", ("private_zip", "shared", "task", "name", "public_zip"), endpoint),
    ):
        sub = commands.add_parser(command)
        for name in names:
            sub.add_argument(name, type=str if name in ("name", "task") else Path)
        sub.set_defaults(fn=fn)
    options = vars(parser.parse_args())
    options.pop("command")
    options.pop("fn")(**options)
