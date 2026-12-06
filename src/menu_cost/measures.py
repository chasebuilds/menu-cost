"""Plate costs, food cost percent, menu engineering, price creep and price change impact.

The window runs from the day after the first count date to the last count date, the same days
the count periods cover. Food sales are units sold (not comps, not voids) times the menu price.
Food cost percent is plate cost over menu price for an item, and plate cost times units sold
over food sales for a category; items whose cost is incomplete are left out of category
percents and of menu engineering, and listed.
"""

from __future__ import annotations

from datetime import date
from fractions import Fraction
from typing import Any

from menu_cost.costing import PriceBook, Recipes, plate_cost
from menu_cost.model import Inputs
from menu_cost.policy import Policy
from menu_cost.values import pct, round_half_up

QUADRANTS = {(True, True): "Star", (True, False): "Plowhorse", (False, True): "Puzzle",
             (False, False): "Dog"}


def window(inp: Inputs) -> tuple[date, date]:
    ds = inp.count_dates
    if len(ds) >= 2:
        return ds[0], ds[-1]
    days = sorted({s.day for s in inp.sales})
    return days[0].fromordinal(days[0].toordinal() - 1), days[-1]


def _frac(v: float) -> Fraction:
    return Fraction(str(v))


def plates(inp: Inputs, rec: Recipes, book: PriceBook, pol: Policy) -> list[dict[str, Any]]:
    start, end = window(inp)
    sold: dict[str, dict[str, int]] = {i: {"": 0, "comp": 0, "void": 0} for i in inp.menu}
    for s in inp.sales:
        if start < s.day <= end:
            sold[s.item][s.flag] += s.quantity
    out = []
    for item, m in sorted(inp.menu.items(), key=lambda kv: (kv[1].category, kv[0])):
        a = plate_cost(rec, book, item, start, first_known=True)
        b = plate_cost(rec, book, item, end)
        target = pol.target(m.category)
        fc_a = pct(a.cents, m.price) if rec.has(item) else None
        fc_b = pct(b.cents, m.price) if rec.has(item) else None
        if not b.complete:
            status = "incomplete"
        elif target is None:
            status = "no target"
        else:
            status = "above" if fc_b > target else "within"
        n = sold[item]
        out.append({
            "item": item, "category": m.category, "price": m.price, "target": target,
            "active_from": m.active_from.isoformat(),
            "active_to": m.active_to.isoformat() if m.active_to else "",
            "cost_start": a.cents, "cost": b.cents, "complete": b.complete,
            "complete_start": a.complete, "missing": b.missing, "fc_start": fc_a, "fc": fc_b,
            "status": status, "margin": m.price - b.cents, "sold": n[""], "comps": n["comp"],
            "voids": n["void"], "revenue": n[""] * m.price, "comp_value": n["comp"] * m.price,
            "cost_sold": b.cents * n[""]})
    return out


def categories(rows: list[dict[str, Any]], pol: Policy) -> list[dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        c = out.setdefault(r["category"], {"category": r["category"], "items": 0, "sold": 0,
                                           "revenue": 0, "revenue_costed": 0, "cost_sold": 0,
                                           "incomplete": 0, "above": 0,
                                           "target": pol.target(r["category"])})
        c["items"] += 1
        c["sold"] += r["sold"]
        c["revenue"] += r["revenue"]
        if r["complete"]:
            c["revenue_costed"] += r["revenue"]
            c["cost_sold"] += r["cost_sold"]
        else:
            c["incomplete"] += 1
        c["above"] += r["status"] == "above"
    for c in out.values():
        c["fc"] = pct(c["cost_sold"], c["revenue_costed"])
    order = list(pol.targets)
    return sorted(out.values(), key=lambda c: (order.index(c["category"])
                                               if c["category"] in order else 99, c["category"]))


def engineering(rows: list[dict[str, Any]], pol: Policy) -> list[dict[str, Any]]:
    """Popularity against the 70% rule and contribution margin against the sold-weighted
    average margin, within each menu category."""
    out = []
    for cat in sorted({r["category"] for r in rows}):
        xs = [r for r in rows if r["category"] == cat and r["complete"] and r["sold"] > 0]
        if not xs:
            continue
        total = sum(r["sold"] for r in xs)
        margin_sold = sum(r["margin"] * r["sold"] for r in xs)
        avg = Fraction(margin_sold, total)
        for r in xs:
            popular = r["sold"] * len(xs) * 100 >= _frac(pol.popularity_pct) * total
            high = r["margin"] >= avg
            out.append({"item": r["item"], "category": cat, "sold": r["sold"],
                        "mix_pct": pct(r["sold"], total),
                        "even_pct": pct(1, len(xs)),
                        "threshold_pct": pct(_frac(pol.popularity_pct), 100 * len(xs)),
                        "margin": r["margin"], "avg_margin": round_half_up(avg),
                        "popular": popular, "high_margin": high,
                        "quadrant": QUADRANTS[(popular, high)]})
    return out


def creep(inp: Inputs, book: PriceBook) -> list[dict[str, Any]]:
    """Unit price per ingredient on every count date, by the cost method."""
    dates = inp.count_dates or [inp.as_of]
    out = []
    for ing, xs in sorted(book.lines.items()):
        series = [book.price_or_first(ing, d) for d in dates]
        first, last = series[0], series[-1]
        if first is None or last is None:
            continue
        before = [x for x in xs if x.day <= dates[0]] or xs[:1]
        sup_a, sup_b = before[-1].supplier, xs[-1].supplier
        later = [x for x in xs if x.supplier == sup_b and x.day > dates[0]]
        switched = later[0].day.isoformat() if sup_a != sup_b and later else ""
        out.append({"ingredient": ing, "unit": inp.ingredients[ing].count_unit,
                    "category": inp.ingredients[ing].category,
                    "first": round_half_up(first), "last": round_half_up(last),
                    "change_pct": pct(last - first, first),
                    "series": [round_half_up(p) if p is not None else 0 for p in series],
                    "lines": len(xs), "supplier_first": sup_a, "supplier_last": sup_b,
                    "switched": switched,
                    "suppliers": sorted({x.supplier for x in xs})})
    return sorted(out, key=lambda r: (-r["change_pct"], r["ingredient"]))


def item_trend(inp: Inputs, rec: Recipes, book: PriceBook) -> dict[str, list[float]]:
    """Food cost percent of every costed item on every count date."""
    out = {}
    for item, m in sorted(inp.menu.items()):
        if not rec.has(item):
            continue
        vals = [pct(plate_cost(rec, book, item, d, first_known=True).cents, m.price)
                for d in inp.count_dates]
        out[item] = vals
    return out


def period_food_cost(inp: Inputs, rec: Recipes, book: PriceBook, ps: list[Any],
                     rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Theoretical food cost percent by count period: plate cost at the period's end times
    units sold, over food sales, for items with a complete cost."""
    complete = {r["item"] for r in rows if r["complete"]}
    out = []
    for p in ps:
        cost = revenue = 0
        n = {}
        for s in inp.sales:
            if s.flag == "" and p.has(s.day) and s.item in complete:
                n[s.item] = n.get(s.item, 0) + s.quantity
        for item, k in sorted(n.items()):
            cost += plate_cost(rec, book, item, p.end).cents * k
            revenue += inp.menu[item].price * k
        out.append({"start": p.start.isoformat(), "end": p.end.isoformat(), "revenue": revenue,
                    "cost": cost, "fc": pct(cost, revenue)})
    return out


def price_changes(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """For each complete item above its target: the menu price that would bring it back to
    target, rounded up to the next 25 cents, and what it would add at the window's volume."""
    out = []
    for r in rows:
        if r["status"] != "above":
            continue
        need = Fraction(r["cost"] * 100) / _frac(r["target"])
        new = int(-(-need // 25) * 25)
        out.append({"item": r["item"], "category": r["category"], "price": r["price"],
                    "cost": r["cost"], "fc": r["fc"], "target": r["target"], "new_price": new,
                    "new_fc": pct(r["cost"], new), "per_plate": new - r["price"],
                    "sold": r["sold"], "added": (new - r["price"]) * r["sold"]})
    return out
