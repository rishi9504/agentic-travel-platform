import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def database_url():
    return os.environ.get("DATABASE_URL", "postgresql+psycopg://studio:studio@127.0.0.1:5432/studio?connect_timeout=5")


def session_factory(url=None):
    engine = create_engine(url or database_url(), pool_pre_ping=True)
    return sessionmaker(engine, expire_on_commit=False)
