"""Create or reset the sample kitchen: `uv run python -m data.sample_kitchen`.

Dates are counted from today, so the spinach always expires tomorrow. Only the family marked
`is_sample` is replaced. Run `data.load` first.
"""

import json
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import Connection, delete, insert, select

from backend.db.models import CookedLog, Family, Ingredient, PantryItem, Person, Rating, Recipe
from backend.db.session import get_engine

SAMPLE_FILE = Path(__file__).parent / "sample_kitchen.json"


def reset(connection: Connection, today: date) -> int:
    sample = json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))
    ingredients = {i.key: i for i in connection.execute(select(Ingredient.__table__))}
    recipes = dict(
        connection.execute(select(Recipe.slug, Recipe.id).where(Recipe.family_id.is_(None))).all()
    )

    # Everything the family owns goes with it.
    connection.execute(delete(Family).where(Family.is_sample))
    family_id = connection.scalar(
        insert(Family).values(is_sample=True, **sample["family"]).returning(Family.id)
    )

    people = {}
    for person in sample["people"]:
        people[person["name"]] = connection.scalar(
            insert(Person).values(family_id=family_id, **person).returning(Person.id)
        )

    connection.execute(
        insert(PantryItem),
        [
            {
                "family_id": family_id,
                "ingredient_id": ingredients[item["ingredient"]].id,
                "label": ingredients[item["ingredient"]].name,
                "qty": item["qty"],
                "unit": item["unit"],
                "place": item["place"],
                "bought_on": today - timedelta(days=item["bought_days_ago"]),
                "expires_on": today + timedelta(days=item["expires_in_days"]),
                "low_stock_below": item.get("low_stock_below"),
            }
            for item in sample["pantry"]
        ],
    )
    connection.execute(
        insert(CookedLog),
        [
            {
                "family_id": family_id,
                "recipe_id": recipes[meal["recipe"]],
                "cooked_on": today - timedelta(days=meal["days_ago"]),
                "servings": meal["servings"],
            }
            for meal in sample["cooked"]
        ],
    )
    connection.execute(
        insert(Rating),
        [
            {
                "family_id": family_id,
                "person_id": people[rating["person"]],
                "recipe_id": recipes[rating["recipe"]],
                "stars": rating["stars"],
            }
            for rating in sample["ratings"]
        ],
    )
    return family_id


def main() -> None:
    with get_engine().begin() as connection:
        family_id = reset(connection, date.today())
    print(f"The sample kitchen is ready (family {family_id}).")


if __name__ == "__main__":
    main()
