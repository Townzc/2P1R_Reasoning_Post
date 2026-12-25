"""Selection of the common 512 problems, against the plain reading of the rule, on made-up outcomes.

    python -B check_a11_t3_teacher.py      (tree of fb84c51c5)
Rule: go through the T0 rows in order, up to four attempts each, keep the first success, stop at 512.
"""
from pathlib import Path
import random
import sys

sys.path.insert(0, str(Path.cwd()))
from operations.p012 import a11_addendum11_t3_teacher as t

waste, waves = [], []
for case in range(300):
    rng = random.Random(case)
    rows = [dict(uid=str(i), index=i+rng.randint(0, 3)+4*i, rank=i, problem="x") for i in range(1, 1500)]
    p = rng.choice((.35, .56, .8))
    luck = {r["uid"]: [rng.random() < p for _ in range(4)] for r in rows}
    kept = {r["uid"]: ({"ids": [0]}, 1) for r in rows[:64] if any(luck[r["uid"]])}
    by_seed = {30000+4*r["index"]+a: luck[r["uid"]][a-1] for r in rows for a in (1, 2, 3, 4)}

    class Fake:
        live = False
        sizes = []

        def prompt(self, problem, teacher):
            return [1]

        def sample(self, req, *, teacher, reservation):
            assert teacher and len(req) <= 64
            self.sizes.append(len(req))
            return [dict(tokens=[s, t.d.TSTOP], stop_reason="stop") for _, _, s in req], 0, dict(uncached_upper_usd="0")

        def judge(self, r, a):
            return ("accepted", {"ids": [1]}) if by_seed[a["tokens"][0]] else ("answer", None)

    f = Fake()
    f.sizes = []
    _, got = t.collect(f, f, rows, kept, target=512)
    want = [r["uid"] for r in rows if any(luck[r["uid"]])][:512]
    assert got["selected"] == want and want[-1] == rows[got["through"]-1]["uid"]
    need = sum((luck[r["uid"]]+[True]).index(True)+1 if any(luck[r["uid"]]) else 4 for r in rows[64:got["through"]])
    assert sum(f.sizes) == need == len(got["attempts"])
    waves.append(len(f.sizes))
print("300 cases: same 512 problems, same order, no extra requests. Waves per case:", min(waves), "to", max(waves))
