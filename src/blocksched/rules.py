"""The block-scheduling rules (policy numbers as settings), read from YAML over the built-in defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, time
from pathlib import Path
from typing import Any

import yaml

DEFAULT_RULES_FILE = Path(__file__).with_name("default_rules.yaml")
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


class RulesError(ValueError):
    """A rules file that can't be used, with a message for the user."""


def merge(defaults: Any, override: Any) -> Any:
    """`override` with anything it lacks taken from `defaults` (nested mappings merged, lists replaced)."""
    if not isinstance(defaults, dict) or not isinstance(override, dict):
        return defaults if override is None else override
    out = dict(defaults)
    for key, value in override.items():
        out[key] = merge(defaults.get(key), value)
    return out


def parse_time(text: str | time) -> time:
    if isinstance(text, time):
        return text
    try:
        hours, minutes = str(text).strip().split(":")
        return time(int(hours), int(minutes))
    except (ValueError, TypeError) as exc:
        raise RulesError(f"not a time (HH:MM): {text!r}") from exc


def day_index(day: str) -> int:
    key = str(day).strip()[:3].title()
    if key not in DAYS:
        raise RulesError(f"not a day of the week: {day!r}")
    return DAYS.index(key)


@dataclass
class Rules:
    raw: dict

    def __getitem__(self, key: str) -> Any:
        return self.raw[key]

    # --- prime hours ---
    @property
    def prime_days(self) -> set[int]:
        return {day_index(d) for d in self.raw["prime_hours"]["days"]}

    @property
    def prime_start(self) -> time:
        return parse_time(self.raw["prime_hours"]["start"])

    @property
    def prime_end(self) -> time:
        return parse_time(self.raw["prime_hours"]["end"])

    @property
    def holidays(self) -> set[date]:
        return {d if isinstance(d, date) else date.fromisoformat(str(d))
                for d in self.raw["prime_hours"].get("holidays") or []}

    @property
    def prime_hours_per_day(self) -> float:
        s, e = self.prime_start, self.prime_end
        return (e.hour * 60 + e.minute - s.hour * 60 - s.minute) / 60

    @property
    def prime_hours_per_week(self) -> float:
        return self.prime_hours_per_day * len(self.prime_days)

    # --- seminar ---
    @property
    def seminar(self) -> tuple[int, time, time] | None:
        sem = (self.raw.get("open_slots") or {}).get("seminar") or {}
        if not sem.get("day"):
            return None
        return day_index(sem["day"]), parse_time(sem["start"]), parse_time(sem["end"])


def load_rules(path: Path | str | None = None) -> Rules:
    """Rules from `path`, else $BLOCKSCHED_RULES, else the defaults. Settings left out take the default."""
    defaults = yaml.safe_load(DEFAULT_RULES_FILE.read_text(encoding="utf-8"))
    path = path or os.environ.get("BLOCKSCHED_RULES")
    raw = defaults
    if path:
        try:
            override = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as exc:
            raise RulesError(f"can't read rules file {path}: {exc}") from exc
        raw = merge(defaults, override)
    rules = Rules(raw)
    validate_rules(rules)
    return rules


def validate_rules(rules: Rules) -> None:
    """Reject settings that would make the analysis meaningless."""
    if rules.prime_hours_per_day <= 0:
        raise RulesError("prime_hours: end must be after start")
    rules.prime_days, rules.holidays, rules.seminar      # parse (raises RulesError on bad values)
    positive = [("instrument_threshold", "consecutive_weeks"), ("power_user", "min_consecutive_weeks"),
                ("planner", "basis_weeks"), ("planner", "max_block_prime_hours"), ("open_slots", "count")]
    for section, key in positive:
        if not isinstance(rules.raw[section][key], (int, float)) or rules.raw[section][key] <= 0:
            raise RulesError(f"{section}.{key} must be a positive number")
    if rules.raw["power_user"]["hours_basis"] not in ("all", "prime"):
        raise RulesError("power_user.hours_basis must be 'all' or 'prime'")
