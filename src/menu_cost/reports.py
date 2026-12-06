"""Text, JSON and CSV outputs. Money stays in whole cents until it is printed."""

from __future__ import annotations

import csv
import io
import json
from fractions import Fraction
from typing import Any

from menu_cost import __version__
from menu_cost.analysis import Analysis, rule_counts
from menu_cost.model import Finding
from menu_cost.rules import RULES
from menu_cost.values import dollars, money, num, plain, qty

NOTE = ("All data is synthetic: Synthetic Bistro (fictional) and its suppliers are invented. "
        "This is a review tool, not accounting advice. Every finding is a difference in the "
        "records to review, not a conclusion about anyone. Thresholds are local policy "
        "examples.")

METHOD = {"latest": "latest invoice price on or before the date",
          "weighted_average": "average of the invoice lines in the last {days} days, weighted "
                              "by quantity bought"}

# Keys whose integer values are cents; JSON prints them as dollars with at most two decimals.
MONEY_KEYS = frozenset((
    "price", "cost_start", "cost", "margin", "revenue", "comp_value", "cost_sold",
    "revenue_costed", "food_sales", "purchases", "counted_theoretical", "counted_actual",
    "counted_waste", "counted_variance", "counted_unexplained", "held_unexplained",
    "clean_theoretical", "clean_actual", "clean_waste", "clean_variance", "clean_unexplained",
    "unexplained_over", "unexplained_under", "theoretical_cost",
    "actual_cost", "waste_cost", "variance_cost", "unexplained_cost", "first", "last",
    "series", "new_price", "per_plate", "added", "avg_margin", "dollars"))


def method_text(an: Analysis) -> str:
    return METHOD[an.policy.cost_method].format(days=an.policy.average_days)


def all_findings(an: Analysis) -> list[Finding]:
    return sorted(an.inputs.issues + an.findings, key=lambda f: (f.file, f.line, f.rule))


def findings_csv(an: Analysis) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["file", "line", "rule", "severity", "subject", "field", "dollars", "text"])
    for f in all_findings(an):
        w.writerow([f.file, f.line, f.rule, f.severity, f.subject, f.field, plain(f.dollars),
                    f.text])
    return buf.getvalue()


def to_plain(v: Any, key: str = "") -> Any:
    """Cents to dollars under the money keys and exact quantities to two decimals,
    recursively."""
    if isinstance(v, dict):
        return {k: to_plain(x, k) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [to_plain(x, key) for x in v]
    if isinstance(v, Fraction):
        return qty(v)
    if key in MONEY_KEYS and isinstance(v, int) and not isinstance(v, bool):
        return dollars(v)
    return v


def to_json(an: Analysis) -> str:
    counts = rule_counts(an)
    data: dict[str, Any] = {
        "tool": "menu-cost", "version": __version__, "note": NOTE, "policy": an.policy.name,
        "cost_method": an.policy.cost_method, "cost_method_text": method_text(an),
        "as_of": an.totals["as_of"], "count_dates": an.dates, "totals": an.totals,
        "targets": an.policy.targets,
        "rules": {r: {"severity": RULES[r].severity, "title": RULES[r].title,
                      "count": counts[r]} for r in RULES},
        "story": an.story, "plates": an.plates, "categories": an.categories,
        "engineering": an.engineering, "price_creep": an.creep,
        "food_cost_by_date": an.trend, "food_cost_by_period": an.periods,
        "price_changes": an.price_changes, "usage_summary": an.usage_summary,
        "usage": an.usage,
        "findings": [{"file": f.file, "line": f.line, "rule": f.rule, "severity": f.severity,
                      "subject": f.subject, "field": f.field, "dollars": f.dollars,
                      "text": f.text} for f in all_findings(an)],
    }
    return json.dumps(to_plain(data), indent=2, ensure_ascii=False) + "\n"


def _table(headers: list[str], rows: list[list[object]]) -> list[str]:
    cells = [[str(c) for c in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in cells)) if cells else len(h)
              for i, h in enumerate(headers)]
    out = ["  ".join(h.ljust(w) for h, w in zip(headers, widths, strict=True)).rstrip()]
    for r in cells:
        out.append("  ".join(c.ljust(w) for c, w in zip(r, widths, strict=True)).rstrip())
    return out


def _pct(v: float | None) -> str:
    return "-" if v is None else f"{num(v)}%"


def cost_text(r: dict[str, Any], key: str) -> str:
    """A plate cost, or a dash for an item with no recipe at all."""
    return "-" if r["fc"] is None else money(r[key])


def held_text(t: dict[str, Any]) -> str:
    """Which counted ingredients the headline usage dollars leave out, and why."""
    held = t["held_ingredients"]
    if not held:
        return "No counted ingredient is on a recipe line with an open review finding."
    names = ", ".join(held[:-1]) + (" and " if len(held) > 1 else "") + held[-1]
    return (f"Left out: {names} (unexplained {money(t['held_unexplained'])}), named on a "
            "recipe line with an open review finding, so their theoretical usage cannot be "
            "trusted until the recipe is checked")


def to_text(an: Analysis) -> str:
    t, pol = an.totals, an.policy
    out = [f"menu-cost {__version__}", NOTE, "", f"Policy: {pol.name}",
           f"Cost method: {pol.cost_method} ({method_text(an)})",
           f"Window {t['start']} to {t['end']} (after the first count to the last): "
           f"{t['count_dates']} count dates, {t['periods']} count periods",
           f"Rows: {t['invoice_lines']} invoice lines, {t['recipe_lines']} recipe lines, "
           f"{t['sales_rows']} sales rows, {t['count_rows']} count rows, {t['waste_rows']} "
           f"waste rows; data-quality errors {t['data_issues']} (rows left out), review "
           f"findings {t['review_findings']}",
           f"Food sales {money(t['food_sales'])} on {t['sold']:,} items sold; comps "
           f"{t['comps']} items ({money(t['comp_value'])} at menu price) and voids "
           f"{t['voids']} items are not in food sales",
           f"Theoretical food cost {t['theoretical_fc']:.1f}% ({money(t['cost_sold'])} of "
           f"plate cost on {money(t['revenue_costed'])} of sales, {t['items_costed']} items "
           f"with a complete cost)",
           f"Counted ingredients, {t['measured_rows']} measured ingredient-periods: "
           f"theoretical {money(t['counted_theoretical'])}, actual "
           f"{money(t['counted_actual'])}, variance {money(t['counted_variance'])}, of which "
           f"logged waste {money(t['counted_waste'])} and unexplained "
           f"{money(t['counted_unexplained'])}",
           f"Without open recipe findings, {t['clean_rows']} ingredient-periods: theoretical "
           f"{money(t['clean_theoretical'])}, actual {money(t['clean_actual'])}, variance "
           f"{money(t['clean_variance'])}, of which logged waste {money(t['clean_waste'])} and "
           f"unexplained {money(t['clean_unexplained'])} (by ingredient, over "
           f"{money(t['unexplained_over'])} and under {money(t['unexplained_under'])})",
           held_text(t), ""]
    if an.story:
        out += ["Story: " + an.story["text"], ""]
    out.append("Food cost by menu category (plate cost x sold / sales, complete costs only)")
    out += _table(["category", "items", "sold", "sales", "food cost", "target", "above",
                   "incomplete"],
                  [[c["category"], c["items"], c["sold"], money(c["revenue"]), _pct(c["fc"]),
                    _pct(c["target"]), c["above"], c["incomplete"]] for c in an.categories])
    out.append("")
    out.append("Menu items (plate cost on the first and last count date)")
    out += _table(["item", "category", "price", "cost first", "cost last", "food cost",
                   "target", "status", "sold"],
                  [[r["item"], r["category"], money(r["price"]), cost_text(r, "cost_start"),
                    cost_text(r, "cost"), _pct(r["fc"]), _pct(r["target"]), r["status"],
                    r["sold"]] for r in an.plates])
    out.append("")
    out.append("Price creep, largest first (unit price on the first and last count date)")
    out += _table(["ingredient", "unit", "first", "last", "change", "suppliers"],
                  [[c["ingredient"], c["unit"], money(c["first"]), money(c["last"]),
                    _pct(c["change_pct"]), ", ".join(c["suppliers"])] for c in an.creep[:10]])
    out.append("")
    out.append("Usage variance by counted ingredient (unexplained = actual - theoretical - "
               "logged waste)")
    out += _table(["ingredient", "measured", "over", "under", "negative", "unexplained %",
                   "waste", "unexplained"],
                  [[s["ingredient"], s["measured"], s["over"], s["under"], s["negative"],
                    _pct(s["unexplained_pct"]), money(s["waste_cost"]),
                    money(s["unexplained_cost"])] for s in an.usage_summary])
    out.append("")
    out.append("Findings by rule (a record can carry more than one)")
    counts = rule_counts(an)
    out += _table(["rule", "severity", "count", "title"],
                  [[r, RULES[r].severity, counts[r], RULES[r].title] for r in RULES])
    return "\n".join(out) + "\n"
