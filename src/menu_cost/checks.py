"""Review rules MC001 to MC010 on rows that passed the data-quality checks.

Each finding names the file and line it sits on and says what differs. None of them is a
conclusion: a price jump can be a real market move, a missing count can be a sheet left in a
drawer, and every one has a record behind it that a person should read first.
"""

from __future__ import annotations

from collections import Counter
from fractions import Fraction
from typing import Any

from menu_cost.costing import PriceBook, Recipes
from menu_cost.model import Finding, Inputs
from menu_cost.policy import Policy
from menu_cost.usage import periods, sold_by_period, theoretical
from menu_cost.values import money, pct, per_unit, qty_text, round_half_up


def _f(file: str, line: int, rule: str, subject: str, field: str, text: str,
       dollars: int = 0) -> Finding:
    return Finding(file, line, rule, "review", subject, field, text, abs(dollars))


def check_recipes(inp: Inputs, rec: Recipes, book: PriceBook, pol: Policy) -> list[Finding]:
    """MC001 no price, MC002 recipe unit, MC003 cycle, MC010 implausible quantity."""
    out: list[Finding] = []
    units = inp.units
    for r in inp.recipes:
        if r.component in rec.lines:
            bu = rec.batch.get(r.component, (None, "each"))[1]
            if units.convert(r.quantity, r.unit, bu) is None:
                out.append(_f("recipes.csv", r.line, "MC002", r.recipe, "unit",
                              f"{qty_text(r.quantity)} {r.unit} of sub-recipe {r.component} "
                              f"cannot convert to its batch unit {bu}"))
            continue
        ing = inp.ingredients[r.component]
        if book.price(r.component, inp.as_of) is None:
            out.append(_f("recipes.csv", r.line, "MC001", r.recipe, "component",
                          f"{r.component} has no invoice line on or before {inp.as_of}, so "
                          "it has no price"))
        if units.convert(r.quantity, r.unit, ing.count_unit, r.component) is None:
            out.append(_f("recipes.csv", r.line, "MC002", r.recipe, "unit",
                          f"{qty_text(r.quantity)} {r.unit} of {r.component} cannot convert to "
                          f"its count unit {ing.count_unit}: no conversion row for this "
                          "ingredient"))
        if r.recipe in inp.menu:
            if units.kind[r.unit] == "count":
                each = units.convert(r.quantity, r.unit, "each")
                if each is not None and each > pol.portion_max_each:
                    out.append(_f("recipes.csv", r.line, "MC010", r.recipe, "quantity",
                                  f"{qty_text(each)} each of {r.component} in one portion, over "
                                  f"the {pol.portion_max_each} each limit"))
            elif ing.category in pol.portion_max:
                mq, mu = pol.portion_max[ing.category]
                v = units.convert(r.quantity, r.unit, mu, r.component)
                if v is not None and v > mq:
                    out.append(_f("recipes.csv", r.line, "MC010", r.recipe, "quantity",
                                  f"{qty_text(v)} {mu} of {r.component} in one portion, over "
                                  f"the {qty_text(mq, 0)} {mu} limit for {ing.category}"))
    for r in rec.back_edges:
        out.append(_f("recipes.csv", r.line, "MC003", r.recipe, "component",
                      f"{r.recipe} uses {r.component}, which leads back to {r.recipe}"))
    return out


def check_invoices(inp: Inputs, book: PriceBook, pol: Policy) -> list[Finding]:
    """MC002 pack unit, MC004 price jump, MC005 pack unit against history."""
    out: list[Finding] = []
    last: dict[str, Any] = {}
    history: dict[tuple[str, str], Counter[str]] = {}
    for x in sorted(inp.invoices, key=lambda x: (x.day, x.line)):
        ing = inp.ingredients[x.ingredient]
        if x.unit_cost is None:
            out.append(_f("invoices.csv", x.line, "MC002", x.ingredient, "pack_unit",
                          f"pack unit {x.pack_unit} cannot convert to the count unit "
                          f"{ing.count_unit}", x.total))
        else:
            prev = last.get(x.ingredient)
            if prev is not None and x.unit_cost * 100 > prev.unit_cost * (
                    100 + Fraction(str(pol.price_jump_pct))):
                rise = pct(x.unit_cost - prev.unit_cost, prev.unit_cost)
                out.append(_f("invoices.csv", x.line, "MC004", x.ingredient, "price",
                              f"{money(round_half_up(x.unit_cost))} {per_unit(ing.count_unit)}, up "
                              f"{rise:.1f}% from {money(round_half_up(prev.unit_cost))} on "
                              f"{prev.day} (invoice {prev.invoice}), over the "
                              f"{pol.price_jump_pct:g}% limit",
                              round_half_up((x.unit_cost - prev.unit_cost) * (x.qty or 0))))
            last[x.ingredient] = x
        seen = history.setdefault((x.ingredient, x.supplier), Counter())
        if seen:
            usual = seen.most_common(1)[0][0]
            if x.pack_unit != usual:
                out.append(_f("invoices.csv", x.line, "MC005", x.ingredient, "pack_unit",
                              f"pack unit {x.pack_unit} from {x.supplier}, which has invoiced "
                              f"{x.ingredient} in {usual} before ({seen[usual]} lines)"))
        seen[x.pack_unit] += 1
    return out


def check_sales(inp: Inputs, rec: Recipes) -> list[Finding]:
    """MC006 sold with no recipe, MC007 sold while inactive."""
    out: list[Finding] = []
    first: dict[str, int] = {}
    sold: Counter[str] = Counter()
    for s in sorted(inp.sales, key=lambda s: s.line):
        item = inp.menu[s.item]
        if not item.active(s.day):
            span = (f"{item.active_from} to {item.active_to}" if item.active_to
                    else f"from {item.active_from}")
            out.append(_f("sales.csv", s.line, "MC007", s.item, "date",
                          f"{s.quantity} sold on {s.day}, outside the item's active dates "
                          f"({span})", s.quantity * item.price if s.flag == "" else 0))
        if s.flag != "void" and not rec.has(s.item):
            first.setdefault(s.item, s.line)
            sold[s.item] += s.quantity
    for item, line in sorted(first.items(), key=lambda kv: kv[1]):
        out.append(_f("sales.csv", line, "MC006", item, "item",
                      f"{item} has no recipe in recipes.csv; {sold[item]} portions made have no "
                      "theoretical usage and no plate cost"))
    return out


def check_counts(inp: Inputs, rec: Recipes, rows: list[dict[str, Any]]) -> list[Finding]:
    """MC002 count or waste unit, MC008 negative actual usage, MC009 count missing."""
    out: list[Finding] = []
    units = inp.units
    for c in inp.counts:
        cu = inp.ingredients[c.ingredient].count_unit
        if units.convert(c.quantity, c.unit, cu, c.ingredient) is None:
            out.append(_f("counts.csv", c.line, "MC002", c.ingredient, "unit",
                          f"count in {c.unit} cannot convert to the count unit {cu}"))
    for w in inp.waste:
        cu = inp.ingredients[w.ingredient].count_unit
        if units.convert(w.quantity, w.unit, cu, w.ingredient) is None:
            out.append(_f("waste.csv", w.line, "MC002", w.ingredient, "unit",
                          f"waste in {w.unit} cannot convert to the count unit {cu}"))
    for r in rows:
        if r["status"] == "negative":
            out.append(_f("counts.csv", r["close_line"], "MC008", r["ingredient"], "quantity",
                          f"actual usage of {r['ingredient']} for {r['start']} to {r['end']} "
                          f"is {qty_text(r['actual'])} {r['unit']} (opening "
                          f"{qty_text(r['opening'])} + purchased {qty_text(r['purchased'])} - "
                          f"closing {qty_text(r['closing'])}): a count to check",
                          r["actual_cost"] or 0))
    ps = periods(inp)
    theo = [theoretical(rec, m) for m in sold_by_period(inp, ps)]
    have = {(c.ingredient, c.day) for c in inp.counts}
    counted = sorted({c.ingredient for c in inp.counts})
    dates = inp.count_dates
    for ing in counted:
        for d in dates:
            if (ing, d) in have:
                continue
            near = [k for k, p in enumerate(ps) if d in (p.start, p.end)]
            if any(theo[k].get(ing, 0) > 0 for k in near):
                out.append(_f("counts.csv", 0, "MC009", ing, "date",
                              f"{ing} is counted on other dates but has no count row on "
                              f"{d}, and it was used next to that date"))
    return out


def review(inp: Inputs, rec: Recipes, book: PriceBook, pol: Policy,
           rows: list[dict[str, Any]]) -> list[Finding]:
    found = (check_recipes(inp, rec, book, pol) + check_invoices(inp, book, pol)
             + check_sales(inp, rec) + check_counts(inp, rec, rows))
    return sorted(found, key=lambda f: (f.rule, f.file, f.line, f.text))
