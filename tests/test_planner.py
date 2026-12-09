"""Starting block plan (REQ-PLN)."""
from datetime import time, timedelta

from blocksched.analysis import analyse
from blocksched.data import load_reservations
from blocksched.planner import _block_sizes, grid, plan_all, plan_resource
from blocksched.schedule import validate_resource
from synth import MONDAY, make_db, semester, weekly

CONF = "Confocal Microscope"


def analysis(tmp_path, bookings, rules, weeks=12):
    db = make_db(tmp_path / "t.duckdb", bookings)
    return analyse(load_reservations(db), MONDAY, MONDAY + timedelta(weeks=weeks, days=-1), rules)


def test_block_sizes():
    assert _block_sizes(10, 4, 2) == [4, 3, 3]
    assert _block_sizes(5, 4, 2) == [3, 2]
    assert _block_sizes(4, 4, 2) == [4]


def test_semester_plan(tmp_path, rules):
    a = analysis(tmp_path, semester(), rules)
    [plan] = plan_all(a)                               # only the confocal meets the threshold now
    assert plan.resource == CONF and plan.demand_avg == 24
    assert [f for f in plan.findings if f.severity == "error"] == []
    by = {g.group: g for g in plan.groups}
    assert set(by) == {"Lab A", "Lab B"}               # Labs C and D (2 h/wk) stay with the open time
    assert by["Lab A"].power_user and by["Lab A"].allocated == 12 and by["Lab B"].allocated == 8
    opens = [s for s in plan.slots if s.kind == "open"]
    assert len(opens) == 2 and all(s.hours == 4 for s in opens) and len({s.day for s in opens}) == 2
    assert all(not (s.day == 3 and s.start < time(13) and time(12) < s.end) for s in opens)   # not in the seminar
    # Blocks follow the groups' habits: Lab A Tue/Thu mornings and Fri afternoon, Lab B Mon morning and Wed afternoon.
    held = {(s.holder, s.day, s.start) for s in plan.slots if s.kind == "block"}
    assert held == {("Lab A", 1, time(8)), ("Lab A", 3, time(8)), ("Lab A", 4, time(13)),
                    ("Lab B", 0, time(9)), ("Lab B", 2, time(13))}
    # Open time is where the light users booked (Tue/Thu 14-16).
    assert all(s.start <= time(14) and s.end >= time(16) for s in opens)
    assert plan.open_hours == 25
    g = grid(plan, rules)
    assert g[0] == ["Time", "Mon", "Tue", "Wed", "Thu", "Fri"] and len(g) == 10


def test_oversubscribed_plan_is_scaled_and_valid(tmp_path, rules):
    bookings = []
    for n, lab in enumerate(["Lab A", "Lab B", "Lab C", "Lab D", "Lab E"]):
        for day in range(5):
            bookings += weekly(CONF, MONDAY, 8, day, 8 + n * 1.8, 1.8, pi=lab, user=f"U{n}")
    a = analysis(tmp_path, bookings, rules, weeks=8)
    plan = plan_resource(a, CONF)
    assert any("Oversubscribed" in n for n in plan.notes)
    assert sum(g.allocated for g in plan.groups) <= 45 - 8
    assert [f for f in plan.findings if f.severity == "error"] == []
    assert validate_resource(CONF, plan.slots, rules) == plan.findings


def test_plan_for_quiet_resource_keeps_everything_open(tmp_path, rules):
    a = analysis(tmp_path, semester(), rules)
    plan = plan_resource(a, "Widefield Microscope")
    assert [s.kind for s in plan.slots] == ["open", "open"] and plan.open_hours == 45
    assert any("No group uses" in n for n in plan.notes)


def test_plan_without_complete_weeks(tmp_path, rules):
    db = make_db(tmp_path / "t.duckdb", semester())
    a = analyse(load_reservations(db), MONDAY, MONDAY + timedelta(days=3), rules)
    assert plan_resource(a, CONF).slots == []
