"""Schedule file and rule checks (P2, P6, P7, P10, P11, P16, P17)."""
from datetime import date, time

import pytest

from blocksched.rules import load_rules
from blocksched.schedule import (OPEN, Schedule, ScheduleError, Slot, read_schedule, review_findings, schedule_csv,
                                 validate)

R = "Confocal Microscope"


def ok_open():
    return [Slot(R, 1, time(13), time(17), OPEN, "open"), Slot(R, 3, time(8), time(12), OPEN, "open")]


def errors(slots, rules):
    return [(f.rule, f.message) for f in validate(Schedule(slots), rules) if f.severity == "error"]


def test_a_good_schedule_passes(rules):
    slots = ok_open() + [Slot(R, 0, time(8), time(12), "Lab A"), Slot(R, 0, time(13), time(17), "Lab B")]
    assert errors(slots, rules) == []


def test_block_over_4_prime_hours(rules):
    assert [e[0] for e in errors(ok_open() + [Slot(R, 0, time(8), time(13), "Lab A")], rules)] == ["P6"]


def test_extended_block_with_4_prime_hours_is_allowed(rules):
    assert errors(ok_open() + [Slot(R, 0, time(13), time(21), "Lab A"), Slot(R, 2, time(5), time(12), "Lab A")],
                  rules) == []
    assert [e[0] for e in errors(ok_open() + [Slot(R, 0, time(12), time(21), "Lab A")], rules)] == ["P6"]


def test_touching_blocks_count_as_one(rules):
    slots = ok_open() + [Slot(R, 0, time(8), time(12), "Lab A"), Slot(R, 0, time(12), time(14), "Lab A")]
    assert [e[0] for e in errors(slots, rules)] == ["P6"]
    slots[-1].holder = "Lab B"
    assert errors(slots, rules) == []


def test_full_prime_day_needs_consensus(rules):
    day = [Slot(R, 4, time(8), time(12), "Lab A"), Slot(R, 4, time(13), time(17), "Lab A"),
           Slot(R, 4, time(12), time(13), "Lab A")]
    found = validate(Schedule(ok_open() + day[:2] + [Slot(R, 4, time(12), time(13), "Lab B")]), rules)
    assert not [f for f in found if f.rule == "P7"]
    found = errors(ok_open() + [Slot(R, 4, time(8), time(12), "Lab A"), Slot(R, 4, time(12, 30), time(17), "Lab A"),
                                Slot(R, 4, time(12), time(12, 30), "Lab A")], rules)
    assert "P7" in [e[0] for e in found]
    agreed = [Slot(R, 4, time(8), time(12), "Lab A", consensus=True), Slot(R, 4, time(13), time(17), "Lab A",
              consensus=True), Slot(R, 4, time(12), time(13), "Lab A", consensus=True)]
    result = validate(Schedule(ok_open() + agreed), rules)
    assert [f.severity for f in result if f.rule == "P7"] == ["warning"]
    assert [f.severity for f in result if f.rule == "P6"] == ["warning"]     # the agreed day isn't an error either
    assert not [f for f in result if f.severity == "error"]


def test_overlapping_slots(rules):
    slots = ok_open() + [Slot(R, 0, time(8), time(12), "Lab A"), Slot(R, 0, time(11), time(13), "Lab B")]
    assert [e[0] for e in errors(slots, rules)] == ["P2"]
    slots[-1].valid_from, slots[-2].valid_to = date(2027, 1, 1), date(2026, 12, 31)   # not at the same time
    assert errors(slots, rules) == []


def test_open_time_requirements(rules):
    assert {e[0] for e in errors([Slot(R, 1, time(13), time(17), OPEN, "open")], rules)} == {"P10", "P11"}
    # 8 open hours, but in one piece: not two separate blocks.
    assert [e[0] for e in errors([Slot(R, 1, time(8), time(16), OPEN, "open")], rules)] == ["P11"]
    # Partly outside prime hours: only prime hours count.
    found = validate(Schedule([Slot(R, 1, time(13), time(19), OPEN, "open"), Slot(R, 2, time(8), time(12), OPEN, "open")]),
                     rules)
    assert [f.rule for f in found if f.severity == "warning"] == ["P10"]


def test_open_slot_in_seminar_time(rules, tmp_path):
    slots = [Slot(R, 3, time(11), time(15), OPEN, "open"), Slot(R, 1, time(8), time(12), OPEN, "open")]
    assert [e[0] for e in errors(slots, rules)] == ["P11"]
    f = tmp_path / "r.yaml"
    f.write_text(f"open_slots:\n  seminar_override_resources: [{R}]\n")
    assert errors(slots, load_rules(f)) == []


def test_standing_reservation_needs_end_date(rules):
    assert [e[0] for e in errors(ok_open() + [Slot(R, 0, time(8), time(12), "Lab A", "standing")], rules)] == ["P17"]
    assert errors(ok_open() + [Slot(R, 0, time(8), time(12), "Lab A", "standing", valid_to=date(2027, 5, 1))],
                  rules) == []


def test_csv_round_trip_and_errors(tmp_path):
    s = Schedule(ok_open() + [Slot(R, 0, time(8), time(12), "Lab A", valid_to=date(2027, 5, 1), consensus=True,
                                   note="x, y")])
    again = read_schedule(schedule_csv(s).encode())
    assert schedule_csv(again) == schedule_csv(s)
    with pytest.raises(ScheduleError, match="lacks column"):
        read_schedule(b"resource,day\nX,Mon\n")
    with pytest.raises(ScheduleError, match="row 2"):
        read_schedule(b"resource,day,start,end,holder\nX,Someday,08:00,12:00,Lab A\n")
    assert read_schedule(b"resource,day,start,end,holder\nX,tuesday,08:00,12:00,open\n").slots[0].kind == "open"


def test_review_cadence(rules):
    today = date(2026, 12, 9)
    assert [f.severity for f in review_findings(R, [], today, rules)] == ["warning"]
    recent = review_findings(R, [date(2026, 1, 10), date(2026, 5, 10), date(2026, 9, 10)], today, rules)
    assert [f.severity for f in recent] == ["info"]
    late = review_findings(R, [date(2025, 6, 1), date(2026, 3, 1)], today, rules)
    assert sorted(f.severity for f in late) == ["info", "warning", "warning"]
