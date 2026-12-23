"""Limits a person types are read by code, so a forgetful model cannot drop them."""

import pytest

from backend.rules import parse_request
from tests.kitchen import CATALOGUE


def parse(text):
    return parse_request(text, CATALOGUE)


@pytest.mark.parametrize(
    ("text", "minutes"),
    [
        ("dinner in 30 minutes", 30),
        ("a 20-minute lunch", 20),
        ("something in half an hour", 30),
        ("I have an hour", 60),
        ("1 hour 15 minutes", 75),
        ("1.5 hours", 90),
        ("within 2 hrs", 120),
        ("20-30 mins", 30),
        ("30 मिनट में", 30),
        ("quick dinner", None),
        ("food for 2 days", None),
        ("dinner for 30 people", None),
    ],
)
def test_time(text, minutes):
    assert parse(text).max_minutes == minutes


@pytest.mark.parametrize(
    ("text", "rupees"),
    [
        ("under ₹200", 200),
        ("Rs. 150 only", 150),
        ("rs250", 250),
        ("200 rupees", 200),
        ("INR 1,500", 1500),
        ("budget of 300", 300),
        ("200/- max", 200),
        ("under 30 minutes", None),
    ],
)
def test_budget(text, rupees):
    assert parse(text).max_rupees == rupees


def test_a_budget_per_person():
    limits = parse("₹80 per person")
    assert limits.max_rupees == 80 and limits.per_person


def test_the_example_in_the_spec():
    limits = parse("Plan dinner for my family tonight, under ₹200, 30 minutes.")
    assert (limits.max_rupees, limits.max_minutes) == (200, 30)
    assert not limits.avoid_allergens and not limits.avoid_ingredients


@pytest.mark.parametrize(
    ("text", "allergens"),
    [
        ("no nuts", {"peanut", "tree nut"}),
        ("nut-free please", {"peanut", "tree nut"}),
        ("I'm allergic to nuts", {"peanut", "tree nut"}),
        ("no dairy", {"dairy"}),
        ("no nuts, dairy or egg", {"peanut", "tree nut", "dairy", "egg"}),
        ("no nuts, dairy", {"peanut", "tree nut", "dairy"}),
        ("no nuts and no dairy", {"peanut", "tree nut", "dairy"}),
        ("allergic to kaju", {"tree nut"}),
        ("she has a peanut allergy", {"peanut"}),
        ("allergic to milk", {"dairy"}),
        ("gluten free dinner", {"gluten"}),
        ("without eggs", {"egg"}),
        ("allergies: sesame, soy", {"sesame", "soy"}),
        ("I can't have nuts", {"peanut", "tree nut"}),
        ("anything but peanuts", {"peanut"}),
        ("mungfali nahi", {"peanut"}),
        ("my son is coeliac", {"gluten"}),
        ("not allergic to nuts", set()),
        ("no nut allergies here", set()),
        ("we have nuts and paneer", set()),
        ("paneer with no onion", set()),
    ],
)
def test_allergens_to_avoid(text, allergens):
    assert parse(text).avoid_allergens == allergens


@pytest.mark.parametrize(
    ("text", "keys"),
    [
        ("no onion or garlic", {"onion", "garlic"}),
        ("without paneer", {"paneer"}),
        ("bina pyaaz", {"onion"}),
        ("no onion, paneer curry", {"onion"}),
        ("allergic to brinjal", {"eggplant"}),
        ("I want onion pakora", set()),
    ],
)
def test_ingredients_to_avoid(text, keys):
    assert parse(text).avoid_ingredients == keys


@pytest.mark.parametrize(
    ("text", "diets"),
    [
        ("a vegan dinner", {"vegan"}),
        ("Jain food", {"jain"}),
        ("eggless cake", {"eggless"}),
        ("vegetarian lunch", {"veg"}),
        ("pure veg", {"veg"}),
        ("non-veg dinner", set()),
        ("non vegetarian", set()),
        ("no meat tonight", {"veg"}),
        ("veg fried rice", {"veg"}),
    ],
)
def test_diets(text, diets):
    assert parse(text).diets == diets


def test_an_allergy_we_do_not_recognise_is_reported_and_not_dropped():
    assert parse("allergic to kiwi").unrecognised == ("kiwi",)
    assert parse("no dragonfruit please").unrecognised == ("dragonfruit",)


@pytest.mark.parametrize(
    "text", ["no problem", "no rush, 40 minutes", "no idea what to cook", "no spicy food"]
)
def test_everyday_uses_of_no_are_ignored(text):
    assert parse(text).unrecognised == ()
