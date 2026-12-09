# Block Scheduler (IBIF / THC AVT Imaging)

Applies the imaging cores' **Block Scheduling & Power Users** policy to historical reservation data. It reads the
database built by the [Reservation Reporting Database](https://github.com/CU-IBIF/ReservationReportingDatabase)
(rrdb), read-only, so it works from the same reservations, resources and PIs as invoicing.

- **Instruments:** which imaging resources exceed 20 prime hours of demand a week for 4+ consecutive weeks (P4).
- **Power users:** which labs (PIs) and users exceed 16 h on one resource or 24 h in all, weekly, for more than a
  month; short- or long-term, current or past (P1).
- **Starting plan:** a proposed weekly block schedule for an instrument, from each lab's actual use, keeping two
  separate 4-hour open slots outside the seminar time (P2, P6, P7, P10, P11).
- **Schedule check:** any schedule CSV checked against the rules (P6, P7, P10, P11, P16, P17).
- **Schedule use:** the 48-Hour Rule, late cancellations, under-use, maintenance suspensions and open-slot booking
  limits (P8, P9, P12, P14, P15).

## Documents

| Document | Contents |
|----------|----------|
| [docs/NEEDS.md](docs/NEEDS.md) | Stakeholders and needs |
| [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) | The policy (P1–P17), interpretations to confirm (D-01–D-22), requirements |
| [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md) | Architecture, data contract with rrdb, algorithms, phases, the procedure from historical data to a first schedule |
| [docs/VV_PLAN.md](docs/VV_PLAN.md) | Verification (tests, inspection, analysis) and validation (UAT with core staff) |
| [docs/traceability.csv](docs/traceability.csv) | Requirement → policy clause → need → test |
| [docs/USER_MANUAL.md](docs/USER_MANUAL.md) | How to use it |

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[gui]"
blocksched gui --db /path/to/rrdb/data/rrdb.duckdb
```

Command line:

```bash
blocksched analyze --db data/rrdb.duckdb --from 2026-06-01 --to 2026-11-29
blocksched plan    --db data/rrdb.duckdb --to 2026-11-29
blocksched validate output/blocksched/plan_2026-11-29.csv
blocksched comply  --db data/rrdb.duckdb schedule.csv --from 2027-01-18 --to 2027-03-14
```

The policy's numbers are settings: copy `config/rules.yaml`, change it, and pass `--rules`. **Before first use, set
the departmental seminar time and the holidays** (manual section 6).

## Development

```bash
pip install -e ".[dev,gui]"
pytest -q
```

Tests use synthetic databases (`tests/synth.py`) with the rrdb tables the tool reads. With rrdb installed
(`pip install -e ../ReservationReportingDatabase`), `tests/test_rrdb_integration.py` also checks a real rrdb build.
`tests/test_traceability.py` keeps the requirements, the matrix and the tests in step: a new requirement needs a row
in `docs/traceability.csv` and a test. Never commit real data: `data/` and `output/` are git-ignored.
