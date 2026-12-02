"""CPU-only OMI-2 augmented pools and nested files for A11 section 2.3."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import random
from statistics import median

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from .data_pool import answer_correct, canonical_sources, ngrams, normalized, question_id
from .evaluation import last_boxed, prompt_text, sha256_file

REPORTS = Path("reports/p012_20261111")
TASKS = ("gsm8k", "math")
BUCKETS = 64
SIZES = (512, 4096, 8192, 16384, 65536)
COLUMNS = ["problem_source", "problem", "generated_solution", "expected_answer"]
INVENTORY = REPORTS / "c1/nvidia__OpenMathInstruct-2_FILES.json"
PROOF = REPORTS / "c5_lengths_v1/MANIFEST.json"


def read(path):
    return json.loads(path.read_text())


def save(path, value):
    with path.open("x") as f:
        json.dump(value, f, indent=2, ensure_ascii=False)
        f.write("\n")


def check(path, digest):
    if sha256_file(path) != digest:
        raise ValueError("Frozen input differs: " + path.name)


def inventory():
    check(INVENTORY, "daf6bd7cb58f09a3dbf2f0d55cde7fc9944960efebc858035d53afdc74fa07e6")
    return sorted(read(INVENTORY)["files"], key=lambda x: x["path"])


def partition(item, assets, work):
    # Processing original shard order again within each bucket preserves the
    # main-grid first-occurrence rule for normalized duplicate solutions.
    source = assets / "nvidia__OpenMathInstruct-2" / item["path"]
    check(source, item["sha256"])
    folder = work / source.stem
    folder.mkdir(parents=True, exist_ok=False)
    writers = {}
    counts = Counter()
    offset = 0
    try:
        for batch in pq.ParquetFile(source).iter_batches(columns=COLUMNS, batch_size=16384):
            tags = batch.column("problem_source")
            indices = pc.indices_nonzero(pc.is_in(tags, value_set=pa.array(["augmented_" + t for t in TASKS])))
            selected = pa.Table.from_batches([batch]).take(indices)
            keys = [normalized(s) for s in selected["problem"].to_pylist()]
            buckets = defaultdict(list)
            for i, key in enumerate(keys):
                buckets[hashlib.sha256(key.encode()).digest()[0] % BUCKETS].append(i)
            counts.update(selected["problem_source"].to_pylist())
            selected = selected.append_column("key", pa.array(keys, type=pa.string()))
            selected = selected.append_column("row", pa.array([offset + i for i in indices.to_pylist()], type=pa.int64()))
            for b, positions in buckets.items():
                rows = selected.take(positions)
                if b not in writers:
                    writers[b] = pq.ParquetWriter(folder / f"{b:02d}.parquet", rows.schema, compression="zstd")
                writers[b].write_table(rows)
            offset += batch.num_rows
    finally:
        for writer in writers.values():
            writer.close()
    save(folder / "PARTITION.json", {"source": item["path"], "source_sha256": item["sha256"],
                                    "rows": offset, "source_rows": dict(counts)})


def tokenizers(assets):
    from transformers import AutoTokenizer
    check(PROOF, "1f1408a09b9c31af6d295a9da7a94e701b7972bce05fd22971f908b2bef61168")
    result = {}
    for family, evidence in read(PROOF)["family_equivalence"].items():
        slug = evidence["members"][0]
        spec = read(REPORTS / "c1" / (slug + "_FILES.json"))
        for item in spec["files"]:
            if Path(item["path"]).name in {"tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "config.json"}:
                check(assets / slug / item["path"], item["sha256"])
        tok = AutoTokenizer.from_pretrained(assets / slug, local_files_only=True)
        template = Path(__file__).parent / "templates" / f"{family}.jinja"
        check(template, evidence["template_sha256"])
        tok.chat_template = template.read_text()
        tok.backend_tokenizer.no_truncation()
        tok.backend_tokenizer.no_padding()
        result[family] = (tok, evidence["assistant_suffix"])
    return result


def lengths(toks, problems, candidates):
    # LF encodes the source and target separately. The suffix and the
    # base/Instruct family equivalence are the reviewed C5 template proof.
    full, target = {}, {}
    for family, (tok, suffix) in toks.items():
        prompts = [tok.apply_chat_template([{"role": "user", "content": prompt_text(problem, "omi2")}],
                   tokenize=False, add_generation_prompt=True) for problem in problems]
        prefix = {key: len(v.ids) for key, v in zip(problems, tok.backend_tokenizer.encode_batch(
                    prompts, add_special_tokens=False), strict=True)}
        responses = [row["solution"] + suffix for row in candidates]
        target[family] = [len(v.ids) for v in tok.backend_tokenizer.encode_batch(responses, add_special_tokens=False)]
        full[family] = [prefix[row["raw_problem"]] + n for row, n in zip(candidates, target[family], strict=True)]
    return full, target


def configure(assets, frozen):
    global TOKS, FILTERS
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    TOKS = tokenizers(assets)
    canonical, _ = canonical_sources(assets, REPORTS / "c1")
    check(frozen / "MANIFEST.json", "c9e9916f23164e6977959c0686ca51389863ac651ed10e22eabc55533ab9e8a9")
    FILTERS = {}
    for task, field, n in (("gsm8k", "question", 1319), ("math", "problem", 5000)):
        keys = [normalized(x[field]) for x in canonical[task]["test"]]
        if len(keys) != n:
            raise ValueError("Test split size mismatch")
        order = frozen / task / "PARENT_ORDER.json"
        check(order, read(frozen / "MANIFEST.json")["tasks"][task]["parent_order_sha256"])
        parent = read(order)
        FILTERS[task] = set(keys), set().union(*(ngrams(k) for k in keys)), set(parent["full_eligible_order"]) | set(parent["holdout500"])


def filter_bucket(b, work):
    groups = defaultdict(list)
    for item in inventory():
        folder = work / Path(item["path"]).stem
        if read(folder / "PARTITION.json")["source_sha256"] != item["sha256"]:
            raise ValueError("Incomplete input")
        path = folder / f"{b:02d}.parquet"
        if path.exists():
            for part in pq.ParquetFile(path).iter_batches(batch_size=512):
                for row in part.to_pylist():
                    key = row.pop("key")
                    task = row.pop("problem_source").removeprefix("augmented_")
                    groups[task, key].append((item["path"], row))
    counts = {t: Counter() for t in TASKS}
    pending = []
    dest = work / f"pool-{b:02d}.jsonl"
    with dest.open("x") as output:
        def finish_batch():
            candidates = [row for _, _, rows in pending for row in rows]
            if not candidates:
                return
            full, target = lengths(TOKS, dict.fromkeys(r["raw_problem"] for r in candidates), candidates)
            i = 0
            for task, key, rows in pending:
                usable = []
                for row in rows:
                    if any(v[i] > 4096 for v in full.values()):
                        counts[task]["over_length_solutions"] += 1
                    else:
                        row["training_tokens"] = {f: v[i] for f, v in full.items()}
                        row["supervised_tokens"] = {f: v[i] for f, v in target.items()}
                        usable.append(row)
                    i += 1
                counts[task]["usable_solutions"] += len(usable)
                if len(usable) < 2:
                    counts[task]["under_two_usable_questions"] += 1
                    continue
                counts[task]["eligible_questions"] += 1
                usable.sort(key=lambda r: r["solution_hash"])
                random.Random(int(hashlib.sha256((key + "p012d").encode()).hexdigest(), 16)).shuffle(usable)
                output.write(json.dumps([task, key, usable[:2]], ensure_ascii=False) + "\n")

        for (task, key), occurrences in groups.items():
            stat = counts[task]
            stat["source_rows"] += len(occurrences)
            stat["distinct_questions"] += 1
            tests, thirteen, excluded = FILTERS[task]
            parent_id = question_id(task, key)
            reason = ("exact_test" if key in tests else "13gram_test" if ngrams(key) & thirteen else
                      "main_pool_or_holdout" if parent_id in excluded else None)
            if reason:
                stat[reason + "_questions"] += 1
                stat[reason + "_rows"] += len(occurrences)
                continue
            distinct = {}
            problem = occurrences[0][1]["problem"]
            for shard, record in occurrences:
                solution, gold = record["generated_solution"], str(record["expected_answer"])
                if not answer_correct(last_boxed(solution), gold):
                    stat["incorrect_or_missing_box_solutions"] += 1
                    continue
                h = hashlib.sha256(normalized(solution).encode()).hexdigest()
                if h in distinct:
                    stat["duplicate_solutions"] += 1
                    continue
                distinct[h] = {"parent_id": parent_id, "solution_hash": h, "task": task,
                    "raw_problem": problem, "problem": prompt_text(problem, "omi2"), "solution": solution,
                    "gold": gold, "provenance": {"shard": shard, "source_row": record["row"]}}
            if not distinct:
                stat["under_two_usable_questions"] += 1
                continue
            pending.append((task, key, list(distinct.values())))
            if len(pending) >= 48:
                finish_batch()
                pending.clear()
        finish_batch()
    save(work / f"counts-{b:02d}.json", counts)


def emit_files(work, frozen, assets):
    toks = tokenizers(assets)
    stats = {}
    # Index byte offsets so only the selected solutions need reside in memory.
    for task in TASKS:
        totals = Counter()
        index = {}
        for b in range(BUCKETS):
            totals.update(read(work / f"counts-{b:02d}.json")[task])
            with (work / f"pool-{b:02d}.jsonl").open("rb") as stream:
                while True:
                    pos = stream.tell()
                    line = stream.readline()
                    if not line:
                        break
                    t, key, _ = json.loads(line)
                    if t == task:
                        if key in index:
                            raise ValueError("Question appears in more than one bucket")
                        index[key] = (b, pos)
        if len(index) != totals["eligible_questions"]:
            raise ValueError("Pool count mismatch")
        rows_before = sum(read(work / Path(item["path"]).stem / "PARTITION.json")["source_rows"].get("augmented_" + task, 0)
                          for item in inventory())
        rejected = ("exact_test", "13gram_test", "main_pool_or_holdout")
        removed_rows = sum(totals[k + "_rows"] for k in rejected)
        removed_questions = sum(totals[k + "_questions"] for k in rejected)
        if (totals["source_rows"] != removed_rows + totals["incorrect_or_missing_box_solutions"]
                + totals["duplicate_solutions"] + totals["over_length_solutions"] + totals["usable_solutions"]
                or totals["distinct_questions"] != removed_questions + totals["under_two_usable_questions"] + len(index)):
            raise ValueError("Filter counts do not reconcile")
        if totals["source_rows"] != rows_before:
            raise ValueError("Partition lost source rows")
        top = min(65536, 1 << (len(index).bit_length()-1)) if index else 0
        keys = sorted(index)
        random.Random(20261202).shuffle(keys)
        report = {"counts": dict(totals), "top": top, "trainable": top >= 16384, "files": {}}
        main_p = frozen / task / "P.jsonl"
        check(main_p, read(frozen / "MANIFEST.json")["tasks"][task]["files"]["P.jsonl"]["sha256"])
        base = [json.loads(line) for line in main_p.open()]
        report["main_P_supervised_token_median"] = {f: median(len(enc.ids) for enc in tok.backend_tokenizer.encode_batch(
            [r["solution"] + suffix for r in base], add_special_tokens=False)) for f, (tok, suffix) in toks.items()}
        folder = work / task
        folder.mkdir()
        handles = [(work / f"pool-{b:02d}.jsonl").open("rb") for b in range(BUCKETS)]
        try:
            for size, k in [(n, 1) for n in sorted(set(SIZES) | {top}) if 0 < n <= top] + (
                    [(8192, 2)] if task == "gsm8k" and top >= 8192 else []):
                path = folder / f"p{size}_k{k}.jsonl"
                token_counts = {f: [] for f in toks}
                with path.open("x") as out:
                    for key in keys[:size]:
                        b, pos = index[key]
                        handles[b].seek(pos)
                        t, actual_key, pair = json.loads(handles[b].readline())
                        if (t, actual_key) != (task, key) or len(pair) != 2:
                            raise ValueError("Pool index mismatch")
                        for row in pair[:k]:
                            for family, n in row["supervised_tokens"].items():
                                token_counts[family].append(n)
                            out.write(json.dumps(row, ensure_ascii=False) + "\n")
                report["files"][path.name] = {"rows": size*k, "sha256": sha256_file(path),
                    "supervised_token_median": {f: median(v) for f, v in token_counts.items()}}
        finally:
            for handle in handles:
                handle.close()
        stats[task] = report
    save(work / "STATS.json", {"inventory_sha256": sha256_file(INVENTORY),
         "builder_sha256": sha256_file(Path(__file__)), "tasks": stats})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("partition", "filter", "freeze"))
    for name in ("assets", "frozen", "work"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--workers", type=int, default=8)
    a = p.parse_args()
    os.umask(0o077)
    if a.stage == "partition":
        a.work.mkdir(parents=True, exist_ok=False)
        with ProcessPoolExecutor(a.workers) as pool:
            list(pool.map(partial(partition, assets=a.assets, work=a.work), inventory()))
    elif a.stage == "filter":
        with ProcessPoolExecutor(a.workers, initializer=configure, initargs=(a.assets, a.frozen)) as pool:
            list(pool.map(partial(filter_bucket, work=a.work), range(BUCKETS)))
    else:
        emit_files(a.work, a.frozen, a.assets)


if __name__ == "__main__":
    main()
