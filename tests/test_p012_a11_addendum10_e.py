"""Pure CPU scheduling, publisher, analysis, and end-of-grid checks for E."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from operations.p012 import a11_addendum10_e as e, a11_note1_analysis as notes

a, q = e.a, e.q


def fixture(task="math", model=a.LI):
    return [dict(task=task,model=model,draw=e.FIRST,arm=arm,epoch=a.EPOCHS[arm][-1],lr=lr,
                 val_correct=n,greedy={"unused":1}) for arm,values in
            zip(a.ARMS,((90,89,88),(70,70,70),(85,90,88),(75,80,90)),strict=True)
            for lr,n in zip(a.GRIDS[task],values,strict=True)]


def decide(task="math", model=a.LI, baseline=90):
    rows=fixture(task,model)
    calls=[]
    def baseline_job(req,*args):
        calls.append("eval")
        return dict(req,val_correct=baseline),0,False
    prior=q.boundary
    def observed(*args):
        calls.append("boundary")
        return prior(*args)
    with patch.object(q,"evaluate",baseline_job), patch.object(q,"boundary",observed), e.scheduler():
        decisions={arm:q.boundary(task,model,arm,rows) for arm in a.ARMS}
        q.evaluate(dict(task=task,model=model,epoch=0))
    assert calls==(["eval"]+["boundary"]*4 if task=="math" else ["boundary"]*4+["eval"])
    return decisions


class TestE(unittest.TestCase):
    def test_equal_suppresses_low_only(self):
        for m in a.MODELS:
            d=decide(model=m)
            self.assertEqual([x["extra_lr"] for x in d.values()],[None,None,None,1e-5])
            self.assertTrue(d["P"]["rule_e"]["suppressed"])
            self.assertFalse(d["K8"]["rule_e"]["suppressed"])
            self.assertEqual(d["L"]["rule_e"]["original_extra_lr"],1e-7)
            q.tr.validate_boundary(dict(model=m,task="math",cell="R",lr=1e-5),d["R"])

    def test_one_improvement_restores_lower_edge_for_every_arm(self):
        self.assertEqual([v["extra_lr"] for v in decide(baseline=89).values()],[1e-7,1e-7,None,1e-5])

    def test_gsm8k_original(self):
        for m in a.MODELS:
            for arm,x in decide("gsm8k",m,500).items():
                self.assertEqual(x,q.boundary("gsm8k",m,arm,fixture("gsm8k",m)))

    def test_exclusions(self):
        rows=fixture()
        expected=e.initial("math",a.LI,rows)
        for row in rows: row["greedy"]=None
        r=rows[-1]
        for tweak in (dict(epoch=8),dict(lr=1e-7),dict(draw=20261204),dict(model=a.QI)):
            rows.append(dict(r,**tweak,val_correct=500))
        self.assertEqual(expected,e.initial("math",a.LI,rows))

    def test_fail_closed(self):
        rows=fixture()
        for invalid in [rows[:11],rows+[rows[0]],rows[:11]+[dict(rows[-1],val_correct=True)]]:
            with self.assertRaises(ValueError):
                e.initial("math",a.LI,invalid)
        for invalid in [True,-1,501,0.2]:
            with self.assertRaises(ValueError):
                decide(baseline=invalid)

    def test_untuned_original_used_in_note_analysis(self):
        ids={str(i):0 for i in range(5000)}
        settings={("math",a.LI,d,r["arm"],r["lr"],r["epoch"]):dict(r,draw=d,greedy=ids)
                  for d in a.DRAWS for r in fixture()}
        prompt=dict(task="math", model=a.LI,validation=dict(omi2=90,li_release_math=95,custom=80),
                    selected="li_release_math", test_correct=0)
        with e.analysis():
            self.assertIsNotNone(notes.prompts([prompt],settings)[0]["settings"][0]["primary_L"])
            prompt["validation"]["omi2"]=89
            self.assertIsNone(notes.prompts([prompt],settings)[0]["settings"][0]["primary_L"])
        self.assertIs(a.outer_rate,e.ORIGINAL)

    def test_full_closeout_with_two_distinct_math_outcomes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            (base/"decisions").mkdir()
            observed={}
            for t in a.GRIDS:
                for m in a.MODELS:
                    val=89 if m==a.QI else 90
                    rows=fixture(t,m)
                    decisions=decide(t,m,val)
                    p=base/"rows"/f"base_{m}_{t}"
                    p.mkdir(parents=True)
                    (p/"baseline.json").write_text(json.dumps(dict(task=t,model=m,epoch=0,val_correct=val)))
                    for row in rows:
                        p=base/"rows"/q.tr.run_id(m,t,e.FIRST,row["arm"],row["lr"])/str(row["epoch"])
                        p.mkdir(parents=True)
                        (p/"row.json").write_text(json.dumps(row))
                    for arm,d in decisions.items():
                        raw=q.ev.encode(d)
                        (base/"decisions"/f"{t}_{m}_{arm}.json").write_bytes(raw)
                        for draw in a.DRAWS:
                            for rate in a.GRIDS[t]+((d["extra_lr"],) if d["extra_lr"] else ()):
                                for ep in a.EPOCHS[arm]:
                                    observed[t,m,draw,arm,rate,ep]=dict(
                                      val_correct=d["validation_correct"].get(str(rate),1),
                                      boundary_sha256=q.ev.sha(raw) if rate==d["extra_lr"] else None)
            self.assertEqual(e.expected_grid(base,observed),set(observed))
            file=base/"decisions"/"math_llama_instruct_L.json"
            info=json.loads(file.read_bytes())
            info["rule_e"]["suppressed"]=False
            file.write_text(json.dumps(info))
            with self.assertRaises(ValueError):
                e.expected_grid(base,observed)

    def test_block_marks_e_as_intentional(self):
        d=decide()
        entries={(draw,arm,rate,epoch):dict(val_correct=info["validation_correct"].get(str(rate),70),
                                              greedy={"id":False})
                 for draw in a.DRAWS for arm,info in d.items()
                 for rate in a.GRIDS["math"]+((info["extra_lr"],) if info["extra_lr"] else ())
                 for epoch in a.EPOCHS[arm]}
        with e.analysis(), patch.object(a,"historical",return_value={}), patch.object(a,"check_rows",return_value=["id"]), \
                patch.object(a,"metric_view",return_value={}):
            result=a.block("math",a.LI,entries,90,Path("."))
            self.assertEqual(result["expansion"]["L"]["rule_e"]["outcome"],"no_lower_extension_by_rule_E")
            self.assertTrue(result["primary"]["selection"]["L"][e.FIRST]["at_boundary"])
            with self.assertRaises(ValueError):
                a.block("math",a.LI,entries,89,Path("."))
