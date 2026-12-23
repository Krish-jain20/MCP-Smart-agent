"""Who is in the family and what they like: `uv run python -m backend.mcp_servers.profiles`."""

from typing import Annotated

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from backend.db.models import CookedLog, Family, Person, Rating, Recipe
from backend.db.rules_input import visible_to
from backend.mcp_servers.common import READ, WRITE, Kitchen, Name, finish, make_server, run


class PersonInfo(BaseModel):
    name: str
    diet: str
    allergies: list[str]
    eating_today: bool
    language: str


class FamilyInfo(BaseModel):
    name: str
    weekly_budget: float | None
    people: list[PersonInfo]


class Favourite(BaseModel):
    recipe_id: int
    title: str
    average_stars: float
    stars: dict[str, int] = Field(description="Stars by person")
    times_cooked: int


class Favourites(BaseModel):
    favourites: list[Favourite]


class RatingSaved(BaseModel):
    person: str
    recipe: str
    stars: int
    replaced: int | None = Field(description="The earlier rating, if there was one")


def build(kitchen: Kitchen, *, allow_writes: bool = False) -> FastMCP:
    server = make_server(
        "Profiles", "The people in this family: their diets, allergies and favourite dishes."
    )

    @server.tool(**READ)
    def get_family() -> FamilyInfo:
        """Get everyone's diet and allergies, and who is eating today."""
        with kitchen.begin() as connection:
            family = connection.execute(
                select(Family.__table__).where(Family.id == kitchen.family_id)
            ).one_or_none()
            if family is None:
                raise ToolError("This family no longer exists.")
            people = connection.execute(
                select(Person.__table__)
                .where(Person.family_id == kitchen.family_id)
                .order_by(Person.id)
            ).all()
        budget = family.weekly_budget
        return FamilyInfo(
            name=family.name,
            weekly_budget=None if budget is None else float(budget),
            people=[
                PersonInfo(
                    name=p.name,
                    diet=p.diet,
                    allergies=p.allergies,
                    eating_today=p.eating_today,
                    language=p.language,
                )
                for p in people
            ],
        )

    @server.tool(**READ)
    def get_favourites(
        min_stars: Annotated[float, Field(ge=1, le=5)] = 4,
        limit: Annotated[int, Field(ge=1, le=50)] = 10,
    ) -> Favourites:
        """List the dishes this family rated highest. They are not checked for safety here."""
        with kitchen.begin() as connection:
            ratings = connection.execute(
                select(Recipe.id, Recipe.title, Person.name, Rating.stars)
                .join(Rating, Rating.recipe_id == Recipe.id)
                .join(Person, Person.id == Rating.person_id)
                .where(Rating.family_id == kitchen.family_id, visible_to(kitchen.family_id))
                .order_by(Recipe.id, Person.id)
            ).all()
            cooked = dict(
                connection.execute(
                    select(CookedLog.recipe_id, func.count())
                    .where(CookedLog.family_id == kitchen.family_id)
                    .group_by(CookedLog.recipe_id)
                ).all()
            )
        titles: dict[int, str] = {}
        stars: dict[int, dict[str, int]] = {}
        for recipe_id, title, person, given in ratings:
            titles[recipe_id] = title
            stars.setdefault(recipe_id, {})[person] = given
        favourites = [
            Favourite(
                recipe_id=recipe_id,
                title=titles[recipe_id],
                average_stars=round(sum(given.values()) / len(given), 2),
                stars=given,
                times_cooked=cooked.get(recipe_id, 0),
            )
            for recipe_id, given in stars.items()
        ]
        favourites = [f for f in favourites if f.average_stars >= min_stars]
        favourites.sort(key=lambda f: (-f.average_stars, -f.times_cooked, f.title))
        return Favourites(favourites=favourites[:limit])

    @server.tool(**WRITE)
    def save_rating(
        person: Name, recipe_id: int, stars: Annotated[int, Field(ge=1, le=5)]
    ) -> RatingSaved:
        """Save one person's stars for a dish. The app calls this when they click a star."""
        with kitchen.begin() as connection:
            who = connection.execute(
                select(Person.id, Person.name).where(
                    Person.family_id == kitchen.family_id,
                    func.lower(Person.name) == person.strip().lower(),
                )
            ).all()
            if len(who) != 1:
                raise ToolError(f"There is no single person called {person!r} in this family.")
            title = connection.scalar(
                select(Recipe.title).where(Recipe.id == recipe_id, visible_to(kitchen.family_id))
            )
            if title is None:
                raise ToolError(f"There is no recipe {recipe_id}.")
            changes = kitchen.changes(connection)
            old = connection.execute(
                select(Rating.id, Rating.stars).where(
                    Rating.family_id == kitchen.family_id,
                    Rating.person_id == who[0].id,
                    Rating.recipe_id == recipe_id,
                )
            ).one_or_none()
            if old:
                changes.update(Rating, old.id, stars=stars)
            else:
                changes.insert(Rating, person_id=who[0].id, recipe_id=recipe_id, stars=stars)
        return RatingSaved(
            person=who[0].name, recipe=title, stars=stars, replaced=old.stars if old else None
        )

    return finish(server, allow_writes=allow_writes)


if __name__ == "__main__":
    run(build)
