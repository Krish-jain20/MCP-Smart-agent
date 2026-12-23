# Data sources

Every value in this folder is an estimate, and the app must label it as one. A value with no usable source is left blank. `uv run python -m data.report` lists every blank.

| Data | Source | Licence | Where it is stored |
|---|---|---|---|
| Recipes | Drafted for this project by Claude, an AI model. Not cooked or tested. Some have since been read and approved by a person (`"verified": true`) | Own | `recipes/*.json` |
| Ingredient names, aliases, allergens, diet flags, seasons | Written for this project, also drafted by Claude | Own | `ingredients.json` |
| Piece weights and densities | Rough kitchen figures written for this project | Own | `ingredients.json` |
| Substitutes and their ratios | Rough kitchen guidance written for this project by Claude. Not tested | Own | `substitutes.json` |
| Shelf life | Own cautious estimates, not taken from a dataset | Own | `shelf_life_days`, `source: "own estimate"` |
| Nutrition | [USDA FoodData Central](https://fdc.nal.usda.gov/download-datasets), SR Legacy, April 2018 | Public domain. USDA asks to be credited | `nutrition.source` holds the USDA food number and name |
| Prices, staples | [Department of Consumer Affairs](https://fcainfoweb.nic.in/), all-India average retail, 23 December 2026 | No reuse terms on the page | `price.source`, `price.updated_on` |
| Prices, vegetables | OneIndia, [Delhi](https://www.oneindia.com/vegetables-price-in-delhi.html), then [Mumbai](https://www.oneindia.com/vegetables-price-in-mumbai.html) for anything Delhi does not list | No reuse terms checked | Same |
| Prices, other groceries | BigBasket category pages | No reuse terms checked | Same |

## Know the limits

- **Prices are single figures looked up one at a time.** No price dataset was imported. Look at the sites' terms before collecting prices automatically or in bulk.
- **OneIndia does not say whether its prices are retail or wholesale,** and its Delhi and Mumbai pages differ widely for some items.
- **BigBasket pages show no date.** `updated_on` is the day the page was read. For some spices and sauces that was a copy saved on 10 October 2026.
- **The government page heads its whole table "₹/Kg", but some rows are clearly another unit,** such as eggs and butter. Those rows were not used.
- **USDA has no exact match for some Indian foods.** The nearest food was used and is named in `nutrition.source`. Split moong dal, for example, uses whole mung beans.
- **USDA values are for the edible part,** while piece weights include peel, stone or shell. Totals for mango, banana and similar foods come out too high.

## Not imported

| Dataset | Why |
|---|---|
| Indian Food Composition Tables (IFCT 2017) | No clear licence for the data itself |
| USDA FoodKeeper (shelf life) | Its page names no licence |
| RecipeNLG, 6000+ Indian Food Recipes, TheMealDB, Spoonacular | Not needed until Phase 7 |

## Marking a recipe as hand-checked

After a person has read a recipe, set `"source": "hand-checked"` and `"verified": true` in its file, then load the data again. The loader and the database both refuse `verified` on any other source.
