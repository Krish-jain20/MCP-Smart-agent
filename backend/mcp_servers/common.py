"""What the four servers share."""

import argparse
import os
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Annotated, Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field
from sqlalchemy import Connection, Engine, select

from backend.db.changes import Changes
from backend.db.models import Family, Ingredient
from backend.db.session import get_engine
from backend.rules import Catalogue
from backend.rules.scan import words_of
from backend.units import UnitError, to_grams

WRITE_TAG = "write"

# Pass to `@server.tool(**READ)` or `@server.tool(**WRITE)`.
READ: dict[str, Any] = {
    "annotations": ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)
}
WRITE: dict[str, Any] = {
    "annotations": ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False),
    "tags": {WRITE_TAG},
}

Name = Annotated[str, Field(min_length=1, max_length=120)]
Quantity = Annotated[float, Field(gt=0, le=1_000_000, allow_inf_nan=False)]
UnitName = Annotated[str, Field(description="g, kg, ml, litre, piece or dozen", max_length=20)]

_UNITS = {
    "g": ("g", 1), "gm": ("g", 1), "gram": ("g", 1), "kg": ("g", 1000), "kilo": ("g", 1000),
    "kilogram": ("g", 1000), "ml": ("ml", 1), "millilitre": ("ml", 1), "l": ("ml", 1000),
    "litre": ("ml", 1000), "liter": ("ml", 1000), "piece": ("piece", 1), "pc": ("piece", 1),
    "pcs": ("piece", 1), "dozen": ("piece", 12),
}  # fmt: skip


def _local_today() -> date:
    # A server in another country must not think it is still yesterday in the kitchen.
    return datetime.now(ZoneInfo(os.environ.get("KITCHEN_TIMEZONE") or "Asia/Kolkata")).date()


@dataclass(frozen=True)
class Kitchen:
    """One family's data. Tools never take a family as an argument, so no model can pick one."""

    begin: Callable[[], AbstractContextManager[Connection]]
    family_id: int
    today: Callable[[], date] = field(default=_local_today)
    # Changes that share a batch are undone together. If empty, each tool call is its own.
    batch: UUID | None = None

    @classmethod
    def of(cls, engine: Engine, family_id: int) -> "Kitchen":
        return cls(engine.begin, family_id)

    def changes(self, connection: Connection) -> Changes:
        """Start an action. Call it before reading anything that the action will change.

        Writes by one family take turns, so two people cannot both use the last egg.
        """
        connection.execute(
            select(Family.id).where(Family.id == self.family_id).with_for_update()
        ).one()
        return Changes(connection, self.family_id, self.batch or uuid4())

    @contextmanager
    def together(self, *, keep: bool, batch: UUID | None = None) -> Iterator["Kitchen"]:
        """The same kitchen, where several tool calls succeed or fail as one.

        With `keep=False` nothing is saved, which shows exactly what the calls would do.
        """
        with self.begin() as connection:
            outer = connection.begin_nested()

            @contextmanager
            def begin() -> Iterator[Connection]:
                with connection.begin_nested():
                    yield connection

            try:
                yield replace(self, begin=begin, batch=batch)
            except BaseException:
                outer.rollback()
                raise
            if keep:
                outer.commit()
            else:
                outer.rollback()


def make_server(name: str, instructions: str) -> FastMCP:
    # Unexpected errors are hidden from callers, so a database message never leaks out.
    return FastMCP(name, instructions=instructions, mask_error_details=True)


def finish(server: FastMCP, *, allow_writes: bool) -> FastMCP:
    """Write tools are switched off unless the caller is our own code, after an approval."""
    if not allow_writes:
        server.disable(tags={WRITE_TAG})
    return server


def standard_amount(qty: float, unit: str) -> tuple[float, str]:
    """2 kg -> 2000 g."""
    word = unit.strip().lower().rstrip(".")
    known = _UNITS.get(word) or _UNITS.get(word.removesuffix("s"))
    if known is None:
        raise ToolError(f"Unknown unit {unit!r}. Use g, kg, ml, litre, piece or dozen.")
    return qty * known[1], known[0]


def find_ingredient(connection: Connection, catalogue: Catalogue, name: str):
    """The ingredient row for a typed name, or None. Never a guess.

    "Vegan cheese" finds nothing, because "vegan" is not understood.
    """
    words = words_of(name)
    matches = catalogue.find(words)
    keys = {key for m in matches for key in m.food.keys}
    if len(keys) != 1 or catalogue.unknown_words(words, matches):
        return None
    return connection.execute(
        select(Ingredient.__table__).where(Ingredient.key == keys.pop())
    ).one()


def grams(qty: float, unit: str, ingredient: Any) -> float | None:
    """Weight, or None if the ingredient's piece weight or density is not known."""
    try:
        return to_grams(
            float(qty),
            unit,
            grams_per_piece=ingredient.grams_per_piece,
            grams_per_ml=ingredient.grams_per_ml,
        )
    except UnitError:
        return None


def find_family(engine: Engine, family_id: int | None = None) -> int:
    """This family, or the sample family if none is given."""
    wanted = Family.id == family_id if family_id else Family.is_sample
    with engine.connect() as connection:
        found = connection.scalar(select(Family.id).where(wanted).order_by(Family.id).limit(1))
    if found is None:
        raise SystemExit("No such family. Run `uv run python -m data.sample_kitchen` first.")
    return found


def run(build: Callable[..., FastMCP]) -> None:
    """Start one server by itself: over stdio, or over HTTP on this computer only."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--family", type=int, help="family id; the sample family if left out")
    parser.add_argument("--allow-writes", action="store_true", help="also offer the write tools")
    parser.add_argument("--http", type=int, metavar="PORT", help="use HTTP instead of stdio")
    options = parser.parse_args()

    engine = get_engine()
    server = build(
        Kitchen.of(engine, find_family(engine, options.family)), allow_writes=options.allow_writes
    )
    if options.http:
        server.run(transport="http", host="127.0.0.1", port=options.http, show_banner=False)
    else:
        server.run(show_banner=False)
