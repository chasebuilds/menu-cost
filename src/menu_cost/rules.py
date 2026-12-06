"""Rule ids: data-quality errors DQ001 and up, review findings MC001 and up.

A data-quality error means a row cannot be read or trusted, so it leaves the analysis. A review
finding is a difference worth a second look on rows that were read fine; those rows stay in
every measure. A finding describes records, never a person.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str  # "error" (data quality) or "review"
    title: str


_ALL = (
    Rule("DQ001", "error", "Unreadable date"),
    Rule("DQ002", "error", "Unknown ingredient"),
    Rule("DQ003", "error", "Unknown menu item"),
    Rule("DQ004", "error", "Unreadable value"),
    Rule("DQ005", "error", "Duplicate row"),
    Rule("MC001", "review", "Recipe uses an ingredient with no price"),
    Rule("MC002", "review", "Unit cannot convert"),
    Rule("MC003", "review", "Sub-recipe cycle"),
    Rule("MC004", "review", "Invoice price jump over policy"),
    Rule("MC005", "review", "Pack unit differs from history"),
    Rule("MC006", "review", "Menu item sold with no recipe"),
    Rule("MC007", "review", "Sales for an inactive item"),
    Rule("MC008", "review", "Negative actual usage (count error)"),
    Rule("MC009", "review", "Count missing for an ingredient used"),
    Rule("MC010", "review", "Recipe quantity implausible for its category"),
)
RULES: dict[str, Rule] = {r.id: r for r in _ALL}
DATA_RULES = tuple(r.id for r in _ALL if r.severity == "error")
REVIEW_RULES = tuple(r.id for r in _ALL if r.severity == "review")
