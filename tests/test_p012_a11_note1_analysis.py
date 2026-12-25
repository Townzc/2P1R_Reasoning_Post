"""Synthetic Note 1 checks. Nothing here reads or generates model outputs."""
import json
import unittest
from unittest.mock import patch

from operations.p012 import a11_note1_analysis as n

LI, QI = n.c1.MODELS
D = n.DRAWS


def endpoint(task="math", model=LI, draw=D[0], arm="L", epoch=None, lr=n.LR, **extra):
    return dict(task=task, model=model, draw=draw, arm=arm, lr=lr,
                epoch=n.c1.EPOCHS[arm][-1] if epoch is None else epoch, **extra)


def bits(hits, total=100):
    return {f"q{i}": int(i < hits) for i in range(total)}


def token_row(arm="L", e=2, train=85, held=55, total=100, **fields):
    parts = {"train": dict(target_tokens=total, correct=train, loss_sum=total/2),
             "held": dict(target_tokens=100, correct=held, loss_sum=12)}
    return endpoint(arm=arm, epoch=e, identity="original", m1=parts, **fields)


def m1_rows():
    return [token_row(a, e, train, held, task=t, model=m, draw=d) for t, m in n.SETTINGS
            for d in D for a, e, train, held in (("L", 2, 85, 55), ("R", 8, 97, 54), ("R", 16, 99, 54))]


def val_rows(expand=False):
    rates = n.c1.GRIDS["math"] + ((1e-7,) if expand else ())
    return [endpoint(draw=d, lr=r, val_correct=(300 if expand and r in (1e-7, 3e-7) else
                                               200 if r == 1e-6 else 199),
                     greedy=bits(28 if r == (1e-7 if expand else 1e-6) else 99))
            for d in D for r in rates]


def prompt(test=25):
    return dict(task="math", model=LI, validation=dict(zip(n.PROMPTS, (21, 21, 20))),
                selected="omi2", test_correct=test)


def sample_rows(p=53, l=50, r=35):
    return [endpoint(draw=d, arm=a, model=m, identity="original", m3=bits(hits))
            for d in D for m in (LI, QI) for a, hits in (("L", l), ("P", p), ("R", r), ("K8", 47))]


class NoteTests(unittest.TestCase):
    def setUp(self):
        sizes = patch.dict(n.c1.N, math=100, gsm8k=100)
        sizes.start()
        self.addCleanup(sizes.stop)

    def test_seven_predictions_at_boundaries(self):
        with patch.object(n.c1, "REPLICATES", 1000):
            result = n.analyze(m1_rows()+sample_rows(), val_rows(), [prompt()])
        self.assertEqual(result["predictions"], dict.fromkeys(n.PREDICTIONS, True))
        self.assertEqual(result["m3"]["missing"], [])
        self.assertEqual(result["m2"]["settings"][0]["primary_L"]["minus_untuned_pp"], 3)
        pl = result["m3"]["by_model"][LI]["contrasts"]["P_minus_L"]["pooled"]
        self.assertEqual(pl["delta_pp"], 3)
        self.assertGreater(pl["upper95_pp"], 3)
        self.assertNotIn("classification", pl)
        json.dumps(result, allow_nan=False)

    def test_missing_is_never_a_negative_vote(self):
        result = n.analyze([])
        self.assertEqual(result["predictions"], dict.fromkeys(n.PREDICTIONS))
        self.assertEqual(len(result["m3"]["missing"]), 24)
        self.assertEqual(len(result["m1"]["missing_core_and_known_extensions"]), 264)
        self.assertEqual(len(result["m2"]["missing"]), 4)
        missing = n.analyze(m1_rows()[1:], val_rows()[:-1], [prompt()])["predictions"]
        self.assertIsNone(missing["N1-a"])
        self.assertIsNone(missing["N1-c"])
        self.assertIsNone(missing["N2-b"])
        self.assertTrue(missing["N1-b"] and missing["N2-a"])

    def test_weighted_accuracy_nll_and_untuned(self):
        data = [token_row(train=hits, total=size, draw=d) for d, hits, size in
                zip(D, (1, 0, 99), (1, 1, 100))]
        data.extend(token_row(arm="base", e=0, lr=0, draw=d) for d in D)
        result = n.analyze(data)["m1"]
        self.assertEqual(len(result["pooled"]), 2)
        train = next(row for row in result["pooled"] if row["arm"] == "L")["train"]
        self.assertAlmostEqual(train["accuracy_pct"], 10000/102)
        self.assertEqual(train["loss_sum"], 51)
        self.assertEqual(train["loss_per_token"], 0.5)
        conditions = next(row for row in result["per_setting"] if row["task"] == "math"
                          and row["model"] == LI)["conditions"]
        self.assertTrue(conditions["N1-a"])

    def test_strict_held_and_train_cutoffs(self):
        rows = m1_rows()
        rows[0]["m1"]["train"]["correct"] -= 1
        rows[1]["m1"]["train"]["correct"] -= 1
        rows[2]["m1"]["held"]["correct"] += 3
        result = n.analyze(rows)["predictions"]
        for name in ("N1-a", "N1-b", "N1-c"):
            self.assertIs(result[name], False)

    def test_credential_free_identity_and_exclusion(self):
        row = token_row()
        hashes = {"shard1": "a"*64, "shard2": "b"*64}
        replay = dict(row, identity="sha256_replay", weights_sha256=hashes, original_weights_sha256=hashes)
        accepted = n.analyze([replay])
        self.assertEqual(accepted["identity"]["included"][0]["status"], "sha256_replay")
        rejected = n.analyze([dict(replay, original_weights_sha256={"shard1": "a"*64}),
                              dict(replay, weights_sha256=None), dict(row, identity="near_match")])
        self.assertEqual(len(rejected["identity"]["excluded"]), 3)
        self.assertEqual(rejected["m1"]["by_draw"], [])
        separate = dict(replay)
        del separate["m1"]
        separate["m3"] = bits(10)
        self.assertEqual(len(n.analyze([replay, separate])["m1"]["by_draw"]), 1)
        with self.assertRaisesRegex(ValueError, "different weights"):
            n.analyze([replay, dict(separate, weights_sha256="c"*64, original_weights_sha256="c"*64)])

    def test_invalid_or_duplicate_measurements(self):
        for row in (token_row(train=-1), token_row(train=101), token_row(total=0), token_row(e=8)):
            with self.assertRaises(ValueError):
                n.analyze([row])
        row = token_row()
        row["m1"]["held"]["loss_sum"] = float("nan")
        with self.assertRaisesRegex(ValueError, "loss"):
            n.analyze([row])
        with self.assertRaisesRegex(ValueError, "Duplicate M1"):
            n.analyze([token_row(), token_row()])

    def test_validation_only_and_one_expansion(self):
        self.assertEqual(n.select_prompt(dict(zip(n.PROMPTS, (41, 42, 42)))), "li_release_math")
        with self.assertRaisesRegex(ValueError, "Prompt choice"):
            n.analyze([], [], [dict(prompt(), selected="li_release_math")])
        # Losing rates score 99% on the test set. The winner scores only 28%.
        test = n.analyze([], val_rows(True), [prompt(26)])
        self.assertTrue(test["predictions"]["N2-a"])
        self.assertFalse(test["predictions"]["N2-b"])
        sel = test["m2"]["settings"][0]["primary_L"]
        self.assertEqual(sel["selected_rates"], dict.fromkeys(D, 1e-7))
        self.assertEqual(sel["pooled_accuracy_pct"], 28)
        self.assertIsNone(n.analyze([], val_rows(True)[:-1], [prompt()])["predictions"]["N2-b"])
        with self.assertRaisesRegex(ValueError, "Untriggered"):
            n.analyze([], val_rows()+[val_rows(True)[-1]], [prompt()])
        pending = n.analyze([], val_rows(), [prompt(None)])["predictions"]
        self.assertIsNone(pending["N2-a"])
        self.assertIsNone(pending["N2-b"])

    def test_sampling_intervals_and_pairing(self):
        # Same raw test question sampled jointly across three draws.
        rows = [r for r in sample_rows(p=46, r=47) if r["arm"] != "K8" and r["model"] == LI]
        result = n.analyze(rows)
        self.assertFalse(result["predictions"]["N3-a"])  # 3 pp but lower bound touches zero
        self.assertFalse(result["predictions"]["N3-b"])
        contrasts = result["m3"]["by_model"][LI]["contrasts"]
        lr = contrasts["L_minus_R"]
        self.assertEqual(lr["pooled"]["lower95_pp"], 0)
        self.assertEqual(lr["pooled"]["draws_sha256"], lr["by_draw"][D[0]]["draws_sha256"])
        self.assertEqual(result["bootstrap"]["replicates"], 10000)
        self.assertEqual(result["bootstrap"]["seed"], 20261217)
        with self.assertRaisesRegex(ValueError, "paired"):
            bad = dict(rows[0]["m3"])
            bad["another"] = bad.pop("q0")
            n.analyze(rows[:-1]+[dict(rows[-1], m3=bad)])
        for bad in [dict(rows[0], lr=1e-6), dict(rows[0], task="gsm8k"),
                    dict(rows[0], arm="R", epoch=8), dict(rows[0], m3={0: 1})]:
            with self.assertRaises(ValueError):
                n.analyze([bad])

    def test_missing_sampling_and_negative_three_inclusive(self):
        with patch.object(n.c1, "REPLICATES", 1000):
            rows = sample_rows(p=47)
            result = n.analyze([r for r in rows if (r["model"], r["arm"], r["draw"]) != (LI, "R", D[-1])])
        self.assertIsNone(result["predictions"]["N3-a"])
        self.assertTrue(result["predictions"]["N3-b"])
        self.assertEqual(len(result["m3"]["missing"]), 1)
        lr = result["m3"]["by_model"][LI]["contrasts"]["L_minus_R"]
        self.assertIsNone(lr["pooled"])
        self.assertEqual(set(lr["by_draw"]), set(D[:2]))


if __name__ == "__main__":
    unittest.main()
