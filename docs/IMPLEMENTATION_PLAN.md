# Implementation plan: block scheduler (`blocksched`)

Status: draft · Version 0.1 · 2026-12-09 · [Needs](NEEDS.md) · [Requirements](REQUIREMENTS.md) ·
[V&V plan](VV_PLAN.md) · [User manual](USER_MANUAL.md)

## 1. Decision: a separate tool on the same database

The block scheduler is a **separate Python package in this repository** that **reads the Reservation Reporting
Database** (rrdb, repository `ReservationReportingDatabase`) read-only. It does not copy, re-import or re-clean
reservations.

| Option | For | Against |
|--------|-----|---------|
| A tab inside rrdb | One app for staff | Couples a policy tool to the invoicing release cycle; every scheduling change would need an rrdb release and its upgrade steps. |
| **Separate tool on rrdb's database (chosen)** | Same data, resources, PIs and corrections as invoicing; no risk to the invoicing database (read-only); own release cycle; testable alone. | Two programs to run. Mitigated by `render()` (below): rrdb can show it as a tab later with a few lines. |
| Separate tool reading raw exports | Independent of rrdb | Would redo rrdb's matching of users, PIs, fund-orgs and resources, and could disagree with the invoices. |

**Path to a tab (phase 3):** `blocksched.gui.render(db_path, rules_path, key)` draws the whole interface. rrdb's
`gui/app.py` can add a *Block scheduling* tab that calls it when `blocksched` is installed (an optional dependency,
`pip install rrdb[blocksched]`), passing its own database path. No change to the scheduler is needed.

## 2. Architecture

```
reservation software CSV exports ─┐
Access tables (PIs, Users, FundOrg,├─► rrdb build ─► rrdb.duckdb ──(read-only)──► blocksched
  Resources)                       ┘   (invoicing, reports)                         │
                                                                                     ├─ data.py       load + scope + demand filter
config/rules.yaml (policy numbers) ─────────────────────────────────────────────────►├─ rules.py      settings, defaults
schedule.csv (agreed block schedule, edited in Excel) ─────────────────────────────►├─ analysis.py   P4 instruments, P1 power users
                                                                                     ├─ planner.py    starting plan
                                                                                     ├─ schedule.py   schedule file + rule checks
                                                                                     ├─ compliance.py P8 P9 P12 P14 P15
                                                                                     ├─ export.py     tables, xlsx, csv
                                                                                     └─ cli.py / gui.py
```

| Module | Responsibility |
|--------|----------------|
| `rules.py` | Load `default_rules.yaml`, merge a user rules file over it, validate values. |
| `data.py` | The data contract (section 4): one SQL query → `Reservation` objects; scope and demand filters. |
| `timeutil.py` | ISO weeks, prime-hour overlap, hour-of-week profiles, runs of consecutive weeks. |
| `analysis.py` | Weekly prime demand per resource and threshold runs; weekly hours per group and user and power-user runs. |
| `planner.py` | Starting plan (section 5). |
| `schedule.py` | Schedule CSV format; `validate()` checks for P2, P6, P7, P10, P11, P17; review cadence P16. |
| `compliance.py` | Weekly block occurrences; 48-Hour Rule, late cancellations, suspensions, under-use, open-slot limits. |
| `export.py` | Tables shared by CLI and GUI; Excel workbook with an *About* sheet; CSV. |
| `cli.py`, `gui.py` | Command line and Streamlit interface. |

## 3. Technology

Python ≥ 3.10, DuckDB (same engine as rrdb), PyYAML, openpyxl; Streamlit + pandas for the GUI (optional extra).
Same stack as rrdb, so the same PCs and the same packaging approach (PyInstaller) work.

## 4. Data contract with rrdb

`data.py` reads these rrdb tables (schema `core`, rrdb schema version 16) and checks they exist before reading:

| Table | Columns used | Meaning |
|-------|--------------|---------|
| `fact_reservation` | reservation_key, reference_number, resource_key, user_key, pi_key, begin_ts, end_ts, status, created_ts, last_modified_ts, fund_org_raw, fund_org_class | One row per reservation (and a second copy for one spanning two billing months; grouped back to one on Reference Number + Resource + Begin). |
| `dim_resource` | resource_key, resource_name | Reservation-software resource names. |
| `reservation_unit`, `dim_resource_unit`, `bridge_resource_affiliation` | ruid, label (core), category, affiliation | The Access Resources row behind each reservation: core, category, affiliations (scope). |
| `dim_pi` | pi_key, pi_name | The group (PI from the fund-org). |
| `dim_user`, `bridge_reservation_person` | user_key, full_name, role | Owner and co-owners. |

If rrdb renames one of these, `load_reservations` stops with a message naming the missing table or column, and
`tests/test_rrdb_integration.py` fails, before any wrong number is produced.

## 5. Algorithms

**Weeks.** Only complete ISO weeks (Monday–Sunday) inside the period are analysed. A partial first or last week
would understate demand.

**Instrument threshold (P4).** For each in-scope resource and week: Σ over demand reservations of the overlap of
[Begin, End) with each prime window (Mon–Fri 08:00–17:00, holidays excluded). Weeks with demand > 20 h are grouped
into runs of consecutive weeks; a run of ≥ 4 qualifies.

**Power users (P1).** For each group (PI) and each user (owner, co-owners), hours per resource per week (all hours by
default). A week qualifies if any one resource > 16 h, or the in-scope total > 24 h. Runs of ≥ 5 consecutive
qualifying weeks make the entity eligible; ≥ 13 weeks is long-term.

**Starting plan.** For a resource:
1. Basis: last 8 complete weeks. For each group, average weekly prime hours and an hour-of-week profile (hours booked
   in each weekday × hour cell).
2. Primary groups: average ≥ 4 h (≥ 2 h for a current power-user group).
3. Open slots first: every 4-h window on a prime day, excluding windows touching the seminar; pick 2 that don't
   touch each other, maximising the non-primary users' profile, preferring different days and then a morning/afternoon
   mix.
4. Targets = rounded averages; if Σ targets > prime hours left, scale all in proportion (floored) and note it.
5. Split each target into ≤ 4-h blocks (10 → 4+3+3). Place blocks round-robin (each group's first block before anyone's
   second), each in the free window that maximises the group's own profile, one block per group per day; a block that
   doesn't fit is tried shorter, down to 2 h, then reported.
6. Run the rule checks on the result. The plan is a proposal: staff edit the CSV and re-check it.

**Schedule use.** For each block and complete week in its validity: the block's datetimes that week; the holder's
Created reservations overlapping it (used hours, earliest creation time) → reserved if created ≥ 48 h before the
start; other groups' overlapping reservations; the holder's Deleted reservations overlapping it whose Last Modified
time falls in the 48 h before the start or during it → late cancellation, chargeable if nobody else used the slot.
Maintenance/Outage overlap → suspended. Under-use runs and late-cancellation windows are then flagged per group.

## 6. Phases and plan

| Phase | Content | Status / target |
|-------|---------|-----------------|
| 0. Definition | Needs, requirements, interpretations (D-01…D-22), V&V plan, manual | **Done (this release)**; interpretations marked ☐ await sign-off |
| 1. Analysis core | Data contract, instrument threshold, power users, rule checks, starting plan, schedule use, CLI, GUI, workbook/CSV exports, 58 automated tests | **Done (v0.1)** |
| 2. Validation | UAT-01…UAT-06 on the production database with core staff; confirm D-03, D-04, D-05, D-06, D-09, D-15, D-17, D-18, D-22; set holidays and seminar time | January 2027 (start of spring term) |
| 3. Rollout | Agree the first schedule(s) with the groups (section 7); post them (P5); enter blocks in the reservation software; weekly use check; optional *Block scheduling* tab in rrdb | Spring 2027 |
| 4. Pilot review | UAT-07; first P16 review; adjust rules; decide on other instruments | Mid-term spring 2027 |
| 5. Optional | Windows build (PyInstaller) alongside rrdb's; email drafts for flags (via rrdb's mail-merge approach); a printable poster of the schedule grid for posting (P5) | As needed |

## 7. Procedure: from historical data to a first block schedule

1. **Refresh the data.** Load the latest reservation exports and Access tables into rrdb and build. Fix data checks
   that affect imaging resources (unmatched resources, resources without a core, unresolved PIs): they decide which
   instrument and which lab hours count against.
2. **Analyse the last 26 weeks** (*Instruments* and *Power users*), and the last 52 weeks to see seasonality.
3. **Pick the instruments** whose status is *Meets threshold now* (P4). An instrument that *met it earlier* is
   watched, not scheduled.
4. **Make the starting plan** for each, and download it.
5. **Meet the primary groups** (the plan's group table; power users first). Adjust blocks to their constraints;
   record any full-day agreement (P7: everyone on the schedule and staff) with `consensus = yes`, and standing
   reservations (P17) with their end date.
6. **Check the edited schedule** (*Check a schedule*) until it has no errors.
7. **Post and enter it** (P5): share the grid with users, post it at the instrument, and enter the blocks in the
   reservation software as the agreed weekly slots. Note the start date as `valid_from`.
8. **Every week:** *Schedule use* for the past week: release unreserved blocks (48-Hour Rule), note chargeable late
   cancellations for billing, watch open-slot booking limits.
9. **Every month:** look at the under-use and late-cancellation flags (P9, P15) and act on them.
10. **Every term (≥ 3 times a year, P16):** review: re-run the analysis, compare with the schedule, adjust, record the
    review date in the rules file (`review.history`).

## 8. Risks

| Risk | Mitigation |
|------|------------|
| Booked time understates demand (users who gave up) | Say so in reports (D-01); staff can add known unmet demand when deciding. |
| Wrong core or affiliation in the Access Resources table puts an instrument in or out of scope | UAT-01; fix in Access; `scope` setting. |
| Unresolved PIs split a lab's hours | Listed as "(no PI: fund-org …)" groups; fix in rrdb's reference registers. |
| Cancellation time inferred from Last Modified | A later edit of a deleted booking would move it; spot-check in UAT-06. |
| rrdb schema change | Data contract check + integration test (section 4). |
| Policy reading disputed by a lab | Every interpretation is written down (REQUIREMENTS section 3) and every number traceable to reservations. |
