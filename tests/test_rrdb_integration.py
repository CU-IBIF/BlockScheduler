"""Against a database built by the reporting tool itself (runs only where rrdb is installed) (REQ-DAT-01)."""
import shutil
from datetime import date
from pathlib import Path

import pytest

rrdb = pytest.importorskip("rrdb")

from blocksched.analysis import analyse  # noqa: E402
from blocksched.data import load_reservations  # noqa: E402


def rrdb_fixtures() -> Path:
    root = Path(rrdb.__file__).resolve().parents[2] / "tests" / "fixtures"
    if not (root / "access").exists():
        pytest.skip("rrdb is installed without its test fixtures")
    return root


def test_reads_an_rrdb_build(tmp_path, rules):
    from rrdb.build import build
    from rrdb.config import DEFAULT_CONFIG_DIR, load_config
    from rrdb.extract import booking_files
    fixtures = rrdb_fixtures()
    config = tmp_path / "config"
    shutil.copytree(DEFAULT_CONFIG_DIR, config)
    db = tmp_path / "rrdb.duckdb"
    build(db, fixtures / "access", booking_files([fixtures / "booking"]), load_config(config))
    reservations = load_reservations(db)
    assert reservations and all(r.end >= r.begin for r in reservations)
    keys = [(r.reference, r.resource, r.begin) for r in reservations]
    assert len(keys) == len(set(keys))                        # cross-month copies are counted once
    a = analyse(reservations, date(2026, 1, 1), date(2026, 12, 31), rules)
    assert {r.resource for r in a.reservations} <= {r.resource for r in reservations}
    assert not [r for r in a.reservations if r.core == "THC AVT Electrophysiology"]
