"""Rules file and time arithmetic: prime hours, weeks, runs (REQ-DAT-04, REQ-CFG-01..03)."""
from datetime import date, datetime, time

import pytest

from blocksched.rules import RulesError, load_rules
from blocksched.timeutil import (complete_weeks, consecutive_runs, hours_by_week, prime_hours_by_week,
                                 prime_hours_of_slot)


def test_defaults_match_policy(rules):
    assert rules.prime_hours_per_week == 45
    assert rules["instrument_threshold"] == {"prime_hours_per_week": 20, "consecutive_weeks": 4}
    assert rules["power_user"]["single_resource_hours_per_week"] == 16
    assert rules["power_user"]["combined_hours_per_week"] == 24
    assert rules["planner"]["max_block_prime_hours"] == 4
    assert rules["open_slots"]["min_prime_hours"] == 8 and rules["open_slots"]["count"] == 2
    assert rules["open_slots"]["advance_days_all"] == 14 and rules["open_slots"]["advance_hours_power_users"] == 48
    assert rules["compliance"]["reserve_ahead_hours"] == 48
    assert rules["compliance"]["underuse_weeks"] == 4 and rules["compliance"]["underuse_weeks_power_user_high_demand"] == 3
    assert rules["review"]["min_reviews_per_year"] == 3


def test_override_file_merges_with_defaults(tmp_path):
    f = tmp_path / "r.yaml"
    f.write_text("instrument_threshold:\n  prime_hours_per_week: 15\nprime_hours:\n  holidays: [2026-11-26]\n")
    r = load_rules(f)
    assert r["instrument_threshold"] == {"prime_hours_per_week": 15, "consecutive_weeks": 4}
    assert r.holidays == {date(2026, 11, 26)}
    assert r["power_user"]["combined_hours_per_week"] == 24


@pytest.mark.parametrize("text", ["prime_hours:\n  start: '18:00'\n", "prime_hours:\n  days: [Funday]\n",
                                  "power_user:\n  hours_basis: some\n", "open_slots:\n  count: 0\n"])
def test_bad_rules_are_refused(tmp_path, text):
    f = tmp_path / "r.yaml"
    f.write_text(text)
    with pytest.raises(RulesError):
        load_rules(f)


def test_prime_hours_clip_to_weekdays_8_to_5(rules):
    # Fri 2026-09-11 06:00 to Mon 2026-09-14 10:00: Fri 8-17 (9 h) in one week, Mon 8-10 (2 h) in the next.
    split = prime_hours_by_week(datetime(2026, 9, 11, 6), datetime(2026, 9, 14, 10), rules)
    assert split == {date(2026, 9, 7): 9.0, date(2026, 9, 14): 2.0}
    assert hours_by_week(datetime(2026, 9, 11, 6), datetime(2026, 9, 14, 10)) == {date(2026, 9, 7): 66.0,
                                                                                  date(2026, 9, 14): 10.0}


def test_holidays_have_no_prime_hours(tmp_path):
    f = tmp_path / "r.yaml"
    f.write_text("prime_hours:\n  holidays: [2026-11-26]\n")
    r = load_rules(f)
    assert prime_hours_by_week(datetime(2026, 11, 26, 8), datetime(2026, 11, 26, 17), r) == {}


def test_slot_prime_hours(rules):
    assert prime_hours_of_slot(0, time(6), time(12), rules) == 4      # starts before prime hours
    assert prime_hours_of_slot(0, time(15), time(21), rules) == 2
    assert prime_hours_of_slot(5, time(8), time(17), rules) == 0      # Saturday


def test_complete_weeks_and_runs():
    weeks = complete_weeks(date(2026, 9, 2), date(2026, 9, 27))      # Wed to Sun
    assert weeks == [date(2026, 9, 7), date(2026, 9, 14), date(2026, 9, 21)]
    runs = consecutive_runs([date(2026, 9, 7), date(2026, 9, 14), date(2026, 9, 28)])
    assert [len(r) for r in runs] == [2, 1]
