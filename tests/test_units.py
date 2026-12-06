"""Units: three kinds, exact conversion inside a kind, bridges only per ingredient."""

from fractions import Fraction

import pytest
from helpers import CONVERSIONS_CSV, INGREDIENTS_CSV

from menu_cost.loader import InputError, parse_reference
from menu_cost.units import BASE, Units

ING, U = parse_reference(INGREDIENTS_CSV, CONVERSIONS_CSV)


@pytest.mark.parametrize("q,frm,to,out", [
    ("1", "kg", "g", Fraction(1000)), ("500", "g", "kg", Fraction(1, 2)),
    ("1", "lb", "kg", Fraction(45359237, 100000000)), ("1", "l", "ml", Fraction(1000)),
    ("2", "dozen", "each", Fraction(24)), ("1", "cup", "ml", Fraction(2365882365, 10 ** 7)),
    ("3", "tbsp", "ml", Fraction(3 * 1478676478125, 10 ** 11)), ("0", "kg", "g", Fraction(0)),
    ("24", "each", "dozen", Fraction(2))])
def test_convert_inside_a_kind(q, frm, to, out):
    assert U.convert(Fraction(q), frm, to) == out


@pytest.mark.parametrize("frm,to", [("kg", "l"), ("each", "g"), ("ml", "each"),
                                    ("cup", "g"), ("dozen", "kg")])
def test_no_bridge_no_conversion(frm, to):
    assert U.convert(Fraction(1), frm, to) is None
    assert U.convert(Fraction(1), frm, to, "beef") is None


def test_bridge_for_one_ingredient_only():
    assert U.convert(Fraction(1), "cup", "g", "flour") == 125
    assert U.convert(Fraction(1), "cup", "kg", "flour") == Fraction(1, 8)
    assert U.convert(Fraction(1), "cup", "g", "tomato") is None


def test_bridge_works_backwards_and_through_other_units():
    assert U.convert(Fraction(125), "g", "cup", "flour") == 1
    half_cup_in_tbsp = U.convert(Fraction(62.5), "g", "tbsp", "flour")
    assert half_cup_in_tbsp == Fraction(2365882365, 10 ** 7) / 2 / Fraction(1478676478125,
                                                                            10 ** 11)


@pytest.mark.parametrize("unit", ["parsec", "", "KG"])
def test_unknown_units(unit):
    assert U.convert(Fraction(1), unit, "g") is None and not U.known(unit)


def test_base_units_are_known_with_kinds():
    u = Units()
    assert set(BASE) <= set(u.kind) and u.kind["g"] == "mass" and u.kind["each"] == "count"


def test_define_chains_on_a_defined_unit():
    u = Units()
    u.define("kg", "g", Fraction(1000))
    u.define("tonne", "kg", Fraction(1000))
    assert u.convert(Fraction(1), "tonne", "g") == 1_000_000


@pytest.mark.parametrize("rows,msg", [
    (",kg,g,1000\n,kg,g,1000\n", "defined earlier"),
    (",kg,stone,1000\n", "must be g, ml, each"),
    (",kg,g,0\n", "more than zero"),
    (",kg,g,x\n", "factor"),
    (",,g,1\n", "cannot be blank"),
    (",kg,g,1000\nbeef,kg,g,1\n", "must bridge two kinds"),
    (",kg,g,1000\nghost,kg,l,1\n", "not in ingredients.csv"),
    (",kg,g,1000\nbeef,kg,pint,1\n", "known units")])
def test_bad_conversions_stop_the_run(rows, msg):
    ing = "ingredient,category,count_unit,yield_pct\nbeef,protein,kg,100\n"
    with pytest.raises(InputError, match=msg):
        parse_reference(ing, "ingredient,from_unit,to_unit,factor\n" + rows)
