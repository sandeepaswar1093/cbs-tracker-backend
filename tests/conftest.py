import os
import sys
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.models import Ticket, User  # noqa: E402
from app.routers.auth import pwd_context  # noqa: E402


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def make_user(db_session):
    counter = {"n": 0}

    def _make_user(role="CBS_ADMIN", password="secret", is_active=True, **kwargs):
        counter["n"] += 1
        n = counter["n"]
        user = User(
            full_name=kwargs.pop("full_name", f"User {n}"),
            phone_number=kwargs.pop("phone_number", f"+91982201122{n}"),
            email=kwargs.pop("email", f"user{n}@pzbank.in"),
            password_hash=pwd_context.hash(password),
            role=role,
            is_active=is_active,
            **kwargs,
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        return user

    return _make_user


@pytest.fixture()
def make_ticket(db_session, make_user):
    counter = {"n": 0}

    def _make_ticket(added_by=None, **kwargs):
        counter["n"] += 1
        n = counter["n"]
        added_by = added_by or make_user(role="CBS_USER")
        ticket = Ticket(
            ticket_code=kwargs.pop("ticket_code", f"PZB-{n:04d}"),
            title=kwargs.pop("title", f"Ticket {n}"),
            description=kwargs.pop("description", "description"),
            category=kwargs.pop("category", "Bug"),
            priority=kwargs.pop("priority", "Medium"),
            status=kwargs.pop("status", "Unsolved"),
            added_by_user_id=added_by.id,
            added_at=kwargs.pop("added_at", datetime.utcnow()),
            **kwargs,
        )
        db_session.add(ticket)
        db_session.commit()
        db_session.refresh(ticket)
        return ticket

    return _make_ticket


@pytest.fixture()
def yesterday():
    return date.today() - timedelta(days=1)
