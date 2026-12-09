"""The Streamlit GUI runs on the demo data without errors (REQ-UI-02)."""
from datetime import date
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from synth import make_db, semester  # noqa: E402

APP = str(Path(__file__).parents[1] / "src" / "blocksched" / "gui.py")


def test_gui_shows_instruments_power_users_and_plan(tmp_path, monkeypatch):
    db = make_db(tmp_path / "demo.duckdb", semester())
    monkeypatch.setenv("BLOCKSCHED_DB", str(db))
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.date_input(key="bs.to").set_value(date(2026, 11, 29)).run()
    at.date_input(key="bs.from").set_value(date(2026, 9, 7)).run()
    assert not at.exception
    assert "12 complete weeks" in at.caption[0].value
    instruments = at.dataframe[0].value
    assert instruments.iloc[0]["Resource"] == "Confocal Microscope"
    assert instruments.iloc[0]["Status"] == "Meets threshold now"
    power = at.dataframe[1].value
    assert list(power["Name"]) == ["Lab A"]
    grid = at.dataframe[3].value                          # the plan grid of the confocal
    assert list(grid.columns) == ["Time", "Mon", "Tue", "Wed", "Thu", "Fri"]
    assert grid.iloc[0]["Tue"] == "Lab A"
    assert [s.value for s in at.success] == ["The schedule follows the block-schedule rules."]


def test_gui_reports_a_missing_database(tmp_path, monkeypatch):
    monkeypatch.setenv("BLOCKSCHED_DB", str(tmp_path / "none.duckdb"))
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception and "no database" in at.error[0].value


def test_render_embedded_without_database_input(tmp_path):
    """As the reporting tool's tab calls it: its own database path, no path box, a rules file."""
    db = make_db(tmp_path / "demo.duckdb", semester())
    rules = tmp_path / "rules.yaml"
    rules.write_text("instrument_threshold:\n  prime_hours_per_week: 30\n")

    def host(db_path, rules_path):
        from blocksched.gui import render
        render(db_path, rules_path, key="host", db_input=False)

    at = AppTest.from_function(host, args=(str(db), str(rules)), default_timeout=60).run()
    at.date_input(key="host.to").set_value(date(2026, 11, 29)).run()
    at.date_input(key="host.from").set_value(date(2026, 9, 7)).run()
    assert not at.exception and not at.text_input
    assert at.dataframe[0].value.iloc[0]["Status"] == "Below threshold"   # 24 h a week, rules file sets 30
