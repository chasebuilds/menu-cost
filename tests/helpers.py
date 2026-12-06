"""A small clean kitchen for the tests: six ingredients, one sauce, five menu items, one week.

The default world fires no rule: every count agrees exactly with purchases and recipes.
Each builder takes overrides so a test changes one thing and looks for one finding.
"""

import csv
import io
from collections import Counter

from menu_cost.analysis import analyze
from menu_cost.loader import load_text
from menu_cost.model import (
    COUNT_COLUMNS,
    INVOICE_COLUMNS,
    MENU_COLUMNS,
    RECIPE_COLUMNS,
    SALES_COLUMNS,
    WASTE_COLUMNS,
)
from menu_cost.policy import default_policy

POLICY = default_policy()

INGREDIENTS_CSV = (
    "ingredient,category,count_unit,yield_pct\n"
    "beef,protein,kg,100\n"
    "tomato,produce,kg,80\n"
    "flour,dry,kg,100\n"
    "egg,dairy,each,100\n"
    "oil,dry,l,100\n"
    "cream,dairy,l,100\n")
CONVERSIONS_CSV = (
    "ingredient,from_unit,to_unit,factor\n"
    ",kg,g,1000\n"
    ",lb,g,453.59237\n"
    ",l,ml,1000\n"
    ",cup,ml,236.5882365\n"
    ",tbsp,ml,14.78676478125\n"
    ",dozen,each,12\n"
    "flour,cup,g,125\n")


def _csv(cols, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(cols), lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in cols})
    return buf.getvalue()


def menu_row(item, category="main", price="12.00", active_from="2026-01-01", active_to=""):
    return {"item": item, "category": category, "price": price, "active_from": active_from,
            "active_to": active_to}


MENU = [menu_row("Burger"), menu_row("Salad", "starter", "8.00"),
        menu_row("Pie", "dessert", "6.00"),
        menu_row("Old dish", "starter", "9.00", "2026-01-01", "2026-01-31"),
        menu_row("Special", "main", "20.00")]


def rline(recipe, component, quantity, unit, batch_qty="", batch_unit=""):
    return {"recipe": recipe, "component": component, "quantity": quantity, "unit": unit,
            "batch_qty": batch_qty, "batch_unit": batch_unit}


RECIPES = [rline("Burger", "beef", "150", "g"), rline("Burger", "tomato", "50", "g"),
           rline("Burger", "sauce", "0.05", "l"),
           rline("sauce", "tomato", "800", "g", "1", "l"),
           rline("sauce", "oil", "100", "ml", "1", "l"),
           rline("Salad", "tomato", "200", "g"), rline("Salad", "oil", "20", "ml"),
           rline("Pie", "flour", "1", "cup"), rline("Pie", "egg", "2", "each"),
           rline("Pie", "cream", "50", "ml"),
           rline("Old dish", "tomato", "100", "g")]

PACKS = {"beef": ("10", "kg", "100.00"), "tomato": ("5", "kg", "20.00"),
         "flour": ("25", "kg", "25.00"), "egg": ("15", "dozen", "54.00"),
         "oil": ("5", "l", "50.00"), "cream": ("1", "l", "5.00")}


def inv(ingredient, date="2026-02-05", invoice=None, supplier="Test Supplier", pack_qty=None,
        pack_unit=None, packs="1", price=None, pack="case"):
    q, u, p = PACKS.get(ingredient, ("1", "kg", "1.00"))
    return {"invoice": invoice or f"I-{date}", "date": date, "supplier": supplier,
            "ingredient": ingredient, "pack": pack, "pack_qty": pack_qty or q,
            "pack_unit": pack_unit or u, "packs": packs, "price": price or p}


INVOICES = [inv(i, "2026-02-01") for i in PACKS] + [inv(i, "2026-02-05") for i in PACKS]


def sale(item, quantity="1", date="2026-02-02", flag=""):
    return {"date": date, "item": item, "quantity": quantity, "flag": flag}


SALES = [sale("Burger", "10"), sale("Salad", "5"), sale("Pie", "4")]


def count(ingredient, quantity, date="2026-02-01", unit=None):
    return {"date": date, "ingredient": ingredient, "quantity": quantity,
            "unit": unit or {"egg": "each", "oil": "l", "cream": "l"}.get(ingredient, "kg")}


OPEN = {"beef": "5", "tomato": "3", "flour": "10", "egg": "30", "oil": "2", "cream": "1"}
CLOSE = {"beef": "13.5", "tomato": "5.625", "flour": "34.5", "egg": "202", "oil": "6.85",
         "cream": "1.8"}
COUNTS = ([count(i, q, "2026-02-01") for i, q in OPEN.items()]
          + [count(i, q, "2026-02-08") for i, q in CLOSE.items()])


def waste(ingredient, quantity, unit="kg", date="2026-02-03", reason="spoiled"):
    return {"date": date, "ingredient": ingredient, "quantity": quantity, "unit": unit,
            "reason": reason}


def texts(invoices=None, recipes=None, sales=None, counts=None, wastes=None, menu=None,
          ingredients=INGREDIENTS_CSV, conversions=CONVERSIONS_CSV):
    return (ingredients, conversions,
            _csv(INVOICE_COLUMNS, INVOICES if invoices is None else invoices),
            _csv(RECIPE_COLUMNS, RECIPES if recipes is None else recipes),
            _csv(MENU_COLUMNS, MENU if menu is None else menu),
            _csv(SALES_COLUMNS, SALES if sales is None else sales),
            _csv(COUNT_COLUMNS, COUNTS if counts is None else counts),
            _csv(WASTE_COLUMNS, [] if wastes is None else wastes))


def load(**kw):
    return load_text(*texts(**kw))


def run(policy=POLICY, **kw):
    return analyze(load(**kw), policy)


def rules_of(policy=POLICY, **kw):
    an = run(policy, **kw)
    return sorted([i.rule for i in an.inputs.issues] + [f.rule for f in an.findings])


def counts_of(policy=POLICY, **kw):
    return Counter(rules_of(policy, **kw))


def replace_count(ingredient, date, quantity, unit=None):
    return [count(c["ingredient"], quantity if (c["ingredient"], c["date"]) == (
        ingredient, date) else c["quantity"], c["date"],
        unit if (c["ingredient"], c["date"]) == (ingredient, date) and unit else c["unit"])
        for c in COUNTS]
