"""Annual operating scenarios, first-year debt service and credit ratios."""

from dataclasses import dataclass
from math import expm1, floor, fsum, isfinite, log1p

MAX_MONEY = 1_000_000_000_000


def bounded(label: str, value: float, lower: float, upper: float) -> None:
    if not isfinite(value) or not lower <= value <= upper:
        raise ValueError(f"{label} must be between {lower:,.2f} and {upper:,.2f}.")


@dataclass(frozen=True)
class Business:
    name: str
    industry: str
    revenue: float
    operating_costs: float
    ebitda: float
    depreciation: float
    cfads: float
    assets: float
    liabilities: float
    current_assets: float
    current_liabilities: float
    existing_debt: float
    existing_principal_due: float
    existing_interest: float
    variable_cost_share: float  # Percent of operating costs tied to revenue volume.
    floating_debt_share: float  # Percent of existing debt repricing under a rate shock.

    def __post_init__(self) -> None:
        if not self.name.strip() or len(self.name) > 80 or len(self.industry) > 80:
            raise ValueError("Enter a business name and keep business and sector labels under 81 characters.")
        bounded("Revenue", self.revenue, 0.01, MAX_MONEY)
        bounded("Operating costs", self.operating_costs, 0, MAX_MONEY)
        bounded("Reported EBITDA", self.ebitda, -MAX_MONEY, MAX_MONEY)
        bounded("Depreciation and amortisation", self.depreciation, 0, MAX_MONEY)
        bounded("Cash flow available for debt service", self.cfads, -MAX_MONEY, MAX_MONEY)
        bounded("Total assets", self.assets, 0, MAX_MONEY)
        bounded("Total liabilities", self.liabilities, 0, MAX_MONEY)
        bounded("Current assets", self.current_assets, 0, self.assets)
        bounded("Current liabilities", self.current_liabilities, 0, self.liabilities)
        bounded("Existing debt", self.existing_debt, 0, self.liabilities)
        bounded("Existing principal due", self.existing_principal_due, 0, self.existing_debt)
        bounded("Existing annual interest", self.existing_interest, 0, MAX_MONEY if self.existing_debt else 0)
        bounded("Variable operating cost share", self.variable_cost_share, 0, 100)
        bounded("Floating existing debt share", self.floating_debt_share, 0, 100)

    @property
    def equity(self) -> float:
        return self.assets - self.liabilities

    @property
    def ebitda_bridge(self) -> float:
        return self.ebitda - (self.revenue - self.operating_costs)


@dataclass(frozen=True)
class Facility:
    amount: float
    annual_rate: float
    term_months: int
    floating: bool

    def __post_init__(self) -> None:
        bounded("Facility amount", self.amount, 0, MAX_MONEY)
        bounded("Annual facility rate", self.annual_rate, 0, 100)
        if type(self.term_months) is not int or not 1 <= self.term_months <= 360:
            raise ValueError("Facility term must be between 1 and 360 whole months.")

    @property
    def maximum_shock_bps(self) -> int:
        if self.amount and self.floating:
            return min(5000, floor((100 - self.annual_rate) * 100 + 1e-9))
        return 5000


@dataclass(frozen=True)
class Shock:
    revenue_drop: float = 0  # Percent
    rate_bps: float = 0
    cost_increase: float = 0  # Percent

    def __post_init__(self) -> None:
        bounded("Revenue decline", self.revenue_drop, 0, 95)
        bounded("Interest rate increase (bps)", self.rate_bps, 0, 5000)
        bounded("Operating cost increase", self.cost_increase, 0, 100)


@dataclass(frozen=True)
class LoanYear:
    principal: float
    interest: float
    closing_balance: float


def first_year(facility: Facility, rate_bps: float = 0) -> LoanYear:
    """Amortise the facility for at most 12 payments, counting no debt after maturity."""
    bounded("Interest rate increase (bps)", rate_bps, 0, 5000)
    if not facility.amount:
        return LoanYear(0.0, 0.0, 0.0)
    annual_rate = facility.annual_rate + (rate_bps / 100 if facility.floating else 0)
    bounded("Stressed facility rate", annual_rate, 0, 100)
    balance = facility.amount
    rate = annual_rate / 1200
    term = facility.term_months
    payment = balance * (rate / -expm1(-term * log1p(rate))) if rate else balance / term
    charges = []
    for month in range(1, min(term, 12) + 1):
        interest = balance * rate
        charges.append(interest)
        balance = 0.0 if month == term else max(0.0, balance - (payment - interest))
    return LoanYear(facility.amount - balance, fsum(charges), balance)


@dataclass(frozen=True)
class Ratios:
    dscr: float | None
    interest_coverage: float | None
    debt_equity: float | None
    current_ratio: float | None
    operating_margin: float
    debt_ebitda: float | None


@dataclass(frozen=True)
class Scenario:
    revenue: float
    operating_costs: float
    ebitda: float
    ebit: float
    cfads: float
    equity: float
    total_debt: float
    existing_interest: float
    new_loan: LoanYear
    total_interest: float
    debt_service: float
    ratios: Ratios

    @property
    def coverage_buffer(self) -> float:
        return self.cfads - self.debt_service


def analyse(business: Business, facility: Facility, shock: Shock = Shock()) -> Scenario:
    """Apply one year of operating shocks while keeping the reporting-date balance sheet fixed."""
    drop = shock.revenue_drop / 100
    revenue = business.revenue * (1 - drop)
    flexed_costs = business.operating_costs * (1 - drop * business.variable_cost_share / 100)
    costs = flexed_costs * (1 + shock.cost_increase / 100)
    operating_delta = (revenue - business.revenue) - (costs - business.operating_costs)
    ebitda = business.ebitda + operating_delta
    ebit = ebitda - business.depreciation
    cfads = business.cfads + operating_delta
    existing_interest = business.existing_interest + (
        business.existing_debt * business.floating_debt_share / 100 * shock.rate_bps / 10_000
    )
    new_loan = first_year(facility, shock.rate_bps)
    interest = existing_interest + new_loan.interest
    service = business.existing_principal_due + new_loan.principal + interest
    debt = business.existing_debt + facility.amount
    equity = business.equity
    return Scenario(
        revenue, costs, ebitda, ebit, cfads, equity, debt, existing_interest, new_loan, interest, service,
        Ratios(
            dscr=cfads / service if service else None,
            interest_coverage=ebit / interest if interest else None,
            debt_equity=debt / equity if equity > 0 else None,
            current_ratio=(business.current_assets / business.current_liabilities
                           if business.current_liabilities else None),
            operating_margin=ebit / revenue * 100,
            debt_ebitda=debt / ebitda if ebitda > 0 else None,
        ),
    )
