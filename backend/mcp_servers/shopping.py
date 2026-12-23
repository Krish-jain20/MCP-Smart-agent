"""The shopping list and what it may cost: `uv run python -m backend.mcp_servers.shopping`."""

from datetime import date
from typing import Annotated, Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field
from sqlalchemy import Connection, select

from backend.db.models import Ingredient, Recipe, ShoppingItem
from backend.db.rules_input import load_catalogue, visible_to
from backend.mcp_servers.common import (
    READ,
    WRITE,
    Kitchen,
    Name,
    Quantity,
    UnitName,
    find_ingredient,
    finish,
    make_server,
    run,
    standard_amount,
)
from backend.rules import Catalogue, Line, NoCost, line_cost

COST_NOTE = "Costs are estimates from dated prices. Say so, and name anything with no price."


class Wanted(BaseModel):
    name: Name
    qty: Quantity
    unit: UnitName


Wish = Annotated[list[Wanted], Field(min_length=1, max_length=60)]


class Entry(BaseModel):
    id: int
    name: str
    qty: float
    unit: str
    estimated_rupees: float | None = Field(description="Empty if there is no price")
    ticked: bool
    verified: bool = Field(description="False if the name matched no known ingredient")


class Section(BaseModel):
    section: str
    items: list[Entry]


class ShoppingList(BaseModel):
    sections: list[Section]
    estimated_total_rupees: float = Field(description="Unticked items that have a price")
    without_a_price: list[str]
    note: str = COST_NOTE


class CostLine(BaseModel):
    name: str
    qty: float
    unit: str
    estimated_rupees: float | None
    price_date: date | None
    price_source: str | None
    problem: str | None


class Estimate(BaseModel):
    items: list[CostLine]
    estimated_total_rupees: float
    complete: bool = Field(description="False if any item has no price, so the total is too low")
    note: str = COST_NOTE


class AddedToList(BaseModel):
    items: list[Entry]
    not_verified: list[str]


def _cost(name: str, qty: float, unit: str, found: Any, catalogue: Catalogue) -> float:
    if found is None:
        raise NoCost(f"we do not know the ingredient {name!r}")
    line = Line(text=found.name, qty=qty, unit=unit, ingredient=found.key)
    return round(line_cost(line, 1, catalogue), 2)


def _rows(connection: Connection, family_id: int, *where: Any):
    return connection.execute(
        select(ShoppingItem.__table__, Ingredient.section)
        .outerjoin(Ingredient, Ingredient.id == ShoppingItem.ingredient_id)
        .where(ShoppingItem.family_id == family_id, *where)
        .order_by(ShoppingItem.id)
    ).all()


def _entry(row: Any) -> Entry:
    cost = row.estimated_cost
    return Entry(
        id=row.id,
        name=row.label,
        qty=float(row.qty),
        unit=row.unit,
        estimated_rupees=None if cost is None else float(cost),
        ticked=row.ticked_at is not None,
        verified=row.ingredient_id is not None,
    )


def build(kitchen: Kitchen, *, allow_writes: bool = False) -> FastMCP:
    server = make_server("Shopping", f"This family's shopping list. {COST_NOTE}")

    @server.tool(**READ)
    def view_list() -> ShoppingList:
        """Show the shopping list, grouped by store section."""
        with kitchen.begin() as connection:
            rows = _rows(connection, kitchen.family_id)
        sections: dict[str, list[Entry]] = {}
        for row in rows:
            sections.setdefault(row.section or "not known", []).append(_entry(row))
        to_buy = [e for items in sections.values() for e in items if not e.ticked]
        return ShoppingList(
            sections=[Section(section=s, items=items) for s, items in sorted(sections.items())],
            estimated_total_rupees=round(sum(e.estimated_rupees or 0 for e in to_buy), 2),
            without_a_price=[e.name for e in to_buy if e.estimated_rupees is None],
        )

    @server.tool(**READ)
    def estimate_cost(items: Wish) -> Estimate:
        """Estimate what some items would cost. An item with no price is named, never guessed."""
        lines = []
        with kitchen.begin() as connection:
            catalogue = load_catalogue(connection)
            for item in items:
                qty, unit = standard_amount(item.qty, item.unit)
                found = find_ingredient(connection, catalogue, item.name)
                cost = problem = None
                try:
                    cost = _cost(item.name, qty, unit, found, catalogue)
                except NoCost as reason:
                    problem = str(reason)
                lines.append(
                    CostLine(
                        name=found.name if found else item.name,
                        qty=qty,
                        unit=unit,
                        estimated_rupees=cost,
                        price_date=found.price_updated_on if found else None,
                        price_source=found.price_source if found else None,
                        problem=problem,
                    )
                )
        return Estimate(
            items=lines,
            estimated_total_rupees=round(sum(x.estimated_rupees or 0 for x in lines), 2),
            complete=all(x.estimated_rupees is not None for x in lines),
        )

    @server.tool(**WRITE)
    def add_to_list(items: Wish, recipe_id: int | None = None) -> AddedToList:
        """Add items to the shopping list. Call only after the person approves.

        The same item in the same unit is added to the amount already on the list.
        """
        with kitchen.begin() as connection:
            if recipe_id is not None:
                mine = select(Recipe.id).where(
                    Recipe.id == recipe_id, visible_to(kitchen.family_id)
                )
                if connection.scalar(mine) is None:
                    raise ToolError(f"There is no recipe {recipe_id}.")
            catalogue = load_catalogue(connection)
            changes = kitchen.changes(connection)
            touched, not_verified = [], []
            for item in items:
                qty, unit = standard_amount(item.qty, item.unit)
                found = find_ingredient(connection, catalogue, item.name)
                label = found.name if found else item.name.strip()
                if found is None:
                    not_verified.append(label)
                same = (
                    ShoppingItem.ingredient_id == found.id
                    if found
                    else ShoppingItem.ingredient_id.is_(None) & (ShoppingItem.label == label)
                )
                old = _rows(
                    connection,
                    kitchen.family_id,
                    same,
                    ShoppingItem.unit == unit,
                    ShoppingItem.ticked_at.is_(None),
                )
                total = qty + (float(old[0].qty) if old else 0)
                try:
                    cost = _cost(label, total, unit, found, catalogue)
                except NoCost:
                    cost = None
                if old:
                    changes.update(ShoppingItem, old[0].id, qty=total, estimated_cost=cost)
                    touched.append(old[0].id)
                else:
                    touched.append(
                        changes.insert(
                            ShoppingItem,
                            ingredient_id=found.id if found else None,
                            recipe_id=recipe_id,
                            label=label,
                            qty=total,
                            unit=unit,
                            estimated_cost=cost,
                        )
                    )
            rows = _rows(connection, kitchen.family_id, ShoppingItem.id.in_(touched))
        return AddedToList(items=[_entry(row) for row in rows], not_verified=not_verified)

    return finish(server, allow_writes=allow_writes)


if __name__ == "__main__":
    run(build)
