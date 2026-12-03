"""Plotly views and accessible numerical formatting for the credit desk."""

from math import ceil

import plotly.graph_objects as go

from finance import Business, Facility, Scenario, Shock, analyse
from risk import Score

NAVY = "#132541"
BLUE = "#2563cf"
TEAL = "#11796d"
INK = "#425777"
GRID = "#e7edf7"
GRADE_COLOURS = {
    "Low": "#11796d", "Moderate": "#285cc0", "Elevated": "#986112",
    "High": "#a83848", "Unscored": INK,
}
PLOT_CONFIG = {"displayModeBar": False, "responsive": True}


def euro(amount: float, digits: int = 0) -> str:
    return f"{'−' if amount < 0 else ''}€{abs(amount):,.{digits}f}"


def ratio(value: float | None, percentage: bool = False) -> str:
    if value is None:
        return "N/A"
    return f"{value:,.1f}%" if percentage else f"{value:,.2f}×"


def gauge(result: Score) -> go.Figure:
    value = result.points
    colour = GRADE_COLOURS[result.band]
    figure = go.Figure()
    if value is not None:
        figure.add_indicator(
            mode="gauge+number", value=value, number={"font": {"size": 43, "color": NAVY},
                                                       "suffix": " / 100", "valueformat": ".1f"},
            domain={"x": [0.09, 0.91], "y": [0.10, 0.92]},
            gauge={
                "axis": {"range": [0, 100], "tickvals": [0, 30, 55, 75, 100],
                         "tickwidth": 1, "tickcolor": INK},
                "bar": {"color": colour, "thickness": 0.40}, "borderwidth": 0,
                "steps": [
                    {"range": [0, 30], "color": "#d9eee8"},
                    {"range": [30, 55], "color": "#dce9ff"},
                    {"range": [55, 75], "color": "#f6e8cd"},
                    {"range": [75, 100], "color": "#f3dbe0"},
                ],
            },
        )
    else:
        figure.add_annotation(text="Unscored", x=0.5, y=0.5, showarrow=False, font={"size": 23})
    figure.update_layout(
        height=220, margin={"l": 8, "r": 8, "t": 8, "b": 8},
        paper_bgcolor="white", font={"color": INK, "family": "DM Sans, sans-serif"},
        xaxis={"visible": False}, yaxis={"visible": False},
    )
    return figure


def capacity_chart(cases: dict[str, Scenario]) -> go.Figure:
    figure = go.Figure()
    for label, colour, values in [
        ("Cash available", BLUE, [case.cfads for case in cases.values()]),
        ("Debt service", TEAL, [case.debt_service for case in cases.values()]),
    ]:
        figure.add_bar(
            x=list(cases), y=values, name=label, marker_color=colour,
            hovertemplate="€%{y:,.0f}<extra>%{fullData.name}</extra>",
        )
    figure.update_layout(
        barmode="group", bargap=0.45, bargroupgap=0.08, height=269,
        paper_bgcolor="white", plot_bgcolor="white", margin={"l": 12, "r": 14, "t": 12, "b": 25},
        font={"color": INK, "family": "DM Sans, sans-serif"},
        legend={"orientation": "h", "x": 0, "y": 1.17}, hovermode="x unified",
        xaxis={"fixedrange": True},
        yaxis={"tickprefix": "€", "tickformat": "~s", "gridcolor": GRID,
               "zerolinecolor": "#a2b3ce", "automargin": True, "fixedrange": True},
    )
    return figure


def sensitivity(
    business: Business, facility: Facility, selected: Shock,
) -> tuple[go.Figure, list[int], list[int], list[list[float | None]]]:
    # Include the selected severity in the grid and cap the modelled nominal rate at 100%.
    drops = sorted({0, 5, 10, 15, 20, 25, 30, round(selected.revenue_drop)})
    max_bps = facility.maximum_shock_bps
    upper = min(max_bps, max(400, 100 * ceil(selected.rate_bps / 100)))
    rate_step = max(100, 100 * ceil(upper / 600))
    rates = sorted({*range(0, upper + 1, rate_step), upper, min(max_bps, round(selected.rate_bps))})
    values = [
        [analyse(business, facility, Shock(drop, bps, selected.cost_increase)).ratios.dscr for drop in drops]
        for bps in rates
    ]
    heatmap = go.Heatmap(
        x=[f"{drop}%" for drop in drops], y=[f"+{bps}" for bps in rates], z=values,
        zmin=0, zmax=2, xgap=3, ygap=3, hoverongaps=False,
        text=[[ratio(x) if x is not None else "" for x in row] for row in values],
        texttemplate="%{text}", textfont={"size": 12, "color": NAVY},
        colorscale=[[0, "#e29caa"], [0.499, "#f5d2d8"], [0.5, "#f4ecd8"],
                    [0.7, "#dceee8"], [1, "#78c1ae"]],
        colorbar={"title": "DSCR", "tickvals": [0, 1, 2], "ticktext": ["≤0×", "1×", "≥2×"],
                  "thickness": 10, "len": 0.82},
        hovertemplate="Revenue decline %{x}<br>Rate shock %{y} bps<br>DSCR %{text}<extra></extra>",
    )
    figure = go.Figure(heatmap)
    figure.update_layout(
        height=max(300, 30 * len(rates) + 115), margin={"l": 8, "r": 8, "t": 8, "b": 8},
        paper_bgcolor="white", plot_bgcolor="white", font={"color": INK, "family": "DM Sans, sans-serif"},
        xaxis={"title": "Revenue decline", "type": "category", "fixedrange": True, "automargin": True},
        yaxis={"title": "Interest rate shock (bps)", "type": "category", "fixedrange": True,
               "automargin": True},
    )
    return figure, drops, rates, values
