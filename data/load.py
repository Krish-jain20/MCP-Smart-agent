"""Load the ingredients, substitutes and recipes: `uv run python -m data.load`.

Safe to run again. Everything is checked first and loaded in one transaction, so a bad row
means nothing changes.
"""

import sys

from sqlalchemy import Connection, delete, insert, select
from sqlalchemy.dialects.postgresql import insert as upsert

from backend.db.models import Ingredient, IngredientAlias, Recipe, RecipeIngredient, Substitute
from backend.db.session import get_engine
from backend.text import normalise
from data.files import DataError, DataSet, all_names, read_all
from data.schemas import IngredientFile, RecipeFile


def ingredient_row(item: IngredientFile) -> dict:
    price, life, food = item.price, item.shelf_life_days, item.nutrition
    return {
        "key": item.key,
        "name": item.name,
        "section": item.section,
        "base_unit": item.base_unit,
        "grams_per_piece": item.grams_per_piece,
        "grams_per_ml": item.grams_per_ml,
        "price_per_unit": price and price.per_unit,
        "price_unit": price and price.unit,
        "price_updated_on": price and price.updated_on,
        "price_source": price and price.source,
        "shelf_life_room": life.room,
        "shelf_life_fridge": life.fridge,
        "shelf_life_freezer": life.freezer,
        "shelf_life_source": life.source,
        "kcal": food and food.kcal,
        "protein": food and food.protein,
        "carbs": food and food.carbs,
        "fat": food and food.fat,
        "fibre": food and food.fibre,
        "nutrition_source": food and food.source,
        "allergens": item.allergens,
        "possible_allergens": item.possible_allergens,
        "diet_flags": item.diet_flags,
        "season_months": item.season_months,
    }


def recipe_row(recipe: RecipeFile) -> dict:
    row = recipe.model_dump(exclude={"minutes", "ingredients"})
    return row | {
        "family_id": None,
        "minutes_prep": recipe.minutes.prep,
        "minutes_cook": recipe.minutes.cook,
        "minutes_wait": recipe.minutes.wait,
    }


def _upsert(connection: Connection, table, rows: list[dict], conflict: list[str]) -> None:
    statement = upsert(table)
    changes = {c: statement.excluded[c] for c in rows[0] if c not in conflict}
    connection.execute(statement.on_conflict_do_update(index_elements=conflict, set_=changes), rows)


def load(connection: Connection, data: DataSet) -> None:
    _upsert(connection, Ingredient, [ingredient_row(i) for i in data.ingredients.values()], ["key"])
    ids = dict(connection.execute(select(Ingredient.key, Ingredient.id)).all())

    connection.execute(
        delete(IngredientAlias).where(
            IngredientAlias.ingredient_id.in_([ids[key] for key in data.ingredients])
        )
    )
    connection.execute(
        insert(IngredientAlias),
        [
            {
                "ingredient_id": ids[item.key],
                "alias": name,
                "normalised": normalise(name),
                "language": language,
            }
            for item in data.ingredients.values()
            for name, language in all_names(item)
        ],
    )

    connection.execute(delete(Substitute))
    if data.substitutes:
        connection.execute(
            insert(Substitute),
            [
                {
                    "ingredient_id": ids[swap.ingredient],
                    "substitute_id": ids[swap.substitute],
                    "ratio": swap.ratio,
                    "note": swap.note,
                }
                for swap in data.substitutes
            ],
        )

    _upsert(
        connection, Recipe, [recipe_row(r) for r in data.recipes.values()], ["family_id", "slug"]
    )
    shared = select(Recipe.slug, Recipe.id).where(Recipe.family_id.is_(None))
    recipe_ids = dict(connection.execute(shared).all())
    connection.execute(
        delete(RecipeIngredient).where(
            RecipeIngredient.recipe_id.in_([recipe_ids[slug] for slug in data.recipes])
        )
    )
    connection.execute(
        insert(RecipeIngredient),
        [
            {
                "recipe_id": recipe_ids[recipe.slug],
                "position": position,
                "ingredient_id": ids[line.ingredient],
                **line.model_dump(exclude={"ingredient"}),
            }
            for recipe in data.recipes.values()
            for position, line in enumerate(recipe.ingredients, start=1)
        ],
    )


def main() -> None:
    try:
        data = read_all()
    except DataError as error:
        print(f"Nothing was loaded. {len(error.problems)} problems:\n{error}", file=sys.stderr)
        raise SystemExit(1) from None
    with get_engine().begin() as connection:
        load(connection, data)
    print(
        f"Loaded {len(data.ingredients)} ingredients, {len(data.recipes)} recipes "
        f"and {len(data.substitutes)} substitutes."
    )


if __name__ == "__main__":
    main()
