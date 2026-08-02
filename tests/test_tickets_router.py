from datetime import date, datetime, timedelta

import pytest

from app.models.models import Ticket
from app.routers import tickets as tickets_router


class RecordingWhatsApp:
    """Stand-in for WhatsAppService that records the notifications it was asked to send."""

    instances = []

    def __init__(self, db):
        self.db = db
        self.calls = []
        RecordingWhatsApp.instances.append(self)

    def _record(self, event):
        def _call(ticket, recipients):
            self.calls.append((event, ticket.ticket_code, list(recipients)))

        return _call

    def __getattr__(self, name):
        if name.startswith("notify_"):
            return self._record(name)
        raise AttributeError(name)


@pytest.fixture()
def notifications(monkeypatch):
    RecordingWhatsApp.instances = []
    monkeypatch.setattr(tickets_router, "WhatsAppService", RecordingWhatsApp)

    class Recorded:
        @property
        def calls(self):
            return [call for inst in RecordingWhatsApp.instances for call in inst.calls]

    return Recorded()


def test_next_ticket_code_starts_at_one(db_session):
    assert tickets_router._next_ticket_code(db_session) == "PZB-0001"


def test_next_ticket_code_follows_highest_id(db_session, make_ticket):
    make_ticket()
    last = make_ticket()

    assert tickets_router._next_ticket_code(db_session) == f"PZB-{last.id + 1:04d}"


def test_active_number_helpers_split_by_role_and_skip_inactive(db_session, make_user):
    make_user(role="VENDOR_ADMIN", phone_number="+911")
    make_user(role="VENDOR_DEVELOPER", phone_number="+912")
    make_user(role="VENDOR_DEVELOPER", phone_number="+913", is_active=False)
    make_user(role="CBS_ADMIN", phone_number="+914")
    make_user(role="CBS_USER", phone_number="+915")
    make_user(role="CBS_USER", phone_number="+916", is_active=False)

    assert tickets_router._active_vendor_numbers(db_session) == ["+911", "+912"]
    assert tickets_router._active_cbs_numbers(db_session) == ["+914", "+915"]


def test_list_tickets_all_sorted_newest_first(client, make_ticket):
    older = make_ticket(added_at=datetime.utcnow() - timedelta(days=5))
    newer = make_ticket(added_at=datetime.utcnow())

    resp = client.get("/api/tickets", params={"view": "all"})

    assert resp.status_code == 200
    assert [t["id"] for t in resp.json()] == [newer.id, older.id]


def test_list_tickets_defaults_to_all(client, make_ticket):
    make_ticket(added_at=datetime.utcnow() - timedelta(days=30))

    assert len(client.get("/api/tickets").json()) == 1


@pytest.mark.parametrize(
    "view,age,expected",
    [
        ("recent", timedelta(hours=2), True),
        ("recent", timedelta(hours=30), False),
        ("prev2", timedelta(hours=30), True),
        ("prev2", timedelta(days=3), False),
    ],
)
def test_list_tickets_time_windows(client, make_ticket, view, age, expected):
    make_ticket(added_at=datetime.utcnow() - age)

    assert bool(client.get("/api/tickets", params={"view": view}).json()) is expected


@pytest.mark.parametrize(
    "view,status",
    [("solved", "Solved"), ("unsolved", "Unsolved"), ("progress", "In Progress")],
)
def test_list_tickets_status_views(client, make_ticket, view, status):
    make_ticket(status="Solved")
    make_ticket(status="Unsolved")
    make_ticket(status="In Progress")
    make_ticket(status="On Hold")

    body = client.get("/api/tickets", params={"view": view}).json()

    assert [t["status"] for t in body] == [status]


def test_list_tickets_rejects_unknown_view(client):
    resp = client.get("/api/tickets", params={"view": "nonsense"})

    assert resp.status_code == 400
    assert "nonsense" in resp.json()["detail"]


def test_create_ticket_persists_and_notifies_vendors(client, db_session, make_user, notifications):
    author = make_user(role="CBS_ADMIN", full_name="Rahul Deshmukh")
    make_user(role="VENDOR_ADMIN", phone_number="+911")
    make_user(role="VENDOR_DEVELOPER", phone_number="+912", is_active=False)
    make_user(role="CBS_USER", phone_number="+913")

    resp = client.post(
        "/api/tickets",
        params={"added_by_user_id": author.id},
        json={
            "title": "NEFT screen freezes",
            "description": "Freezes on submit",
            "category": "Bug",
            "priority": "High",
        },
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["ticket_code"] == "PZB-0001"
    assert body["status"] == "Unsolved"
    assert body["priority"] == "High"
    assert body["added_by_name"] == "Rahul Deshmukh"

    stored = db_session.query(Ticket).one()
    assert stored.title == "NEFT screen freezes"
    assert stored.added_by_user_id == author.id

    assert notifications.calls == [("notify_ticket_created", "PZB-0001", ["+911"])]


def test_create_ticket_defaults_priority_to_medium(client, make_user, notifications):
    author = make_user(role="CBS_USER")

    resp = client.post(
        "/api/tickets",
        params={"added_by_user_id": author.id},
        json={"title": "Add report export", "category": "New Requirement"},
    )

    body = resp.json()
    assert body["priority"] == "Medium"
    assert body["description"] is None


def test_create_ticket_requires_added_by_user_id(client):
    resp = client.post("/api/tickets", json={"title": "x", "category": "Bug"})

    assert resp.status_code == 422


def test_create_ticket_requires_title_and_category(client, make_user):
    author = make_user()

    resp = client.post("/api/tickets", params={"added_by_user_id": author.id}, json={"title": "x"})

    assert resp.status_code == 422


def test_get_ticket(client, make_ticket):
    ticket = make_ticket(title="Passbook printing")

    body = client.get(f"/api/tickets/{ticket.id}").json()

    assert body["id"] == ticket.id
    assert body["title"] == "Passbook printing"


def test_get_ticket_404(client):
    resp = client.get("/api/tickets/4242")

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Ticket not found"


def test_update_ticket_404(client, notifications):
    resp = client.patch("/api/tickets/4242", params={"updated_by_user_id": 1}, json={"status": "Solved"})

    assert resp.status_code == 404
    assert notifications.calls == []


def test_update_ticket_status_sets_resolved_at_and_notifies_both_sides(
    client, db_session, make_ticket, make_user, notifications
):
    author = make_user(role="CBS_ADMIN", phone_number="+911")
    make_user(role="VENDOR_ADMIN", phone_number="+912")
    ticket = make_ticket(added_by=author, status="Unsolved")

    resp = client.patch(
        f"/api/tickets/{ticket.id}",
        params={"updated_by_user_id": 1},
        json={"status": "Solved"},
    )

    assert resp.status_code == 200
    assert resp.json()["status"] == "Solved"
    assert resp.json()["resolved_at"] is not None

    db_session.refresh(ticket)
    assert ticket.resolved_at is not None
    assert notifications.calls == [
        ("notify_status_changed", ticket.ticket_code, ["+911", "+912"])
    ]


def test_update_ticket_same_status_does_not_notify(client, make_ticket, notifications):
    ticket = make_ticket(status="Unsolved")

    client.patch(
        f"/api/tickets/{ticket.id}",
        params={"updated_by_user_id": 1},
        json={"status": "Unsolved"},
    )

    assert notifications.calls == []


def test_update_ticket_non_solved_status_leaves_resolved_at_empty(client, make_ticket, notifications):
    ticket = make_ticket(status="Unsolved")

    body = client.patch(
        f"/api/tickets/{ticket.id}",
        params={"updated_by_user_id": 1},
        json={"status": "In Progress"},
    ).json()

    assert body["status"] == "In Progress"
    assert body["resolved_at"] is None


def test_update_ticket_assigns_developer_and_computes_delivery_date(
    client, db_session, make_ticket, make_user, notifications
):
    author = make_user(role="CBS_ADMIN", phone_number="+911")
    developer = make_user(role="VENDOR_DEVELOPER", full_name="Priya Sharma", phone_number="+912")
    ticket = make_ticket(added_by=author)

    body = client.patch(
        f"/api/tickets/{ticket.id}",
        params={"updated_by_user_id": 1},
        json={"assigned_developer_id": developer.id, "estimated_days": 4, "remarks": "picked up"},
    ).json()

    assert body["assigned_developer_id"] == developer.id
    assert body["assigned_developer_name"] == "Priya Sharma"
    assert body["assigned_developer_phone"] == "+912"
    assert body["estimated_days"] == 4
    assert body["expected_delivery_date"] == str(date.today() + timedelta(days=4))
    assert body["remarks"] == "picked up"

    assert notifications.calls == [
        ("notify_developer_assigned", ticket.ticket_code, ["+911"])
    ]


def test_update_ticket_same_developer_does_not_notify(client, make_ticket, make_user, notifications):
    developer = make_user(role="VENDOR_DEVELOPER")
    ticket = make_ticket(assigned_developer_id=developer.id)

    client.patch(
        f"/api/tickets/{ticket.id}",
        params={"updated_by_user_id": 1},
        json={"assigned_developer_id": developer.id},
    )

    assert notifications.calls == []


def test_update_ticket_status_and_developer_notify_both_events(
    client, make_ticket, make_user, notifications
):
    developer = make_user(role="VENDOR_DEVELOPER", phone_number="+912")
    ticket = make_ticket(status="Unsolved")

    client.patch(
        f"/api/tickets/{ticket.id}",
        params={"updated_by_user_id": 1},
        json={"status": "In Progress", "assigned_developer_id": developer.id},
    )

    assert [call[0] for call in notifications.calls] == [
        "notify_developer_assigned",
        "notify_status_changed",
    ]


def test_update_ticket_empty_payload_changes_nothing(client, db_session, make_ticket, notifications):
    ticket = make_ticket(status="Unsolved", remarks="original")

    body = client.patch(f"/api/tickets/{ticket.id}", params={"updated_by_user_id": 1}, json={}).json()

    assert body["status"] == "Unsolved"
    assert body["remarks"] == "original"
    assert notifications.calls == []


def test_check_overdue_alerts_vendors_for_each_overdue_ticket(
    client, make_ticket, make_user, yesterday, notifications
):
    make_user(role="VENDOR_ADMIN", phone_number="+911")
    overdue_unsolved = make_ticket(status="Unsolved", expected_delivery_date=yesterday)
    overdue_in_progress = make_ticket(status="In Progress", expected_delivery_date=yesterday)
    make_ticket(status="Solved", expected_delivery_date=yesterday)
    make_ticket(status="Unsolved", expected_delivery_date=date.today() + timedelta(days=3))
    make_ticket(status="Unsolved", expected_delivery_date=None)

    resp = client.post("/api/tickets/check-overdue")

    assert resp.status_code == 200
    assert resp.json() == {"overdue_count": 2}
    assert [call[1] for call in notifications.calls] == [
        overdue_unsolved.ticket_code,
        overdue_in_progress.ticket_code,
    ]
    assert {call[0] for call in notifications.calls} == {"notify_overdue"}


def test_check_overdue_with_nothing_overdue(client, make_ticket, notifications):
    make_ticket(status="Unsolved", expected_delivery_date=date.today())

    assert client.post("/api/tickets/check-overdue").json() == {"overdue_count": 0}
    assert notifications.calls == []
