from alembic import context
from sqlalchemy import create_engine

from backend.db.models import Base
from backend.db.session import database_url


def run() -> None:
    # The tests pass their own URL, so that they never touch the real database.
    url = context.config.get_main_option("sqlalchemy.url") or database_url()
    with create_engine(url).connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


run()
