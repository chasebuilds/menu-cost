# menu-cost

[![ci](https://github.com/chasebuilds/menu-cost/actions/workflows/ci.yml/badge.svg)](https://github.com/chasebuilds/menu-cost/actions) ![python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue) ![license MIT](https://img.shields.io/badge/license-MIT-green)

Restaurant food cost analytics run on the files a kitchen already keeps: supplier invoices,
recipes (with sub-recipes such as sauces and doughs), POS sales with comps and voids, weekly
inventory counts and a waste log. It prices every ingredient from its invoices, costs every
plate with yield and sub-recipes rolled up, shows food cost percent against a target per menu
category, sorts the menu into menu engineering quadrants, tracks ingredient price creep, and
sets theoretical usage against actual usage between counts, with logged waste on its own line.
Ten review rules `MC001` to `MC010` and five data-quality rules `DQ001` to `DQ005` say where the
files disagree. Output is text, JSON, CSV and a single-file HTML report with inline SVG charts,
tabs, and light and dark themes.

**Who it's for:** chefs, kitchen managers and restaurant owners who want to know what each
plate really costs at today's invoice prices, which menu prices have fallen behind their
suppliers, and which ingredients leave the kitchen faster than the recipes say they should.

**All data in this repository is synthetic.** The demo comes from a seeded generator in the
repo and describes Synthetic Bistro (fictional), a 21-item menu bought from seven invented
suppliers (Northfield Provisions, Copperline Meats, Riverbend Produce, Hilltop Dairy,
Lakeshore Seafood, Granary Dry Goods and Summit Beverage Supply). There are no real brands, no
staff, no guests and no names of people anywhere in the files. Do not put a real restaurant's
invoices into the demo folders, an issue or a pull request.

**This is a review tool, not accounting advice.** A finding is a difference in the records
worth a second look, not a conclusion about anyone: a price jump can be a real market move, a
missing count can be a sheet left on a clipboard, and usage above the recipes can come from
portion sizes, a short delivery or a recipe card that is out of date. The report frames every
variance as something to investigate: portioning, receiving or recipe accuracy. Every
threshold in `policy.toml` is a local example, not an industry standard.

![Overview of the menu-cost report, light theme](docs/overview-light.png)

![Usage tab with theoretical against actual usage by count period, dark theme](docs/usage-dark.png)

[Live example report](https://chasebuilds.github.io/menu-cost/example-report.html) (the committed demo, rendered from synthetic data).

## What it answers

Numbers below are from the committed synthetic demo (`examples/demo`, 17 weekly counts on
Sundays from 2026-06-07 to 2026-09-27, so 16 count periods, 42 ingredients and 21 menu items).

- How clean are the files? 1,189 invoice rows, 132 recipe rows, 2,615 sales rows, 610 count rows and 220 waste rows; 10 rows have a data-quality error and leave the analysis, which keeps 1,186 invoice lines, 131 recipe lines, 2,611 sales rows, 609 count rows and 219 waste rows. Every rule fires exactly the number of times the generator planted it, and nothing else fires, on the main seed and on seeds 1 to 4.
- What does the menu earn and cost? Food sales were $458,924.25 on 41,391 items sold (comps of 128 items and voids of 57 items are kept out of sales, though comps are made and so count in theoretical usage). Theoretical food cost is 24.1%: plate cost at the last count date times items sold, over food sales, for the 18 items with a complete cost.
- Which plates are above target? 3 items. Beef ragu pappardelle at 37.2% and Bistro burger at 36.2% against the 32% main target, and Grilled salmon at 37.2%, which was above target from the first week. The prices tab works out the menu price that would bring each back under target, rounded up to the next 25 cents: Beef ragu pappardelle $11.00 to $13.00, Bistro burger $13.00 to $14.75 and Grilled salmon $17.25 to $20.25.
- What changed, and why? The unit price of ground beef rose 43.3%, from $9.82 to $14.07 a kg, between 2026-06-07 and 2026-09-27; the supplier changed from Northfield Provisions to Copperline Meats on 2026-07-09. With menu prices unchanged, 2 menu items that use it moved above target: Beef ragu pappardelle from 30.0% to 37.2% of its $11.00 menu price (plate cost $3.30 to $4.09, main target 32%); Bistro burger from 29.9% to 36.2% of its $13.00 menu price (plate cost $3.89 to $4.70, main target 32%). Separately, mozzarella used more than its recipes account for in 13 of 16 count periods: actual usage ran 12.5% above theoretical usage after logged waste was taken out, $522.14 over the window, while logged waste of $83.46 is shown on its own. To investigate: portioning, receiving or recipe accuracy. The code finds both from the files; neither ingredient is named in the story finder, and the three mozzarella periods near zero are planted so the pattern is not perfect.
- Where does usage differ from the recipes? Over the 570 measured ingredient-periods, theoretical usage was $97,085.55 and actual usage $94,535.86, a variance of -$2,549.69, of which logged waste is $1,480.45 and the unexplained part -$4,030.14. That negative total does not mean the kitchen used less food than it bought: it is mostly potatoes (-$3,471.19) and onions (-$1,477.16), used less than theoretical in every period because two Pork shoulder recipe lines are typos (1,500 g of potatoes and 500 g of onions in one portion), which `MC010` flags. So the headline leaves out every counted ingredient named on a recipe line with an open review finding and shows it on its own line. Without them, over 538 ingredient-periods, the variance is $2,273.05, logged waste $1,354.84 and the unexplained part $918.21, made of $1,330.02 over and -$411.81 under, each ingredient netted over the window. Dollars of different ingredients are added only as dollars; quantities never are.
- What should be reviewed? 20 review findings on 15 recipes, items and ingredients.

Planted in the demo: two rows each for `DQ001` to `DQ005`; `MC001` 2, `MC002` 2, `MC003` 1, `MC004` 3, `MC005` 2, `MC006` 1, `MC007` 2, `MC008` 2, `MC009` 3 and `MC010` 2. Noise that must not fire is planted too: weekday and holiday swings in sales, comps and voids, invoice prices that wobble week to week, partial cases, waste with five reasons, an over or under bias of up to 2.5% per ingredient with count noise on top, a seasonal item retired on 2026-08-31 and a dessert added on 2026-07-01, and a supplier change that also changes the pack (a 20 lb case instead of 4 x 2.5 kg).

- Stdlib only at runtime (Python 3.11+). No dependencies.
- 1199 tests (the suite collects 1199 when this was written), ruff clean.
- Everything is deterministic: the generator is seeded with `random.Random(int)`, quantities are exact fractions, money is whole cents rounded half up once, and every check is plain code.
- Related: [inv-valuation](https://github.com/chasebuilds/inv-valuation), inventory costing, and
  [bom-cost](https://github.com/chasebuilds/bom-cost), bill of materials cost rollup, built
  the same way.

## Quickstart

```text
pip install -e ".[dev]"
menu-cost demo examples/demo
menu-cost check examples/demo
menu-cost check examples/demo --rule MC004
menu-cost report examples/demo
menu-cost report examples/demo --format html -o report.html
menu-cost report examples/demo --format json
menu-cost report examples/demo --cost-method weighted_average
menu-cost policy -o my-policy.toml
menu-cost report my-kitchen --policy my-policy.toml
menu-cost rules
```

`check` writes every finding as CSV and exits 1 when any data-quality error exists; review
findings alone exit 0. The path is a folder holding the eight CSV files below. The HTML report
opens a tab from the query string, such as `report.html?tab=usage&theme=dark`.

## Input

Money has up to two decimals (`54.00`; commas and a leading `$` are allowed) and is read
straight into whole cents. Quantities have up to twelve decimals and are read as exact
fractions. Dates are `YYYY-MM-DD`.

`ingredients.csv` (reference data; any error stops the run with its line number):
`ingredient, category, count_unit, yield_pct`. Category is protein, produce, dairy, dry or
beverage; `count_unit` is the unit the ingredient is counted and priced in.

`conversions.csv` (reference data): `ingredient, from_unit, to_unit, factor`. A row with a
blank ingredient defines a unit inside one kind (mass from `g`, volume from `ml`, count from
`each`, or from a unit defined above it). A row with an ingredient bridges two kinds for that
ingredient only, such as one cup of flour weighing 125 g.

`menu.csv` (reference data): `item, category, price, active_from` and optional `active_to`.

`invoices.csv`: `invoice, date, supplier, ingredient, pack, pack_qty, pack_unit, packs, price`,
one row per ingredient on an invoice, with `price` per pack.

`recipes.csv`: `recipe, component, quantity, unit` and optional `batch_qty, batch_unit`. A
component is an ingredient or another recipe. A recipe that is not a menu item is a
sub-recipe and needs `batch_qty` and `batch_unit` (what one batch makes).

`sales.csv`: `date, item, quantity` and optional `flag` (blank for a sale, `comp` or `void`).

`counts.csv`: `date, ingredient, quantity, unit`, counted after close on the date. Every
count date in the file starts or ends a count period.

`waste.csv`: `date, ingredient, quantity, unit` and optional `reason`.

## Definitions

| Term | Meaning |
| --- | --- |
| count unit | the unit an ingredient is counted and priced in (kg, l, each). Quantities of one ingredient are converted to it; quantities of different ingredients are never added together |
| yield | `yield_pct`, the edible share of what is bought. A recipe line is the edible portion, so the as-purchased quantity is the quantity times 100 over the yield |
| unit price | an invoice line's total (packs times price per pack) over the quantity bought in the count unit, as an exact fraction of a cent |
| cost method | `cost_method` ("latest"): the unit price of the latest invoice line on or before the date. "weighted_average" averages every line in the last `average_days` (28) days, weighted by quantity, and falls back to the latest line |
| plate cost | the as-purchased quantity of every ingredient in one portion, with sub-recipes rolled up by their share of one batch, times its unit price, rounded half up once. A plate cost is complete only when every line has a price and a conversion; an item with no recipe has no cost, shown as "-", never $0.00 |
| food cost percent | plate cost over menu price for an item; for a category or the menu, plate cost times items sold over food sales, for items with a complete cost |
| target | the food cost percent a category should stay under, from `[targets]` (starter 28%, main 32%, dessert 26%, drink 22%) |
| food sales | items sold (not comps, not voids) times the menu price, in the window from the day after the first count to the last count |
| count period | from the day after one count date to the next count date, inclusive |
| theoretical usage | items sold plus comps in the period (voids are not made) times the as-purchased quantity per portion |
| actual usage | opening count plus purchases (invoice lines dated in the period) less closing count |
| logged waste | waste.csv rows dated in the period, shown on its own line |
| variance | actual usage less theoretical usage |
| unexplained | variance less logged waste. A period is over or under when the unexplained part is more than `variance_tolerance_pct` (5%) of theoretical usage; each dollar column is rounded on its own, so variance dollars are exactly actual less theoretical dollars. The overview tiles leave out any counted ingredient named on a recipe line with an open review finding (its theoretical usage cannot be trusted), name it with its own unexplained dollars, and show unexplained over and under apart |
| menu engineering | within each category, an item is popular when its share of items sold is at least `popularity_pct` (70%) of an even share, and high margin when its contribution margin (menu price less plate cost) is at least the sold-weighted average. Star, Plowhorse, Puzzle and Dog follow from the two |
| price creep | an ingredient's unit price on every count date by the cost method, with the change from the first to the last and the supplier on each end |
| price to target | for an item above target, the menu price that brings it to target, rounded up to the next 25 cents, and what it adds at the window's volume |
| story | the ingredient whose unit price rose most, by at least `story_min_rise_pct` (15%), with the items that use it that were at or under target at first-date prices and are above it at last-date prices; and, separately, the counted ingredient over in at least `story_min_period_share` (75%) of at least `story_min_periods` (4) measured periods, with the largest unexplained dollars |

A row with a data-quality error leaves the analysis: it is in no measure and no check. A
review finding never removes a row. Dollars and counts are never added together, and a tile
note explains where counts overlap (items, ingredients, recipe lines and findings).

## Rules

| Rule | Severity | What it flags |
| --- | --- | --- |
| DQ001 | error | Unreadable date (not a real date, or not `YYYY-MM-DD`) |
| DQ002 | error | Unknown ingredient: a row names an ingredient not in `ingredients.csv`, or a recipe component that is neither an ingredient nor a recipe |
| DQ003 | error | Unknown menu item: a sales row names an item not in `menu.csv` |
| DQ004 | error | Unreadable value: a blank field, a quantity or price that does not read or is not above zero, an unknown unit or flag, a sub-recipe without a batch |
| DQ005 | error | Duplicate row: an invoice with two lines for one ingredient, a recipe listing a component twice, an ingredient counted twice on one date (the later row) |
| MC001 | review | Recipe uses an ingredient with no invoice line on or before the last count date, so it has no price |
| MC002 | review | Unit cannot convert: a recipe, invoice, count or waste unit with no path to the count unit for that ingredient |
| MC003 | review | Sub-recipe cycle: a recipe that leads back to itself |
| MC004 | review | Invoice unit price more than `price_jump_pct` (15%) above the ingredient's previous line |
| MC005 | review | Pack unit differs from the unit the same supplier has used most for that ingredient |
| MC006 | review | Menu item sold with no recipe (once per item) |
| MC007 | review | Sales for an item outside its active dates (once per row) |
| MC008 | review | Negative actual usage in a period: a count to check |
| MC009 | review | Count missing on a count date for an ingredient counted on other dates and used next to that date |
| MC010 | review | Recipe quantity in one portion over `[portion_max]` for its category (such as 450 g of protein) or over `portion_max_each` (6) for count units |

## Scope

This is an analytics sketch built from general knowledge of how kitchens cost recipes and
compare inventory counts with sales. It is not a POS, not an inventory system, not accounting
advice and not a judgment about any person. It reads eight files and points at differences;
people with the context decide what they mean.

## Development

```text
python -m venv .venv
.venv/bin/pip install -e ".[dev]"     # on Windows: .venv\Scripts\pip
ruff check .
python -m pytest
```

The tests also run without installing: `pyproject.toml` puts `src` on the path, and the tests
that start `python -m menu_cost` set `PYTHONPATH` for the child. The demo is regenerated byte
for byte by `menu-cost demo examples/demo`; a test compares it with the committed files, and
`docs/example-report.html` is the same file as `examples/demo/out/report.html`.
