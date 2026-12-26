import unittest
from operations.p012 import a11_addendum12_check as c


def rows(a=0,b=0,step65=0,last=0):
    def value(i):
        if 50<=i<=64:return a
        if 66<=i<=80:return b
        if i==65:return step65
        if i==128:return last
        return 0
    return [dict(step=i,control_loss=0,trial_loss=value(i)) for i in range(1,129)]


class RestoreCriterion(unittest.TestCase):
    def test_exact_first_half_requires_exact_rest(self):
        self.assertTrue(c.decision(rows())["passed"])
        self.assertFalse(c.decision(rows(last=1e-10))["passed"])
        self.assertFalse(c.decision(rows(step65=.00001))["passed"])

    def test_noisy_boundary_is_inclusive(self):
        self.assertTrue(c.decision(rows(.0001,.002))["passed"])
        self.assertFalse(c.decision(rows(.0001,.002001))["passed"])
        self.assertTrue(c.decision(rows(.001,.003))["passed"])
        self.assertFalse(c.decision(rows(.001,.003001))["passed"])

    def test_window_excludes_65_and_81(self):
        x=rows(.0001,.002,step65=3,last=3)
        x[80]["trial_loss"]=3
        self.assertTrue(c.decision(x)["passed"])
        for i in (66,80):
            x[i-1]["trial_loss"]=.003
            self.assertFalse(c.decision(x)["passed"])
            x[i-1]["trial_loss"]=.002
