"""Every allergen case in section 8 of the spec, and the ways a model could slip past it."""

from dataclasses import replace

import pytest

from backend.constants import ALLERGENS
from backend.rules import Diner, Line, Status, check_allergens
from tests.kitchen import CATALOGUE, RECIPES, allergic, dish


def check(recipe, *allergies):
    return check_allergens(recipe, allergic(*allergies), CATALOGUE)


def test_nobody_allergic_always_passes():
    assert check(dish("100 g peanuts")).passed
    assert check(dish("100 g dragon scales")).passed


# --- Match longest names first ---


@pytest.mark.parametrize(
    ("line", "blocks", "allows"),
    [
        ("2 tbsp peanut butter", "peanut", "dairy"),
        ("400 ml coconut milk", None, "dairy"),
        ("400 ml coconut milk", None, "tree nut"),
        ("1 small eggplant", None, "egg"),
        ("a pinch of ground nutmeg", None, "tree nut"),
        ("1 cup buckwheat flour", None, "gluten"),
        ("2 tbsp groundnut oil", "peanut", "tree nut"),
        ("1 tbsp mustard oil", "mustard", "dairy"),
        ("1 tbsp fish sauce", "fish", "shellfish"),
    ],
)
def test_the_longest_name_decides(line, blocks, allows):
    if blocks:
        assert check(dish(line), blocks).status is Status.FAIL
    assert check(dish(line), allows).passed


@pytest.mark.parametrize("word", ["butternut squash", "water chestnuts", "butter beans"])
def test_lookalike_words_in_a_step_do_not_block(word):
    recipe = dish("100 g rice", steps=[f"Add the {word}."])
    assert check(recipe, "tree nut").passed
    assert check(recipe, "dairy").passed


# --- Indian names ---


@pytest.mark.parametrize(
    ("line", "allergen"),
    [
        ("10 kaju", "tree nut"),
        ("a handful of moongphali", "peanut"),
        ("1 cup maida", "gluten"),
        ("1 cup suji", "gluten"),
        ("1 tbsp til", "sesame"),
        ("1/2 cup dahi", "dairy"),
        ("1 tbsp ghee", "dairy"),
        ("1 tsp rai", "mustard"),
        ("काजू", "tree nut"),
        ("मूंगफली", "peanut"),
        ("2 cups atta", "gluten"),
        ("100 g jhinga", "shellfish"),
    ],
)
def test_indian_names(line, allergen):
    assert check(dish(line), allergen).status is Status.FAIL


# --- Hidden allergens ---


@pytest.mark.parametrize(
    ("line", "allergen"),
    [
        ("1 tbsp soy sauce", "soy"),
        ("1 tbsp soy sauce", "gluten"),
        ("2 tbsp mayonnaise", "egg"),
        ("1 tbsp fish sauce", "fish"),
        ("a pinch of hing", "gluten"),
    ],
)
def test_hidden_allergens(line, allergen):
    result = check(dish(line), allergen)
    assert result.status is Status.FAIL
    assert allergen in result.reason


def test_a_possible_allergen_says_may_contain():
    assert "may contain" in check(dish("a pinch of hing"), "gluten").reason


# --- Title and steps ---


def test_an_allergen_only_in_the_steps_is_found():
    recipe = dish("200 g rice", steps=["Boil the rice.", "Garnish with peanuts."])
    result = check(recipe, "peanut")
    assert result.status is Status.FAIL
    assert "step 2" in result.reason


def test_an_allergen_only_in_a_tip_is_found():
    recipe = replace(dish("200 g rice"), tips=("Top with peanuts for crunch.",))
    assert check(recipe, "peanut").status is Status.FAIL


def test_an_allergen_only_in_the_title_is_found():
    assert check(dish("200 g rice", title="Cashew rice"), "tree nut").status is Status.FAIL


def test_an_allergen_only_in_the_prep_note_is_found():
    line = Line(text="200 g rice", qty=200, unit="g", prep="fried in butter")
    assert check(dish(line), "dairy").status is Status.FAIL


@pytest.mark.parametrize(
    ("step", "allergen"),
    [
        ("Top with mixed nuts.", "tree nut"),
        ("Top with mixed nuts.", "peanut"),
        ("Scatter over the dry fruits.", "tree nut"),
        ("Grate over some cheddar.", "dairy"),
        ("Stir in the whey.", "dairy"),
        ("Serve with naan.", "gluten"),
        ("Add a spoon of pesto.", "tree nut"),
        ("Add a dash of Worcestershire sauce.", "fish"),
        ("Fold in the crab.", "shellfish"),
        ("Brush with egg wash.", "egg"),
        ("Sprinkle with cashewnuts.", "tree nut"),
    ],
)
def test_words_that_are_not_ingredients_in_the_table_still_count(step, allergen):
    assert check(dish("200 g rice", steps=[step]), allergen).status is Status.FAIL


def test_optional_allergens_still_block():
    line = Line(text="10 cashews", qty=15, unit="g", optional=True)
    result = check(dish("200 g rice", line), "tree nut")
    assert result.status is Status.FAIL
    assert "optional" in result.reason


# --- Negatives ---


@pytest.mark.parametrize(
    "step",
    [
        "Serve without peanuts.",
        "Serve without any peanuts or cashews.",
        "Do not add peanuts.",
        "Don't add peanuts.",
        "Leave out the peanuts.",
        "Use seeds instead of peanuts.",
        "This is peanut-free.",
        "Contains no peanuts.",
    ],
)
def test_negatives_do_not_block(step):
    assert check(dish("200 g rice", steps=[step]), "peanut", "tree nut").passed


@pytest.mark.parametrize(
    "step",
    [
        "Do not burn the peanuts.",
        "Fry without oil, then add peanuts.",
        "Fry without stirring the peanuts.",
        "There is no need to chop the peanuts.",
        "Serve without coriander and top with peanuts.",
        "Leave out the peanuts if anyone is allergic.",
        "Do not add the peanuts until the end.",
        "Do not skip the peanuts.",
        "Never leave out the peanuts.",
        "Serve without lemon. Peanuts go on top.",
        "Add no more than 10 peanuts.",
        "Without peanuts it is dull, so add peanuts.",
        "Not without peanuts.",
        "Use free range eggs and peanuts.",
        "Add peanuts free of skin.",
        "If you have no peanuts, use peanuts from a jar.",
        "Serve without or with peanuts.",
        "Not nut-free.",
        "Do not use old peanuts.",
    ],
)
def test_a_negative_about_something_else_still_blocks(step):
    assert check(dish("200 g rice", steps=[step]), "peanut").status is Status.FAIL


def test_a_negative_never_hides_a_listed_ingredient():
    recipe = dish("50 g peanuts", steps=["Serve without peanuts."])
    assert check(recipe, "peanut").status is Status.FAIL


@pytest.mark.parametrize(
    ("step", "allergen"),
    [("Top with penuts.", "peanut"), ("Add moongfali.", "peanut"), ("Add akhroot.", "tree nut")],
)
def test_a_misspelt_allergen_in_a_step_is_not_verified(step, allergen):
    result = check(dish("200 g rice", steps=[step]), allergen)
    assert result.status is Status.NOT_VERIFIED


@pytest.mark.parametrize("step", ["Whisk the batter.", "It tastes bitter.", "Cook until creamy."])
def test_ordinary_words_are_not_taken_for_misspellings(step):
    assert check(dish("200 g rice", steps=[step]), "dairy").passed


# --- Unknown is not safe ---


@pytest.mark.parametrize(
    "line",
    [
        "100 g vegan cheese",
        "2 tbsp plant butter",
        "1 cup dragon scales",
        "50 g penuts",
        "1 tbsp gochujang",
        "1 cup oat milk",
        "200 g rice with secret powder",
        "1 packet seasoning",
    ],
)
def test_an_unrecognised_word_is_not_verified(line):
    result = check(dish("200 g rice", line), "sesame")
    assert result.status is Status.NOT_VERIFIED
    assert not result.passed


def test_a_known_link_does_not_excuse_unknown_words():
    line = Line(text="100 g vegan paneer", qty=100, unit="g", ingredient="tofu")
    assert not check(dish(line), "sesame").passed


def test_the_text_is_checked_even_when_the_link_says_something_safe():
    line = Line(text="100 g peanuts", qty=100, unit="g", ingredient="rice")
    assert check(dish(line), "peanut").status is Status.FAIL


def test_the_link_is_checked_even_when_the_text_says_something_safe():
    line = Line(text="100 g rice", qty=100, unit="g", ingredient="peanut")
    assert check(dish(line), "peanut").status is Status.FAIL


def test_a_link_to_nothing_is_not_verified():
    line = Line(text="100 g rice", qty=100, unit="g", ingredient="made_up_key")
    assert check(dish(line), "peanut").status is Status.NOT_VERIFIED


def test_a_recipe_with_no_ingredients_is_not_verified():
    assert check(dish(), "peanut").status is Status.NOT_VERIFIED


def test_ordinary_kitchen_words_are_understood():
    recipe = dish(
        "Salt and black pepper to taste",
        "2 large ripe tomatoes, finely chopped",
        "½ cup basmati rice, rinsed",
        "250g spinach",
        "a small handful of fresh coriander leaves",
        "2 medium-sized onions",
        "1 tbsp ginger-garlic paste",
        "500g boneless chicken, cut into bite-sized pieces",
        "1 (400 g) tin coconut milk",
    )
    assert check(recipe, *ALLERGENS).passed


# --- People ---


def test_every_allergic_person_is_named():
    people = [
        Diner("Asha", "any", frozenset({"peanut"})),
        Diner("Ravi", "any", frozenset({"dairy"})),
        Diner("Tara", "any", frozenset()),
    ]
    result = check_allergens(dish("50 g peanuts", "50 g paneer"), people, CATALOGUE)
    assert "Asha" in result.reason and "Ravi" in result.reason
    assert "Tara" not in result.reason


def test_a_pass_with_an_allergy_reminds_people_to_check_the_label():
    assert "label" in check(dish("200 g rice"), "peanut").note


def test_an_allergy_the_rules_do_not_know_is_an_error():
    with pytest.raises(ValueError, match="kiwi"):
        Diner("Asha", "any", frozenset({"kiwi"}))


# --- The real recipes ---


@pytest.mark.parametrize("slug", RECIPES)
def test_every_saved_recipe_is_fully_understood(slug):
    """Nothing we ship may fall back to "not verified"."""
    for allergen in ALLERGENS:
        assert check(RECIPES[slug], allergen).status is not Status.NOT_VERIFIED


@pytest.mark.parametrize("allergen", ALLERGENS)
def test_every_allergy_still_leaves_something_to_eat(allergen):
    assert sum(check(r, allergen).passed for r in RECIPES.values()) >= 5


@pytest.mark.parametrize(
    ("slug", "allergen"),
    [
        ("pad-thai", "peanut"),
        ("pad-thai", "shellfish"),
        ("kanda-poha", "peanut"),
        ("hummus", "sesame"),
        ("veg-hakka-noodles", "gluten"),
        ("lemon-rice", "tree nut"),
        ("green-curry-tofu", "soy"),
        ("egg-curry", "mustard"),
    ],
)
def test_known_dangerous_pairs(slug, allergen):
    assert not check(RECIPES[slug], allergen).passed
