from datetime import date, timedelta

import pytest
from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import IntegrityError

from backend.db.models import (
    Base,
    Family,
    Ingredient,
    PantryItem,
    Person,
    Rating,
    Recipe,
    RecipeIngredient,
)
from data import sample_kitchen
from data.load import load
from data.report import unmatched_lines

TODAY = date(2026, 12, 23)


def row_counts(connection):
    return {
        table.name: connection.scalar(select(func.count()).select_from(table))
        for table in Base.metadata.sorted_tables
    }


def test_every_recipe_line_matches_an_ingredient(connection):
    """The "done when" check for Phase 1."""
    assert unmatched_lines(connection) == []


def test_the_report_notices_a_line_that_does_not_match(connection):
    connection.execute(
        text("UPDATE recipe_ingredients SET ingredient_id = NULL WHERE position = 1")
    )
    assert len(unmatched_lines(connection)) == 50


def test_loading_twice_changes_nothing(connection, data):
    before = row_counts(connection)
    ids = connection.execute(select(Ingredient.key, Ingredient.id).order_by(Ingredient.key)).all()
    load(connection, data)
    assert row_counts(connection) == before
    again = connection.execute(select(Ingredient.key, Ingredient.id).order_by(Ingredient.key)).all()
    assert again == ids


def test_the_sample_kitchen_resets_cleanly(connection):
    sample_kitchen.reset(connection, TODAY)
    first = row_counts(connection)
    sample_kitchen.reset(connection, TODAY)
    assert row_counts(connection) == first
    assert first["people"] == 4
    assert first["pantry_items"] == 30


def test_resetting_the_sample_leaves_other_families_alone(connection):
    family = connection.scalar(insert(Family).values(name="Real family").returning(Family.id))
    sample_kitchen.reset(connection, TODAY)
    assert connection.scalar(select(Family.name).where(Family.id == family)) == "Real family"


def test_spinach_always_expires_tomorrow(connection):
    sample_kitchen.reset(connection, TODAY)
    expires = connection.scalar(
        select(PantryItem.expires_on)
        .join(Ingredient, Ingredient.id == PantryItem.ingredient_id)
        .where(Ingredient.key == "spinach")
    )
    assert expires == TODAY + timedelta(days=1)


def test_the_example_request_has_an_answer(connection):
    """Dinner for the whole sample family, within 30 minutes and ₹200.

    A rough check that the data can support the demo. The real rules are Phase 2.
    """
    sample_kitchen.reset(connection, TODAY)
    lines = connection.execute(
        select(Recipe.slug, RecipeIngredient, Ingredient)
        .join(RecipeIngredient, RecipeIngredient.recipe_id == Recipe.id)
        .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
        .where(Recipe.minutes_prep + Recipe.minutes_cook + Recipe.minutes_wait <= 30)
        .where(~RecipeIngredient.optional)
        .with_only_columns(
            Recipe.slug,
            Recipe.meal,
            Recipe.servings,
            Ingredient.key,
            Ingredient.diet_flags,
            Ingredient.allergens,
            Ingredient.possible_allergens,
            RecipeIngredient.qty,
            RecipeIngredient.unit,
            Ingredient.grams_per_piece,
            Ingredient.grams_per_ml,
            Ingredient.price_per_unit,
            Ingredient.price_unit,
        )
    ).all()

    cost, unsuitable, unpriced = {}, set(), {}
    for line in lines:
        cost.setdefault(line.slug, 0)
        avoid = {"meat", "seafood", "egg", "honey", "root", "mushroom"}
        peanut = "peanut" in line.allergens + line.possible_allergens
        if peanut or avoid & set(line.diet_flags) or "dinner" not in line.meal or line.servings < 4:
            unsuitable.add(line.slug)
        if line.key == "water":
            continue
        if line.price_per_unit is None:
            unpriced.setdefault(line.slug, set()).add(line.key)
            continue
        weight = {"g": 1, "ml": line.grams_per_ml, "piece": line.grams_per_piece}[line.unit]
        if line.price_unit == "kg":
            cost[line.slug] += line.qty * weight / 1000 * line.price_per_unit
        else:
            per = 1000 if line.price_unit == "litre" else 1
            cost[line.slug] += line.qty / per * line.price_per_unit

    # A missing price is allowed only for a few leaves or a pinch, which cannot reach ₹200.
    small = {"curry_leaves", "rasam_powder", "cinnamon"}
    fits = {s for s in cost if s not in unsuitable and unpriced.get(s, set()) <= small}
    fits = {s for s in fits if cost[s] <= 150}
    assert len(fits) >= 3, (fits, cost, unpriced)


# --- Promises the database itself keeps ---


def refused(connection, statement):
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(statement)


def test_a_draft_recipe_cannot_be_marked_verified(connection):
    refused(connection, text("UPDATE recipes SET verified = true WHERE source = 'draft'"))


def test_an_unknown_allergen_is_refused(connection):
    refused(connection, text("UPDATE ingredients SET allergens = ARRAY['pollen']"))


def test_a_price_needs_a_date_and_a_source(connection):
    refused(connection, text("UPDATE ingredients SET price_source = NULL WHERE key = 'rice'"))


def test_a_rating_cannot_mix_two_families(connection):
    sample = sample_kitchen.reset(connection, TODAY)
    other = connection.scalar(insert(Family).values(name="Other").returning(Family.id))
    person = connection.scalar(select(Person.id).where(Person.family_id == sample).limit(1))
    recipe = connection.scalar(select(Recipe.id).where(Recipe.slug == "guacamole"))
    refused(
        connection,
        insert(Rating).values(family_id=other, person_id=person, recipe_id=recipe, stars=5),
    )
