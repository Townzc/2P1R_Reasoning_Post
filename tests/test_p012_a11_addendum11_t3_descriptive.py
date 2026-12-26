"""Offline descriptive tests, without model calls or private examples."""
from copy import deepcopy
import unittest
from operations.p012 import a11_addendum11_t3_descriptive as desc
from operations.p012.a11_addendum11_pilot_data import Stop


class Descriptive(unittest.TestCase):
    def test_first_box(self):
        self.assertEqual(desc.first_boxed(r"a \boxed { \frac{2}{3} } b \boxed{4}"),r"\frac{2}{3}")
        self.assertEqual(desc.first_boxed(r"\boxed{a\}b} \boxed{c}"),r"a\}b")
        self.assertEqual(desc.first_boxed(r"\boxed{a\\} \boxed{b}"),r"a\\")
        self.assertEqual(desc.first_boxed(r"\boxed{2} more \boxed{"),"2")
        self.assertIsNone(desc.first_boxed(r"\boxed{} \boxed{later}"))
        self.assertIsNone(desc.first_boxed(r"\boxed{error \boxed{later}"))
        self.assertIsNone(desc.first_boxed("none"))

    def test_all_questions_and_undefined(self):
        rows=[dict(uid=i,sdk_stop=i<312,finished=False,correct=i<350,first_boxed=True,first_correct=i<380)
              for i in range(1000)]
        result=desc.aggregate(rows)
        self.assertEqual(result["natural"]["rate"],.312)
        self.assertEqual(result["first_accuracy"],.38)
        self.assertIsNone(result["registered"]["accuracy"])
        with self.assertRaises(Stop):
            desc.aggregate(rows[:-1])

    def test_inclusive_three_and_strict_seventy(self):
        rows={}
        for s in (17,29):
            for arm in ("l","r"):
                rows[f"t3_thinking_{arm}_s{s}"]=dict(questions=1000,
                  registered=dict(stopped=600,correct=318 if arm=="r" else 300),
                  natural=dict(stopped=700,correct=372 if arm=="r" else 350))
        result=desc.decisions(rows)
        self.assertEqual(result["registered"]["decisions"],{"T3-b":True,"T3-f":True})
        self.assertEqual(result["natural"]["decisions"],{"T3-b":False,"T3-f":False})
        self.assertEqual(result["changed"],["T3-b","T3-f"])
        rows["t3_thinking_l_s17"]["registered"]=dict(stopped=0,correct=0)
        self.assertIsNone(desc.decisions(rows)["registered"]["decisions"]["T3-f"])

    def test_equal_seed_weighting(self):
        rows={}
        for s in (17,29):
            for arm in ("l","r"):
                n=100 if s==17 else 1000
                hits=(60 if s==17 else 460) if arm=="r" else n//2
                counts=dict(stopped=n,correct=hits)
                rows[f"t3_thinking_{arm}_s{s}"]=dict(questions=1000,registered=counts,natural=counts)
        result=desc.decisions(rows)
        self.assertEqual(result["registered"]["conditional_gain_pp"],3.)
        self.assertTrue(result["natural"]["decisions"]["T3-f"])


if __name__=="__main__":
    unittest.main()
