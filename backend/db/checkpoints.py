"""Where chats are kept between questions. LangGraph makes and updates its own tables."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy import Engine


@asynccontextmanager
async def open_checkpointer(engine: Engine) -> AsyncIterator[AsyncPostgresSaver]:
    url = engine.url.set(drivername="postgresql").render_as_string(hide_password=False)
    async with AsyncPostgresSaver.from_conn_string(url) as checkpointer:
        await checkpointer.setup()
        yield checkpointer
