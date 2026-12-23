"""Where chats are kept between questions. LangGraph makes and updates its own tables."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import Engine


@asynccontextmanager
async def open_checkpointer(engine: Engine) -> AsyncIterator[AsyncPostgresSaver]:
    url = engine.url.set(drivername="postgresql").render_as_string(hide_password=False)
    async with AsyncConnectionPool(
        url,
        min_size=1,
        max_size=5,
        open=False,
        # Replaces a connection that the database closed while nobody was asking.
        check=AsyncConnectionPool.check_connection,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    ) as pool:
        checkpointer = AsyncPostgresSaver(pool)
        await checkpointer.setup()
        yield checkpointer
