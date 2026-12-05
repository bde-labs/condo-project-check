from typing import List, Set

from .model import Finding, Questionnaire
from .rules import LIMITED_ENDS, all_tests, check_of, review_type, warnings

RT = "review-type"


def review_findings(q: Questionnaire, expected: str) -> List[Finding]:
    out = [Finding(RT, "info", "expected review type %s for %d units (attached %s, master association %s); occupancy %s is not a project test" %
                   (expected, q.project.total, "yes" if q.project.attached else "no", "yes" if q.project.master else "no", q.occupancy))]
    stated = q.review
    if stated in ("limited", "streamlined"):
        if q.applied >= LIMITED_ENDS:
            out.append(Finding(RT, "error", "%s review ended for applications on or after %s: application dated %s, expected %s" % (stated, LIMITED_ENDS.isoformat(), q.applied.isoformat(), expected)))
        else:
            out.append(Finding(RT, "warn", "%s review is not modelled; the full review tests are applied" % stated))
    elif stated != expected:
        out.append(Finding(RT, "error", "review type: expected %s, stated %s" % (expected, stated)))
    return out


def evaluate(q: Questionnaire) -> List[Finding]:
    expected = review_type(q)
    out = review_findings(q, expected)
    tests = all_tests(q, expected)
    if expected != "full":
        out.append(Finding(RT, "info", "review is %s: the delinquency, reserve, ownership, commercial and repair tests are not applied" % expected))
    for t in tests:
        out.append(Finding(check_of(t.name), "info", ("pass: " if t.passed else "fail: ") + t.message))
    if expected == "full":
        out += warnings(q)
    failed: Set[str] = set(t.name for t in tests if not t.passed)
    stated = set(q.failed)
    for name in sorted(stated | failed):
        if name in ("investor-concentration", "owner-occupancy"):
            if name in stated:
                out.append(Finding(RT, "error", "%s: this test was retired in March 2026 and is never applied; a worksheet must not fail a loan on it" % name))
        elif name in failed and name not in stated:
            out.append(Finding(check_of(name), "error", "%s: recomputed as failed but not listed in failed_tests" % name))
        elif name in stated and name not in failed:
            why = "recomputed as passed" if any(t.name == name for t in tests) else "not applied for a %s review" % expected
            out.append(Finding(check_of(name), "error", "%s: stated as failed but %s" % (name, why)))
    eligible = not failed
    if q.eligible != eligible:
        out.append(Finding(RT, "error", "eligible: expected %s, stated %s" % ("true" if eligible else "false", "true" if q.eligible else "false")))
    out.append(Finding(RT, "info", "project is %s" % ("eligible" if eligible else "not eligible: " + ", ".join(sorted(failed)))))
    return out
