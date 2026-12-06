"""The story finder: patterns the measures show, found by plain rules, never named in advance.

1. Price creep: the ingredient whose unit price rose most from the first count date to the
   last, by at least story_min_rise_pct, and the menu items that use it whose food cost
   percent was at or under target at first-date prices and is above target at last-date
   prices (with one menu price each in menu.csv, the price did not move).
2. Variance: the counted ingredient whose actual usage ran above theoretical usage by more
   than the tolerance, after logged waste, in at least story_min_period_share percent of its
   measured periods (and at least story_min_periods of them), with the largest unexplained
   dollars. It is framed as something to investigate, never as a conclusion about anyone.
"""

from __future__ import annotations

from typing import Any

from menu_cost.costing import Recipes
from menu_cost.policy import Policy
from menu_cost.values import money, per_unit

INVESTIGATE = "To investigate: portioning, receiving or recipe accuracy."


def _p(v: float) -> str:
    return f"{v:.1f}%"


def find_story(rec: Recipes, plates: list[dict[str, Any]], creep: list[dict[str, Any]],
               summary: list[dict[str, Any]], dates: list[str], pol: Policy
               ) -> dict[str, Any] | None:
    price = None
    for c in creep:  # sorted by rise, largest first
        if c["change_pct"] < pol.story_min_rise_pct:
            break
        crossed = [r for r in plates
                   if r["complete"] and r["complete_start"] and r["target"] is not None
                   and r["fc_start"] <= r["target"] < r["fc"]
                   and c["ingredient"] in rec.expand(r["item"]).usage]
        if crossed:
            price = {**c, "items": [{k: r[k] for k in ("item", "category", "price", "fc_start",
                                                        "fc", "target", "cost_start", "cost")}
                                    for r in crossed]}
            break
    variance = None
    for s in summary:  # sorted by unexplained dollars, largest first
        if (s["measured"] >= pol.story_min_periods
                and s["over"] * 100 >= pol.story_min_period_share * s["measured"]
                and s["unexplained_cost"] > 0):
            variance = {k: s[k] for k in ("ingredient", "unit", "measured", "over",
                                          "unexplained_pct", "unexplained_cost", "waste_cost",
                                          "variance_cost")}
            break
    if not price and not variance:
        return None
    parts = []
    if price:
        x = price
        sup = (f"; the supplier changed from {x['supplier_first']} to {x['supplier_last']} "
               f"on {x['switched']}" if x["switched"] else "")
        items = "; ".join(
            f"{i['item']} from {_p(i['fc_start'])} to {_p(i['fc'])} of its "
            f"{money(i['price'])} menu price (plate cost {money(i['cost_start'])} to "
            f"{money(i['cost'])}, {i['category']} target {i['target']:g}%)" for i in x["items"])
        n = len(x["items"])
        parts.append(
            f"The unit price of {x['ingredient']} rose {_p(x['change_pct'])}, from "
            f"{money(x['first'])} to {money(x['last'])} {per_unit(x['unit'])}, between "
            f"{dates[0]} and {dates[-1]}{sup}. With menu prices unchanged, {n} menu item"
            f"{'s' if n != 1 else ''} that use{'s' if n == 1 else ''} it moved above target: "
            f"{items}.")
    if variance:
        v = variance
        lead = "Separately, " if price else ""
        parts.append(
            f"{lead}{v['ingredient']} used more than its recipes account for in {v['over']} "
            f"of {v['measured']} count periods: actual usage ran {_p(v['unexplained_pct'])} "
            f"above theoretical usage after logged waste was taken out, "
            f"{money(v['unexplained_cost'])} over the window, while logged waste of "
            f"{money(v['waste_cost'])} is shown on its own. {INVESTIGATE}")
    return {"price": price, "variance": variance, "text": " ".join(parts)}
