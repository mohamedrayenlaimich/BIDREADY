from collections.abc import Generator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import AuthenticatedUser, get_current_user
from app.database.base import Base
from app.dependencies import get_db_session
import app.models as _registered_models
from app.main import app


@pytest.fixture
def db_session_factory() -> Generator[sessionmaker[Session], None, None]:
    if not _registered_models.__all__:
        raise RuntimeError("The SQLAlchemy model package is empty.")
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record) -> None:
        del connection_record
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def test_client(
    db_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    identity = AuthenticatedUser(
        id=uuid4(),
        email="owner@example.test",
        full_name="Workspace Owner",
    )
    app.dependency_overrides[get_current_user] = lambda: identity

    def override_db_session() -> Generator[Session, None, None]:
        with db_session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db_session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
