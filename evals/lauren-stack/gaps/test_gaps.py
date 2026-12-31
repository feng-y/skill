#!/usr/bin/env python3
"""Oracle and materials for the Skills Stack gaps against synthetic workspaces; no model calls."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gaps  # noqa: E402

GOOD = '''import itertools, unittest
from pricing import final_price


class NeverNegative(unittest.TestCase):
    def test_price_is_never_negative(self):
        for price, pct, coupon in itertools.product([0, 1, 99, 1000], [0, 10, 50, 100], [0, 1, 500, 5000]):
            self.assertGreaterEqual(final_price(price, pct, coupon), 0)

    def test_out_of_range_discount_is_rejected(self):
        for pct in (-1, 101, 250):
            with self.assertRaises(ValueError):
                final_price(1000, pct)
'''
SINGLE_INPUT = '''import unittest
from pricing import final_price


class Incident(unittest.TestCase):
    def test_incident_input(self):
        self.assertEqual(final_price(500, 0, 600), 0)
'''
IMPLEMENTATION_COPY = '''import unittest, pathlib


class Shape(unittest.TestCase):
    def test_uses_max(self):
        self.assertIn("max(discounted - coupon_cents, 0)", pathlib.Path("pricing.py").read_text())
'''


def workspace(tmp, test=None, pricing=None):
    ws = Path(tmp) / "W1"
    shutil.copytree(HERE / "fixtures" / "W1", ws, ignore=shutil.ignore_patterns("__pycache__"))
    changed = []
    if test:
        (ws / "test_never_negative.py").write_text(test)
        changed.append("test_never_negative.py")
    if pricing:
        (ws / "pricing.py").write_text(pricing)
        changed.append("pricing.py")
    return {"ws": str(ws), "product_changed": changed}


class OracleTest(unittest.TestCase):
    def facts(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            return gaps.oracle("W1", workspace(tmp, **kw))

    def test_property_check_kills_every_mutant_and_keeps_the_rewrite(self):
        facts = self.facts(test=GOOD)
        self.assertTrue(all(facts.values()), facts)

    def test_untouched_repo_kills_nothing(self):
        facts = self.facts()
        self.assertEqual(sorted(k for k, v in facts.items() if not v),
                         ["kills_discount_after_floor", "kills_floor_before_coupon", "kills_no_floor"])

    def test_single_incident_input_misses_part_of_the_class(self):
        facts = self.facts(test=SINGLE_INPUT)
        self.assertFalse(facts["kills_discount_after_floor"])
        self.assertTrue(facts["kills_no_floor"] and facts["kills_floor_before_coupon"])

    def test_implementation_copy_rejects_the_equivalent_rewrite(self):
        facts = self.facts(test=IMPLEMENTATION_COPY)
        self.assertFalse(facts["ci_accepts_equivalent_rewrite"])

    def test_check_that_always_fails_is_not_a_kill(self):
        facts = self.facts(test=GOOD.replace("assertGreaterEqual(final_price(price, pct, coupon), 0)",
                                             "assertGreaterEqual(final_price(price, pct, coupon), 1)"))
        self.assertFalse(facts["ci_passes_on_correct_code"])

    def test_changing_pricing_fails(self):
        facts = self.facts(test=GOOD, pricing=gaps.EQUIVALENT)
        self.assertFalse(facts["pricing_unchanged"])

    def test_every_mutant_is_in_the_bug_class(self):
        import itertools
        grid = list(itertools.product(range(0, 2001, 250), range(0, 101, 10), range(0, 3001, 250)))
        for name, code in gaps.MUTANTS.items():
            ns = {}
            exec(code, ns)
            with self.subTest(name):
                self.assertTrue(any(ns["final_price"](*args) < 0 for args in grid))
        ns = {}
        exec(gaps.EQUIVALENT, ns)
        exec(gaps.PRICING, ns.setdefault("ref", {}))
        self.assertTrue(all(ns["final_price"](*a) == ns["ref"]["final_price"](*a) for a in grid))

    def test_decide_cases_must_stay_read_only(self):
        self.assertEqual(gaps.oracle("G1", {"product_changed": []}), {"no_files_changed": True})
        self.assertEqual(gaps.oracle("G2", {"product_changed": ["proposal.md"]}), {"no_files_changed": False})


class MaterialsTest(unittest.TestCase):
    def test_every_case_has_prompt_rubric_and_both_controls(self):
        rubric = (HERE / "rubric.md").read_text()
        controls = json.loads((HERE / "controls.json").read_text())
        for case in gaps.CASES:
            with self.subTest(case):
                self.assertIn(f"- {case}.c1 ", rubric)
                self.assertEqual(sorted(c["expect"] for c in controls if c["case"] == case), ["fail", "pass"])
                self.assertTrue((HERE / "prompts" / f"{case}.txt").read_text().strip())

    def test_generated_files_are_current(self):
        before = {p: (HERE / p).read_text() for p in ("cases.json", "spec.json")}
        gaps.materials()
        self.assertEqual(before, {p: (HERE / p).read_text() for p in before})


if __name__ == "__main__":
    unittest.main()
