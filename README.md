# SousChef MCP

SousChef MCP decides what a family should cook, using what is in their kitchen, who is eating, their time and their budget. The full design is in [PROJECT_SPEC.md](PROJECT_SPEC.md).

**Status:** Phase 1 of 10, the data. There is no app to open yet.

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

## What is here

| Path | Holds |
|---|---|
| `data/ingredients.json` | Ingredients with names in English and Hindi, allergens, diet flags, shelf life, nutrition and prices |
| `data/recipes/` | One file per recipe |
| `data/sample_kitchen.json` | A made-up family with a pantry, ratings and past meals |
| `data/SOURCES.md` | Where every kind of value came from, and its limits |
| `backend/db/` | Tables and migrations |
| `tests/` | Checks on the data files, the loader and the database |

Expiry, price and nutrition values are estimates. Recipes marked `"verified": true` have been read by a person. The rest are unchecked drafts.
