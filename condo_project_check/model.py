import json
import string
from datetime import date
from fractions import Fraction
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

MAX_BYTES = 1000000
MAX_COUNT = 1000000
GSES = ("fannie", "freddie")
OCCUPANCIES = ("principal", "second", "investment")
STATUSES = ("established", "new")
REVIEW_TYPES = ("waived", "exempt", "full", "limited", "streamlined")
METHODS = ("baseline", "threshold", "full")
EXCLUDED_KEYS = ["incidental", "owner_utilities", "reserve_account", "special_assessment"]
FIXED_TESTS = ("presale", "delinquency", "reserves", "single-entity", "commercial-space", "critical-repairs", "investor-concentration", "owner-occupancy")
ID_CHARS = string.ascii_letters + string.digits + "_-."
DIGITS = string.digits


class InputError(Exception):
    pass


class Finding(NamedTuple):
    check: str
    severity: str
    message: str

    def line(self, name: str) -> str:
        return "%s %s %s: %s" % (name, self.check, self.severity, self.message)


class Project(NamedTuple):
    total: int
    attached: bool
    master: bool
    status: str
    conveyed: int
    rental: int


class Study(NamedTuple):
    age: int
    highest: Fraction
    method: str


class Owner(NamedTuple):
    entity: str
    units: int
    vacant: int
    affordable: int
    reduces: bool
    current: bool
    pending: bool


class Questionnaire(NamedTuple):
    applied: date
    gse: str
    occupancy: str
    project: Project
    regular_late: int
    special: List[Tuple[str, int]]
    income: Fraction
    excluded: Fraction
    allocation: Fraction
    study: Optional[Study]
    owners: List[Owner]
    sqft_total: Fraction
    sqft_commercial: Fraction
    sqft_parking: Fraction
    sfha: bool
    commercial_units: int
    unfunded: Fraction
    conditions: List[str]
    evacuation: bool
    review: str
    eligible: bool
    failed: List[str]


def _no_float(text: str) -> Any:
    raise InputError("a float literal is not allowed; use a decimal string")


def _no_const(text: str) -> Any:
    raise InputError("invalid JSON constant " + text)


def parse_bytes(data: bytes) -> Any:
    if len(data) > MAX_BYTES:
        raise InputError("file is larger than 1000000 bytes")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("not valid UTF-8")
    try:
        return json.loads(text, parse_float=_no_float, parse_constant=_no_const)
    except ValueError:
        raise InputError("invalid JSON")
    except RecursionError:
        raise InputError("invalid JSON")


def keys(obj: Any, names: List[str], where: str, optional: Optional[List[str]] = None) -> Dict[str, Any]:
    if not isinstance(obj, dict):
        raise InputError(where + " must be an object")
    allowed = set(names) | set(optional or [])
    for k in obj:
        if k not in allowed:
            raise InputError(where + ": unknown key " + str(k))
    for k in names:
        if k not in obj:
            raise InputError(where + ": missing key " + k)
    return obj


def money(v: Any, where: str) -> Fraction:
    """A non-negative amount written as a decimal string with at most 2 decimals (dollars or square feet)."""
    if not isinstance(v, str) or not v:
        raise InputError(where + " must be a decimal string")
    whole, dot, cents = v.partition(".")
    if not 1 <= len(whole) <= 12 or not all(c in DIGITS for c in whole) or (dot and not 1 <= len(cents) <= 2) or not all(c in DIGITS for c in cents):
        raise InputError(where + " must be a decimal string with at most 2 decimals")
    return Fraction(whole + dot + cents)


def count(v: Any, where: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= MAX_COUNT:
        raise InputError(where + " must be a whole number from 0 to %d" % MAX_COUNT)
    return v


def flag(v: Any, where: str) -> bool:
    if not isinstance(v, bool):
        raise InputError(where + " must be true or false")
    return v


def text_id(v: Any, where: str) -> str:
    if not isinstance(v, str) or not 1 <= len(v) <= 40 or not all(c in ID_CHARS for c in v):
        raise InputError(where + " must be 1 to 40 letters, digits, dot, dash or underscore")
    return v


def choice(v: Any, options: Tuple[str, ...], where: str) -> str:
    if not isinstance(v, str) or v not in options:
        raise InputError(where + " must be one of " + ", ".join(options))
    return v


def when(v: Any, where: str) -> date:
    ok = isinstance(v, str) and len(v) == 10 and v[4] == "-" and v[7] == "-" and all(c in DIGITS for c in v[:4] + v[5:7] + v[8:])
    if not ok:
        raise InputError(where + " must be a date written YYYY-MM-DD")
    try:
        return date(int(v[:4]), int(v[5:7]), int(v[8:]))
    except ValueError:
        raise InputError(where + " is not a real date")


def items(v: Any, where: str, limit: int) -> List[Any]:
    if not isinstance(v, list) or len(v) > limit:
        raise InputError("%s must be a list of at most %d items" % (where, limit))
    return v


def load_owner(raw: Any, n: int) -> Owner:
    w = "owners[%d]" % n
    o = keys(raw, ["entity", "units", "excludable_units"], w, ["purchase_reduces_concentration", "entity_current_on_dues", "special_assessments_pending"])
    ex = keys(o["excludable_units"], ["vacant_marketed_sponsor", "affordable_nonprofit"], w + ".excludable_units")
    units = count(o["units"], w + ".units")
    vacant, affordable = count(ex["vacant_marketed_sponsor"], w + ".vacant_marketed_sponsor"), count(ex["affordable_nonprofit"], w + ".affordable_nonprofit")
    if vacant + affordable > units:
        raise InputError(w + ": excludable units are more than the units owned")
    return Owner(text_id(o["entity"], w + ".entity"), units, vacant, affordable, flag(o.get("purchase_reduces_concentration", False), w + ".purchase_reduces_concentration"),
                 flag(o.get("entity_current_on_dues", False), w + ".entity_current_on_dues"), flag(o.get("special_assessments_pending", False), w + ".special_assessments_pending"))


def load_questionnaire(data: bytes) -> Questionnaire:
    r = keys(parse_bytes(data), ["application_date", "gse", "occupancy", "project", "delinquency", "budget", "owners", "space", "repairs", "stated"], "questionnaire")
    p = keys(r["project"], ["total_units", "attached", "master_association", "status", "conveyed_units", "developer_rental_units"], "project")
    project = Project(count(p["total_units"], "project.total_units"), flag(p["attached"], "project.attached"), flag(p["master_association"], "project.master_association"),
                      choice(p["status"], STATUSES, "project.status"), count(p["conveyed_units"], "project.conveyed_units"), count(p["developer_rental_units"], "project.developer_rental_units"))
    if project.total < 2 or project.conveyed + project.rental > project.total:
        raise InputError("project: total_units must be at least 2 and conveyed plus developer rental units must not be above it")
    d = keys(r["delinquency"], ["regular_60plus_units", "special"], "delinquency")
    regular = count(d["regular_60plus_units"], "delinquency.regular_60plus_units")
    special: List[Tuple[str, int]] = []
    for i, s in enumerate(items(d["special"], "delinquency.special", 100)):
        sp = keys(s, ["id", "units_60plus"], "delinquency.special[%d]" % i)
        special.append((text_id(sp["id"], "delinquency.special id"), count(sp["units_60plus"], "delinquency.special units_60plus")))
    if len(set(i for i, _ in special)) != len(special) or regular > project.total or any(u > project.total for _, u in special):
        raise InputError("delinquency: special ids must differ and unit counts must not be above total_units")
    b = keys(r["budget"], ["assessment_income", "excluded_income", "reserve_allocation"], "budget", ["reserve_study"])
    ex = keys(b["excluded_income"], EXCLUDED_KEYS, "budget.excluded_income")
    income, allocation = money(b["assessment_income"], "budget.assessment_income"), money(b["reserve_allocation"], "budget.reserve_allocation")
    excluded = sum((money(ex[k], "budget.excluded_income." + k) for k in EXCLUDED_KEYS), Fraction(0))
    if excluded >= income:
        raise InputError("budget: excluded income must be below assessment_income")
    study: Optional[Study] = None
    if "reserve_study" in b:
        s = keys(b["reserve_study"], ["age_years", "highest_recommended", "method"], "budget.reserve_study")
        study = Study(count(s["age_years"], "reserve_study.age_years"), money(s["highest_recommended"], "reserve_study.highest_recommended"), choice(s["method"], METHODS, "reserve_study.method"))
    owners = [load_owner(x, i) for i, x in enumerate(items(r["owners"], "owners", 200))]
    if len(set(o.entity for o in owners)) != len(owners) or sum(o.units for o in owners) > project.total:
        raise InputError("owners: entities must differ and their units must not be more than total_units")
    sp2 = keys(r["space"], ["total_sqft", "commercial_sqft", "commercial_parking_sqft", "in_sfha"], "space", ["commercial_units"])
    total_sq, comm, park = money(sp2["total_sqft"], "space.total_sqft"), money(sp2["commercial_sqft"], "space.commercial_sqft"), money(sp2["commercial_parking_sqft"], "space.commercial_parking_sqft")
    if total_sq == 0 or park > comm or comm > total_sq:
        raise InputError("space: total_sqft must be above 0 and commercial_parking_sqft <= commercial_sqft <= total_sqft")
    rp = keys(r["repairs"], ["unfunded_12mo_total", "critical_conditions", "evacuation_order"], "repairs")
    conditions = [text_id(c, "repairs.critical_conditions item") for c in items(rp["critical_conditions"], "repairs.critical_conditions", 100)]
    st = keys(r["stated"], ["review_type", "eligible", "failed_tests"], "stated")
    failed = items(st["failed_tests"], "stated.failed_tests", 100)
    for x in failed:
        if not isinstance(x, str):
            raise InputError("stated.failed_tests items must be strings")
        if x not in FIXED_TESTS and not (x.startswith("special:") and x[8:] in [i for i, _ in special]):
            raise InputError("stated.failed_tests: unknown test " + x[:40])
    return Questionnaire(when(r["application_date"], "application_date"), choice(r["gse"], GSES, "gse"), choice(r["occupancy"], OCCUPANCIES, "occupancy"), project, regular, special,
                         income, excluded, allocation, study, owners, total_sq, comm, park, flag(sp2["in_sfha"], "space.in_sfha"),
                         count(sp2.get("commercial_units", 0), "space.commercial_units"), money(rp["unfunded_12mo_total"], "repairs.unfunded_12mo_total"), conditions,
                         flag(rp["evacuation_order"], "repairs.evacuation_order"), choice(st["review_type"], REVIEW_TYPES, "stated.review_type"), flag(st["eligible"], "stated.eligible"), failed)
