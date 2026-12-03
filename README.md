# Commercial Credit Desk

[Open the live dashboard](https://commercial-credit-desk.streamlit.app/)

A Python dashboard for reviewing the repayment capacity of small and medium-sized businesses. Start with a fictional borrower, size a commercial term loan, and see how revenue pressure, cost inflation and rate increases affect coverage. A companion to [Mortgage Lab](https://github.com/matheusa1791/mortgage-lab).

[![Tests](https://github.com/matheusa1791/commercial-credit-desk/actions/workflows/tests.yml/badge.svg)](https://github.com/matheusa1791/commercial-credit-desk/actions/workflows/tests.yml)

![Credit Desk overview with repayment indicators, risk gauge and base versus stress chart](docs/overview.png)

## Run locally

Use Python 3.12. Run these commands from the project directory on macOS or Linux.

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py
```

On Windows, use `.\.venv\Scripts\python.exe` in place of `.venv/bin/python`. Streamlit prints the local URL.

## Analyse a case

1. Select one of three fictional SME profiles or edit its financial statements and facility terms.
2. Read the base repayment capacity, ratio drivers and illustrative review route.
3. Stress revenue, interest rates and operating costs. The sensitivity grid varies revenue and rates while holding the selected cost shock fixed.
4. Compare the active case with other borrowers, with no new facility, or with saved snapshots of alternative terms. All comparisons use the same stress and scoring assumptions.
5. Edit rubric weights and strong/weak anchors, or download a formatted credit assessment PDF.

![Credit Desk stress test with interactive DSCR sensitivity grid](docs/stress-test.png)

[Example credit assessment PDF](docs/credit-assessment.pdf)

## Financial methodology

The horizon is the first 12 months after drawdown. Amounts are in euros. Supply operating results and debt-service inputs on the same annual basis, with a balance sheet at the reporting date. CFADS is cash flow available for debt service, entered after cash taxes, working-capital investment and maintenance capex, and before interest and principal.

| Metric | Definition |
|---|---|
| **DSCR** | Annual CFADS ÷ first-year principal and interest on existing debt and the proposed facility |
| **Interest coverage** | EBIT ÷ first-year interest on existing debt and the proposed facility |
| **Debt-to-equity** | Gross interest-bearing debt at drawdown ÷ book equity |
| **Current ratio** | Reporting-date current assets ÷ reporting-date current liabilities |
| **Operating margin** | EBIT ÷ revenue × 100 |
| **Debt-to-EBITDA** | Gross interest-bearing debt at drawdown ÷ annual EBITDA |

Book equity equals assets less liabilities. EBIT equals EBITDA less depreciation and amortisation. Gross debt includes the full requested amount at drawdown. The current ratio and book equity use the supplied reporting-date balance sheet, so the model holds liquidity and equity fixed in stress.

For principal `P`, monthly rate `r` and term `n` in months, the monthly instalment is `P × r ÷ [1 − (1 + r)^(−n)]`, with `P ÷ n` at zero interest. The engine amortises up to 12 payments, splitting each into interest and principal. Facilities maturing before month 12 contribute only scheduled payments up to maturity. Existing principal and interest are supplied separately.

### Stress transmission

- **Revenue** falls by the entered percentage.
- **Cash operating costs** reduce with volume in proportion to the entered volume-sensitive share, then the remaining cost base rises by the cost shock.
- **EBITDA and CFADS** move by the resulting change in revenue less cash costs. Reported EBITDA can differ from revenue less costs. The app flags the difference and holds it constant. Depreciation, taxes, working capital and capex assumptions stay fixed.
- **Interest** rises by the rate shock on the floating share of existing opening debt. A floating new facility is re-amortised at its stressed rate. Fixed-rate debt keeps its rate.

**Worked example.** Alder Precision borrows €725,000 for 60 months at 6.25%. Base DSCR is **1.79×** and risk is **18.4/100**. A 10% revenue decline, 200-basis-point rate increase and 5% cost increase move DSCR to **0.59×** and risk to **71.0/100**. The resulting review route calls for examining the structure and mitigants.

### Scoring model

| Ratio | Weight | Strong anchor | Weak anchor |
|---|---:|---:|---:|
| DSCR | 30 | 2.00× | 0.85× |
| Interest coverage | 15 | 5.00× | 1.00× |
| Debt-to-equity | 10 | 0.50× | 3.00× |
| Current ratio | 10 | 2.00× | 0.75× |
| Operating margin | 15 | 18.00% | 0.00% |
| Debt-to-EBITDA | 20 | 1.50× | 6.00× |

The engine maps each metric to `100 × (value − strong) ÷ (weak − strong)` and clamps the result to 0–100. The weighted average divides by the sum of the applicable weights and is rounded to one decimal before classification. Zero weights disable drivers. Ratios without a usable denominator are omitted, except that non-positive equity and non-positive EBITDA with debt outstanding receive 100 risk points for their affected leverage metric. A case is unscored if all applicable weights are zero.

Risk bands are **Low** (<30), **Moderate** (30–<55), **Elevated** (55–<75) and **High** (75–100). A driver at 30 points or below is a strength and at 65 or above is a weakness. Non-positive equity, non-positive EBITDA, or a base debt-service shortfall trigger a capacity escalation. A stressed shortfall, elevated/high/unscored base result, or absence of scheduled debt service prompts review of structure and mitigants. Other cases progress to due diligence.

The flows and ratio selection draw on the EBA guidelines on enterprise creditworthiness and sensitivity analysis, particularly section 5.2 and Annex 3. Annex 3 lists an EBITDA-based total DSCR example. This project explicitly uses the CFADS variant to distinguish accounting earnings from available cash. The rubric, bands and guardrails are portfolio design choices. [EBA guidelines](https://www.eba.europa.eu/activities/single-rulebook/regulatory-activities/credit-risk/guidelines-loan-origination-and-monitoring) · [EBA final report](https://www.eba.europa.eu/sites/default/files/document_library/Publications/Guidelines/2020/Guidelines%20on%20loan%20origination%20and%20monitoring/884283/EBA%20GL%202020%2006%20Final%20Report%20on%20GL%20on%20loan%20origination%20and%20monitoring.pdf)

### Scope and limitations

The model uses selected inputs from a single period and fictional SMEs. The score is a transparent risk ranking with no probability-of-default calibration or lender approval authority. Actual underwriting also requires verified multi-period financials, facility structure, borrower and management assessment, collateral and guarantees, covenants and wider sector and concentration risks. The stress is a static first-year view. It holds several cash and balance-sheet assumptions constant and approximates existing floating interest on opening balances. Use synthetic data on the hosted demonstration.

## Architecture and tests

| Module | Responsibility |
|---|---|
| `finance.py` | Input validation, amortisation, operating stress and ratios |
| `risk.py` | Configurable scoring, classification, explanations and capacity guardrails |
| `profiles.py` | Three independently constructed synthetic SME examples |
| `visuals.py` | Plotly risk gauge, cash capacity chart and sensitivity grid |
| `reporting.py` | In-memory, formatted A4 PDF export |
| `app.py` | Streamlit interface and session state |

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

GitHub Actions runs the tests on pushes and pull requests. Coverage includes independent payment and stress checks, scoring and zero denominator cases, UI validation, profile comparisons and PDF extraction.

[MIT licence](LICENSE)
