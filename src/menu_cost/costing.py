"""Unit prices from invoices, the recipe graph, and plate costs.

An invoice line's unit price is its line total over the quantity bought, both in the
ingredient's count unit, as an exact fraction of a cent. The cost method says which lines
price an ingredient on a date (see policy.py). A recipe line names an ingredient or another
recipe (a sub-recipe, such as a sauce made in batches). An ingredient line is the edible
portion; it is divided by the ingredient's yield to get what has to be bought. A sub-recipe
line takes its share of one batch. Sub-recipes roll up to any depth; a cycle is reported and
the recipes on it get no complete cost.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction

from menu_cost.model import Inputs, InvoiceLine, RecipeLine
from menu_cost.policy import Policy
from menu_cost.values import round_half_up


class PriceBook:
    """Unit prices per ingredient, in cents per count unit, by date."""

    def __init__(self, inp: Inputs, pol: Policy) -> None:
        self.method, self.days = pol.cost_method, pol.average_days
        self.lines: dict[str, list[InvoiceLine]] = {}
        for x in sorted(inp.invoices, key=lambda x: (x.day, x.line)):
            ing = inp.ingredients[x.ingredient]
            q = inp.units.convert(x.packs * x.pack_qty, x.pack_unit, ing.count_unit,
                                  x.ingredient)
            x.qty, x.unit_cost = (q, Fraction(x.packs * x.price) / q) if q else (None, None)
            if x.unit_cost is not None:
                self.lines.setdefault(x.ingredient, []).append(x)

    def price(self, ing: str, d: date) -> Fraction | None:
        """Cents per count unit on day d by the cost method, None with no line by then."""
        xs = [x for x in self.lines.get(ing, []) if x.day <= d]
        if not xs:
            return None
        if self.method == "weighted_average":
            recent = [x for x in xs if x.day > d - timedelta(days=self.days)]
            if recent:
                qty = sum((x.qty or Fraction(0) for x in recent), Fraction(0))
                return sum((x.packs * x.price for x in recent), Fraction(0)) / qty
        return xs[-1].unit_cost

    def price_or_first(self, ing: str, d: date) -> Fraction | None:
        """The price on d, or the first known price when the first line is later than d."""
        p = self.price(ing, d)
        if p is None and self.lines.get(ing):
            return self.lines[ing][0].unit_cost
        return p


@dataclass
class Expansion:
    """What one portion (or one batch) of a recipe takes, ingredient by ingredient, in each
    ingredient's count unit as purchased (yield applied)."""

    usage: dict[str, Fraction] = field(default_factory=dict)
    problems: list[tuple[str, RecipeLine]] = field(default_factory=list)  # (rule, line)


class Recipes:
    def __init__(self, inp: Inputs) -> None:
        self.inp = inp
        self.lines: dict[str, list[RecipeLine]] = {}
        for r in inp.recipes:
            self.lines.setdefault(r.recipe, []).append(r)
        self.batch: dict[str, tuple[Fraction, str]] = {}
        for name, rs in self.lines.items():
            for r in rs:
                if r.batch_qty is not None:
                    self.batch[name] = (r.batch_qty, r.batch_unit)
                    break
        self.back_edges = self._cycles()
        self._memo: dict[str, Expansion] = {}

    def _cycles(self) -> list[RecipeLine]:
        """Lines that close a cycle, found by one depth-first walk in name order."""
        state: dict[str, int] = {}
        found: list[RecipeLine] = []

        def walk(name: str) -> None:
            state[name] = 1
            for r in self.lines.get(name, []):
                if r.component not in self.lines:
                    continue
                s = state.get(r.component, 0)
                if s == 1:
                    found.append(r)
                elif s == 0:
                    walk(r.component)
            state[name] = 2

        for name in sorted(self.lines):
            if state.get(name, 0) == 0:
                walk(name)
        return found

    def expand(self, name: str) -> Expansion:
        if name not in self._memo:
            self._memo[name] = self._expand(name, ())
        return self._memo[name]

    def _expand(self, name: str, path: tuple[str, ...]) -> Expansion:
        out = Expansion()
        units, ings = self.inp.units, self.inp.ingredients
        for r in self.lines.get(name, []):
            if r.component in self.lines:
                if r.component in path or r.component == name:
                    out.problems.append(("MC003", r))
                    continue
                bq, bu = self.batch.get(r.component, (Fraction(1), "each"))
                share = units.convert(r.quantity, r.unit, bu)
                if share is None:
                    out.problems.append(("MC002", r))
                    continue
                sub = self._expand(r.component, (*path, name))
                f = share / bq
                for k, v in sub.usage.items():
                    out.usage[k] = out.usage.get(k, Fraction(0)) + v * f
                out.problems += sub.problems
            else:
                ing = ings[r.component]
                q = units.convert(r.quantity, r.unit, ing.count_unit, r.component)
                if q is None:
                    out.problems.append(("MC002", r))
                    continue
                out.usage[r.component] = (out.usage.get(r.component, Fraction(0))
                                          + ing.as_purchased(q))
        return out

    def has(self, name: str) -> bool:
        return name in self.lines


@dataclass
class PlateCost:
    cents: int
    complete: bool
    missing: list[str]  # why the cost is a lower bound


def plate_cost(rec: Recipes, book: PriceBook, item: str, d: date,
               first_known: bool = False) -> PlateCost:
    """Cost of one portion on day d, rounded half up on the cent once."""
    if not rec.has(item):
        return PlateCost(0, False, ["no recipe"])
    ex = rec.expand(item)
    total = Fraction(0)
    missing = sorted({f"{rule} line {r.line}" for rule, r in ex.problems})
    for ing, q in sorted(ex.usage.items()):
        p = book.price_or_first(ing, d) if first_known else book.price(ing, d)
        if p is None:
            missing.append(f"no price for {ing}")
        else:
            total += q * p
    return PlateCost(round_half_up(total), not missing, missing)
