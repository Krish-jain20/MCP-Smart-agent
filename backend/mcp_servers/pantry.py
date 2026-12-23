"""What the family has at home: `uv run python -m backend.mcp_servers.pantry`."""

from datetime import date, timedelta
from typing import Annotated, Any, Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field
from sqlalchemy import Connection, select

from backend.db.models import Ingredient, PantryItem
from backend.db.rules_input import load_catalogue
from backend.mcp_servers.common import (
    READ,
    WRITE,
    Kitchen,
    Name,
    Quantity,
    UnitName,
    find_ingredient,
    finish,
    grams,
    make_server,
    run,
    standard_amount,
)

EXPIRY_NOTE = (
    "Expiry dates are estimates. Never say food past its date is safe. "
    "Look at food and smell it before using it."
)
USE_SOON_DAYS = 3

Place = Literal["room", "fridge", "freezer"]


class Item(BaseModel):
    id: int
    name: str
    ingredient: str | None = Field(description="Key in the ingredient table. Empty if not verified")
    section: str | None
    qty: float
    unit: str
    place: str
    expires_on: date | None
    days_left: int | None
    expiry_is_estimate: bool
    status: Literal["fresh", "use soon", "past its date", "no date"]
    low_stock: bool


class Items(BaseModel):
    items: list[Item]
    note: str = EXPIRY_NOTE


class Expiring(BaseModel):
    use_soon: list[Item]
    past_their_date: list[Item] = Field(description="Do not cook with these or call them safe")
    note: str = EXPIRY_NOTE


class Added(BaseModel):
    item: Item
    verified: bool = Field(description="False if the name matched no known ingredient")
    message: str


class Used(BaseModel):
    name: str
    used_qty: float
    unit: str
    left: list[Item]
    message: str


def pantry_rows(connection: Connection, family_id: int, *where: Any):
    """Pantry items with their ingredient, the soonest to expire first."""
    return connection.execute(
        select(
            PantryItem.__table__,
            Ingredient.key,
            Ingredient.section,
            Ingredient.grams_per_piece,
            Ingredient.grams_per_ml,
        )
        .outerjoin(Ingredient, Ingredient.id == PantryItem.ingredient_id)
        .where(PantryItem.family_id == family_id, *where)
        .order_by(PantryItem.expires_on.asc().nulls_last(), PantryItem.id)
    ).all()


def _item(row: Any, today: date) -> Item:
    days = (row.expires_on - today).days if row.expires_on else None
    if days is None:
        status = "no date"
    elif days < 0:
        status = "past its date"
    else:
        status = "use soon" if days <= USE_SOON_DAYS else "fresh"
    return Item(
        id=row.id,
        name=row.label,
        ingredient=row.key,
        section=row.section,
        qty=float(row.qty),
        unit=row.unit,
        place=row.place,
        expires_on=row.expires_on,
        days_left=days,
        expiry_is_estimate=row.expiry_is_estimate,
        status=status,
        low_stock=row.low_stock_below is not None and row.qty < row.low_stock_below,
    )


def usual_place(ingredient: Any) -> Place:
    """Where it lasts longest, without assuming that anyone freezes it."""
    room, fridge = ingredient.shelf_life_room, ingredient.shelf_life_fridge
    return "fridge" if fridge and (not room or fridge > room) else "room"


def build(kitchen: Kitchen, *, allow_writes: bool = False) -> FastMCP:
    server = make_server("Pantry", f"What this family has at home. {EXPIRY_NOTE}")

    @server.tool(**READ)
    def list_items(
        section: Annotated[str | None, Field(description="Such as vegetables or pulses")] = None,
        place: Place | None = None,
    ) -> Items:
        """List everything in the kitchen, the soonest to expire first."""
        where = []
        if section:
            where.append(Ingredient.section == section.strip().lower())
        if place:
            where.append(PantryItem.place == place)
        with kitchen.begin() as connection:
            rows = pantry_rows(connection, kitchen.family_id, *where)
        return Items(items=[_item(row, kitchen.today()) for row in rows])

    @server.tool(**READ)
    def expiring_soon(days: Annotated[int, Field(ge=0, le=60)] = USE_SOON_DAYS) -> Expiring:
        """List food to use within some days. Food already past its date is listed apart."""
        today = kitchen.today()
        with kitchen.begin() as connection:
            rows = pantry_rows(
                connection,
                kitchen.family_id,
                PantryItem.expires_on <= today + timedelta(days=days),
                PantryItem.qty > 0,
            )
        items = [_item(row, today) for row in rows]
        return Expiring(
            use_soon=[i for i in items if i.status != "past its date"],
            past_their_date=[i for i in items if i.status == "past its date"],
        )

    @server.tool(**WRITE)
    def add_item(
        name: Name,
        qty: Quantity,
        unit: UnitName,
        place: Place | None = None,
        expires_on: Annotated[
            date | None, Field(description="Only if printed on the pack. Otherwise it is estimated")
        ] = None,
        bought_on: date | None = None,
    ) -> Added:
        """Add food to the kitchen. Call only after the person approves."""
        amount, standard_unit = standard_amount(qty, unit)
        bought = bought_on or kitchen.today()
        if bought > kitchen.today():
            raise ToolError("bought_on is in the future.")
        with kitchen.begin() as connection:
            found = find_ingredient(connection, load_catalogue(connection), name)
            where = place or (usual_place(found) if found else "room")
            days = getattr(found, f"shelf_life_{where}") if found else None
            estimated = expires_on is None
            if estimated and days:
                expires_on = bought + timedelta(days=days)
            new_id = kitchen.changes(connection).insert(
                PantryItem,
                ingredient_id=found.id if found else None,
                label=found.name if found else name.strip(),
                qty=amount,
                unit=standard_unit,
                place=where,
                bought_on=bought,
                expires_on=expires_on,
                expiry_is_estimate=estimated,
            )
            row = pantry_rows(connection, kitchen.family_id, PantryItem.id == new_id)[0]
        message = f"Added {row.label}."
        if found is None:
            message += " We do not know this ingredient, so it is not verified for allergies."
        elif expires_on is None:
            message += f" We have no shelf life for it in the {where}, so it has no date."
        return Added(item=_item(row, kitchen.today()), verified=found is not None, message=message)

    @server.tool(**WRITE)
    def use_item(name: Name, qty: Quantity, unit: UnitName) -> Used:
        """Take food out of the kitchen after cooking. Call only after the person approves."""
        amount, standard_unit = standard_amount(qty, unit)
        today = kitchen.today()
        with kitchen.begin() as connection:
            found = find_ingredient(connection, load_catalogue(connection), name)
            mine = (
                PantryItem.ingredient_id == found.id
                if found
                else PantryItem.ingredient_id.is_(None) & (PantryItem.label == name.strip())
            )
            changes = kitchen.changes(connection)
            rows = pantry_rows(connection, kitchen.family_id, mine, PantryItem.qty > 0)
            if not rows:
                raise ToolError(f"There is no {name} in the kitchen.")
            # Good food first, the soonest to expire of it, and only then anything past its date.
            rows.sort(key=lambda r: r.expires_on is not None and r.expires_on < today)

            used_old = False
            left_to_take = _in_unit(amount, standard_unit, rows[0].unit, rows[0], name)
            unit_now = rows[0].unit
            for row in rows:
                take = _in_unit(left_to_take, unit_now, row.unit, row, name)
                have = float(row.qty)
                used_old |= row.expires_on is not None and row.expires_on < today
                if take >= have - 0.0005:
                    changes.delete(PantryItem, row.id)
                    left_to_take, unit_now = max(take - have, 0), row.unit
                else:
                    changes.update(PantryItem, row.id, qty=round(have - take, 3))
                    left_to_take = 0
                if left_to_take <= 0.0005:
                    break
            else:
                # Raising undoes everything above.
                have = ", ".join(f"{float(r.qty):g} {r.unit}" for r in rows)
                raise ToolError(f"There is not enough {name}. The kitchen has {have}.")
            left = pantry_rows(connection, kitchen.family_id, mine)
        message = f"Used {amount:g} {standard_unit} of {rows[0].label}."
        if used_old:
            message += " Some of it was past its estimated date, so it may not be safe to eat."
        return Used(
            name=rows[0].label,
            used_qty=amount,
            unit=standard_unit,
            left=[_item(row, today) for row in left],
            message=message,
        )

    return finish(server, allow_writes=allow_writes)


def _in_unit(qty: float, unit: str, wanted: str, row: Any, name: str) -> float:
    if unit == wanted:
        return qty
    total, one = grams(qty, unit, row), grams(1, wanted, row)
    if total is None or not one:
        raise ToolError(f"{name} is stored in {wanted}, and {unit} cannot be converted to it.")
    return total / one


if __name__ == "__main__":
    run(build)
