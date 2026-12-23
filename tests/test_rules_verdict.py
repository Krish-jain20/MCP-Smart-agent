"""All the checks together, the way the agent will call them."""

import pytest

from backend.rules import Diner, Line, Status, check_recipe, parse_request
from tests.kitchen import CATALOGUE, RECIPES, dish

FAMILY = [
    Diner("Arjun", "any", frozenset({"peanut"})),
    Diner("Meera", "veg", frozenset()),
    Diner("Kabir", "eggless", frozenset()),
    Diner("Nirmala", "jain", frozenset()),
]


def verdict(recipe, request="", people=FAMILY):
    return check_recipe(recipe, people, parse_request(request, CATALOGUE), CATALOGUE)


def test_the_sample_family_can_eat_within_the_example_limits():
    request = "Plan dinner for my family tonight, under ₹200, 30 minutes."
    fits = {slug for slug, recipe in RECIPES.items() if verdict(recipe, request).passed}
    assert len(fits) >= 3, fits


def test_a_failure_lists_every_reason_so_the_retry_can_fix_them_all():
    recipe = dish("100 g peanuts", "1 onion", minutes=(30, 30, 0))
    result = verdict(recipe, "30 minutes")
    assert not result.passed
    assert {r.check for r in result.problems} == {"allergens", "diet", "time"}


def test_typed_allergens_count_even_if_nobody_has_that_allergy():
    people = [Diner("Tara", "any", frozenset())]
    recipe = dish("100 g cashews")
    assert verdict(recipe, "", people).passed
    assert not verdict(recipe, "no nuts", people).passed


def test_a_typed_diet_counts():
    people = [Diner("Tara", "any", frozenset())]
    assert not verdict(dish("100 g paneer"), "vegan dinner", people).passed


def test_a_typed_ingredient_is_avoided_everywhere():
    people = [Diner("Tara", "any", frozenset())]
    assert not verdict(dish("100 g paneer"), "no paneer", people).passed
    in_step = dish("100 g rice", steps=["Top with paneer."])
    assert not verdict(in_step, "no paneer", people).passed
    assert verdict(dish("100 g rice"), "no paneer", people).passed


def test_an_unrecognised_typed_allergy_blocks_everything():
    people = [Diner("Tara", "any", frozenset())]
    result = verdict(dish("100 g rice"), "allergic to kiwi", people)
    assert result.problems[0].status is Status.NOT_VERIFIED
    assert "kiwi" in result.problems[0].reason


def test_a_budget_per_person_is_multiplied():
    people = [Diner("A", "any", frozenset()), Diner("B", "any", frozenset())]
    recipe = dish(Line(text="1000 g rice", qty=1000, unit="g"), servings=2)
    assert verdict(recipe, "₹25 per person", people).passed
    assert not verdict(recipe, "₹24 per person", people).passed


def test_nobody_eating_is_an_error_and_not_a_pass():
    with pytest.raises(ValueError):
        verdict(dish("100 g rice"), people=[])


def test_the_checks_never_change_the_recipe():
    recipe = RECIPES["pad-thai"]
    before = repr(recipe)
    verdict(recipe, "no nuts")
    assert repr(recipe) == before
