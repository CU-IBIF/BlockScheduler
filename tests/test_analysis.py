"""Data loading, instrument threshold (P4) and power users (P1)."""
from datetime import timedelta

import pytest

from blocksched.analysis import analyse
from blocksched.data import DataError, load_reservations
from synth import MONDAY, Booking, at, make_db, semester, weekly

CONF = "Confocal Microscope"
END = MONDAY + timedelta(weeks=12, days=-1)


def run(tmp_path, bookings, rules, weeks=12):
    db = make_db(tmp_path / "t.duckdb", bookings)
    return analyse(load_reservations(db), MONDAY, MONDAY + timedelta(weeks=weeks, days=-1), rules)


# --- data (REQ-DAT) ---

def test_missing_or_wrong_database(tmp_path):
    with pytest.raises(DataError, match="no database"):
        load_reservations(tmp_path / "none.duckdb")
    import duckdb
    duckdb.connect(str(tmp_path / "x.duckdb")).close()
    with pytest.raises(DataError, match="not a usable"):
        load_reservations(tmp_path / "x.duckdb")


def test_cross_month_copies_count_once(tmp_path):
    db = make_db(tmp_path / "t.duckdb", [Booking(CONF, at(MONDAY, 8), at(MONDAY, 12), copies=2)])
    assert len(load_reservations(db)) == 1


def test_scope_and_demand_filters(tmp_path, rules):
    a = run(tmp_path, semester(), rules)
    resources = {r.resource for r in a.reservations}
    assert "ABR System" not in resources                         # THC AVT Electrophysiology: not an imaging core
    assert {CONF, "Widefield Microscope", "Lightsheet Microscope"} <= resources
    assert all(r.fund_org != "Maintenance" for r in a.reservations)   # staff time is not demand


def test_resources_not_in_access_are_left_out(tmp_path, rules):
    a = run(tmp_path, [Booking("Not In Access", at(MONDAY, 8), at(MONDAY, 12))], rules)
    assert a.reservations == []


def test_deleted_reservations_are_not_demand(tmp_path, rules):
    bookings = [b for w in range(4) for b in weekly(CONF, MONDAY + timedelta(weeks=w), 1, 0, 8, 9,
                                                         status="deleted")]
    bookings += weekly(CONF, MONDAY, 4, 1, 8, 9) + weekly(CONF, MONDAY, 4, 2, 8, 9)
    a = run(tmp_path, bookings, rules)
    assert a.instrument(CONF).weekly_prime[MONDAY] == 18


# --- instrument threshold (REQ-INS) ---

def demand(tmp_path, rules, hours_per_week: list[float]):
    bookings = []
    for w, h in enumerate(hours_per_week):
        d = MONDAY + timedelta(weeks=w)
        left, day = h, 0
        while left > 0:
            chunk = min(left, 9)
            bookings.append(Booking(CONF, at(d + timedelta(days=day), 8), at(d + timedelta(days=day), 8 + chunk),
                                    pi=f"Lab {day}"))
            left -= chunk
            day += 1
    return run(tmp_path, bookings, rules, weeks=len(hours_per_week)).instrument(CONF)


def test_threshold_needs_more_than_20_prime_hours(tmp_path, rules):
    assert not demand(tmp_path, rules, [20, 20, 20, 20]).qualifies
    assert demand(tmp_path, rules, [20.5, 21, 30, 25]).qualifies


def test_threshold_needs_4_consecutive_weeks(tmp_path, rules):
    i = demand(tmp_path, rules, [25, 25, 25, 10, 25, 25, 25])
    assert not i.qualifies and i.longest_run == 3 and len(i.over_weeks) == 6
    assert i.status == "Above threshold in some weeks"


def test_threshold_current_vs_earlier(tmp_path, rules):
    i = demand(tmp_path, rules, [25, 25, 25, 25, 5])
    assert i.qualifies and not i.current and i.status == "Met threshold earlier in the period"
    j = demand(tmp_path, rules, [5, 25, 25, 25, 25])
    assert j.current and j.status == "Meets threshold now"


def test_threshold_counts_prime_hours_only(tmp_path, rules):
    bookings = [b for w in range(4) for b in
                [Booking(CONF, at(MONDAY + timedelta(weeks=w, days=d), 6), at(MONDAY + timedelta(weeks=w, days=d), 20))
                 for d in (0, 5)]]                    # 14 h Mon (9 prime) + 14 h Sat (0 prime)
    a = run(tmp_path, bookings, rules, weeks=4)
    assert a.instrument(CONF).weekly_prime[MONDAY] == 9 and not a.instrument(CONF).qualifies


def test_semester_demo_instruments(tmp_path, rules):
    a = run(tmp_path, semester(), rules)
    conf = a.instrument(CONF)
    assert conf.current and conf.mean_prime == 24 and list(conf.groups)[:2] == ["Lab A", "Lab B"]
    assert not a.instrument("Widefield Microscope").qualifies


# --- power users (REQ-PWR) ---

def pu(a, kind, name):
    return next(p for p in a.power_users if p.kind == kind and p.name == name)


def test_power_user_single_resource_boundary(tmp_path, rules):
    a = run(tmp_path, weekly(CONF, MONDAY, 6, 0, 8, 8) + weekly(CONF, MONDAY, 6, 1, 8, 8), rules, weeks=6)
    assert not pu(a, "group", "Lab A").eligible                  # exactly 16 h: not more than 16
    a = run(tmp_path, weekly(CONF, MONDAY, 6, 0, 8, 8) + weekly(CONF, MONDAY, 6, 1, 8, 8.5), rules, weeks=6)
    p = pu(a, "group", "Lab A")
    assert p.eligible and p.qualifying_weeks[MONDAY] == f"single: {CONF}"


def test_power_user_combined_resources(tmp_path, rules):
    bookings = (weekly(CONF, MONDAY, 6, 0, 8, 9) + weekly("Widefield Microscope", MONDAY, 6, 1, 8, 9)
                + weekly("Lightsheet Microscope", MONDAY, 6, 2, 8, 6.5))       # 9 + 9 + 6.5 = 24.5
    p = pu(run(tmp_path, bookings, rules, weeks=6), "group", "Lab A")
    assert p.eligible and p.qualifying_weeks[MONDAY] == "combined"
    bookings[-1:] = []
    bookings = [b for b in bookings if b.resource != "Lightsheet Microscope"] + \
        weekly("Lightsheet Microscope", MONDAY, 6, 2, 8, 6)                   # exactly 24
    assert not pu(run(tmp_path, bookings, rules, weeks=6), "group", "Lab A").eligible


def test_out_of_scope_hours_do_not_count(tmp_path, rules):
    bookings = weekly(CONF, MONDAY, 6, 0, 8, 9) + weekly("ABR System", MONDAY, 6, 1, 0, 20)
    assert not pu(run(tmp_path, bookings, rules, weeks=6), "group", "Lab A").eligible


def test_power_user_needs_more_than_a_month(tmp_path, rules):
    four = weekly(CONF, MONDAY, 4, 0, 8, 9) + weekly(CONF, MONDAY, 4, 1, 8, 9)
    p = pu(run(tmp_path, four, rules, weeks=6), "group", "Lab A")
    assert not p.eligible and len(p.qualifying_weeks) == 4 and p.status == "Some qualifying weeks"
    five = weekly(CONF, MONDAY, 5, 0, 8, 9) + weekly(CONF, MONDAY, 5, 1, 8, 9)
    p = pu(run(tmp_path, five, rules, weeks=6), "group", "Lab A")
    assert p.eligible and p.term == "short-term" and p.current      # ended 1 week before the end: still current


def test_long_term_power_user(tmp_path, rules):
    weeks = 14
    bookings = weekly(CONF, MONDAY, weeks, 0, 8, 9) + weekly(CONF, MONDAY, weeks, 1, 8, 9)
    p = pu(run(tmp_path, bookings, rules, weeks=weeks), "group", "Lab A")
    assert p.term == "long-term" and p.status == "Power user now (long-term)"


def test_user_and_group_power_users(tmp_path, rules):
    # Two users of Lab A, 10 h each: the group qualifies, neither user does. A co-owner is credited in full.
    bookings = (weekly(CONF, MONDAY, 6, 0, 8, 9, user="U1") + weekly(CONF, MONDAY, 6, 1, 8, 9, user="U2")
                + weekly(CONF, MONDAY, 6, 2, 8, 9, user="U3", co_owners=["U1"]))
    a = run(tmp_path, bookings, rules, weeks=6)
    assert pu(a, "group", "Lab A").eligible
    assert pu(a, "user", "U1").eligible and pu(a, "user", "U1").groups == ["Lab A"]     # 18 h with the co-owned
    assert not pu(a, "user", "U2").eligible
    assert a.power_groups() == {"Lab A"}


def test_reservation_without_pi_is_its_own_group(tmp_path, rules):
    a = run(tmp_path, [Booking(CONF, at(MONDAY, 8), at(MONDAY, 9), pi=None, fund_org="999999-999999-999")], rules)
    assert a.reservations[0].group == "(no PI: fund-org 999999-999999-999)"
