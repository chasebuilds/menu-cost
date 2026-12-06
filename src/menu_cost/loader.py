"""Read the eight input files and run the data-quality checks.

ingredients.csv, conversions.csv and menu.csv are reference data: anything wrong in them stops
the run with a line number. invoices.csv, recipes.csv, sales.csv, counts.csv and waste.csv are
checked row by row. A row with a data-quality error (DQ001 to DQ005) is listed once, under its
first error, and leaves the analysis; every other row stays.
"""

from __future__ import annotations

import csv
import io
from datetime import date
from fractions import Fraction
from pathlib import Path

from menu_cost.model import (
    CATEGORIES,
    COUNT_COLUMNS,
    FLAGS,
    INGREDIENT_COLUMNS,
    INVOICE_COLUMNS,
    MENU_COLUMNS,
    RECIPE_COLUMNS,
    SALES_COLUMNS,
    WASTE_COLUMNS,
    Count,
    Finding,
    Ingredient,
    Inputs,
    InvoiceLine,
    MenuItem,
    RecipeLine,
    Sale,
    Waste,
)
from menu_cost.units import Units
from menu_cost.values import ValueParseError, parse_cents, parse_date, parse_qty

FILES = ("ingredients.csv", "conversions.csv", "invoices.csv", "recipes.csv", "menu.csv",
         "sales.csv", "counts.csv", "waste.csv")
REQUIRED = {
    "ingredients.csv": INGREDIENT_COLUMNS,
    "conversions.csv": ("from_unit", "to_unit", "factor"),
    "invoices.csv": INVOICE_COLUMNS,
    "recipes.csv": RECIPE_COLUMNS[:4],
    "menu.csv": MENU_COLUMNS[:4],
    "sales.csv": SALES_COLUMNS[:3],
    "counts.csv": COUNT_COLUMNS,
    "waste.csv": WASTE_COLUMNS[:4],
}


class InputError(ValueError):
    """A file cannot be read as the table it should be."""


class _RowError(Exception):
    def __init__(self, rule: str, field: str, text: str) -> None:
        super().__init__(text)
        self.rule, self.field, self.text = rule, field, text


def _table(text: str, what: str) -> list[tuple[int, dict[str, str]]]:
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿"), newline=""))
    names = [n.strip().lower() for n in reader.fieldnames or []]
    missing = [c for c in REQUIRED[what] if c not in names]
    if missing:
        raise InputError(f"{what}: missing column(s): " + ", ".join(missing))
    reader.fieldnames = names
    return [(reader.line_num, {k: (v or "").strip() for k, v in r.items() if k is not None})
            for r in reader]


def _date(row: dict[str, str], key: str = "date") -> date:
    try:
        return parse_date(row.get(key, ""))
    except ValueParseError as e:
        raise _RowError("DQ001", key, f"{key}: {e}") from e


def _qty(row: dict[str, str], key: str, zero_ok: bool = False) -> Fraction:
    v = row.get(key, "")
    try:
        q = parse_qty(v)
    except ValueParseError as e:
        raise _RowError("DQ004", key, f"{key}: {e}") from e
    if q == 0 and not zero_ok:
        raise _RowError("DQ004", key, f"{key}: must be more than zero, got {v}")
    return q


def _need(row: dict[str, str], key: str) -> str:
    v = row.get(key, "")
    if not v:
        raise _RowError("DQ004", key, f"{key} is blank")
    return v


def _unit(row: dict[str, str], key: str, units: Units) -> str:
    u = _need(row, key).lower()
    if not units.known(u):
        raise _RowError("DQ004", key, f"{key} {u!r} is not a unit in conversions.csv")
    return u


def _ingredient(row: dict[str, str], ingredients: dict[str, Ingredient],
                key: str = "ingredient") -> str:
    name = row.get(key, "")
    if name not in ingredients:
        raise _RowError("DQ002", key, f"ingredient {name or '(blank)'} is not in "
                        "ingredients.csv")
    return name


def parse_reference(ingredients_csv: str, conversions_csv: str
                    ) -> tuple[dict[str, Ingredient], Units]:
    units = Units()
    rows = _table(conversions_csv, "conversions.csv")
    general = [(n, r) for n, r in rows if not r.get("ingredient")]
    bridges = [(n, r) for n, r in rows if r.get("ingredient")]
    for line, r in general:
        where = f"conversions.csv line {line}"
        frm, to = r["from_unit"].lower(), r["to_unit"].lower()
        if not frm or not to:
            raise InputError(f"{where}: from_unit and to_unit cannot be blank")
        if units.known(frm):
            raise InputError(f"{where}: unit {frm} is defined earlier")
        if not units.known(to):
            raise InputError(f"{where}: to_unit {to} must be g, ml, each or a unit defined "
                             "above it")
        units.define(frm, to, _factor(r, where))
    ingredients: dict[str, Ingredient] = {}
    for line, r in _table(ingredients_csv, "ingredients.csv"):
        where = f"ingredients.csv line {line}"
        name = r["ingredient"]
        if not name:
            raise InputError(f"{where}: ingredient cannot be blank")
        if name in ingredients:
            raise InputError(f"{where}: duplicate ingredient {name}")
        cat = r["category"].lower()
        if cat not in CATEGORIES:
            raise InputError(f"{where}: category must be one of {', '.join(CATEGORIES)}")
        cu = r["count_unit"].lower()
        if not units.known(cu):
            raise InputError(f"{where}: count_unit {cu!r} is not a unit in conversions.csv")
        try:
            y = parse_qty(r["yield_pct"])
        except ValueParseError as e:
            raise InputError(f"{where}: yield_pct: {e}") from e
        if not 1 <= y <= 100:
            raise InputError(f"{where}: yield_pct must be from 1 to 100")
        ingredients[name] = Ingredient(name, cat, cu, y)
    if not ingredients:
        raise InputError("ingredients.csv has no ingredients")
    for line, r in bridges:
        where = f"conversions.csv line {line}"
        name = r["ingredient"]
        if name not in ingredients:
            raise InputError(f"{where}: ingredient {name} is not in ingredients.csv")
        a, b = r["from_unit"].lower(), r["to_unit"].lower()
        if not units.known(a) or not units.known(b):
            raise InputError(f"{where}: from_unit and to_unit must be known units")
        if units.kind[a] == units.kind[b]:
            raise InputError(f"{where}: an ingredient row must bridge two kinds of unit, "
                             f"{a} and {b} are both {units.kind[a]}")
        units.bridge(name, a, b, _factor(r, where))
    return ingredients, units


def _factor(r: dict[str, str], where: str) -> Fraction:
    try:
        f = parse_qty(r["factor"])
    except ValueParseError as e:
        raise InputError(f"{where}: factor: {e}") from e
    if f <= 0:
        raise InputError(f"{where}: factor must be more than zero")
    return f


def parse_menu(text: str) -> dict[str, MenuItem]:
    menu: dict[str, MenuItem] = {}
    for line, r in _table(text, "menu.csv"):
        where = f"menu.csv line {line}"
        item = r["item"]
        if not item or not r["category"]:
            raise InputError(f"{where}: item and category cannot be blank")
        if item in menu:
            raise InputError(f"{where}: duplicate item {item}")
        try:
            price = parse_cents(r["price"])
            start = parse_date(r["active_from"])
            end = parse_date(r["active_to"]) if r.get("active_to") else None
        except ValueParseError as e:
            raise InputError(f"{where}: {e}") from e
        if price <= 0:
            raise InputError(f"{where}: price must be more than zero")
        if end and end < start:
            raise InputError(f"{where}: active_to is before active_from")
        menu[item] = MenuItem(item, r["category"].lower(), price, start, end)
    if not menu:
        raise InputError("menu.csv has no items")
    return menu


def _issue(file: str, line: int, e: _RowError, subject: str = "") -> Finding:
    return Finding(file, line, e.rule, "error", subject, e.field, e.text)


def parse_invoices(text: str, ingredients: dict[str, Ingredient], units: Units
                   ) -> tuple[list[InvoiceLine], list[Finding]]:
    out: list[InvoiceLine] = []
    issues: list[Finding] = []
    seen: set[tuple[str, str]] = set()
    for line, r in _table(text, "invoices.csv"):
        key = (r.get("invoice", ""), r.get("ingredient", ""))
        try:
            if key in seen and key[0]:
                raise _RowError("DQ005", "invoice", f"invoice {key[0]} already has a line for "
                                f"{key[1]}")
            seen.add(key)
            inv, day = _need(r, "invoice"), _date(r)
            ing = _ingredient(r, ingredients)
            supplier = _need(r, "supplier")
            pq, pu = _qty(r, "pack_qty"), _unit(r, "pack_unit", units)
            packs = _qty(r, "packs")
            try:
                price = parse_cents(r.get("price", ""))
            except ValueParseError as e:
                raise _RowError("DQ004", "price", f"price: {e}") from e
            if price <= 0:
                raise _RowError("DQ004", "price", "price must be more than zero")
            out.append(InvoiceLine(line, inv, day, supplier, ing, r.get("pack", ""), pq, pu,
                                   packs, price))
        except _RowError as e:
            issues.append(_issue("invoices.csv", line, e, r.get("ingredient", "")))
    return out, issues


def parse_recipes(text: str, ingredients: dict[str, Ingredient], menu: dict[str, MenuItem],
                  units: Units) -> tuple[list[RecipeLine], list[Finding]]:
    rows = _table(text, "recipes.csv")
    names = {r.get("recipe", "") for _, r in rows} - {""}
    out: list[RecipeLine] = []
    issues: list[Finding] = []
    seen: set[tuple[str, str]] = set()
    for line, r in rows:
        rec, comp = r.get("recipe", ""), r.get("component", "")
        try:
            if (rec, comp) in seen and rec:
                raise _RowError("DQ005", "component", f"recipe {rec} already lists {comp}")
            seen.add((rec, comp))
            _need(r, "recipe")
            if rec in ingredients:
                raise _RowError("DQ004", "recipe", f"recipe {rec} has the name of an "
                                "ingredient")
            if comp not in ingredients and comp not in names:
                raise _RowError("DQ002", "component", f"component {comp or '(blank)'} is "
                                "neither an ingredient nor a recipe")
            q, u = _qty(r, "quantity"), _unit(r, "unit", units)
            bq, bu = None, ""
            if r.get("batch_qty") or r.get("batch_unit"):
                bq, bu = _qty(r, "batch_qty"), _unit(r, "batch_unit", units)
            elif rec not in menu:
                raise _RowError("DQ004", "batch_qty", f"sub-recipe {rec} needs batch_qty and "
                                "batch_unit (what one batch makes)")
            out.append(RecipeLine(line, rec, comp, q, u, bq, bu))
        except _RowError as e:
            issues.append(_issue("recipes.csv", line, e, rec))
    return out, issues


def parse_sales(text: str, menu: dict[str, MenuItem]) -> tuple[list[Sale], list[Finding]]:
    out: list[Sale] = []
    issues: list[Finding] = []
    for line, r in _table(text, "sales.csv"):
        try:
            day = _date(r)
            item = r.get("item", "")
            if item not in menu:
                raise _RowError("DQ003", "item", f"item {item or '(blank)'} is not in menu.csv")
            q = r.get("quantity", "")
            if not q.isdigit() or int(q) == 0:
                raise _RowError("DQ004", "quantity", f"quantity {q!r} is not a whole number "
                                "above zero")
            flag = r.get("flag", "").lower()
            if flag not in FLAGS:
                raise _RowError("DQ004", "flag", f"flag {flag!r} is not blank, comp or void")
            out.append(Sale(line, day, item, int(q), flag))
        except _RowError as e:
            issues.append(_issue("sales.csv", line, e, r.get("item", "")))
    return out, issues


def parse_counts(text: str, ingredients: dict[str, Ingredient], units: Units
                 ) -> tuple[list[Count], list[Finding]]:
    out: list[Count] = []
    issues: list[Finding] = []
    seen: set[tuple[str, str]] = set()
    for line, r in _table(text, "counts.csv"):
        key = (r.get("date", ""), r.get("ingredient", ""))
        try:
            if key in seen:
                raise _RowError("DQ005", "ingredient", f"{key[1]} is counted twice on {key[0]}")
            seen.add(key)
            day = _date(r)
            ing = _ingredient(r, ingredients)
            out.append(Count(line, day, ing, _qty(r, "quantity", True),
                             _unit(r, "unit", units)))
        except _RowError as e:
            issues.append(_issue("counts.csv", line, e, r.get("ingredient", "")))
    return out, issues


def parse_waste(text: str, ingredients: dict[str, Ingredient], units: Units
                ) -> tuple[list[Waste], list[Finding]]:
    out: list[Waste] = []
    issues: list[Finding] = []
    for line, r in _table(text, "waste.csv"):
        try:
            day = _date(r)
            ing = _ingredient(r, ingredients)
            out.append(Waste(line, day, ing, _qty(r, "quantity"), _unit(r, "unit", units),
                             r.get("reason", "")))
        except _RowError as e:
            issues.append(_issue("waste.csv", line, e, r.get("ingredient", "")))
    return out, issues


def load_text(ingredients_csv: str, conversions_csv: str, invoices_csv: str, recipes_csv: str,
              menu_csv: str, sales_csv: str, counts_csv: str, waste_csv: str) -> Inputs:
    ingredients, units = parse_reference(ingredients_csv, conversions_csv)
    menu = parse_menu(menu_csv)
    inv, i1 = parse_invoices(invoices_csv, ingredients, units)
    rec, i2 = parse_recipes(recipes_csv, ingredients, menu, units)
    sal, i3 = parse_sales(sales_csv, menu)
    cnt, i4 = parse_counts(counts_csv, ingredients, units)
    was, i5 = parse_waste(waste_csv, ingredients, units)
    if not sal and not cnt:
        raise InputError("sales.csv and counts.csv have no usable rows")
    return Inputs(ingredients, units, menu, inv, rec, sal, cnt, was, i1 + i2 + i3 + i4 + i5)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as e:
        raise InputError(f"cannot read {path}: {e}") from e
    except UnicodeDecodeError as e:
        raise InputError(f"{path} is not UTF-8 text: {e}") from e


def load(folder: str | Path) -> Inputs:
    root = Path(folder)
    if not root.is_dir():
        raise InputError(f"cannot read {folder}: not a folder")
    return load_text(*(_read(root / name) for name in FILES))
