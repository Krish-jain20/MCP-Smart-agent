# SousChef MCP

SousChef MCP decides what a family should cook, using what is in their kitchen, who is eating, their time and their budget. The full design is in [PROJECT_SPEC.md](PROJECT_SPEC.md).

**Status:** Phase 4 of 10, the data, the safety checks, the four MCP servers and a first agent in the terminal. There is no app to open yet.

## Set up

You need [Docker](https://docs.docker.com/get-docker/) and [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env                     # then change the password in both places
docker compose up -d --wait              # Postgres with pgvector
uv run alembic upgrade head              # create the tables
uv run python -m data.load               # load ingredients and recipes
uv run python -m data.sample_kitchen     # create or reset the sample family
uv run python -m data.report             # check that every recipe line matches
```

## Run the tests

```bash
docker compose exec db createdb -U souschef souschef_test
```

Uncomment `TEST_DATABASE_URL` in `.env`, then run `uv run pytest`. The tests wipe that database each time, so its name must end in `_test`. Without it, the database tests are skipped.

## Ask the agent

Set `MODEL` in `.env` as `provider:name`, and the key for that provider. It works with `google_genai`, `anthropic`, `openai` and `ollama`.

```bash
uv run python -m backend.agent "Plan dinner for my family tonight, under ₹200, 30 minutes."
```

- The model can only read. It chooses recipe ids and says why.
- Code reads the limits in your words, checks each chosen recipe again and supplies the facts shown. A dish that fails is not shown.
- The model's own sentences are not fully checked. If one names a saved dish that is unsuitable, a warning is added. Only the numbered dishes have passed.
- It does not try again after a failed check, save anything or remember the last question yet. Those come in Phase 5.
- Your question and what the tools return, including names, diets and allergies, go to the provider you choose. Ollama keeps them on your computer.

## Try the MCP servers

No AI is needed. Each server runs by itself, for the sample family unless you pass `--family`.

```bash
uv run python -m backend.mcp_servers.recipes --http 8001
uv run fastmcp list http://127.0.0.1:8001/mcp     # in another terminal
uv run fastmcp call http://127.0.0.1:8001/mcp search_recipes max_minutes=30 max_rupees=200
```

| Server | Read tools | Write tools |
|---|---|---|
| `pantry` | `list_items`, `expiring_soon` | `add_item`, `use_item` |
| `recipes` | `search_recipes`, `get_recipe`, `find_substitute` | `save_recipe` |
| `profiles` | `get_family`, `get_favourites` | `save_rating` |
| `shopping` | `view_list`, `estimate_cost` | `add_to_list` |

- Write tools are switched off unless you add `--allow-writes`. The model's connection will never have them.
- No tool takes a family, so a model cannot ask for another family's data.
- Every write is recorded in `change_history`, so that a later phase can undo it.
- HTTP listens on your own computer only, and has no sign-in yet.

## What is here

| Path | Holds |
|---|---|
| `data/ingredients.json` | Ingredients with names in English and Hindi, allergens, diet flags, shelf life, nutrition and prices |
| `data/recipes/` | One file per recipe |
| `data/sample_kitchen.json` | A made-up family with a pantry, ratings and past meals |
| `data/SOURCES.md` | Where every kind of value came from, and its limits |
| `backend/rules/` | Allergy, diet, cooked-through, time and budget checks, in plain Python |
| `data/substitutes.json` | What can replace an ingredient, and how much of it |
| `backend/agent/` | The model setting, the agent and its terminal command |
| `backend/mcp_servers/` | The pantry, recipes, profiles and shopping servers |
| `backend/db/` | Tables, migrations and the record of every change |
| `tests/` | Checks on the data files, the loader, the database, every safety rule and every MCP tool |

## How the checks decide

- A recipe is shown only if every check passes. "Not verified" counts as a failure.
- The title, ingredients, notes and steps are all read, and tips too for allergies, even when an ingredient is already matched.
- The longest name wins, so coconut milk is not milk.
- An ingredient with a word the checks do not know, such as "vegan cheese", is not verified for anyone with an allergy or a restricted diet.
- When a sentence is unclear, the recipe is blocked. A needless block is better than a missed allergen.
- "Veg" leaves out egg, as Indian food labels do.
- The budget covers the whole dish, including food already in the kitchen. A missing price is never guessed.

The checks cannot catch everything. They only know the words in `backend/rules/vocabulary.py` and the ingredient table, so people with allergies must still read labels.

Expiry, price and nutrition values are estimates. Recipes marked `"verified": true` have been read by a person. The rest are unchecked drafts.
