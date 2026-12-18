
from app.main import app
from app.core.dependencies import get_current_user
from app.models import Ticket, TicketAuditLog


def authenticate_as(user):
    app.dependency_overrides[get_current_user] = lambda: user


def create_ticket(db_session, tenant_id, created_by):
    ticket = Ticket(
        tenant_id=tenant_id,
        created_by=created_by,
        title="Audit test ticket",
        description="Testing audit logs",
        status="open",
        priority="medium",
    )

    db_session.add(ticket)
    db_session.commit()
    db_session.refresh(ticket)

    return ticket


def create_audit_record(
    db_session, tenant_id, ticket_id, actor_id
):
    audit = TicketAuditLog(
        tenant_id=tenant_id,
        ticket_id=ticket_id,
        actor_id=actor_id,
        action="ticket_created",
        old_value=None,
        new_value="Ticket created",
    )

    db_session.add(audit)
    db_session.commit()
    db_session.refresh(audit)

    return audit


def test_tenant_admin_can_view_ticket_audit_logs(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a"].id,
    )

    create_audit_record(
        db_session,
        test_data["tenant_a"].id,
        ticket.id,
        test_data["customer_a"].id,
    )

    authenticate_as(test_data["admin_a"])

    response = client.get(
        f"/api/v1/tickets/{ticket.id}/audit-logs"
    )

    assert response.status_code == 200
    assert len(response.json()) >= 1
    assert response.json()[0]["action"] == "ticket_created"


def test_other_tenant_cannot_view_audit_logs(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_b"].id,
        test_data["customer_b"].id,
    )

    create_audit_record(
        db_session,
        test_data["tenant_b"].id,
        ticket.id,
        test_data["customer_b"].id,
    )

    authenticate_as(test_data["admin_a"])

    response = client.get(
        f"/api/v1/tickets/{ticket.id}/audit-logs"
    )

    assert response.status_code == 404


def test_customer_cannot_view_another_customers_audit_logs(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a2"].id,
    )

    create_audit_record(
        db_session,
        test_data["tenant_a"].id,
        ticket.id,
        test_data["customer_a2"].id,
    )

    authenticate_as(test_data["customer_a"])

    response = client.get(
        f"/api/v1/tickets/{ticket.id}/audit-logs"
    )

    assert response.status_code == 404


def test_assigned_agent_can_view_ticket_audit_logs(
    client, db_session, test_data
):
    ticket = Ticket(
        tenant_id=test_data["tenant_a"].id,
        created_by=test_data["customer_a"].id,
        assigned_to=test_data["agent_a"].id,
        title="Agent audit test",
        description="Testing agent audit access",
        status="open",
        priority="medium",
    )

    db_session.add(ticket)
    db_session.commit()
    db_session.refresh(ticket)

    create_audit_record(
        db_session,
        test_data["tenant_a"].id,
        ticket.id,
        test_data["customer_a"].id,
    )

    authenticate_as(test_data["agent_a"])

    response = client.get(
        f"/api/v1/tickets/{ticket.id}/audit-logs"
    )

    assert response.status_code == 200
    assert len(response.json()) >= 1


def test_unassigned_agent_cannot_view_ticket_audit_logs(
    client, db_session, test_data
):
    ticket = Ticket(
        tenant_id=test_data["tenant_a"].id,
        created_by=test_data["customer_a"].id,
        assigned_to=test_data["agent_a"].id,
        title="Unassigned agent audit test",
        description="Testing unassigned agent access",
        status="open",
        priority="medium",
    )

    db_session.add(ticket)
    db_session.commit()
    db_session.refresh(ticket)

    authenticate_as(test_data["unassigned_agent_a"])

    response = client.get(
        f"/api/v1/tickets/{ticket.id}/audit-logs"
    )

    assert response.status_code == 404
