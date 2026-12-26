from unittest.mock import patch
import pytest
from operations.p012 import a11_addendum9_math_handoff as policy

q = policy.q


def data(uid=policy.UID, text="choices for the password:\nThe first digit has ten options."):
    return {policy.FIELD: b"{}\n"*130 + q.ev.encode(dict(id=uid, draw=0, text=text)) + b"{}\n"*369}


def test_recognize_pending_only():
    assert policy.heading(data())
    assert not policy.heading(data(uid="math/another"))
    assert not policy.heading(data(text="password: actual field"))
    assert not policy.heading(data(text="password:\nfirst digit\napi_key:"))
    assert not policy.heading(dict(data(), other=b"password:"))
    assert not policy.heading({policy.FIELD:b"{}\n"+data()[policy.FIELD]})
    assert not policy.heading({})
    assert q.ev.SENSITIVE.search(data()[policy.FIELD])


@pytest.mark.parametrize("model", list(q.tr.FAMILIES))
@pytest.mark.parametrize("draw", q.tr.DRAWS)
def test_exact_successors(model, draw):
    grid = q.base_grid("math", model, draw)
    work = []
    for item in grid:
        run = q.tr.run_id(*item)
        for epoch in ((2,4,8,16) if item[3]=="R" else (2,)):
            name = run if item[3]!="R" or epoch==16 else run+f"_step{64*epoch}"
            req = dict(model=model,task="math",draw=draw,arm=item[3],lr=item[4],epoch=epoch,attempt=1)
            work.append((name, req, item))
    for i,(name,req,item) in enumerate(work):
        assert policy.follow(dict(req,attempt=2),name) is None
        assert policy.follow(dict(req,lr=1e-7),name) is None
        assert policy.follow(dict(req,task="gsm8k"),name) is None
        assert policy.follow(req,name+"_retry") is None
        got = policy.follow(req,name)
        if i==len(work)-1:
            assert got is None
        else:
            next_name,next_req,next_item = work[i+1]
            if next_item==item:
                assert got==("evaluate",next_name,next_req)
            else:
                assert got==("fit",q.tr.run_id(*next_item),next_item)


@pytest.mark.parametrize("msg", [policy.REASON, "scientific failure", "wrong weights"])
def test_any_other_error_ends_without_new_work(msg):
    with patch.object(policy.h.s.conditions, "run_queue", side_effect=ValueError(msg)), \
         patch.object(policy, "independent") as extra:
        with pytest.raises(ValueError):
            policy.run()
        extra.assert_not_called()


def test_held_only_once():
    with patch.object(policy.h.s.conditions,"run_queue",side_effect=ValueError(policy.REASON)), \
         patch.object(policy, "held",return_value=("held","digest","next")), \
         patch.object(policy, "independent") as extra:
        with pytest.raises(ValueError):
            policy.run()
        extra.assert_called_once()

@pytest.mark.parametrize("mode", ["fit","evaluate"])
@pytest.mark.parametrize("state", ["pending","present","different","changed_before","next_exists","space"])
def test_independent_requires_unchanged_row_and_publication(tmp_path, monkeypatch,mode,state):
    from unittest.mock import Mock
    monkeypatch.setattr(policy,"root",tmp_path)
    monkeypatch.setattr(policy.h.s,"check",Mock())
    monkeypatch.setattr(q.gate,"admit",Mock(side_effect=ValueError("Insufficient storage") if state=="space" else None))
    monkeypatch.setattr(q,"announce",Mock())
    monkeypatch.setattr(q.ev,"check_zip",Mock())
    before=q.train
    name="held"
    row=tmp_path/'evaluations'/name/'row.json'
    row.parent.mkdir(parents=True)
    row.write_bytes(b"OK")
    if state=="next_exists":
        (tmp_path/'evaluations'/'next').mkdir()
    digest=q.ev.sha(b"OK")
    signal=tmp_path/'completed'/'held.json'
    archive=tmp_path/'archive'/'held.zip'
    def extra(*args):
        if state in ("present","different"):
            signal.parent.mkdir()
            archive.parent.mkdir()
            archive.write_bytes(b"test")
            signal.write_bytes(q.ev.encode(dict(name=name,run=name,code_commit=policy.h.s.B2,
                row_sha256=digest if state=="present" else "other")))
    monkeypatch.setattr(q,"fit",Mock(side_effect=extra))
    monkeypatch.setattr(q,"evaluate",Mock(side_effect=extra))
    req=(q.LI,"math",20261203,"P",3e-6) if mode=="fit" else {}
    job=(name,digest if state!="changed_before" else "changed",(mode,"next",req))
    if state=="present":
        policy.independent(job)
        q.ev.check_zip.assert_called_once()
    else:
        with pytest.raises(ValueError):
            policy.independent(job)
        q.ev.check_zip.assert_not_called()
    assert q.train is before
    n=int(state not in ("changed_before","next_exists","space"))
    assert q.fit.call_count==n*(mode=="fit") and q.evaluate.call_count==n*(mode=="evaluate")
    assert row.read_bytes()==b"OK"
    assert not (tmp_path/'receipts').exists()
