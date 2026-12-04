"""Attach output token counts to public B3 choices using the retained generations."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

FIELDS = {"id", "draw", "gold", "strict_prediction", "recognition_category", "recognized_letter"}


def digest(path):
    h = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def attach(choices, raw, expected_raw_sha):
    lines = []
    raw_hash = sha256()
    seen = set()
    for choice_line, raw_line in zip(choices, raw, strict=True):
        choice, prediction = json.loads(choice_line), json.loads(raw_line)
        raw_hash.update(raw_line)
        key = (choice["id"], choice["draw"])
        tokens = prediction["token_ids"]
        finish = prediction["finish_reason"]
        if (set(choice) != FIELDS or key != (prediction["id"], prediction["draw"])
                or key in seen or key[1] != 0 or type(tokens) is not list
                or any(type(t) is not int or t < 0 for t in tokens) or len(tokens) > 4096
                or finish not in ("stop", "length") or (finish == "length") != (choice["recognition_category"] == "length_limit")
                or (finish == "length" and len(tokens) != 4096)):
            raise ValueError("B3 response ID, finish reason, or token count differs")
        seen.add(key)
        choice["output_tokens"] = len(tokens)
        lines.append((json.dumps(choice, separators=(",", ":")) + "\n").encode())
    if len(seen) != 1572 or raw_hash.hexdigest() != expected_raw_sha:
        raise ValueError("Incomplete B3 generations or mismatched original digest")
    return b"".join(lines)


def preserve(path, blob):
    if path.exists():
        if path.read_bytes() != blob:
            raise ValueError(f"Different earlier output at {path.name}")
    else:
        with path.open("xb") as f:
            f.write(blob)


def backfill(public, private, out):
    out.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for arm in ("L", "P", "R"):
        released, original = public / (arm + ".zip"), private / (arm + ".zip")
        meta = json.loads((public / (arm + ".json")).read_bytes())
        if (digest(released), digest(original)) != (meta["public_archive_sha256"], meta["private_archive_sha256"]):
            raise ValueError("Original endpoint archive binding differs")
        with ZipFile(released) as pub, ZipFile(original) as src:
            old = pub.read("evaluation/CHOICES.jsonl")
            if sha256(old).hexdigest() != meta["choices_sha256"]:
                raise ValueError("Historical public choices changed")
            with src.open("evaluation/raw.jsonl") as raw:
                rows = attach(io.BytesIO(old), raw, meta["private_raw_sha256"])
        filename = arm + "_choices.jsonl"
        preserve(out / filename, rows)
        manifest[arm] = {"file": filename, "rows": 1572, "choices_sha256": sha256(rows).hexdigest(),
                         "old_choices_sha256": meta["choices_sha256"], "private_raw_sha256": meta["private_raw_sha256"],
                         "original_public_archive_sha256": meta["public_archive_sha256"],
                         "original_private_archive_sha256": meta["private_archive_sha256"]}
    preserve(out / "TOKEN_MANIFEST.json", (json.dumps(manifest, indent=2) + "\n").encode())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("public", "private", "output"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    backfill(args.public, args.private, args.output)
