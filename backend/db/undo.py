"""Put back what one action changed."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from backend.db.changes import as_json
from backend.db.models import (
    ChangeHistory,
    CookedLog,
    Family,
    MealPlan,
    PantryItem,
    Rating,
    Recipe,
    ShoppingItem,
    WasteLog,
)

# Only these are ever changed through `Changes`, so only these can be put back.
_TABLES = {
    m.__tablename__: m.__table__
    for m in (PantryItem, ShoppingItem, Rating, Recipe, CookedLog, WasteLog)
}
_NAMES = {
    "pantry_items": "the kitchen",
    "shopping_items": "the shopping list",
    "ratings": "ratings",
    "recipes": "saved recipes",
    "cooked_log": "the cooking record",
    "waste_log": "the waste record",
}
_FROM_TEXT = {
    date: date.fromisoformat,
    datetime: datetime.fromisoformat,
    Decimal: Decimal,
    UUID: UUID,
}


class UndoError(Exception):
    """The action cannot be undone. The message is for the person."""


@dataclass(frozen=True)
class Undone:
    batch_id: UUID
    lines: list[str]


def undo(connection: Connection, family_id: int, batch_id: UUID | None = None) -> Undone:
    """Undo one action, or the latest one not yet undone. All of it is undone, or none of it."""
    # Take turns with this family's writes.
    connection.execute(select(Family.id).where(Family.id == family_id).with_for_update())
    mine = (ChangeHistory.family_id == family_id, ChangeHistory.undone_at.is_(None))
    if batch_id is None:
        batch_id = connection.scalar(
            select(ChangeHistory.batch_id).where(*mine).order_by(ChangeHistory.id.desc()).limit(1)
        )
    rows = connection.execute(
        select(ChangeHistory.__table__)
        .where(*mine, ChangeHistory.batch_id == batch_id)
        .order_by(ChangeHistory.id.desc())
    ).all()
    if not rows:
        raise UndoError("There is nothing to undo.")
    try:
        with connection.begin_nested():
            for row in rows:
                _put_back(connection, family_id, row)
            connection.execute(
                update(ChangeHistory)
                .where(ChangeHistory.id.in_([row.id for row in rows]))
                .values(undone_at=func.now())
            )
    except IntegrityError:
        raise UndoError("This cannot be undone, because something it needs is gone.") from None
    return Undone(batch_id, [_describe(row) for row in reversed(rows)])


def _put_back(connection: Connection, family_id: int, change: Any) -> None:
    table = _TABLES[change.table_name]
    here = (table.c.id == change.row_id, table.c.family_id == family_id)
    now = connection.execute(select(table).where(*here)).one_or_none()
    # Undoing an old change must not wipe out a newer one.
    if (as_json(now) if now else None) != change.after:
        raise UndoError(f"This cannot be undone, because {_label(change)} has changed since then.")

    if change.action == "insert":
        if table is Recipe.__table__:
            _refuse_if_used(connection, change.row_id)
        connection.execute(delete(table).where(*here))
    elif change.action == "update":
        connection.execute(update(table).where(*here).values(_values(table, change.before)))
    else:
        connection.execute(insert(table).values(_values(table, change.before)))


def _refuse_if_used(connection: Connection, recipe_id: int) -> None:
    """Deleting a recipe would silently delete its ratings and history too."""
    for model in (Rating, CookedLog, MealPlan, ShoppingItem):
        if connection.scalar(select(func.count()).where(model.recipe_id == recipe_id)):
            raise UndoError("This recipe cannot be removed, because it has been used since then.")


def _values(table: Any, saved: dict[str, Any]) -> dict[str, Any]:
    values = {}
    for name, value in saved.items():
        read = _FROM_TEXT.get(_python_type(table.c[name]))
        values[name] = read(value) if read and value is not None else value
    return values


def _python_type(column: Any) -> type | None:
    try:
        return column.type.python_type
    except NotImplementedError:
        return None


def _label(change: Any) -> str:
    row = change.after or change.before
    return row.get("label") or row.get("title") or f"an entry in {_NAMES[change.table_name]}"


def _describe(change: Any) -> str:
    done = {"insert": "Removed", "update": "Put back", "delete": "Put back"}[change.action]
    place = _NAMES[change.table_name]
    named = change.after or change.before
    if not (named.get("label") or named.get("title")):
        return f"{done} an entry in {place}"
    where = "from" if change.action == "insert" else "in"
    return f"{done} {_label(change)} {where} {place}"
