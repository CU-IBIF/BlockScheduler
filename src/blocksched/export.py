"""Tables for screens, CSV files and the Excel workbook."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from .analysis import Analysis
from .compliance import Compliance
from .planner import Plan, grid
from .rules import DAYS
from .schedule import Finding
from .timeutil import week_label


@dataclass
class Table:
    headers: list[str]
    rows: list[list]                       # each column holds one type (numbers, text or dates; None = blank)
    highlight: set[tuple[int, int]] = field(default_factory=set)   # (row, column) cells to mark


def _h(x: float) -> float:
    return round(x, 2)


def instruments_table(a: Analysis) -> Table:
    t = a.rules["instrument_threshold"]
    rows = [[i.resource, i.core or "", i.status, "yes" if i.qualifies else "no", len(i.over_weeks), i.longest_run,
             "; ".join(r.label() for r in i.qualifying_runs), _h(i.mean_prime), _h(i.max_prime),
             "; ".join(f"{g} ({h:.0f} h)" for g, h in list(i.groups.items())[:5])]
            for i in a.instruments]
    return Table(["Resource", "Core", "Status", f"Met threshold (> {t['prime_hours_per_week']} prime h/wk for "
                  f"{t['consecutive_weeks']}+ weeks)", "Weeks above threshold", "Longest run (weeks)", "Qualifying runs",
                  "Mean prime h/wk", "Max prime h/wk", "Top groups (prime hours in period)"], rows)


def instrument_weeks_table(a: Analysis) -> Table:
    return Table(["Resource"] + [week_label(w) for w in a.weeks],
                 [[i.resource] + [_h(i.weekly_prime[w]) for w in a.weeks] for i in a.instruments])


def power_users_table(a: Analysis, eligible_only: bool = False) -> Table:
    rows = []
    for p in a.power_users:
        if eligible_only and not p.eligible:
            continue
        weeks = list(p.weekly_total.values())
        rows.append([p.kind, p.name, ", ".join(p.groups) if p.kind == "user" else "", p.status, p.term,
                     len(p.qualifying_weeks), max((r.length for r in p.runs), default=0),
                     "; ".join(r.label() for r in p.runs), _h(sum(weeks) / len(weeks) if weeks else 0),
                     _h(max(weeks, default=0)), "; ".join(f"{r} ({h:.0f} h)" for r, h in p.resources()[:4])])
    pu = a.rules["power_user"]
    return Table(["Kind", "Name", "Group(s)", "Status", "Term", "Qualifying weeks", "Longest run (weeks)",
                  f"Runs of {pu['min_consecutive_weeks']}+ weeks", "Mean h/wk", "Max h/wk",
                  "Main resources (hours in period)"], rows)


def power_user_weeks_table(a: Analysis) -> Table:
    """Weekly hours of everyone with a qualifying week; qualifying weeks are highlighted (numbers stay numbers)."""
    people = [p for p in a.power_users if p.qualifying_weeks]
    rows = [[p.kind, p.name] + [_h(p.weekly_total[w]) for w in a.weeks] for p in people]
    marks = {(i, j + 2) for i, p in enumerate(people) for j, w in enumerate(a.weeks) if w in p.qualifying_weeks}
    return Table(["Kind", "Name"] + [week_label(w) for w in a.weeks], rows, marks)


def plan_groups_table(plans: list[Plan]) -> Table:
    return Table(["Resource", "Group", "Power user", "Avg prime h/wk (basis weeks)", "Target h/wk", "Allocated h/wk", "Note"],
                 [[p.resource, g.group, "yes" if g.power_user else "", _h(g.avg_weekly_prime), g.target, g.allocated,
                   g.note] for p in plans for g in p.groups])


def plan_slots_table(plans: list[Plan]) -> Table:
    return Table(["Resource", "Day", "Start", "End", "Holder", "Kind", "Note"],
                 [[s.resource, DAYS[s.day], f"{s.start:%H:%M}", f"{s.end:%H:%M}", s.holder, s.kind, s.note]
                  for p in plans for s in p.slots])


def findings_table(findings: list[Finding]) -> Table:
    order = {"error": 0, "warning": 1, "info": 2}
    return Table(["Severity", "Rule", "Resource", "Finding"],
                 [[f.severity, f.rule, f.resource, f.message] for f in sorted(findings, key=lambda f: order[f.severity])])


def occurrences_table(c: Compliance) -> Table:
    return Table(["Resource", "Week", "Slot", "Holder", "Status", "Reserved 48 h+ ahead", "First reserved",
                  "Used h", "Held h", "Utilization", "Other groups h", "Late cancellations", "Chargeable"],
                 [[o.slot.resource, week_label(o.week), o.slot.label(), o.slot.holder, o.status,
                   "yes" if o.reserved_ahead else "no", o.first_created, _h(o.used_hours), _h(o.held_hours),
                   f"{o.utilization:.0%}", _h(o.other_hours), len(o.late_cancellations),
                   "yes" if o.chargeable_cancellation else ""]
                  for o in sorted(c.occurrences, key=lambda o: (o.slot.resource, o.start))])


def compliance_flags_table(c: Compliance) -> Table:
    rows = [[f.rule, f.resource, f.group, f.message] for f in c.flags]
    rows += [[v.rule, v.slot.resource, v.reservation.group,
              f"{v.reservation.reference} ({v.reservation.owner or '?'}, {v.reservation.begin:%Y-%m-%d %H:%M}): {v.message}"]
             for v in c.open_violations]
    return Table(["Rule", "Resource", "Group", "Finding"], rows)


def open_use_table(c: Compliance) -> Table:
    return Table(["Resource", "Week", "Open prime h", "Used h", "Utilization"],
                 [[res, week_label(w), _h(h), _h(u), f"{(u / h if h else 0):.0%}"]
                  for (res, w), (h, u) in sorted(c.open_use.items())])


def csv_text(table: Table) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(table.headers)
    writer.writerows(table.rows)
    return out.getvalue()


def workbook(sheets: dict[str, Table], notes: list[str] | None = None) -> Workbook:
    wb = Workbook()
    wb.remove(wb.active)
    if notes:
        ws = wb.create_sheet("About")
        for line in notes:
            ws.append([line])
        ws.column_dimensions["A"].width = 120
    for name, table in sheets.items():
        ws = wb.create_sheet(name[:31])
        ws.append(table.headers)
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="DDEBF7")
        for row in table.rows:
            ws.append([str(v) if v is not None and not isinstance(v, (int, float, str, date)) else v for v in row])
        for r, c in table.highlight:
            ws.cell(r + 2, c + 1).fill = PatternFill("solid", fgColor="FCE4D6")
        ws.freeze_panes = "A2"
        for i, header in enumerate(table.headers, start=1):
            width = max([len(str(header))] + [len(str(r[i - 1])) for r in table.rows[:200]])
            ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 8), 60)
    return wb


def workbook_bytes(sheets: dict[str, Table], notes: list[str] | None = None) -> bytes:
    out = io.BytesIO()
    workbook(sheets, notes).save(out)
    return out.getvalue()


def analysis_sheets(a: Analysis, plans: list[Plan] | None = None) -> dict[str, Table]:
    sheets = {"Instruments": instruments_table(a), "Instrument weeks": instrument_weeks_table(a),
              "Power users": power_users_table(a), "Power user weeks": power_user_weeks_table(a)}
    if plans:
        sheets["Plan blocks"] = plan_slots_table(plans)
        sheets["Plan groups"] = plan_groups_table(plans)
        for p in plans:
            g = grid(p, a.rules)
            sheets[f"Grid {p.resource}"[:31]] = Table(g[0], g[1:])
        sheets["Plan checks"] = findings_table([f for p in plans for f in p.findings])
    return sheets


def about(a: Analysis) -> list[str]:
    r = a.rules
    return [
        "IBIF / THC AVT Imaging block scheduling analysis (blocksched)",
        f"Period: {a.start} to {a.end}; {len(a.weeks)} complete weeks analysed "
        f"({week_label(a.weeks[0]) if a.weeks else '-'} to {week_label(a.weeks[-1]) if a.weeks else '-'})",
        f"Prime hours: {', '.join(r['prime_hours']['days'])} {r['prime_hours']['start']}-{r['prime_hours']['end']}",
        f"Instrument threshold (P4): more than {r['instrument_threshold']['prime_hours_per_week']} prime hours of demand "
        f"a week for at least {r['instrument_threshold']['consecutive_weeks']} consecutive weeks",
        f"Power user (P1): more than {r['power_user']['single_resource_hours_per_week']} h on one resource or "
        f"{r['power_user']['combined_hours_per_week']} h in all a week, for at least "
        f"{r['power_user']['min_consecutive_weeks']} consecutive weeks",
        "Demand = booked time (Begin to End) of reservations with Status = Created, excluding fund-orgs "
        + ", ".join(r["scope"]["exclude_fund_org_keywords"]),
        "A starting plan is a proposal for discussion with the groups; edit the schedule CSV and check it again.",
    ]


def save_outputs(folder: Path, sheets: dict[str, Table], notes: list[str], stem: str) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    paths = [folder / f"{stem}.xlsx"]
    paths[0].write_bytes(workbook_bytes(sheets, notes))
    for name, table in sheets.items():
        if not name.startswith("Grid "):
            path = folder / f"{stem}_{name.lower().replace(' ', '_')}.csv"
            path.write_text(csv_text(table), encoding="utf-8")
            paths.append(path)
    return paths
