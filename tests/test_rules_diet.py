import pytest

from backend.constants import DIETS
from backend.rules import Diner, Line, Status, check_cooked_through, check_diet
from tests.kitchen import CATALOGUE, RECIPES, dish, eats


def check(recipe, diet):
    return check_diet(recipe, eats(diet), CATALOGUE)


@pytest.mark.parametrize(
    ("line", "allowed"),
    [
        ("200 g chicken breast", {"any"}),
        ("200 g prawns", {"any"}),
        ("1 tbsp fish sauce", {"any"}),
        ("2 eggs", {"any"}),
        ("2 tbsp mayonnaise", {"any"}),
        ("100 g paneer", {"any", "veg", "eggless", "jain"}),
        ("1 tbsp honey", {"any", "veg", "eggless"}),
        ("1 onion", {"any", "veg", "eggless", "vegan"}),
        ("2 potatoes", {"any", "veg", "eggless", "vegan"}),
        ("100 g mushrooms", {"any", "veg", "eggless", "vegan"}),
        ("200 g moong dal", {"any", "veg", "eggless", "vegan", "jain"}),
        ("1 eggplant", {"any", "veg", "eggless", "vegan", "jain"}),
        ("400 ml coconut milk", {"any", "veg", "eggless", "vegan", "jain"}),
    ],
)
def test_what_each_diet_allows(line, allowed):
    assert {diet for diet in DIETS if check(dish(line), diet).passed} == allowed


@pytest.mark.parametrize(
    ("step", "diet"),
    [
        ("Top with crisp bacon.", "veg"),
        ("Simmer in chicken stock.", "veg"),
        ("Set with gelatine.", "veg"),
        ("Fry in lard.", "veg"),
        ("Brush with egg wash.", "eggless"),
        ("Finish with butter.", "vegan"),
        ("Drizzle with honey.", "vegan"),
        ("Top with fried shallots.", "jain"),
    ],
)
def test_the_steps_are_checked(step, diet):
    assert check(dish("200 g rice", steps=[step]), diet).status is Status.FAIL


def test_unknown_ingredients_are_not_verified_for_a_restricted_diet():
    recipe = dish("200 g rice", "2 tbsp mystery paste")
    assert check(recipe, "any").passed
    for diet in set(DIETS) - {"any"}:
        assert check(recipe, diet).status is Status.NOT_VERIFIED


def test_the_reason_names_the_person_and_the_food():
    reason = check(dish("1 onion"), "jain").reason
    assert "Ravi" in reason and "onion" in reason


def test_an_unknown_diet_is_an_error():
    with pytest.raises(ValueError, match="keto"):
        Diner("Ravi", "keto", frozenset())


@pytest.mark.parametrize("diet", DIETS)
def test_every_diet_still_leaves_something_to_eat(diet):
    assert sum(check(r, diet).passed for r in RECIPES.values()) >= 6


@pytest.mark.parametrize("slug", ["moong-dal-tadka", "methi-thepla", "khaman-dhokla"])
def test_the_dishes_written_for_jains_pass(slug):
    assert check(RECIPES[slug], "jain").passed


# --- Meat, fish and egg must be cooked through ---


def cooked(recipe):
    return check_cooked_through(recipe, CATALOGUE)


@pytest.mark.parametrize(
    "step",
    [
        "Fry until cooked through.",
        "Roast until fully cooked.",
        "Cook until the centre reaches 74 C.",
        "Cook until it reaches 165 F inside.",
    ],
)
def test_a_clear_instruction_passes(step):
    assert cooked(dish("200 g chicken breast", steps=[step])).passed


@pytest.mark.parametrize(
    "step",
    [
        "Fry for a few minutes.",
        "Fry until not quite cooked through.",
        "Sear, leaving it not cooked through.",
        "Heat the oven to 74 C.",
        "Fry the bacon until cooked through, then add the chicken.",
        "Cook the rice until fully cooked, then add the chicken.",
    ],
)
def test_a_missing_or_undone_instruction_fails(step):
    assert cooked(dish("200 g chicken breast", steps=[step])).status is Status.FAIL


def test_meat_named_only_in_the_steps_still_needs_it():
    assert not cooked(dish("200 g rice", steps=["Add the bacon and serve."])).passed


def test_bottled_sauces_and_vegetarian_food_do_not_need_it():
    assert cooked(dish("1 tbsp fish sauce", "2 tbsp mayonnaise")).passed
    assert cooked(dish("200 g rice")).passed


def test_a_linked_ingredient_counts_even_if_the_text_hides_it():
    line = Line(text="200 g rice", qty=200, unit="g", ingredient="chicken_breast")
    assert not cooked(dish(line)).passed


@pytest.mark.parametrize("slug", RECIPES)
def test_every_saved_recipe_says_it(slug):
    assert cooked(RECIPES[slug]).passed
