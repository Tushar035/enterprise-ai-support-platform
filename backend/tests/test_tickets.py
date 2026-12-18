
import pytest

from app.main import app
from app.core.dependencies import get_current_user
from app.models import Ticket, TicketAuditLog


def authenticate_as(user):
    app.dependency_overrides[get_current_user] = lambda: user


def create_ticket(
    db_session,
    tenant_id,
    created_by,
    title="Test ticket",
    assigned_to=None,
):
    ticket = Ticket(
        tenant_id=tenant_id,
        created_by=created_by,
        assigned_to=assigned_to,
        title=title,
        description="Test ticket description",
        status="open",
        priority="medium",
    )

    db_session.add(ticket)
    db_session.commit()
    db_session.refresh(ticket)

    return ticket


def test_tenant_cannot_access_another_tenants_ticket(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_b"].id,
        test_data["customer_b"].id,
    )

    authenticate_as(test_data["admin_a"])

    response = client.get(f"/api/v1/tickets/{ticket.id}")

    assert response.status_code == 404


def test_customer_can_access_own_ticket(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a"].id,
    )

    authenticate_as(test_data["customer_a"])

    response = client.get(f"/api/v1/tickets/{ticket.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(ticket.id)


def test_customer_cannot_access_another_customers_ticket(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a2"].id,
    )

    authenticate_as(test_data["customer_a"])

    response = client.get(f"/api/v1/tickets/{ticket.id}")

    assert response.status_code == 404


def test_assigned_agent_can_access_ticket(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a"].id,
        assigned_to=test_data["agent_a"].id,
    )

    authenticate_as(test_data["agent_a"])

    response = client.get(f"/api/v1/tickets/{ticket.id}")

    assert response.status_code == 200


def test_unassigned_agent_cannot_access_ticket(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a"].id,
        assigned_to=test_data["agent_a"].id,
    )

    authenticate_as(test_data["unassigned_agent_a"])

    response = client.get(f"/api/v1/tickets/{ticket.id}")

    assert response.status_code == 404


def test_tenant_admin_can_access_tenant_ticket(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a"].id,
    )

    authenticate_as(test_data["admin_a"])

    response = client.get(f"/api/v1/tickets/{ticket.id}")

    assert response.status_code == 200


def test_ticket_creation_records_audit_event(
    client, db_session, test_data
):
    authenticate_as(test_data["customer_a"])

    response = client.post(
        "/api/v1/tickets",
        json={
            "title": "Login problem",
            "description": "Unable to log in",
            "priority": "high",
        },
    )

    assert response.status_code in (200, 201)

    ticket_id = response.json()["id"]

    audit = (
        db_session.query(TicketAuditLog)
        .filter(
            TicketAuditLog.ticket_id == ticket_id,
            TicketAuditLog.tenant_id == test_data["tenant_a"].id,
        )
        .all()
    )

    assert any(
        record.action == "ticket_created"
        for record in audit
    )


def test_ticket_assignment_records_audit_event(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a"].id,
    )

    authenticate_as(test_data["admin_a"])

    response = client.patch(
        f"/api/v1/tickets/{ticket.id}/assign",
        json={"assigned_to": str(test_data["agent_a"].id)},
    )

    assert response.status_code == 200

    audit = (
        db_session.query(TicketAuditLog)
        .filter(
            TicketAuditLog.ticket_id == ticket.id,
            TicketAuditLog.action == "ticket_assigned",
        )
        .first()
    )

    assert audit is not None
    assert audit.actor_id == test_data["admin_a"].id


def test_ticket_status_and_priority_changes_are_audited(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a"].id,
        assigned_to=test_data["agent_a"].id,
    )

    authenticate_as(test_data["agent_a"])

    response = client.patch(
        f"/api/v1/tickets/{ticket.id}",
        json={
            "status": "in_progress",
            "priority": "high",
        },
    )

    assert response.status_code == 200

    audit_records = (
        db_session.query(TicketAuditLog)
        .filter(
            TicketAuditLog.ticket_id == ticket.id,
        )
        .all()
    )

    actions = {record.action for record in audit_records}

    assert "ticket_status_updated" in actions
    assert "ticket_priority_updated" in actions
