"""Streamlit GUI. Launch with `blocksched gui --db data/rrdb.duckdb`.

`render(db_path, rules_path)` draws the whole tool, so the reporting tool can show it as a tab of its own app.
"""

from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from blocksched.analysis import Analysis, analyse
from blocksched.compliance import monitor
from blocksched.data import DataError, load_reservations
from blocksched.export import (Table, about, analysis_sheets, compliance_flags_table, csv_text, findings_table,
                               instruments_table, occurrences_table, open_use_table, plan_groups_table,
                               power_user_weeks_table, power_users_table, workbook_bytes)
from blocksched.planner import grid, plan_resource
from blocksched.rules import Rules, RulesError, load_rules
from blocksched.schedule import Schedule, ScheduleError, read_schedule, review_findings, schedule_csv, validate
from blocksched.timeutil import week_label

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def frame(t: Table) -> pd.DataFrame:
    return pd.DataFrame(t.rows, columns=t.headers)


@st.cache_data(show_spinner="Reading reservations...")
def _reservations(db: str, modified: float, start: date, end: date):
    return load_reservations(db, start - timedelta(days=7), end)


def render(db_path: str, rules_path: str | None = None, key: str = "bs", db_input: bool = True) -> None:
    """The whole tool. A host app (the reporting tool's Block scheduling tab) passes its own database path with
    db_input=False, and widget keys are prefixed with `key` so they don't clash with the host's."""
    st.subheader("Block scheduling: IBIF and THC AVT Imaging")
    c1, c2, c3 = st.columns([2, 1, 1])
    db = c1.text_input("Reporting database", db_path, key=f"{key}.db") if db_input else str(db_path)
    end = c3.date_input("To", date.today() - timedelta(days=1), key=f"{key}.to")
    start = c2.date_input("From", end - timedelta(weeks=26), key=f"{key}.from")
    try:
        rules = load_rules(rules_path)
        reservations = _reservations(db, Path(db).stat().st_mtime if Path(db).exists() else 0, start, end)
    except (RulesError, DataError) as exc:
        st.error(str(exc))
        return
    a = analyse(reservations, start, end, rules)
    if not a.weeks:
        st.warning("The period holds no complete week (Monday to Sunday). Choose a longer period.")
        return
    st.caption(f"{len(a.weeks)} complete weeks ({week_label(a.weeks[0])} to {week_label(a.weeks[-1])}), "
               f"{len(a.reservations):,} reservations of demand on {len({r.resource for r in a.reservations})} "
               "imaging resources.")
    tabs = st.tabs(["Instruments", "Power users", "Starting plan", "Check a schedule", "Schedule use", "Rules"])
    with tabs[0]:
        instruments_view(a, rules)
    with tabs[1]:
        power_view(a)
    with tabs[2]:
        plan_view(a, rules, key)
    with tabs[3]:
        validate_view(rules, key)
    with tabs[4]:
        comply_view(reservations, a, rules, start, end, key)
    with tabs[5]:
        st.write(f"The rules in use: {f'`{rules_path}` over the defaults' if rules_path else 'the defaults'} "
                 "(change them in a rules file; see the manual, section 6).")
        st.json(rules.raw, expanded=False)


def instruments_view(a: Analysis, rules: Rules) -> None:
    t = rules["instrument_threshold"]
    st.write(f"A resource needs a block schedule when its demand in prime hours is **more than "
             f"{t['prime_hours_per_week']} hours a week for at least {t['consecutive_weeks']} consecutive weeks** (P4).")
    table = instruments_table(a)
    st.dataframe(frame(table), hide_index=True, width="stretch")
    if a.instruments:
        chart = pd.DataFrame({i.resource: [i.weekly_prime[w] for w in a.weeks] for i in a.instruments[:8]},
                             index=[week_label(w) for w in a.weeks])
        chart["Threshold"] = t["prime_hours_per_week"]
        st.line_chart(chart, y_label="Prime hours of demand a week")
    st.download_button("Download the analysis workbook", workbook_bytes(analysis_sheets(a), about(a)),
                       f"analysis_{a.start}_{a.end}.xlsx", XLSX)


def power_view(a: Analysis) -> None:
    pu = a.rules["power_user"]
    st.write(f"A power user is a user or research group with **more than {pu['single_resource_hours_per_week']} hours "
             f"on one resource, or more than {pu['combined_hours_per_week']} hours across the imaging resources, every "
             f"week for at least {pu['min_consecutive_weeks']} consecutive weeks** (P1). A run of "
             f"{pu['long_term_min_weeks']}+ weeks is long-term.")
    only = st.toggle("Only power users", True)
    st.dataframe(frame(power_users_table(a, eligible_only=only)), hide_index=True, width="stretch")
    with st.expander("Weekly hours (highlighted = qualifying week)"):
        weeks = power_user_weeks_table(a)
        df = frame(weeks)
        marked = pd.DataFrame("", index=df.index, columns=df.columns)
        for r, c in weeks.highlight:
            marked.iat[r, c] = "background-color: #FCE4D6"
        st.dataframe(df.style.apply(lambda _: marked, axis=None).format(precision=1, subset=list(df.columns[2:])),
                     hide_index=True)


def plan_view(a: Analysis, rules: Rules, key: str) -> None:
    names = [i.resource for i in a.instruments]
    if not names:
        st.info("No demand in the period.")
        return
    default = next((i.resource for i in a.instruments if i.current), names[0])
    resource = st.selectbox("Resource", names, names.index(default), key=f"{key}.plan_res",
                            format_func=lambda n: f"{n} ({a.instrument(n).status})")
    plan = plan_resource(a, resource)
    st.write(f"Demand **{plan.demand_avg:.1f}** of {plan.prime_capacity:g} prime hours a week in the last "
             f"{len(plan.basis_weeks)} weeks. **{plan.open_hours:g}** prime hours stay open to all users.")
    for n in plan.notes:
        st.warning(n)
    g = grid(plan, rules)
    st.dataframe(pd.DataFrame(g[1:], columns=g[0]), hide_index=True, width="stretch")
    st.dataframe(frame(plan_groups_table([plan])), hide_index=True, width="stretch")
    show_findings(plan.findings)
    st.caption("This is a starting point to discuss with the groups (P5). Download it, edit it in Excel, and check it "
               "on the next tab.")
    st.download_button("Download the draft schedule (CSV)", schedule_csv(plan.schedule()),
                       f"plan_{resource}_{a.end}.csv", "text/csv")


def show_findings(findings) -> None:
    errors = [f for f in findings if f.severity == "error"]
    if errors:
        st.error(f"{len(errors)} rule(s) broken")
    elif findings and any(f.severity == "warning" for f in findings):
        st.warning("No rule broken; see the warnings.")
    else:
        st.success("The schedule follows the block-schedule rules.")
    if findings:
        st.dataframe(frame(findings_table(findings)), hide_index=True, width="stretch")


def _upload(label: str, key: str) -> Schedule | None:
    file = st.file_uploader(label, type="csv", key=key)
    if file is None:
        return None
    try:
        return read_schedule(file.getvalue())
    except ScheduleError as exc:
        st.error(str(exc))
        return None


def validate_view(rules: Rules, key: str) -> None:
    schedule = _upload("Block schedule (CSV)", f"{key}.validate")
    if schedule is None:
        return
    findings = validate(schedule, rules)
    history = rules["review"].get("history") or {}
    for resource in schedule.resources():
        findings += review_findings(resource, [date.fromisoformat(str(d)) for d in history.get(resource, [])],
                                    date.today(), rules)
    show_findings(findings)


def comply_view(reservations, a: Analysis, rules: Rules, start: date, end: date, key: str) -> None:
    schedule = _upload("The block schedule in force (CSV)", f"{key}.comply")
    if schedule is None:
        return
    c = monitor(reservations, schedule, start, end, rules, a.power_groups())
    flags = compliance_flags_table(c)
    released = sum(o.status.startswith("released") for o in c.occurrences)
    m = st.columns(4)
    m[0].metric("Block weeks", len(c.occurrences))
    m[1].metric("Released (48-Hour Rule)", released)
    m[2].metric("Chargeable late cancellations", sum(o.chargeable_cancellation for o in c.occurrences))
    m[3].metric("Open-slot booking violations", len(c.open_violations))
    st.dataframe(frame(flags), hide_index=True, width="stretch")
    with st.expander("Every block week"):
        st.dataframe(frame(occurrences_table(c)), hide_index=True, width="stretch")
    with st.expander("Open slots"):
        st.dataframe(frame(open_use_table(c)), hide_index=True, width="stretch")
    sheets = {"Flags": flags, "Block weeks": occurrences_table(c), "Open slots": open_use_table(c)}
    st.download_button("Download the schedule-use workbook", workbook_bytes(sheets, about(a)),
                       f"compliance_{start}_{end}.xlsx", XLSX)
    st.download_button("Download the flags (CSV)", csv_text(flags), f"compliance_flags_{start}_{end}.csv", "text/csv")


def main() -> None:
    st.set_page_config(page_title="Block scheduler", layout="wide")
    render(os.environ.get("BLOCKSCHED_DB", "data/rrdb.duckdb"), os.environ.get("BLOCKSCHED_RULES") or None)


if __name__ == "__main__":
    main()
