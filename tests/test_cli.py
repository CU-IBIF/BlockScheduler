"""Command line end to end on the demo semester (REQ-OUT, REQ-UI-01)."""
from openpyxl import load_workbook

from blocksched.cli import main
from blocksched.schedule import read_schedule
from synth import make_db, semester

PERIOD = ["--from", "2026-09-07", "--to", "2026-11-29"]


def test_analyze_plan_validate_comply(tmp_path, capsys):
    db = str(make_db(tmp_path / "demo.duckdb", semester()))
    out = tmp_path / "out"
    assert main(["analyze", "--db", db, *PERIOD, "--out", str(out)]) == 0
    text = capsys.readouterr().out
    assert "Confocal Microscope: Meets threshold now" in text and "group Lab A: Power user now" in text
    wb = load_workbook(out / "analysis_2026-09-07_2026-11-29.xlsx")
    assert wb.sheetnames == ["About", "Instruments", "Instrument weeks", "Power users", "Power user weeks"]
    assert wb["Instruments"]["A2"].value == "Confocal Microscope"

    assert main(["plan", "--db", db, *PERIOD, "--out", str(out)]) == 0
    plan = out / "plan_2026-11-29.csv"
    assert len(read_schedule(plan).slots) == 7
    assert "Grid Confocal Microscope" in load_workbook(out / "plan_2026-11-29.xlsx").sheetnames

    assert main(["validate", str(plan), "--as-of", "2026-12-01"]) == 0
    assert "0 error(s)" in capsys.readouterr().out
    bad = tmp_path / "bad.csv"
    bad.write_text(plan.read_text().replace("Mon,09:00,13:00", "Mon,08:00,13:00"))
    assert main(["validate", str(bad)]) == 1

    assert main(["comply", "--db", db, *PERIOD, "--out", str(out), str(plan)]) == 0
    assert "60 block weeks" in capsys.readouterr().out
    assert load_workbook(out / "compliance_2026-09-07_2026-11-29.xlsx").sheetnames == [
        "About", "Flags", "Block weeks", "Open slots"]


def test_plan_named_resource_and_errors(tmp_path, capsys):
    db = str(make_db(tmp_path / "demo.duckdb", semester()))
    out = str(tmp_path / "out")
    assert main(["plan", "--db", db, *PERIOD, "--out", out, "--resource", "Widefield Microscope"]) == 0
    assert main(["plan", "--db", db, *PERIOD, "--out", out, "--resource", "Nope"]) == 2
    assert main(["analyze", "--db", str(tmp_path / "missing.duckdb"), *PERIOD]) == 2
    assert "no database" in capsys.readouterr().err
