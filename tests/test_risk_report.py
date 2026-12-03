from dataclasses import replace
from io import BytesIO

import pytest
from pypdf import PdfReader

from finance import Facility, Shock, analyse
from profiles import PROFILES
from reporting import build_report
from risk import DEFAULT_RULES, recommend, score
from visuals import sensitivity


def test_rule_anchors_and_direction():
    for rule in DEFAULT_RULES:
        assert rule.points(rule.strong) == 0
        assert rule.points(rule.weak) == 100
        assert rule.points((rule.strong + rule.weak) / 2) == pytest.approx(50)
        wrong = replace(rule, weight=0)
        assert wrong.points(rule.strong) == 0
        with pytest.raises(ValueError):
            replace(rule, strong=rule.weak)


def test_adverse_denominators_and_hard_capacity_flags():
    business, facility = PROFILES["Alder Precision"]
    business = replace(business, liabilities=business.assets, ebitda=-10_000, cfads=10_000)
    base = analyse(business, facility)
    grade = score(base)
    assert grade.drivers[2].points == 100
    assert grade.drivers[5].points == 100
    assert recommend(base, base, grade).title == "Escalate capacity review"


def test_unavailable_metric_is_excluded_and_remaining_weights_normalise():
    business, _ = PROFILES["Alder Precision"]
    business = replace(business, existing_debt=0, existing_interest=0, existing_principal_due=0)
    result = analyse(business, Facility(0, 6, 60, True))
    grade = score(result)
    assert grade.drivers[0].contribution is None
    assert grade.drivers[1].contribution is None
    assert grade.points == round(sum(driver.contribution or 0 for driver in grade.drivers), 1)
    rules = tuple(replace(rule, weight=100 if rule.key == "dscr" else 0) for rule in DEFAULT_RULES)
    assert score(result, rules).band == "Unscored"


def test_selected_heatmap_cell_matches_stressed_case():
    business, facility = PROFILES["Alder Precision"]
    shock = Shock(13, 225, 7)
    _, drops, rates, values = sensitivity(business, facility, shock)
    assert values[rates.index(225)][drops.index(13)] == pytest.approx(
        analyse(business, facility, shock).ratios.dscr
    )


def test_report_includes_two_pages_and_escapes_borrower_name():
    business, facility = PROFILES["Alder Precision"]
    business = replace(business, name="Alder <Holdings> & Co")
    shock = Shock(10, 200, 5)
    base, stressed = analyse(business, facility), analyse(business, facility, shock)
    grade, stress_grade = score(base), score(stressed)
    pdf = build_report(business, facility, shock, base, stressed, grade, stress_grade,
                       recommend(base, stressed, grade))
    reader = PdfReader(BytesIO(pdf))
    assert len(reader.pages) == 2
    assert "Alder <Holdings> & Co" in reader.pages[0].extract_text()
    assert "Year-one repayment capacity" in reader.pages[0].extract_text()
    assert "Financial drivers" in reader.pages[1].extract_text()
    assert "Debt-to-EBITDA" in reader.pages[1].extract_text()
