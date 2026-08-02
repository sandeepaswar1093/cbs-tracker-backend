import importlib

import pytest

from app import database
from app.models.models import (
    CategoryEnum,
    PriorityEnum,
    RoleEnum,
    StatusEnum,
)


def test_health_check(client):
    resp = client.get("/api/health")

    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "service": "cbs-tracker-api"}


def test_cors_headers_for_allowed_origin(client):
    origin = "https://cbs-tracker-frontend.vercel.app"

    resp = client.get("/api/health", headers={"Origin": origin})

    assert resp.headers["access-control-allow-origin"] == origin


def test_cors_headers_absent_for_other_origin(client):
    resp = client.get("/api/health", headers={"Origin": "https://evil.example.com"})

    assert "access-control-allow-origin" not in resp.headers


def test_openapi_exposes_all_routes(client):
    paths = client.get("/openapi.json").json()["paths"]

    assert {
        "/api/health",
        "/api/auth/login",
        "/api/tickets",
        "/api/tickets/{ticket_id}",
        "/api/tickets/check-overdue",
        "/api/dashboard/developers",
        "/api/dashboard/summary",
    } <= set(paths)


@pytest.mark.parametrize(
    "member,value",
    [
        (RoleEnum.VENDOR_DEVELOPER, "VENDOR_DEVELOPER"),
        (CategoryEnum.NEW_REQUIREMENT, "New Requirement"),
        (PriorityEnum.CRITICAL, "Critical"),
        (StatusEnum.IN_PROGRESS, "In Progress"),
    ],
)
def test_enums_compare_and_format_as_their_value(member, value):
    assert member == value
    assert str(member) == value
    assert f"{member}" == value


def test_ticket_convenience_properties(db_session, make_user, make_ticket):
    author = make_user(role="CBS_USER", full_name="Anita Kulkarni")
    developer = make_user(role="VENDOR_DEVELOPER", full_name="Priya Sharma", phone_number="+912")
    ticket = make_ticket(added_by=author, assigned_developer_id=developer.id)
    db_session.refresh(ticket)

    assert ticket.added_by_name == "Anita Kulkarni"
    assert ticket.assigned_developer_name == "Priya Sharma"
    assert ticket.assigned_developer_phone == "+912"


def test_ticket_properties_are_none_without_assignee(db_session, make_ticket):
    ticket = make_ticket()
    db_session.refresh(ticket)

    assert ticket.assigned_developer_name is None
    assert ticket.assigned_developer_phone is None


def test_get_db_yields_session_and_closes_it(monkeypatch):
    closed = {"value": False}

    class FakeSession:
        def close(self):
            closed["value"] = True

    monkeypatch.setattr(database, "SessionLocal", lambda: FakeSession())

    generator = database.get_db()
    session = next(generator)
    assert isinstance(session, FakeSession)
    assert closed["value"] is False

    with pytest.raises(StopIteration):
        next(generator)
    assert closed["value"] is True


def test_database_url_built_from_environment(monkeypatch):
    monkeypatch.setenv("DB_USER", "tracker")
    monkeypatch.setenv("DB_PASSWORD", "pw")
    monkeypatch.setenv("DB_HOST", "db.internal")
    monkeypatch.setenv("DB_PORT", "3307")
    monkeypatch.setenv("DB_NAME", "cbs_test")
    monkeypatch.setenv("DB_USE_SSL", "true")

    reloaded = importlib.reload(database)
    try:
        assert reloaded.DATABASE_URL == "mysql+pymysql://tracker:pw@db.internal:3307/cbs_test"
        assert reloaded.engine.url.database == "cbs_test"
    finally:
        monkeypatch.undo()
        importlib.reload(database)
