"""Use of a block schedule (P8, P9, P12, P14, P15)."""
from datetime import time, timedelta

from blocksched.compliance import monitor
from blocksched.data import load_reservations
from blocksched.schedule import OPEN, Schedule, Slot
from synth import MONDAY, Booking, at, make_db, weekly

CONF = "Confocal Microscope"
SCHEDULE = Schedule([Slot(CONF, 0, time(8), time(12), "Lab A"),
                     Slot(CONF, 1, time(13), time(17), OPEN, "open"), Slot(CONF, 3, time(8), time(12), OPEN, "open")])


def check(tmp_path, bookings, rules, weeks=1, power=None, schedule=SCHEDULE):
    db = make_db(tmp_path / "t.duckdb", bookings)
    return monitor(load_reservations(db), schedule, MONDAY, MONDAY + timedelta(weeks=weeks, days=-1), rules, power)


def occ(c):
    return [o for o in c.occurrences if o.slot.kind == "block"]


def test_48_hour_rule(tmp_path, rules):
    start = at(MONDAY, 8)
    [o] = occ(check(tmp_path, [Booking(CONF, start, at(MONDAY, 12), created=start - timedelta(hours=48))], rules))
    assert o.status == "reserved" and o.utilization == 1
    [o] = occ(check(tmp_path, [Booking(CONF, start, at(MONDAY, 10), created=start - timedelta(hours=47))], rules))
    assert o.status == "released (reserved late)" and o.utilization == 0.5
    [o] = occ(check(tmp_path, [Booking(CONF, start, at(MONDAY, 12), pi="Lab B", created=start - timedelta(hours=5))],
                    rules))
    assert o.status == "released (not reserved)" and o.used_hours == 0 and o.other_hours == 4


def test_late_cancellation(tmp_path, rules):
    start = at(MONDAY, 8)
    late = Booking(CONF, start, at(MONDAY, 12), status="deleted", created=start - timedelta(days=5),
                   modified=start - timedelta(hours=20))
    [o] = occ(check(tmp_path, [late], rules))
    assert len(o.late_cancellations) == 1 and o.chargeable_cancellation
    taken = Booking(CONF, at(MONDAY, 9), at(MONDAY, 12), pi="Lab B", created=start - timedelta(hours=10))
    [o] = occ(check(tmp_path, [late, taken], rules))
    assert o.late_cancellations and not o.chargeable_cancellation          # another user used the slot
    early = Booking(CONF, start, at(MONDAY, 12), status="deleted", created=start - timedelta(days=5),
                    modified=start - timedelta(hours=49))
    [o] = occ(check(tmp_path, [early], rules))
    assert not o.late_cancellations


def test_regular_late_cancellations_are_flagged(tmp_path, rules):
    bookings = []
    for w in (0, 3):
        d = MONDAY + timedelta(weeks=w)
        bookings.append(Booking(CONF, at(d, 8), at(d, 12), status="deleted", created=at(d, 8) - timedelta(days=5),
                                modified=at(d, 8) - timedelta(hours=2)))
    c = check(tmp_path, bookings, rules, weeks=6)
    assert [f.rule for f in c.flags if f.group == "Lab A"].count("P9") == 1


def test_maintenance_suspends_the_block(tmp_path, rules):
    bookings = [Booking(CONF, at(MONDAY, 8), at(MONDAY, 12), pi=None, fund_org="Maintenance")]
    [o] = occ(check(tmp_path, bookings, rules))
    assert o.status == "suspended"


def test_holiday_week(tmp_path):
    from blocksched.rules import load_rules
    f = tmp_path / "r.yaml"
    f.write_text(f"prime_hours:\n  holidays: [{MONDAY}]\n")
    [o] = occ(check(tmp_path, [], load_rules(f)))
    assert o.status == "holiday"


def test_underuse_four_weeks(tmp_path, rules):
    used = weekly(CONF, MONDAY, 6, 0, 8, 4)
    used[1:5] = weekly(CONF, MONDAY + timedelta(weeks=1), 4, 0, 8, 1)        # 25% in weeks 2-5
    c = check(tmp_path, used, rules, weeks=6)
    assert [f.rule for f in c.flags] == ["P15"]
    used[4] = weekly(CONF, MONDAY + timedelta(weeks=4), 1, 0, 8, 4)[0]       # only 3 weeks low
    assert check(tmp_path, used, rules, weeks=6).flags == []


def test_power_user_underuse_three_weeks_when_others_busy(tmp_path, rules):
    used = weekly(CONF, MONDAY, 5, 0, 8, 4)
    used[1:4] = weekly(CONF, MONDAY + timedelta(weeks=1), 3, 0, 8, 1)        # 3 low weeks
    busy = weekly(CONF, MONDAY, 5, 1, 13, 4, pi="Lab B", created=None) + weekly(CONF, MONDAY, 5, 3, 8, 3, pi="Lab C")
    assert check(tmp_path, used + busy, rules, weeks=5).flags == []        # not a power user
    c = check(tmp_path, used + busy, rules, weeks=5, power={"Lab A"})
    assert [f.rule for f in c.flags] == ["P15"] and "power user" in c.flags[0].message
    quiet = weekly(CONF, MONDAY, 5, 1, 13, 1, pi="Lab B")
    assert check(tmp_path, used + quiet, rules, weeks=5, power={"Lab A"}).flags == []


def test_open_slot_advance_limits(tmp_path, rules):
    tue = MONDAY + timedelta(days=1)
    b = [Booking(CONF, at(tue, 13), at(tue, 14), pi="Lab B", created=at(tue, 13) - timedelta(days=15)),
         Booking(CONF, at(tue, 14), at(tue, 15), pi="Lab A", created=at(tue, 14) - timedelta(hours=50)),
         Booking(CONF, at(tue, 15), at(tue, 16), pi="Lab C", created=at(tue, 15) - timedelta(days=10))]
    c = check(tmp_path, b, rules, power={"Lab A"})
    assert sorted(v.reservation.group for v in c.open_violations) == ["Lab A", "Lab B"]
    assert c.open_use[(CONF, MONDAY)] == (8, 3)


def test_valid_dates_limit_a_slot(tmp_path, rules):
    s = Schedule([Slot(CONF, 0, time(8), time(12), "Lab A", valid_from=MONDAY + timedelta(weeks=2))])
    c = check(tmp_path, [], rules, weeks=4, schedule=s)
    assert [o.week for o in c.occurrences] == [MONDAY + timedelta(weeks=2), MONDAY + timedelta(weeks=3)]
