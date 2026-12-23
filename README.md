# SousChef MCP

SousChef MCP decides what a family should cook, using what is in their kitchen, who is eating, their time and their budget. The full design is in [PROJECT_SPEC.md](PROJECT_SPEC.md).

**Status:** Phase 6 of 10. The Landing, Cook, Recipes, Pantry, Shopping and Family screens work in the browser. Week, Insights and Cooking mode come in Phase 9.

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

Uncomment `TEST_DATABASE_URL` in `.env`, then run `uv run pytest`. For the frontend, run `npm test` in `frontend/`. The tests wipe that database each time, so its name must end in `_test`. Without it, the database tests are skipped.

## Open the app

You also need [Node](https://nodejs.org/) 22 or newer. Set `MODEL` and its key in `.env` first, as described in the next section.

```bash
uv run python -m backend.api                   # the API, on port 8000
cd frontend && npm install && npm run dev      # in another terminal, then open http://localhost:5173
```

| Screen | What it does |
|---|---|
| `/cook` | Ask for a dish, watch the agent choose and be checked, then approve what is saved |
| `/recipes` | Search and filter the recipes that suit everyone eating today, with the reason when one does not |
| `/pantry` | See what to use first, add food by typing it, and mark food as used or thrown away |
| `/shopping` | Tick things off, see the estimated cost, and move what you bought into the pantry |
| `/family` | Set each person's diet and allergies, and who is eating today |

Food you type is read by plain code, not by a model. An amount or food it is not sure of is flagged for you to fix. Changes to the pantry, shopping list and ratings can be undone from the message that follows them.

There is no sign-in yet, so the API serves the sample family and listens on your own computer only.

## Ask the agent

Set `MODEL` in `.env` as `provider:name`, and the key for that provider. It works with `google_genai`, `anthropic`, `openai` and `ollama`.

```bash
uv run python -m backend.agent                 # chat
uv run python -m backend.agent "Plan dinner for my family tonight, under ₹200, 30 minutes."
uv run python -m backend.agent --undo          # undo the last saved change
```

- The model can only read. It chooses recipe ids and says why.
- Code reads the limits in your words, checks each chosen recipe again and supplies the facts shown. A dish that fails is not shown. The model is told why and tries again, at most 3 times.
- The model's own sentences are not fully checked. If one names a saved dish that is unsuitable, a warning is added. Only the numbered dishes have passed.
- Nothing is saved until you approve it, item by item. What you see is what the tools would really do, tried out and then rolled back.
- One approval is saved as a whole or not at all, and undone as a whole. Undo refuses if something newer changed the same item.
- A chat remembers what you said. A new time or budget replaces the old one, but things to avoid stay for the whole chat. Use `--chat NAME` to continue one later.
- Chats are stored in your Postgres database and are not deleted automatically yet.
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
| `recipes` | `search_recipes`, `get_recipe`, `find_substitute` | `save_recipe`, `log_cooked` |
| `profiles` | `get_family`, `get_favourites` | `save_rating` |
| `shopping` | `view_list`, `estimate_cost` | `add_to_list` |

- Write tools are switched off unless you add `--allow-writes`. The model's connection will never have them.
- No tool takes a family, so a model cannot ask for another family's data.
- Every write is recorded in `change_history`, so that it can be undone.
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
| `frontend/` | The React app |
| `backend/api/` | The web API: the agent's steps as they happen, and the kitchen, recipes, shopping list and family |
| `backend/typed_items.py` | Reads typed food such as "1 kg rice and 6 eggs", in plain Python |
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

## Credits

- The screens were reviewed with [unslop](https://github.com/heydamir/unslop) by Damir Sokolovsky, CC BY 4.0.
- Fonts: Anek Latin and Anek Devanagari, SIL Open Font License 1.1.
