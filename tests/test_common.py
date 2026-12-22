"""Tests for labs.common fixture integrity, validation, and CLI contracts."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from labs import common

REPO = Path(__file__).resolve().parent.parent
MODULES = [
    ("ch01", "labs.ch01_placement"),
    ("ch02", "labs.ch02_fit"),
    ("ch03", "labs.ch03_local"),
    ("ch04", "labs.ch04_bundle"),
    ("ch05", "labs.ch05_ready"),
    ("ch06", "labs.ch06_batch"),
    ("ch07", "labs.ch07_load"),
    ("ch08", "labs.ch08_scale"),
    ("ch09", "labs.ch09_ledger"),
    ("ch10", "labs.ch10_prompt"),
    ("ch11", "labs.ch11_rollout"),
]


class TestCommonFixtures(unittest.TestCase):
    def test_manifest_and_fixtures_load_cleanly(self):
        data = common.load_fixtures()
        self.assertEqual(set(data), {"paper", "campaign", "policy"})
        self.assertEqual(data["policy"]["schema"], 1)

    def test_duplicate_key_rejected(self):
        with self.assertRaises(common.FixtureError):
            common.decode(b'{"a": 1, "a": 2}')

    def test_float_and_nonfinite_rejected(self):
        for payload in (b'{"x": 1.5}', b'{"x": NaN}', b'{"x": Infinity}'):
            with self.subTest(payload=payload):
                with self.assertRaises(common.FixtureError):
                    common.decode(payload)

    def test_tampered_fixture_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "fixtures"
            shutil.copytree(common.FIXTURES, dst)
            target = dst / "policy.json"
            target.write_bytes(target.read_bytes() + b" ")
            with self.assertRaises(common.FixtureError):
                common.load_fixtures(dst)

    def test_unexpected_extra_file_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "fixtures"
            shutil.copytree(common.FIXTURES, dst)
            (dst / "extra.json").write_bytes(b"{}\n")
            with self.assertRaises(common.FixtureError):
                common.load_fixtures(dst)

    def test_missing_file_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "fixtures"
            shutil.copytree(common.FIXTURES, dst)
            (dst / "campaign.json").unlink()
            with self.assertRaises(common.FixtureError):
                common.load_fixtures(dst)

    def test_cli_tamper_exits_2_without_partial_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "fixtures"
            shutil.copytree(common.FIXTURES, dst)
            (dst / "paper.json").write_bytes(b"corrupt")
            code = (
                "import pathlib, sys; "
                "from labs import common, ch01_placement; "
                f"common.FIXTURES = pathlib.Path({str(dst)!r}); "
                "sys.exit(common.main('ch01', ch01_placement.evaluate_case, ['--case', 'paper']))"
            )
            proc = subprocess.run(
                [sys.executable, "-B", "-c", code],
                cwd=REPO, capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, "")
            self.assertIn("invalid fixture or input", proc.stderr)

    def test_cli_bad_case_argument_exits_2(self):
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "labs.ch01_placement", "--case", "invalid"],
            cwd=REPO, capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 2)

    def test_all_modules_cli_paper_and_campaign_json(self):
        for chapter, module in MODULES:
            for mode in ("paper", "campaign"):
                with self.subTest(module=module, mode=mode):
                    p1 = subprocess.run(
                        [sys.executable, "-B", "-m", module, "--case", mode, "--json"],
                        cwd=REPO, capture_output=True, text=True,
                    )
                    p2 = subprocess.run(
                        [sys.executable, "-B", "-m", module, "--case", mode, "--json"],
                        cwd=REPO, capture_output=True, text=True,
                    )
                    self.assertEqual(p1.returncode, 0, p1.stderr)
                    self.assertEqual(p1.stdout, p2.stdout)
                    self.assertTrue(p1.stdout.endswith("\n"))
                    report = json.loads(p1.stdout)
                    self.assertEqual(report["chapter"], chapter)
                    self.assertEqual(report["mode"], mode)
                    self.assertEqual(report["mismatches"], [])

                    ptxt = subprocess.run(
                        [sys.executable, "-B", "-m", module, "--case", mode],
                        cwd=REPO, capture_output=True, text=True,
                    )
                    self.assertEqual(ptxt.returncode, 0, ptxt.stderr)
                    self.assertEqual(ptxt.stdout, common.render_text(report))


if __name__ == "__main__":
    unittest.main()
