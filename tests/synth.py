"""Synthetic reporting databases with the rrdb `core` tables blocksched reads (fake data only)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb

# name -> (RUID, affiliation(s), core label, category)
RESOURCES = {
    "Confocal Microscope": ("CONF1", "IBIF", "IBIF Imaging", "Microscope"),
    "Widefield Microscope": ("WIDE1", "THC_AVT", "THC AVT Imaging", "Microscope"),
    "Lightsheet Microscope": ("LSM1", "THC_AVT, IBIF", "THC AVT Imaging", "Microscope"),
    "ABR System": ("ABR1", "THC_AVT", "THC AVT Electrophysiology", "Electrophysiology"),
}


@dataclass
class Booking:
    resource: str
    begin: datetime
    end: datetime
    pi: str | None = "Lab A"
    user: str = "Ann User"
    status: str = "created"
    created: datetime | None = None          # default: 7 days before begin
    modified: datetime | None = None
    fund_org: str = "123456-123456-100"
    co_owners: list[str] = field(default_factory=list)
    copies: int = 1                          # rrdb's second copy of a reservation spanning two billing months


def at(d: date, hour: float) -> datetime:
    return datetime.combine(d, datetime.min.time()) + timedelta(hours=hour)


def make_db(path: Path, bookings: list[Booking]) -> Path:
    path.unlink(missing_ok=True)
    con = duckdb.connect(str(path))
    con.execute("CREATE SCHEMA core")
    con.execute("CREATE TABLE core.dim_resource (resource_key BIGINT, resource_name VARCHAR)")
    con.execute("CREATE TABLE core.dim_resource_unit (ruid VARCHAR, resource_name VARCHAR, label VARCHAR, category VARCHAR, "
                "affiliation VARCHAR)")
    con.execute("CREATE TABLE core.bridge_resource_affiliation (ruid VARCHAR, affiliation VARCHAR)")
    con.execute("CREATE TABLE core.dim_pi (pi_key BIGINT, pi_name VARCHAR)")
    con.execute("CREATE TABLE core.dim_user (user_key BIGINT, full_name VARCHAR)")
    con.execute("""CREATE TABLE core.fact_reservation (reservation_key BIGINT, reservation_id VARCHAR,
        reference_number VARCHAR, resource_key BIGINT, user_key BIGINT, pi_key BIGINT, begin_ts TIMESTAMP,
        end_ts TIMESTAMP, hours DECIMAL(18,4), status VARCHAR, is_usage BOOLEAN, created_ts TIMESTAMP,
        last_modified_ts TIMESTAMP, fund_org_raw VARCHAR, fund_org_class VARCHAR)""")
    con.execute("CREATE TABLE core.bridge_reservation_person (reservation_key BIGINT, user_key BIGINT, role VARCHAR)")
    con.execute("CREATE TABLE core.reservation_unit (reservation_key BIGINT, ruid VARCHAR)")
    res_keys = {}
    for i, (name, (ruid, affs, label, cat)) in enumerate(RESOURCES.items(), start=1):
        res_keys[name] = i
        con.execute("INSERT INTO core.dim_resource VALUES (?, ?)", [i, name])
        con.execute("INSERT INTO core.dim_resource_unit VALUES (?, ?, ?, ?, ?)", [ruid, name, label, cat, affs])
        for a in affs.split(","):
            con.execute("INSERT INTO core.bridge_resource_affiliation VALUES (?, ?)", [ruid, a.strip()])
    pis: dict[str, int] = {}
    users: dict[str, int] = {}

    def key(table: dict, name: str, sql: str) -> int:
        if name not in table:
            table[name] = len(table) + 1
            con.execute(sql, [table[name], name])
        return table[name]

    k = 0
    for n, b in enumerate(bookings, start=1):
        if b.resource not in res_keys:            # a resource not in the Access Resources table
            res_keys[b.resource] = len(res_keys) + 1
            con.execute("INSERT INTO core.dim_resource VALUES (?, ?)", [res_keys[b.resource], b.resource])
        pi_key = key(pis, b.pi, "INSERT INTO core.dim_pi VALUES (?, ?)") if b.pi else None
        owner = key(users, b.user, "INSERT INTO core.dim_user VALUES (?, ?)")
        cos = [key(users, u, "INSERT INTO core.dim_user VALUES (?, ?)") for u in b.co_owners]
        internal = b.fund_org.split()[0].lower() in ("maintenance", "outage", "training", "development")
        for copy in range(b.copies):
            k += 1
            con.execute("INSERT INTO core.fact_reservation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        [k, f"R{n}-{copy}", f"R{n}", res_keys[b.resource], owner, pi_key, b.begin, b.end,
                         (b.end - b.begin).total_seconds() / 3600, b.status, b.status == "created",
                         b.created or b.begin - timedelta(days=7), b.modified or b.created or b.begin - timedelta(days=7),
                         b.fund_org, "internal" if internal else "billable"])
            con.execute("INSERT INTO core.bridge_reservation_person VALUES (?, ?, 'owner')", [k, owner])
            for c in cos:
                con.execute("INSERT INTO core.bridge_reservation_person VALUES (?, ?, 'co_owner')", [k, c])
            if b.resource in RESOURCES:
                con.execute("INSERT INTO core.reservation_unit VALUES (?, ?)", [k, RESOURCES[b.resource][0]])
    con.close()
    return path


def weekly(resource: str, first_monday: date, weeks: int, day: int, start: float, hours: float, **kw) -> list[Booking]:
    """The same booking every week: weekday `day` (0 = Monday) from `start` o'clock for `hours`."""
    out = []
    for w in range(weeks):
        d = first_monday + timedelta(weeks=w, days=day)
        out.append(Booking(resource, at(d, start), at(d, start + hours), **kw))
    return out


MONDAY = date(2026, 9, 7)      # first week of the demo semester


def semester(weeks: int = 12) -> list[Booking]:
    """A demo semester: the confocal is busy (two heavy labs, several light ones); the widefield is not."""
    b: list[Booking] = []
    conf = "Confocal Microscope"
    for day in (1, 3):                                 # Lab A: Tue and Thu mornings, 4 h each, plus Fri 13-17
        b += weekly(conf, MONDAY, weeks, day, 8, 4, pi="Lab A", user="Ann User")
    b += weekly(conf, MONDAY, weeks, 4, 13, 4, pi="Lab A", user="Al Postdoc")
    b += weekly(conf, MONDAY, weeks, 0, 9, 4, pi="Lab B", user="Bea User")       # Lab B: Mon 9-13, Wed 13-17
    b += weekly(conf, MONDAY, weeks, 2, 13, 4, pi="Lab B", user="Bea User")
    b += weekly(conf, MONDAY, weeks, 1, 14, 2, pi="Lab C", user="Cy User")      # light users
    b += weekly(conf, MONDAY, weeks, 3, 14, 2, pi="Lab D", user="Di User")
    b += weekly(conf, MONDAY, weeks, 0, 18, 6, pi="Lab A", user="Ann User")      # evenings: not prime
    # Lab A also uses the lightsheet heavily (combined hours), and the ABR system (out of scope).
    b += weekly("Lightsheet Microscope", MONDAY, weeks, 2, 8, 4, pi="Lab A", user="Ann User")
    b += weekly("ABR System", MONDAY, weeks, 4, 8, 8, pi="Lab E", user="Ed User")
    b += weekly("Widefield Microscope", MONDAY, weeks, 0, 9, 3, pi="Lab C", user="Cy User")
    b += weekly(conf, MONDAY, weeks, 4, 8, 2, pi=None, user="Staff", fund_org="Maintenance")   # staff time
    return b
