"""Short ways to build recipes and people for the rule tests."""

from backend.rules import Diner, Line, Recipe
from data.files import read_all
from data.rules_input import catalogue_from, recipe_from

DATA = read_all()
CATALOGUE = catalogue_from(DATA)
RECIPES = {slug: recipe_from(recipe) for slug, recipe in DATA.recipes.items()}


def dish(*lines, title="Test dish", steps=("Cook it.",), minutes=(5, 10, 0), servings=4):
    """Lines are plain text, as a model or a web page would write them, or full `Line`s."""
    built = [x if isinstance(x, Line) else Line(text=x, qty=100, unit="g") for x in lines]
    return Recipe(
        title=title,
        lines=tuple(built),
        steps=tuple(steps),
        minutes_prep=minutes[0],
        minutes_cook=minutes[1],
        minutes_wait=minutes[2],
        servings=servings,
    )


def allergic(*allergies, diet="any"):
    return [Diner("Asha", diet, frozenset(allergies))]


def eats(diet):
    return [Diner("Ravi", diet, frozenset())]
