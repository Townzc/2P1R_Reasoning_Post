import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

from operations.p012 import a11_published_checkpoints as public


class CheckpointPublicationTest(unittest.TestCase):
    def test_metadata_archive_and_two_routes_must_match_the_published_git_blobs(self):
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home)
            (folder / "routing").mkdir()
            stem = "endpoint"
            files, routes = {}, {}
            for name, catalogue in ((stem + ".json", files), (stem + ".zip", files),
                                    ("routing/endpoint_train.json", routes), ("routing/endpoint_eval.json", routes)):
                p = folder / name
                p.write_bytes(hashlib.sha256(name.encode()).digest())
                sha = subprocess.check_output(["git", "hash-object", "--no-filters", str(p)], text=True).strip()
                catalogue[p.name] = {"sha": sha, "size": p.stat().st_size}
            meta = {"science_commit": public.storage.SCIENCE, "review": public.storage.REVIEW,
                    "phase_route_sha256": {k: public.storage.digest(folder / "routing" / f"endpoint_{k}.json") for k in ("train", "eval")}}
            self.assertTrue(public.evidence_matches(folder, stem, meta, files, routes))
            (folder / "routing/endpoint_eval.json").write_bytes(b"x" * 32)
            self.assertFalse(public.evidence_matches(folder, stem, meta, files, routes))
            self.assertFalse(public.evidence_matches(folder, stem, meta, {}, routes))
            with self.assertRaises(ValueError):
                public.evidence_matches(folder, stem, {**meta, "science_commit": "changed"}, files, routes)
