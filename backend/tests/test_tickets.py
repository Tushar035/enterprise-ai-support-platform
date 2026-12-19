from app.main import app
from app.core.dependencies import get_current_user
from app.models import Ticket, User


def authenticate_as(user):
    app.dependency_overrides[get_current_user] = lambda: user


def create_test_ticket(
    db_session,
    tenant_id,
    created_by,
    title,
    status="open",
    priority="medium",
):
    ticket = Ticket(
        tenant_id=tenant_id,
        created_by=created_by,
        title=title,
        description=f"Description for {title}",
        status=status,
        priority=priority,
    )

    db_session.add(ticket)
    db_session.commit()
    db_session.refresh(ticket)

    return ticket


def test_admin_can_see_all_tenant_tickets(
    client, db_session, test_data
):
    admin = test_data["admin_a"]
    tenant = test_data["tenant_a"]

    create_test_ticket(
        db_session, tenant.id, admin.id, "Ticket One"
    )
    create_test_ticket(
        db_session, tenant.id, admin.id, "Ticket Two"
    )

    authenticate_as(admin)

    response = client.get("/api/v1/tickets")

    assert response.status_code == 200
    assert len(response.json()["items"]) == 2
    assert response.json()["total"] == 2


def test_customer_sees_only_own_tickets(
    client, db_session, test_data
):
    customer = test_data["customer_b"]
    tenant = test_data["tenant_b"]

    create_test_ticket(
        db_session, tenant.id, customer.id, "My Ticket"
    )

    other_customer = User(
        tenant_id=tenant.id,
        email="another-customer@test.com",
        full_name="Another Customer",
        password_hash="test-password-hash",
        role="customer",
    )

    db_session.add(other_customer)
    db_session.commit()
    db_session.refresh(other_customer)

    create_test_ticket(
        db_session, tenant.id, other_customer.id, "Other Ticket"
    )

    authenticate_as(customer)

    response = client.get("/api/v1/tickets")

    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["title"] == "My Ticket"


def test_ticket_list_filters_by_status(
    client, db_session, test_data
):
    admin = test_data["admin_a"]
    tenant = test_data["tenant_a"]

    create_test_ticket(
        db_session,
        tenant.id,
        admin.id,
        "Open Ticket",
        status="open",
    )
    create_test_ticket(
        db_session,
        tenant.id,
        admin.id,
        "Resolved Ticket",
        status="resolved",
    )

    authenticate_as(admin)

    response = client.get("/api/v1/tickets?status=open")

    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["status"] == "open"


def test_ticket_list_filters_by_priority(
    client, db_session, test_data
):
    admin = test_data["admin_a"]
    tenant = test_data["tenant_a"]

    create_test_ticket(
        db_session,
        tenant.id,
        admin.id,
        "High Priority",
        priority="high",
    )
    create_test_ticket(
        db_session,
        tenant.id,
        admin.id,
        "Low Priority",
        priority="low",
    )

    authenticate_as(admin)

    response = client.get("/api/v1/tickets?priority=high")

    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["priority"] == "high"


def test_ticket_list_combines_status_and_priority_filters(
    client, db_session, test_data
):
    admin = test_data["admin_a"]
    tenant = test_data["tenant_a"]

    create_test_ticket(
        db_session,
        tenant.id,
        admin.id,
        "Matching Ticket",
        status="open",
        priority="high",
    )
    create_test_ticket(
        db_session,
        tenant.id,
        admin.id,
        "Non Matching Ticket",
        status="open",
        priority="low",
    )

    authenticate_as(admin)

    response = client.get(
        "/api/v1/tickets?status=open&priority=high"
    )

    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["title"] == "Matching Ticket"


def test_ticket_list_pagination(
    client, db_session, test_data
):
    admin = test_data["admin_a"]
    tenant = test_data["tenant_a"]

    for number in range(5):
        create_test_ticket(
            db_session,
            tenant.id,
            admin.id,
            f"Ticket {number}",
        )

    authenticate_as(admin)

    response = client.get(
        "/api/v1/tickets?page=1&page_size=2"
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data["items"]) == 2

def test_ticket_list_rejects_invalid_status(client, test_data):
    authenticate_as(test_data["admin_a"])

    response = client.get(
        "/api/v1/tickets?status=unknown"
    )

    assert response.status_code == 422


def test_ticket_list_rejects_invalid_priority(client, test_data):
    authenticate_as(test_data["admin_a"])

    response = client.get(
        "/api/v1/tickets?priority=critical"
    )

    assert response.status_code == 422
