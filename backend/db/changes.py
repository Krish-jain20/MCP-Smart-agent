"""Write to a household table and record the change, so that it can be undone."""

import json
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, delete, insert, select, update

from backend.db.models import Base, ChangeHistory


def as_json(row: Any) -> dict[str, Any]:
    """A row as JSON. Dates and decimals become text, which loses nothing."""
    return json.loads(json.dumps(dict(row._mapping), default=str))


class Changes:
    """One action by one family. Every change in it shares a batch, and is undone together."""

    def __init__(self, connection: Connection, family_id: int, batch_id: UUID):
        self.connection = connection
        self.family_id = family_id
        self.batch_id = batch_id

    def _record(self, table, row_id: int, action: str, before, after) -> None:
        self.connection.execute(
            insert(ChangeHistory).values(
                family_id=self.family_id,
                batch_id=self.batch_id,
                table_name=table.name,
                row_id=row_id,
                action=action,
                before=before,
                after=after,
            )
        )

    def _find(self, table, row_id: int):
        # The family is part of every lookup, so one family can never change another's row.
        return self.connection.execute(
            select(table)
            .where(table.c.id == row_id, table.c.family_id == self.family_id)
            .with_for_update()
        ).one()

    def insert(self, model: type[Base], **values: Any) -> int:
        table = model.__table__
        row = self.connection.execute(
            insert(table).values(family_id=self.family_id, **values).returning(*table.c)
        ).one()
        self._record(table, row.id, "insert", None, as_json(row))
        return row.id

    def update(self, model: type[Base], row_id: int, **values: Any) -> None:
        table = model.__table__
        before = as_json(self._find(table, row_id))
        row = self.connection.execute(
            update(table).where(table.c.id == row_id).values(**values).returning(*table.c)
        ).one()
        self._record(table, row_id, "update", before, as_json(row))

    def delete(self, model: type[Base], row_id: int) -> None:
        table = model.__table__
        before = as_json(self._find(table, row_id))
        self.connection.execute(delete(table).where(table.c.id == row_id))
        self._record(table, row_id, "delete", before, None)
