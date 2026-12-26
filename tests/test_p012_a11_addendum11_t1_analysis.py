import unittest

from operations.p012 import a11_addendum11_t1_analysis as a


class T1(unittest.TestCase):
    def test_threshold_and_same_sign(self):
        plus = [1]*15+[0]*485
        result = a.paired({17:plus,29:plus})
        self.assertEqual(result["delta_pp"],3.0)
        self.assertEqual(result["classification"],"clear")
        reference = a.c1.bootstrap(plus)
        self.assertEqual(result["draws_sha256"],reference["draws_sha256"])
        result = a.paired({17:[1]*500,29:[0]*500})
        self.assertEqual(result["classification"],"indeterminate")
        self.assertEqual(a.paired({17:plus,29:[-x for x in plus]})["classification"],"equivalent")

    def test_decisions(self):
        s = {"long":{"L_minus_R":{"classification":"clear"},"P_minus_L":{"classification":"equivalent"}},
             "concise":{"L_minus_R":{"classification":"clear"}},"concise_minus_long_repeat_cost":{"delta_pp":5.}}
        q = {"long":{"L":{"delta_pp":.1},"P":{"delta_pp":.1}}}
        self.assertTrue(all(a.predictions(s,q).values()))
        q["long"]["P"]["delta_pp"] = 0
        s["concise_minus_long_repeat_cost"]["delta_pp"]=4.99
        observed = a.predictions(s,q)
        self.assertFalse(observed["T1-b"])
        self.assertFalse(observed["T1-d"])

    def test_corrupt_vectors(self):
        for item in ({17:[1]*500},{17:[1]*10,29:[1]*10},{17:[1.5]*500,29:[1]*500}):
            with self.assertRaises(ValueError):
                a.paired(item)

    def test_public_baseline_math500(self):
        keys,request = a.baseline()
        self.assertEqual(len(keys),500)
        self.assertEqual(sum(keys.values()),409)
        self.assertEqual(request["model"],a.t.M4)
        self.assertEqual(a.prompt_fingerprint({"b":[2],"a":[1]}),a.prompt_fingerprint({"a":[1],"b":[2]}))
