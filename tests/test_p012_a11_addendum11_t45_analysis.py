import unittest

from operations.p012 import a11_addendum11_t45_analysis as t


class Replication(unittest.TestCase):
    def test_holdout_only(self):
        rates=t.RATES
        for winner in rates:
            counts={k:50+int(k==winner) for k in rates}
            self.assertEqual(t.select(counts),winner)
        with self.assertRaises(ValueError):
            t.select(dict.fromkeys(rates,80))
        with self.assertRaises(ValueError):
            t.select({rates[0]:200,rates[1]:300})

    def test_exact_thresholds(self):
        grid={task:{"rates":{r:{"L_minus_R":{"delta_pp":3},"P_minus_L":{"delta_pp":3}}
                             for r in t.a.LOWER}} for task in t.TASKS}
        extra={model:{29:{"L_minus_R":{"delta_pp":3}}} for model in (t.a.M4,t.a.M9)}
        self.assertTrue(all(t.decisions(grid,extra).values()))
        grid['gsm8k']['rates'][t.a.LOWER[1]]['L_minus_R']['delta_pp']=2.999
        extra[t.a.M9][29]['L_minus_R']['delta_pp']=2.999
        self.assertEqual(t.decisions(grid,extra),{"T4-a":True,"T4-b":False,"T4-c":True,"T5-a":False})

    def test_incomplete_comparison(self):
        with self.assertRaises(ValueError):
            t.stat(dict(L=[1]*1319,P=[0]*1319,R=[1]*1318))
