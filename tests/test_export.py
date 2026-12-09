"""Every table holds one type per column, so the GUI shows it as is (Streamlit/Arrow) and Excel gets numbers."""
from datetime import date, datetime, time, timedelta

from openpyxl import load_workbook

from blocksched import export as e
from blocksched.analysis import analyse
from blocksched.compliance import monitor
from blocksched.data import load_reservations
from blocksched.planner import plan_all
from blocksched.schedule import Schedule, Slot
from synth import MONDAY, Booking, at, make_db, semester, weekly


def mixed_columns(table: e.Table) -> list[str]:
    bad = []
    for i, header in enumerate(table.headers):
        kinds = set()
        for row in table.rows:
            v = row[i]
            if v is None:
                continue
            kinds.add("number" if isinstance(v, (int, float)) and not isinstance(v, bool) else
                      "date" if isinstance(v, (date, datetime)) else type(v).__name__)
        if len(kinds) > 1:
            bad.append(f"{header}: {sorted(kinds)}")
    return bad


def test_no_table_mixes_types(tmp_path, rules):
    end = MONDAY + timedelta(weeks=12, days=-1)
    bookings = semester()
    # Lab F qualifies in some weeks only (mixed qualifying / ordinary weeks in one column), and Lab A reserves
    # one block late and leaves another unreserved (blank and filled "First reserved").
    bookings += weekly("Confocal Microscope", MONDAY, 3, 4, 0, 20, pi="Lab F", user="Fay User")
    bookings += weekly("Lightsheet Microscope", MONDAY + timedelta(weeks=3), 9, 0, 13, 2, pi="Lab F", user="Fay User")
    d = MONDAY + timedelta(weeks=11)
    bookings.append(Booking("Widefield Microscope", at(d, 8), at(d, 9), pi="Lab B", created=at(d, 7)))
    db = make_db(tmp_path / "t.duckdb", bookings)
    reservations = load_reservations(db)
    a = analyse(reservations, MONDAY, end, rules)
    plans = plan_all(a)
    schedule = plans[0].schedule()
    schedule.slots.append(Slot("Widefield Microscope", 0, time(8), time(12), "Lab B"))
    c = monitor(reservations, schedule, MONDAY, end, rules, a.power_groups())
    tables = {**e.analysis_sheets(a, plans), "Block weeks": e.occurrences_table(c), "Flags": e.compliance_flags_table(c),
              "Open slots": e.open_use_table(c), "Power users (eligible)": e.power_users_table(a, True)}
    weeks = tables["Power user weeks"]
    assert weeks.highlight and len(weeks.highlight) < sum(len(r) - 2 for r in weeks.rows)
    assert {o.first_created is None for o in c.occurrences} == {True, False}
    assert {name: mixed_columns(t) for name, t in tables.items() if mixed_columns(t)} == {}

    path = tmp_path / "x.xlsx"
    path.write_bytes(e.workbook_bytes({"Power user weeks": weeks}))
    ws = load_workbook(path)["Power user weeks"]
    r, col = next(iter(weeks.highlight))
    assert isinstance(ws.cell(r + 2, col + 1).value, (int, float))     # a number, not "22.0 *"
    assert ws.cell(r + 2, col + 1).fill.fgColor.rgb.endswith("FCE4D6")
