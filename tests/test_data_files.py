import copy
import json
from collections import Counter

import pytest

from backend.constants import CUISINES
from data.files import DATA_DIR, DataError, longest_match, read_all


def test_sizes_reach_the_phase_1_targets(data):
    assert len(data.ingredients) >= 150
    assert len(data.names) >= 500
    assert len(data.recipes) == 50


def test_there_are_enough_substitutes(data):
    assert len(data.substitutes) >= 40


def test_five_recipes_for_every_cuisine(data):
    counts = Counter(r.cuisine for r in data.recipes.values())
    assert counts == {cuisine: 5 for cuisine in CUISINES}


def flags_of(data, recipe):
    return {f for line in recipe.ingredients for f in data.ingredients[line.ingredient].diet_flags}


def test_the_mix_of_recipes(data):
    recipes = list(data.recipes.values())
    diets = [flags_of(data, r) for r in recipes]
    animal = {"meat", "seafood", "egg", "dairy", "honey"}
    assert sum(not d & animal for d in diets) >= 10, "vegan"
    not_jain = {"meat", "seafood", "egg", "honey", "root", "mushroom"}
    assert sum(not d & not_jain for d in diets) >= 6, "Jain"
    assert sum("fasting" in r.meal for r in recipes) >= 2
    quick = [r for r in recipes if r.minutes.prep + r.minutes.cook + r.minutes.wait <= 30]
    assert len(quick) >= 15
    for meal in ("breakfast", "lunch", "dinner", "snack", "tiffin", "dessert"):
        assert sum(meal in r.meal for r in recipes) >= 3, meal


def test_soaking_is_never_hidden(data):
    for recipe in data.recipes.values():
        if any("overnight" in (line.prep or "") for line in recipe.ingredients):
            assert recipe.minutes.wait >= 480, recipe.slug


def test_no_recipe_claims_to_be_checked_before_a_person_reads_it(data):
    for recipe in data.recipes.values():
        assert recipe.verified == (recipe.source == "hand-checked"), recipe.slug


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("400 ml coconut milk", "coconut_milk"),
        ("2 tbsp peanut butter", "peanut_butter"),
        ("1 small eggplant", "eggplant"),
        ("a pinch of ground nutmeg", "nutmeg"),
        ("1 cup buckwheat flour", "buckwheat_flour"),
        ("10 kaju", "cashew"),
        ("a handful of moongphali", "peanut"),
        ("1 cup suji", "semolina"),
        ("1 tbsp til", "sesame_seeds"),
        ("dahi", "curd"),
        ("1 tsp rai", "mustard_seeds"),
        ("पालक", "spinach"),
        ("dragon scales", None),
    ],
)
def test_the_longest_name_wins(data, text, key):
    assert longest_match(text, data.names) == key


@pytest.mark.parametrize(
    ("key", "allergens"),
    [
        ("cashew", {"tree nut"}),
        ("peanut", {"peanut"}),
        ("maida", {"gluten"}),
        ("semolina", {"gluten"}),
        ("sesame_seeds", {"sesame"}),
        ("curd", {"dairy"}),
        ("ghee", {"dairy"}),
        ("mustard_seeds", {"mustard"}),
        ("soy_sauce", {"soy", "gluten"}),
        ("mayonnaise", {"egg"}),
        ("fish_sauce", {"fish"}),
        ("coconut_milk", set()),
        ("nutmeg", set()),
        ("buckwheat_flour", set()),
    ],
)
def test_allergens_the_spec_calls_out(data, key, allergens):
    assert set(data.ingredients[key].allergens) == allergens


def test_hing_may_contain_wheat(data):
    assert "gluten" in data.ingredients["asafoetida"].possible_allergens


# --- A mistake in the files must be caught, not loaded ---


@pytest.fixture
def folder(tmp_path):
    """A small valid data folder that a test can break."""
    everything = json.loads((DATA_DIR / "ingredients.json").read_text(encoding="utf-8"))
    recipe = json.loads((DATA_DIR / "recipes" / "palak-paneer.json").read_text(encoding="utf-8"))
    used = {line["ingredient"] for line in recipe["ingredients"]}
    ingredients = [i for i in everything if i["key"] in used]
    (tmp_path / "recipes").mkdir()

    def write(change=lambda ingredients, recipe: None):
        i, r = copy.deepcopy(ingredients), copy.deepcopy(recipe)
        change(i, r)
        (tmp_path / "substitutes.json").write_text("[]", encoding="utf-8")
        (tmp_path / "ingredients.json").write_text(json.dumps(i), encoding="utf-8")
        (tmp_path / "recipes" / "palak-paneer.json").write_text(json.dumps(r), encoding="utf-8")
        return read_all(tmp_path)

    return write


def test_the_small_folder_is_valid(folder):
    assert len(folder().recipes) == 1


def unknown_ingredient(ingredients, recipe):
    recipe["ingredients"][0]["ingredient"] = "kryptonite"


def wrong_link(ingredients, recipe):
    recipe["ingredients"][0]["ingredient"] = "tomato"


def shared_alias(ingredients, recipe):
    ingredients[0]["aliases"]["en"].append(ingredients[1]["name"])


def vague_alias(ingredients, recipe):
    ingredients[0]["aliases"]["en"].append("masala")


def forgotten_allergens(ingredients, recipe):
    del ingredients[0]["allergens"]


def dairy_without_its_flag(ingredients, recipe):
    next(i for i in ingredients if i["key"] == "paneer")["diet_flags"] = []


def wrong_amount(ingredients, recipe):
    recipe["ingredients"][0]["qty"] = 25


def verified_too_early(ingredients, recipe):
    recipe["source"] = "draft"
    recipe["verified"] = True


@pytest.mark.parametrize(
    ("mistake", "message"),
    [
        (unknown_ingredient, "no ingredient 'kryptonite'"),
        (wrong_link, "names spinach"),
        (shared_alias, "already belongs to"),
        (vague_alias, "too vague"),
        (forgotten_allergens, "allergens: Field required"),
        (dairy_without_its_flag, "disagree"),
        (wrong_amount, "does not agree"),
        (verified_too_early, "only a hand-checked recipe"),
    ],
)
def test_mistakes_are_caught(folder, mistake, message):
    with pytest.raises(DataError, match=message):
        folder(mistake)
