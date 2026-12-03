"""Generate an in-memory A4 credit assessment for the selected illustrative case."""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.pagesizes import A4
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from finance import Business, Facility, Scenario, Shock
from risk import Recommendation, Score
from visuals import euro, ratio

NAVY = colors.HexColor("#132541")
BLUE = colors.HexColor("#2357c6")
SLATE = colors.HexColor("#4f6381")
PALE = colors.HexColor("#edf3ff")


def build_report(
    business: Business, facility: Facility, shock: Shock,
    base: Scenario, stressed: Scenario, base_score: Score, stress_score: Score,
    recommendation: Recommendation,
) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=19*mm, rightMargin=19*mm,
                            topMargin=27*mm, bottomMargin=20*mm,
                            title="Commercial Credit Desk - Credit Assessment", author="Commercial Credit Desk")
    title = ParagraphStyle("Title", fontName="Helvetica-Bold", fontSize=26, leading=30,
                           textColor=NAVY, spaceAfter=8)
    heading = ParagraphStyle("Heading", fontName="Helvetica-Bold", fontSize=12, leading=15,
                             textColor=NAVY, spaceBefore=13, spaceAfter=6, keepWithNext=True)
    regular = ParagraphStyle("Body", fontName="Helvetica", fontSize=9.5, leading=14,
                             textColor=SLATE, spaceAfter=7, alignment=TA_LEFT)
    cell_style = ParagraphStyle("Cell", parent=regular, fontSize=9, leading=11, spaceAfter=0)

    def para(value: str, style: ParagraphStyle = regular) -> Paragraph:
        # ReportLab's XML-style paragraphs must not interpret user-supplied names as markup.
        return Paragraph(escape(value.replace("−", "-").replace("–", "-").replace("—", "-")), style)

    def table(headers, rows, widths):
        body = [[para(str(cell), cell_style) for cell in row] for row in rows]
        result = Table([list(headers), *body], colWidths=[width * mm for width in widths], repeatRows=1)
        result.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 9),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [PALE, colors.white]),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        return result

    def score_text(result: Score) -> str:
        return result.band if result.points is None else f"{result.points:.1f} / 100 ({result.band})"

    def frame(canvas, document):
        width, height = A4
        canvas.setFillColor(NAVY)
        canvas.rect(0, height - 19*mm, width, 19*mm, fill=True, stroke=False)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 11)
        canvas.drawString(19*mm, height - 11.5*mm, "COMMERCIAL CREDIT DESK")
        canvas.setFillColor(SLATE)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(19*mm, 12*mm, "Illustrative SME credit analysis | EUR")
        canvas.drawRightString(width - 19*mm, 12*mm, str(document.page))

    rate_type = "floating" if facility.floating else "fixed"
    story = [
        para("Credit assessment", title),
        para(f"{business.name} | {business.industry or 'Sector unspecified'}"),
        para(f"Facility: {euro(facility.amount)} | {facility.annual_rate:.2f}% {rate_type} | "
             f"{facility.term_months} months"),
        para(recommendation.title, heading),
        para(recommendation.reason),
        para(f"Base risk {score_text(base_score)}   |   Stressed risk {score_text(stress_score)}"),
        para(f"Stress: revenue -{shock.revenue_drop:g}% | interest +{shock.rate_bps:g} bps | "
             f"operating costs +{shock.cost_increase:g}%"),
        para("Year-one repayment capacity", heading),
        table(("Measure", "Base", "Stress"),
              [(label, euro(getattr(base, field)), euro(getattr(stressed, field))) for label, field in (
                  ("Revenue", "revenue"), ("EBITDA", "ebitda"),
                  ("Cash flow available for debt service", "cfads"), ("Total interest", "total_interest"),
                  ("Total debt service", "debt_service"), ("Cash after debt service", "coverage_buffer"),
              )], (84, 44, 44)),
        para("Credit observations", heading),
        para("Strengths: " + (", ".join(recommendation.strengths) or "No strong model drivers.")),
        para("Weaknesses: " + (", ".join(recommendation.weaknesses) or "No drivers at the weakness threshold.")),
        para("Review flags: " + (" ".join(recommendation.factors) or "No model guardrails breached.")),
        Spacer(1, 4*mm),
        para("Portfolio demonstration. The score is a rules-based assessment of modelled inputs. "
             "Use independent underwriting and source financial statements for actual credit decisions."),
        PageBreak(),
        para("Financial drivers", title),
        para("Higher scores indicate higher modelled risk. Credits are ranked using applicable weighted "
             "ratios. Reported figures and facility terms remain user assumptions."),
        table(("Ratio", "Base", "Stress", "Wt.", "Strong", "Weak"),
              [(driver.rule.label, ratio(driver.value, driver.rule.key == "operating_margin"),
                ratio(stress_driver.value, driver.rule.key == "operating_margin"),
                f"{driver.rule.weight:g}", f"{driver.rule.strong:g}", f"{driver.rule.weak:g}")
               for driver, stress_driver in zip(base_score.drivers, stress_score.drivers, strict=True)],
              (61, 26, 26, 17, 21, 21)),
        para("Input and scenario assumptions", heading),
        table(("Measure", "Value", "Measure", "Value"), [
            ("Cash operating costs", euro(business.operating_costs), "Total assets", euro(business.assets)),
            ("D&A", euro(business.depreciation), "Total liabilities", euro(business.liabilities)),
            ("Reported EBITDA bridge", euro(business.ebitda_bridge), "Current assets", euro(business.current_assets)),
            ("Existing debt at opening", euro(business.existing_debt), "Current liabilities", euro(business.current_liabilities)),
            ("Existing principal due", euro(business.existing_principal_due), "Existing interest", euro(business.existing_interest)),
            ("Volume-sensitive costs", f"{business.variable_cost_share:g}%", "Floating existing debt",
             f"{business.floating_debt_share:g}%"),
        ], (53, 33, 50, 36)),
        para("Model scope", heading),
        para("DSCR uses cash flow available for debt service divided by first-year principal and interest. "
             "The stress carries the change in operating contribution into cash flow, keeps taxes, capital "
             "expenditure and working capital assumptions fixed, and reprices floating-rate debt."),
        para("Liquidity uses the reporting-date balance sheet. Gross leverage includes the requested "
             "facility at drawdown. Collateral, covenants, portfolio concentration and term-out risks "
             "require separate assessment."),
        para("Methodology reference: EBA Guidelines on Loan Origination and Monitoring, section 5 and Annex 3."),
    ]
    doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return buffer.getvalue()
