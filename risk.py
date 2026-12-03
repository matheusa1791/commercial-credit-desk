"""A configurable, deterministic risk rubric and human review triage."""

from dataclasses import dataclass
from math import fsum, isfinite

from finance import Scenario


@dataclass(frozen=True)
class Rule:
    key: str
    label: str
    weight: float
    strong: float
    weak: float
    higher_is_better: bool

    def __post_init__(self) -> None:
        if not all(isfinite(number) for number in (self.weight, self.strong, self.weak)):
            raise ValueError("Model weights and anchors must be finite.")
        if not 0 <= self.weight <= 100:
            raise ValueError("Model weights must be between 0 and 100.")
        if (self.higher_is_better and self.strong <= self.weak) or (
            not self.higher_is_better and self.strong >= self.weak
        ):
            raise ValueError(f"{self.label} strong and weak anchors are in the wrong order.")

    def points(self, value: float) -> float:
        return min(100.0, max(0.0, 100 * (value - self.strong) / (self.weak - self.strong)))


DEFAULT_RULES = (
    Rule("dscr", "Debt service coverage", 30, 2.00, 0.85, True),
    Rule("interest_coverage", "Interest coverage", 15, 5.00, 1.00, True),
    Rule("debt_equity", "Debt-to-equity", 10, 0.50, 3.00, False),
    Rule("current_ratio", "Current ratio", 10, 2.00, 0.75, True),
    Rule("operating_margin", "Operating margin", 15, 18.00, 0.00, True),
    Rule("debt_ebitda", "Debt-to-EBITDA", 20, 1.50, 6.00, False),
)

BANDS = ((30, "Low"), (55, "Moderate"), (75, "Elevated"), (100, "High"))


@dataclass(frozen=True)
class Driver:
    rule: Rule
    value: float | None
    points: float | None
    contribution: float | None
    note: str


@dataclass(frozen=True)
class Score:
    points: float | None
    band: str
    drivers: tuple[Driver, ...]


def score(scenario: Scenario, rules: tuple[Rule, ...] = DEFAULT_RULES) -> Score:
    """Assign 0 for strong anchors and 100 for weak anchors, then weight applicable metrics."""
    if {rule.key for rule in rules} != {rule.key for rule in DEFAULT_RULES} or len(rules) != len(DEFAULT_RULES):
        raise ValueError("Provide exactly one rule for each of the six ratios.")
    if not any(rule.weight > 0 for rule in rules):
        raise ValueError("Set at least one model weight above zero.")
    preliminary = []
    for rule in rules:
        value = getattr(scenario.ratios, rule.key)
        if value is not None:
            points, note = rule.points(value), "Linear mapping with a 0–100 cap"
        elif rule.key == "debt_equity" and scenario.equity <= 0:
            points, note = 100.0, "Non-positive equity"
        elif rule.key == "debt_ebitda" and scenario.total_debt > 0:
            points, note = 100.0, "Non-positive EBITDA with debt outstanding"
        else:
            points, note = None, "Excluded because the denominator is zero or non-positive"
        preliminary.append((rule, value, points, note))
    weight = fsum(rule.weight for rule, _, points, _ in preliminary if points is not None)
    drivers = tuple(
        Driver(rule, value, points,
               points * rule.weight / weight if points is not None and weight else None, note)
        for rule, value, points, note in preliminary
    )
    if not weight:
        return Score(None, "Unscored", drivers)
    total = round(min(100.0, max(0.0, fsum(driver.contribution or 0 for driver in drivers))), 1)
    band = next(name for limit, name in BANDS if total < limit or limit == 100)
    return Score(total, band, drivers)


@dataclass(frozen=True)
class Recommendation:
    title: str
    reason: str
    strengths: tuple[str, ...]
    weaknesses: tuple[str, ...]
    factors: tuple[str, ...]


def recommend(base: Scenario, stressed: Scenario, baseline_score: Score) -> Recommendation:
    """Recommend an illustrative review route for the supplied case."""
    strengths = tuple(
        driver.rule.label for driver in baseline_score.drivers
        if driver.rule.weight and driver.points is not None and driver.points <= 30
    )
    weaknesses = tuple(
        driver.rule.label for driver in baseline_score.drivers
        if driver.rule.weight and driver.points is not None and driver.points >= 65
    )
    factors = []
    if base.equity <= 0:
        factors.append("Book equity is zero or negative.")
    if base.ebitda <= 0:
        factors.append("Base EBITDA is zero or negative.")
    if base.debt_service and base.cfads < base.debt_service:
        factors.append("Base cash flow falls short of year-one debt service.")
    if stressed.debt_service and stressed.cfads < stressed.debt_service:
        factors.append("Stressed cash flow falls short of year-one debt service.")
    if base.debt_service == 0:
        factors.append("There is no scheduled year-one debt service to test.")
    if base.equity <= 0 or base.ebitda <= 0 or (
        base.debt_service and base.cfads < base.debt_service
    ):
        return Recommendation("Escalate capacity review", "A base-case financial capacity flag takes precedence.",
                              strengths, weaknesses, tuple(factors))
    if (baseline_score.band in {"Elevated", "High", "Unscored"} or base.debt_service == 0
            or (stressed.debt_service and stressed.cfads < stressed.debt_service)):
        return Recommendation("Review structure and mitigants",
                              "The score or stress result warrants additional due diligence.",
                              strengths, weaknesses, tuple(factors))
    return Recommendation("Progress to due diligence",
                          "The base and selected stress cases cover modelled year-one debt service.",
                          strengths, weaknesses, tuple(factors))
