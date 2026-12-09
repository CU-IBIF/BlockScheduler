"""Which instruments meet the block-schedule threshold (P4), and which users and groups are power users (P1)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from .data import Reservation, demand_reservations
from .rules import Rules
from .timeutil import complete_weeks, consecutive_runs, hours_by_week, prime_hours_by_week, week_label


@dataclass
class Run:
    weeks: list[date]

    @property
    def start(self) -> date:
        return self.weeks[0]

    @property
    def end(self) -> date:                       # the Sunday that ends the run
        return self.weeks[-1] + timedelta(days=6)

    @property
    def length(self) -> int:
        return len(self.weeks)

    def label(self) -> str:
        return f"{week_label(self.weeks[0])} to {week_label(self.weeks[-1])} ({self.length} wk)"


@dataclass
class InstrumentResult:
    resource: str
    core: str | None
    weekly_prime: dict[date, float]              # every analysed week (0 if no demand)
    over_weeks: list[date]                       # weeks above the threshold
    runs: list[Run]                              # runs of consecutive weeks above it
    qualifying_runs: list[Run]                   # runs at least `consecutive_weeks` long
    current: bool                                # a qualifying run reaches the last analysed week
    groups: dict[str, float] = field(default_factory=dict)   # prime hours by group over the period

    @property
    def qualifies(self) -> bool:
        return bool(self.qualifying_runs)

    @property
    def longest_run(self) -> int:
        return max((r.length for r in self.runs), default=0)

    @property
    def mean_prime(self) -> float:
        return sum(self.weekly_prime.values()) / len(self.weekly_prime) if self.weekly_prime else 0.0

    @property
    def max_prime(self) -> float:
        return max(self.weekly_prime.values(), default=0.0)

    @property
    def status(self) -> str:
        if self.current:
            return "Meets threshold now"
        if self.qualifies:
            return "Met threshold earlier in the period"
        if self.over_weeks:
            return "Above threshold in some weeks"
        return "Below threshold"


@dataclass
class PowerUserResult:
    kind: str                                    # "group" (PI / lab) or "user"
    name: str
    groups: list[str]                            # for a user: the groups their hours were booked under
    weekly_total: dict[date, float]
    weekly_by_resource: dict[date, dict[str, float]]
    qualifying_weeks: dict[date, str]            # week -> why ("single: <resource>" / "combined")
    runs: list[Run]                              # runs of consecutive qualifying weeks, at least the minimum
    current: bool
    long_term_weeks: int

    @property
    def eligible(self) -> bool:
        return bool(self.runs)

    @property
    def term(self) -> str:
        if not self.runs:
            return ""
        return "long-term" if max(r.length for r in self.runs) >= self.long_term_weeks else "short-term"

    @property
    def status(self) -> str:
        if not self.runs:
            return "Not a power user" if not self.qualifying_weeks else "Some qualifying weeks"
        return f"Power user now ({self.term})" if self.current else f"Was a power user ({self.term})"

    def resources(self) -> list[tuple[str, float]]:
        totals: dict[str, float] = defaultdict(float)
        for by_res in self.weekly_by_resource.values():
            for res, h in by_res.items():
                totals[res] += h
        return sorted(totals.items(), key=lambda kv: -kv[1])


@dataclass
class Analysis:
    start: date
    end: date
    weeks: list[date]
    rules: Rules
    instruments: list[InstrumentResult]
    power_users: list[PowerUserResult]
    reservations: list[Reservation]              # the demand reservations analysed

    def instrument(self, resource: str) -> InstrumentResult | None:
        return next((i for i in self.instruments if i.resource == resource), None)

    def power_groups(self, current_only: bool = False) -> set[str]:
        return {p.name for p in self.power_users if p.kind == "group" and p.eligible and (p.current or not current_only)}


def analyse(reservations: list[Reservation], start: date, end: date, rules: Rules) -> Analysis:
    """Analyse the complete weeks in [start, end]."""
    weeks = complete_weeks(start, end)
    week_set = set(weeks)
    demand = [r for r in demand_reservations(reservations, rules) if r.end > r.begin]
    return Analysis(start, end, weeks, rules, instruments(demand, weeks, week_set, rules),
                    power_users(demand, weeks, week_set, rules), demand)


def instruments(demand: list[Reservation], weeks: list[date], week_set: set[date], rules: Rules) -> list[InstrumentResult]:
    threshold = rules["instrument_threshold"]["prime_hours_per_week"]
    needed = rules["instrument_threshold"]["consecutive_weeks"]
    weekly: dict[str, dict[date, float]] = defaultdict(lambda: dict.fromkeys(weeks, 0.0))
    groups: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    cores: dict[str, str | None] = {}
    for r in demand:
        cores.setdefault(r.resource, r.core)
        for w, h in prime_hours_by_week(r.begin, r.end, rules).items():
            if w in week_set:
                weekly[r.resource][w] += h
                groups[r.resource][r.group] += h
    out = []
    for resource, by_week in weekly.items():
        over = [w for w in weeks if by_week[w] > threshold + 1e-9]
        runs = [Run(run) for run in consecutive_runs(over)]
        qualifying = [r for r in runs if r.length >= needed]
        current = bool(qualifying and weeks and qualifying[-1].weeks[-1] == weeks[-1])
        out.append(InstrumentResult(resource, cores[resource], by_week, over, runs, qualifying, current,
                                    dict(sorted(groups[resource].items(), key=lambda kv: -kv[1]))))
    return sorted(out, key=lambda i: (not i.current, not i.qualifies, -i.mean_prime, i.resource))


def power_users(demand: list[Reservation], weeks: list[date], week_set: set[date], rules: Rules) -> list[PowerUserResult]:
    pu = rules["power_user"]
    prime_basis = pu["hours_basis"] == "prime"
    # (kind, name) -> week -> resource -> hours
    usage: dict[tuple[str, str], dict[date, dict[str, float]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    user_groups: dict[str, set[str]] = defaultdict(set)
    for r in demand:
        split = prime_hours_by_week(r.begin, r.end, rules) if prime_basis else hours_by_week(r.begin, r.end)
        split = {w: h for w, h in split.items() if w in week_set}
        if not split:
            continue
        entities = [("group", r.group)] + [("user", u) for u in dict.fromkeys(r.people)]
        for u in r.people:
            user_groups[u].add(r.group)
        for entity in entities:
            for w, h in split.items():
                usage[entity][w][r.resource] += h
    out = []
    last_ok = weeks[-1] - timedelta(weeks=pu["current_within_weeks"] - 1) if weeks else None
    for (kind, name), by_week in usage.items():
        qualifying: dict[date, str] = {}
        for w in weeks:
            by_res = by_week.get(w, {})
            single = [res for res, h in by_res.items() if h > pu["single_resource_hours_per_week"] + 1e-9]
            if single:
                qualifying[w] = "single: " + ", ".join(sorted(single))
            elif sum(by_res.values()) > pu["combined_hours_per_week"] + 1e-9:
                qualifying[w] = "combined"
        runs = [Run(run) for run in consecutive_runs(list(qualifying)) if len(run) >= pu["min_consecutive_weeks"]]
        current = bool(runs and last_ok and runs[-1].weeks[-1] >= last_ok)
        out.append(PowerUserResult(
            kind, name, sorted(user_groups[name]) if kind == "user" else [name],
            {w: sum(by_week.get(w, {}).values()) for w in weeks},
            {w: dict(by_week[w]) for w in weeks if w in by_week},
            qualifying, runs, current, pu["long_term_min_weeks"]))
    return sorted(out, key=lambda p: (not p.current, not p.eligible, p.kind, -sum(p.weekly_total.values()), p.name))
