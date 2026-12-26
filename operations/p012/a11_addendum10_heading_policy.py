"""Apply the reviewed C1 validation heading check to S2 publication only.

The worker, score derivation, release receipts, admission and S1 path keep
their existing checks. Use the production RPC on all unrelated requests.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys

from operations.p012 import a11_addendum10_dispatch as d
from operations.p012 import a11_addendum9_heading_policy as hp

ev, q, pub = d.ev, d.q, d.pub
MODULE = "operations.p012.a11_addendum10_heading_policy"
POLICY = "79ebcb6151a993a7eb03b0fedfad41efae02c639a6bac593c5c934141ecb8395"


def verify_policy():
    ev.require(ev.sha(Path(hp.__file__).read_bytes()) == POLICY and
               ev.sha(Path(ev.__file__).read_bytes()) == hp.SCANNER and
               ev.SENSITIVE is hp.ORIGINAL, "Changed heading policy")


@contextmanager
def verifier(attest):
    """Apply the same decision, then replay every original S2 integrity check."""
    original = q.verify_packet

    def verified(archive, signal):
        try:
            return original(archive, signal)
        except ValueError as exc:
            if (str(exc) != "Private material in Addendum 10" or signal.get("block") != "S2"
                    or not hp.S2.fullmatch(signal["name"])):
                raise
        verify_policy()
        record, raw = hp.verify_archive(archive, signal)
        ev.require(record is not None, hp.REJECT)
        with hp._decision(raw, record) as checked:
            row = original(archive, signal)
        ev.require(checked.count == 1, hp.REJECT)
        attest(record, archive)
        return row

    with hp._binding(q, "verify_packet", verified):
        yield


def host_attest(record, archive):
    folder = ev.directory(q.ROOT, "heading_records", create=True)
    ev.publish(folder/(record["name"]+".json"), ev.encode(record))


def host_confirm(record, archive):
    name = record["name"]
    path = ev.directory(q.ROOT, "heading_records")/(name+".json")
    ev.require(ev.blob(path) == ev.encode(record), hp.REJECT)


def start(ticket):
    ev.require(ticket["block"] == "S2", "Unexpected block")
    verify_policy()
    with verifier(host_attest):
        return d.start(ticket)


def retire(name, commit, zip_sha256, row_sha256):
    ev.require(hp.S2.fullmatch(name), "Not an S2 request")
    verify_policy()
    with verifier(host_confirm):
        return q.retire(q.ROOT, name, commit, zip_sha256, row_sha256)


@contextmanager
def client():
    """Installed outside the approved local watch loop and its existing release mutex."""
    verify_policy()
    original_rpc, original_collect, original_release = d.rpc, d.collect, d.release

    def rpc(*args, module=d.MODULE):
        if (args[0] == "start" and module == d.MODULE and
                json.loads(base64.urlsafe_b64decode(args[1]))["block"] == "S2"):
            module = MODULE
        if args[0] == "retire" and module == q.__name__ and hp.S2.fullmatch(args[1]):
            module = MODULE
        return original_rpc(*args, module=module)

    def collect(name):
        if not hp.S2.fullmatch(name):
            return original_collect(name)
        evidence = d.BASE/"evidence"/(name+".zip")
        proof = d.BASE/"verification"/"heading_records"/(name+".json")
        reviewed = []

        def attest(record, archive):
            ev.require(record["name"] == name and not reviewed and
                       pub.remote("cat a10/heading_records/"+name+".json") == ev.encode(record), hp.REJECT)
            reviewed.append((ev.encode(record), archive))

        def release(files, subject):
            if reviewed:
                data, archive = reviewed[0]
                ev.require(ev.blob(evidence) == archive, hp.REJECT)
                if evidence in files:
                    files = [*files, pub.store(proof, data)]
                else:
                    ev.require(ev.blob(proof) == data, hp.REJECT)
            return original_release(files, subject)

        with verifier(attest), hp._binding(d, "release", release):
            return original_collect(name)

    with hp._binding(d, "rpc", rpc), hp._binding(d, "collect", collect):
        yield


if __name__ == "__main__":
    os.umask(0o077)
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "start":
        print(json.dumps(start(json.loads(base64.urlsafe_b64decode(args[1])))))
    elif len(args) == 5 and args[0] == "retire":
        print(json.dumps(retire(*args[1:])))
    elif args == ["check"]:
        verify_policy()
        print(json.dumps(d.check()))
    else:
        raise SystemExit("Expected check, start TICKET or retire with receipt")
