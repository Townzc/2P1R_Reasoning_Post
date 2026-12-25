"""Descriptive measurements, distinct from C1 selection. Release before model retirement."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import re
import stat
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from experiments.p012 import a11_addendum9 as tr, a11_note1_eval as ne
from experiments.p012.evaluation import sha256_file
from operations.p012 import a11_addendum9_evidence as ev
from operations.p012.a11_addendum9_evidence import require, encode, blob, sha, publish, directory, safe_name

REVIEW = tr.REPORT / "amendment11_addendum9_review_b_v3"
SCIENCE = "045c27ce9eb8794df9bc498198eb8d8eadd26226"
KEYS = dict(a="omi2", b="li_release_math", c="custom")


def pre_note():
    return tr.read(REVIEW/"BEFORE_NOTE.json")["pre_note_endpoints"]


def is_m3(req):
    return (req["task"] == "math" and req.get("lr") == 3e-6 and
            req["epoch"] == (16 if req["arm"] == "R" else 2))


def shards(folder):
    return {p.name: sha256_file(p) for p in sorted(folder.glob("*.safetensors"))
            if not p.is_symlink() and ev.SHARD.fullmatch(p.name)}


def original(root, name, run):
    if run:
        ref = tr.read(root/"training"/run/"CHECKPOINT_FILES.json")
        expected = {e["path"]: e["sha256"] for e in ref if ev.SHARD.fullmatch(e["path"])}
        require(expected, "Missing archived weight digests")
        if name in pre_note():
            require(pre_note()[name]["original_shards"] == expected, "Original weight digest mismatch")
        return expected
    return {}


def public_eval(folder, key, name, expected, files, prefix):
    """Keep scores, sampling seeds and commitments to the private generation, without answers."""
    gen, scores = folder/"generation", folder/"scores"
    raw, labels = gen/"raw.jsonl", scores/"labels.jsonl"
    m = tr.read(gen/"MANIFEST.json")
    s = tr.read(scores/"MANIFEST.json")
    done = tr.read(gen/"GENERATION_COMPLETE.json")
    summary = tr.read(scores/"SUMMARY.json")
    cfg = m["config"]
    sampled = key == "sampled"
    require(sha256_file(raw) == s["raw_sha256"] == done["raw_sha256"] and
            sha256_file(labels) == s["labels_sha256"] and s["generation_manifest_sha256"] ==
            sha256_file(gen/"MANIFEST.json") and m["input_sha256"] == s["input_sha256"] ==
            sha256_file(folder/"inputs.jsonl"), "Measurement score chain mismatch")
    require(m["prompt_key"] == name and m["prompt_template"] == ne.PROMPTS[name] and
            cfg["n"] == 1 and cfg["protocol"] == "omi2" and cfg["temperature"] == (.7 if sampled else 0)
            and cfg["max_tokens"] == 4096 and m["source_sha256"] == sha256_file(Path(ne.__file__)),
            "Measurement generation drift")
    order = [json.loads(line)["id"] for line in (folder/"inputs.jsonl").read_bytes().splitlines()]
    require(len(order) == len(set(order)) == done["requests"] == done["draws"] == expected, "Wrong dose")
    compact, points = BytesIO(), {}
    with raw.open("rb") as a, labels.open("rb") as b:
        for i,(uid, answer, label) in enumerate(zip(order,a,b,strict=True)):
            x, y = json.loads(answer), json.loads(label)
            require(x["id"] == y["id"] == uid and x["draw"] == y["draw"] == 0 and
                    type(y["correct"]) is bool, "Sample alignment failure")
            record = dict(id=uid, correct=y["correct"], response_sha256=sha(answer), label_sha256=sha(label))
            if sampled:
                require(x["question_position"] == i and x["sampling_seed"] == 20261203+i, "M3 seed mismatch")
                record.update(seed=x["sampling_seed"])
            compact.write(encode(record))
            points[uid] = int(y["correct"])
    require(sum(points.values())/expected == summary["accuracy"], "Incorrect endpoint total")
    files[prefix+"/answers.jsonl"] = compact.getvalue()
    files[prefix+"/binding.json"] = encode(dict(input_sha256=m["input_sha256"], prompt=name,
        generation_sha256=sha256_file(gen/"MANIFEST.json"), raw_sha256=s["raw_sha256"],
        labels_sha256=s["labels_sha256"], score_sha256=sha256_file(scores/"MANIFEST.json"),
        prompt_ids_sha256=m["ordered_prompt_ids_sha256"], code_commit=m["code_commit"],
        scorer_sha256=s["scorer_sha256"], code_sha256=m["source_sha256"],
        temperature=cfg["temperature"], correct=sum(points.values()), questions=expected))
    return points


def pack(root, name, measured, replay=None):
    from operations.p012.a11_note1_verify import verify_m1
    note = root/"note1"
    job = directory(note,"jobs",safe_name(name))
    out = directory(root,"evaluations",name)
    sig = tr.read(root/"completed"/(name+".json"))
    req = tr.read(out/"REQUEST.json")
    run = sig["run"]
    source = ev.identity(req,name,run)
    require(sig["code_commit"] == SCIENCE and sig["name"] == name, "Wrong C1 source")
    require((replay is not None) == (name in pre_note()), "Wrong reconstruction scope")
    require((not run and not measured) or (run and original(root,name,run) == measured), "Changed shard")
    task, model = req["task"], req["model"]
    family = tr.FAMILIES[model]
    draws = (req["draw"],) if run else tr.DRAWS
    files = {}
    totals = verify_m1(job/"m1",REVIEW,family,task,draws,files)
    rows = [dict(task=task,model=model,draw=d,arm=req.get("arm","base"),lr=req.get("lr",0),
                 epoch=req["epoch"],identity="sha256_replay" if replay else "original",
                 m1=totals[d]) for d in draws]
    if run:
        rows[0].update(weights_sha256=measured, original_weights_sha256=original(root,name,run))
    if replay:
        require(replay["endpoints"][name]["weights_sha256"] == measured, "Reconstruction discrepancy")
        files["REBUILD.json"] = encode(replay)
    m2 = []
    if is_m3(req):
        sampled = public_eval(job/"m3"/"sampled","sampled","a",5000,files,"m3")
        require(tr.read(job/"m3"/"row.json")["sampled"] == sampled, "M3 score mismatch")
        m = tr.read(job/"m3"/"sampled/generation/MANIFEST.json")
        require(m["config"]["training_run_id"] == run and
                m["config"]["checkpoint_manifest_sha256"] == sig["checkpoint_manifest_sha256"],
                "M3 checkpoint mismatch")
        rows[0]["m3"] = sampled
    if not run:
        # The already released baseline supplies the unchanged validation condition a.
        base = out/"baseline.json"
        require(sha256_file(base) == sig["row_sha256"], "Wrong baseline")
        val = {"a":tr.read(base)["val_correct"]}
        for k in ("b","c"):
            val[k] = sum(public_eval(job/"m2_val"/k,k,k,500,files,"m2/"+k).values())
        winner = ne.select(val)
        test = tr.read(job/"m2_test"/"row.json")
        correct = public_eval(job/"m2_test"/"test","test",winner,ne.c1.COUNTS[task],files,"m2/test")
        require(test["validation_correct"] == val and test["selected"] == winner and test["greedy"] == correct,
                "Wrong validation selection")
        m2.append(dict(model=model,task=task,validation={KEYS[k]:v for k,v in val.items()},
                       selected=KEYS[winner],test_correct=sum(correct.values())))
    files["rows.json"] = encode(dict(rows=rows,m2_rows=m2))
    timing = {p.parent.name:tr.read(p)["wall_seconds"] for p in job.glob("*/TIMING.json")}
    files["timing.json"] = encode(timing)
    files["SOURCE.json"] = encode(dict(c1_request=req,c1_binding_sha256=sha256_file(root/"completed"/(name+".json")),
        c1_commit=SCIENCE, note_commit=(note/"B3.head").read_text().strip(), run=run, source=source))
    require(all(not ev.SENSITIVE.search(data) for data in files.values()), "Unsafe Note 1 release")
    stream = BytesIO()
    with ZipFile(stream,"w") as z:
        for key,data in sorted(files.items()):
            z.writestr(ZipInfo(key), data, compress_type=ZIP_DEFLATED, compresslevel=5)
    archive = stream.getvalue()
    binding = dict(name=name,run=run,code_commit=(note/"B3.head").read_text().strip(),
        c1_binding_sha256=sha256_file(root/"completed"/(name+".json")), row_file="rows.json",
        row_sha256=sha(files["rows.json"]), members_sha256={k:sha(v) for k,v in files.items()},
        zip_sha256=sha(archive),zip_bytes=len(archive))
    ev.check_zip(archive,binding)
    publish(note/"archive"/(name+".zip"),archive)
    publish(note/"ready"/(name+".json"),encode(binding))


def verify_packet(files, sig, c1):
    from operations.p012.a11_note1_verify import verify_m1_files
    name,run = sig["name"],c1["run"]
    require(name == c1["name"] and run == sig["run"] and sig["c1_binding_sha256"] == sha(encode(c1)),
            "C1 binding mismatch")
    src = json.loads(files["SOURCE.json"])
    require(src["note_commit"] == sig["code_commit"] and src["c1_commit"] == SCIENCE and
            src["c1_binding_sha256"] == sig["c1_binding_sha256"], "Measurement source mismatch")
    req = src["c1_request"]
    ev.identity(req,name,run)
    doc = json.loads(files["rows.json"])
    rows = doc["rows"]
    draws = (req["draw"],) if run else tr.DRAWS
    totals = verify_m1_files(files, REVIEW, tr.FAMILIES[req["model"]], req["task"], draws)
    for row,d in zip(rows,draws,strict=True):
        require((row["model"],row["task"],row["draw"],row["arm"],row["lr"],row["epoch"]) ==
                (req["model"],req["task"],d,req.get("arm","base"),req.get("lr",0),req["epoch"])
                and row["m1"] == totals[d], "M1 counts or coordinate changed")
        require(("m3" in row) == is_m3(req), "Missing or extra M3")
        if name in pre_note():
            require(row["identity"] == "sha256_replay" and row["weights_sha256"] ==
                    row["original_weights_sha256"] == pre_note()[name]["original_shards"] and
                    json.loads(files["REBUILD.json"])["endpoints"][name]["weights_sha256"] ==
                    row["weights_sha256"], "Unverified replay")
        else:
            require(row["identity"] == "original", "Wrong weight identity")
    require(len(doc["m2_rows"]) == int(not run), "Missing or extra M2")
    if is_m3(req):
        records=[json.loads(line) for line in files["m3/answers.jsonl"].splitlines()]
        require(len(records)==5000 and all(x["seed"]==20261203+i for i,x in enumerate(records))
                and {x["id"]:int(x["correct"]) for x in records} == rows[0]["m3"], "Wrong M3 labels")
    if not run:
        m2=doc["m2_rows"][0]
        counts={k:m2["validation"][v] for k,v in KEYS.items()}
        require(KEYS[ne.select(counts)]==m2["selected"],"Wrong M2 winner")
        for k in ("b","c","test"):
            labels=[json.loads(s)["correct"] for s in files["m2/"+k+"/answers.jsonl"].splitlines()]
            require(len(labels)==(ne.c1.COUNTS[req["task"]] if k=="test" else 500)
                    and sum(labels)==(m2["test_correct"] if k=="test" else counts[k]),"M2 score mismatch")
    return doc


def verify_ack(root, name, signal):
    ack = tr.read(root/"note1/acks"/(safe_name(name)+".json"))
    ready = tr.read(root/"note1/ready"/(name+".json"))
    require(ack["name"] == name and ack["zip_sha256"] == ready["zip_sha256"] and
            ack["row_sha256"] == ready["row_sha256"] and re.fullmatch("[a-f0-9]{40}",ack["commit"]) and
            ready["c1_binding_sha256"] == sha(encode(signal)) and
            ready["code_commit"] == (root/"note1/B3.head").read_text().strip(),
            "Missing or mismatched Note 1 acknowledgement")
    return ack


def acknowledge(root, name, commit, zip_sha, row_sha):
    safe_name(name)
    note = root/"note1"
    sig = tr.read(note/"ready"/(name+".json"))
    c1 = tr.read(root/"completed"/(name+".json"))
    require(sig["zip_sha256"] == zip_sha and sig["row_sha256"] == row_sha and
            re.fullmatch("[a-f0-9]{40}",commit) and sig["code_commit"] == (note/"B3.head").read_text().strip(),
            "Unverified measurement commit")
    archive = blob(note/"archive"/(name+".zip"))
    ev.check_zip(archive,sig)
    with ZipFile(BytesIO(archive)) as z:
        files={k:z.read(k) for k in z.namelist()}
    doc=verify_packet(files,sig,c1)
    for k,v in files.items():
        if k.startswith("m1/"):
            require(blob(note/"jobs"/name/k)==v, "Native M1 stream differs from release")
    ack=dict(name=name,commit=commit,zip_sha256=zip_sha,row_sha256=row_sha)
    dest=note/"acks"/(name+".json")
    if name in pre_note():
        # Only retire the newly reconstructed copies. No path in the original
        # training tree is a deletion candidate in this function.
        run=safe_name(c1["run"])
        folder=directory(root,"training","note1_replay",run,"checkpoint")
        expected=pre_note()[name]["original_shards"]
        require(original(root,name,run)==expected and doc["rows"][0]["weights_sha256"]==expected,
                "Reconstruction does not reproduce the original")
        intent=dest.with_suffix(".intent")
        actual=shards(folder)
        require((actual==expected or intent.exists()) and set(actual)<=set(expected) and
                all(expected[k]==v for k,v in actual.items()), "Unexpected replay weights")
        publish(intent,encode(ack))
        for key in actual:
            p=folder/key
            s=p.lstat()
            require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and sha256_file(p)==expected[key],
                    "Unsafe replay retirement")
            p.unlink()
        ev.syncdir(folder)
        ack.update(reconstructed_shards=expected, retired_bytes=tr.read(root/"receipts"/(name+".json"))["retired_bytes"])
    publish(dest,encode(ack))
    return verify_ack(root,name,c1)


if __name__=="__main__":
    os.umask(0o077)
    arg=argparse.ArgumentParser(description=__doc__)
    for k in ("name","commit","zip_sha","row_sha"):
        arg.add_argument(k)
    a=arg.parse_args()
    print(json.dumps(acknowledge(tr.ROOT,a.name,a.commit,a.zip_sha,a.row_sha)))
