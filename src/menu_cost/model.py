"""Records read from the input files, and a finding."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction

from menu_cost.units import Units
from menu_cost.values import round_half_up

INGREDIENT_COLUMNS = ("ingredient", "category", "count_unit", "yield_pct")
CONVERSION_COLUMNS = ("ingredient", "from_unit", "to_unit", "factor")
INVOICE_COLUMNS = ("invoice", "date", "supplier", "ingredient", "pack", "pack_qty", "pack_unit",
                   "packs", "price")
RECIPE_COLUMNS = ("recipe", "component", "quantity", "unit", "batch_qty", "batch_unit")
MENU_COLUMNS = ("item", "category", "price", "active_from", "active_to")
SALES_COLUMNS = ("date", "item", "quantity", "flag")
COUNT_COLUMNS = ("date", "ingredient", "quantity", "unit")
WASTE_COLUMNS = ("date", "ingredient", "quantity", "unit", "reason")

CATEGORIES = ("protein", "produce", "dairy", "dry", "beverage")
FLAGS = ("", "comp", "void")


@dataclass(frozen=True)
class Ingredient:
    name: str
    category: str
    count_unit: str
    yield_pct: Fraction  # usable share after trim, 1 to 100

    def as_purchased(self, q: Fraction) -> Fraction:
        """Edible-portion quantity to the quantity that has to be bought before trim."""
        return q * 100 / self.yield_pct


@dataclass(frozen=True)
class MenuItem:
    item: str
    category: str
    price: int  # cents
    active_from: date
    active_to: date | None  # inclusive; None means still on the menu

    def active(self, d: date) -> bool:
        return self.active_from <= d and (self.active_to is None or d <= self.active_to)


@dataclass
class InvoiceLine:
    line: int
    invoice: str
    day: date
    supplier: str
    ingredient: str
    pack: str
    pack_qty: Fraction
    pack_unit: str
    packs: Fraction
    price: int  # cents a pack
    qty: Fraction | None = None  # total bought, in the ingredient's count unit
    unit_cost: Fraction | None = None  # cents per count unit, exact

    @property
    def total(self) -> int:
        return round_half_up(self.packs * self.price)


@dataclass(frozen=True)
class RecipeLine:
    line: int
    recipe: str
    component: str
    quantity: Fraction
    unit: str
    batch_qty: Fraction | None = None
    batch_unit: str = ""


@dataclass(frozen=True)
class Sale:
    line: int
    day: date
    item: str
    quantity: int
    flag: str = ""  # "", "comp" (made, not charged) or "void" (not made, not charged)


@dataclass(frozen=True)
class Count:
    line: int
    day: date
    ingredient: str
    quantity: Fraction
    unit: str


@dataclass(frozen=True)
class Waste:
    line: int
    day: date
    ingredient: str
    quantity: Fraction
    unit: str
    reason: str


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    rule: str
    severity: str
    subject: str  # the ingredient, menu item or recipe the row is about
    field: str
    text: str
    dollars: int = 0  # cents at issue, when the rule has a dollar size

    def key(self) -> tuple[str, int, str]:
        return (self.file, self.line, self.rule)


@dataclass
class Inputs:
    ingredients: dict[str, Ingredient]
    units: Units
    menu: dict[str, MenuItem]
    invoices: list[InvoiceLine]
    recipes: list[RecipeLine]
    sales: list[Sale]
    counts: list[Count]
    waste: list[Waste]
    issues: list[Finding] = field(default_factory=list)

    @property
    def count_dates(self) -> list[date]:
        return sorted({c.day for c in self.counts})

    @property
    def as_of(self) -> date:
        """The last count date, or the last sale when nothing was counted."""
        days = self.count_dates or sorted({s.day for s in self.sales})
        if not days:
            raise ValueError("no count dates and no sales")
        return days[-1]
