"""Date-gated project tests. Sources: Fannie Mae Selling Guide B4-2.1-01, B4-2.1-03, B4-2.2-01 and Lender Letter LL-2026-03; Freddie Mac Bulletin 2026-C and the
Condominium Unit Mortgage FAQ. Every ratio is compared as an exact fraction."""
from datetime import date
from fractions import Fraction
from typing import List, NamedTuple

from .model import Finding, Questionnaire

LIMITED_ENDS = date(2026, 8, 3)
RESERVE_15_FROM = date(2027, 1, 4)
REPAIR_PER_UNIT = 10000
NAME_CHECK = {"presale": "review-type", "investor-concentration": "review-type", "owner-occupancy": "review-type", "delinquency": "delinquency-and-reserves",
              "reserves": "delinquency-and-reserves", "single-entity": "single-entity", "commercial-space": "commercial-and-repairs", "critical-repairs": "commercial-and-repairs"}


class Test(NamedTuple):
    name: str
    passed: bool
    message: str


def check_of(name: str) -> str:
    return "delinquency-and-reserves" if name.startswith("special:") else NAME_CHECK[name]


def pct(n: Fraction, d: Fraction) -> str:
    v = (n * 10000) // d
    return "%d.%02d%%" % (v // 100, v % 100)


def share_ok(n: Fraction, d: Fraction, limit: int) -> bool:
    """n / d <= limit percent, exactly."""
    return n * 100 <= limit * d


def review_type(q: Questionnaire) -> str:
    p = q.project
    if not p.attached:
        return "waived"
    if 2 <= p.total <= 4 or (5 <= p.total <= 10 and not p.master):
        return "exempt"
    return "full"


def presale(q: Questionnaire) -> List[Test]:
    p = q.project
    if p.status != "new":
        return []
    ok = p.conveyed * 2 >= p.total
    return [Test("presale", ok, "presale %d of %d units (%s), minimum 50%%; %d developer rental units do not count" % (p.conveyed, p.total, pct(Fraction(p.conveyed), Fraction(p.total)), p.rental))]


def delinquency(q: Questionnaire) -> List[Test]:
    total = Fraction(q.project.total)
    out = [Test("delinquency", share_ok(Fraction(q.regular_late), total, 15), "regular dues 60+ days late: %d of %d units (%s), limit 15%%" % (q.regular_late, q.project.total, pct(Fraction(q.regular_late), total)))]
    for sid, units in q.special:
        out.append(Test("special:" + sid, share_ok(Fraction(units), total, 15), "special assessment %s 60+ days late: %d of %d units (%s), limit 15%%, tested on its own" % (sid, units, q.project.total, pct(Fraction(units), total))))
    return out


def reserves(q: Questionnaire) -> List[Test]:
    base = q.income - q.excluded
    need = 15 if q.applied >= RESERVE_15_FROM else 10
    ratio_ok = q.allocation * 100 >= need * base
    msg = "reserve allocation %s of %s (%s), minimum %d%% for an application dated %s" % (fmt(q.allocation), fmt(base), pct(q.allocation, base), need, q.applied.isoformat())
    study_ok = False
    if q.study is not None:
        s, why = q.study, []
        if s.age > 3:
            why.append("older than 3 years")
        if q.allocation < s.highest:
            why.append("budget is below the highest recommendation %s" % fmt(s.highest))
        if s.method == "baseline" and q.applied >= LIMITED_ENDS:
            why.append("baseline method is not accepted from %s" % LIMITED_ENDS.isoformat())
        study_ok = not why
        msg += "; reserve study %s" % ("accepted" if study_ok else "not accepted: " + ", ".join(why))
    return [Test("reserves", ratio_ok or study_ok, msg)]


def fmt(x: Fraction) -> str:
    if x.denominator == 1:
        return str(x.numerator)
    cents = x * 100
    if cents.denominator == 1:
        return "%d.%02d" % (cents.numerator // 100, cents.numerator % 100)
    return "%d/%d" % (x.numerator, x.denominator)


def cap_units(q: Questionnaire) -> str:
    n = q.project.total
    return "2" if n <= 20 else "20%"


def single_entity(q: Questionnaire) -> List[Test]:
    n = q.project.total
    out: List[Test] = []
    for o in q.owners:
        net = o.units - o.vacant - o.affordable
        within = net <= 2 if n <= 20 else share_ok(Fraction(net), Fraction(n), 20)
        msg = "%s owns %d units, %d after exclusions (%s), cap %s of %d units" % (o.entity, o.units, net, pct(Fraction(net), Fraction(n)), cap_units(q), n)
        if not within and o.reduces and o.current and not o.pending and share_ok(Fraction(net), Fraction(n), 49):
            within, msg = True, msg + "; purchase waiver applies (at most 49%, current on dues, no pending special assessments, purchase reduces concentration)"
        out.append(Test("single-entity", within, msg))
    return out


def commercial(q: Questionnaire) -> List[Test]:
    counted = q.sqft_commercial - q.sqft_parking
    out = [Test("commercial-space", share_ok(counted, q.sqft_total, 35),
                "commercial space %s of %s sq ft (%s) excluding %s of commercial parking, limit 35%%" % (fmt(counted), fmt(q.sqft_total), pct(counted, q.sqft_total), fmt(q.sqft_parking)))]
    return out


def freddie_small(q: Questionnaire) -> List[Test]:
    if q.gse == "freddie" and 2 <= q.project.total <= 4:
        return [Test("commercial-space", q.commercial_units <= 1, "%d commercial units in a %d-unit project, Freddie Mac allows at most one" % (q.commercial_units, q.project.total))]
    return []


def repairs(q: Questionnaire) -> List[Test]:
    limit = REPAIR_PER_UNIT * q.project.total
    out = [Test("critical-repairs", q.unfunded <= limit, "unfunded repairs within 12 months %s, limit %d (10000 per unit, exactly the limit passes)" % (fmt(q.unfunded), limit))]
    out.append(Test("critical-repairs", not q.conditions, "critical conditions listed: %d" % len(q.conditions)))
    out.append(Test("critical-repairs", not q.evacuation, "evacuation order: %s" % ("yes" if q.evacuation else "no")))
    return out


def warnings(q: Questionnaire) -> List[Finding]:
    counted = q.sqft_commercial - q.sqft_parking
    if q.sfha and not share_ok(counted, q.sqft_total, 25):
        return [Finding("commercial-and-repairs", "warn", "project is in a special flood hazard area with commercial space above 25%% (%s)" % pct(counted, q.sqft_total))]
    return []


def all_tests(q: Questionnaire, review: str) -> List[Test]:
    out = freddie_small(q)
    if review == "full":
        out = presale(q) + delinquency(q) + reserves(q) + single_entity(q) + commercial(q) + out + repairs(q)
    return out
