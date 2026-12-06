"""Units of measure: three kinds (mass, volume, count) that are never mixed without a bridge.

Every unit is defined in conversions.csv against one of the three base units, g, ml and each,
so a kilogram is 1000 g and a cup is 236.588 ml. Converting inside one kind is exact fraction
arithmetic. Crossing kinds (a cup of flour to grams, an egg to grams) needs a row in
conversions.csv for that ingredient; with no such row the conversion fails and the caller says
so, it never guesses a density.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction

BASE = {"g": "mass", "ml": "volume", "each": "count"}
KINDS = ("mass", "volume", "count")


@dataclass
class Units:
    kind: dict[str, str] = field(default_factory=lambda: dict(BASE))
    to_base: dict[str, Fraction] = field(default_factory=lambda: {u: Fraction(1) for u in BASE})
    # ingredient -> bridges (unit a, unit b, how many b in one a), a and b of different kinds
    bridges: dict[str, list[tuple[str, str, Fraction]]] = field(default_factory=dict)

    def known(self, unit: str) -> bool:
        return unit in self.kind

    def define(self, unit: str, base_of: str, factor: Fraction) -> None:
        """One `unit` is `factor` of the known unit `base_of`."""
        self.kind[unit] = self.kind[base_of]
        self.to_base[unit] = factor * self.to_base[base_of]

    def bridge(self, ingredient: str, a: str, b: str, factor: Fraction) -> None:
        self.bridges.setdefault(ingredient, []).append((a, b, factor))

    def convert(self, q: Fraction, frm: str, to: str, ingredient: str = "") -> Fraction | None:
        """q of `frm` in `to`, or None when the units are unknown or of different kinds with
        no bridge for this ingredient."""
        if frm not in self.kind or to not in self.kind:
            return None
        if self.kind[frm] == self.kind[to]:
            return q * self.to_base[frm] / self.to_base[to]
        for a, b, f in self.bridges.get(ingredient, []):
            for x, y, ff in ((a, b, f), (b, a, 1 / f)):
                if self.kind[x] == self.kind[frm] and self.kind[y] == self.kind[to]:
                    return (q * self.to_base[frm] / self.to_base[x] * ff * self.to_base[y]
                            / self.to_base[to])
        return None
