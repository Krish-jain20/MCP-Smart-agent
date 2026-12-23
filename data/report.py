"""Print the Phase 1 check: `uv run python -m data.report`.

Reads the database, so it proves what was loaded and not only what the files say.
Exits with an error if any recipe line has no matching ingredient.
"""

import sys

from sqlalchemy import Connection, func, select

from backend.db.models import Ingredient, IngredientAlias, Recipe, RecipeIngredient
from backend.db.session import get_engine
from backend.text import normalise
from data.files import longest_match

GAPS = {
    "nutrition": Ingredient.kcal,
    "price": Ingredient.price_per_unit,
    "shelf life": func.coalesce(
        Ingredient.shelf_life_room, Ingredient.shelf_life_fridge, Ingredient.shelf_life_freezer
    ),
}


def unmatched_lines(connection: Connection) -> list[str]:
    """Lines with no ingredient, or whose own words name a different one."""
    names = dict(
        connection.execute(
            select(IngredientAlias.normalised, Ingredient.key).join(
                Ingredient, Ingredient.id == IngredientAlias.ingredient_id
            )
        ).all()
    )
    lines = connection.execute(
        select(Recipe.slug, RecipeIngredient.text, Ingredient.key)
        .join(Recipe, Recipe.id == RecipeIngredient.recipe_id)
        .outerjoin(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
        .where(Recipe.family_id.is_(None))
        .order_by(Recipe.slug, RecipeIngredient.position)
    )
    return [
        f"{slug}: {text!r} is linked to {key or 'nothing'}"
        for slug, text, key in lines
        if key is None or longest_match(normalise(text), names) != key
    ]


def main() -> None:
    with get_engine().connect() as connection:

        def count(column, *where):
            return connection.scalar(select(func.count(column)).where(*where))

        shared = Recipe.family_id.is_(None)
        ingredients = count(Ingredient.id)
        recipes = count(Recipe.id, shared)
        if not (ingredients and recipes):
            print("The database is empty. Run `uv run python -m data.load` first.", file=sys.stderr)
            raise SystemExit(1)

        lines = connection.scalar(
            select(func.count(RecipeIngredient.id)).join(Recipe).where(shared)
        )
        unmatched = unmatched_lines(connection)

        print(f"Ingredients        {ingredients}")
        print(f"Names and aliases  {count(IngredientAlias.id)}")
        print(f"Recipes            {recipes}")
        print(f"  read by a person {count(Recipe.id, shared, Recipe.verified)}")
        print(f"Recipe lines       {lines}")
        print(f"  unmatched        {len(unmatched)}")
        for problem in unmatched:
            print(f"    {problem}")

        print("\nRecipes by cuisine")
        by_cuisine = select(Recipe.cuisine, func.count()).where(shared).group_by(Recipe.cuisine)
        for cuisine, number in connection.execute(by_cuisine.order_by(Recipe.cuisine)):
            print(f"  {cuisine:<16} {number}")

        print("\nLeft blank, because no value could be sourced")
        for label, column in GAPS.items():
            keys = connection.scalars(
                select(Ingredient.key).where(column.is_(None)).order_by(Ingredient.key)
            ).all()
            print(f"  {label}: {len(keys)} of {ingredients}")
            print(f"    {', '.join(keys)}")

    if unmatched:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
