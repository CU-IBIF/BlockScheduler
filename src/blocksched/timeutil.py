"""Weeks, prime hours and hour-of-week profiles."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta

from .rules import Rules


def week_start(d: date | datetime) -> date:
    """The Monday of d's ISO week."""
    d = d.date() if isinstance(d, datetime) else d
    return d - timedelta(days=d.weekday())


def complete_weeks(start: date, end: date) -> list[date]:
    """Mondays of the weeks that lie wholly within [start, end] (both inclusive)."""
    first = week_start(start)
    if first < start:
        first += timedelta(weeks=1)
    weeks = []
    while first + timedelta(days=6) <= end:
        weeks.append(first)
        first += timedelta(weeks=1)
    return weeks


def week_label(monday: date) -> str:
    year, week, _ = monday.isocalendar()
    return f"{year}-W{week:02d}"


def overlap_hours(a0: datetime, a1: datetime, b0: datetime, b1: datetime) -> float:
    return max((min(a1, b1) - max(a0, b0)).total_seconds(), 0.0) / 3600


def is_prime_day(d: date, rules: Rules) -> bool:
    return d.weekday() in rules.prime_days and d not in rules.holidays


def prime_window(d: date, rules: Rules) -> tuple[datetime, datetime]:
    return datetime.combine(d, rules.prime_start), datetime.combine(d, rules.prime_end)


def days_between(begin: datetime, end: datetime):
    d = begin.date()
    while datetime.combine(d, time()) < end:
        yield d
        d += timedelta(days=1)


def prime_hours_by_week(begin: datetime, end: datetime, rules: Rules) -> dict[date, float]:
    """Prime hours of [begin, end) in each week it touches."""
    out: dict[date, float] = defaultdict(float)
    for d in days_between(begin, end):
        if is_prime_day(d, rules):
            hours = overlap_hours(begin, end, *prime_window(d, rules))
            if hours:
                out[week_start(d)] += hours
    return dict(out)


def hours_by_week(begin: datetime, end: datetime) -> dict[date, float]:
    """All hours of [begin, end) in each week it touches (a booking over a weekend splits at Monday 00:00)."""
    out: dict[date, float] = defaultdict(float)
    for d in days_between(begin, end):
        hours = overlap_hours(begin, end, datetime.combine(d, time()), datetime.combine(d + timedelta(days=1), time()))
        if hours:
            out[week_start(d)] += hours
    return dict(out)


def hour_of_week_profile(begin: datetime, end: datetime, rules: Rules, weeks: set[date] | None = None,
                         prime_only: bool = True) -> dict[tuple[int, int], float]:
    """Hours of [begin, end) in each (weekday, hour) cell; only prime cells if prime_only; only `weeks` if given."""
    out: dict[tuple[int, int], float] = defaultdict(float)
    for d in days_between(begin, end):
        if weeks is not None and week_start(d) not in weeks:
            continue
        if prime_only and not is_prime_day(d, rules):
            continue
        for h in range(24):
            cell0 = datetime.combine(d, time(h))
            hours = overlap_hours(begin, end, cell0, cell0 + timedelta(hours=1))
            if hours and (not prime_only or rules.prime_start <= time(h) < rules.prime_end):
                out[(d.weekday(), h)] += hours
    return dict(out)


def prime_hours_of_slot(day: int, start: time, end: time, rules: Rules) -> float:
    """Prime hours in a weekly slot (weekday index, start, end) on an ordinary (non-holiday) week."""
    if day not in rules.prime_days:
        return 0.0
    ref = date(2024, 1, 1) + timedelta(days=day)     # 2024-01-01 is a Monday
    s, e = datetime.combine(ref, start), datetime.combine(ref, end)
    return overlap_hours(s, e, datetime.combine(ref, rules.prime_start), datetime.combine(ref, rules.prime_end))


def consecutive_runs(weeks: list[date]) -> list[list[date]]:
    """Group sorted Mondays into runs of consecutive weeks."""
    runs: list[list[date]] = []
    for w in sorted(weeks):
        if runs and w - runs[-1][-1] == timedelta(weeks=1):
            runs[-1].append(w)
        else:
            runs.append([w])
    return runs
