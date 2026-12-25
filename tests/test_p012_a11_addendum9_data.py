import json
import sqlite3
import unittest

from experiments.p012 import a11_addendum9_data as d


class RedrawTests(unittest.TestCase):
    def setUp(self):
        self.ids = list(range(7397))
        self.order = {"full_eligible_order": self.ids, "holdout500": self.ids[:500],
                      "training4096": self.ids[500:4596], "demonstrations": list(range(-4, 0))}
        self.row = {"task": "math", "parent_id": 1, "solution_hash": "a",
                    "training_tokens": {"llama3": 35, "qwen": 4096}}

    def test_frozen_split(self):
        self.assertEqual(d.check_order("gsm8k", self.order), set(self.ids[500:]))
        for key, val in [("demonstrations", [1000, -1, -2, -3]), ("holdout500", self.ids[1:501]),
                         ("full_eligible_order", self.ids[:-1] + [500]),
                         ("training4096", self.ids[501:4597])]:
            with self.assertRaises(ValueError):
                d.check_order("gsm8k", dict(self.order, **{key: val}))

    def test_cutoff_inclusive_both_families(self):
        self.assertEqual(d.distribution([self.row], "qwen")["max"], 4096)
        for name in ("qwen", "llama3"):
            with self.assertRaises(ValueError):
                d.distribution([dict(self.row, training_tokens={name: 4097})], name)

    def test_overlap_wrong_task_order_and_duplicates_fail(self):
        other = dict(self.row, parent_id=2)
        for rows, task, ids, k, held in [
            ([self.row], "math", [1], 1, {1}), ([self.row], "gsm8k", [1], 1, set()),
            ([self.row, other], "math", [2, 1], 1, set()), ([self.row] * 2, "math", [1], 2, set()),
        ]:
            with self.assertRaises(ValueError):
                d.validate_rows(rows, task, ids, k, held)

    def test_shared_rows_are_exact_not_just_parent_ids(self):
        short = list(range(512))
        wide = list(range(4096))
        many = [x for x in short for _ in range(8)]
        d.check_nesting(short, wide, many)
        for rows in (wide, many):
            copy = rows.copy()
            rows[8] = -1
            with self.assertRaises(ValueError):
                d.check_nesting(short, wide, many)
            rows[:] = copy

    def test_undersupplied_parent_is_never_replaced(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE solutions(parent,hash,solution,expected_answer,shard,source_row);
            ATTACH DATABASE ':memory:' AS lens;
            CREATE TABLE lens.lengths(source_rowid,qwen_tokens,llama_tokens);
        """)
        parent = dict(id="p", key="key", task="gsm8k", problem="problem", level=None)
        for i in range(1, 10):
            db.execute("INSERT INTO solutions VALUES ('p',?,'sol','1','shard',?)", (str(i), i))
            db.execute("INSERT INTO lens.lengths VALUES (?,?,?)", (i, 4097 if i == 8 else 10, 4097 if i == 9 else 20))
        with self.assertRaises(ValueError):
            d.choose(db, parent)
        db.execute("UPDATE lens.lengths SET llama_tokens=4096 WHERE source_rowid=9")
        selected = d.choose(db, parent)
        self.assertEqual({r["solution_hash"] for r in selected}, set("12345679"))
        self.assertEqual(selected, d.choose(db, parent))

    def test_manifest_coverage(self):
        manifest = json.loads((d.REVIEW / "DATA.json").read_text())
        self.assertEqual(manifest["protocol"], d.PROTOCOL)
        self.assertEqual(sorted(manifest["tasks"]), ["gsm8k", "math"])
        self.assertEqual(d.REDRAWS, (20261203, 20261204, 20261205))
        for task, item in manifest["tasks"].items():
            self.assertEqual(item["holdout500"]["rows"], 500)
            self.assertEqual(item["reconstructed_c6_rows"], 36768)
            self.assertEqual(sorted(item["draws"]), list(map(str, d.REDRAWS)))
            for seed, spec in item["draws"].items():
                self.assertEqual(len(spec["files"]), 3)
                if task == "gsm8k":
                    first = spec["files"]["p512_k1.jsonl"]
                    self.assertEqual(first["sha256"], d.read(d.S1)["tasks"][task][f"s1_{seed}.jsonl"]["sha256"])
                for p, k in d.SHAPES:
                    info = spec["files"][f"p{p}_k{k}.jsonl"]
                    self.assertEqual((info["parents"], info["paths_per_parent"], info["rows"]), (p, k, p*k))
                    self.assertEqual((info["holdout_overlap"], info["demonstration_overlap"]), (0, 0))
                    for family in ("qwen", "llama3"):
                        self.assertLessEqual(info["training_tokens"][family]["max"], 4096)
