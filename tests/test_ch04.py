"""Regression tests for Chapter 4 sealed release bundle lab."""

import unittest

from labs import ch04_bundle, common


class TestCh04Bundle(unittest.TestCase):
    def test_sealed_bundle_allows_load(self):
        manifest = ch04_bundle.resolve(ch04_bundle.LABELS, ch04_bundle.RESOLVED, b"abc")
        self.assertEqual(ch04_bundle.check(manifest, ch04_bundle.PINS), ("ALLOW", "load"))

    def test_digest_and_field_drift_block_before_load(self):
        bad_bytes = ch04_bundle.resolve(ch04_bundle.LABELS, ch04_bundle.RESOLVED, b"abd")
        self.assertEqual(ch04_bundle.check(bad_bytes, ch04_bundle.PINS), ("BLOCK", "model"))

        for field, value in (
            ("image", "0" * 64),
            ("revision", "M2"),
            ("tokenizer", "T2"),
            ("prompt", "1" * 64),
            ("settings", "max_seq=16"),
            ("policy", "R2"),
        ):
            with self.subTest(field=field):
                mutated = dict(ch04_bundle.PINS, **{field: value})
                self.assertEqual(ch04_bundle.check(mutated, ch04_bundle.PINS), ("BLOCK", field))

    def test_bundle_id_changes_with_any_field(self):
        base = ch04_bundle.PINS
        prev = dict(base, revision="M0")
        self.assertNotEqual(ch04_bundle.bundle_id(base), ch04_bundle.bundle_id(prev))

    def test_payload_override_cannot_hide_actual_digest(self):
        policy = {"revision": "R1", "chapters": {
            "ch04": {"pins": ch04_bundle.PINS}}}
        candidate = dict(label="sealed", catalog=ch04_bundle.RESOLVED,
                         data="abd", overrides={"model": ch04_bundle.PINS["model"]})
        result, _ = ch04_bundle.evaluate_case(candidate, policy, {"operating": True})
        self.assertEqual(result["decision"], "BLOCK")
        self.assertEqual(result["effects"], [])
        self.assertEqual(result["metrics"]["manifest"]["model"], ch04_bundle.digest(b"abd"))

    def test_paper_and_campaign_reports(self):
        fixtures = common.load_fixtures()
        for mode in ("paper", "campaign"):
            report = common.run_chapter("ch04", mode, fixtures, ch04_bundle.evaluate_case)
            self.assertEqual(report["mismatches"], [])
            self.assertEqual(report["decision"], "ALLOW")


if __name__ == "__main__":
    unittest.main()
