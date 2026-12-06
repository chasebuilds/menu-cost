"""Loading: reference files stop the run, row files get one data-quality error per bad row."""

import pytest
from helpers import (
    CONVERSIONS_CSV,
    COUNTS,
    INGREDIENTS_CSV,
    INVOICES,
    MENU,
    RECIPES,
    SALES,
    count,
    counts_of,
    inv,
    load,
    menu_row,
    rline,
    sale,
    texts,
    waste,
)

from menu_cost.loader import FILES, InputError, load_text, parse_menu, parse_reference
from menu_cost.loader import load as load_folder


def test_clean_world_loads_without_issues():
    inp = load()
    assert not inp.issues and len(inp.invoices) == 12 and len(inp.recipes) == 11
    assert len(inp.ingredients) == 6 and len(inp.menu) == 5
    assert inp.as_of.isoformat() == "2026-02-08"


def test_files_are_the_eight_inputs():
    assert FILES == ("ingredients.csv", "conversions.csv", "invoices.csv", "recipes.csv",
                     "menu.csv", "sales.csv", "counts.csv", "waste.csv")


@pytest.mark.parametrize("row,rule", [
    (inv("beef", "2026-02-30"), "DQ001"), (inv("beef", "02/05/2026"), "DQ001"),
    (inv("veal"), "DQ002"), (inv("beef", "2026-02-06", price="1O5.00"), "DQ004"),
    (inv("beef", "2026-02-06", price="0.00"), "DQ004"),
    (inv("beef", "2026-02-06", pack_qty="0"), "DQ004"),
    (inv("beef", "2026-02-06", pack_qty="ten"), "DQ004"),
    (inv("beef", "2026-02-06", pack_unit="crate"), "DQ004"),
    (inv("beef", "2026-02-06", packs="-1"), "DQ004"),
    (inv("beef", "2026-02-06", supplier=""), "DQ004"),
    (inv("beef", "2026-02-05", invoice="I-2026-02-05"), "DQ005")])
def test_invoice_row_errors(row, rule):
    assert counts_of(invoices=INVOICES + [row]) == {rule: 1}


@pytest.mark.parametrize("row,rule", [
    (sale("Burger", "1", "2026-02-31"), "DQ001"), (sale("Burgr"), "DQ003"),
    (sale("", "1"), "DQ003"), (sale("Burger", "two"), "DQ004"), (sale("Burger", "0"), "DQ004"),
    (sale("Burger", "1.5"), "DQ004"), (sale("Burger", "-1"), "DQ004"),
    (sale("Burger", "1", flag="gift"), "DQ004")])
def test_sales_row_errors(row, rule):
    assert counts_of(sales=SALES + [row]) == {rule: 1}


@pytest.mark.parametrize("row,rule", [
    (count("beef", "1", "2026-13-01"), "DQ001"), (count("veal", "1", "2026-02-08"), "DQ002"),
    (count("beef", "4,5", "2026-02-04"), "DQ004"),
    (count("beef", "1", "2026-02-04", "bag"), "DQ004"),
    (count("beef", "9", "2026-02-08"), "DQ005")])
def test_count_row_errors(row, rule):
    assert counts_of(counts=COUNTS + [row]) == {rule: 1}


@pytest.mark.parametrize("row,rule", [
    (waste("beef", "1", date="07/14/2026"), "DQ001"), (waste("veal", "1"), "DQ002"),
    (waste("beef", "0"), "DQ004"), (waste("beef", "x"), "DQ004"),
    (waste("beef", "1", "bushel"), "DQ004")])
def test_waste_row_errors(row, rule):
    assert counts_of(wastes=[row]) == {rule: 1}


@pytest.mark.parametrize("row,rule", [
    (rline("Burger", "basil leaves", "3", "g"), "DQ002"),
    (rline("Burger", "beef", "10", "g"), "DQ005"),
    (rline("Burger", "oil", "0", "ml"), "DQ004"),
    (rline("Burger", "oil", "5", "drops"), "DQ004"),
    (rline("glaze", "oil", "5", "ml"), "DQ004"),
    (rline("beef", "oil", "5", "ml"), "DQ004"),
    (rline("", "oil", "5", "ml"), "DQ004")])
def test_recipe_row_errors(row, rule):
    assert counts_of(recipes=RECIPES + [row]) == {rule: 1}


def test_a_bad_row_is_listed_once_under_its_first_error():
    an_rules = counts_of(sales=SALES + [sale("Burgr", "two", "2026-02-31")])
    assert an_rules == {"DQ001": 1}


def test_bad_rows_leave_the_analysis():
    inp = load(sales=SALES + [sale("Burger", "two")])
    assert len(inp.sales) == 3 and inp.issues[0].file == "sales.csv"
    assert inp.issues[0].line == 5 and inp.issues[0].severity == "error"


def test_byte_order_mark_is_read():
    t = list(texts())
    t[4] = "﻿" + t[4]
    inp = load_text(*t)
    assert inp.menu["Burger"].price == 1200


def test_column_names_are_case_and_space_tolerant():
    t = list(texts())
    t[5] = t[5].replace("date,item,quantity,flag", " Date , ITEM,Quantity,flag")
    assert len(load_text(*t).sales) == 3


@pytest.mark.parametrize("index,name", [(2, "invoices.csv"), (3, "recipes.csv"),
                                        (5, "sales.csv"), (6, "counts.csv"), (7, "waste.csv")])
def test_missing_columns(index, name):
    t = list(texts())
    t[index] = "nothing,here\n1,2\n"
    with pytest.raises(InputError, match=name):
        load_text(*t)


@pytest.mark.parametrize("menu,msg", [
    ([menu_row("Burger"), menu_row("Burger")], "duplicate item"),
    ([menu_row("Burger", price="0.00")], "more than zero"),
    ([menu_row("Burger", price="abc")], "not an amount"),
    ([menu_row("Burger", active_from="2026-02-30")], "not a real date"),
    ([menu_row("Burger", active_from="2026-03-01", active_to="2026-02-01")], "before"),
    ([menu_row("", "main")], "cannot be blank")])
def test_menu_errors_stop_the_run(menu, msg):
    with pytest.raises(InputError, match=msg):
        load(menu=menu)


def test_empty_menu():
    with pytest.raises(InputError, match="no items"):
        parse_menu("item,category,price,active_from,active_to\n")


@pytest.mark.parametrize("ing,msg", [
    ("beef,protein,kg,100\nbeef,protein,kg,100\n", "duplicate ingredient"),
    ("beef,meat,kg,100\n", "category must be one of"),
    ("beef,protein,bag,100\n", "count_unit"),
    ("beef,protein,kg,0\n", "from 1 to 100"),
    ("beef,protein,kg,120\n", "from 1 to 100"),
    ("beef,protein,kg,x\n", "yield_pct"),
    (",protein,kg,100\n", "cannot be blank"),
    ("", "no ingredients")])
def test_ingredient_errors_stop_the_run(ing, msg):
    with pytest.raises(InputError, match=msg):
        parse_reference("ingredient,category,count_unit,yield_pct\n" + ing, CONVERSIONS_CSV)


def test_inactive_menu_dates_are_read():
    m = load().menu["Old dish"]
    assert m.active_to.isoformat() == "2026-01-31" and m.active_from.isoformat() == "2026-01-01"


def test_no_sales_and_no_counts_is_an_error():
    with pytest.raises(InputError, match="no usable rows"):
        load(sales=[], counts=[])


def test_load_folder(tmp_path):
    for name, text in zip(FILES, texts(), strict=True):
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert len(load_folder(tmp_path).sales) == 3


def test_load_missing_folder(tmp_path):
    with pytest.raises(InputError, match="not a folder"):
        load_folder(tmp_path / "nope")


def test_load_missing_file(tmp_path):
    for name, text in zip(FILES[:-1], texts()[:-1], strict=True):
        (tmp_path / name).write_text(text, encoding="utf-8")
    with pytest.raises(InputError, match="cannot read"):
        load_folder(tmp_path)


def test_not_utf8(tmp_path):
    for name, text in zip(FILES, texts(), strict=True):
        (tmp_path / name).write_text(text, encoding="utf-8")
    (tmp_path / "waste.csv").write_bytes(b"date,ingredient\n\xff\xfe\n")
    with pytest.raises(InputError, match="UTF-8"):
        load_folder(tmp_path)


def test_reference_data_is_the_test_kitchen():
    ing, units = parse_reference(INGREDIENTS_CSV, CONVERSIONS_CSV)
    assert ing["tomato"].yield_pct == 80 and units.known("dozen")


def test_menu_fixture_has_one_inactive_item():
    assert [m["item"] for m in MENU if m["active_to"]] == ["Old dish"]
