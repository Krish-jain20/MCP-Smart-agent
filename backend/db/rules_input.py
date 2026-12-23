"""Read ingredients, recipes and people from the database, in the form the rules use."""

from collections.abc import Collection, Sequence

from sqlalchemy import Connection, or_, select

from backend.db.models import Ingredient, IngredientAlias, Person, Recipe, RecipeIngredient
from backend.rules import Catalogue, Diner, Line
from backend.rules import Ingredient as RuleIngredient
from backend.rules import Recipe as RuleRecipe


def _number(value) -> float | None:
    return None if value is None else float(value)


def load_catalogue(connection: Connection) -> Catalogue:
    names: dict[int, list[str]] = {}
    for ingredient_id, alias in connection.execute(
        select(IngredientAlias.ingredient_id, IngredientAlias.alias).order_by(IngredientAlias.id)
    ):
        names.setdefault(ingredient_id, []).append(alias)
    return Catalogue(
        RuleIngredient(
            key=row.key,
            names=tuple(names.get(row.id, [row.name])),
            allergens=frozenset(row.allergens),
            possible_allergens=frozenset(row.possible_allergens),
            diet_flags=frozenset(row.diet_flags),
            grams_per_piece=_number(row.grams_per_piece),
            grams_per_ml=_number(row.grams_per_ml),
            price_per_unit=_number(row.price_per_unit),
            price_unit=row.price_unit,
        )
        for row in connection.execute(select(Ingredient.__table__))
    )


def visible_to(family_id: int):
    """Shared recipes, plus the ones this family saved. Never another family's."""
    return or_(Recipe.family_id.is_(None), Recipe.family_id == family_id)


def load_recipes(
    connection: Connection, family_id: int, ids: Collection[int] | None = None
) -> dict[int, RuleRecipe]:
    recipes = select(Recipe.__table__).where(visible_to(family_id))
    lines = (
        select(
            RecipeIngredient.recipe_id,
            RecipeIngredient.text,
            RecipeIngredient.qty,
            RecipeIngredient.unit,
            RecipeIngredient.prep,
            RecipeIngredient.optional,
            Ingredient.key,
        )
        .join(Recipe, Recipe.id == RecipeIngredient.recipe_id)
        .outerjoin(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
        .where(visible_to(family_id))
        .order_by(RecipeIngredient.recipe_id, RecipeIngredient.position)
    )
    if ids is not None:
        recipes = recipes.where(Recipe.id.in_(ids))
        lines = lines.where(Recipe.id.in_(ids))

    by_recipe: dict[int, list[Line]] = {}
    for row in connection.execute(lines):
        by_recipe.setdefault(row.recipe_id, []).append(
            Line(
                text=row.text,
                qty=float(row.qty),
                unit=row.unit,
                ingredient=row.key,
                prep=row.prep,
                optional=row.optional,
            )
        )
    return {
        row.id: RuleRecipe(
            title=row.title,
            lines=tuple(by_recipe.get(row.id, [])),
            steps=tuple(step["text"] for step in row.steps),
            minutes_prep=row.minutes_prep,
            minutes_cook=row.minutes_cook,
            minutes_wait=row.minutes_wait,
            servings=row.servings,
            timer_seconds=tuple(s["timer_seconds"] for s in row.steps if s.get("timer_seconds")),
            tips=tuple(row.tips),
        )
        for row in connection.execute(recipes)
    }


def load_diners(connection: Connection, family_id: int) -> Sequence[Diner]:
    """Who is eating today. If nobody is marked, everyone is, which is the careful choice."""
    people = connection.execute(
        select(Person.__table__).where(Person.family_id == family_id).order_by(Person.id)
    ).all()
    eating = [p for p in people if p.eating_today] or people
    return [Diner(p.name, p.diet, frozenset(p.allergies)) for p in eating]
