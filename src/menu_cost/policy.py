"""The local policy: cost method, food cost targets, tolerances and the story finder.

Every number here is an example a made-up restaurant might choose. None comes from a standard,
and a record outside one of them is a finding to review, not a conclusion. This is not
accounting advice.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

from menu_cost.model import CATEGORIES
from menu_cost.values import ValueParseError, parse_qty

POLICY_TOML = """\
# menu-cost policy. These are LOCAL POLICY EXAMPLES for Synthetic Bistro (fictional).
# Every number is a choice a kitchen manager might make, not a standard, and not accounting
# advice. Check your own menu and suppliers, then edit these.

[policy]
name = "Example food cost review policy"
# How an ingredient is priced on a date. "latest": the unit price of the most recent invoice
# line on or before that date. "weighted_average": every invoice line in the average_days days
# up to that date, weighted by the quantity bought (the latest line when none is that recent).
cost_method = "latest"
average_days = 28
# An invoice unit price more than this percent above the ingredient's previous invoice line
# (MC004).
price_jump_pct = 15
# An ingredient-period is over or under when actual usage less theoretical usage less logged
# waste is more than this percent of theoretical usage.
variance_tolerance_pct = 5
# Menu engineering: an item is popular when its share of its category's sales is at least this
# percent of an even share (the common 70% rule).
popularity_pct = 70
# MC010: a menu item recipe line asking for more of one ingredient per portion than this, by
# ingredient category, for ingredients counted by weight or volume, and more than
# portion_max_each for ingredients counted by the piece.
portion_max_each = 6
# Story finder: the ingredient whose unit price rose most, by at least story_min_rise_pct,
# first count date against the last; and the counted ingredient whose unexplained variance was
# over tolerance in at least story_min_period_share percent of its periods (and at least
# story_min_periods periods).
story_min_rise_pct = 15
story_min_period_share = 75
story_min_periods = 4

# Target food cost percent (plate cost over menu price) by menu category.
[targets]
starter = 28
main = 32
dessert = 26
drink = 22

[portion_max]
protein = "450 g"
produce = "400 g"
dairy = "250 g"
dry = "350 g"
beverage = "500 ml"
"""

METHODS = ("latest", "weighted_average")


class PolicyError(ValueError):
    """The policy file is unreadable or inconsistent."""


@dataclass(frozen=True)
class Policy:
    name: str
    cost_method: str
    average_days: int
    price_jump_pct: float
    variance_tolerance_pct: float
    popularity_pct: float
    portion_max_each: int
    story_min_rise_pct: float
    story_min_period_share: float
    story_min_periods: int
    targets: dict[str, float]
    portion_max: dict[str, tuple[Fraction, str]]

    def target(self, category: str) -> float | None:
        return self.targets.get(category)


def _num(t: dict[str, Any], key: str, default: float, lo: float = 0.0,
         hi: float | None = None, where: str = "policy") -> float:
    v = t.get(key, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v < lo or (
            hi is not None and v > hi):
        top = f" and at most {hi:g}" if hi is not None else ""
        raise PolicyError(f"{where}.{key} must be a number of at least {lo:g}{top}")
    return float(v)


def _int(t: dict[str, Any], key: str, default: int, lo: int = 1) -> int:
    v = t.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int) or v < lo:
        raise PolicyError(f"policy.{key} must be a whole number of at least {lo}")
    return v


def _portion(key: str, v: Any) -> tuple[Fraction, str]:
    if not isinstance(v, str) or len(v.split()) != 2:
        raise PolicyError(f"portion_max.{key} must be text like \"450 g\"")
    amount, unit = v.split()
    if unit not in ("g", "ml"):
        raise PolicyError(f"portion_max.{key} must be in g or ml")
    try:
        q = parse_qty(amount)
    except ValueParseError as e:
        raise PolicyError(f"portion_max.{key}: {e}") from e
    if q <= 0:
        raise PolicyError(f"portion_max.{key} must be more than zero")
    return q, unit


def parse_policy(data: dict[str, Any]) -> Policy:
    pol = data.get("policy", {})
    tg = data.get("targets", {"starter": 28, "main": 32, "dessert": 26, "drink": 22})
    pm = data.get("portion_max", {"protein": "450 g", "produce": "400 g", "dairy": "250 g",
                                  "dry": "350 g", "beverage": "500 ml"})
    for name, t in (("[policy]", pol), ("[targets]", tg), ("[portion_max]", pm)):
        if not isinstance(t, dict):
            raise PolicyError(f"{name} must be a table")
    method = pol.get("cost_method", "latest")
    if method not in METHODS:
        raise PolicyError("policy.cost_method must be one of " + ", ".join(METHODS))
    if not tg:
        raise PolicyError("[targets] needs at least one menu category")
    targets = {str(k): _num(tg, k, 0, 1, 100, "targets") for k in tg}
    unknown = sorted(set(pm) - set(CATEGORIES))
    if unknown:
        raise PolicyError("portion_max has unknown categories: " + ", ".join(unknown))
    return Policy(
        name=str(pol.get("name", "local policy")),
        cost_method=method,
        average_days=_int(pol, "average_days", 28),
        price_jump_pct=_num(pol, "price_jump_pct", 15, 0.1, 1000),
        variance_tolerance_pct=_num(pol, "variance_tolerance_pct", 5, 0, 100),
        popularity_pct=_num(pol, "popularity_pct", 70, 1, 100),
        portion_max_each=_int(pol, "portion_max_each", 6),
        story_min_rise_pct=_num(pol, "story_min_rise_pct", 15, 0.1, 1000),
        story_min_period_share=_num(pol, "story_min_period_share", 75, 1, 100),
        story_min_periods=_int(pol, "story_min_periods", 4),
        targets=targets,
        portion_max={k: _portion(k, v) for k, v in pm.items()})


def load_policy_text(text: str) -> Policy:
    try:
        return parse_policy(tomllib.loads(text))
    except tomllib.TOMLDecodeError as e:
        raise PolicyError(f"policy is not valid TOML: {e}") from e


def load_policy(path: str | Path | None) -> Policy:
    if path is None:
        return default_policy()
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as e:
        raise PolicyError(f"cannot read policy {path}: {e}") from e
    return load_policy_text(text)


def default_policy() -> Policy:
    return load_policy_text(POLICY_TOML)
