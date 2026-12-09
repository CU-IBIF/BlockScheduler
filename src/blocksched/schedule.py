"""A block schedule (weekly slots per resource), its CSV file, and the rule checks any schedule must pass."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from pathlib import Path

from .rules import DAYS, Rules, RulesError, day_index, parse_time
from .timeutil import prime_hours_of_slot

COLUMNS = ["resource", "day", "start", "end", "holder", "kind", "valid_from", "valid_to", "consensus", "note"]
KINDS = ("block", "open", "standing")
OPEN = "OPEN"


class ScheduleError(ValueError):
    """A schedule file that can't be read, with a message for the user."""


@dataclass
class Slot:
    resource: str
    day: int                     # 0 = Monday
    start: time
    end: time
    holder: str                  # the group (PI name as in the reporting database), or OPEN
    kind: str = "block"          # block: dedicated weekly slot; open: first come, first served; standing: P17
    valid_from: date | None = None
    valid_to: date | None = None
    consensus: bool = False      # P7: everyone on the schedule and core staff agreed (full prime day)
    note: str = ""

    @property
    def hours(self) -> float:
        return (self.end.hour * 60 + self.end.minute - self.start.hour * 60 - self.start.minute) / 60

    def prime_hours(self, rules: Rules) -> float:
        return prime_hours_of_slot(self.day, self.start, self.end, rules)

    def label(self) -> str:
        return f"{DAYS[self.day]} {self.start:%H:%M}-{self.end:%H:%M}"

    def active_on(self, d: date) -> bool:
        return (self.valid_from is None or self.valid_from <= d) and (self.valid_to is None or d <= self.valid_to)

    def overlaps(self, other: "Slot") -> bool:
        same_time = self.day == other.day and self.start < other.end and other.start < self.end
        lo = max(self.valid_from or date.min, other.valid_from or date.min)
        hi = min(self.valid_to or date.max, other.valid_to or date.max)
        return same_time and lo <= hi


@dataclass
class Finding:
    severity: str                # error / warning / info
    rule: str                    # policy clause, e.g. P6
    resource: str
    message: str


@dataclass
class Schedule:
    slots: list[Slot] = field(default_factory=list)

    def resources(self) -> list[str]:
        return sorted({s.resource for s in self.slots})

    def for_resource(self, resource: str) -> list[Slot]:
        return sorted((s for s in self.slots if s.resource == resource), key=lambda s: (s.day, s.start))


def _date(text: str | None) -> date | None:
    text = (text or "").strip()
    return date.fromisoformat(text) if text else None


def read_schedule(source: Path | str | bytes) -> Schedule:
    """A schedule CSV (COLUMNS; extra columns ignored). `source` is a path or the file's bytes."""
    text = source.decode("utf-8-sig") if isinstance(source, bytes) else Path(source).read_text(encoding="utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    missing = {"resource", "day", "start", "end", "holder"} - {c.strip().lower() for c in reader.fieldnames or []}
    if missing:
        raise ScheduleError(f"the schedule lacks column(s): {', '.join(sorted(missing))}")
    slots = []
    for n, raw in enumerate(reader, start=2):
        row = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
        if not any(row.values()):
            continue
        try:
            kind = (row.get("kind") or ("open" if row["holder"].upper() == OPEN else "block")).lower()
            if kind not in KINDS:
                raise ScheduleError(f"kind must be one of {', '.join(KINDS)}")
            slots.append(Slot(row["resource"], day_index(row["day"]), parse_time(row["start"]), parse_time(row["end"]),
                              OPEN if kind == "open" else row["holder"], kind,
                              _date(row.get("valid_from")), _date(row.get("valid_to")),
                              row.get("consensus", "").lower() in ("yes", "y", "true", "1"), row.get("note", "")))
        except (RulesError, ScheduleError, ValueError) as exc:
            raise ScheduleError(f"schedule row {n}: {exc}") from exc
    return Schedule(slots)


def schedule_csv(schedule: Schedule) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for s in sorted(schedule.slots, key=lambda s: (s.resource, s.day, s.start)):
        writer.writerow([s.resource, DAYS[s.day], f"{s.start:%H:%M}", f"{s.end:%H:%M}", s.holder, s.kind,
                         s.valid_from or "", s.valid_to or "", "yes" if s.consensus else "", s.note])
    return out.getvalue()


def write_schedule(schedule: Schedule, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(schedule_csv(schedule), encoding="utf-8")
    return path


# --- rule checks ---------------------------------------------------------------------------------------------


def _merged_runs(slots: list[Slot]) -> list[list[Slot]]:
    """A holder's slots on one day joined where one ends as the next starts (two touching 4-hour blocks are one
    8-hour block for P6)."""
    runs: list[list[Slot]] = []
    for s in sorted(slots, key=lambda s: s.start):
        if runs and runs[-1][-1].end >= s.start:
            runs[-1].append(s)
        else:
            runs.append([s])
    return runs


def validate(schedule: Schedule, rules: Rules) -> list[Finding]:
    """Check every resource's slots against the block-schedule rules. An empty list = no problems."""
    findings: list[Finding] = []
    for resource in schedule.resources():
        findings += validate_resource(resource, schedule.for_resource(resource), rules)
    return findings


def validate_resource(resource: str, slots: list[Slot], rules: Rules) -> list[Finding]:
    f: list[Finding] = []
    add = lambda sev, rule, msg: f.append(Finding(sev, rule, resource, msg))
    max_block = rules["planner"]["max_block_prime_hours"]
    for s in slots:
        if s.end <= s.start:
            add("error", "format", f"{s.label()} ({s.holder}): the end must be after the start, on the same day")
        if s.kind != "open" and not s.holder.strip():
            add("error", "P2", f"{s.label()}: a block needs a holder (research group)")
        if s.kind == "standing" and s.valid_to is None:
            add("error", "P17", f"{s.label()} ({s.holder}): a standing reservation needs an end date (valid_to)")
        if s.valid_from and s.valid_to and s.valid_to < s.valid_from:
            add("error", "format", f"{s.label()} ({s.holder}): valid_to is before valid_from")
    for i, a in enumerate(slots):
        for b in slots[i + 1:]:
            if a.overlaps(b):
                add("error", "P2", f"{a.label()} ({a.holder}) overlaps {b.label()} ({b.holder})")
    held = [s for s in slots if s.kind != "open" and s.end > s.start]
    by_holder_day: dict[tuple[str, int], list[Slot]] = {}
    for s in held:
        by_holder_day.setdefault((s.holder, s.day), []).append(s)
    for (holder, day), day_slots in by_holder_day.items():
        for run in _merged_runs(day_slots):
            joined = Slot(resource, day, run[0].start, max(s.end for s in run), holder)
            prime = joined.prime_hours(rules)
            if prime > max_block + 1e-9:
                what = "block" if len(run) == 1 else f"{len(run)} touching blocks"
                agreed = all(s.consensus for s in run)       # P7: a longer arrangement everyone agreed to
                add("warning" if agreed else "error", "P6",
                    f"{joined.label()} ({holder}): {what} with {prime:g} prime hours; at most {max_block:g} consecutive "
                    "prime hours are allowed" + (" (allowed: agreement recorded)" if agreed else ""))
        prime_day = sum(s.prime_hours(rules) for s in day_slots)
        if day in rules.prime_days and prime_day >= rules.prime_hours_per_day - 1e-9:
            if all(s.consensus for s in day_slots):
                add("warning", "P7", f"{holder} holds the full prime day on {DAYS[day]}: allowed because the schedule "
                                     "records the agreement of all users on the schedule and core staff")
            else:
                add("error", "P7", f"{holder} holds the full prime day on {DAYS[day]}: needs the agreement of all "
                                   "users on the schedule and core staff (mark consensus = yes)")
    f += _check_open(resource, slots, rules)
    return f


def _check_open(resource: str, slots: list[Slot], rules: Rules) -> list[Finding]:
    f: list[Finding] = []
    add = lambda sev, rule, msg: f.append(Finding(sev, rule, resource, msg))
    o = rules["open_slots"]
    opens = [s for s in slots if s.kind == "open" and s.end > s.start]
    for s in opens:
        if s.prime_hours(rules) < s.hours - 1e-9:
            add("warning", "P10", f"open slot {s.label()} is partly outside prime hours; only its prime hours count")
    total = sum(s.prime_hours(rules) for s in opens)
    full = [s for s in opens if s.prime_hours(rules) >= o["block_hours"] - 1e-9]
    separate = [run for day in {s.day for s in full} for run in _merged_runs([s for s in full if s.day == day])]
    if total < o["min_prime_hours"] - 1e-9:
        add("error", "P10", f"only {total:g} prime hours are open to all users; at least {o['min_prime_hours']:g} "
                            "must be kept open")
    if len(separate) < o["count"]:
        add("error", "P11", f"open time must include {o['count']} separate {o['block_hours']:g}-hour blocks; "
                            f"found {len(separate)}")
    seminar = rules.seminar
    agreed = {r.casefold() for r in o.get("seminar_override_resources") or []}
    if seminar:
        day, s0, s1 = seminar
        for s in opens:
            if s.day == day and s.start < s1 and s0 < s.end:
                if resource.casefold() in agreed:
                    add("warning", "P11", f"open slot {s.label()} falls in the departmental seminar time; allowed "
                                          "because a majority of non-power users agreed")
                else:
                    add("error", "P11", f"open slot {s.label()} falls in the departmental seminar time "
                                        f"({DAYS[day]} {s0:%H:%M}-{s1:%H:%M}) without the agreement of a majority "
                                        "of non-power users (open_slots.seminar_override_resources)")
    return f


def review_findings(resource: str, reviews: list[date], as_of: date, rules: Rules) -> list[Finding]:
    """P16: a schedule is reviewed at least N times a year by core staff."""
    r = rules["review"]
    past = sorted(d for d in reviews if d <= as_of)
    f = []
    in_year = [d for d in past if d > as_of - timedelta(days=365)]
    if not past:
        f.append(Finding("warning", "P16", resource, "no review of this block schedule is recorded"))
    elif (as_of - past[-1]).days > r["max_days_between_reviews"]:
        f.append(Finding("warning", "P16", resource, f"last reviewed {past[-1]} ({(as_of - past[-1]).days} days ago); "
                                                     f"a review is due every {r['max_days_between_reviews']} days"))
    if past and as_of - past[0] >= timedelta(days=365) and len(in_year) < r["min_reviews_per_year"]:
        f.append(Finding("warning", "P16", resource, f"{len(in_year)} review(s) in the last 12 months; "
                                                     f"at least {r['min_reviews_per_year']} are required"))
    if past:
        f.append(Finding("info", "P16", resource,
                         f"next review due by {past[-1] + timedelta(days=r['max_days_between_reviews'])}"))
    return f
