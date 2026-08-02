import pytest
import requests

from app.models.models import NotificationLog
from app.services import whatsapp_service as ws


@pytest.fixture()
def configured(monkeypatch):
    monkeypatch.setattr(ws, "WHATSAPP_ACCESS_TOKEN", "test-token")
    monkeypatch.setattr(ws, "WHATSAPP_PHONE_NUMBER_ID", "123456")


@pytest.fixture()
def unconfigured(monkeypatch):
    monkeypatch.setattr(ws, "WHATSAPP_ACCESS_TOKEN", None)
    monkeypatch.setattr(ws, "WHATSAPP_PHONE_NUMBER_ID", None)


class FakeResponse:
    def __init__(self, json_data=None, error=None):
        self._json = json_data or {}
        self._error = error

    def raise_for_status(self):
        if self._error:
            raise self._error

    def json(self):
        return self._json


@pytest.fixture()
def captured_post(monkeypatch):
    calls = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        return FakeResponse({"messages": [{"id": f"wamid.{len(calls)}"}]})

    monkeypatch.setattr(ws.requests, "post", fake_post)
    return calls


def test_base_url_uses_configured_phone_number_id(db_session, configured):
    service = ws.WhatsAppService(db_session)
    assert service.base_url == (
        f"https://graph.facebook.com/{ws.WHATSAPP_API_VERSION}/123456/messages"
    )
    assert service._configured() is True


def test_not_configured_when_credentials_missing(db_session, unconfigured):
    assert ws.WhatsAppService(db_session)._configured() is False


def test_send_text_message_logs_failure_when_unconfigured(db_session, make_ticket, unconfigured, monkeypatch):
    def fail(*args, **kwargs):  # pragma: no cover - must never be called
        raise AssertionError("no HTTP call expected when unconfigured")

    monkeypatch.setattr(ws.requests, "post", fail)
    ticket = make_ticket()

    log = ws.WhatsAppService(db_session).send_text_message(
        "+919822011223", "hello", ticket.id, "CREATED"
    )

    assert log.delivery_status == "FAILED"
    assert "not configured" in log.error_message
    assert db_session.query(NotificationLog).count() == 1


def test_send_text_message_success(db_session, make_ticket, configured, captured_post):
    ticket = make_ticket()

    log = ws.WhatsAppService(db_session).send_text_message(
        "+91 9822011223", "hello", ticket.id, "CREATED"
    )

    assert log.delivery_status == "SENT"
    assert log.whatsapp_message_id == "wamid.1"
    assert log.error_message is None

    call = captured_post[0]
    assert call["json"] == {
        "messaging_product": "whatsapp",
        "to": "919822011223",
        "type": "text",
        "text": {"body": "hello"},
    }
    assert call["headers"]["Authorization"] == "Bearer test-token"
    assert call["timeout"] == 10


def test_send_text_message_handles_missing_message_id(db_session, make_ticket, configured, monkeypatch):
    monkeypatch.setattr(ws.requests, "post", lambda *a, **k: FakeResponse({}))
    ticket = make_ticket()

    log = ws.WhatsAppService(db_session).send_text_message("+919822011223", "hi", ticket.id, "CREATED")

    assert log.delivery_status == "SENT"
    assert log.whatsapp_message_id is None


def test_send_text_message_logs_request_exception(db_session, make_ticket, configured, monkeypatch):
    def boom(*args, **kwargs):
        raise requests.RequestException("connection reset")

    monkeypatch.setattr(ws.requests, "post", boom)
    ticket = make_ticket()

    log = ws.WhatsAppService(db_session).send_text_message("+919822011223", "hi", ticket.id, "CREATED")

    assert log.delivery_status == "FAILED"
    assert log.error_message == "connection reset"

    stored = db_session.query(NotificationLog).one()
    assert stored.delivery_status == "FAILED"
    assert stored.event_type == "CREATED"


def test_send_text_message_logs_http_error_status(db_session, make_ticket, configured, monkeypatch):
    monkeypatch.setattr(
        ws.requests,
        "post",
        lambda *a, **k: FakeResponse(error=requests.HTTPError("400 Bad Request")),
    )
    ticket = make_ticket()

    log = ws.WhatsAppService(db_session).send_text_message("+919822011223", "hi", ticket.id, "CREATED")

    assert log.delivery_status == "FAILED"
    assert "400" in log.error_message


def test_notify_ticket_created_messages_every_recipient(db_session, make_user, make_ticket, configured, captured_post):
    author = make_user(role="CBS_ADMIN", full_name="Rahul Deshmukh")
    ticket = make_ticket(added_by=author, category="Bug", priority="High")

    ws.WhatsAppService(db_session).notify_ticket_created(ticket, ["+911", "+912"])

    assert [c["json"]["to"] for c in captured_post] == ["911", "912"]
    body = captured_post[0]["json"]["text"]["body"]
    assert "*New Bug Added*" in body
    assert ticket.ticket_code in body
    assert "Rahul Deshmukh" in body
    assert "High" in body

    logs = db_session.query(NotificationLog).all()
    assert len(logs) == 2
    assert {log.event_type for log in logs} == {"CREATED"}


def test_notify_ticket_created_without_author_relationship(db_session, make_ticket, configured, captured_post):
    ticket = make_ticket()
    db_session.expunge(ticket)
    ticket.added_by = None

    ws.WhatsAppService(db_session).notify_ticket_created(ticket, ["+911"])

    assert "Added by: -" in captured_post[0]["json"]["text"]["body"]


def test_notify_ticket_created_with_no_recipients_sends_nothing(db_session, make_ticket, configured, captured_post):
    ws.WhatsAppService(db_session).notify_ticket_created(make_ticket(), [])

    assert captured_post == []
    assert db_session.query(NotificationLog).count() == 0


def test_notify_status_changed(db_session, make_ticket, configured, captured_post):
    ticket = make_ticket(status="Solved")

    ws.WhatsAppService(db_session).notify_status_changed(ticket, ["+911"])

    body = captured_post[0]["json"]["text"]["body"]
    assert "*Status Updated*" in body
    assert "New status: Solved" in body
    assert db_session.query(NotificationLog).one().event_type == "STATUS_CHANGED"


def test_notify_developer_assigned(db_session, make_user, make_ticket, configured, captured_post):
    developer = make_user(role="VENDOR_DEVELOPER", full_name="Priya Sharma")
    ticket = make_ticket(assigned_developer_id=developer.id, estimated_days=3)
    db_session.refresh(ticket)

    ws.WhatsAppService(db_session).notify_developer_assigned(ticket, ["+911"])

    body = captured_post[0]["json"]["text"]["body"]
    assert "*Developer Assigned*" in body
    assert "Priya Sharma" in body
    assert "3 day(s)" in body
    assert db_session.query(NotificationLog).one().event_type == "DEVELOPER_ASSIGNED"


def test_notify_developer_assigned_without_developer(db_session, make_ticket, configured, captured_post):
    ws.WhatsAppService(db_session).notify_developer_assigned(make_ticket(), ["+911"])

    assert "Developer: -" in captured_post[0]["json"]["text"]["body"]


def test_notify_overdue(db_session, make_ticket, yesterday, configured, captured_post):
    ticket = make_ticket(status="In Progress", expected_delivery_date=yesterday)

    ws.WhatsAppService(db_session).notify_overdue(ticket, ["+911", "+912"])

    body = captured_post[0]["json"]["text"]["body"]
    assert "*Overdue Alert*" in body
    assert str(yesterday) in body
    assert "In Progress" in body
    assert db_session.query(NotificationLog).count() == 2
