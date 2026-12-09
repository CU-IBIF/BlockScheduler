"""A starting block schedule for a resource, from its historical demand (P2, P6, P7, P10, P11).

The plan is a proposal for core staff to discuss with the groups (P5): it is written as a schedule CSV, which staff
can edit and check again with `blocksched validate`. Steps (docs/IMPLEMENTATION_PLAN.md section 5):

1. Basis: the last `planner.basis_weeks` complete weeks of the analysed period.
2. Primary users: groups whose average prime hours a week on the resource is at least
   `planner.min_group_weekly_prime_hours` (or at least `planner.min_block_hours` for a current power-user group).
3. Open time first: `open_slots.count` separate blocks of `open_slots.block_hours` prime hours, at the times other
   users booked most, outside the departmental seminar.
4. Each primary group's weekly target is its average, rounded; if the targets exceed the prime time left, all are
   scaled down in proportion.
5. Targets are split into blocks of at most `planner.max_block_prime_hours`, and each block is placed where the
   group booked most in the basis weeks, one block per group per day.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from .analysis import Analysis
from .rules import DAYS, Rules
from .schedule import OPEN, Finding, Schedule, Slot, validate_resource
from .timeutil import hour_of_week_profile, prime_hours_by_week


@dataclass
class GroupPlan:
    group: str
    avg_weekly_prime: float          # in the basis weeks
    power_user: bool
    target: float                    # hours a week asked for (rounded average)
    allocated: float = 0.0           # hours a week given
    note: str = ""


@dataclass
class Plan:
    resource: str
    basis_weeks: list[date]
    prime_capacity: float            # prime hours in an ordinary week
    demand_avg: float                # average prime hours a week booked (all users) in the basis weeks
    groups: list[GroupPlan]
    slots: list[Slot]
    notes: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)   # the plan's own rule check (should hold no errors)

    @property
    def open_hours(self) -> float:
        """Prime hours not held by a group: the open slots plus any prime time left unassigned."""
        return self.prime_capacity - sum(g.allocated for g in self.groups)

    def schedule(self) -> Schedule:
        return Schedule(list(self.slots))


def _cells(rules: Rules) -> list[time]:
    """Start times of the one-hour cells of a prime day."""
    start = datetime.combine(date(2024, 1, 1), rules.prime_start)
    return [(start + timedelta(hours=i)).time() for i in range(int(rules.prime_hours_per_day))]


def _block_sizes(target: int, max_block: int, min_block: int) -> list[int]:
    """Split `target` hours into as few blocks as possible, as even as possible (10 -> 4, 3, 3)."""
    if target <= 0:
        return []
    n = math.ceil(target / max_block)
    sizes = [target // n + (1 if i < target % n else 0) for i in range(n)]
    return [s for s in sizes if s >= min_block] or [min_block]


def plan_resource(analysis: Analysis, resource: str) -> Plan:
    rules = analysis.rules
    p, o = rules["planner"], rules["open_slots"]
    basis = analysis.weeks[-p["basis_weeks"]:]
    basis_set = set(basis)
    days = sorted(rules.prime_days)
    cells = _cells(rules)
    capacity = rules.prime_hours_per_week

    weekly: dict[str, float] = defaultdict(float)
    profile: dict[str, dict[tuple[int, int], float]] = defaultdict(lambda: defaultdict(float))
    for r in analysis.reservations:
        if r.resource != resource:
            continue
        weekly[r.group] += sum(h for w, h in prime_hours_by_week(r.begin, r.end, rules).items() if w in basis_set)
        for cell, h in hour_of_week_profile(r.begin, r.end, rules, basis_set).items():
            profile[r.group][cell] += h
    n = max(len(basis), 1)
    power = analysis.power_groups(current_only=True)
    groups = []
    for g, total in sorted(weekly.items(), key=lambda kv: (-kv[1], kv[0])):
        avg = total / n
        is_power = g in power
        if avg >= p["min_group_weekly_prime_hours"] or (is_power and avg >= p["min_block_hours"]):
            step = p["round_to_hours"]
            target = max(round(avg / step) * step, p["min_block_hours"])
            groups.append(GroupPlan(g, avg, is_power, target))
    primary = {g.group for g in groups}
    plan = Plan(resource, basis, capacity, sum(weekly.values()) / n, groups, [])
    if not basis:
        plan.notes.append("No complete week in the period: nothing to base a plan on.")
        return plan

    free = {(d, c.hour): True for d in days for c in cells}
    # Others' demand: where the open slots help non-primary users most.
    others = defaultdict(float)
    for g, prof in profile.items():
        if g not in primary:
            for cell, h in prof.items():
                others[cell] += h
    plan.slots += _place_open(free, others, days, cells, rules, resource, plan)

    available = sum(free.values())
    wanted = sum(g.target for g in groups)
    if wanted > available:
        scale = available / wanted
        plan.notes.append(f"Oversubscribed: primary groups average {wanted:g} prime hours a week but {available:g} "
                          f"are left after open time; each target is scaled to {scale:.0%}.")
        for g in groups:
            g.target = max(math.floor(g.target * scale), 0)
            g.note = "scaled down (oversubscribed)"

    queue = []      # (round, group) so every group gets its first block before anyone gets a second
    for g in groups:
        for i, size in enumerate(_block_sizes(int(g.target), int(p["max_block_prime_hours"]), int(p["min_block_hours"]))):
            queue.append((i, -size, g, size))
    queue.sort(key=lambda q: (q[0], q[1], -q[2].target, q[2].group))
    used_days: dict[str, set[int]] = defaultdict(set)
    for _, _, g, size in queue:
        slot = _place_block(free, profile[g.group], days, cells, size, used_days[g.group], rules, p)
        if slot is None:
            g.note = (g.note + "; " if g.note else "") + f"a {size}-hour block could not be placed"
            continue
        day, start, length = slot
        used_days[g.group].add(day)
        g.allocated += length
        plan.slots.append(Slot(resource, day, cells[start], _end(cells, start, length), g.group, "block",
                               note=f"{'power user; ' if g.power_user else ''}avg {g.avg_weekly_prime:.1f} prime h/wk"))
    if not groups:
        plan.notes.append("No group uses this resource enough for a dedicated block; all prime time stays open.")
    plan.slots.sort(key=lambda s: (s.day, s.start))
    plan.findings = validate_resource(resource, plan.slots, rules)
    return plan


def _end(cells: list[time], start: int, length: int) -> time:
    return (datetime.combine(date(2024, 1, 1), cells[start]) + timedelta(hours=length)).time()


def _place_open(free, others, days, cells, rules: Rules, resource: str, plan: Plan) -> list[Slot]:
    o = rules["open_slots"]
    size = int(o["block_hours"])
    seminar = rules.seminar
    agreed = {r.casefold() for r in o.get("seminar_override_resources") or []}
    windows = []
    for d in days:
        for i in range(len(cells) - size + 1):
            start, end = cells[i], _end(cells, i, size)
            if seminar and resource.casefold() not in agreed and d == seminar[0] and start < seminar[2] and seminar[1] < end:
                continue
            windows.append((sum(others.get((d, c.hour), 0.0) for c in cells[i:i + size]), d, i))
    chosen: list[tuple[int, int]] = []
    count = int(o["count"])
    for _ in range(count):
        best = None
        for score, d, i in windows:
            if not all(free[(d, c.hour)] for c in cells[max(i - 1, 0):i + size + 1]):   # keep blocks separate
                continue
            same_day = any(cd == d for cd, _ in chosen)
            # Prefer other users' busiest times, then different days, then a different time of day.
            other_half = any((ci < len(cells) // 2) != (i < len(cells) // 2) for _, ci in chosen)
            key = (score, not same_day, other_half, -d, -i)
            if best is None or key > best[0]:
                best = (key, d, i)
        if best is None:
            plan.notes.append("Not enough room for the open slots outside the seminar time.")
            break
        _, d, i = best
        chosen.append((d, i))
        for c in cells[i:i + size]:
            free[(d, c.hour)] = False
    return [Slot(resource, d, cells[i], _end(cells, i, size), OPEN, "open", note="first come, first served")
            for d, i in chosen]


def _place_block(free, profile, days, cells, size, used_days, rules: Rules, p) -> tuple[int, int, int] | None:
    for length in range(size, int(p["min_block_hours"]) - 1, -1):
        best = None
        for d in days:
            if p["one_block_per_group_per_day"] and d in used_days:
                continue
            for i in range(len(cells) - length + 1):
                if not all(free[(d, c.hour)] for c in cells[i:i + length]):
                    continue
                key = (sum(profile.get((d, c.hour), 0.0) for c in cells[i:i + length]), -d, -i)
                if best is None or key > best[0]:
                    best = (key, d, i)
        if best:
            _, d, i = best
            for c in cells[i:i + length]:
                free[(d, c.hour)] = False
            return d, i, length
    return None


def plan_all(analysis: Analysis, resources: list[str] | None = None) -> list[Plan]:
    """Plans for the given resources, else for every resource that meets the threshold now."""
    names = resources or [i.resource for i in analysis.instruments if i.current]
    return [plan_resource(analysis, r) for r in names]


def grid(plan: Plan, rules: Rules) -> list[list[str]]:
    """The plan as a weekly grid: one row per prime hour, one column per prime day."""
    days = sorted(rules.prime_days)
    rows = [["Time"] + [DAYS[d] for d in days]]
    for c in _cells(rules):
        row = [f"{c:%H:%M}"]
        for d in days:
            holder = next((s.holder for s in plan.slots if s.day == d and s.start <= c < s.end), "")
            row.append(holder or "(unassigned: open)")
        rows.append(row)
    return rows
