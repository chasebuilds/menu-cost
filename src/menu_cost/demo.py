"""Seeded generator for the synthetic demo: Synthetic Bistro (fictional).

Seventeen weeks of one fictional restaurant: deliveries from fictional suppliers from
2026-06-01, a weekly count every Sunday from 2026-06-07 to 2026-09-27, daily POS sales with
comps and voids, and a waste log. The generator runs the kitchen day by day: it sells, uses
what the recipes say (yield applied), wastes a little, reorders to par, and counts the shelf.

Every review rule and data-quality rule is planted an exact number of times (PLANTED) on every
seed, and the noise that must not fire a rule is planted too: weekday seasonality and a
holiday spike in sales, comps and voids, prices that drift up and down unevenly, partial cases,
pack units that convert (eggs by the dozen, a supplier that bills by the pound), counts with
small errors, waste logged in grams for an ingredient counted in kilograms, and menu items both
under and over target.

The story is planted as behaviour, not as an answer. Ground beef moves to a new supplier in
week five to seven and keeps rising after, while menu prices stay put; and the line uses more
mozzarella than the pizza recipe says in most weeks, by a varying amount, with QUIET_WEEKS
count periods close to the recipe either way. The story finder in
story.py has to find both from the files.
"""

from __future__ import annotations

import csv
import io
import math
import random
from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from typing import Any

from menu_cost.costing import PriceBook, Recipes, plate_cost
from menu_cost.loader import parse_invoices, parse_menu, parse_recipes, parse_reference
from menu_cost.model import Inputs
from menu_cost.policy import default_policy

SEED = 20260927
SIM_START = date(2026, 6, 1)
COUNT_DATES = tuple(date(2026, 6, 7) + timedelta(weeks=k) for k in range(17))
AS_OF = COUNT_DATES[-1]
COMPANY = "Synthetic Bistro (fictional)"
HOLIDAYS = {date(2026, 7, 4): 1.55, date(2026, 9, 6): 1.3}
WEEKDAY = (0.62, 0.7, 0.82, 0.95, 1.32, 1.5, 1.12)  # Monday first
STORY_INGREDIENT = "ground beef"
VARIANCE_INGREDIENT = "mozzarella"
QUIET_WEEKS = 3  # count periods in which the mozzarella line runs close to its recipe
STORY_ITEMS = ("Beef ragu pappardelle", "Bistro burger")
OLD_SUPPLIER, NEW_SUPPLIER = "Northfield Provisions", "Copperline Meats"

SUPPLIERS = {  # name: (invoice prefix, delivery weekdays)
    "Northfield Provisions": ("NP", (1, 3)), "Copperline Meats": ("CM", (1, 3)),
    "Riverbend Produce": ("RP", (0, 2, 4)), "Hilltop Dairy": ("HD", (1, 4)),
    "Lakeshore Seafood": ("LS", (1, 4)), "Granary Dry Goods": ("GD", (0, 3)),
    "Summit Beverage Supply": ("SB", (2,)),
}
NP, RP, HD, LS, GD, SB = ("Northfield Provisions", "Riverbend Produce", "Hilltop Dairy",
                          "Lakeshore Seafood", "Granary Dry Goods", "Summit Beverage Supply")

# name, category, count unit, yield %, cents per count unit, supplier, pack, counted
INGREDIENTS: tuple[tuple[Any, ...], ...] = (
    ("ground beef", "protein", "kg", "100", 980, NP, ("case 4 x 2.5 kg", "10", "kg"), True),
    ("chicken breast", "protein", "kg", "92", 790, NP, ("case 4 x 2 kg", "8", "kg"), True),
    ("pork shoulder", "protein", "kg", "78", 560, NP, ("case 2 x 4 kg", "8", "kg"), True),
    ("salmon fillet", "protein", "kg", "88", 2350, LS, ("box 5 kg", "5", "kg"), True),
    ("shrimp", "protein", "kg", "95", 1980, LS, ("box 5 x 1 kg", "5", "kg"), True),
    ("tomatoes", "produce", "kg", "92", 420, RP, ("case 10 kg", "10", "kg"), True),
    ("onions", "produce", "kg", "90", 160, RP, ("sack 10 kg", "10", "kg"), True),
    ("garlic", "produce", "kg", "85", 900, RP, ("bag 2 kg", "2", "kg"), True),
    ("romaine", "produce", "kg", "75", 480, RP, ("case 6 kg", "6", "kg"), True),
    ("potatoes", "produce", "kg", "85", 140, RP, ("sack 20 kg", "20", "kg"), True),
    ("lemons", "produce", "each", "100", 45, RP, ("case 100 each", "100", "each"), True),
    ("basil", "produce", "kg", "70", 2600, RP, ("box 0.5 kg", "0.5", "kg"), True),
    ("mushrooms", "produce", "kg", "95", 980, RP, ("case 3 kg", "3", "kg"), True),
    ("arugula", "produce", "kg", "90", 1400, RP, ("case 2 kg", "2", "kg"), True),
    ("carrots", "produce", "kg", "88", 180, RP, ("sack 10 kg", "10", "kg"), True),
    ("cucumbers", "produce", "kg", "90", 300, RP, ("case 5 kg", "5", "kg"), True),
    ("chives", "produce", "kg", "90", 3200, RP, ("box 0.25 kg", "0.25", "kg"), False),
    ("parsley", "produce", "kg", "80", 1200, RP, ("box 0.5 kg", "0.5", "kg"), False),
    ("mozzarella", "dairy", "kg", "100", 1050, HD, ("case 4 x 2.5 kg", "10", "kg"), True),
    ("parmesan", "dairy", "kg", "100", 2400, HD, ("piece 2 kg", "2", "kg"), True),
    ("butter", "dairy", "kg", "100", 920, HD, ("case 10 x 0.5 kg", "5", "kg"), True),
    ("heavy cream", "dairy", "l", "100", 520, HD, ("case 6 x 1 l", "6", "l"), True),
    ("eggs", "dairy", "each", "100", 32, HD, ("case 15 dozen", "15", "dozen"), True),
    ("cheddar", "dairy", "kg", "100", 1300, HD, ("case 2 x 2.5 kg", "5", "kg"), True),
    ("flour", "dry", "kg", "100", 110, GD, ("sack 25 kg", "25", "kg"), True),
    ("pappardelle", "dry", "kg", "100", 650, GD, ("case 6 x 1 kg", "6", "kg"), True),
    ("arborio rice", "dry", "kg", "100", 520, GD, ("case 5 kg", "5", "kg"), True),
    ("olive oil", "dry", "l", "100", 1100, GD, ("tin 5 l", "5", "l"), True),
    ("sugar", "dry", "kg", "100", 120, GD, ("sack 10 kg", "10", "kg"), True),
    ("burger buns", "dry", "each", "100", 55, GD, ("case 48 each", "48", "each"), True),
    ("breadcrumbs", "dry", "kg", "100", 450, GD, ("bag 2 kg", "2", "kg"), True),
    ("red wine vinegar", "dry", "l", "100", 600, GD, ("case 4 x 1 l", "4", "l"), True),
    ("dark chocolate", "dry", "kg", "100", 1800, GD, ("box 2.5 kg", "2.5", "kg"), True),
    ("sourdough loaf", "dry", "each", "100", 450, GD, ("crate 12 each", "12", "each"), True),
    ("crushed tomatoes", "dry", "kg", "100", 280, GD, ("case 6 x 2.5 kg", "15", "kg"), True),
    ("black pepper", "dry", "kg", "100", 2200, GD, ("tub 0.5 kg", "0.5", "kg"), False),
    ("salt", "dry", "kg", "100", 150, GD, ("box 3 kg", "3", "kg"), False),
    ("saffron", "dry", "g", "100", 0, "", None, False),  # never invoiced: MC001
    ("truffle paste", "dry", "kg", "100", 0, "", None, False),  # never invoiced: MC001
    ("coffee beans", "beverage", "kg", "100", 2400, SB, ("bag 5 x 1 kg", "5", "kg"), True),
    ("tea leaves", "beverage", "kg", "100", 3000, SB, ("bag 1 kg", "1", "kg"), True),
    ("sparkling water", "beverage", "l", "100", 90, SB, ("case 24 x 0.75 l", "18", "l"), True),
)
NEW_PACK = ("case 20 lb", "20", "lb")

CONVERSIONS = (
    ("", "kg", "g", "1000"), ("", "lb", "g", "453.59237"), ("", "oz", "g", "28.349523125"),
    ("", "l", "ml", "1000"), ("", "cup", "ml", "236.5882365"),
    ("", "tbsp", "ml", "14.78676478125"), ("", "tsp", "ml", "4.92892159375"),
    ("", "dozen", "each", "12"), ("", "bunch", "each", "1"),
    ("flour", "cup", "g", "125"), ("sugar", "cup", "g", "200"), ("parmesan", "tbsp", "g", "5"),
    ("butter", "tbsp", "g", "14.2"), ("eggs", "each", "g", "50"), ("olive oil", "l", "kg", "0.91"),
)

SUBS = (  # sub-recipe, batch qty, batch unit, lines
    ("tomato sauce", "4", "l", (("crushed tomatoes", "3", "kg"), ("olive oil", "150", "ml"),
                                ("garlic", "60", "g"), ("onions", "400", "g"),
                                ("basil", "30", "g"), ("salt", "20", "g"))),
    ("pizza sauce", "2", "l", (("tomato sauce", "1.8", "l"), ("olive oil", "50", "ml"),
                               ("basil", "10", "g"))),
    ("pizza dough", "10", "each", (("flour", "2", "kg"), ("olive oil", "60", "ml"),
                                   ("salt", "40", "g"), ("sugar", "20", "g"))),
    ("aioli", "0.5", "l", (("eggs", "4", "each"), ("olive oil", "400", "ml"),
                           ("garlic", "30", "g"), ("lemons", "1", "each"))),
    ("vinaigrette", "1", "l", (("olive oil", "700", "ml"), ("red wine vinegar", "250", "ml"),
                               ("garlic", "20", "g"), ("sugar", "15", "g"))),
    # a draft pair that refer to each other: MC003
    ("herb oil", "0.5", "l", (("olive oil", "450", "ml"), ("parsley", "50", "g"),
                              ("salsa verde", "0.1", "l"))),
    ("salsa verde", "0.5", "l", (("parsley", "80", "g"), ("olive oil", "300", "ml"),
                                 ("herb oil", "0.1", "l"))),
)

ON = "2026-03-01"
# item, category, sales a day, active from, active to, role, recipe lines
ITEMS: tuple[tuple[Any, ...], ...] = (
    ("Tomato bruschetta", "starter", 14, ON, "", "normal", (
        ("sourdough loaf", "0.125", "each"), ("tomatoes", "120", "g"), ("basil", "5", "g"),
        ("garlic", "5", "g"), ("olive oil", "15", "ml"), ("salt", "1", "g"))),
    ("Caesar salad", "starter", 16, ON, "", "normal", (
        ("romaine", "150", "g"), ("parmesan", "2", "tbsp"), ("sourdough loaf", "0.0625", "each"),
        ("lemons", "0.25", "each"), ("aioli", "0.03", "l"))),
    ("Meatballs", "starter", 12, ON, "", "normal", (
        ("ground beef", "90", "g"), ("breadcrumbs", "15", "g"), ("eggs", "0.25", "each"),
        ("parmesan", "10", "g"), ("tomato sauce", "0.12", "l"))),
    ("Shrimp skewers", "starter", 11, ON, "", "normal", (
        ("shrimp", "120", "g"), ("garlic", "5", "g"), ("lemons", "0.5", "each"),
        ("olive oil", "10", "ml"), ("parsley", "5", "g"))),
    ("Truffle fries", "starter", 18, ON, "", "incomplete", (
        ("potatoes", "250", "g"), ("truffle paste", "5", "g"), ("parmesan", "10", "g"),
        ("olive oil", "30", "ml"), ("black pepper", "1", "tbsp"), ("salt", "2", "g"))),
    ("Summer gazpacho", "starter", 10, "2026-05-15", "2026-08-31", "normal", (
        ("tomatoes", "250", "g"), ("cucumbers", "100", "g"), ("onions", "30", "g"),
        ("olive oil", "20", "ml"), ("red wine vinegar", "10", "ml"), ("garlic", "3", "g"))),
    ("Bistro burger", "main", 34, ON, "", "story", (
        ("ground beef", "180", "g"), ("burger buns", "1", "each"), ("cheddar", "30", "g"),
        ("romaine", "20", "g"), ("tomatoes", "40", "g"), ("onions", "20", "g"),
        ("potatoes", "220", "g"), ("olive oil", "20", "ml"), ("aioli", "0.02", "l"))),
    ("Beef ragu pappardelle", "main", 22, ON, "", "story", (
        ("ground beef", "160", "g"), ("pappardelle", "120", "g"), ("tomato sauce", "0.15", "l"),
        ("parmesan", "15", "g"), ("onions", "30", "g"), ("carrots", "30", "g"))),
    ("Roast chicken", "main", 24, ON, "", "normal", (
        ("chicken breast", "220", "g"), ("potatoes", "200", "g"), ("butter", "20", "g"),
        ("garlic", "8", "g"), ("lemons", "0.5", "each"), ("parsley", "5", "g"))),
    ("Grilled salmon", "main", 20, ON, "", "above", (
        ("salmon fillet", "180", "g"), ("arborio rice", "70", "g"), ("butter", "15", "g"),
        ("lemons", "0.5", "each"), ("arugula", "30", "g"), ("vinaigrette", "0.02", "l"))),
    ("Margherita pizza", "main", 30, ON, "", "normal", (
        ("pizza dough", "1", "each"), ("pizza sauce", "0.09", "l"), ("mozzarella", "120", "g"),
        ("basil", "6", "g"), ("olive oil", "10", "ml"))),
    ("Mushroom risotto", "main", 14, ON, "", "incomplete", (
        ("arborio rice", "100", "g"), ("mushrooms", "120", "g"), ("parmesan", "20", "g"),
        ("butter", "20", "g"), ("onions", "30", "g"), ("heavy cream", "40", "ml"),
        ("saffron", "0.1", "g"), ("chives", "1", "bunch"))),
    ("Pork shoulder", "main", 15, ON, "", "normal", (
        ("pork shoulder", "250", "g"), ("potatoes", "150", "g"), ("onions", "50", "g"),
        ("carrots", "60", "g"), ("olive oil", "15", "ml"))),
    ("Shrimp pappardelle", "main", 12, ON, "", "normal", (
        ("pappardelle", "110", "g"), ("shrimp", "110", "g"), ("garlic", "6", "g"),
        ("heavy cream", "60", "ml"), ("parmesan", "10", "g"), ("parsley", "4", "g"))),
    ("Chef's daily special", "main", 6, ON, "", "norecipe", ()),
    ("Chocolate mousse", "dessert", 14, ON, "", "normal", (
        ("dark chocolate", "60", "g"), ("heavy cream", "80", "ml"), ("eggs", "1", "each"),
        ("sugar", "20", "g"))),
    ("Lemon tart", "dessert", 12, ON, "", "normal", (
        ("flour", "0.25", "cup"), ("butter", "2", "tbsp"), ("sugar", "30", "g"),
        ("eggs", "1", "each"), ("lemons", "0.5", "each"), ("heavy cream", "20", "ml"))),
    ("Panna cotta", "dessert", 9, "2026-07-01", "", "normal", (
        ("heavy cream", "120", "ml"), ("sugar", "25", "g"), ("lemons", "0.25", "each"))),
    ("House lemonade", "drink", 26, ON, "", "normal", (
        ("lemons", "1.5", "each"), ("sugar", "30", "g"), ("sparkling water", "300", "ml"))),
    ("Espresso", "drink", 30, ON, "", "normal", (("coffee beans", "18", "g"),)),
    ("Iced tea", "drink", 18, ON, "", "normal", (
        ("tea leaves", "6", "g"), ("sugar", "15", "g"), ("lemons", "0.25", "each"))),
)
MENU_FLOOR = {  # cents: the price a bistro would ask anyway when the cost allows less
    "Tomato bruschetta": 800, "Caesar salad": 1000, "Meatballs": 1000, "Shrimp skewers": 1200,
    "Truffle fries": 700, "Summer gazpacho": 700, "Roast chicken": 1600,
    "Margherita pizza": 1100, "Mushroom risotto": 1500, "Pork shoulder": 1700,
    "Shrimp pappardelle": 1600, "Chocolate mousse": 800, "Lemon tart": 700,
    "Panna cotta": 650, "House lemonade": 450, "Espresso": 300, "Iced tea": 350}
RETIRED_ITEM = "Summer gazpacho"
TYPO_CANDIDATES = (("Pork shoulder", "potatoes"), ("Pork shoulder", "onions"),
                   ("Pork shoulder", "carrots"), ("Roast chicken", "potatoes"))
WASTE_RATE = {"protein": 0.05, "produce": 0.09, "dairy": 0.05, "dry": 0.015, "beverage": 0.01}
REASONS = ("spoiled", "expired", "dropped", "overproduction", "burnt")

PLANTED = {"DQ001": 2, "DQ002": 2, "DQ003": 2, "DQ004": 2, "DQ005": 2,
           "MC001": 2, "MC002": 2, "MC003": 1, "MC004": 3, "MC005": 2, "MC006": 1,
           "MC007": 2, "MC008": 2, "MC009": 3, "MC010": 2}


class PlantError(RuntimeError):
    """The seed did not leave enough candidates to plant a rule."""


def _csv(header: list[str], rows: list[list[str]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


def _q(x: float, places: int = 2) -> str:
    return f"{x:.{places}f}"


def _days(a: date, b: date) -> list[date]:
    return [a + timedelta(days=k) for k in range((b - a).days + 1)]


@dataclass
class Demo:
    ingredients: str
    conversions: str
    invoices: str
    recipes: str
    menu: str
    sales: str
    counts: str
    waste: str
    facts: dict[str, Any]

    def texts(self) -> tuple[str, ...]:
        return (self.ingredients, self.conversions, self.invoices, self.recipes, self.menu,
                self.sales, self.counts, self.waste)


class Gen:
    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.info = {r[0]: r for r in INGREDIENTS}
        self.counted = [r[0] for r in INGREDIENTS if r[7]]
        self.ingredients_csv = _csv(["ingredient", "category", "count_unit", "yield_pct"],
                                    [[r[0], r[1], r[2], r[3]] for r in INGREDIENTS])
        self.conversions_csv = _csv(["ingredient", "from_unit", "to_unit", "factor"],
                                    [list(r) for r in CONVERSIONS])
        self.ings, self.units = parse_reference(self.ingredients_csv, self.conversions_csv)
        self.switch_week = self.rng.choice((5, 6, 7))
        self.mult = {name: self._walk(name) for name in self.info}
        self.typos = self.pick(list(TYPO_CANDIDATES), PLANTED["MC010"], "MC010")
        # its own stream, so choosing the quiet weeks leaves every other draw where it was
        self.quiet = frozenset(random.Random(seed + 1).sample(range(len(COUNT_DATES) - 1),
                                                              QUIET_WEEKS))
        self.invoices: list[dict[str, Any]] = []
        self.waste: list[list[str]] = []
        self.counts: dict[tuple[str, date], list[Any]] = {}
        self.sales: list[list[Any]] = []
        self.min_stock = 0.0

    def pick(self, items: list[Any], n: int, what: str) -> list[Any]:
        if len(items) < n:
            raise PlantError(f"{what}: {len(items)} candidates, need {n}")
        return self.rng.sample(items, n)

    def _walk(self, name: str) -> list[float]:
        """A weekly price multiplier: an uneven random walk, and for the story ingredient a
        flat start, a step at the supplier change and a climb that is never a straight line."""
        weeks = (AS_OF - SIM_START).days // 7 + 2
        drift = self.rng.uniform(-0.002, 0.006)
        m, out = 1.0, []
        for w in range(weeks):
            if name == STORY_INGREDIENT:
                if w < self.switch_week:
                    step = max(-0.012, min(0.012, self.rng.gauss(0.0, 0.006)))
                elif w == self.switch_week:
                    step = self.rng.uniform(0.07, 0.09)
                else:
                    step = max(0.012, min(0.05, self.rng.gauss(0.03, 0.011)))
            else:
                step = max(-0.035, min(0.035, self.rng.gauss(drift, 0.012)))
            m = m * (1 + step) if w else 1.0
            out.append(m)
        return out

    def supplier(self, name: str, d: date) -> str:
        if name == STORY_INGREDIENT and (d - SIM_START).days // 7 >= self.switch_week:
            return NEW_SUPPLIER
        return str(self.info[name][5])

    def pack(self, name: str, d: date) -> tuple[str, str, str]:
        if self.supplier(name, d) == NEW_SUPPLIER:
            return NEW_PACK
        return tuple(self.info[name][6])  # type: ignore[return-value]

    def pack_count(self, qty: str, unit: str, name: str) -> float:
        v = self.units.convert(Fraction(qty), unit, self.ings[name].count_unit, name)
        assert v is not None
        return float(v)

    def unit_price(self, name: str, d: date) -> float:
        w = (d - SIM_START).days // 7
        return self.info[name][4] * self.mult[name][w] * (1 + self.rng.uniform(-0.01, 0.01))

    # recipes ---------------------------------------------------------------------------
    def recipe_rows(self, typos: bool) -> list[list[str]]:
        rows = []
        bad = set(self.typos) if typos else set()
        for item, *_, lines in ITEMS:
            for comp, q, u in lines:
                if (item, comp) in bad:
                    q = str(int(q) * 10)  # an extra zero keyed: MC010
                rows.append([item, comp, q, u, "", ""])
        for name, bq, bu, lines in SUBS:
            for comp, q, u in lines:
                rows.append([name, comp, q, u, bq, bu])
        return rows

    def _parse_recipes(self, rows: list[list[str]], menu_csv: str) -> Inputs:
        menu = parse_menu(menu_csv)
        recs, issues = parse_recipes(_csv(["recipe", "component", "quantity", "unit",
                                           "batch_qty", "batch_unit"], rows),
                                     self.ings, menu, self.units)
        assert not issues, issues
        return Inputs(self.ings, self.units, menu, [], recs, [], [], [])

    # sales -----------------------------------------------------------------------------
    def make_sales(self) -> None:
        rng = self.rng
        for d in _days(SIM_START, AS_OF):
            season = 1 + 0.04 * math.sin(d.toordinal() / 9)
            mult = WEEKDAY[d.weekday()] * HOLIDAYS.get(d, 1.0) * season
            for item, _, base, start, end, *_ in ITEMS:
                if d.isoformat() < start or (end and d.isoformat() > end):
                    continue
                mu = base * mult
                n = max(0, round(rng.gauss(mu, mu * 0.18 + 0.8)))
                if n:
                    self.sales.append([d, item, n, ""])
                if rng.random() < 0.05:
                    self.sales.append([d, item, rng.choice((1, 1, 2)), "comp"])
                if rng.random() < 0.035:
                    self.sales.append([d, item, 1, "void"])
        for day in sorted(rng.sample(range(2, 27), PLANTED["MC007"])):
            self.sales.append([date(2026, 9, day), RETIRED_ITEM, rng.choice((1, 2)), ""])

    # the kitchen -----------------------------------------------------------------------
    def run_kitchen(self, per: dict[str, dict[str, float]]) -> None:
        rng = self.rng
        horizon = _days(SIM_START, AS_OF + timedelta(days=14))
        expected: dict[date, dict[str, float]] = {}
        for d in horizon:
            mult = WEEKDAY[d.weekday()] * HOLIDAYS.get(d, 1.0)
            e: dict[str, float] = {}
            for item, _, base, start, end, *_ in ITEMS:
                if d.isoformat() < start or (end and d.isoformat() > end):
                    continue
                for ing, q in per.get(item, {}).items():
                    e[ing] = e.get(ing, 0.0) + base * mult * q * 1.08
            if VARIANCE_INGREDIENT in e:
                e[VARIANCE_INGREDIENT] *= 1.2
            expected[d] = e
        made: dict[date, dict[str, int]] = {}
        for d, item, n, flag in self.sales:
            if flag != "void":
                made.setdefault(d, {})
                made[d][item] = made[d].get(item, 0) + n
        stock = {name: 0.0 for name in self.counted}
        # a kitchen is never exact: each ingredient runs a little over or under its recipes
        bias = {name: rng.uniform(-0.025, 0.025) for name in self.counted}
        numbers = {s: rng.randrange(1000, 9000) for s in SUPPLIERS}
        for d in _days(SIM_START, AS_OF):
            lines: dict[str, list[dict[str, Any]]] = {}
            for name in self.info:
                if not self.info[name][5]:
                    continue
                sup = self.supplier(name, d)
                days = SUPPLIERS[sup][1]
                if d != SIM_START and d.weekday() not in days:
                    continue
                text, pq, pu = self.pack(name, d)
                count = self.pack_count(pq, pu, name)
                if name not in stock:  # not counted: a pack every other Monday
                    if d == SIM_START or (d.weekday() == 0 and (d - SIM_START).days % 14 == 0):
                        lines.setdefault(sup, []).append(self._line(name, d, sup, 1, text, pq,
                                                                    pu, count))
                    continue
                nxt = next(k for k in range(1, 8) if (d + timedelta(days=k)).weekday() in days)
                need = sum(expected[d + timedelta(days=k)].get(name, 0.0)
                           for k in range(nxt + 2)) * 1.3
                if stock[name] >= need:
                    continue
                packs = math.ceil((need - stock[name]) / count)
                frac = 1.0
                if packs == 1 and rng.random() < 0.06:
                    f = rng.choice((0.5, 0.75))
                    if stock[name] + count * f >= need * 0.85:
                        frac = f
                line = self._line(name, d, sup, packs, text, pq, pu, count, frac)
                lines.setdefault(sup, []).append(line)
                stock[name] += line["qty"]
            for sup, ls in sorted(lines.items()):
                numbers[sup] += 1
                for x in ls:
                    x["invoice"] = f"{SUPPLIERS[sup][0]}-{numbers[sup]:05d}"
                    self.invoices.append(x)
            over = max(1.11, min(1.19, rng.gauss(1.15, 0.02)))
            if d > COUNT_DATES[0] and (d - COUNT_DATES[0] - timedelta(days=1)).days // 7 \
                    in self.quiet:
                over -= 0.15  # a quiet week: within a few percent of the recipe either way
            for item, n in made.get(d, {}).items():
                for ing, q in per.get(item, {}).items():
                    if ing in stock:
                        noise = (over if ing == VARIANCE_INGREDIENT
                                 else 1 + bias[ing] + rng.gauss(0, 0.012))
                        stock[ing] -= n * q * noise
            for name in self.counted:
                self._maybe_waste(name, d, stock, expected[d].get(name, 0.0))
            self.min_stock = min(self.min_stock, *stock.values())
            if d in COUNT_DATES:
                for name in self.counted:
                    v = stock[name]
                    if rng.random() < 0.5:
                        v *= 1 + rng.gauss(0, 0.012)
                    self.counts[(name, d)] = self._count(name, max(v, 0.0))

    def _line(self, name: str, d: date, sup: str, packs: int, text: str, pq: str, pu: str,
              count: float, frac: float = 1.0) -> dict[str, Any]:
        unit = self.unit_price(name, d)
        if frac != 1.0:
            pq = _q(float(Fraction(pq)) * frac, 2).rstrip("0").rstrip(".")
            text = f"partial case, {pq} {pu} of {text}"
            count = self.pack_count(pq, pu, name)
        return {"day": d, "supplier": sup, "ingredient": name, "pack": text, "pack_qty": pq,
                "pack_unit": pu, "packs": packs, "price": round(unit * count),
                "qty": count * packs, "partial": frac != 1.0}

    def _count(self, name: str, v: float) -> list[Any]:
        unit = self.ings[name].count_unit
        if name == "eggs":
            text = _q(v / 12)
            return [text, "dozen", Fraction(text) * 12]
        text = str(round(v)) if unit == "each" else _q(v)
        return [text, unit, Fraction(text)]

    def _maybe_waste(self, name: str, d: date, stock: dict[str, float], e: float) -> None:
        rng = self.rng
        if rng.random() >= WASTE_RATE[self.ings[name].category] or stock[name] <= 0 or e <= 0:
            return
        amount = min(e * rng.uniform(0.1, 0.5), stock[name] * 0.4)
        unit = self.ings[name].count_unit
        if unit == "each":
            n = round(amount)
            if n < 1:
                return
            row, used = [str(n), "each"], float(n)
        elif rng.random() < 0.35:
            small = "g" if unit == "kg" else "ml"
            n = round(amount * 1000)
            if n < 10:
                return
            row, used = [str(n), small], n / 1000
        else:
            if round(amount, 2) < 0.01:
                return
            row, used = [_q(amount), unit], float(Fraction(_q(amount)))
        stock[name] -= used
        self.waste.append([d, name, *row, rng.choice(REASONS)])

    # plants ------------------------------------------------------------------------------
    def by_ingredient(self) -> dict[str, list[dict[str, Any]]]:
        out: dict[str, list[dict[str, Any]]] = {}
        for x in self.invoices:
            out.setdefault(x["ingredient"], []).append(x)
        return out

    def plant_invoices(self) -> None:
        rng = self.rng
        by = self.by_ingredient()
        jump = []
        for name, xs in sorted(by.items()):
            if name == STORY_INGREDIENT or self.ings[name].category not in ("produce", "dairy"):
                continue
            jump += [(name, k) for k in range(2, len(xs) - 1)
                     if xs[k]["day"] > COUNT_DATES[1] and not xs[k]["partial"]
                     and not xs[k - 1]["partial"]]
        chosen: list[tuple[str, int]] = []
        for name, k in rng.sample(jump, len(jump)):
            if all(name != c[0] for c in chosen):
                chosen.append((name, k))
            if len(chosen) == PLANTED["MC004"]:
                break
        if len(chosen) < PLANTED["MC004"]:
            raise PlantError("MC004")
        for name, k in chosen:  # a one-off spike: MC004
            by[name][k]["price"] = round(by[name][k]["price"] * rng.uniform(1.22, 1.32))
        spiked = {c[0] for c in chosen}
        cands = []
        for name, xs in sorted(by.items()):
            if name in spiked or name == STORY_INGREDIENT:
                continue
            for k, x in enumerate(xs):
                if (k >= 3 and x["pack_unit"] == "kg" and not x["partial"]
                        and all(y["pack_unit"] == "kg" for y in xs[:k])):
                    cands.append((name, k))
        done: list[str] = []
        for name, k in rng.sample(cands, len(cands)):
            if name in done:
                continue
            x = by[name][k]  # the same case keyed in pounds: MC005
            lb = round(float(Fraction(x["pack_qty"])) * 2.20462 * 2) / 2
            x["pack_qty"] = _q(lb, 1).removesuffix(".0")
            x["pack_unit"] = "lb"
            x["pack"] = f"case {x['pack_qty']} lb"
            x["qty"] = x["packs"] * lb * 0.45359237
            done.append(name)
            if len(done) == PLANTED["MC005"]:
                break
        if len(done) < PLANTED["MC005"]:
            raise PlantError("MC005")

    def bought(self) -> dict[tuple[str, int], Fraction]:
        """Purchases per counted ingredient and count period, as the files will show them."""
        out = {(n, k): Fraction(0) for n in self.counted for k in range(1, len(COUNT_DATES))}
        for x in self.invoices:
            name = x["ingredient"]
            k = next((k for k in range(1, len(COUNT_DATES))
                      if COUNT_DATES[k - 1] < x["day"] <= COUNT_DATES[k]), 0)
            if k and name in self.counted:
                q = self.units.convert(Fraction(x["pack_qty"]) * x["packs"], x["pack_unit"],
                                       self.ings[name].count_unit, name)
                out[(name, k)] += q or 0
        return out

    def repair_and_plant_counts(self) -> None:
        """Counts never give negative usage by accident; then MC008 and MC009 are planted."""
        bought = self.bought()
        for name in self.counted:
            for k in range(1, len(COUNT_DATES)):
                o = self.counts[(name, COUNT_DATES[k - 1])][2]
                c = self.counts[(name, COUNT_DATES[k])]
                top = o + bought[(name, k)]
                if top - c[2] < 0:
                    self.counts[(name, COUNT_DATES[k])] = self._floor(name, top)
        keep = {VARIANCE_INGREDIENT, STORY_INGREDIENT, "cucumbers"}
        cands = []
        for name in self.counted:
            if name in keep or self.ings[name].count_unit == "each" or name == "eggs":
                continue
            for k in range(3, len(COUNT_DATES) - 2):
                o = self.counts[(name, COUNT_DATES[k - 1])][2]
                c = self.counts[(name, COUNT_DATES[k])][2]
                if c >= (o + bought[(name, k)]) / 5:
                    cands.append((name, k))
        picked: list[tuple[str, int]] = []
        for name, k in self.rng.sample(cands, len(cands)):
            if all(name != p[0] for p in picked):
                picked.append((name, k))
            if len(picked) == PLANTED["MC008"]:
                break
        if len(picked) < PLANTED["MC008"]:
            raise PlantError("MC008")
        for name, k in picked:  # a decimal point slipped: MC008
            c = self.counts[(name, COUNT_DATES[k])]
            v = c[2] * 10
            self.counts[(name, COUNT_DATES[k])] = [_q(float(v)), c[1], v]
        gone = keep | {p[0] for p in picked}
        miss = [n for n in self.counted if n not in gone]
        for name in self.pick(miss, PLANTED["MC009"], "MC009"):  # a count row left off
            del self.counts[(name, self.rng.choice(COUNT_DATES[1:-1]))]

    def _floor(self, name: str, v: Fraction) -> list[Any]:
        if name == "eggs":
            dz = math.floor(v / 12 * 100) / 100
            return [_q(dz), "dozen", Fraction(_q(dz)) * 12]
        if self.ings[name].count_unit == "each":
            return [str(math.floor(v)), "each", Fraction(math.floor(v))]
        f = math.floor(v * 100) / 100
        return [_q(f), self.ings[name].count_unit, Fraction(_q(f))]

    # menu prices -----------------------------------------------------------------------
    def menu_rows(self, visible: list[list[str]]) -> list[list[str]]:
        pol = default_policy()
        placeholder = _csv(["item", "category", "price", "active_from", "active_to"],
                           [[i[0], i[1], "10.00", i[3], i[4]] for i in ITEMS])
        inp = self._parse_recipes(visible, placeholder)
        inv, issues = parse_invoices(self.invoices_csv(), self.ings, self.units)
        assert not issues, issues
        inp.invoices = inv
        rec, book = Recipes(inp), PriceBook(inp, pol)
        rows = []
        for item, cat, _, start, end, role, _ in ITEMS:
            t = Fraction(str(pol.targets[cat]))
            cs = plate_cost(rec, book, item, COUNT_DATES[0], first_known=True).cents
            ce = plate_cost(rec, book, item, AS_OF).cents
            if role == "story":
                p = round(Fraction(cs * 100) / (t - Fraction(18, 10)) / 25) * 25
                if not (cs * 100 <= (t - Fraction(1, 2)) * p
                        and ce * 100 > (t + Fraction(1, 2)) * p):
                    raise PlantError(f"story item {item} does not cross its target")
            elif role == "above":
                g = Fraction(round(self.rng.uniform(3, 5) * 10), 10)
                p = math.floor(Fraction(min(cs, ce) * 100) / (t + g) / 25) * 25
            elif role == "norecipe":
                p = 2400
            else:
                g = Fraction(round(self.rng.uniform(2.5, 8) * 10), 10)
                p = max(math.ceil(Fraction(max(cs, ce) * 100) / (t - g) / 25) * 25,
                        MENU_FLOOR.get(item, 0) + 25 * self.rng.randrange(3))
            rows.append([item, cat, f"{p // 100}.{p % 100:02d}", start, end])
        return rows

    def invoices_csv(self, extra: bool = False) -> str:
        rows = [[x["invoice"], x["day"].isoformat(), x["supplier"], x["ingredient"], x["pack"],
                 x["pack_qty"], x["pack_unit"], str(x["packs"]),
                 f"{x['price'] // 100}.{x['price'] % 100:02d}"] for x in self.invoices]
        if extra:  # DQ002, DQ004, DQ005
            src = rows[self.rng.randrange(40, len(rows) - 40)]
            bad = [*src[:3], "romain", *src[4:]]
            rows.insert(rows.index(src) + 3, bad)
            src2 = rows[self.rng.randrange(40, len(rows) - 40)]
            rows.insert(rows.index(src2) + 1, [f"{src2[0]}-R", *src2[1:8], "1O5.00"])
            src3 = rows[self.rng.randrange(40, len(rows) - 40)]
            rows.insert(rows.index(src3) + 1, list(src3))
        return _csv(["invoice", "date", "supplier", "ingredient", "pack", "pack_qty",
                     "pack_unit", "packs", "price"], rows)

    def run(self) -> Demo:
        rng = self.rng
        true_rows, visible = self.recipe_rows(False), self.recipe_rows(True)
        placeholder = _csv(["item", "category", "price", "active_from", "active_to"],
                           [[i[0], i[1], "10.00", i[3], i[4]] for i in ITEMS])
        truth = Recipes(self._parse_recipes(true_rows, placeholder))
        per = {item: {k: float(v) for k, v in truth.expand(item).usage.items()}
               for item, *_ in ITEMS}
        self.make_sales()
        self.run_kitchen(per)
        self.plant_invoices()
        self.repair_and_plant_counts()
        menu = self.menu_rows(visible)
        invoices = self.invoices_csv(extra=True)
        recipes = [list(r) for r in visible]
        recipes.insert(rng.randrange(5, 30), [ITEMS[0][0], "basil leaves", "3", "g", "", ""])
        sales = [[d.isoformat(), item, str(n), flag] for d, item, n, flag in
                 sorted(self.sales, key=lambda s: (s[0], s[1], s[3]))]
        for row in (["2026-06-31", "Espresso", "3", ""], ["2026-07-18", "Bistro burgr", "2", ""],
                    ["2026-08-09", "Fish tacos", "4", ""], ["2026-08-22", "Iced tea", "two", ""]):
            sales.insert(rng.randrange(len(sales)), row)
        counts = [[d.isoformat(), name, *v[:2]] for (name, d), v in
                  sorted(self.counts.items(), key=lambda kv: (kv[0][1], self.counted.index(
                      kv[0][0])))]
        k = rng.randrange(40, len(counts) - 40)
        counts.insert(k + 1, [counts[k][0], counts[k][1], _q(float(counts[k][2]) + 0.4),
                              counts[k][3]])  # DQ005
        waste = [[d.isoformat(), *rest] for d, *rest in sorted(self.waste, key=lambda w: (
            w[0], w[1]))]
        waste.insert(rng.randrange(len(waste)), ["07/14/2026", "romaine", "0.40", "kg",
                                                 "spoiled"])  # DQ001
        facts = {"switch_week": self.switch_week, "typos": self.typos,
                 "quiet": sorted(self.quiet),
                 "min_stock": self.min_stock}
        return Demo(
            self.ingredients_csv, self.conversions_csv, invoices,
            _csv(["recipe", "component", "quantity", "unit", "batch_qty", "batch_unit"],
                 recipes),
            _csv(["item", "category", "price", "active_from", "active_to"], menu),
            _csv(["date", "item", "quantity", "flag"], sales),
            _csv(["date", "ingredient", "quantity", "unit"], counts),
            _csv(["date", "ingredient", "quantity", "unit", "reason"], waste), facts)


@lru_cache(maxsize=8)
def generate(seed: int = SEED) -> Demo:
    return Gen(seed).run()


def write_demo(folder: str | Path, inputs_only: bool = False, seed: int = SEED) -> list[Path]:
    from menu_cost.analysis import analyze
    from menu_cost.html_report import to_html
    from menu_cost.loader import FILES, load_text
    from menu_cost.policy import POLICY_TOML
    from menu_cost.reports import findings_csv, to_json, to_text

    d = generate(seed)
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    files = dict(zip(FILES, d.texts(), strict=True))
    files["policy.toml"] = POLICY_TOML
    if not inputs_only:
        an = analyze(load_text(*d.texts()), default_policy())
        files.update({"out/findings.csv": findings_csv(an), "out/report.txt": to_text(an),
                      "out/report.json": to_json(an), "out/report.html": to_html(an)})
    out = []
    for name, text in files.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")
        out.append(p)
    return out
