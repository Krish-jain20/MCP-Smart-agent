import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from dotenv import load_dotenv
from sqlalchemy import create_engine, make_url, text

from data.files import read_all
from data.load import load


@pytest.fixture(scope="session")
def data():
    return read_all()


@pytest.fixture(scope="session")
def engine(data):
    """A freshly migrated and loaded test database."""
    load_dotenv()
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    # This wipes the database, so the name has to say that it is for tests.
    if not (make_url(url).database or "").endswith("_test"):
        pytest.exit("TEST_DATABASE_URL must name a database that ends in _test", returncode=1)

    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    config = Config(Path(__file__).parent.parent / "alembic.ini")
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(config, "head")
    with engine.begin() as connection:
        load(connection, data)
    yield engine
    engine.dispose()


@pytest.fixture
def connection(engine):
    """Everything a test writes is rolled back."""
    with engine.connect() as connection:
        yield connection
        connection.rollback()
