"""Command line: blocksched analyze | plan | validate | comply | gui."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

from . import __version__
from .analysis import analyse
from .compliance import monitor
from .data import DataError, load_reservations
from .export import (about, analysis_sheets, compliance_flags_table, findings_table, occurrences_table, open_use_table,
                     save_outputs)
from .planner import plan_all
from .rules import RulesError, load_rules
from .schedule import ScheduleError, read_schedule, review_findings, validate, write_schedule


def default_db() -> str:
    return os.environ.get("BLOCKSCHED_DB") or os.environ.get("RRDB_DB") or "data/rrdb.duckdb"


def _period(args) -> tuple[date, date]:
    end = args.to or date.today() - timedelta(days=1)
    start = getattr(args, "from_") or end - timedelta(weeks=26)
    if start > end:
        raise SystemExit("error: --from is after --to")
    return start, end


def _common(p: argparse.ArgumentParser, db: bool = True, period: bool = True) -> None:
    p.add_argument("--rules", help="rules file (default: built-in rules, or $BLOCKSCHED_RULES)")
    if db:
        p.add_argument("--db", default=default_db(), help="the reporting database (rrdb.duckdb)")
    if period:
        p.add_argument("--from", dest="from_", type=date.fromisoformat, help="first day (default: 26 weeks before --to)")
        p.add_argument("--to", type=date.fromisoformat, help="last day (default: yesterday)")
    p.add_argument("--out", type=Path, default=Path("output/blocksched"), help="folder for the results")


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="blocksched", description=__doc__)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="command", required=True)
    _common(sub.add_parser("analyze", help="instruments that meet the block-schedule threshold, and power users"))
    p = sub.add_parser("plan", help="a starting block schedule from historical demand")
    _common(p)
    p.add_argument("--resource", action="append", help="plan this resource (repeat; default: every resource that "
                                                         "meets the threshold now)")
    p = sub.add_parser("validate", help="check a block schedule CSV against the rules")
    _common(p, db=False, period=False)
    p.add_argument("schedule", type=Path)
    p.add_argument("--as-of", type=date.fromisoformat, default=None, help="date for the review check (default: today)")
    p = sub.add_parser("comply", help="how a block schedule was used: 48-Hour Rule, cancellations, under-use")
    _common(p)
    p.add_argument("schedule", type=Path)
    p = sub.add_parser("gui", help="open the graphical interface in the browser")
    p.add_argument("--db", default=default_db())
    p.add_argument("--rules")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "gui":
            return gui(args)
        rules = load_rules(args.rules)
        return COMMANDS[args.command](args, rules)
    except (DataError, RulesError, ScheduleError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def cmd_analyze(args, rules) -> int:
    start, end = _period(args)
    a = analyse(load_reservations(args.db, start - timedelta(days=7), end), start, end, rules)
    print(f"Period {start} to {end}: {len(a.weeks)} complete weeks, {len(a.reservations)} demand reservations.\n")
    print("Instruments meeting the block-schedule threshold:")
    for i in a.instruments:
        if i.qualifies:
            print(f"  {i.resource}: {i.status}; longest run {i.longest_run} weeks; mean {i.mean_prime:.1f} prime h/wk")
    if not any(i.qualifies for i in a.instruments):
        print("  none")
    print("\nPower users (eligible for power-user status):")
    eligible = [p for p in a.power_users if p.eligible]
    for p in eligible:
        print(f"  {p.kind:5} {p.name}: {p.status}; " + "; ".join(r.label() for r in p.runs))
    if not eligible:
        print("  none")
    paths = save_outputs(args.out, analysis_sheets(a), about(a), f"analysis_{start}_{end}")
    print(f"\nSaved {paths[0]} (and {len(paths) - 1} CSV files)")
    return 0


def cmd_plan(args, rules) -> int:
    start, end = _period(args)
    a = analyse(load_reservations(args.db, start - timedelta(days=7), end), start, end, rules)
    known = {i.resource for i in a.instruments}
    unknown = [r for r in args.resource or [] if r not in known]
    if unknown:
        raise DataError(f"no demand in the period for: {', '.join(unknown)}")
    plans = plan_all(a, args.resource)
    if not plans:
        print("No resource meets the block-schedule threshold now: no plan to make. Name one with --resource.")
        return 0
    errors = 0
    for p in plans:
        print(f"\n{p.resource}: demand {p.demand_avg:.1f} of {p.prime_capacity:g} prime h/wk "
              f"(basis {len(p.basis_weeks)} weeks); {p.open_hours:g} h stay open")
        for s in p.slots:
            print(f"  {s.label():16} {s.holder}")
        for n in p.notes:
            print(f"  note: {n}")
        for f in p.findings:
            print(f"  {f.severity}: [{f.rule}] {f.message}")
            errors += f.severity == "error"
    schedule = plans[0].schedule()
    for p in plans[1:]:
        schedule.slots += p.slots
    path = write_schedule(schedule, args.out / f"plan_{end}.csv")
    paths = save_outputs(args.out, analysis_sheets(a, plans), about(a), f"plan_{end}")
    print(f"\nSaved the draft schedule {path} and {paths[0]}")
    return 1 if errors else 0


def cmd_validate(args, rules) -> int:
    schedule = read_schedule(args.schedule)
    as_of = args.as_of or date.today()
    findings = validate(schedule, rules)
    history = rules["review"].get("history") or {}
    for resource in schedule.resources():
        dates = [d if isinstance(d, date) else date.fromisoformat(str(d)) for d in history.get(resource, [])]
        findings += review_findings(resource, dates, as_of, rules)
    for f in findings_table(findings).rows:
        print(f"{f[0]:8} [{f[1]}] {f[2]}: {f[3]}")
    errors = sum(f.severity == "error" for f in findings)
    print(f"\n{len(schedule.slots)} slots on {len(schedule.resources())} resource(s): {errors} error(s), "
          f"{sum(f.severity == 'warning' for f in findings)} warning(s)")
    return 1 if errors else 0


def cmd_comply(args, rules) -> int:
    start, end = _period(args)
    schedule = read_schedule(args.schedule)
    reservations = load_reservations(args.db, start - timedelta(days=7), end)
    a = analyse(reservations, start, end, rules)
    c = monitor(reservations, schedule, start, end, rules, a.power_groups())
    sheets = {"Flags": compliance_flags_table(c), "Block weeks": occurrences_table(c), "Open slots": open_use_table(c)}
    for row in sheets["Flags"].rows:
        print(f"[{row[0]}] {row[1]} / {row[2]}: {row[3]}")
    released = sum(o.status.startswith("released") for o in c.occurrences)
    print(f"\n{len(c.occurrences)} block weeks: {released} released under the 48-Hour Rule, "
          f"{sum(o.chargeable_cancellation for o in c.occurrences)} chargeable late cancellations, "
          f"{len(c.open_violations)} open-slot booking violations")
    paths = save_outputs(args.out, sheets, about(a), f"compliance_{start}_{end}")
    print(f"Saved {paths[0]}")
    return 0


def gui(args) -> int:
    app = Path(__file__).with_name("gui.py")
    env = dict(os.environ, BLOCKSCHED_DB=args.db, **({"BLOCKSCHED_RULES": args.rules} if args.rules else {}))
    return subprocess.call([sys.executable, "-m", "streamlit", "run", str(app), "--server.address", "127.0.0.1"], env=env)


COMMANDS = {"analyze": cmd_analyze, "plan": cmd_plan, "validate": cmd_validate, "comply": cmd_comply}

if __name__ == "__main__":
    raise SystemExit(main())
