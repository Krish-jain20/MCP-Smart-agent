"""Turn the data files into what the rules work with."""

from backend.rules import Catalogue, Ingredient, Line, Recipe
from data.files import DataSet, all_names
from data.schemas import RecipeFile


def catalogue_from(data: DataSet) -> Catalogue:
    return Catalogue(
        Ingredient(
            key=item.key,
            names=tuple(name for name, _ in all_names(item)),
            allergens=frozenset(item.allergens),
            possible_allergens=frozenset(item.possible_allergens),
            diet_flags=frozenset(item.diet_flags),
            grams_per_piece=item.grams_per_piece,
            grams_per_ml=item.grams_per_ml,
            price_per_unit=item.price.per_unit if item.price else None,
            price_unit=item.price.unit if item.price else None,
        )
        for item in data.ingredients.values()
    )


def recipe_from(recipe: RecipeFile) -> Recipe:
    return Recipe(
        title=recipe.title,
        lines=tuple(Line(**line.model_dump()) for line in recipe.ingredients),
        steps=tuple(step.text for step in recipe.steps),
        minutes_prep=recipe.minutes.prep,
        minutes_cook=recipe.minutes.cook,
        minutes_wait=recipe.minutes.wait,
        servings=recipe.servings,
        timer_seconds=tuple(s.timer_seconds for s in recipe.steps if s.timer_seconds),
        tips=tuple(recipe.tips),
    )
