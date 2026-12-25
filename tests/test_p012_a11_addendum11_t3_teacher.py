"""Offline checks. Synthetic responses only."""
from contextlib import ExitStack
from decimal import Decimal as D
import sqlite3
import unittest
from unittest.mock import patch

from operations.p012 import a11_addendum11_t3_teacher as t
from operations.p012 import a11_addendum11_t3_io as io


class Selection(unittest.TestCase):
    def test_order_no_extra_calls_or_pilot(self):
        class Synthetic:
            live = False
            def __init__(self):
                self.calls = []
            def prompt(self, problem, teacher):
                return [int(problem)]
            def sample(self, requests, *, teacher, reservation):
                self.calls.extend(requests)
                return [dict(tokens=[seed,t.d.TSTOP],stop_reason="stop") for _,_,seed in requests],0,dict(uncached_upper_usd="0")
            def judge(self,r,answer):
                attempt = answer["tokens"][0]-30000-4*r["index"]
                if r["rank"]==65 or (r["rank"]==66 and attempt<3):
                    return "answer",None
                return "accepted",{"ids":[r["index"]]}
        s = Synthetic()
        rows=[dict(uid=str(i),index=i+9,rank=i,problem=str(i)) for i in range(1,100)]
        _,report = t.collect(s,s,rows,{"5":({"ids":[3]},4)},target=4)
        self.assertEqual(report["selected"],["5","66","67","68"])
        self.assertEqual(report["through"],68)
        self.assertEqual([x[1][0] for x in s.calls],[65,66,67,65,66,65,66,65,68])
        self.assertEqual(s.calls[0][-1],30000+4*74+1)
        self.assertEqual(s.calls[-1][-1],30000+4*77+1)

    def test_journal_maximum_and_replay(self):
        class Mock(io.Journal):
            def service(self):
                return self
            def create_sampling_client(self, **kw):
                return self
            def result(self):
                return self
            def submit(self,specs,requests,sampler,rates):
                self.start(specs)
                for key,s in specs.items():
                    assert s["parameters"]["max_tokens"]==10240
                    self.finish(key,dict(tokens=[1,248046],stop_reason="stop"),io.cost(rates,1,2))
        with ExitStack() as stack:
            db = sqlite3.connect(":memory:")
            stack.callback(db.close)
            j = Mock(db,stack,{"target":512},True)
            req = [("q75_a1",[42],30301)]
            with patch.object(io,"admit") as a,patch.object(io,"charge",return_value={}):
                saved = j.sample(req,teacher=True,reservation="first")
                a.assert_called_once_with("first",io.cost("teacher",1,10240))
                self.assertEqual(saved[1],io.cost("teacher",1,2))
                with self.assertRaises(t.d.Stop):
                    j.sample(req,teacher=True,reservation="first")
                offline = io.Journal(db,stack,{"target":512},False)
                self.assertEqual(offline.sample(req,teacher=True,reservation="first"),saved)
                self.assertIsNone(offline.client)
                with self.assertRaises(t.d.Stop):
                    io.Journal(db,stack,{"target":513},False)
                with self.assertRaises(t.d.Stop):
                    io.Journal(db,stack,{"target":512},False).sample([("q75_a1",[43],30301)],teacher=True,reservation="first")
                db.execute("UPDATE jobs SET response=NULL")
                with self.assertRaises(t.d.Stop):
                    Mock(db,stack,{"target":512},True)

    def test_cap_and_rates(self):
        self.assertEqual((io.TEACHER_LIMIT,io.LIMIT,t.COMMON),(10240,16384,512))
        self.assertEqual(io.cost("teacher",100,10240),(D("0.30")*100+D("0.807")*10240)/10**6)
        self.assertEqual(io.cost("student",100,16384),D("0.008207"))
