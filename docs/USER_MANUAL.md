# Block scheduler user manual

For core managers and staff of IBIF and THC AVT Imaging · Version 0.1 · 2026-12-09

The block scheduler applies the cores' **Block Scheduling & Power Users** policy to the reservations in the
Reservation Reporting Database (rrdb). It answers five questions:

| Question | Where | Policy |
|----------|-------|--------|
| Which instruments need a block schedule? | *Instruments* tab · `blocksched analyze` | P4 |
| Which labs and users are power users? | *Power users* tab · `blocksched analyze` | P1 |
| What would a fair starting schedule look like? | *Starting plan* tab · `blocksched plan` | P2, P6, P7, P10, P11 |
| Does this schedule follow the rules? | *Check a schedule* tab · `blocksched validate` | P6, P7, P10, P11, P16, P17 |
| How is the schedule being used? | *Schedule use* tab · `blocksched comply` | P8, P9, P12, P14, P15 |

It only **reads** the reporting database: nothing it does changes invoicing data. It does not make reservations;
agreed blocks are still entered in the reservation software.

Contents: 1 Setup · 2 Opening the tool · 3 Instruments · 4 Power users · 5 Starting plan · 6 The rules file ·
7 Schedule files · 8 Checking a schedule · 9 Schedule use · 10 Routines · 11 Command line · 12 Troubleshooting ·
13 Glossary

---

## 1. Setup

**You need** the reporting tool (rrdb) with a database built from the current exports. If invoicing has been run
this month, you have it: it is `data/rrdb.duckdb` in the rrdb folder.

**Install** (once; Python 3.10 or later):

```bash
python -m venv .venv
.venv\Scripts\activate              # macOS / Linux: source .venv/bin/activate
pip install -e ".[gui]"             # from the BlockScheduler folder
```

**Before each analysis**, rebuild the rrdb database with the latest reservation exports (rrdb *Data* tab → *Save and
build*). The scheduler sees exactly what rrdb sees. Check rrdb's data checks for imaging resources:

- *Unmatched resources* / *resources without affiliation*: a resource without its core in the Access Resources table
  is not counted (it may belong to IBIF or THC AVT Imaging but the tool can't tell).
- *Unresolved PIs*: their hours appear under a group named `(no PI: fund-org …)` instead of the lab's name.

## 2. Opening the tool

```bash
blocksched gui --db "C:\path\to\rrdb\data\rrdb.duckdb"
```

The tool opens in your browser. It runs only on your computer (address 127.0.0.1). At the top:

- **Reporting database:** the rrdb database file.
- **From / To:** the period to analyse. The default is the last 26 weeks. Only **complete weeks** (Monday to Sunday)
  inside the period are used; the caption under the dates says which.

## 3. Instruments: which need a block schedule (P4)

> A core resource that exceeds **20 hours of demand during Prime Hours (M–F, 8 AM–5 PM) for at least 4 consecutive
> weeks** gets a block schedule.

The *Instruments* tab lists every imaging resource with demand in the period:

| Column | Meaning |
|--------|---------|
| Status | **Meets threshold now**: a run of 4+ weeks above 20 h reaches the last week analysed → develop a block schedule. **Met threshold earlier in the period**: it qualified but demand has dropped since → watch. **Above threshold in some weeks**: never 4 in a row. **Below threshold**. |
| Weeks above threshold | Number of weeks with more than 20 prime hours. |
| Longest run (weeks) | Longest stretch of consecutive weeks above. |
| Qualifying runs | Each run of 4+ weeks, as ISO weeks (2026-W37 = the week of 7 September 2026). |
| Mean / Max prime h/wk | Over all analysed weeks. |
| Top groups | The labs behind the demand, with their prime hours in the period. |

The chart shows each instrument's weekly prime-hour demand against the threshold line.

**What counts as demand:** the booked time (Begin to End) of reservations with status *Created*, inside prime hours.
Deleted reservations don't count; neither do core-staff reservations with fund-org Maintenance, Outage, Development
or Rework. A booking from 7:00 to 11:00 counts 3 prime hours.

**Download the analysis workbook** for the full detail, including *Instrument weeks*: every instrument's demand in
every week.

## 4. Power users (P1)

> A power user is a single user or research group that requires **more than 16 hours on a single resource, or more
> than 24 hours on a combination of resources** within the imaging cores, **on a weekly basis for a span lasting
> more than one month**. Power usage can be short-term or long-term.

The *Power users* tab lists labs ("group": the PI the reservation's fund-org belongs to, as on the invoice) and
individual users (the reservation's owner and co-owners, each credited with the full time).

| Column | Meaning |
|--------|---------|
| Status | **Power user now (short-term / long-term)**: a run of 5+ qualifying weeks ending in the last 2 weeks analysed. **Was a power user**: an earlier run. **Some qualifying weeks**: never 5 in a row. |
| Term | **Long-term**: a run of 13 weeks or more; otherwise **short-term**. |
| Qualifying weeks | Weeks over 16 h on one resource or 24 h in all. |
| Runs | Each run of 5+ consecutive qualifying weeks. |
| Main resources | Where the hours were. |

Switch off *Only power users* to see everyone with at least one qualifying week. *Weekly hours* shows each week,
with `*` on qualifying ones.

Notes:
- Hours at any time of day count (P1 doesn't limit it to prime hours). This can be changed in the rules file.
- A lab can be a power user although none of its members is (two users at 10 h each = 20 h for the lab).
- A user's power-user status follows from their lab's: the open-slot booking limit (P12) is applied to the lab.

## 5. Starting plan (P2, P6, P7, P10, P11)

The *Starting plan* tab proposes a weekly schedule for one instrument (by default the first that meets the threshold
now). It shows:

- **Demand**: average prime hours booked a week in the **last 8 complete weeks** (the basis), out of 45.
- **The grid**: each prime hour of the week and who holds it. `OPEN` = the two open slots kept for everyone;
  `(unassigned: open)` = time no one holds, which is also first come, first served.
- **The group table**: each primary group's average, target and hours allocated.
- **The rule check** of the plan itself.

How the plan is made:

1. **Primary groups** are those averaging at least 4 prime hours a week on the instrument (2 for a current power-user
   lab). Other users keep using open time.
2. **Open slots are placed first**: two separate 4-hour slots, never in the departmental seminar time, at the times
   the *other* users booked most, on different days where possible.
3. Each primary group gets its **average, rounded to the hour**. If the groups need more than is left, everyone is
   scaled down by the same share (a note says so).
4. Time is split into **blocks of at most 4 hours**, at most one block per lab per day, placed where that lab
   actually booked most.

The plan is **a starting point for discussion with the groups**, not a decision. Download it (*Download the draft
schedule (CSV)*), edit it in Excel to reflect what is agreed, and check it again (section 8).

## 6. The rules file

Every number in the policy is a setting. The defaults are the policy's numbers; `config/rules.yaml` is a copy to
edit. Use it with `--rules config/rules.yaml` (or set `BLOCKSCHED_RULES`). Settings you leave out keep their default.
The *Rules* tab shows the rules in force.

**Set these before first use:**

```yaml
prime_hours:
  holidays: [2026-12-24, 2026-12-25, 2027-01-01, 2027-01-18]   # no prime hours on these days
open_slots:
  seminar: {day: Thu, start: "12:00", end: "13:00"}            # PLACEHOLDER: the real seminar time
```

| Setting | Default | Policy | What it does |
|---------|---------|--------|--------------|
| `prime_hours.days / start / end` | Mon–Fri, 08:00–17:00 | P4 | Prime hours. |
| `prime_hours.holidays` | none | P4 | Days without prime hours. |
| `scope.cores` | IBIF, THC AVT Imaging | — | Resources whose core or affiliation (Access Resources table) is one of these. |
| `scope.categories` | all | — | Optionally only some resource categories (e.g. `[Microscope]`). |
| `scope.exclude_fund_org_keywords` | Maintenance, Outage, Development, Rework | — | Staff time: not demand. |
| `instrument_threshold.prime_hours_per_week / consecutive_weeks` | 20 / 4 | P4 | Block-schedule threshold. |
| `power_user.single_resource_hours_per_week / combined_hours_per_week` | 16 / 24 | P1 | Weekly lines. |
| `power_user.min_consecutive_weeks` | 5 | P1 | "More than one month". |
| `power_user.long_term_min_weeks` | 13 | P1 | Long-term from this run length. |
| `power_user.hours_basis` | all | P1 | `prime` to count prime hours only. |
| `planner.basis_weeks` | 8 | — | Weeks the plan is based on. |
| `planner.min_group_weekly_prime_hours` | 4 | P4 | Primary-user line. |
| `planner.max_block_prime_hours` | 4 | P6 | Longest block. |
| `planner.one_block_per_group_per_day` | true | P7 | |
| `open_slots.min_prime_hours / count / block_hours` | 8 / 2 / 4 | P10, P11 | Open time. |
| `open_slots.seminar` | Thu 12–13 (placeholder) | P11 | Departmental seminar. |
| `open_slots.seminar_override_resources` | none | P11 | Instruments where most non-power users agreed to open time in the seminar. |
| `open_slots.advance_days_all / advance_hours_power_users` | 14 / 48 | P12 | Booking limits for open slots. |
| `compliance.reserve_ahead_hours` | 48 | P8 | 48-Hour Rule. |
| `compliance.late_cancel_hours` | 48 | P9 | Late cancellation. |
| `compliance.regular_late_cancel_count / weeks` | 2 in 8 | P9 | "Regularly cancels". |
| `compliance.underuse_utilization` | 0.5 | P15 | Under-used week: less than half the block used. |
| `compliance.underuse_weeks / underuse_weeks_power_user_high_demand` | 4 / 3 | P15 | |
| `compliance.high_demand_open_utilization` | 0.75 | P15 | "Otherwise high usage": open slots this full. |
| `compliance.suspend_fund_org_keywords` | Maintenance, Outage | P14 | These reservations suspend a block. |
| `review.min_reviews_per_year / max_days_between_reviews` | 3 / 122 | P16 | Review cadence. |
| `review.history` | none | P16 | Review dates per instrument, e.g. `{"Confocal Microscope": [2027-01-12]}`. |

The reasoning behind each default is in [REQUIREMENTS.md](REQUIREMENTS.md), section 3.

## 7. Schedule files

A block schedule is a CSV file, one row per weekly slot. The starting plan writes one; you can also start from scratch
in Excel (save as *CSV UTF-8*).

| Column | Required | Values |
|--------|----------|--------|
| resource | yes | The resource name exactly as in the reservation software (and rrdb). |
| day | yes | Mon, Tue, … (or Monday, …). |
| start, end | yes | 24-hour time, e.g. 08:00, 13:30. Same day; end after start. |
| holder | yes | The lab: the PI's name as in rrdb (as shown in the *Power users* tab). `OPEN` for an open slot. |
| kind | no | `block` (default), `open` (default when holder is OPEN), or `standing` (P17). |
| valid_from, valid_to | no | Dates (YYYY-MM-DD) the slot applies; blank = always. A standing reservation **must** have valid_to. |
| consensus | no | `yes` when everyone on the schedule and core staff agreed to a longer arrangement (a full prime day, P7). |
| note | no | Free text. |

Example:

```csv
resource,day,start,end,holder,kind,valid_from,valid_to,consensus,note
Confocal Microscope,Mon,09:00,13:00,Lab B,block,2027-01-19,,,
Confocal Microscope,Tue,08:00,12:00,Lab A,block,2027-01-19,,,power user
Confocal Microscope,Tue,12:00,16:00,OPEN,open,2027-01-19,,,"first come, first served"
Confocal Microscope,Thu,13:00,17:00,OPEN,open,2027-01-19,,,
Confocal Microscope,Fri,13:00,17:00,Lab C,standing,2027-02-01,2027-04-30,,grant aim 2 imaging
```

A block may start before 8:00 or end after 17:00, as long as it holds no more than 4 prime hours (for example
13:00–21:00).

## 8. Checking a schedule

*Check a schedule* tab (or `blocksched validate schedule.csv`): upload the CSV. Each finding names the policy clause:

| Severity | Rule | Finding |
|----------|------|---------|
| error | P2 | Two slots overlap (and their validity dates overlap). |
| error | P6 | A block, or touching blocks of one lab on one day, holds more than 4 prime hours. |
| error / warning | P7 | A lab holds a full prime day: error, unless every slot involved says `consensus = yes` (then a warning). |
| error | P10 | Fewer than 8 open prime hours. |
| error | P11 | Not two separate 4-hour open slots; or an open slot in the seminar time without agreement. |
| warning | P10 | An open slot partly outside prime hours (only its prime hours count). |
| error | P17 | A standing reservation without an end date. |
| warning / info | P16 | No review recorded, review overdue, fewer than 3 in 12 months; next review date. |

Fix every **error** before the schedule is posted.

## 9. Schedule use (P8, P9, P12, P14, P15)

*Schedule use* tab (or `blocksched comply`): upload the schedule in force and choose the period (for example, last
week, or the term so far). The figures at the top count block weeks, blocks released under the 48-Hour Rule,
chargeable late cancellations and open-slot booking violations. Then:

**Flags** (what to act on):

| Rule | Flag | Action (policy) |
|------|------|-----------------|
| P9 | A lab cancelled its block late (under 48 h) 2+ times in 8 weeks, and nobody else used the time | The slots may be charged and an administrative fee applied, without prior notice. |
| P15 | A lab used under 50 % of its block time for 4+ consecutive weeks | Its block time may be reduced. |
| P15 | A power-user lab under-used for 3+ weeks while open slots were at least 75 % booked | Its block time may be reduced after 3 weeks. |
| P12 | A reservation in an open slot made more than 14 days ahead, or more than 48 h ahead by a power-user lab | Ask the user to move it; the slot belongs to everyone first come, first served. |

**Every block week** (expander) shows for each block and week:

| Status | Meaning |
|--------|---------|
| reserved | The lab reserved it at least 48 hours ahead. |
| released (reserved late) | The lab reserved it, but less than 48 hours ahead: anyone could have taken it. |
| released (not reserved) | The lab didn't reserve it: open to anyone (48-Hour Rule). *Other groups h* shows if someone did. |
| suspended | A Maintenance or Outage reservation overlapped it (P14): not counted against the lab. |
| holiday | A listed holiday: not counted. |

with hours used by the lab and by others, utilization, and late cancellations (a deleted reservation of the lab's
whose last change was within 48 hours before the block). *Chargeable* = a late cancellation with no other group using
the time (P9: finding a substitute is the lab's job).

**Open slots** (expander): each week's open prime hours and how much was booked.

Training a new lab member (P13) happens in the lab's own block: those reservations simply count as the lab's use.

## 10. Routines

| When | Who | What |
|------|-----|------|
| Each term, before scheduling | Manager | Rebuild rrdb; *Instruments* and *Power users* for the last 26 weeks; for each instrument meeting the threshold, *Starting plan*; meet the groups; edit; *Check a schedule*; post and share (P5); enter the blocks in the reservation software. |
| Weekly | Staff | Rebuild rrdb (or after the weekly export); *Schedule use* for the past week. Note chargeable late cancellations for billing; follow up open-slot violations. |
| Monthly | Manager | *Schedule use* for the last 8 weeks; act on P9 and P15 flags. *Power users* to see who has become or stopped being one. |
| At least 3 times a year (P16) | Manager + staff | Review each schedule: re-run the analysis, compare demand with blocks, adjust, record the date in `review.history`. |
| When an instrument goes down | Staff | Book the downtime with fund-org *Maintenance* or *Outage* in the reservation software, so blocks are suspended (P14). |
| When a lab asks for a standing reservation (P17) | Manager | Add it as `kind = standing` with its `valid_to` date; check the schedule. |

## 11. Command line

All commands take `--db` (default `$BLOCKSCHED_DB`, `$RRDB_DB`, or `data/rrdb.duckdb`), `--rules`, `--from` and
`--to` (default: the 26 weeks up to yesterday), and `--out` (default `output/blocksched`).

```bash
blocksched analyze --from 2026-06-01 --to 2026-11-29
blocksched plan --to 2026-11-29                               # every instrument meeting the threshold now
blocksched plan --to 2026-11-29 --resource "Confocal Microscope"
blocksched validate output/blocksched/plan_2026-11-29.csv --rules config/rules.yaml
blocksched comply schedule.csv --from 2027-01-18 --to 2027-03-14
blocksched gui
```

| Command | Writes | Exit code |
|---------|--------|-----------|
| analyze | `analysis_<from>_<to>.xlsx` and a CSV per sheet | 0; 2 on a data/rules error |
| plan | `plan_<to>.csv` (the draft schedule) and `plan_<to>.xlsx` (with a grid per instrument) | 0; 1 if the plan breaks a rule; 2 on error |
| validate | (prints findings) | 0; 1 if any error; 2 on an unreadable file |
| comply | `compliance_<from>_<to>.xlsx` and CSVs | 0; 2 on error |

## 12. Troubleshooting

| Message / symptom | Cause and fix |
|-------------------|---------------|
| `no database at …` | Wrong path. Point `--db` (or the *Reporting database* box) to rrdb's `data/rrdb.duckdb`. |
| `not a usable reservation reporting database …` | The file isn't an rrdb build, or was built by an rrdb release this tool doesn't know. Rebuild with rrdb; see the message for the missing table. |
| The period holds no complete week | Choose a period of at least one Monday–Sunday. |
| An instrument is missing | It has no demand in the period, or its core/affiliation in the Access Resources table is not one of `scope.cores`, or it isn't in the Resources table (rrdb check *Unmatched resources*). |
| A lab appears as `(no PI: fund-org …)` | rrdb couldn't resolve the fund-org's PI: add or correct the fund-org in rrdb. |
| A lab's name in the schedule isn't recognised in *Schedule use* (no hours used) | The holder must match the PI's name as shown in *Power users* (case doesn't matter). |
| `schedule row N: …` | That row of the CSV has a bad day, time or kind. |
| Numbers differ from a hand count | See VV_PLAN UAT-02: check status (only Created), maintenance fund-orgs, prime-hour clipping, and that the week is Monday–Sunday. |

## 13. Glossary

| Term | Meaning |
|------|---------|
| Prime Hours | Mon–Fri, 08:00–17:00, less holidays. |
| Demand | Booked time of reservations with status Created, excluding core-staff time. |
| Group / lab | The PI that the reservation's fund-org belongs to (as on the invoice). |
| Block | A lab's dedicated weekly slot on an instrument (P2). |
| Open slot | Prime time kept for all users, first come, first served (P10, P11). |
| Standing reservation | A block for a specific project and period (P17). |
| Primary user | A lab that uses an instrument enough to be given a block in the starting plan. |
| Power user | A lab or user over 16 h on one resource or 24 h in all, every week for 5+ weeks (P1). |
| ISO week | Monday to Sunday, numbered 1–53 (2026-W37). |
| Released | A block that wasn't reserved 48 hours ahead, so anyone may book it (P8). |
| Late cancellation | The lab cancelled a booking in its block less than 48 hours before it starts (P9). |
| Suspended | A block week overlapped by maintenance or an outage (P14). |
