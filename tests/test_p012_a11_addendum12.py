"""CPU probes of multi-interruption recovery, T6 schedule, admission order and frozen decisions."""
from __future__ import annotations

from contextlib import ExitStack, redirect_stdout, closing
from copy import deepcopy
from decimal import Decimal as D
from io import StringIO
from pathlib import Path
import json
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from operations.p012 import a11_addendum11_pilot_data as d
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012 import a11_addendum12_runtime as rt
from operations.p012 import a11_addendum12_plan as plan
from operations.p012 import a11_addendum12_io as backend

try:
    from test_p012_a11_addendum11_t3_resume import Double,NEW,example,fake_charge
except ModuleNotFoundError:
    from tests.test_p012_a11_addendum11_t3_resume import Double,NEW,example,fake_charge


class Reconnect(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.root=Path(stack.enter_context(TemporaryDirectory()))
        stack.enter_context(patch.object(io,"WORK",self.root))
        stack.enter_context(patch.object(io,"rate_check"))
        self.admit=stack.enter_context(patch.object(io,"admit"))
        stack.enter_context(patch.object(io.ledger,"snapshot",return_value={"jobs":[]}))
        self.pay=stack.enter_context(patch.object(io,"charge",side_effect=fake_charge))
        stack.enter_context(patch.object(io.pilot,"connect",side_effect=AssertionError("unexpected live connection")))
        stack.enter_context(redirect_stdout(StringIO()))

    def attempt(self,pair,fake=None,recover=False,origin=NEW):
        req,bundle=pair
        frozen=dict(request=req,execution_commit=origin)
        with patch.object(io.pilot,"connect",return_value=fake) if fake else ExitStack():
            with backend.journal(req["id"],frozen,bundle,live=bool(fake),recover=recover) as j:
                return rt.compute(j,req,bundle,origin,NEW)

    def test_still_offline_no_copy_no_debit(self):
        pair=example()
        with self.assertRaises(ConnectionError):
            self.attempt(pair,Double(step=100))
        files=lambda:sorted(x.name for x in self.root.glob("*.sqlite"))
        before=files()
        with patch.object(io.pilot,"connect",side_effect=ConnectionError("still offline")):
            for _ in range(4):
                with self.assertRaises(ConnectionError):
                    with backend.journal(pair[0]["id"],dict(request=pair[0],execution_commit=NEW),pair[1],
                                         live=True,recover=True,admit=self.admit):
                        self.fail("Disconnected service cannot start a recovery")
        self.assertEqual(files(),before)
        self.admit.assert_not_called()
        self.pay.assert_not_called()
        done=self.attempt(pair,Double(),True)
        self.assertEqual(done[3]["count"],1)
        self.assertEqual(done,self.attempt(pair,recover=True))

    def test_training_twice_restores_latest_state(self):
        pair=example("R")
        clients=[Double(step=300),Double(step=777),Double()]
        with self.assertRaises(ConnectionError):
            self.attempt(pair,clients[0])
        with self.assertRaises(ConnectionError):
            self.attempt(pair,clients[1],True)
        done=self.attempt(pair,clients[2],True)
        self.assertEqual([x.restores for x in clients],[[],[256],[768]])
        self.assertEqual([x["details"]["resume_step"] for x in done[3]["interruptions"]],[256,768])
        self.assertEqual([x["details"]["extra_train_tokens"] for x in done[3]["interruptions"]],[44*56,9*56])
        self.assertEqual(D(done[0]["interruption_uncached_upper_usd"]),d.cost("student",train=53*56))
        self.assertEqual(len(set(x.args[0] for x in self.admit.call_args_list)),2)
        self.assertEqual(len(backend.lineage(pair[0]["id"])[1]),3)
        self.assertEqual(done,self.attempt(pair,recover=True))
        self.assertTrue(all(abs(x["loss"]-x["step"]/1000)<1e-6 for x in done[1]))

    def test_training_then_sampling_interrupt(self):
        pair=example()
        with self.assertRaises(ConnectionError):
            self.attempt(pair,Double(step=100))
        middle=Double(samples={500})
        with self.assertRaises(d.Stop):
            self.attempt(pair,middle,True)
        final=Double()
        done=self.attempt(pair,final,True)
        self.assertEqual([x["details"]["kind"] for x in done[3]["interruptions"]],["training","sampling"])
        self.assertEqual(final.updates,[])
        self.assertEqual(middle.calls[499],final.calls[0])
        self.assertEqual((len(final.calls),len(done[2])),(489,1000))
        self.assertEqual(done,self.attempt(pair,recover=True))
        self.assertEqual(D(done[0]["interruption_uncached_upper_usd"]),d.cost("student",2,16384,5600))

    def test_third_recovery_is_allowed_and_a_fourth_is_not(self):
        pair=example(trained=False)
        for i in range(4):
            with self.assertRaisesRegex(d.Stop,"Unresolved"):
                self.attempt(pair,Double(samples={1}),recover=i>0)
        self.assertEqual(len(backend.lineage(pair[0]["id"])[1]),4)
        self.assertEqual(self.admit.call_count,3)
        with self.assertRaisesRegex(d.Stop,"limit"):
            self.attempt(pair,Double(),recover=True)
        self.assertEqual(self.admit.call_count,3)

    def test_supply_only_missing_after_repeated_sampling_loss(self):
        pair=example(trained=False)
        for i,missing in enumerate(({1,5,50},{1,2},{2})):
            with self.assertRaisesRegex(d.Stop,"Unresolved"):
                self.attempt(pair,Double(samples=missing),recover=i>0)
        final=Double()
        done=self.attempt(pair,final,True)
        self.assertEqual(done[3]["count"],3)
        self.assertEqual(final.calls[0][1]["seed"],20261225+4)
        self.assertEqual(len(final.calls),937)
        self.assertEqual(D(done[0]["interruption_uncached_upper_usd"]),d.cost("student",12,6*16384))
        self.assertEqual(done,self.attempt(pair,recover=True))
        self.assertEqual(self.admit.call_count,3)

    def continued(self,pair,final,expected_calls,recover=False):
        name=pair[0]["id"]
        before=backend.lineage(name)[1]
        debits=self.admit.call_count
        self.assertEqual(len(before),2)
        self.assertEqual(debits,1)
        result=self.attempt(pair,final,recover)
        self.assertEqual(result[3]["count"],1)
        self.assertEqual(backend.lineage(name)[1],before)
        self.assertEqual(self.admit.call_count,debits)
        self.assertEqual(len(final.calls),expected_calls)
        self.assertEqual(len(result[2]),1000)
        self.assertEqual(result,self.attempt(pair))
        self.assertEqual(result,self.attempt(pair,recover=True))
        self.assertTrue(all(abs(x["loss"]-x["step"]/1000)<1e-6 for x in result[1]))
        self.assertTrue(all(r["correct"] for r in result[2]))

    def test_continue_after_recovered_fit_before_sampler(self):
        pair=example("R")
        with self.assertRaises(ConnectionError):
            self.attempt(pair,Double(step=300))
        broken=Double()
        with patch.object(broken,"create_sampling_client",side_effect=ConnectionError("sampler")):
            with self.assertRaisesRegex(ConnectionError,"sampler"):
                self.attempt(pair,broken,True)
        final=Double()
        self.continued(pair,final,1000)
        self.assertEqual(final.updates,[])

    def test_continue_before_reissuing_missing_sample(self):
        pair=example()
        original=Double(samples={500})
        with self.assertRaisesRegex(d.Stop,"Unresolved"):
            self.attempt(pair,original)
        broken=Double()
        with patch.object(broken,"create_sampling_client",side_effect=ConnectionError("sampler")):
            with self.assertRaisesRegex(ConnectionError,"sampler"):
                self.attempt(pair,broken,True)
        final=Double()
        self.continued(pair,final,489,recover=True)
        self.assertEqual(final.calls[0],original.calls[499])
        self.assertEqual(final.updates,[])

    def test_continue_empty_fork_before_first_request(self):
        pair=example("R")
        with self.assertRaises(ConnectionError):
            self.attempt(pair,Double(step=900))
        with patch.object(rt.fit,"train",side_effect=InterruptedError("killed")):
            with self.assertRaisesRegex(InterruptedError,"killed"):
                self.attempt(pair,Double(),True)
        with patch.object(io.pilot,"connect",side_effect=ConnectionError("offline")):
            with self.assertRaisesRegex(ConnectionError,"offline"):
                with backend.journal(pair[0]["id"],dict(request=pair[0],execution_commit=NEW),pair[1],
                                     live=True) as j:
                    rt.compute(j,*pair,NEW,NEW)
        final=Double()
        self.continued(pair,final,1000)
        self.assertEqual(final.restores,[768])

    def test_continue_between_recovered_waves(self):
        pair=example()
        with self.assertRaises(ConnectionError):
            self.attempt(pair,Double(step=100))
        part=Double()
        with patch.object(io,"rate_check",side_effect=[None,None,InterruptedError("rate refresh")]):
            with self.assertRaisesRegex(InterruptedError,"rate refresh"):
                self.attempt(pair,part,True)
        self.assertEqual(len(part.calls),128)
        final=Double()
        self.continued(pair,final,872)
        self.assertEqual(final.calls[0][1]["seed"],20261225+128)
        self.assertEqual(final.updates,[])

    def test_two_cell_writers_and_no_same_id_overlap(self):
        with backend.writer("t3_thinking_r_s17"),backend.writer("t3_thinking_r_s29"):
            with self.assertRaises(BlockingIOError):
                with backend.writer("t3_thinking_r_s17"):
                    self.fail("duplicate writer")

    def test_lower_rate_replay_after_interruption(self):
        req,bundle=example()
        req["id"]=req["spec"]["id"]="t6_concise_l_s17"
        req["training"]["optimizer"]=dict(lr=plan.RATE)
        pair=(req,bundle)
        with self.assertRaises(ConnectionError):
            self.attempt(pair,Double(step=100))
        out=self.attempt(pair,Double(),True)
        self.assertEqual(out,self.attempt(pair,recover=True))
        for i,entry in enumerate(out[1]):
            self.assertEqual(entry["lr"],d.old.cosine_lr(1.575e-4,i,128))
        self.assertEqual(d.LR,4.725e-4)
        self.assertEqual(out[3]["interruptions"][0]["details"]["discarded_steps"][0]["lr"],plan.RATE)

    def test_untrusted_sample_seed_or_source_blocked(self):
        pair=example(trained=False)
        with self.assertRaises(d.Stop):
            self.attempt(pair,Double(samples={500}))
        changed=deepcopy(pair)
        changed[1]["tests"][499]["seed"]+=1
        with self.assertRaises(d.Stop):
            self.attempt(changed,Double(),True)
        self.admit.assert_not_called()

    def test_offline_requires_all_previous_files(self):
        pair=example()
        with self.assertRaises(ConnectionError):
            self.attempt(pair,Double(step=8))
        with self.assertRaises(ConnectionError):
            self.attempt(pair,Double(step=14),recover=True)
        self.attempt(pair,Double(),recover=True)
        paths=backend.lineage(pair[0]["id"])[1]
        paths[1].rename(self.root/"saved.sqlite")
        with self.assertRaisesRegex(d.Stop,"Missing earlier"):
            self.attempt(pair,recover=True)


def sample_scores(gap):
    outcomes={}
    for seed in (17,29):
        for block in ("t3","t6"):
            for kind in ("concise","thinking"):
                if kind=="thinking" and (seed==29 or (block=="t6" and abs(gap)<50)):
                    continue
                gain=(-60 if block=="t3" else -30)+(gap if kind=="thinking" else 0)
                for arm in ("l","r"):
                    outcomes[f"{block}_{kind}_{arm}_s{seed}"]=dict(questions=1000,correct=500+(gain if arm=="r" else 0))
    return outcomes


class Plan(unittest.TestCase):
    def test_explicit_previous_releases(self):
        self.assertEqual([x[:9] for x in plan.ACCEPTED_OLD],["2e8b8a069","57bdbd7c5"])
        for h in plan.ACCEPTED_OLD:
            self.assertTrue(plan.previous_allowed("t3_concise_l_s17",h,NEW))
            self.assertFalse(plan.previous_allowed("t6_thinking_l_s17",h,NEW))
        self.assertFalse(plan.previous_allowed("t3_untuned","a"*39,NEW))

    def test_threshold_direction(self):
        for gap in [49,-49,0]:
            out=plan.decisions(sample_scores(gap))
            self.assertFalse(out["condition"]["triggered"])
            self.assertIsNone(out["decisions"]["T6-e"])
        for gap in (50,-50):
            out=plan.decisions(sample_scores(gap))
            self.assertTrue(out["condition"]["triggered"])
            self.assertEqual(out["decisions"]["T6-e"],gap==50)
            self.assertTrue(all(out["decisions"][k] for k in ("T6-a","T6-b","T6-c")))
        bad=sample_scores(50)
        bad.pop("t6_thinking_r_s17")
        partial=plan.decisions(bad)
        self.assertEqual(set(partial["not_executed"]),{"T6-d","T6-e"})
        self.assertIsNone(partial["decisions"]["T6-d"])
        self.assertTrue(partial["decisions"]["T6-c"])
        bad=sample_scores(50)
        del bad["t6_concise_l_s29"]
        partial=plan.decisions(bad)
        self.assertEqual(set(partial["not_executed"]),{"T6-a","T6-b","T6-c"})
        self.assertIsNone(partial["measurements"]["lower_short_pp"])
        self.assertEqual(partial["measurements"]["lower_short17_pp"],-3.)
        self.assertTrue(partial["decisions"]["T6-e"])

    def test_exact_copy_of_15_and_six_comparators(self):
        jobs=rt.public.read(rt.patch.original.data.BASE/"REQUESTS.json")
        inventory=plan.inventory(jobs)
        self.assertEqual(len(inventory),21)
        self.assertEqual(tuple(inventory),plan.ORDER)
        self.assertFalse(any("thinking_p" in n for n in inventory))
        for n,req in jobs.items():
            active=deepcopy(inventory[n])
            self.assertEqual(active["reservation_usd"],req["reservation_usd"] if n in plan.old.FIRST else req["forecast_usd"])
            active["reservation_usd"]=req["reservation_usd"]
            self.assertEqual(active,req)
        schedule=plan.schedule(inventory)
        self.assertEqual([r["source_request_sha256"] for r in schedule["admission_order"]],
                         [d.fingerprint(jobs[n.replace("t6_","t3_",1)]) for n in plan.ORDER])
        self.assertEqual(plan.ORDER[6:],(
            "t3_thinking_r_s17","t3_thinking_l_s29","t3_thinking_r_s29","t3_concise_l_s29",
            "t3_concise_r_s29","t6_concise_l_s17","t6_concise_r_s17","t6_concise_l_s29",
            "t6_concise_r_s29","t6_thinking_r_s17","t6_thinking_l_s17","t3_concise_p_s17",
            "t3_concise_p_s29","t3_long_l_s29","t3_long_r_s29"))
        for n in plan.T6_IF+plan.T6_FIXED:
            req=deepcopy(inventory[n])
            old=jobs[req["matches"]]
            self.assertEqual(req["training"]["optimizer"]["lr"],1.575e-4)
            req["training"]["optimizer"]["lr"]=4.725e-4
            self.assertEqual(req["reservation_usd"],req["forecast_usd"])
            for field in ("training","sampling","evaluation_sha256","forecast_usd"):
                self.assertEqual(req[field],old[field])


class Queue(unittest.TestCase):
    def setUp(self):
        from operations.p012 import a11_addendum12 as code
        self.code=code
        self.jobs=plan.inventory(rt.public.read(rt.patch.original.data.BASE/"REQUESTS.json"))
        self.accounts={"a11_11_"+n:(req["reservation_usd"],"1") for n,req in self.jobs.items()}

    def test_predecessors_define_the_order_and_both_paths(self):
        a=self.code
        for pos,name in enumerate(plan.ORDER):
            pred=a.predecessors(name,dict(triggered=True))
            self.assertEqual(pred,list(plan.ORDER[:pos]))
            a.authorized_order(name,dict(triggered=True),self.accounts,self.jobs,{})
        for n in plan.T6_IF:
            with self.assertRaises(d.Stop):
                a.predecessors(n,dict(triggered=False))
        self.assertTrue(all(n not in a.predecessors(plan.T6_FIXED[-1],dict(triggered=False)) for n in plan.T6_IF))
        with self.assertRaises(d.Stop):
            a.predecessors(plan.T3_OTHER[0],None)

    def test_no_jump_over_prior_reservation(self):
        accounts=self.accounts.copy()
        accounts.pop("a11_11_t3_thinking_r_s17")
        with self.assertRaisesRegex(d.Stop,"awaiting"):
            self.code.authorized_order("t3_thinking_l_s29",None,accounts,self.jobs,{})
        previous=self.jobs["t3_thinking_r_s17"]
        key=previous["id"]
        record=dict(id=key,request_sha256=d.fingerprint(previous),settled_usd="110",outstanding_usd="0",
                    reason="insufficient remaining budget",limit_usd="280",reserve_usd=previous["reservation_usd"])
        with self.assertRaisesRegex(d.Stop,"Invalid budget"):
            self.code.authorized_order("t3_thinking_l_s29",None,accounts,self.jobs,{key:record})
        record["settled_usd"]="275"
        self.code.authorized_order("t3_thinking_l_s29",None,accounts,self.jobs,{key:record})

    def test_declined_conditional_r_protects_l_and_does_not_block_p(self):
        accounts=self.accounts.copy()
        r,l=plan.T6_IF
        for name in (r,l):
            accounts.pop("a11_11_"+name)
        req=self.jobs[r]
        excluded={r:dict(id=r,request_sha256=d.fingerprint(req),settled_usd="250",outstanding_usd="0",
                    reason="insufficient remaining budget",limit_usd="280",reserve_usd=req["reservation_usd"])}
        with self.assertRaisesRegex(d.Stop,"Skip its L"):
            self.code.authorized_order(l,dict(triggered=True),accounts,self.jobs,excluded)
        self.code.authorized_order("t3_concise_p_s17",dict(triggered=True),accounts,self.jobs,excluded)

    def test_full_ceiling_cap_and_verified_ledger(self):
        from datetime import datetime
        ledger=io.ledger
        account=rt.account
        req=self.jobs["t3_thinking_r_s17"]
        stamp=datetime(2026,12,25,18,tzinfo=ledger.PST)
        rates={io.STUDENT:io.PRICES["student"],io.TEACHER:io.PRICES["teacher"]}
        prices=dict(day="20261225",sha256="f"*64,rates={k:{m:str(c) for m,c in v.items()} for k,v in rates.items()})
        key,maximum,reserve=account.bounds(req)
        self.assertEqual(reserve,maximum)
        self.assertEqual(reserve,D("36.1776467"))
        with TemporaryDirectory() as tmp,patch.object(ledger,"ROOT",Path(tmp)),patch.object(
            ledger,"price_record",return_value=prices),patch.object(ledger,"now",return_value=stamp),patch.object(
            ledger,"t0",return_value=(D("240"),D("40")-reserve)) as prior:
            prior.return_value=(D("240.00000001"),D("40")-reserve)
            with self.assertRaisesRegex(d.Stop,"Budget changed"):
                account.reserve(req)
            self.assertFalse(ledger.snapshot()["jobs"])
            prior.return_value=(D("240"),D("40")-reserve)
            account.reserve(req)
            self.assertEqual(ledger.snapshot()["jobs"],[(key,str(maximum),None)])
            self.assertEqual(D(ledger.snapshot()["available_usd"]),0)
            with self.assertRaises(d.Stop):
                account.charge(req,maximum+D(".000001"),True)
            self.assertIsNone(ledger.snapshot()["jobs"][0][2])
            evidence=account.charge(req,maximum,True)
            self.assertEqual(evidence,account.charge(req,maximum,False))
            self.assertEqual(D(ledger.snapshot()["available_usd"]),0)
            with self.assertRaises(d.Stop):
                account.verify(req,dict(evidence,reserved_usd=str(maximum*D("1.5"))),maximum)
        for name,req in self.jobs.items():
            _,fc,hold=account.bounds(req)
            self.assertEqual(hold,fc*(D("1.5") if name in plan.old.FIRST else 1))
            altered=dict(req,reservation_usd=str(hold-D(".00001")))
            with self.assertRaises(d.Stop):
                account.bounds(altered)

    def test_prior_release_and_required_review(self):
        a=self.code
        with patch.object(rt,"cell",return_value=(dict(),"c"*40)) as cells,patch.object(
                a,"APPROVAL",Path("missing-review-for-cpu-probe")):
            with self.assertRaisesRegex(d.Stop,"reviewed"):
                a.prior("t3_thinking_r_s17",(self.jobs,{},[]),NEW)
            self.assertEqual(cells.call_count,6)
            cells.reset_mock()
            a.prior("t3_long_r_s17",(self.jobs,{},[]),NEW)
            self.assertEqual(cells.call_count,5)

    def test_invalid_audit_or_failed_trial(self):
        a=self.code
        ref="f"*40
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"review.json"
            path.write_text(json.dumps(dict(patch={},thinking_l={})))
            with patch.object(a,"APPROVAL",path),patch.object(a,"review_item"),patch.object(
                    a.criterion,"verify",return_value=dict(passed=False)):
                with self.assertRaisesRegex(d.Stop,"No passing"):
                    a.authorize(NEW,ref)
        item=dict(revision="a"*40,path="../malformed")
        with self.assertRaises(d.Stop):
            a.review_item(item,ref,"patch")

    def test_json_verdict_only_and_exact_target(self):
        a=self.code
        ref="f"*40
        item=dict(revision="a"*40,path="audit/claude/20261225x/VERDICT.md",target=ref,status="accepted")
        with patch.object(a,"GIT",return_value=("不接受 "+ref).encode()):
            with self.assertRaises(d.Stop):
                a.review_item(item,ref,"patch")
        item["path"]=item["path"].replace(".md",".json")
        for verdict,target,ok in (("changes_required",ref,False),("accepted","c"*40,False),
                                  ("unaccepted",ref,False),("accepted",ref,True)):
            value=d.encode(dict(verdict=verdict,target_commit=target,comments=ref))
            item["sha256"]=d.sha256(value).hexdigest()
            with patch.object(a,"GIT",return_value=value):
                if ok:
                    a.review_item(item,ref,"patch")
                    a.review_item(item,ref,"thinking L")
                else:
                    with self.assertRaises(d.Stop):
                        a.review_item(item,ref,"patch")

    def test_public_learning_rate_portability(self):
        import math
        self.assertTrue(rt.same_rate(0.,0.))
        self.assertFalse(rt.same_rate(1e-32,0.))
        for name,lr in [("t3_concise_l_s17",d.LR),("t6_concise_l_s17",plan.RATE)]:
            req=self.jobs[name]
            roster=[dict(tokens=7,supervised_tokens=5) for _ in range(512)]
            order=rt.runner.fit.order(req["spec"])
            trace=[dict(lr=math.nextafter(d.old.cosine_lr(lr,i,128),math.inf),
                        row_indices=order[8*i:8*i+8],step=i+1,tokens=56,training_input_tokens=48,
                        target_tokens=40,loss=1.,target_logprobs_sha256="a"*64) for i in range(128)]
            amount=d.cost("student",train=56*128)
            req["training"]["train_upper_usd"]=str(amount)
            self.assertEqual(rt.checked_training(req,trace,roster),amount)
            trace[-1]["lr"]*=1+2e-12
            with self.assertRaises(d.Stop):
                rt.checked_training(req,trace,roster)

    def test_fresh_admission_locked_and_retry_keeps_original(self):
        a=self.code
        name=plan.T3_CONTROLS[0]
        active=[(k,h,p) for k,(h,p) in self.accounts.items() if k[len("a11_11_"):] in plan.old.FIRST]
        snap=dict(jobs=active,uncached_completed_and_t0_usd="130",available_usd="150")
        with TemporaryDirectory() as tmp,patch.object(a,"PRIVATE",Path(tmp)),patch.object(
                io,"WORK",Path(tmp)),patch.object(io,"rate_check"),patch.object(
                io.ledger,"snapshot",return_value=snap),patch.object(rt.account,"reserve") as admit:
            gate=dict(conditional=None)
            j=(self.jobs,None,None)
            a.admit(name,j,gate,False)
            admit.assert_called_once_with(self.jobs[name])
            snap["jobs"].append(("a11_11_"+name,self.jobs[name]["reservation_usd"],None))
            (Path(tmp)/(name+".sqlite")).touch()
            a.admit(name,j,gate,True)
            self.assertEqual(admit.call_count,1)
            snap["jobs"][-1]=("a11_11_"+name,self.jobs[name]["reservation_usd"],"31")
            with self.assertRaisesRegex(d.Stop,"Closed"):
                a.admit(name,j,gate,False)

    def test_wait_for_pending_holds_before_any_exclusion(self):
        a=self.code
        name=plan.T3_CONTROLS[0]
        active=[(k,h,p) for k,(h,p) in self.accounts.items() if k[len("a11_11_"):] in plan.old.FIRST]
        snap=dict(jobs=active,uncached_completed_and_t0_usd="130",available_usd="30",reserved_usd="120",time="now")
        with TemporaryDirectory() as tmp,patch.object(a,"PRIVATE",Path(tmp)),patch.object(
                io,"WORK",Path(tmp)),patch.object(io,"rate_check"),patch.object(
                io.ledger,"snapshot",return_value=snap),patch.object(rt.account,"reserve") as admit,patch.object(
                plan,"EXCLUSIONS",Path(tmp)/"declined"):
            with self.assertRaisesRegex(d.Stop,"outstanding"):
                a.admit(name,(self.jobs,{},[]),dict(conditional=None),False)
            self.assertFalse((Path(tmp)/"declined").exists())
            snap.update(uncached_completed_and_t0_usd="250",reserved_usd="0")
            with self.assertRaisesRegex(d.Stop,"Budget exclusion"):
                a.admit(name,(self.jobs,{},[]),dict(conditional=None),False)
            self.assertTrue((Path(tmp)/"declined"/(name+".json")).is_file())
            admit.assert_not_called()

    def test_default_decisions_and_stop_sensitivity(self):
        base={}
        labels={}
        for name in plan.old.FIRST+plan.T3_CONTROLS+plan.T3_OTHER:
            hits=400
            if "concise_r" in name:hits=370
            if "thinking_r" in name:hits=450
            base[name]=dict(questions=1000,correct=hits,body_correct=400,finished=600,finished_correct=300)
            labels[name]=dict(questions=1000,correct=hits,registered=dict(stopped=600,correct=300),
                              natural=dict(stopped=700,correct=330 if "thinking_r" in name else 300))
        out=self.code.analysis.t3(base,labels)
        self.assertTrue(all(out["primary_decisions"][k] for k in ("T3-a","T3-b","T3-c","T3-d","T3-e","T3-f","T3-g")))
        self.assertIsNone(out["primary_decisions"]["T3-h"])
        self.assertEqual(out["stopping"]["changed"],["T3-b","T3-f"])
        self.assertEqual(out["sensitivity"]["changed"],["T3-a","T3-c","T3-d"])


    def test_analysis_replays_skips_and_rejects_unexplained_absence(self):
        analysis=self.code.analysis
        q=plan.T6_IF[0]
        lost=[q,"t3_concise_p_s29","t3_long_r_s29"]
        def metrics(name):
            count=550 if name=="t3_thinking_r_s17" else 500
            return dict(questions=1000,correct=count,body_correct=500,finished=600,finished_correct=300,
                        accuracy=count/1000,body_accuracy=.5,boxed_rate=.9,mean_output_tokens=1234,
                        finish_rate=.6,accuracy_given_finished=.5)
        def words(name,*_,**kwargs):
            stop=dict(stopped=600,correct=300,rate=.6,accuracy=.5)
            return dict(summary=dict(questions=1000,correct=metrics(name)["correct"],first_accuracy=.5,
                                     registered=stop,natural=stop))
        with TemporaryDirectory() as tmp,ExitStack() as stack:
            root=Path(tmp)
            excluded=root/"exclusions"
            excluded.mkdir()
            stack.enter_context(patch.object(plan,"EXCLUSIONS",excluded))
            stack.enter_context(patch.object(rt,"destination",side_effect=lambda k:root/k))
            stack.enter_context(patch.object(rt,"cell",side_effect=lambda k,*a:(metrics(k),NEW)))
            stack.enter_context(patch.object(analysis.description,"verify",side_effect=words))
            for k,req in self.jobs.items():
                if k==plan.T6_IF[1]:
                    continue
                if k in lost:
                    rec=dict(id=k,request_sha256=d.fingerprint(req),settled_usd="250" if k==q else "270",
                             outstanding_usd="0",reason="insufficient remaining budget",limit_usd="280",
                             reserve_usd=req["reservation_usd"])
                    (excluded/(k+".json")).write_bytes(d.encode(rec))
                else:
                    (root/k).mkdir()
                    (root/k/"RESULT.json").write_bytes(d.encode(dict(uncached_upper_usd="1")))
            out=analysis.analyze((self.jobs,{},[]),NEW)
            text=analysis.summary(out)
            self.assertIn("not executed (budget for paired R)",text)
            self.assertIn("250 | 0 | 36.1776467",text)
            self.assertEqual(len(out["results"]),17)
            self.assertEqual(set(out["t3"]["not_executed"]),{"T3-g","T3-e"})
            self.assertEqual(set(out["t6"]["not_executed"]),{"T6-d","T6-e"})
            self.assertEqual(out["cells_uncached_upper_usd"],"17")
            (excluded/"t3_long_r_s29.json").unlink()
            with self.assertRaisesRegex(d.Stop,"Missing result without"):
                analysis.analyze((self.jobs,{},[]),NEW)

    def test_selective_missing_decisions(self):
        for name,dep in [("t3_long_r_s29","e"),("t3_concise_p_s29","g"),
                         ("t3_thinking_r_s29","adef"),("t3_thinking_l_s29","abdef"),
                         ("t3_concise_l_s29","cde"),("t3_concise_r_s29","cdeg")]:
            present={k for k in plan.ORDER if k.startswith("t3_") and k!=name}
            base={k:dict(questions=1000,correct=500,body_correct=500,finished=600,finished_correct=300)
                  for k in present}
            stop=dict(stopped=600,correct=300)
            info={k:dict(questions=1000,correct=500,registered=stop,natural=stop) for k in present}
            out=self.code.analysis.t3(base,info)
            affected={"T3-"+letter for letter in dep}
            self.assertEqual(set(out["not_executed"]),affected)
            self.assertEqual({k for k,v in out["primary_decisions"].items() if v is None},affected|{"T3-h"})
            if "long" in name:
                self.assertIsNone(out["mean_gain_pp"]["long"])
                self.assertEqual(out["gain_pp"]["long"]["17"],0.)
            if "thinking_r" in name:
                self.assertTrue(out["stopping"]["natural"]["decisions"]["T3-b"])


if __name__=="__main__":
    unittest.main()
