import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# Inside docker compose the URL comes from the DATABASE_URL environment variable.
# On your laptop (venv) the default below points at the Docker database on localhost.
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://paylink_user:paylink_password@localhost:5432/paylink_db",
)

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass