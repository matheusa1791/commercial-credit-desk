from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


def launch() -> AppTest:
    return AppTest.from_file(str(APP), default_timeout=20).run()


def test_dashboard_renders_every_view_and_pdf_export():
    app = launch()
    assert not app.exception
    assert not app.error
    assert [tab.label for tab in app.tabs] == [
        "Overview", "Stress test", "Compare", "Scoring model", "Credit report",
    ]
    assert len(app.get("plotly_chart")) == 3
    assert len(app.get("download_button")) == 1


def test_rejects_bad_form_values_and_applies_valid_changes():
    app = launch()
    app.number_input(key="case_0_revenue").set_value(0.0)
    next(button for button in app.button if button.label == "Apply borrower and facility").click().run()
    assert "last applied case" in app.error[0].value
    app.number_input(key="case_0_revenue").set_value(7_500_000.0)
    next(button for button in app.button if button.label == "Apply borrower and facility").click().run()
    assert not app.error
    assert not app.exception
    assert "differs from revenue less costs" in app.warning[0].value


def test_switches_profiles_and_saves_case_for_comparison():
    app = launch()
    app.selectbox(key="preset").select("Rowan Food Markets").run()
    assert not app.exception
    next(button for button in app.button if button.label == "Save current case to comparison").click().run()
    app.multiselect[0].select("Saved 1 · Rowan Food Markets").run()
    assert not app.exception
    assert "Saved 1 · Rowan Food Markets" in app.multiselect[0].value
