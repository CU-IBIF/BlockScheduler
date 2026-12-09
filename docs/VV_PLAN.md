# Verification and validation plan: block scheduler (`blocksched`)

Status: draft · Version 0.1 · 2026-12-09 · Requirements: [REQUIREMENTS.md](REQUIREMENTS.md) ·
Matrix: [traceability.csv](traceability.csv)

**Verification** asks *did we build it right?*: does the tool do what each requirement says, exactly at the
policy's boundaries? **Validation** asks *did we build the right thing?*: on the cores' real reservations, do core
staff agree with which instruments, labs and users it names, and is the starting plan usable?

## 1. Approach

| Level | What | Who | Where | When |
|-------|------|-----|-------|------|
| Unit and system tests (T) | Each requirement, on small synthetic databases with known answers, including each rule's boundary (exactly 20 h, exactly 16 h, 4 vs 5 weeks, 47 vs 48 h, ...). | Developer | `tests/`, GitHub Actions on every push | Continuous |
| Integration test (T) | The tool reads a database built by the real rrdb from rrdb's own test fixtures. | Developer | `tests/test_rrdb_integration.py` (runs where rrdb is installed) | Each release; whenever rrdb's schema version changes |
| Traceability check (T) | Every requirement is in the matrix, and every test the matrix names exists. | Developer | `tests/test_traceability.py` | Continuous |
| Inspection (I) | Items in section 3. | Reviewer | Code review | Each release |
| Analysis (A) | Performance (section 4). | Developer | Scripted run | Each release |
| Validation / UAT (D) | Section 5, on real data, by core staff. | Core manager + staff | Staff PC with the production rrdb database | Before first use; then each term |

Test data is synthetic only (`tests/synth.py`): fake labs (*Lab A* … *Lab E*), fake users. **Real reservation
data never goes into the repository** (`data/` and `output/` are git-ignored).

## 2. Verification by test

Run all tests: `pip install -e ".[dev,gui]"` then `pytest -q`. The matrix ([traceability.csv](traceability.csv))
maps each requirement to its tests. Summary of what the tests establish:

| Area | Boundary cases covered |
|------|------------------------|
| Prime hours | Clipped to Mon–Fri 08–17; a booking over a weekend is split by week; holidays have none; slot prime hours for blocks extending before/after prime time. |
| Instrument threshold (P4) | 20.0 h/wk for 4 weeks does **not** qualify, 20.5+ does; 3 weeks above + a gap does not; current vs earlier runs; out-of-prime time ignored. |
| Power users (P1) | 16.0 h on one resource does not qualify, 16.5 does; 24.0 combined does not, 24.5 does; 4 qualifying weeks not enough, 5 are; 14 weeks = long-term; group qualifies while neither member does; co-owner credited in full; out-of-scope core (electrophysiology) ignored. |
| Data | Missing/foreign database refused; cross-month duplicate counted once; deleted and maintenance reservations not demand; resources not in Access left out; reservations without PI grouped by fund-org. |
| Planner | Demo semester gives the expected blocks at each lab's habitual times, open slots where light users book and outside the seminar; oversubscription scales targets and still passes every rule; quiet resource keeps all time open. |
| Schedule checks | Overlap (with and without overlapping validity), 5-h block, 06:00–12:00 extended block allowed, 12:00–21:00 refused, touching blocks of one group, full day with/without consensus, open time too short / one piece / in seminar / seminar agreed, standing without end date, CSV round trip and bad rows, review cadence. |
| Schedule use | Reserved exactly 48 h ahead vs 47 h; not reserved and taken by another group; late cancellation chargeable vs covered vs early; 2 late cancellations in 8 weeks flagged; maintenance suspension; holiday; 4 weeks under-use flagged, 3 not; power user 3 weeks flagged only when open slots ≥ 75 % booked; open slot 15 days ahead and power user 50 h ahead listed, 10 days ahead by others not; validity dates. |
| Interfaces | CLI end to end (files, sheets, exit codes 0/1/2); GUI renders each tab on the demo data and reports a missing database (Streamlit AppTest). |

Pass criterion: all tests pass on the release commit (CI green). A failing test blocks the release.

## 3. Verification by inspection

| ID | Item | Requirement | Check |
|----|------|-------------|-------|
| **IR-01** | The database is opened only with `duckdb.connect(..., read_only=True)` and no statement writes. | REQ-NFR-01 | `grep -n "connect(" src/blocksched` shows only `read_only=True`; the only SQL is `RESERVATIONS_SQL` and the schema check. |
| **IR-02** | The whole interface is drawn by `render(db_path, rules_path, key)`, with widget keys prefixed by `key`, so a host app can embed it. | REQ-UI-03 | Code review of `gui.py`. |
| **IR-03** | `blocksched gui` starts Streamlit with `--server.address 127.0.0.1`. | REQ-NFR-03 | Code review of `cli.py`. |
| **IR-04** | CI runs `pytest` on every push and the fixtures are synthetic. | REQ-NFR-04 | `.github/workflows/ci.yml`, `tests/synth.py`. |
| IR-05 | Every policy number is in `default_rules.yaml` with its clause, and nowhere hard-coded. | REQ-CFG-01 | Review rules file vs REQUIREMENTS section 2. |

## 4. Verification by analysis

| ID | Item | Result |
|----|------|--------|
| **AN-01** | Analysis + three plans on 50,000 synthetic reservations over 5 years (4 resources, 40 labs, 200 users). | 1.5 s on the development container (requirement: < 30 s). Re-measure on a staff PC during UAT-01. |

## 5. Validation (user acceptance tests)

Run by the core manager with staff, on the production rrdb database (built as usual for invoicing), following the
[user manual](USER_MANUAL.md). Record results in the UAT log (section 7).

**Entry criteria:** CI green; rrdb database built with the latest exports and no blocking data checks (unmatched
resources, unresolved PIs) for the period; the interpretations marked ☐ in REQUIREMENTS section 3 confirmed or
changed in the rules file (in particular D-15, the seminar time).

| ID | Test | Steps | Acceptance |
|----|------|-------|------------|
| **UAT-01** | Instruments, last 6 months | GUI, *Instruments* tab, period = last 26 weeks. | Every imaging instrument the staff consider heavily booked appears; none outside IBIF / THC AVT Imaging appears. The staff's expectation of which instruments are "over" matches the status column, or the difference is explained by data (e.g. a wrong resource core in Access). |
| **UAT-02** | Hand check of one week | Pick one instrument and one week. In the reservation software, add up prime-hour bookings by hand (status Created, ignoring maintenance). Compare with *Instrument weeks*. | Equal to within 0.1 h. Repeat for one lab's hours on that instrument (*Power user weeks*) and one user's. |
| **UAT-03** | Power users | *Power users* tab, last 26 weeks, then last 52 weeks. | The labs staff know as heavy users are listed with plausible runs; for each listed lab staff can name the users/projects behind it. Any surprise is traced to reservations (the detail CSV) and is either correct or a data fix in rrdb. |
| **UAT-04** | Starting plan | *Starting plan* tab for each instrument meeting the threshold. Download the CSV. | The blocks fall at times the groups actually use; at least 8 open prime hours in two 4-h slots, not in the seminar; the plan passes its own check. Staff judge it a reasonable basis to discuss with the groups (P5). |
| **UAT-05** | Edited schedule | Edit the plan in Excel as it would really be agreed (move a block, add a standing reservation, record consensus for any full day). *Check a schedule*. | Each rule break introduced on purpose (5-h block, open slot in seminar, standing without end date) is reported with the right clause; the final agreed schedule has no errors. |
| **UAT-06** | Historical replay of schedule use | Take an existing informal schedule (or the UAT-05 schedule) and run *Schedule use* over a past term. | Staff agree with a sample of 10 block weeks: reserved/released status, late cancellations (checked against the reservation software's deleted bookings) and the under-use flags. |
| **UAT-07** | Pilot | Use the tool for one term on one instrument: weekly *Schedule use* check, review at mid-term. | Staff can do the weekly check in under 15 minutes; no flag acted on turns out wrong; the manager is willing to cite the tool's output to a lab. |

**Exit criteria:** UAT-01 to UAT-06 accepted; every defect found is fixed or recorded as an accepted limitation;
the decisions in REQUIREMENTS section 3 are signed off. UAT-07 decides whether the block schedule is extended to
other instruments.

## 6. Defects and changes

- A wrong number traced to **data** (resource core, unresolved PI, wrong fund-org) is fixed in rrdb (Access tables,
  reference registers, fund-org corrections), not in this tool.
- A wrong number traced to an **interpretation** is fixed in the rules file and recorded in REQUIREMENTS section 3.
- A wrong number traced to the **program** is a defect: add a failing test reproducing it (with fake data), fix it,
  and add the test to the traceability matrix.
- When rrdb bumps its `SCHEMA_VERSION`, run `pytest tests/test_rrdb_integration.py` against the new rrdb before
  using the new release with this tool.

## 7. UAT log (template)

| Test | Date | Tester | Data (database build date, period) | Result (pass / fail / pass with notes) | Notes / defects |
|------|------|--------|------------------------------------|----------------------------------------|-----------------|
| UAT-01 | | | | | |
| UAT-02 | | | | | |
| UAT-03 | | | | | |
| UAT-04 | | | | | |
| UAT-05 | | | | | |
| UAT-06 | | | | | |
| UAT-07 | | | | | |
