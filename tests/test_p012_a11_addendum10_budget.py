"""CPU fixtures for the A800 ledger and block-boundary admission."""
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.p012 import a11_addendum9 as c1, a11_addendum10_run as run
from operations.p012 import a11_addendum10_budget as budget


class Admission(unittest.TestCase):
    def test_exact_62_and_one_microsecond_over(self):
        for block, used, prior, remaining in (
            ("S1","58.1",(),["S1","S2"]),
            ("S1","60.5",("S2",),["S1"]),
            ("S2","59.6",(),["S2"]),
        ):
            with self.subTest(block=block, hours=used):
                seconds = Decimal(used)*3600
                fit = budget.admission(block,seconds,cancelled=prior)
                self.assertEqual(fit["after_hours"],62)
                self.assertEqual(fit["remaining"],remaining)
                self.assertEqual(fit["newly_cancelled"],[])
                self.assertTrue(fit["admit"])
                over = budget.admission(block,seconds+Decimal("0.000001"),cancelled=prior)
                self.assertEqual(over["newly_cancelled"],[remaining[-1]])
                self.assertEqual(over["remaining"],remaining[:-1])
                self.assertEqual(over["admit"],len(remaining)>1)
                self.assertFalse(over["in_flight_stop"])

    def test_order_and_nonpreemption_even_after_overrun(self):
        for used, dropped in (("51.1",[]),("58.11",["S2"]),("60.6",["S2","S1"]),("67",["S2","S1"])):
            gate = budget.admission("S1",Decimal(used)*3600)
            self.assertEqual(gate["newly_cancelled"],dropped)
            self.assertEqual(gate["cancelled"],dropped)
            self.assertEqual(gate["admit"],"S1" not in dropped)
            self.assertFalse(gate["in_flight_stop"])
            self.assertEqual(gate["planned_hours"],55)
            self.assertEqual(gate["limit_hours"],62)
            self.assertLessEqual(gate["after_hours"],max(float(used),62))
        self.assertEqual(budget.examples()["protected"],["C1","note1"])
        self.assertEqual(budget.examples()["excluded_permanently"],["D1","D2"])

    def test_conditions_do_not_reactivate_cancelled_blocks(self):
        skip = budget.admission("S2",62*3600,excluded=["S2"])
        self.assertEqual(skip["remaining"],[])
        self.assertFalse(skip["admit"])
        self.assertEqual(skip["before_hours"],62)
        first=budget.admission("S1",59*3600)
        last=budget.admission("S2",59*3600,cancelled=first["cancelled"])
        self.assertFalse(last["admit"])
        self.assertEqual(last["cancelled"],["S2"])
        self.assertEqual(last["newly_cancelled"],[])

    def test_reject_unknown_work_or_invalid_charges(self):
        for block in ("C1","note1","D1","D2","other"):
            with self.assertRaises(ValueError):
                budget.admission(block,0)
        for opts in (dict(excluded=["D2"]), dict(cancelled=["C1"])):
            with self.assertRaises(ValueError):
                budget.admission("S1",0,**opts)
        for invalid in ("NaN","Infinity","-1"):
            with self.assertRaises(ValueError):
                budget.admission("S1",invalid)


class Ledger(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)/"system"/"a9"
        self.root.mkdir(parents=True)
        self.volume = Path(temporary.name)/"storage"/"training"
        self.volume.mkdir(parents=True)
        self.training = self.root/"training"
        self.training.symlink_to(self.volume,target_is_directory=True)
        self.eval = self.root/"evaluations"
        self.eval.mkdir()
        self.r = c1.run_id(*c1.FIRST)
        self.a10 = self.root/"a10"
        self.requests = run.requests()

    def timing(self, folder, phase, elapsed, success=True, device=0):
        folder.mkdir(parents=True,exist_ok=True)
        p = folder/"TIMING.json"
        p.write_text(json.dumps(dict(phase=phase, wall_seconds=elapsed, device_index=device, success=success,
                                 code_commit="b"*40, peak_gpu_memory_MiB_sampled=1)))
        return p

    def test_training_volume_controls_reconstructions_and_retries(self):
        self.timing(self.training/self.r,"training",100)
        self.timing(self.training/(self.r+"_control"),"training",10)
        self.timing(self.training/self.r.replace("_det_","_"),"training",2,False)
        baseline = "base_qwen_instruct_gsm8k"
        self.timing(self.eval/baseline,"generation",0.125,False)
        self.timing(self.eval/(baseline+"_retry"),"generation",1.875)
        for suffix in ("","_step128","_step256","_step512"):
            name = self.r+suffix
            metadata = self.training/name
            metadata.mkdir(exist_ok=True)
            (metadata/"STATUS.json").write_text('{"success":true}')
            (metadata/"CHECKPOINT_FILES.json").write_text("[]")
            self.timing(self.eval/name,"generation",4)
            self.timing(self.root/"note1/jobs"/name/"teacher_forcing","teacher_forcing",1)
            (self.training/"note1_replay"/name).mkdir(parents=True,exist_ok=True)
        self.timing(self.training/"note1_replay"/self.r,"training",16)
        self.timing(self.training/"note1_control"/self.r,"training",8)
        self.timing(self.root/"note1/jobs"/self.r/"m3","generation",3)
        for mode in ("m2_val","m2_test"):
            self.timing(self.root/"note1/jobs"/baseline/mode,"generation",2)
        # A nested score timer and a copied evidence record are not new GPU work.
        self.timing(self.eval/self.r/"scores","generation",999)
        self.timing(self.root/"archive"/self.r,"training",999)
        result = budget.ledger(self.root)
        self.assertEqual(result,budget.ledger(self.root))
        for group, count, failures, total in (("C1",9,2,130),("note1",9,0,35)):
            stats = result["by_block"][group]
            self.assertEqual((stats["timings"],stats["failed"],Decimal(stats["seconds"])),(count,failures,total))
            for item in result["accelerator_processes"][group]:
                path = self.root/item["unit"]/"TIMING.json"
                self.assertEqual(item["sha256"],sha256(path.read_bytes()).hexdigest())
                self.assertFalse(Path(item["unit"]).is_absolute())
        self.assertEqual(Decimal(result["used_seconds"]),165)
        self.assertAlmostEqual(result["by_block"]["note1"]["cumulative_hours"],165/3600)

    def test_all_registered_fit_paths_and_winner_only_testing(self):
        seen = set()
        for req in self.requests:
            self.timing(run.path_for(self.a10,req,"train",1),"training",3.25)
            if req["block"] != "S1":
                self.timing(run.path_for(self.a10,req,"validation",1),"generation",0.25)
            key = run.group(req)
            if key not in seen:
                self.timing(run.path_for(self.a10,req,"test",1),"generation",0.5)
                seen.add(key)
        result = budget.ledger(self.root)
        cumulative = Decimal(0)
        for block, count, seconds in (("S1",24,"45"), ("S2",63,"99")):
            entry = result["by_block"][block]
            self.assertEqual(entry["timings"],count)
            self.assertEqual(Decimal(entry["seconds"]),Decimal(seconds))
            cumulative += Decimal(seconds)
            self.assertAlmostEqual(entry["cumulative_hours"],float(cumulative/3600))
        self.assertEqual(Decimal(result["used_seconds"]),144)
        self.assertEqual(len(seen),21)

    def test_a10_attempts_charge_failed_gpu_and_retried_work(self):
        req = next(r for r in self.requests if r["block"]=="S1")
        fail = run.path_for(self.a10,req,"train",1)
        self.timing(fail,"training",1.1,False)
        (fail/"FAILURE.json").write_text("{}")
        self.timing(run.path_for(self.a10,req,"train",2),"training",1.2)
        self.timing(run.path_for(self.a10,req,"test",2),"generation",1.3)
        req = next(r for r in self.requests if r["block"]=="S2")
        self.timing(run.path_for(self.a10,req,"train",1),"training",1.4)
        self.timing(run.path_for(self.a10,req,"validation",1),"generation",1.5,False)
        self.timing(run.path_for(self.a10,req,"validation",2),"generation",1.6)
        result = budget.ledger(self.root)
        for block, amount in (("S1","3.6"),("S2","4.5")):
            row = result["by_block"][block]
            self.assertEqual((row["timings"],row["failed"],Decimal(row["seconds"])),(3,1,Decimal(amount)))
        self.assertEqual(Decimal(result["used_seconds"]),Decimal("8.1"))

    def test_strict_missing_mount_or_device_timing(self):
        self.volume.rename(self.volume.with_name("detached"))
        with self.assertRaises(ValueError):
            budget.ledger(self.root)
        self.volume.mkdir()
        for evidence in ("GPU_MEMORY.csv","STATUS.json","DONE.json","FAILURE.json",
                         "training.log","generation.log","teacher_forcing.log"):
            with self.subTest(evidence=evidence):
                work = self.training/self.r
                work.mkdir(exist_ok=True)
                marker = work/evidence
                marker.touch()
                with self.assertRaises(ValueError):
                    budget.ledger(self.root)
                self.assertEqual(Decimal(budget.ledger(self.root,strict=False)["used_seconds"]),0)
                marker.unlink()

    def test_duplicate_or_linked_timer_never_double_charged(self):
        p = self.timing(self.training/self.r,"training",4)
        second = self.training/(self.r+"_control")
        second.mkdir()
        duplicate = second/"TIMING.json"
        duplicate.hardlink_to(p)
        with self.assertRaises(ValueError):
            budget.ledger(self.root)
        duplicate.unlink()
        duplicate.symlink_to(p)
        with self.assertRaises(ValueError):
            budget.ledger(self.root)

    def test_snapshot_evaluation_needs_its_own_timer(self):
        # The saved training snapshot has no launch, its full evaluation does.
        for step in c1.SNAPSHOTS:
            endpoint = f"{self.r}_step{step}"
            for location in (self.training,self.training/"note1_replay"):
                snap = location/endpoint
                snap.mkdir(parents=True)
                (snap/"STATUS.json").write_text('{"success":true}')
            ev = self.eval/endpoint
            ev.mkdir()
            (ev/"generation.log").touch()
            with self.assertRaises(ValueError):
                budget.ledger(self.root)
            self.timing(ev,"generation",5)
        self.assertEqual(Decimal(budget.ledger(self.root)["used_seconds"]),15)

    def test_reject_changed_device_phase_or_status(self):
        for phase, elapsed, success, device in (("training",1,True,1),("cpu_score",1,True,0),
                                                ("training",-1,True,0),("training",1,1,0)):
            self.timing(self.training/self.r,phase,elapsed,success,device)
            with self.assertRaises(ValueError):
                budget.ledger(self.root)
        self.timing(self.training/self.r,"training",1)
        self.timing(self.training/"a10/a11_a10_d2_fake","training",2)
        with self.assertRaises(ValueError):
            budget.ledger(self.root)
