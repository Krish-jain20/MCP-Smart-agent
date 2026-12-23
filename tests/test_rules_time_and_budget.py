import pytest

from backend.rules import Line, Status, check_budget, check_time
from tests.kitchen import CATALOGUE, RECIPES, dish


def test_no_limit_passes():
    assert check_time(dish("200 g rice", minutes=(60, 60, 600)), None).passed
    assert check_budget(dish("1 cup dragon scales"), None, 4, CATALOGUE).passed


@pytest.mark.parametrize(("minutes", "passes"), [((10, 20, 0), True), ((10, 21, 0), False)])
def test_the_limit_itself_is_allowed(minutes, passes):
    assert check_time(dish("200 g rice", minutes=minutes), 30).passed is passes


def test_waiting_counts_and_is_explained():
    result = check_time(RECIPES["rajma"], 90)
    assert result.status is Status.FAIL
    assert "8 hours" in result.reason


@pytest.mark.parametrize("minutes", [(0, 0, 0), (-5, 10, 0)])
def test_a_missing_time_is_not_verified(minutes):
    assert check_time(dish("200 g rice", minutes=minutes), 30).status is Status.NOT_VERIFIED


@pytest.mark.parametrize(
    "step",
    [
        "Soak the beans overnight.",
        "Soak for 8 hours.",
        "Leave to rise for 1-2 hours.",
        "Simmer for 45 minutes.",
        "Rest for an hour.",
        "Chill for half a day.",
    ],
)
def test_a_step_longer_than_the_stated_time_is_caught(step):
    recipe = dish("200 g rice", steps=[step], minutes=(5, 20, 0))
    assert check_time(recipe, 30).status is Status.FAIL


def test_a_long_soak_hidden_in_a_prep_note_is_caught():
    line = Line(text="200 g rajma", qty=200, unit="g", prep="soaked overnight")
    assert not check_time(dish(line, minutes=(10, 20, 0)), 30).passed


def test_a_long_timer_is_caught():
    recipe = dish("200 g rice", minutes=(5, 20, 0))
    assert not check_time(recipe.with_timers([3600]), 30).passed


@pytest.mark.parametrize("slug", RECIPES)
def test_no_saved_recipe_hides_a_long_step(slug):
    assert check_time(RECIPES[slug], 24 * 60).passed


# --- Budget ---


def rice(qty):
    return Line(text=f"{qty} g rice", qty=qty, unit="g")


def test_cost_is_price_times_amount():
    # Rice is about ₹48.46 a kg.
    assert check_budget(dish(rice(1000)), 48.46, 4, CATALOGUE).passed
    assert not check_budget(dish(rice(1000)), 48, 4, CATALOGUE).passed


def test_cost_grows_with_the_number_of_people():
    assert check_budget(dish(rice(1000), servings=4), 50, 4, CATALOGUE).passed
    assert not check_budget(dish(rice(1000), servings=4), 50, 8, CATALOGUE).passed


def test_pieces_and_litres_are_converted():
    eggs = Line(text="6 eggs", qty=6, unit="piece")
    cream = Line(text="100 ml cream", qty=100, unit="ml")
    assert check_budget(dish(eggs, cream), 81, 4, CATALOGUE).passed
    assert not check_budget(dish(eggs, cream), 80, 4, CATALOGUE).passed


def test_water_is_free():
    water = Line(text="1 litre water", qty=1000, unit="ml")
    assert check_budget(dish(water), 1, 4, CATALOGUE).passed


def test_a_missing_price_is_not_verified_and_never_guessed():
    avocado = Line(text="3 avocados", qty=3, unit="piece")
    result = check_budget(dish(rice(100), avocado), 500, 4, CATALOGUE)
    assert result.status is Status.NOT_VERIFIED
    assert "avocado" in result.reason.lower()


def test_a_pinch_without_a_price_is_only_noted():
    leaves = Line(text="10 curry leaves", qty=10, unit="piece")
    result = check_budget(dish(rice(100), leaves), 50, 4, CATALOGUE)
    assert result.passed
    assert "curry leaves" in result.note.lower()


def test_over_budget_is_a_failure_even_when_some_prices_are_missing():
    avocado = Line(text="3 avocados", qty=3, unit="piece")
    assert check_budget(dish(rice(5000), avocado), 100, 4, CATALOGUE).status is Status.FAIL


def test_unknown_food_is_not_verified():
    result = check_budget(dish("100 g dragon scales"), 500, 4, CATALOGUE)
    assert result.status is Status.NOT_VERIFIED


def test_an_amount_that_is_not_a_real_number_is_not_verified():
    for qty in (0, -5, float("nan"), float("inf")):
        line = Line(text="rice", qty=qty, unit="g")
        assert check_budget(dish(line), 500, 4, CATALOGUE).status is Status.NOT_VERIFIED


def test_the_cost_is_always_called_an_estimate():
    assert "estimate" in check_budget(dish(rice(100)), 500, 4, CATALOGUE).note
    assert "estimate" in check_budget(dish(rice(9000)), 50, 4, CATALOGUE).reason
