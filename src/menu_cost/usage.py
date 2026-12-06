"""Theoretical against actual usage, ingredient by ingredient, for every count period.

A count is taken after close on its date. A count period runs from the day after one count
date up to and including the next. In each period, for each ingredient that is counted:

- theoretical usage: units sold plus comps (voids are not made) times what one portion takes
  as purchased, with sub-recipes rolled up;
- actual usage: opening count + purchases (invoice lines dated in the period) - closing count;
- logged waste: waste.csv rows dated in the period, shown on its own line;
- variance: actual - theoretical; unexplained: variance - logged waste.

Quantities stay in the ingredient's count unit and are never added across ingredients. Dollars
use the unit price on the period's last day by the cost method, and every dollar column is
rounded on its own, so variance dollars are exactly actual less theoretical dollars.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from typing import Any

from menu_cost.costing import PriceBook, Recipes
from menu_cost.model import Count, Inputs
from menu_cost.policy import Policy
from menu_cost.values import pct, round_half_up


@dataclass
class Period:
    start: date  # the opening count date (not in the period)
    end: date  # the closing count date (in the period)

    def has(self, d: date) -> bool:
        return self.start < d <= self.end

    @property
    def label(self) -> str:
        return f"{self.start.isoformat()} to {self.end.isoformat()}"


def periods(inp: Inputs) -> list[Period]:
    ds = inp.count_dates
    return [Period(a, b) for a, b in zip(ds, ds[1:], strict=False)]


def sold_by_period(inp: Inputs, ps: list[Period]) -> list[dict[str, int]]:
    """Portions made (sold and comped, not voided) per item, per period."""
    out: list[dict[str, int]] = [{} for _ in ps]
    for s in inp.sales:
        if s.flag == "void":
            continue
        for k, p in enumerate(ps):
            if p.has(s.day):
                out[k][s.item] = out[k].get(s.item, 0) + s.quantity
                break
    return out


def theoretical(rec: Recipes, made: dict[str, int]) -> dict[str, Fraction]:
    out: dict[str, Fraction] = {}
    for item, n in sorted(made.items()):
        if not rec.has(item):
            continue
        for ing, q in rec.expand(item).usage.items():
            out[ing] = out.get(ing, Fraction(0)) + q * n
    return out


def _count_qty(inp: Inputs, c: Count) -> Fraction | None:
    return inp.units.convert(c.quantity, c.unit, inp.ingredients[c.ingredient].count_unit,
                             c.ingredient)


def usage_table(inp: Inputs, rec: Recipes, book: PriceBook, pol: Policy
                ) -> list[dict[str, Any]]:
    ps = periods(inp)
    made = sold_by_period(inp, ps)
    theo = [theoretical(rec, m) for m in made]
    counts: dict[tuple[str, date], Count] = {(c.ingredient, c.day): c for c in inp.counts}
    counted = sorted({c.ingredient for c in inp.counts})
    rows: list[dict[str, Any]] = []
    tol = Fraction(pol.variance_tolerance_pct) / 100
    for ing in counted:
        unit = inp.ingredients[ing].count_unit
        for k, p in enumerate(ps):
            bought = sum((x.qty for x in inp.invoices
                          if x.ingredient == ing and p.has(x.day) and x.qty is not None),
                         Fraction(0))
            wasted = Fraction(0)
            for w in inp.waste:
                if w.ingredient == ing and p.has(w.day):
                    wq = inp.units.convert(w.quantity, w.unit, unit, ing)
                    wasted += wq or 0
            o, c = counts.get((ing, p.start)), counts.get((ing, p.end))
            oq = _count_qty(inp, o) if o else None
            cq = _count_qty(inp, c) if c else None
            t = theo[k].get(ing, Fraction(0))
            price = book.price_or_first(ing, p.end)
            actual = None if oq is None or cq is None else oq + bought - cq
            row: dict[str, Any] = {
                "ingredient": ing, "unit": unit, "period": k, "start": p.start.isoformat(),
                "end": p.end.isoformat(), "opening": oq, "purchased": bought, "closing": cq,
                "theoretical": t, "actual": actual, "waste": wasted,
                "close_line": c.line if c else 0, "priced": price is not None}
            pr = price or Fraction(0)
            row["theoretical_cost"] = round_half_up(t * pr)
            row["waste_cost"] = round_half_up(wasted * pr)
            if actual is None:
                row.update(variance=None, unexplained=None, actual_cost=None,
                           variance_cost=None, unexplained_cost=None, unexplained_pct=None,
                           status="no count")
            else:
                var = actual - t
                unexp = var - wasted
                row["variance"], row["unexplained"] = var, unexp
                row["actual_cost"] = round_half_up(actual * pr)
                row["variance_cost"] = row["actual_cost"] - row["theoretical_cost"]
                row["unexplained_cost"] = row["variance_cost"] - row["waste_cost"]
                row["unexplained_pct"] = pct(unexp, t) if t else None
                if actual < 0:
                    status = "negative"
                elif t and unexp > tol * t:
                    status = "over"
                elif t and unexp < -tol * t:
                    status = "under"
                else:
                    status = "ok"
                row["status"] = status
            rows.append(row)
    return rows


def summarize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One line per counted ingredient over every period that has both counts."""
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        s = out.setdefault(r["ingredient"], {
            "ingredient": r["ingredient"], "unit": r["unit"], "periods": 0, "measured": 0,
            "over": 0, "under": 0, "negative": 0, "theoretical": Fraction(0),
            "actual": Fraction(0), "waste": Fraction(0), "unexplained": Fraction(0),
            "theoretical_cost": 0, "actual_cost": 0, "waste_cost": 0, "variance_cost": 0,
            "unexplained_cost": 0})
        s["periods"] += 1
        if r["actual"] is None:
            continue
        s["measured"] += 1
        if r["status"] in ("over", "under", "negative"):
            s[r["status"]] += 1
        for key in ("theoretical", "actual", "waste", "unexplained", "theoretical_cost",
                    "actual_cost", "waste_cost", "variance_cost", "unexplained_cost"):
            s[key] += r[key]
    for s in out.values():
        s["unexplained_pct"] = pct(s["unexplained"], s["theoretical"]) if s[
            "theoretical"] else None
    return sorted(out.values(), key=lambda s: (-s["unexplained_cost"], s["ingredient"]))
