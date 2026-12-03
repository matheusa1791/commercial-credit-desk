from dataclasses import replace
from math import nan

import pytest

from finance import Business, Facility, Shock, analyse, first_year
from profiles import PROFILES


@pytest.fixture
def borrower() -> Business:
    return Business("Example Ltd", "Manufacturing", 1_000_000, 700_000, 320_000, 50_000, 240_000,
                    900_000, 500_000, 200_000, 100_000, 300_000, 60_000, 30_000, 60, 50)


def test_six_ratios_and_cash_cover_reconcile(borrower):
    results = analyse(borrower, Facility(120_000, 0, 24, False))
    assert results.debt_service == pytest.approx(150_000)
    assert results.coverage_buffer == pytest.approx(90_000)
    assert results.ratios.dscr == pytest.approx(1.6)
    assert results.ratios.interest_coverage == pytest.approx(9)
    assert results.ratios.debt_equity == pytest.approx(1.05)
    assert results.ratios.current_ratio == pytest.approx(2)
    assert results.ratios.operating_margin == pytest.approx(27)
    assert results.ratios.debt_ebitda == pytest.approx(1.3125)


def test_volume_cost_inflation_and_floating_debt_stress_bridge(borrower):
    facility = Facility(120_000, 0, 24, False)
    results = analyse(borrower, facility, Shock(10, 200, 5))
    assert results.revenue == 900_000
    assert results.operating_costs == pytest.approx(690_900)
    assert results.ebitda == pytest.approx(229_100)
    assert results.cfads == pytest.approx(149_100)
    assert results.existing_interest == pytest.approx(33_000)
    assert results.debt_service == pytest.approx(153_000)
    assert results.ratios.dscr == pytest.approx(149_100 / 153_000)
    assert results.ratios.current_ratio == 2
    assert results.equity == borrower.equity


def test_first_year_matches_independent_reference_and_maturity():
    amount, rate, term = 100_000, 0.06 / 12, 24
    payment = amount * rate * (1 + rate) ** term / ((1 + rate) ** term - 1)
    closing = amount * (1 + rate) ** 12 - payment * (((1 + rate) ** 12 - 1) / rate)
    year = first_year(Facility(amount, 6, term, True))
    assert year.closing_balance == pytest.approx(closing)
    assert year.principal + year.interest == pytest.approx(payment * 12)
    short = first_year(Facility(amount, 6, 6, True))
    assert short.closing_balance == 0
    assert short.principal == amount
    assert short.interest < year.interest


def test_fixed_and_floating_are_priced_separately():
    facility = Facility(400_000, 7, 48, False)
    assert first_year(facility, 200) == first_year(facility)
    floating = replace(facility, floating=True)
    assert first_year(floating, 200).interest > first_year(floating).interest
    assert first_year(Facility(0, 100, 1, True), 5_000).interest == 0


def test_stress_limit_respects_fractional_rates():
    facility = Facility(100_000, 98.999, 60, True)
    assert facility.maximum_shock_bps == 100
    first_year(facility, 100)
    with pytest.raises(ValueError, match="Stressed facility rate"):
        first_year(facility, 101)


@pytest.mark.parametrize("changes", [
    {"revenue": 0}, {"operating_costs": -1}, {"ebitda": nan}, {"assets": 0},
    {"current_liabilities": 501_000}, {"existing_principal_due": 301_000},
    {"existing_debt": 0, "existing_principal_due": 0}, {"floating_debt_share": 101},
])
def test_invalid_financials_rejected(borrower, changes):
    with pytest.raises(ValueError):
        replace(borrower, **changes)


def test_absent_denominators_are_unavailable(borrower):
    borrower = replace(borrower, liabilities=900_000, current_liabilities=0,
                       existing_principal_due=0, existing_interest=0, ebitda=-1)
    ratios = analyse(borrower, Facility(0, 0, 24, False)).ratios
    assert ratios.current_ratio is None
    assert ratios.interest_coverage is None
    assert ratios.dscr is None
    assert ratios.debt_equity is None
    assert ratios.debt_ebitda is None


@pytest.mark.parametrize("case", list(PROFILES))
def test_demo_stress_reduces_operating_cash(case):
    business, facility = PROFILES[case]
    base = analyse(business, facility)
    stressed = analyse(business, facility, Shock(10, 200, 5))
    assert stressed.cfads < base.cfads
    assert stressed.debt_service >= base.debt_service
    assert stressed.ratios.dscr < base.ratios.dscr
