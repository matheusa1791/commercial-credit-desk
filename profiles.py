"""Fictional Irish SME cases for demonstration, with amounts in euros."""

from finance import Business, Facility

PROFILES = {
    "Alder Precision": (
        Business(
            name="Alder Precision", industry="Industrial manufacturing",
            revenue=7_800_000, operating_costs=6_550_000, ebitda=1_250_000,
            depreciation=260_000, cfads=940_000, assets=6_200_000, liabilities=3_450_000,
            current_assets=2_350_000, current_liabilities=1_380_000,
            existing_debt=2_250_000, existing_principal_due=230_000, existing_interest=125_000,
            variable_cost_share=72, floating_debt_share=45,
        ),
        Facility(725_000, 6.25, 60, True),
    ),
    "Harbour Cold Chain": (
        Business(
            name="Harbour Cold Chain", industry="Transport and logistics",
            revenue=5_600_000, operating_costs=4_650_000, ebitda=950_000,
            depreciation=300_000, cfads=620_000, assets=4_900_000, liabilities=3_420_000,
            current_assets=1_250_000, current_liabilities=1_200_000,
            existing_debt=2_530_000, existing_principal_due=290_000, existing_interest=150_000,
            variable_cost_share=75, floating_debt_share=65,
        ),
        Facility(510_000, 6.85, 72, True),
    ),
    "Rowan Food Markets": (
        Business(
            name="Rowan Food Markets", industry="Food retail",
            revenue=4_400_000, operating_costs=4_130_000, ebitda=270_000,
            depreciation=105_000, cfads=185_000, assets=2_380_000, liabilities=1_960_000,
            current_assets=620_000, current_liabilities=770_000,
            existing_debt=1_350_000, existing_principal_due=165_000, existing_interest=105_000,
            variable_cost_share=85, floating_debt_share=85,
        ),
        Facility(290_000, 7.5, 48, False),
    ),
}
