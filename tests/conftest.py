from __future__ import annotations

import os
import uuid
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from app.accounts_wallet.models import User, Wallet

TEST_DATABASE_NAME = "paylink_test"
DEFAULT_TEST_DATABASE_URL = (
    "postgresql+psycopg://paylink_user:paylink_password@localhost:5432/paylink_db"
)


def pytest_configure(config: pytest.Config) -> None:
    os.environ["DATABASE_URL"] = "sqlite://"
    os.environ["CALLBACK_DB_PATH"] = ":memory:"


@pytest.fixture(scope="session")
def test_engine() -> Iterator[Engine]:
    import app.accounts_wallet.models  # noqa: F401
    from app.database import Base

    database_url = make_url(
        os.getenv("PAYLINK_TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL)
    )
    maintenance_engine = create_engine(
        database_url.set(database="postgres"),
        isolation_level="AUTOCOMMIT",
    )
    try:
        with maintenance_engine.connect() as connection:
            exists = connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :database"),
                {"database": TEST_DATABASE_NAME},
            )
            if not exists:
                database_name = connection.dialect.identifier_preparer.quote(
                    TEST_DATABASE_NAME
                )
                connection.exec_driver_sql(
                    f"CREATE DATABASE {database_name} TEMPLATE template0"
                )
    finally:
        maintenance_engine.dispose()

    engine = create_engine(database_url.set(database=TEST_DATABASE_NAME))
    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def session(test_engine: Engine) -> Iterator[Session]:
    from app.database import Base

    db_session = Session(test_engine, expire_on_commit=False)
    try:
        yield db_session
    finally:
        db_session.rollback()
        db_session.close()
        with test_engine.begin() as connection:
            for table in reversed(Base.metadata.sorted_tables):
                connection.execute(table.delete())


@pytest.fixture
def make_user(session: Session) -> Callable[[str], User]:
    def factory(user_type: str) -> User:
        from app.accounts_wallet.models import User

        user = User(
            name=f"Test {user_type}",
            phone=f"test-{uuid.uuid4().hex[:12]}",
            user_type=user_type,
        )
        session.add(user)
        session.commit()
        return user

    return factory


@pytest.fixture
def make_wallet(session: Session) -> Callable[[User], Wallet]:
    def factory(user: User) -> Wallet:
        from app.accounts_wallet.models import Wallet

        wallet = Wallet(user_id=user.id)
        session.add(wallet)
        session.commit()
        return wallet

    return factory
