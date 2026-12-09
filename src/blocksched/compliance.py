"""How a block schedule is used: the 48-Hour Rule (P8), late cancellations (P9), open-slot booking limits (P12),
maintenance suspensions (P14) and under-use (P15), from the reservations in the reporting database."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .data import Reservation, in_scope, keyword_match
from .rules import Rules
from .schedule import Schedule, Slot
from .timeutil import complete_weeks, consecutive_runs, is_prime_day, overlap_hours, week_label


@dataclass
class Occurrence:
    """One week's instance of a dedicated block."""
    slot: Slot
    week: date
    start: datetime
    end: datetime
    status: str                   # reserved / released (late or not reserved) / suspended / holiday
    held_hours: float
    used_hours: float             # booked by the holder's group
    other_hours: float            # booked by other groups (e.g. after the slot was released)
    reserved_ahead: bool
    first_created: datetime | None
    late_cancellations: list[Reservation] = field(default_factory=list)

    @property
    def utilization(self) -> float:
        return self.used_hours / self.held_hours if self.held_hours else 0.0

    @property
    def chargeable_cancellation(self) -> bool:
        """A late cancellation and nobody else used the time (P9: it's for the group to find a substitute)."""
        return bool(self.late_cancellations) and self.other_hours < 1e-9


@dataclass
class OpenViolation:
    reservation: Reservation
    slot: Slot
    rule: str
    message: str


@dataclass
class Flag:
    rule: str
    resource: str
    group: str
    message: str


@dataclass
class Compliance:
    weeks: list[date]
    occurrences: list[Occurrence]
    open_use: dict[tuple[str, date], tuple[float, float]]     # (resource, week) -> (open prime hours, used)
    open_violations: list[OpenViolation]
    flags: list[Flag]

    def group_weeks(self) -> dict[tuple[str, str, date], tuple[float, float]]:
        """(resource, group, week) -> (held hours, used hours), suspended and holiday weeks left out."""
        out: dict[tuple[str, str, date], list[float]] = defaultdict(lambda: [0.0, 0.0])
        for o in self.occurrences:
            if o.status in ("suspended", "holiday"):
                continue
            row = out[(o.slot.resource, o.slot.holder, o.week)]
            row[0] += o.held_hours
            row[1] += o.used_hours
        return {k: (v[0], v[1]) for k, v in out.items()}


def _when(week: date, slot: Slot) -> tuple[datetime, datetime]:
    d = week + timedelta(days=slot.day)
    return datetime.combine(d, slot.start), datetime.combine(d, slot.end)


def monitor(reservations: list[Reservation], schedule: Schedule, start: date, end: date, rules: Rules,
            power_groups: set[str] | None = None) -> Compliance:
    c = rules["compliance"]
    o_rules = rules["open_slots"]
    power = {g.casefold() for g in power_groups or set()}
    weeks = complete_weeks(start, end)
    by_resource: dict[str, list[Reservation]] = defaultdict(list)
    for r in reservations:
        if in_scope(r, rules) or r.resource in schedule.resources():
            by_resource[r.resource].append(r)
    ahead = timedelta(hours=c["reserve_ahead_hours"])
    late = timedelta(hours=c["late_cancel_hours"])
    occurrences: list[Occurrence] = []
    open_use: dict[tuple[str, date], list[float]] = defaultdict(lambda: [0.0, 0.0])
    violations: list[OpenViolation] = []
    for slot in schedule.slots:
        res = by_resource.get(slot.resource, [])
        for week in weeks:
            s0, s1 = _when(week, slot)
            if not slot.active_on(s0.date()) or s1 <= s0:
                continue
            overlapping = [r for r in res if r.begin < s1 and s0 < r.end]
            created = [r for r in overlapping if r.status == "created"]
            if slot.kind == "open":
                if not is_prime_day(s0.date(), rules):
                    continue
                cell = open_use[(slot.resource, week)]
                cell[0] += slot.prime_hours(rules)
                cell[1] += min(sum(overlap_hours(r.begin, r.end, s0, s1) for r in created), slot.hours)
                for r in created:
                    if r.created is None:
                        continue
                    if r.created < r.begin - timedelta(days=o_rules["advance_days_all"]):
                        violations.append(OpenViolation(r, slot, "P12", f"open slot reserved {(r.begin - r.created).days} "
                                                        f"days ahead (limit {o_rules['advance_days_all']} days)"))
                    elif r.group.casefold() in power and r.created < r.begin - timedelta(hours=o_rules["advance_hours_power_users"]):
                        violations.append(OpenViolation(r, slot, "P12", "open slot reserved by a power-user group "
                                                        f"{(r.begin - r.created).total_seconds() / 3600:.0f} hours ahead "
                                                        f"(limit {o_rules['advance_hours_power_users']} hours)"))
                continue
            mine = [r for r in created if r.group.casefold() == slot.holder.casefold()]
            used = min(sum(overlap_hours(r.begin, r.end, s0, s1) for r in mine), slot.hours)
            other = min(sum(overlap_hours(r.begin, r.end, s0, s1) for r in created if r not in mine), slot.hours)
            firsts = [r.created for r in mine if r.created]
            reserved_ahead = any(t <= s0 - ahead for t in firsts)
            cancels = [r for r in overlapping if r.status == "deleted" and r.group.casefold() == slot.holder.casefold()
                       and r.modified is not None and s0 - late < r.modified <= s1]
            if not is_prime_day(s0.date(), rules) and slot.day in rules.prime_days:
                status = "holiday"
            elif any(keyword_match(r.fund_org, c["suspend_fund_org_keywords"]) for r in created):
                status = "suspended"
            elif reserved_ahead:
                status = "reserved"
            else:
                status = "released (reserved late)" if mine else "released (not reserved)"
            occurrences.append(Occurrence(slot, week, s0, s1, status, slot.hours, used, other, reserved_ahead,
                                          min(firsts) if firsts else None, cancels if status != "suspended" else []))
    result = Compliance(weeks, occurrences, {k: (v[0], v[1]) for k, v in open_use.items()}, violations, [])
    result.flags = _flags(result, rules, power)
    return result


def _flags(result: Compliance, rules: Rules, power: set[str]) -> list[Flag]:
    c = rules["compliance"]
    flags: list[Flag] = []
    # P15: under-use.
    series: dict[tuple[str, str], dict[date, float]] = defaultdict(dict)
    for (resource, group, week), (held, used) in result.group_weeks().items():
        series[(resource, group)][week] = used / held if held else 1.0
    for (resource, group), by_week in sorted(series.items()):
        low = [w for w, u in by_week.items() if u < c["underuse_utilization"]]
        for run in consecutive_runs(low):
            if len(run) >= c["underuse_weeks"]:
                flags.append(Flag("P15", resource, group, f"used less than {c['underuse_utilization']:.0%} of its block "
                                  f"time for {len(run)} consecutive weeks ({week_label(run[0])} to {week_label(run[-1])}): "
                                  "its block time may be reduced"))
            elif group.casefold() in power and len(run) >= c["underuse_weeks_power_user_high_demand"]:
                busy = [w for w in run if _open_utilization(result, resource, w) >= c["high_demand_open_utilization"]]
                if len(busy) == len(run):
                    flags.append(Flag("P15", resource, group, f"power user under-used its block time for {len(run)} "
                                      f"weeks ({week_label(run[0])} to {week_label(run[-1])}) while open time was at least "
                                      f"{c['high_demand_open_utilization']:.0%} booked: its block time may be reduced"))
    # P9: regular late cancellations.
    window = timedelta(weeks=c["regular_late_cancel_weeks"])
    chargeable: dict[tuple[str, str], list[Occurrence]] = defaultdict(list)
    for o in result.occurrences:
        if o.chargeable_cancellation:
            chargeable[(o.slot.resource, o.slot.holder)].append(o)
    for (resource, group), occ in sorted(chargeable.items()):
        occ.sort(key=lambda o: o.start)
        worst = max(sum(1 for b in occ if a.start <= b.start < a.start + window) for a in occ)
        if worst >= c["regular_late_cancel_count"]:
            flags.append(Flag("P9", resource, group, f"{worst} late cancellations of its block within "
                              f"{c['regular_late_cancel_weeks']} weeks, not taken up by another user: the slots may be "
                              "charged and an administrative fee applied"))
    return flags


def _open_utilization(result: Compliance, resource: str, week: date) -> float:
    hours, used = result.open_use.get((resource, week), (0.0, 0.0))
    return used / hours if hours else 0.0
