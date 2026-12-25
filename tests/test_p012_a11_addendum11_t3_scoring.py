import unittest
from operations.p012 import a11_addendum11_t3_analysis as scoring
from operations.p012.a11_addendum11_pilot_data import Stop


class Scoring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tml_renderers import renderers
        cls.tok = renderers.Inkling2().tokenizer

    def one(self, ids, status="stop"):
        return scoring.label(dict(tokens=ids,stop_reason=status),"2",self.tok)

    def test_anywhere_and_last(self):
        thought = [200001,200008,*self.tok.encode_ordinary(r"\boxed{2}"),200010]
        plain = [200001,200004,*self.tok.encode_ordinary(r"\boxed{3}"),200010]
        self.assertTrue(self.one(thought)["correct"])
        self.assertFalse(self.one(thought)["body_correct"])
        self.assertFalse(self.one(thought+plain)["correct"])
        self.assertTrue(self.one(plain+thought)["correct"])
        self.assertFalse(self.one(plain+thought)["body_correct"])
        self.assertFalse(self.one(thought+[200004,*self.tok.encode_ordinary(r"\boxed{2")])["correct"])

    def test_end(self):
        ids = [200001,200004,*self.tok.encode_ordinary(r"\boxed{2}")]
        self.assertTrue(self.one(ids,"length")["body_correct"])
        self.assertFalse(self.one(ids)["finished"])
        self.assertFalse(self.one(ids+[200006],"length")["finished"])
        self.assertTrue(self.one(ids+[200006])["finished"])
        self.assertFalse(self.one([])["finished"])

    def test_denominators(self):
        cards=[dict(uid=str(i),seed=i) for i in range(1000)]
        sample=self.one([200004,*self.tok.encode_ordinary(r"\boxed{2}")],"length")
        rows=[dict(c,**sample) for c in cards]
        ag=scoring.aggregate(rows,cards)
        self.assertIsNone(ag["accuracy_given_finished"])
        self.assertEqual(ag["accuracy"],1)
        rows[0].update(self.one([200006]))
        rows[1].update(self.one([200004,*self.tok.encode_ordinary(r"\boxed{2}"),200006]))
        ag=scoring.aggregate(rows,cards)
        self.assertEqual((ag["accuracy"],ag["finish_rate"],ag["accuracy_given_finished"]),(.999,.002,.5))
        with self.assertRaises(Stop):
            scoring.aggregate(rows[1:],cards)
        with self.assertRaises(Stop):
            scoring.aggregate(rows[::-1],cards)

    def test_exact_boundaries_and_sensitivity(self):
        table = {}
        for seed in (17,29):
            for k,delta in (("thinking",30),("concise",-50)):
                for arm,d in (("r",delta),("l",0)):
                    table[f"t3_{k}_{arm}_s{seed}"] = dict(questions=1000,correct=500+d,body_correct=500)
        out=scoring.sensitivity(table)
        self.assertEqual(out["full"]["decisions"],{"T3-a":True,"T3-c":True,"T3-d":True})
        self.assertFalse(out["body"]["decisions"]["T3-c"])
        self.assertEqual(out["changed"],["T3-a","T3-c","T3-d"])

    def test_concise_at_minus_three_and_adjacent_counts(self):
        table = {f"t3_{kind}_{arm}_s{seed}":dict(questions=1000,correct=500,body_correct=500)
                 for kind in ("concise","thinking") for arm in ("l","r") for seed in (17,29)}
        table["t3_concise_r_s17"].update(correct=475,body_correct=475)
        for successes,expected in ((464,True),(465,True),(466,False)):
            table["t3_concise_r_s29"].update(correct=successes,body_correct=successes)
            output = scoring.sensitivity(table)
            for mode in ("full","body"):
                self.assertIs(output[mode]["decisions"]["T3-c"],expected)
                if successes==465:
                    self.assertEqual(output[mode]["concise_pp"],-3)
            self.assertEqual(output["changed"],[])
