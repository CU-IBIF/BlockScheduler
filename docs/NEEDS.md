# Stakeholder needs: block scheduling for the IBIF and THC AVT imaging cores

Status: draft for review by core management · Version 0.1 · 2026-12-09

## 1. Purpose

The imaging cores (IBIF and THC AVT Imaging) have a written policy for **block scheduling and power users**
(reproduced as clauses P1 to P17 in [REQUIREMENTS.md](REQUIREMENTS.md) section 2). The policy is enforced today by
hand, if at all. Applying it fairly needs numbers that nobody has at hand: weekly prime-hour demand per instrument,
weekly hours per user and per lab, runs of consecutive weeks, and, once a schedule exists, whether each block was
reserved 48 hours ahead, cancelled late, or under-used.

All of these numbers can be computed from data the cores already collect. The reservation software's exports and
the Access reference tables are consolidated by the **Reservation Reporting Database** (`rrdb`), which is used every
month for invoicing. The block scheduler reads that database, so it uses the same reservations, the same resources
and core assignments, and the same PI resolution (fund-org → PI) as the invoices and the usage reports.

## 2. Stakeholders

| ID | Stakeholder | Interest |
|----|-------------|----------|
| S1 | Core manager / director (IBIF, THC AVT Imaging) | Decide which instruments go on a block schedule and who gets blocks; defend the decision with data; enforce the rules evenly. |
| S2 | Core staff | Prepare the analysis, post the schedule, run the weekly and term checks, handle maintenance suspensions. |
| S3 | Power-user labs (PIs and their users) | Dependable dedicated time; a clear statement of what they must do to keep it. |
| S4 | Other (non-power) users | Guaranteed access to open prime time (at least 8 h a week), not crowded out by blocks. |
| S5 | School of Medicine core oversight | Evidence that the schedule follows the SOM Core Guidelines (open time, review cadence). |
| S6 | Billing / admin | Late-cancellation charges and administrative fees backed by a record. |
| S7 | Maintainer of the reporting tool | The scheduler must not change or slow the invoicing database, and must keep working when rrdb is upgraded. |

## 3. Needs

| ID | Need | From | Policy |
|----|------|------|--------|
| N-01 | Know, for each imaging instrument, whether demand in prime hours has exceeded the block-schedule threshold, and since when. | S1, S2 | P4 |
| N-02 | Know which users and which labs are power users, whether short- or long-term, and whether they still are. | S1, S3 | P1 |
| N-03 | Get a starting block schedule for an instrument that meets the threshold, based on how each lab actually used it, which keeps the open time the policy requires. | S1, S2, S4 | P2, P6, P7, P10, P11 |
| N-04 | Check any proposed or edited schedule against the rules before it is agreed and posted. | S1, S2, S5 | P6, P7, P10, P11, P17 |
| N-05 | After a schedule is in force, see whether blocks were reserved 48 h ahead, which were released, which were cancelled late (and whether someone else used the time), and which open slots were booked too far ahead. | S2, S6 | P8, P9, P12 |
| N-06 | See which groups under-use their blocks, with the stricter rule for power users when others are waiting. | S1, S4 | P15 |
| N-07 | Leave blocks out of the record while the instrument is down or in maintenance. | S2, S3 | P14 |
| N-08 | Be reminded when a schedule is due for its review (at least 3 a year). | S1, S5 | P16 |
| N-09 | Use the same data as invoicing and usage reports, without re-entering anything and without risk to that data. | S2, S7 | — |
| N-10 | Change the numbers in the policy (thresholds, prime hours, seminar time, holidays) without changing the program. | S1 | all |
| N-11 | Share results as a spreadsheet and the schedule as a file staff can edit in Excel. | S1, S2, S5 | P5 |
| N-12 | Usable by core staff who do not program: a point-and-click screen, with a command line for repeat runs. | S2 | — |
| N-13 | Every number traceable: which reservations, which weeks, which rule. | S1, S3, S6 | — |

## 4. Out of scope (for now)

- Making or cancelling reservations in the reservation software. The scheduler reads exports; staff still enter the
  agreed blocks (and posting, P5) in the reservation software.
- Charging. Chargeable late cancellations are listed for billing to act on; the invoicing tool is not changed.
- Training sessions (P13) and standing reservations (P17) are agreements made by people; the tool records and checks
  them (a standing reservation must have an end date) but does not decide them.
- Instruments outside the IBIF and THC AVT Imaging cores (the scope is a setting, N-10).

## 5. Constraints and assumptions

- The data is the reservation software's booked time (Begin to End). Check-in/out times are not reliable (rrdb
  SOURCE_ANALYSIS), so demand is booked time, not measured use.
- A lab ("research group") is the PI the reservation's fund-org belongs to, as in invoicing. A reservation whose PI
  can't be resolved forms its own group, named after its fund-org, and shows up so that it can be fixed in rrdb.
- Reservation times are US Central local time, as exported.
- Deleted reservations carry a *Last Modified* time; it is taken as the time of cancellation.
