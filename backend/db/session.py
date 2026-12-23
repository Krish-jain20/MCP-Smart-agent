import os

from dotenv import load_dotenv
from sqlalchemy import Engine, create_engine


def database_url() -> str:
    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is not set. Copy .env.example to .env first.")
    return url


def get_engine() -> Engine:
    return create_engine(database_url())
