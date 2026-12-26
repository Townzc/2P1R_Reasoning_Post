"""S2 adapter checks on synthetic native files in private temporary directories."""
from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from operations.p012 import a11_addendum10_heading_policy as adapter
from tests import test_p012_a11_addendum10_queue as fixtures

hp, d, q, ev, pub = adapter.hp, adapter.d, adapter.q, adapter.ev, adapter.pub
read = q.tr.read


@pytest.fixture
def native(monkeypatch):
    # Reuse the registered S2 validation fixture. Hold its synthetic publication
    # until the problem ID and all native input and score hashes have been set.
    case = fixtures.Publication("test_public_packet_and_idempotent_verified_retirement")
    try:
        case.setUp()
        monkeypatch.setattr(q, "ROOT", case.root)
        for p in (case.root/"completed"/(case.name+".json"), case.root/"archive"/(case.name+".zip")):
            p.unlink()
        yield case
    finally:
        case.doCleanups()


def prepare(case, text, index=130):
    root, req = case.root, case.req
    out = q.run.path_for(root, req, "validation", 1)
    g, s = out/"generation", out/"scores"
    for file in [out/"inputs.jsonl", g/"raw.jsonl", s/"labels.jsonl"]:
        rows = file.read_bytes().splitlines(keepends=True)
        obj = dict(json.loads(rows[index]), id=hp.UID)
        if file.name == "raw.jsonl":
            obj["text"] = text + r" \boxed{2}"
        rows[index] = ev.encode(obj)
        file.write_bytes(b"".join(rows))
    inputs = ev.sha256_file(out/"inputs.jsonl")
    cfg, name, count, _ = q.run.endpoint(req, "validation")
    q.run.endpoint.return_value = cfg, name, count, inputs
    raw = ev.sha256_file(g/"raw.jsonl")
    def revise(file, **changes):
        file.write_bytes(ev.encode(dict(read(file), **changes)))
    revise(g/"MANIFEST.json", input_sha256=inputs)
    revise(g/"GENERATION_COMPLETE.json", raw_sha256=raw)
    revise(s/"MANIFEST.json", input_sha256=inputs, raw_sha256=raw, labels_sha256=ev.sha256_file(s/"labels.jsonl"),
           generation_manifest_sha256=ev.sha256_file(g/"MANIFEST.json"))


def package(case):
    return q.package(case.root, case.req, case.row, case.proof)


def flagged(case):
    prepare(case, "Choices for each character of the password: ten")
    with pytest.raises(ValueError, match="Private material"):
        package(case)
    with adapter.verifier(adapter.host_attest):
        sig = package(case)
    return sig, case.root/"heading_records"/(case.name+".json")


def test_clean_round_trip(native):
    with adapter.verifier(adapter.host_attest):
        assert package(native) == native.sig
    assert not (native.root/"heading_records").exists()
    assert adapter.retire(*native.args[1:]) == q.retire(*native.args)


@pytest.mark.parametrize("text,index", [("password: headings", 129), ("password= x", 130),
                                        ("password: abcdefghij12", 130), ("access_token: x", 130)])
def test_no_change_for_other_findings(native, text, index):
    prepare(native, text, index)
    with adapter.verifier(adapter.host_attest), pytest.raises(ValueError):
        package(native)
    assert not (native.root/"heading_records").exists()
    assert (native.ckpt/"model.safetensors").is_file()
    assert not list((native.root/"completed").iterdir())
    assert ev.SENSITIVE is hp.ORIGINAL


def test_intact_score_chain_required(native):
    prepare(native, "password: digits")
    out = q.run.path_for(native.root, native.req, "validation", 1)
    (out/"generation/raw.jsonl").write_bytes(b"changed\n")
    with adapter.verifier(adapter.host_attest), pytest.raises(ValueError, match="Native score chain"):
        package(native)
    assert not (native.root/"heading_records").exists()


def test_host_record_and_archive_required(native):
    sig, proof = flagged(native)
    archive = (native.root/"archive"/(native.name+".zip")).read_bytes()
    record, _ = hp.verify_archive(archive, sig)
    assert ev.encode(record) == proof.read_bytes()
    args = native.name, "1"*40, sig["zip_sha256"], sig["row_sha256"]
    with pytest.raises(ValueError):
        adapter.retire(*args[:-1], "0"*64)
    proof.write_bytes(b"{}")
    with pytest.raises(ValueError, match=hp.REJECT):
        adapter.retire(*args)
    assert (native.ckpt/"model.safetensors").is_file()
    proof.write_bytes(ev.encode(record))
    assert adapter.retire(*args) == adapter.retire(*args)
    assert not (native.ckpt/"model.safetensors").exists()


def test_routing_and_restoration(monkeypatch):
    calls = []
    def rpc(*args, module):
        calls.append(module)
    def collect(name):
        assert name == "s1"
    monkeypatch.setattr(d, "rpc", rpc)
    monkeypatch.setattr(d, "collect", collect)
    verify, release = q.verify_packet, d.release
    s1, s2 = (next(item["run_id"] for item in q.run.requests() if item["block"] == key)
              for key in ("S1", "S2"))
    with adapter.client():
        d.collect("s1")
        d.rpc("snapshot", "S2")
        for key in ["S1", "S2"]:
            d.rpc("start", base64.urlsafe_b64encode(ev.encode({"block": key})).decode())
        for name in [s1, s2]:
            d.rpc("retire", name, module=q.__name__)
    assert calls == [d.MODULE, d.MODULE, adapter.MODULE, q.__name__, adapter.MODULE]
    assert d.rpc is rpc and d.collect is collect and d.release is release and q.verify_packet is verify


def test_public_record_join_before_first_receipt(native, monkeypatch, tmp_path):
    sig, record = flagged(native)
    monkeypatch.setattr(d, "TARGET", native.code)
    monkeypatch.setattr(d, "BASE", tmp_path/"results")
    monkeypatch.setattr(d, "HERE", tmp_path/"local")
    published = []
    def remote(cmd):
        assert cmd.startswith("cat a10/")
        return (native.root.parent/cmd[4:]).read_bytes()
    def release(files, subject):
        published.append(files)
        return "1"*40
    def verified(repo, commit, archive, row, signal):
        ev.check_zip(Path(archive).read_bytes(), sig)
        assert ev.sha256_file(Path(row)) == sig["row_sha256"]
        return dict(name=native.name, run=sig["run"], commit=commit, zip_sha256=sig["zip_sha256"],
                    row_sha256=sig["row_sha256"])
    verify = q.verify_packet
    def rpc(action, *args, module):
        assert module == adapter.MODULE and action == "retire"
        assert len(published) == 1 and d.BASE/"verification"/"heading_records"/record.name in published[0]
        with hp._binding(q, "verify_packet", verify):
            return adapter.retire(*args)
    monkeypatch.setattr(pub, "remote", remote)
    monkeypatch.setattr(pub, "git", lambda *args: "1"*40)
    monkeypatch.setattr(d, "release", release)
    monkeypatch.setattr(d, "rpc", rpc)
    monkeypatch.setattr(ev, "verify_public", verified)
    saved = record.read_bytes()
    with adapter.client():
        record.write_bytes(b"{}")
        with pytest.raises(ValueError):
            d.collect(native.name)
        assert not published and (native.ckpt/"model.safetensors").is_file()
        record.write_bytes(saved)
        d.collect(native.name)
        assert (d.BASE/"verification"/"heading_records"/record.name).read_bytes() == saved
        assert len(published) == 2 and (d.HERE/"published"/record.name).is_file()
        assert (d.BASE/"retirements"/record.name).read_bytes() == (native.root/"receipts"/record.name).read_bytes()
        d.collect(native.name)
        assert len(published) == 3 and len(published[-1]) == 1
    assert q.verify_packet is verify and ev.SENSITIVE is hp.ORIGINAL


def test_no_override_if_policy_differs(monkeypatch):
    monkeypatch.setattr(adapter, "POLICY", "0"*64)
    with pytest.raises(ValueError):
        with adapter.client():
            pytest.fail()
