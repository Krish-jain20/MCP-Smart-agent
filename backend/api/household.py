"""What the Pantry, Shopping, Recipes and Family screens need. No model is involved.

Pressing a button is the person's approval, so these routes save at once. Everything except a
change to a person or the budget can be undone with its `batch`. Routes that take no body are PUT
or DELETE, because a browser will not let another website send those.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field
from sqlalchemy import Connection, delete, func, insert, select, update

from backend.api.shared import TheKitchen, call_tool
from backend.constants import ALLERGENS, CUISINES, DIETS, MEALS
from backend.db.models import (
    Family,
    Ingredient,
    PantryItem,
    Person,
    Rating,
    Recipe,
    ShoppingItem,
    WasteLog,
)
from backend.db.rules_input import load_catalogue, visible_to
from backend.mcp_servers import pantry, profiles, recipes, shopping
from backend.mcp_servers.common import Kitchen, Name, Quantity, UnitName, find_ingredient
from backend.mcp_servers.recipes import (
    Bowl,
    FullRecipe,
    Summary,
    bowls_for_all,
    find_recipes,
    plan_recipe,
)
from backend.rules import Line, NoCost, line_cost
from backend.typed_items import read_items

router = APIRouter(prefix="/api")

MOST_ITEMS = 60


class Done(BaseModel):
    message: str
    batch: UUID | None = Field(description="Give this to /api/undo to take it back")


@contextmanager
def _one_action(kitchen: Kitchen) -> Iterator[tuple[Kitchen, UUID]]:
    """All of it is saved, or none of it, and it is undone together."""
    batch = uuid4()
    try:
        with kitchen.together(keep=True, batch=batch) as together:
            yield together, batch
    except ToolError as problem:
        raise HTTPException(422, str(problem)) from None


def _mine(connection: Connection, kitchen: Kitchen, model: Any, row_id: int) -> Any:
    row = connection.execute(
        select(model.__table__).where(model.id == row_id, model.family_id == kitchen.family_id)
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "This is no longer here. Someone may have changed it.")
    return row


# --- Typing what was bought ---


class Typed(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=2000)]
    to: Literal["pantry", "list"]


class ReadItem(BaseModel):
    text: str
    name: str
    qty: float | None
    unit: str | None
    unsure: str = Field(description="What the person has to fill in. Empty if nothing")
    verified: bool
    ingredient: str | None
    section: str | None
    place: str | None = None
    expires_on: date | None = None
    rupees: float | None = Field(default=None, description="An estimate")


@router.post("/read-items")
async def read_typed(body: Typed, kitchen: TheKitchen) -> list[ReadItem]:
    """What we understood. Nothing is saved."""
    items = read_items(body.text)
    if len(items) > MOST_ITEMS:
        raise HTTPException(422, f"Please add at most {MOST_ITEMS} things at a time.")
    with kitchen.begin() as connection:
        catalogue = load_catalogue(connection)
        found = [find_ingredient(connection, catalogue, item.name[:120]) for item in items]
    read = []
    with kitchen.together(keep=False) as rehearsal:
        for item, known in zip(items, found, strict=True):
            line = ReadItem(
                text=item.text,
                name=known.name if known else item.name[:120],
                qty=item.qty,
                unit=item.unit,
                unsure=item.unsure,
                verified=known is not None,
                ingredient=known.key if known else None,
                section=known.section if known else None,
                place=pantry.usual_place(known) if known else "room",
            )
            if item.qty is not None:
                wanted = {"name": line.name, "qty": item.qty, "unit": item.unit}
                try:
                    if body.to == "pantry":
                        server = pantry.build(rehearsal, allow_writes=True)
                        added = await call_tool(server, "add_item", **wanted)
                        line.expires_on = pantry.Added(**added).item.expires_on
                    else:
                        server = shopping.build(rehearsal)
                        cost = await call_tool(server, "estimate_cost", items=[wanted])
                        line.rupees = cost["items"][0]["estimated_rupees"]
                except ToolError:
                    line.qty, line.unsure = None, "How much is it?"
            read.append(line)
    return read


# --- Pantry ---


@router.get("/pantry")
async def whole_pantry(kitchen: TheKitchen) -> list[pantry.Item]:
    return (await call_tool(pantry.build(kitchen), "list_items"))["items"]


class NewItem(BaseModel):
    name: Name
    qty: Quantity
    unit: UnitName
    place: pantry.Place | None = None
    expires_on: date | None = None


class NewItems(BaseModel):
    items: Annotated[list[NewItem], Field(min_length=1, max_length=MOST_ITEMS)]


def _things(count: int) -> str:
    return "1 thing" if count == 1 else f"{count} things"


@router.post("/pantry")
async def add_to_pantry(body: NewItems, kitchen: TheKitchen) -> Done:
    with _one_action(kitchen) as (together, batch):
        server = pantry.build(together, allow_writes=True)
        for item in body.items:
            await call_tool(server, "add_item", **item.model_dump(mode="json"))
    return Done(message=f"Added {_things(len(body.items))} to the kitchen.", batch=batch)


class Finish(BaseModel):
    how: Literal["used", "wasted"]
    qty: Quantity | None = Field(default=None, description="In the item's own unit. Empty for all")


@router.post("/pantry/{item_id}/finish")
def finish_item(item_id: int, body: Finish, kitchen: TheKitchen) -> Done:
    """Take this item out, because it was used or thrown away."""
    with _one_action(kitchen) as (together, batch), together.begin() as connection:
        changes = together.changes(connection)
        row = _mine(connection, kitchen, PantryItem, item_id)
        have = float(row.qty)
        qty = have if body.qty is None else body.qty
        if qty > have + 0.0005:
            raise HTTPException(422, f"There is only {have:g} {row.unit} of {row.label}.")
        if qty >= have - 0.0005:
            changes.delete(PantryItem, row.id)
        else:
            changes.update(PantryItem, row.id, qty=round(have - qty, 3))
        if body.how == "wasted" and qty > 0:
            changes.insert(
                WasteLog,
                ingredient_id=row.ingredient_id,
                label=row.label,
                qty=qty,
                unit=row.unit,
                estimated_cost=_cost(connection, row, qty),
                wasted_on=kitchen.today(),
            )
    done = "Used" if body.how == "used" else "Threw away"
    return Done(message=f"{done} {qty:g} {row.unit} of {row.label}.", batch=batch)


def _cost(connection: Connection, row: Any, qty: float) -> float | None:
    if row.ingredient_id is None:
        return None
    key = connection.scalar(select(Ingredient.key).where(Ingredient.id == row.ingredient_id))
    line = Line(text=row.label, qty=qty, unit=row.unit, ingredient=key)
    try:
        return round(line_cost(line, 1, load_catalogue(connection)), 2)
    except NoCost:
        return None


# --- Shopping ---


class Shopping(BaseModel):
    list: shopping.ShoppingList
    weekly_budget: float | None


@router.get("/shopping")
async def shopping_list(kitchen: TheKitchen) -> Shopping:
    family = await call_tool(profiles.build(kitchen), "get_family")
    found = await call_tool(shopping.build(kitchen), "view_list")
    return Shopping(list=found, weekly_budget=family["weekly_budget"])


class Wishes(BaseModel):
    items: Annotated[list[shopping.Wanted], Field(min_length=1, max_length=MOST_ITEMS)]


@router.post("/shopping")
async def add_to_shopping(body: Wishes, kitchen: TheKitchen) -> Done:
    with _one_action(kitchen) as (together, batch):
        server = shopping.build(together, allow_writes=True)
        await call_tool(server, "add_to_list", items=[i.model_dump() for i in body.items])
    return Done(message=f"Added {_things(len(body.items))} to the list.", batch=batch)


class Tick(BaseModel):
    ticked: bool


@router.put("/shopping/{item_id}")
def tick_item(item_id: int, body: Tick, kitchen: TheKitchen) -> Done:
    with _one_action(kitchen) as (together, batch), together.begin() as connection:
        changes = together.changes(connection)
        row = _mine(connection, kitchen, ShoppingItem, item_id)
        if (row.ticked_at is not None) == body.ticked:
            return Done(message=row.label, batch=None)
        changes.update(ShoppingItem, row.id, ticked_at=datetime.now(UTC) if body.ticked else None)
    return Done(message=row.label, batch=batch)


@router.delete("/shopping/{item_id}")
def remove_from_shopping(item_id: int, kitchen: TheKitchen) -> Done:
    with _one_action(kitchen) as (together, batch), together.begin() as connection:
        changes = together.changes(connection)
        row = _mine(connection, kitchen, ShoppingItem, item_id)
        changes.delete(ShoppingItem, row.id)
    return Done(message=f"Removed {row.label} from the list.", batch=batch)


@router.put("/shopping-put-away")
async def put_away(kitchen: TheKitchen) -> Done:
    """Move everything ticked from the list to the kitchen."""
    with _one_action(kitchen) as (together, batch):
        with together.begin() as connection:
            changes = together.changes(connection)
            rows = connection.execute(
                select(ShoppingItem.__table__)
                .where(
                    ShoppingItem.family_id == kitchen.family_id, ShoppingItem.ticked_at.is_not(None)
                )
                .order_by(ShoppingItem.id)
            ).all()
            if not rows:
                raise HTTPException(409, "Tick what you have bought first.")
            for row in rows:
                changes.delete(ShoppingItem, row.id)
        server = pantry.build(together, allow_writes=True)
        for row in rows:
            bought = {"name": row.label, "qty": float(row.qty), "unit": row.unit}
            await call_tool(server, "add_item", **bought)
    return Done(message=f"Put {_things(len(rows))} in the kitchen.", batch=batch)


# --- Recipes ---


class RecipeCard(Summary):
    bowls: list[Bowl]


class RecipeList(BaseModel):
    recipes: list[RecipeCard]
    not_suitable: list[Summary] = Field(description="Each with its reasons in `problems`")
    checked_for: list[str]
    cuisines: list[str]
    meals: list[str]


@router.get("/recipes")
def recipe_list(
    kitchen: TheKitchen,
    query: Annotated[str, Field(max_length=200)] = "",
    cuisine: Literal[CUISINES] | None = None,
    meal: Literal[MEALS] | None = None,
    max_minutes: Annotated[int | None, Field(gt=0)] = None,
    max_spice: Annotated[int | None, Field(ge=0, le=3)] = None,
) -> RecipeList:
    try:
        found = find_recipes(
            kitchen,
            query=query,
            cuisine=cuisine,
            meal=meal,
            max_minutes=max_minutes,
            max_spice=max_spice,
            include_unsuitable=True,
        )
    except ToolError as problem:
        raise HTTPException(409, str(problem)) from None
    good = [r for r in found.recipes if r.suitable]
    bowls = bowls_for_all(kitchen, [r.id for r in good]) if good else {}
    return RecipeList(
        recipes=[RecipeCard(**r.model_dump(), bowls=bowls.get(r.id, [])) for r in good],
        not_suitable=[r for r in found.recipes if not r.suitable],
        checked_for=found.checked_for,
        cuisines=list(CUISINES),
        meals=list(MEALS),
    )


class Stars(BaseModel):
    person: str
    stars: int | None


class RecipePage(BaseModel):
    recipe: FullRecipe
    bowls: list[Bowl]
    stars: list[Stars]


@router.get("/recipes/{recipe_id}")
async def recipe_page(
    recipe_id: int,
    kitchen: TheKitchen,
    servings: Annotated[int | None, Field(gt=0, le=100)] = None,
) -> RecipePage:
    """One recipe, with amounts for everyone eating today unless told otherwise."""
    family = await call_tool(profiles.build(kitchen), "get_family")
    eating = sum(p["eating_today"] for p in family["people"]) or len(family["people"])
    try:
        found = await call_tool(
            recipes.build(kitchen),
            "get_recipe",
            recipe_id=recipe_id,
            servings=servings or eating or None,
        )
    except ToolError as problem:
        raise HTTPException(404, str(problem)) from None
    with kitchen.begin() as connection:
        rows = connection.execute(
            select(Person.name, Rating.stars)
            .outerjoin(Rating, (Rating.person_id == Person.id) & (Rating.recipe_id == recipe_id))
            .where(Person.family_id == kitchen.family_id)
            .order_by(Person.id)
        ).all()
    return RecipePage(
        recipe=found,
        bowls=bowls_for_all(kitchen, [recipe_id]).get(recipe_id, []),
        stars=[Stars(person=r.name, stars=r.stars) for r in rows],
    )


class Rate(BaseModel):
    person: Name
    stars: Annotated[int, Field(ge=1, le=5)]


@router.post("/recipes/{recipe_id}/stars")
async def rate(recipe_id: int, body: Rate, kitchen: TheKitchen) -> Done:
    with _one_action(kitchen) as (together, batch):
        server = profiles.build(together, allow_writes=True)
        saved = await call_tool(server, "save_rating", recipe_id=recipe_id, **body.model_dump())
    return Done(message=f"{saved['person']} gave it {saved['stars']} of 5.", batch=batch)


@router.put("/recipes/{recipe_id}/missing-to-list")
async def buy_missing(recipe_id: int, kitchen: TheKitchen) -> Done:
    """Put what a dish still needs on the list, for everyone eating today."""
    plan = plan_recipe(kitchen, recipe_id)
    if plan is None:
        raise HTTPException(404, f"There is no recipe {recipe_id}.")
    if not plan.to_buy:
        return Done(message="Everything is at home or on the list already.", batch=None)
    with _one_action(kitchen) as (together, batch):
        server = shopping.build(together, allow_writes=True)
        wanted = [vars(amount) for amount in plan.to_buy]
        await call_tool(server, "add_to_list", items=wanted, recipe_id=recipe_id)
    return Done(message=f"Added {_things(len(wanted))} to the list.", batch=batch)


# --- Family ---


class PersonIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=60, pattern=r"\S")]
    diet: Literal[DIETS]
    allergies: Annotated[list[Literal[ALLERGENS]], Field(max_length=len(ALLERGENS))] = []
    eating_today: bool = True


class PersonOut(PersonIn):
    id: int


class FamilyPage(BaseModel):
    name: str
    weekly_budget: float | None
    people: list[PersonOut]
    diets: list[str]
    allergens: list[str]
    recipes: int
    suitable: int = Field(description="Saved recipes that suit everyone eating today")


@router.get("/family")
def family_page(kitchen: TheKitchen) -> FamilyPage:
    with kitchen.begin() as connection:
        family = connection.execute(
            select(Family.name, Family.weekly_budget).where(Family.id == kitchen.family_id)
        ).one()
        people = connection.execute(
            select(Person.__table__)
            .where(Person.family_id == kitchen.family_id)
            .order_by(Person.id)
        ).all()
        total = connection.scalar(
            select(func.count(Recipe.id)).where(visible_to(kitchen.family_id))
        )
    return FamilyPage(
        name=family.name,
        weekly_budget=None if family.weekly_budget is None else float(family.weekly_budget),
        people=[
            PersonOut(
                id=p.id,
                name=p.name,
                diet=p.diet,
                allergies=p.allergies,
                eating_today=p.eating_today,
            )
            for p in people
        ],
        diets=list(DIETS),
        allergens=list(ALLERGENS),
        recipes=total,
        suitable=len(find_recipes(kitchen).recipes) if people else 0,
    )


class Budget(BaseModel):
    weekly_budget: Annotated[float, Field(gt=0, le=1_000_000, allow_inf_nan=False)] | None


@router.put("/family")
def set_budget(body: Budget, kitchen: TheKitchen) -> FamilyPage:
    with kitchen.begin() as connection:
        connection.execute(
            update(Family)
            .where(Family.id == kitchen.family_id)
            .values(weekly_budget=body.weekly_budget)
        )
    return family_page(kitchen)


def _check_name(connection: Connection, kitchen: Kitchen, name: str, but: int | None) -> str:
    """Reasons and ratings use names, so two people cannot share one."""
    name = name.strip()
    same = select(Person.id).where(
        Person.family_id == kitchen.family_id,
        func.lower(Person.name) == name.lower(),
        Person.id != (but or 0),
    )
    if connection.scalar(same.limit(1)):
        raise HTTPException(409, f"There is already someone called {name}.")
    return name


@router.post("/family/people")
def add_person(body: PersonIn, kitchen: TheKitchen) -> FamilyPage:
    with kitchen.begin() as connection:
        kitchen.changes(connection)  # takes the family's turn, so that names stay different
        values = body.model_dump() | {"name": _check_name(connection, kitchen, body.name, None)}
        connection.execute(insert(Person).values(family_id=kitchen.family_id, **values))
    return family_page(kitchen)


@router.put("/family/people/{person_id}")
def change_person(person_id: int, body: PersonIn, kitchen: TheKitchen) -> FamilyPage:
    with kitchen.begin() as connection:
        kitchen.changes(connection)
        _mine(connection, kitchen, Person, person_id)
        values = body.model_dump() | {
            "name": _check_name(connection, kitchen, body.name, person_id)
        }
        connection.execute(update(Person).where(Person.id == person_id).values(**values))
    return family_page(kitchen)


@router.delete("/family/people/{person_id}")
def remove_person(person_id: int, kitchen: TheKitchen) -> FamilyPage:
    """Their ratings go too."""
    with kitchen.begin() as connection:
        kitchen.changes(connection)
        _mine(connection, kitchen, Person, person_id)
        others = select(func.count(Person.id)).where(
            Person.family_id == kitchen.family_id, Person.id != person_id
        )
        if not connection.scalar(others):
            raise HTTPException(409, "Recipes are checked for the people here, so keep one person.")
        connection.execute(delete(Person).where(Person.id == person_id))
    return family_page(kitchen)
