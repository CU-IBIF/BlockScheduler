# Requirements: IBIF / THC AVT Imaging block scheduler (`blocksched`)

Status: draft for review · Version 0.1 · 2026-12-09 · Needs: [NEEDS.md](NEEDS.md) · Verification: [VV_PLAN.md](VV_PLAN.md),
[traceability.csv](traceability.csv)

## 1. Scope

`blocksched` reads the Reservation Reporting Database (rrdb) and:

1. finds the imaging instruments whose prime-hour demand meets the block-schedule threshold (P4);
2. finds the users and research groups eligible for power-user status (P1);
3. proposes a starting block schedule for an instrument, from its historical use (P2, P6, P7, P10, P11);
4. checks any block schedule against the rules (P6, P7, P10, P11, P16, P17);
5. reports how a schedule in force is used (P8, P9, P12, P14, P15).

## 2. The policy (source of the rules)

Numbered for reference; the text is the cores' Block Scheduling & Power Users policy.

| ID | Clause |
|----|--------|
| P1 | A power user is a single user or research group that requires more than 16 hours of time on a single resource, or more than 24 hours of time on a combination of resources within the imaging cores on a weekly basis for a span lasting more than one month. Power usage can be "short-term" or "long-term". |
| P2 | A block schedule is an arrangement between the core and users in which research groups have dedicated weekly time slots on one or more pieces of core equipment. |
| P3 | Rules for instruments on a block schedule are stricter than for instruments not on a block schedule. |
| P4 | When a core resource exceeds 20 hours of demand during Prime Hours (M–F, 8 AM–5 PM) for at least 4 consecutive weeks, a block schedule will be developed to give primary users dedicated time slots. |
| P5 | Once agreed, the block schedule is shared with relevant users and posted in designated areas. |
| P6 | No single block is more than 4 hours long, unless it starts before or ends after Prime Hours, in which case at most 4 consecutive Prime Hours can be used. |
| P7 | A single group's request for a full day's Prime Hours on a microscope is granted only if all other users on the block schedule and core staff agree. |
| P8 | Users must still reserve; unless they reserve their dedicated slot 48+ hours in advance, the slot becomes available to any user ("48-Hour Rule"). |
| P9 | A block-schedule user who regularly cancels their dedicated slot less than 48 hours in advance is charged for the slot unless they find another user for it (not the core manager's job). The core manager may charge an administrative fee for each such cancellation without notice. |
| P10 | When an instrument is on a block schedule, at least 8 Prime Hours are kept open for all users, first come, first served (SOM Core Guidelines). |
| P11 | Open slots are two separate 4-hour blocks, neither in the Biomedical Sciences departmental seminar time, unless a majority of non-power users agree. |
| P12 | Open slots can't be reserved more than 14 days in advance; Power Users can't reserve open slots more than 48 hours in advance. |
| P13 | A group on the block schedule that needs training for a member uses part of its own blocked time. |
| P14 | When an instrument goes down or needs maintenance, the block schedule is suspended or overridden until the work is done. |
| P15 | A group that consistently under-uses its standing time for 4 weeks or more may have its slots reduced. A Power User under-using during otherwise high usage by others may have slots reduced after 3 weeks. |
| P16 | An existing block schedule is reviewed at least 3 times a year by core staff. |
| P17 | A group may ask the core manager for a standing reservation for a specific project or length of time, and must state the time frame. |

## 3. Interpretations (decisions to confirm)

The policy leaves some terms open. Each is a setting in the rules file (manual section 6) unless noted, so a
different reading is a change of setting, not of program. **Items marked ☐ need confirmation by the core manager.**

| ID | Term | Interpretation |
|----|------|----------------|
| D-01 | "demand", "time" | Booked time (Begin to End) of reservations with Status = Created. Deleted reservations are not demand. Check-in/out times are not reliable and are not used. Demand that was turned away (no slot free) is not recorded anywhere, so booked time is a lower bound. |
| D-02 | Prime Hours | Mon–Fri 08:00–17:00 local time, less listed holidays. Only the part of a reservation inside prime hours counts toward P4. |
| D-03 ☐ | Staff time | Reservations whose fund-org is Maintenance, Outage, Development or Rework are not user demand. Training and other internal keywords count, as they occupy the instrument for users. |
| D-04 ☐ | "a span lasting more than one month" | At least **5** consecutive qualifying weeks (4 weeks = 28 days is not more than a month). |
| D-05 ☐ | "on a weekly basis" | Every complete ISO week (Mon–Sun) of the run qualifies; one week below the line ends the run. |
| D-06 ☐ | Hours that count for P1 | All booked hours, any time of day (P1, unlike P4, doesn't say Prime Hours). Setting `power_user.hours_basis: prime` counts prime hours only. |
| D-07 | User, research group | Group = the PI the reservation's fund-org belongs to (rrdb's authoritative PI, as on invoices). User = the reservation's owner and each co-owner, each credited with the full time (rrdb's usage rule). |
| D-08 | "combination of resources within the imaging cores" | Every resource in scope (cores IBIF and THC AVT Imaging, from the Access Resources table). Time on other cores' resources doesn't count. |
| D-09 ☐ | Short-term / long-term | Long-term = a qualifying run of at least 13 weeks (about a semester); otherwise short-term. |
| D-10 | "exceeds 20 hours ... for at least 4 consecutive weeks" | More than 20.0 prime hours in each of at least 4 consecutive complete weeks. |
| D-11 | "now" | An instrument meets the threshold now if a qualifying run reaches the last complete week analysed. A power user is current if a qualifying run ends within the last 2 weeks analysed. |
| D-12 | Block length (P6) | The prime part of a block is at most 4 h; a block may run outside prime hours for longer. Touching blocks of the same group on the same day count as one block. |
| D-13 | Full day (P7) | A group holds every prime hour of a day on one instrument. Allowed only if every slot involved is marked `consensus = yes`; then P6/P7 are warnings, not errors. |
| D-14 | Open slots (P10, P11) | The schedule marks at least two separate (not touching) open slots of 4 prime hours each, at least 8 prime hours in all. Prime hours no one holds are open as well. |
| D-15 ☐ | Seminar time | **Placeholder: Thursday 12:00–13:00.** Must be set to the actual Biomedical Sciences seminar time. Instruments where a majority of non-power users agreed are listed in `open_slots.seminar_override_resources`. |
| D-16 | 48-Hour Rule (P8) | A block week is *reserved* if the holder group has a reservation overlapping it that was created at least 48 h before the block starts; otherwise it is *released*. |
| D-17 ☐ | Late cancellation (P9) | The holder group's deleted reservation overlapping the block, whose Last Modified time is less than 48 h before the block starts (or during it). *Chargeable* if no other group booked any of the block. "Regularly" = 2 or more chargeable late cancellations within 8 weeks. |
| D-18 ☐ | Under-use (P15) | A block week is under-used if the holder used less than 50 % of the block hours. Flag after 4 consecutive under-used weeks; for a power-user group after 3 if open slots were at least 75 % booked in each of those weeks ("otherwise high usage"). |
| D-19 | Suspension (P14) | A Maintenance or Outage reservation overlapping a block suspends that block week: it is left out of the 48-Hour Rule, cancellations and under-use. |
| D-20 | Open-slot advance limits (P12) | A reservation in an open slot created more than 14 days before it begins, or more than 48 h before it begins by a member of a power-user group, is listed. |
| D-21 | Review (P16) | At least 3 reviews in any 12 months, and no more than 122 days between reviews. Review dates are recorded in the rules file. |
| D-22 ☐ | Starting plan | Based on the last 8 complete weeks. Primary users = groups averaging at least 4 prime h/wk on the instrument (2 for a current power-user group). Each gets its average rounded to the hour, scaled down in proportion if the instrument is oversubscribed, in blocks of at most 4 h, at most one block per group per day. |

## 4. Requirements

Verification method: **T** test (automated), **A** analysis, **I** inspection, **D** demonstration (UAT).

### 4.1 Data (REQ-DAT)

| ID | Requirement | Needs | Policy | Method |
|----|-------------|-------|--------|--------|
| REQ-DAT-01 | The tool shall read reservations, resources, PIs and users from an rrdb database, opened read-only, and refuse a database that lacks a table or column it needs, naming what is missing. | N-09 | — | T, I |
| REQ-DAT-02 | A reservation that rrdb holds twice (a booking spanning two billing months) shall count once. | N-09, N-13 | — | T |
| REQ-DAT-03 | Only resources in scope shall count: core or affiliation in `scope.cores`, optionally in `scope.categories`; resources missing from the Access Resources table are left out unless `scope.include_resources_not_in_access`. | N-01, N-02 | P1, P4 | T |
| REQ-DAT-04 | Demand shall be the booked time of reservations with a counted status, excluding the staff-time fund-org keywords (D-01, D-03). | N-01 | P4 | T |
| REQ-DAT-05 | A reservation's group shall be its PI (D-07); a reservation without a PI shall form its own group named after its fund-org. | N-02, N-13 | P1 | T |
| REQ-DAT-06 | A reservation's users shall be its owner and co-owners, each credited with the full time. | N-02 | P1 | T |

### 4.2 Rules (REQ-CFG)

| ID | Requirement | Needs | Policy | Method |
|----|-------------|-------|--------|--------|
| REQ-CFG-01 | Every number in the policy shall be a setting with the policy's value as its default; a rules file may override any of them and inherits the rest. | N-10 | all | T, I |
| REQ-CFG-02 | A rules file with an unusable value (time, day, basis, non-positive count) shall be refused with a message. | N-10 | — | T |
| REQ-CFG-03 | Prime hours shall be configurable (days, start, end) and holidays shall have no prime hours. | N-10 | P4 | T |

### 4.3 Instrument threshold (REQ-INS)

| ID | Requirement | Needs | Policy | Method |
|----|-------------|-------|--------|--------|
| REQ-INS-01 | For each resource in scope and each complete week of the period, the tool shall compute demand in prime hours. | N-01 | P4 | T |
| REQ-INS-02 | A resource shall meet the threshold when demand exceeds `prime_hours_per_week` (20) in each of at least `consecutive_weeks` (4) consecutive weeks. Exactly 20 does not exceed it. | N-01 | P4 | T |
| REQ-INS-03 | Each resource shall be reported with a status (meets threshold now / met it earlier / above in some weeks / below), its qualifying runs, longest run, mean and maximum weekly demand. | N-01, N-13 | P4 | T |
| REQ-INS-04 | Each resource shall list the groups behind its prime-hour demand. | N-03, N-13 | P4 | T |

### 4.4 Power users (REQ-PWR)

| ID | Requirement | Needs | Policy | Method |
|----|-------------|-------|--------|--------|
| REQ-PWR-01 | For each group and each user, and each complete week, the tool shall compute hours per resource in scope (D-06). | N-02 | P1 | T |
| REQ-PWR-02 | A week shall qualify when hours on any one resource exceed 16, or hours on all resources in scope exceed 24; the reason shall be recorded. | N-02, N-13 | P1 | T |
| REQ-PWR-03 | A group or user shall be eligible for power-user status when it has a run of at least `min_consecutive_weeks` (5) consecutive qualifying weeks. | N-02 | P1 | T |
| REQ-PWR-04 | Each eligible run shall be classed short-term or long-term (D-09), and the entity as current or past (D-11). | N-02 | P1 | T |
| REQ-PWR-05 | A user's groups shall be listed with the user. | N-02, N-13 | P1 | T |

### 4.5 Starting plan (REQ-PLN)

| ID | Requirement | Needs | Policy | Method |
|----|-------------|-------|--------|--------|
| REQ-PLN-01 | The tool shall propose a weekly schedule for a chosen resource (default: each resource meeting the threshold now) from the last `basis_weeks` weeks (D-22). | N-03 | P2, P4 | T |
| REQ-PLN-02 | Primary groups shall be those reaching `min_group_weekly_prime_hours`, or `min_block_hours` for a current power-user group; others keep using open time. | N-03 | P2, P4 | T |
| REQ-PLN-03 | Open slots shall be placed first: `count` separate blocks of `block_hours`, outside the seminar time, on different days where possible, where non-primary users booked most. | N-03 | P10, P11 | T |
| REQ-PLN-04 | A group's target shall be its average, rounded; if targets exceed the prime time left, all shall be scaled down in proportion and the plan shall say so. | N-03 | P2 | T |
| REQ-PLN-05 | Blocks shall hold at most `max_block_prime_hours` prime hours, at most one block per group per day, placed where the group booked most. | N-03 | P6, P7 | T |
| REQ-PLN-06 | The plan shall be checked against the rules (REQ-VAL) and shown with the results; a plan made with the default rules shall have no errors. | N-03, N-04 | P6, P10, P11 | T |
| REQ-PLN-07 | The plan shall be shown as a weekly grid and per-group table, and saved as an editable schedule CSV. | N-11 | P5 | T, D |

### 4.6 Schedule checks (REQ-VAL)

| ID | Requirement | Needs | Policy | Method |
|----|-------------|-------|--------|--------|
| REQ-VAL-01 | The tool shall read a schedule CSV (resource, day, start, end, holder, kind, valid_from, valid_to, consensus, note) and report unreadable rows by row number. | N-04, N-11 | — | T |
| REQ-VAL-02 | Slots of one resource that overlap in time and validity shall be errors. | N-04 | P2 | T |
| REQ-VAL-03 | A block (or touching blocks of one group) with more than 4 prime hours shall be an error unless agreed (D-12, D-13). | N-04 | P6 | T |
| REQ-VAL-04 | A group holding a full prime day shall be an error unless every slot involved records consensus, then a warning. | N-04 | P7 | T |
| REQ-VAL-05 | Fewer than 8 open prime hours, or fewer than two separate 4-hour open slots, shall be errors. Open slots partly outside prime hours shall be warnings. | N-04 | P10, P11 | T |
| REQ-VAL-06 | An open slot in the seminar time shall be an error unless the resource is listed as agreed, then a warning. | N-04 | P11 | T |
| REQ-VAL-07 | A standing reservation without an end date shall be an error. | N-04 | P17 | T |
| REQ-VAL-08 | The tool shall warn when no review is recorded, when the last is older than 122 days, or when fewer than 3 fell in the last 12 months, and say when the next is due. | N-08 | P16 | T |

### 4.7 Use of a schedule (REQ-CMP)

| ID | Requirement | Needs | Policy | Method |
|----|-------------|-------|--------|--------|
| REQ-CMP-01 | For each block and each complete week in its validity, the tool shall report status, hours used by the holder and by others, utilization and late cancellations. | N-05, N-13 | P8 | T |
| REQ-CMP-02 | A block week shall be *reserved* only if the holder reserved it at least 48 h ahead; otherwise *released* (late or not reserved). | N-05 | P8 | T |
| REQ-CMP-03 | Late cancellations shall be listed, and marked chargeable when no other group used the time. | N-05 | P9 | T |
| REQ-CMP-04 | A group with 2+ chargeable late cancellations within 8 weeks shall be flagged. | N-05 | P9 | T |
| REQ-CMP-05 | A block week overlapped by Maintenance or Outage shall be *suspended* and a holiday shall be *holiday*; neither counts toward P8, P9 or P15. | N-07 | P14 | T |
| REQ-CMP-06 | A group under-using its blocks for 4 consecutive weeks shall be flagged. | N-06 | P15 | T |
| REQ-CMP-07 | A power-user group under-using for 3 consecutive weeks while open slots were highly booked shall be flagged. | N-06 | P15 | T |
| REQ-CMP-08 | Open-slot reservations made more than 14 days ahead, or more than 48 h ahead by a power-user group, shall be listed; open-slot utilization shall be reported per week. | N-05 | P12, P10 | T |
| REQ-CMP-09 | Slots shall apply only between their valid_from and valid_to dates. | N-04 | P17 | T |

### 4.8 Outputs and interface (REQ-OUT, REQ-UI)

| ID | Requirement | Needs | Policy | Method |
|----|-------------|-------|--------|--------|
| REQ-OUT-01 | Each analysis, plan and use report shall be downloadable as an Excel workbook (with an *About* sheet stating the period and rules) and CSV files. | N-11, N-13 | P5 | T |
| REQ-UI-01 | A command line shall offer `analyze`, `plan`, `validate`, `comply` and `gui`; `validate` and `plan` exit with 1 when a rule is broken, every command with 2 on a data or file error. | N-12 | — | T |
| REQ-UI-02 | A browser interface shall show instruments (with a weekly chart and the threshold), power users, the starting plan, schedule checks, schedule use and the rules in force. | N-12 | — | T, D |
| REQ-UI-03 | The interface shall be drawn by one function (`blocksched.gui.render`) so that it can be shown as a tab of the reporting tool. | N-09, N-12 | — | I |

### 4.9 Non-functional (REQ-NFR)

| ID | Requirement | Needs | Method |
|----|-------------|-------|--------|
| REQ-NFR-01 | The tool shall never write to the reporting database. | N-09 | I, T |
| REQ-NFR-02 | An analysis of 5 years of reservations (≈ 50,000) shall take under 30 s on a staff PC. | N-12 | A |
| REQ-NFR-03 | The browser interface shall listen only on 127.0.0.1; data stays on the PC. | N-09 | I |
| REQ-NFR-04 | The automated tests shall run on every push (GitHub Actions) and use fake data only. | N-13 | I |
