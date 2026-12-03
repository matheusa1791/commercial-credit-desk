"""Commercial Credit Desk, a Streamlit demonstration for SME loan analysis."""

from dataclasses import replace
from html import escape
from pathlib import Path
from re import sub

import pandas as pd
import streamlit as st

from finance import MAX_MONEY, Business, Facility, Scenario, Shock, analyse
from profiles import PROFILES
from reporting import build_report
from risk import DEFAULT_RULES, Recommendation, Rule, Score, recommend, score
from visuals import GRADE_COLOURS, PLOT_CONFIG, capacity_chart, euro, gauge, ratio, sensitivity

ROOT = Path(__file__).resolve().parent
EBA_URL = ("https://www.eba.europa.eu/activities/single-rulebook/regulatory-activities/"
           "credit-risk/guidelines-loan-origination-and-monitoring")
DEFAULT_STRESS = Shock(10, 200, 5)

OPERATING_INPUTS = (
    ("revenue", "Revenue (€)"), ("operating_costs", "Cash operating costs (€)"),
    ("ebitda", "Reported EBITDA (€)"), ("depreciation", "Depreciation and amortisation (€)"),
    ("cfads", "Cash flow available for debt service (€)"),
)
BALANCE_INPUTS = (
    ("assets", "Total assets (€)"), ("liabilities", "Total liabilities (€)"),
    ("current_assets", "Current assets (€)"), ("current_liabilities", "Current liabilities (€)"),
    ("existing_debt", "Interest-bearing debt (€)"),
    ("existing_principal_due", "Existing principal due in year one (€)"),
    ("existing_interest", "Existing interest due in year one (€)"),
)
DEFINITIONS = {
    "dscr": "Cash flow available for debt service ÷ principal and interest due in year one.",
    "interest_coverage": "EBIT ÷ interest due in year one.",
    "debt_equity": "Gross debt at drawdown ÷ book equity.",
    "current_ratio": "Current assets ÷ current liabilities at the reporting date.",
    "operating_margin": "EBIT ÷ revenue × 100.",
    "debt_ebitda": "Gross debt at drawdown ÷ annual EBITDA.",
}


def section(title: str, detail: str = "") -> None:
    copy = f'<p class="section-copy">{escape(detail)}</p>' if detail else ""
    st.html(f'<h2 class="section-title">{escape(title)}</h2>{copy}')


def cards(items: list[tuple[str, str, str]]) -> None:
    parts = [
        f'<div class="kpi"><div class="kpi-label">{escape(label)}</div>'
        f'<div class="kpi-value">{escape(value)}</div><div class="kpi-detail">{escape(detail)}</div></div>'
        for label, value, detail in items
    ]
    st.html(f'<div class="kpis">{"".join(parts)}</div>')


def amount(label: str, value: float, key: str, *, signed: bool = False) -> float:
    return st.number_input(label, -float(MAX_MONEY) if signed else 0.0, float(MAX_MONEY),
                           float(value), 1_000.0, format="%.2f", key=key)


def case_form(preset: str) -> tuple[Business, Facility]:
    saved = st.session_state.setdefault("case_overrides", {})
    business, facility = saved.get(preset, PROFILES[preset])
    prefix = f"case_{list(PROFILES).index(preset)}"
    with st.expander("Edit borrower financials and facility"):
        with st.form(f"financials_{prefix}"):
            first, second = st.columns(2)
            with first:
                name = st.text_input("Business name", business.name, max_chars=80, key=f"{prefix}_name")
            with second:
                industry = st.text_input("Sector", business.industry, max_chars=80, key=f"{prefix}_industry")
            changes = {"name": name.strip(), "industry": industry.strip()}
            for title, fields in [
                ("Annual operating results and cash flow", OPERATING_INPUTS),
                ("Reporting-date balance sheet and annual debt payments", BALANCE_INPUTS),
            ]:
                st.markdown(f"**{title}**")
                columns = st.columns(3)
                for index, (field, label) in enumerate(fields):
                    with columns[index % len(columns)]:
                        changes[field] = amount(label, getattr(business, field), f"{prefix}_{field}",
                                                signed=field in ("ebitda", "cfads"))
            st.markdown("**Stress behaviour and new facility**")
            st.caption("Use positive costs. CFADS should be after taxes, working-capital investment and "
                       "maintenance capex, before interest and principal. Enter existing debt service separately.")
            columns = st.columns(3)
            with columns[0]:
                changes["variable_cost_share"] = st.number_input(
                    "Volume-sensitive operating costs (%)", 0.0, 100.0,
                    float(business.variable_cost_share), key=f"{prefix}_variable",
                )
                changes["floating_debt_share"] = st.number_input(
                    "Existing debt exposed to rate increases (%)", 0.0, 100.0,
                    float(business.floating_debt_share), key=f"{prefix}_floating_share",
                )
            with columns[1]:
                principal = amount("Requested facility (€)", facility.amount, f"{prefix}_principal")
                interest = st.number_input("Nominal annual rate (%)", 0.0, 100.0,
                                           float(facility.annual_rate), 0.25, key=f"{prefix}_rate")
            with columns[2]:
                term = st.number_input("Facility term (months)", 1, 360, facility.term_months,
                                       key=f"{prefix}_term")
                floating = st.checkbox("Requested facility has a floating rate", facility.floating,
                                       key=f"{prefix}_floating")
            if st.form_submit_button("Apply borrower and facility", type="primary"):
                try:
                    updated = replace(business, **changes), Facility(principal, interest, term, floating)
                except ValueError as exc:
                    st.error(f"{exc} Results still reflect the last applied case.")
                else:
                    saved[preset] = updated
                    business, facility = updated
        if abs(business.ebitda_bridge) > 0.01:
            st.warning(f"Reported EBITDA differs from revenue less costs by {euro(business.ebitda_bridge, 2)}. "
                       "The model holds this difference constant under stress. Reconcile it before relying on the analysis.")
    return business, facility


def model_settings() -> tuple[Rule, ...]:
    section("Risk rubric", "The model assigns 0 risk points at the strong anchor and 100 at the weak anchor.")
    current = st.session_state.get("applied_rules", DEFAULT_RULES)
    st.markdown("Scores increase with modelled risk. Applicable rules are weighted and normalised. "
                "The classification bands are **Low** below 30, **Moderate** below 55, "
                "**Elevated** below 75 and **High** from 75.")
    with st.form("model_form"):
        frame = pd.DataFrame([
            (rule.label, float(rule.weight), float(rule.strong), float(rule.weak), DEFINITIONS[rule.key])
            for rule in current
        ], columns=["Ratio", "Weight", "Strong", "Weak", "Definition"])
        edited = st.data_editor(
            frame, disabled=["Ratio", "Definition"], hide_index=True, width="stretch",
            key="model_editor", column_config={
                "Weight": st.column_config.NumberColumn(min_value=0, max_value=100, required=True),
                "Strong": st.column_config.NumberColumn(required=True),
                "Weak": st.column_config.NumberColumn(required=True),
            },
        )
        if st.form_submit_button("Apply scoring assumptions", type="primary"):
            try:
                updated = tuple(
                    replace(rule, weight=float(row.Weight), strong=float(row.Strong), weak=float(row.Weak))
                    for rule, row in zip(DEFAULT_RULES, edited.itertuples(), strict=True)
                )
                if not any(rule.weight > 0 for rule in updated):
                    raise ValueError("Set at least one model weight above zero.")
            except (TypeError, ValueError) as exc:
                st.error(f"{exc} The previous rubric remains active.")
            else:
                if updated != current:
                    st.session_state["applied_rules"] = updated
                    st.rerun()
    st.caption("Multiples use ×. Operating margin anchors use percentages. Metrics with absent denominators "
               "are excluded except for the adverse leverage cases noted in the score table. "
               f"[EBA credit assessment guidance]({EBA_URL})")
    return current


def stress_inputs(facility: Facility) -> Shock:
    section("Scenario assumptions", "Shocks apply for year one. Rate increases affect floating debt.")
    a, b, c = st.columns(3)
    with a:
        revenue = st.number_input("Revenue decline (%)", 0, 95, int(DEFAULT_STRESS.revenue_drop), 1)
    with b:
        maximum = facility.maximum_shock_bps
        rates = st.number_input("Rate increase (bps)", 0, maximum, min(maximum, int(DEFAULT_STRESS.rate_bps)),
                                25, disabled=maximum == 0)
    with c:
        costs = st.number_input("Operating cost increase (%)", 0, 100, int(DEFAULT_STRESS.cost_increase), 1)
    return Shock(revenue, rates, costs)


def stress_outcome(business: Business, facility: Facility, shock: Shock,
                   base: Scenario, stressed: Scenario, grade: Score) -> None:
    cards([
        ("Stressed DSCR", ratio(stressed.ratios.dscr), f"Base {ratio(base.ratios.dscr)}"),
        ("Cash after debt service", euro(stressed.coverage_buffer), f"Base {euro(base.coverage_buffer)}"),
        ("Stressed EBITDA", euro(stressed.ebitda), f"Base {euro(base.ebitda)}"),
        ("Stressed risk band", grade.band, "Higher scores indicate higher risk" if grade.points is None
         else f"{grade.points:.1f} / 100"),
    ])
    with st.container(border=True, key="stress_heat"):
        section("DSCR sensitivity", f"Operating costs held at +{shock.cost_increase:g}%. "
                "A ratio below 1.00× indicates a modelled cash shortfall.")
        figure, drops, rates, values = sensitivity(business, facility, shock)
        if all(value is None for row in values for value in row):
            st.info("A DSCR heatmap needs scheduled principal or interest in at least one scenario.")
        else:
            st.plotly_chart(figure, theme=None, config=PLOT_CONFIG, key="heatmap")
            with st.expander("View sensitivity data"):
                st.dataframe(pd.DataFrame(
                    [[ratio(cell) for cell in row] for row in values],
                    columns=[f"{drop}% revenue decline" for drop in drops],
                    index=[f"+{rate} bps" for rate in rates],
                ), width="stretch")
    st.caption("Cash flows use the change in operating contribution. Existing floating interest is "
               "stressed on its opening balance. Fixed rates are held constant.")


def score_text(result: Score) -> str:
    return "N/A" if result.points is None else f"{result.points:.1f} / 100"


def overview(base: Scenario, stress: Scenario, grade: Score, result: Recommendation) -> None:
    st.html(f'<div class="recommendation"><strong>{escape(result.title)}</strong>'
            f'<span>{escape(result.reason)}</span></div>')
    cards([
        ("Debt service coverage", ratio(base.ratios.dscr), "Cash available / debt service"),
        ("Interest coverage", ratio(base.ratios.interest_coverage), "EBIT / year-one interest"),
        ("Debt-to-EBITDA", ratio(base.ratios.debt_ebitda), "Gross debt at drawdown"),
        ("Cash after debt service", euro(base.coverage_buffer), "Year-one base case"),
    ])
    left, right = st.columns([1, 1.75], gap="medium")
    with left, st.container(border=True, key="gauge"):
        section("Base risk score", "Higher scores indicate higher modelled risk.")
        st.plotly_chart(gauge(grade), theme=None, config=PLOT_CONFIG, key="score_gauge")
        band = "Unscored" if grade.points is None else f"{grade.band} risk"
        st.html(f'<p class="risk-band" style="color:{GRADE_COLOURS[grade.band]}">{escape(band)}</p>')
    with right, st.container(border=True, key="capacity"):
        section("Repayment capacity", "Year-one cash available and scheduled debt service.")
        st.plotly_chart(capacity_chart({"Base case": base, "Selected stress": stress}), theme=None,
                        config=PLOT_CONFIG, key="capacity_chart")
    section("Credit observations")
    for label, items in [("Strengths", result.strengths), ("Weaknesses", result.weaknesses),
                         ("Review flags", result.factors)]:
        st.markdown(f"**{label}** · " + (" · ".join(items) if items else "None flagged by the model"))
    with st.expander("Financial ratios and score contributions"):
        st.dataframe(pd.DataFrame([
            (driver.rule.label, ratio(driver.value, driver.rule.key == "operating_margin"),
             f"{driver.rule.weight:g}", "N/A" if driver.points is None else f"{driver.points:.1f}",
             "N/A" if driver.contribution is None else f"{driver.contribution:.1f}", driver.note)
            for driver in grade.drivers
        ], columns=["Ratio", "Value", "Weight", "Risk points", "Contribution", "Treatment"]),
                     width="stretch", hide_index=True)


def comparison(business: Business, facility: Facility, shock: Shock, rules: tuple[Rule, ...]) -> None:
    section("Compare businesses and facilities", "Benchmark synthetic profiles or save snapshots of your own terms.")
    saved = st.session_state.setdefault("saved_comparisons", [])
    if st.button("Save current case to comparison", disabled=len(saved) >= 5):
        saved.append((business, facility))
    if saved and st.button("Clear saved cases"):
        saved.clear()
    options = {
        "Current case": (business, facility),
        "Current borrower without new facility": (business, replace(facility, amount=0)),
        **{f"Demo · {name}": pair for name, pair in PROFILES.items() if name != st.session_state["preset"]},
        **{f"Saved {index} · {borrower.name}": (borrower, request)
           for index, (borrower, request) in enumerate(saved, start=1)},
    }
    defaults = [name for name in options if name == "Current case" or name.startswith("Demo")]
    choices = st.multiselect("Cases to compare", options, default=defaults, max_selections=5)
    if not choices:
        st.info("Select at least one case.")
        return
    rows = []
    for name in choices:
        borrower, request = options[name]
        base = analyse(borrower, request)
        try:
            stressed = analyse(borrower, request, shock)
        except ValueError:
            stressed = None
        grade = score(base, rules)
        rows.append((name, euro(request.amount), ratio(base.ratios.dscr),
                     ratio(stressed.ratios.dscr) if stressed else "Invalid rate",
                     ratio(base.ratios.debt_ebitda), score_text(grade), grade.band))
    st.dataframe(pd.DataFrame(rows, columns=["Case", "Facility", "Base DSCR", "Stress DSCR",
                                             "Debt / EBITDA", "Base score", "Risk band"]),
                 width="stretch", hide_index=True)


def main() -> None:
    st.set_page_config(page_title="Commercial Credit Desk", page_icon="📊", layout="wide")
    st.html(ROOT / "style.css")
    st.html("""
        <div class="mast"><div class="brand"><span class="brand-mark" aria-hidden="true">CD</span>
        Commercial Credit Desk</div><div class="market">SME lending · EUR</div></div>
        <div class="hero"><h1>Business credit assessment</h1>
        <p>Evaluate repayment capacity, compare facilities and see where a borrower comes under stress.</p></div>
    """)
    first, second = st.columns([1, 1.8], vertical_alignment="bottom")
    with first:
        preset = st.selectbox("Borrower profile", list(PROFILES), key="preset")
    with second:
        st.html('<p class="case-detail">Fictional demo cases. Use synthetic data on this public portfolio app.</p>')
    business, facility = case_form(preset)
    overview_tab, stress_tab, compare_tab, model_tab, report_tab = st.tabs(
        ["Overview", "Stress test", "Compare", "Scoring model", "Credit report"]
    )
    with model_tab:
        rules = model_settings()
    with stress_tab:
        shock = stress_inputs(facility)
    base = analyse(business, facility)
    with stress_tab:
        try:
            stressed = analyse(business, facility, shock)
        except ValueError as exc:
            st.error(str(exc))
            st.caption("Set a rate shock that keeps the floating facility rate within 100%.")
            return
    base_grade, stress_grade = score(base, rules), score(stressed, rules)
    result = recommend(base, stressed, base_grade)
    with overview_tab:
        overview(base, stressed, base_grade, result)
    with stress_tab:
        stress_outcome(business, facility, shock, base, stressed, stress_grade)
    with compare_tab:
        comparison(business, facility, shock, rules)
    with report_tab:
        section("Credit assessment PDF", "Download the current borrower, stress case and scoring assumptions.")
        st.text(f"{business.name} · {euro(facility.amount)} at {facility.annual_rate:.2f}%")
        st.markdown(f"**Review route** · {result.title}")
        file_name = sub(r"[^a-z0-9]+", "-", business.name.lower()).strip("-") or "borrower"
        st.download_button(
            "Download assessment PDF", data=build_report(business, facility, shock, base, stressed,
                                                         base_grade, stress_grade, result),
            file_name=f"{file_name}-credit-assessment.pdf", mime="application/pdf", type="primary",
        )
    st.html('<p class="footer">Illustrative commercial credit model. Review routes support discussion '
            'and require independent underwriting for a real lending decision.</p>')


if __name__ == "__main__":
    main()
