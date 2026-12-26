"""CPU-only checks for the reviewed one-question MATH heading policy."""
from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
import shlex
from zipfile import ZipFile

import pytest

from operations.p012 import a11_addendum9_heading_policy as hp, a11_addendum9_publish as pub
from tests.test_p012_a11_addendum9_evidence import stage, write, TIMING, PUSHED

ev = hp.ev
BASE = "base_llama_instruct_math"
RUN = ev.train.run_id("qwen_instruct", "math", 20261204, "L", 1e-6)
S2 = "a11_a10_s2_llama_instruct_math_20261203_main_p32_e2_lr1em06_s17_v1"
TEXT = "For Bob's password:\nFirst digit has ten choices."
KEY = hp.MEMBER
FILL = ev.encode(dict(id="other", draw=0, text="answer"))


def stream(text=TEXT, *, index=130, count=500, encode=ev.encode, **overrides):
    row = dict(id=hp.UID, draw=0, text=text, token_ids=[1, 2])
    row.update(overrides)
    return FILL * index + encode(row) + FILL * (count-index-1)


def confirm(raw, name=RUN):
    return hp.inspect(name, {KEY: raw, "row.json": b"{}"})


@pytest.mark.parametrize("name", [RUN, RUN + "_retry", BASE, "base_qwen_instruct_math_retry", S2,
                                  RUN.replace("_l_lr", "_r_lr") + "_step512"])
def test_exact_context_and_bytes(name):
    text = 'π "quoted" \\ \nPaSSword  : first\nanother password: last'
    raw = stream(text)
    row = raw.splitlines()[130]
    r = confirm(raw, name)
    assert r["name"] == name and r["uid"] == hp.UID and r["index"] == 130 and r["draw"] == 0
    assert (r["stream_sha256"], r["row_sha256"], r["text_sha256"]) == (
        ev.sha(raw), ev.sha(row), ev.sha(text.encode()))
    assert r["scanner_sha256"] == ev.sha(Path(ev.__file__).read_bytes())
    assert r["policy_sha256"] == ev.sha(Path(hp.__file__).read_bytes())
    assert len(r["contexts"]) == 2 and r["contexts"][0]["spaces"] == 2
    for item in r["contexts"]:
        a, b = item["span"]
        assert text[a:b] == item["word"] + " "*item["spaces"] + ":"
        assert text[:a].endswith(item["before"]) and text[b:].startswith(item["after"])
    assert not hp.ORIGINAL.search(ev.encode(r))


def test_unflagged_unaffected():
    assert confirm(stream("mathematical answer"), "some_other_task") is None
    assert hp.inspect("other", {"x": b"ordinary"}) is None


@pytest.mark.parametrize("raw", [
    stream(index=129), stream(index=131), stream(count=501), stream(count=499), stream()[:-1],
    stream(id="math/other"), stream(draw=1), stream(draw=False), stream(draw=0.), stream(draw="0"),
    stream(encode=lambda x: b" " + ev.encode(x)), stream(encode=lambda x: b'{"id":"other",'+ev.encode(x)[1:]),
    stream(encode=lambda x: b'{"text":"password:"\n'), stream(encode=lambda x: ev.encode(x)[:-1]+b"\r\n"),
    stream(extra="password:"), stream(text="safe", extra="password:"), stream(text=["password:"]),
    stream(text="safe", obj={"text": "password:"}), stream(text=None, extra="password:"),
    stream(text="safe", password="x"), stream(text="password:" + " api_key:"),
    stream(text="password="), stream(text="Password  ="), stream(text="authorization:"),
    stream(text="password':"), stream(text="mypassword:"), stream(text="PASSWORD: access_token="),
    stream(text="password: \n /home/example/"), stream(text="password: password="),
    stream().replace(FILL, ev.encode(dict(id="other", draw=0, text="password:")), 1),
    stream("safe").replace(FILL, ev.encode(dict(id="other", draw=0, text="password:")), 1),
    stream(encode=lambda x: ev.encode(x).replace(b"Bob", b"B\\u006fb")),
])
def test_fail_closed_on_each_wrong_match(raw):
    with pytest.raises(ValueError):
        confirm(raw)


@pytest.mark.parametrize("name", ["other", RUN.replace("math", "gsm8k"), BASE + "_step512",
                                  S2.replace("_s2_", "_s1_"), RUN + "/invalid"])
def test_scope(name):
    with pytest.raises(ValueError):
        confirm(stream(), name)


@pytest.mark.parametrize("file", ["greedy/generation/raw.jsonl", "test/generation/raw.jsonl",
                                  "validation/scores/labels.jsonl", "row.json"])
def test_other_member_always_rejected(file):
    with pytest.raises(ValueError):
        hp.inspect(RUN, {KEY: stream(), file: stream()})


@pytest.mark.parametrize("suffix", [" abcdefghij12", " abcdefghij1é", " 中文测试加长文本共计12",
                                    " "*59+"abc1234567890", " "*48+"abc123456789",
                                    " 12345xyz-0123", " answer\npassword: a12345678901"])
def test_long_mixed_token(suffix):
    with pytest.raises(ValueError):
        confirm(stream("password:"+suffix))


@pytest.mark.parametrize("suffix", [" abcdefghij1", " abcdefghijklmnop", " 12345678901234",
                                    " "*60+"abcdefghij12", "\n123456 abcdef choices"])
def test_short_or_separate_or_outside_window(suffix):
    assert confirm(stream("password:"+suffix))


def test_exclusive_and_restored(monkeypatch):
    raw = stream()
    proof = confirm(raw)
    with pytest.raises(RuntimeError):
        with hp._decision(raw, proof):
            assert ev.SENSITIVE.search(raw) is None
            assert ev.SENSITIVE.search(raw + b" ") is not None
            with pytest.raises(ValueError):
                with hp._decision(raw, proof):
                    pytest.fail()
            raise RuntimeError
    assert ev.SENSITIVE is hp.ORIGINAL
    with pytest.raises(ValueError):
        with hp._decision(raw + b" ", proof):
            pytest.fail()
    monkeypatch.setattr(hp, "SCANNER", "0"*64)
    with pytest.raises(ValueError):
        confirm(raw)


def example(root, trained, text=TEXT):
    """Real native generation layer with synthetic answers and local dummy weight files."""
    req = dict(model="qwen_instruct" if trained else "llama_instruct", task="math", epoch=2 if trained else 0)
    run, mh, ch = None, None, None
    timing = dict(TIMING, code_commit=pub.SCIENCE)
    name = RUN if trained else BASE
    if trained:
        req.update(arm="L", draw=20261204, lr=1e-6, attempt=1)
        run = name
        work = root/"training"/run
        data = write(work/"inputs/examples.jsonl", {"problem": "placeholder"})
        spec = dict(model=req["model"], task="math", seed=17, lr=req["lr"], draw=req["draw"],
                    cell="L", data={"sha256": data}, is_control_pair=False)
        mh = write(work/"MANIFEST.json", dict(run_id=run, protocol=ev.train.PROTOCOL,
                   code_commit=pub.SCIENCE, c1=spec, package_a_sha256=ev.train.DATA_SHA, control_only=False))
        write(work/"SMOKE.json", dict(observed=.4, passed=True))
        write(work/"TIMING.json", timing)
        n = ev.train.grid_dose("L")["expected_updates"]
        write(work/"checkpoint/trainer_state.json", dict(global_step=n,
              log_history=[dict(step=i+1, loss=.4) for i in range(n)]))
        write(work/"STATUS.json", {"run_id": run, "success": True})
        for f in ["model.safetensors", "config.json", "tokenizer.json", "tokenizer_config.json"]:
            write(work/"checkpoint"/f, {})
        ch = write(work/"CHECKPOINT_FILES.json", ev.train.inventory(work/"checkpoint"))
    out = root/"evaluations"/name
    write(out/"REQUEST.json", req)
    write(out/"TIMING.json", timing)
    row = dict(req, val_correct=500)
    for part in (["validation", "greedy"] if trained else ["validation"]):
        totals = stage(out, "math", run, part, mh, ch, 1)
        if part == "greedy":
            row[part] = totals
        g = out/part/"generation"
        s = out/part/"scores"
        if part == "validation":
            for f in (out/part/"inputs.jsonl", s/"labels.jsonl", g/"raw.jsonl"):
                lines = f.read_bytes().splitlines(keepends=True)
                value = dict(json.loads(lines[130]), id=hp.UID)
                if f.name == "raw.jsonl":
                    value["text"] = text
                lines[130] = ev.encode(value)
                f.write_bytes(b"".join(lines))
        raw = ev.sha256_file(g/"raw.jsonl")
        inputs = ev.sha256_file(out/part/"inputs.jsonl")
        common = dict(input_sha256=inputs, code_commit=pub.SCIENCE)
        digest = write(g/"MANIFEST.json", dict(ev.train.read(g/"MANIFEST.json"), **common))
        write(s/"MANIFEST.json", dict(**common, raw_sha256=raw, generation_manifest_sha256=digest,
                                      labels_sha256=ev.sha256_file(s/"labels.jsonl")))
        write(g/"GENERATION_COMPLETE.json", dict(requests=len(totals), draws=len(totals), raw_sha256=raw))
    write(out/("row.json" if run else "baseline.json"), row)
    return out, run


@pytest.mark.parametrize("trained", [False, True])
def test_full_native_package_publish_and_retirement(tmp_path, monkeypatch, trained):
    root = tmp_path/"host"
    out, run = example(root, trained)
    name = out.name
    native = (out/KEY).read_bytes()
    package, members, endpoint = ev.package, ev.members, pub.publish_endpoint
    with pytest.raises(ValueError, match="Potential private material"):
        ev.package(root, out, run)
    with hp.packager():
        sig = ev.package(root, out, run)
        assert ev.package(root, out, run) == sig
    assert ev.members is members and ev.package is package and ev.SENSITIVE is hp.ORIGINAL
    assert (out/KEY).read_bytes() == native
    packet = (root/"archive"/(name+".zip")).read_bytes()
    record, raw = hp.verify_archive(packet, sig)
    assert raw.splitlines()[130] in ZipFile(BytesIO(packet)).read(KEY)
    proof = root/"heading_records"/(name+".json")
    assert proof.read_bytes() == ev.encode(record) == ev.encode(confirm(raw, name))
    args = root, name, PUSHED, sig["zip_sha256"], sig["row_sha256"]
    with pytest.raises(ValueError):
        hp.verify_archive(packet+b"x", sig)
    with pytest.raises(ValueError):
        hp.retire(*args[:-1], "f"*64)
    proof.write_bytes(b"{}")
    with pytest.raises(ValueError):
        hp.retire(*args)
    published = []
    def remote(cmd):
        if cmd.startswith("cat "):
            return (root/cmd[4:]).read_bytes()
        argv = shlex.split(cmd)
        assert argv[6:9] == [hp.MODULE, "retire", name]
        with hp._binding(ev, "SENSITIVE", hp.ORIGINAL):  # Separate host interpreter in production.
            return ev.encode(hp.retire(root, *argv[8:]))
    def release(files, subject):
        published.append(files)
        return PUSHED
    def verified(repo, commit, archive, row, signal):
        assert Path(archive).read_bytes() == packet and ev.sha(Path(row).read_bytes()) == sig["row_sha256"]
        return dict(name=name, run=run, commit=commit, zip_sha256=sig["zip_sha256"], row_sha256=sig["row_sha256"])
    monkeypatch.setattr(pub, "remote", remote)
    monkeypatch.setattr(pub, "release", release)
    monkeypatch.setattr(pub, "git", lambda *a: PUSHED)
    monkeypatch.setattr(pub, "BASE", tmp_path/"results")
    monkeypatch.setattr(pub, "HERE", tmp_path/"local")
    monkeypatch.setattr(ev, "verify_public", verified)
    pub.HERE.mkdir()
    (pub.HERE/"note1.active").touch()
    with hp.publisher(pub):
        with pytest.raises(ValueError):
            pub.publish_endpoint(name)
        assert not published
        proof.write_bytes(ev.encode(record))
        pub.publish_endpoint(name)
        public = pub.BASE/"verification"/"heading_records"/proof.name
        assert public in published[0] and public.read_bytes() == proof.read_bytes()
        if trained:
            weight = root/"training"/run/"checkpoint/model.safetensors"
            assert weight.exists() and not (pub.HERE/"published"/proof.name).exists()
            write(pub.HERE/"note1_acks"/proof.name, {})
            pub.publish_endpoint(name)
            assert not weight.exists()
            receipt = pub.BASE/"retirements"/proof.name
            assert receipt.read_bytes() == (root/"receipts"/proof.name).read_bytes()
            assert hp.retire(*args) == json.loads(receipt.read_bytes())
        assert (pub.HERE/"published"/proof.name).is_file()
    assert pub.publish_endpoint is endpoint and pub.remote is remote and pub.release is release
    assert ev.SENSITIVE is hp.ORIGINAL


def test_original_refusal_and_other_failures_survive(tmp_path):
    out, run = example(tmp_path, False, "password= invalid")
    with hp.packager():
        with pytest.raises(ValueError, match="Potential private material"):
            ev.package(tmp_path, out, run)
        write(out/"baseline.json", {})
        with pytest.raises(ValueError, match="Scored row differs"):
            ev.package(tmp_path, out, run)
    assert not (tmp_path/"completed").exists() and not (tmp_path/"heading_records").exists()


def test_no_record_for_clean_evidence(tmp_path):
    out, run = example(tmp_path, False, "valid")
    with hp.packager():
        sig = ev.package(tmp_path, out, run)
    assert ev.package(tmp_path, out, run) == sig
    assert not (tmp_path/"heading_records").exists()
