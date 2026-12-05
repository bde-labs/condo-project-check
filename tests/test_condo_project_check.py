import contextlib
import copy
import io
import json
import os
import unittest
from typing import Any, Dict, List, Tuple

from condo_project_check.checks import evaluate
from condo_project_check.cli import main
from condo_project_check.model import InputError, Questionnaire, load_questionnaire
from condo_project_check.rules import all_tests, review_type

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def path(name: str) -> str:
    return os.path.join(ROOT, "samples", name)


def base(**kw: Any) -> Dict[str, Any]:
    """A 100-unit established project that passes every test on 2026-12-15."""
    o: Dict[str, Any] = {
        "application_date": "2026-12-15", "gse": "fannie", "occupancy": "principal",
        "project": {"total_units": 100, "attached": True, "master_association": False, "status": "established", "conveyed_units": 0, "developer_rental_units": 0},
        "delinquency": {"regular_60plus_units": 5, "special": []},
        "budget": {"assessment_income": "480000", "excluded_income": {"incidental": "0", "owner_utilities": "0", "reserve_account": "0", "special_assessment": "0"},
                   "reserve_allocation": "60000"},
        "owners": [],
        "space": {"total_sqft": "100000", "commercial_sqft": "0", "commercial_parking_sqft": "0", "in_sfha": False},
        "repairs": {"unfunded_12mo_total": "0", "critical_conditions": [], "evacuation_order": False},
        "stated": {"review_type": "full", "eligible": True, "failed_tests": []}}
    o.update(kw)
    return o


def build(o: Dict[str, Any]) -> Questionnaire:
    return load_questionnaire(json.dumps(o).encode("utf-8"))


def lines(o: Dict[str, Any]) -> List[str]:
    return [f.line("x") for f in evaluate(build(o))]


def problems(out: List[str]) -> List[str]:
    return [x for x in out if " error: " in x or " warn: " in x]


def has(out: List[str], text: str) -> bool:
    return any(text in x for x in out)


def verdict(o: Dict[str, Any], name: str) -> bool:
    q = build(o)
    found = [t.passed for t in all_tests(q, review_type(q)) if t.name == name]
    return all(found) and bool(found)


def edit(o: Dict[str, Any], section: str, **kw: Any) -> Dict[str, Any]:
    c = copy.deepcopy(o)
    c[section].update(kw)
    return c


def run_cli(args: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(args)
    return code, out.getvalue(), err.getvalue()


class CondoProjectTests(unittest.TestCase):
    def test_reserve_15pct_gate_2027_01_03_vs_01_04(self) -> None:
        early = base(application_date="2027-01-03")
        late = base(application_date="2027-01-04", stated={"review_type": "full", "eligible": False, "failed_tests": ["reserves"]})
        self.assertTrue(verdict(early, "reserves"))
        self.assertFalse(verdict(late, "reserves"))
        self.assertTrue(has(lines(early), "pass: reserve allocation 60000 of 480000 (12.50%), minimum 10% for an application dated 2027-01-03"))
        self.assertTrue(has(lines(late), "fail: reserve allocation 60000 of 480000 (12.50%), minimum 15% for an application dated 2027-01-04"))
        self.assertEqual(problems(lines(early)), [])
        self.assertEqual(problems(lines(late)), [])

    def test_reserve_denominator_excludes_cable_and_reserve_interest(self) -> None:
        excl = {"incidental": "25000", "owner_utilities": "0", "reserve_account": "12500", "special_assessment": "0"}
        o = base(budget={"assessment_income": "637500", "excluded_income": excl, "reserve_allocation": "60000"})
        self.assertTrue(has(lines(o), "reserve allocation 60000 of 600000 (10.00%), minimum 10%"))
        self.assertEqual(problems(lines(o)), [])
        wrong = base(budget=o["budget"], stated={"review_type": "full", "eligible": False, "failed_tests": ["reserves"]})
        out = lines(wrong)
        self.assertTrue(has(out, "x delinquency-and-reserves error: reserves: stated as failed but recomputed as passed"))
        self.assertTrue(has(out, "x review-type error: eligible: expected true, stated false"))
        plain = base(budget=dict(o["budget"], excluded_income=dict(excl, incidental="0", reserve_account="0")))
        self.assertTrue(has(lines(plain), "60000 of 637500 (9.41%)"))

    def test_baseline_study_rejected_after_2026_08_03(self) -> None:
        study = {"age_years": 2, "highest_recommended": "40000", "method": "baseline"}
        budget = {"assessment_income": "480000", "excluded_income": {"incidental": "0", "owner_utilities": "0", "reserve_account": "0", "special_assessment": "0"},
                  "reserve_allocation": "40000", "reserve_study": study}
        before = base(application_date="2026-08-02", budget=budget)
        after = base(application_date="2026-08-03", budget=budget, stated={"review_type": "full", "eligible": False, "failed_tests": ["reserves"]})
        self.assertTrue(verdict(before, "reserves"))
        self.assertFalse(verdict(after, "reserves"))
        self.assertTrue(has(lines(after), "reserve study not accepted: baseline method is not accepted from 2026-08-03"))
        threshold = dict(budget, reserve_study=dict(study, method="threshold"))
        self.assertTrue(verdict(base(application_date="2026-08-03", budget=threshold), "reserves"))
        old = dict(budget, reserve_study=dict(study, age_years=4, method="full"))
        self.assertTrue(has(lines(base(budget=old)), "older than 3 years"))

    def test_delinquency_30_units_4_pass_5_fail(self) -> None:
        small = {"total_units": 30, "attached": True, "master_association": False, "status": "established", "conveyed_units": 0, "developer_rental_units": 0}
        four = base(project=small, delinquency={"regular_60plus_units": 4, "special": []})
        five = base(project=small, delinquency={"regular_60plus_units": 5, "special": []}, stated={"review_type": "full", "eligible": False, "failed_tests": ["delinquency"]})
        self.assertTrue(verdict(four, "delinquency"))
        self.assertFalse(verdict(five, "delinquency"))
        self.assertTrue(has(lines(five), "fail: regular dues 60+ days late: 5 of 30 units (16.66%), limit 15%"))
        self.assertEqual(problems(lines(four)) + problems(lines(five)), [])

    def test_special_assessments_not_summed(self) -> None:
        o = base(delinquency={"regular_60plus_units": 12, "special": [{"id": "roof", "units_60plus": 6}]})
        self.assertTrue(verdict(o, "delinquency") and verdict(o, "special:roof"))
        self.assertTrue(has(lines(o), "special assessment roof 60+ days late: 6 of 100 units (6.00%), limit 15%, tested on its own"))
        self.assertEqual(problems(lines(o)), [])
        bad = base(delinquency={"regular_60plus_units": 12, "special": [{"id": "roof", "units_60plus": 16}]}, stated={"review_type": "full", "eligible": False, "failed_tests": ["special:roof"]})
        self.assertFalse(verdict(bad, "special:roof"))
        self.assertEqual(problems(lines(bad)), [])

    def test_single_entity_20_units_cap_2_vs_21_units_cap_4(self) -> None:
        def owner(units: int) -> List[Dict[str, Any]]:
            return [{"entity": "Holder", "units": units, "excludable_units": {"vacant_marketed_sponsor": 0, "affordable_nonprofit": 0}}]

        def proj(n: int) -> Dict[str, Any]:
            return {"total_units": n, "attached": True, "master_association": False, "status": "established", "conveyed_units": 0, "developer_rental_units": 0}

        self.assertTrue(verdict(base(project=proj(20), owners=owner(2)), "single-entity"))
        self.assertFalse(verdict(base(project=proj(20), owners=owner(3)), "single-entity"))
        self.assertTrue(verdict(base(project=proj(21), owners=owner(4)), "single-entity"))
        self.assertFalse(verdict(base(project=proj(21), owners=owner(5)), "single-entity"))
        net = [{"entity": "Sponsor", "units": 6, "excludable_units": {"vacant_marketed_sponsor": 2, "affordable_nonprofit": 1}}]
        self.assertTrue(verdict(base(project=proj(21), owners=net), "single-entity"))
        self.assertTrue(has(lines(base(project=proj(20), owners=owner(3))), "Holder owns 3 units, 3 after exclusions (15.00%), cap 2 of 20 units"))

    def test_single_entity_waiver_49pct(self) -> None:
        def owner(units: int, **kw: Any) -> List[Dict[str, Any]]:
            d: Dict[str, Any] = {"entity": "Holder", "units": units, "excludable_units": {"vacant_marketed_sponsor": 0, "affordable_nonprofit": 0},
                                 "purchase_reduces_concentration": True, "entity_current_on_dues": True, "special_assessments_pending": False}
            d.update(kw)
            return [d]

        self.assertTrue(verdict(base(owners=owner(49)), "single-entity"))
        self.assertTrue(has(lines(base(owners=owner(49))), "purchase waiver applies"))
        self.assertFalse(verdict(base(owners=owner(50)), "single-entity"))
        self.assertFalse(verdict(base(owners=owner(30, entity_current_on_dues=False)), "single-entity"))
        self.assertFalse(verdict(base(owners=owner(30, special_assessments_pending=True)), "single-entity"))
        self.assertFalse(verdict(base(owners=owner(30, purchase_reduces_concentration=False)), "single-entity"))

    def test_investor_concentration_never_applied(self) -> None:
        o = base(occupancy="investment", owners=[{"entity": "Fund", "units": 10, "excludable_units": {"vacant_marketed_sponsor": 0, "affordable_nonprofit": 0}}])
        self.assertEqual(problems(lines(o)), [])
        worksheet = base(occupancy="investment", stated={"review_type": "full", "eligible": False, "failed_tests": ["investor-concentration"]})
        out = lines(worksheet)
        self.assertTrue(has(out, "x review-type error: investor-concentration: this test was retired in March 2026 and is never applied; a worksheet must not fail a loan on it"))
        self.assertTrue(has(out, "x review-type error: eligible: expected true, stated false"))

    def test_limited_review_rejected_after_cutover(self) -> None:
        after = base(application_date="2026-08-03", stated={"review_type": "limited", "eligible": True, "failed_tests": []})
        self.assertTrue(has(lines(after), "x review-type error: limited review ended for applications on or after 2026-08-03: application dated 2026-08-03, expected full"))
        before = base(application_date="2026-08-02", stated={"review_type": "streamlined", "eligible": True, "failed_tests": []})
        self.assertTrue(has(lines(before), "x review-type warn: streamlined review is not modelled; the full review tests are applied"))
        self.assertEqual([x for x in problems(lines(before)) if " error: " in x], [])
        exempt = base(project={"total_units": 8, "attached": True, "master_association": False, "status": "established", "conveyed_units": 0, "developer_rental_units": 0},
                      stated={"review_type": "exempt", "eligible": True, "failed_tests": []})
        self.assertEqual(problems(lines(exempt)), [])
        master = base(project={"total_units": 8, "attached": True, "master_association": True, "status": "established", "conveyed_units": 0, "developer_rental_units": 0})
        self.assertEqual(review_type(build(master)), "full")
        detached = base(project={"total_units": 40, "attached": False, "master_association": True, "status": "established", "conveyed_units": 0, "developer_rental_units": 0})
        self.assertEqual(review_type(build(detached)), "waived")

    def test_critical_repair_10000_per_unit_exclusive(self) -> None:
        self.assertTrue(verdict(edit(base(), "repairs", unfunded_12mo_total="1000000"), "critical-repairs"))
        over = edit(base(), "repairs", unfunded_12mo_total="1000000.01")
        self.assertFalse(verdict(over, "critical-repairs"))
        self.assertTrue(has(lines(over), "fail: unfunded repairs within 12 months 1000000.01, limit 1000000 (10000 per unit, exactly the limit passes)"))
        self.assertFalse(verdict(edit(base(), "repairs", critical_conditions=["structural-crack"]), "critical-repairs"))
        self.assertFalse(verdict(edit(base(), "repairs", evacuation_order=True), "critical-repairs"))
        self.assertFalse(verdict(edit(base(), "space", commercial_sqft="36000"), "commercial-space"))
        self.assertTrue(verdict(edit(base(), "space", commercial_sqft="36000", commercial_parking_sqft="1000"), "commercial-space"))
        flood = edit(base(), "space", commercial_sqft="30000", in_sfha=True)
        self.assertTrue(has(lines(flood), "x commercial-and-repairs warn: project is in a special flood hazard area with commercial space above 25% (30.00%)"))
        freddie = base(gse="freddie", delinquency={"regular_60plus_units": 0, "special": []}, project={"total_units": 3, "attached": True, "master_association": False, "status": "established", "conveyed_units": 0, "developer_rental_units": 0},
                       space={"total_sqft": "9000", "commercial_sqft": "2000", "commercial_parking_sqft": "0", "in_sfha": False, "commercial_units": 2})
        self.assertFalse(verdict(freddie, "commercial-space"))

    def test_float_input_exit_2(self) -> None:
        code, out, err = run_cli([path("float.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "error: %s: a float literal is not allowed; use a decimal string" % path("float.json") + chr(10))
        self.assertEqual(run_cli([])[0], 2)
        bad = base()
        bad["stated"]["failed_tests"] = ["made-up-test"]
        with self.assertRaises(InputError):
            build(bad)

    def test_cli_clean_sample_exit_0(self) -> None:
        code, out, err = run_cli([path("clean.json")])
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith("files: 1, errors: 0, warnings: 0" + chr(10)))

    def test_cli_bad_sample_exit_1(self) -> None:
        code, out, err = run_cli([path("bad.json")])
        self.assertEqual((code, err), (1, ""))
        self.assertTrue(out.endswith("files: 1, errors: 7, warnings: 1" + chr(10)))


if __name__ == "__main__":
    unittest.main()
