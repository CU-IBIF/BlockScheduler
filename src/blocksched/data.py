"""Reservations from the Reservation Reporting Database (rrdb), read-only.

The data contract (docs/IMPLEMENTATION_PLAN.md section 4) is the set of rrdb `core` tables and columns used in
RESERVATIONS_SQL. The database is opened read-only, so the reporting tool's data is never changed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import duckdb

from .rules import Rules

REQUIRED_TABLES = {
    "fact_reservation": {"reservation_key", "reference_number", "resource_key", "pi_key", "begin_ts", "end_ts",
                         "status", "created_ts", "last_modified_ts", "fund_org_raw", "fund_org_class"},
    "dim_resource": {"resource_key", "resource_name"},
    "dim_pi": {"pi_key", "pi_name"},
    "dim_user": {"user_key", "full_name"},
    "bridge_reservation_person": {"reservation_key", "user_key", "role"},
    "reservation_unit": {"reservation_key", "ruid"},
    "dim_resource_unit": {"ruid", "label", "category"},
    "bridge_resource_affiliation": {"ruid", "affiliation"},
}

# One row per booking. rrdb keeps a second copy of a reservation that spans two billing months (same Reference
# Number, Resource and Begin), so rows are grouped on those: the time is counted once.
RESERVATIONS_SQL = """
WITH f AS (
    SELECT reference_number, resource_key, begin_ts,
           min(reservation_key) AS reservation_key, list(reservation_key) AS keys
    FROM core.fact_reservation
    WHERE begin_ts IS NOT NULL AND end_ts IS NOT NULL
    GROUP BY ALL
),
people AS (
    SELECT f.reservation_key, list(DISTINCT u.full_name ORDER BY u.full_name) AS users
    FROM f, unnest(f.keys) AS k(key)
    JOIN core.bridge_reservation_person AS b ON b.reservation_key = k.key
    JOIN core.dim_user AS u USING (user_key)
    WHERE b.role IN ('owner', 'co_owner')
    GROUP BY f.reservation_key
),
unit AS (
    SELECT ru.reservation_key,
           any_value(u.label) AS core, any_value(u.category) AS category,
           list(DISTINCT a.affiliation) FILTER (WHERE a.affiliation IS NOT NULL) AS affiliations
    FROM core.reservation_unit AS ru
    JOIN core.dim_resource_unit AS u USING (ruid)
    LEFT JOIN core.bridge_resource_affiliation AS a USING (ruid)
    GROUP BY ru.reservation_key
)
SELECT r.reservation_key, r.reference_number, res.resource_name, r.begin_ts, r.end_ts, r.status,
       r.created_ts, r.last_modified_ts, r.fund_org_raw, r.fund_org_class,
       pi.pi_name, owner.full_name AS owner_name, coalesce(people.users, []) AS users,
       unit.core, unit.category, coalesce(unit.affiliations, []) AS affiliations,
       unit.reservation_key IS NOT NULL AS in_access
FROM f
JOIN core.fact_reservation AS r ON r.reservation_key = f.reservation_key
JOIN core.dim_resource AS res ON res.resource_key = r.resource_key
LEFT JOIN core.dim_pi AS pi ON pi.pi_key = r.pi_key
LEFT JOIN core.dim_user AS owner ON owner.user_key = r.user_key
LEFT JOIN people ON people.reservation_key = f.reservation_key
LEFT JOIN unit ON unit.reservation_key = f.reservation_key
WHERE (CAST(? AS DATE) IS NULL OR r.end_ts >= CAST(? AS DATE))
  AND (CAST(? AS DATE) IS NULL OR r.begin_ts < CAST(? AS DATE) + INTERVAL 1 DAY)
ORDER BY r.begin_ts, r.reservation_key
"""


class DataError(ValueError):
    """The database can't be used, with a message for the user."""


@dataclass
class Reservation:
    key: int
    reference: str
    resource: str
    begin: datetime
    end: datetime
    status: str                       # created / deleted (rrdb)
    created: datetime | None
    modified: datetime | None         # for a deleted reservation: when it was deleted (closest available)
    fund_org: str | None
    fund_org_class: str | None
    pi: str | None
    owner: str | None
    users: list[str] = field(default_factory=list)      # owner and co-owners (each counts the full time)
    core: str | None = None
    category: str | None = None
    affiliations: list[str] = field(default_factory=list)
    in_access: bool = True

    @property
    def group(self) -> str:
        """The research group (lab): the PI the reservation's fund-org belongs to (rrdb's authoritative PI)."""
        return self.pi or f"(no PI: fund-org {self.fund_org or 'blank'})"

    @property
    def hours(self) -> float:
        return max((self.end - self.begin).total_seconds() / 3600, 0.0)

    @property
    def people(self) -> list[str]:
        return self.users or ([self.owner] if self.owner else [])


def name_key(text: str | None) -> str:
    return "".join(str(text or "").lower().split()).replace("_", "")


def check_database(con: duckdb.DuckDBPyConnection) -> None:
    rows = con.execute("SELECT table_name, column_name FROM information_schema.columns "
                       "WHERE table_schema = 'core'").fetchall()
    have: dict[str, set[str]] = {}
    for table, column in rows:
        have.setdefault(table, set()).add(column)
    problems = [f"core.{t} lacks {', '.join(sorted(cols - have.get(t, set())))}" if t in have else f"no core.{t}"
                for t, cols in REQUIRED_TABLES.items() if not cols <= have.get(t, set())]
    if problems:
        raise DataError("not a usable reservation reporting database (build it with rrdb first): "
                        + "; ".join(problems))


def load_reservations(db_path: Path | str, start: date | None = None, end: date | None = None) -> list[Reservation]:
    """Every reservation (created and deleted) that overlaps [start, end], from an rrdb database."""
    if not Path(db_path).exists():
        raise DataError(f"no database at {db_path}")
    try:
        with duckdb.connect(str(db_path), read_only=True) as con:
            check_database(con)
            rows = con.execute(RESERVATIONS_SQL, [start, start, end, end]).fetchall()
    except duckdb.Error as exc:
        raise DataError(f"can't read {db_path}: {str(exc).splitlines()[0]}") from exc
    return [Reservation(key=r[0], reference=r[1], resource=r[2], begin=r[3], end=r[4], status=r[5],
                        created=r[6], modified=r[7], fund_org=r[8], fund_org_class=r[9], pi=r[10], owner=r[11],
                        users=list(r[12] or []), core=r[13], category=r[14], affiliations=list(r[15] or []),
                        in_access=bool(r[16]))
            for r in rows]


def in_scope(r: Reservation, rules: Rules) -> bool:
    """Whether the reservation's resource is one of the imaging resources covered (rules: scope)."""
    scope = rules["scope"]
    if not r.in_access:
        return bool(scope.get("include_resources_not_in_access"))
    wanted = {name_key(n) for n in scope.get("cores") or []}
    if wanted and not ({name_key(r.core)} | {name_key(a) for a in r.affiliations}) & wanted:
        return False
    categories = {name_key(c) for c in scope.get("categories") or []}
    return not categories or name_key(r.category) in categories


def keyword_match(fund_org: str | None, keywords) -> bool:
    return name_key(fund_org) in {name_key(k) for k in keywords or []}


def is_demand(r: Reservation, rules: Rules) -> bool:
    """Counts as user demand: a counted status and not core-staff time (maintenance, outage, ...)."""
    return (r.status in rules["demand"]["statuses"]
            and not keyword_match(r.fund_org, rules["scope"].get("exclude_fund_org_keywords")))


def demand_reservations(reservations: list[Reservation], rules: Rules) -> list[Reservation]:
    return [r for r in reservations if in_scope(r, rules) and is_demand(r, rules)]
