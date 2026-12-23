import os
from pathlib import Path

import httpx
import pytest
from alembic import command
from alembic.config import Config
from dotenv import load_dotenv
from langgraph.checkpoint.memory import InMemorySaver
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


# --- The web API ---


@pytest.fixture
def kitchen(connection):
    from data import sample_kitchen
    from tests.test_mcp_servers import TODAY, kitchen_for

    return kitchen_for(connection, sample_kitchen.reset(connection, TODAY))


@pytest.fixture
def ids(connection):
    from tests.test_mcp_servers import recipe_id

    return lambda *slugs: [recipe_id(connection, slug) for slug in slugs]


@pytest.fixture
def client(kitchen):
    """Calls the API inside the test's own transaction, so that everything is rolled back."""
    from backend.api.app import app
    from backend.api.shared import the_checkpointer, the_kitchen, the_models
    from tests.test_agent import model

    saver = InMemorySaver()
    app.dependency_overrides = {
        the_kitchen: lambda: kitchen,
        the_checkpointer: lambda: saver,
        the_models: lambda: (model(), None),
    }
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    yield httpx.AsyncClient(transport=transport, base_url="http://localhost")
    app.dependency_overrides = {}
