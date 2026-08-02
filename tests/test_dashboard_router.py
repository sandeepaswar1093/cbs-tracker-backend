from datetime import date, timedelta


def test_list_vendor_developers_only_returns_active_developers(client, make_user):
    developer = make_user(role="VENDOR_DEVELOPER", full_name="Priya Sharma", phone_number="+912")
    make_user(role="VENDOR_DEVELOPER", is_active=False)
    make_user(role="VENDOR_ADMIN")
    make_user(role="CBS_USER")

    body = client.get("/api/dashboard/developers").json()

    assert body == [
        {"id": developer.id, "full_name": "Priya Sharma", "phone_number": "+912"}
    ]


def test_list_vendor_developers_empty(client):
    assert client.get("/api/dashboard/developers").json() == []


def test_summary_counts_by_status_and_overdue(client, make_ticket, yesterday):
    make_ticket(status="Unsolved")
    make_ticket(status="Unsolved", expected_delivery_date=yesterday)
    make_ticket(status="In Progress", expected_delivery_date=yesterday)
    make_ticket(status="In Progress", expected_delivery_date=date.today() + timedelta(days=2))
    make_ticket(status="Solved", expected_delivery_date=yesterday)
    make_ticket(status="On Hold")

    assert client.get("/api/dashboard/summary").json() == {
        "total": 6,
        "unsolved": 2,
        "in_progress": 2,
        "solved": 1,
        "overdue": 2,
    }


def test_summary_on_empty_database(client):
    assert client.get("/api/dashboard/summary").json() == {
        "total": 0,
        "unsolved": 0,
        "in_progress": 0,
        "solved": 0,
        "overdue": 0,
    }


def test_summary_excludes_tickets_due_today(client, make_ticket):
    make_ticket(status="Unsolved", expected_delivery_date=date.today())

    assert client.get("/api/dashboard/summary").json()["overdue"] == 0
