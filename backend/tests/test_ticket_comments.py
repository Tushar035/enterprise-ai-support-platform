
from app.main import app
from app.core.dependencies import get_current_user
from app.models import Ticket, TicketComment, TicketAuditLog


def authenticate_as(user):
    app.dependency_overrides[get_current_user] = lambda: user


def create_ticket(db_session, tenant_id, created_by, assigned_to=None):
    ticket = Ticket(
        tenant_id=tenant_id,
        created_by=created_by,
        assigned_to=assigned_to,
        title="Comment test ticket",
        description="Testing ticket comments",
        status="open",
        priority="medium",
    )

    db_session.add(ticket)
    db_session.commit()
    db_session.refresh(ticket)

    return ticket


def test_customer_can_create_comment_on_own_ticket(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a"].id,
    )

    authenticate_as(test_data["customer_a"])

    response = client.post(
        f"/api/v1/tickets/{ticket.id}/comments",
        json={"message": "I need help with this issue."},
    )

    assert response.status_code in (200, 201)
    assert response.json()["message"] == "I need help with this issue."

    comment = (
        db_session.query(TicketComment)
        .filter(TicketComment.ticket_id == ticket.id)
        .first()
    )

    assert comment is not None
    assert comment.tenant_id == test_data["tenant_a"].id
    assert comment.user_id == test_data["customer_a"].id


def test_customer_cannot_comment_on_another_customers_ticket(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a2"].id,
    )

    authenticate_as(test_data["customer_a"])

    response = client.post(
        f"/api/v1/tickets/{ticket.id}/comments",
        json={"message": "I should not be able to comment here."},
    )

    assert response.status_code == 404


def test_assigned_agent_can_comment_on_ticket(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a"].id,
        assigned_to=test_data["agent_a"].id,
    )

    authenticate_as(test_data["agent_a"])

    response = client.post(
        f"/api/v1/tickets/{ticket.id}/comments",
        json={"message": "I am investigating this issue."},
    )

    assert response.status_code in (200, 201)

    comment = (
        db_session.query(TicketComment)
        .filter(TicketComment.ticket_id == ticket.id)
        .first()
    )

    assert comment is not None
    assert comment.user_id == test_data["agent_a"].id


def test_unassigned_agent_cannot_comment_on_ticket(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a"].id,
        assigned_to=test_data["agent_a"].id,
    )

    authenticate_as(test_data["unassigned_agent_a"])

    response = client.post(
        f"/api/v1/tickets/{ticket.id}/comments",
        json={"message": "I am not assigned to this ticket."},
    )

    assert response.status_code == 404


def test_customer_can_list_comments_on_own_ticket(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a"].id,
    )

    comment = TicketComment(
        tenant_id=test_data["tenant_a"].id,
        ticket_id=ticket.id,
        user_id=test_data["customer_a"].id,
        message="Existing comment",
    )

    db_session.add(comment)
    db_session.commit()

    authenticate_as(test_data["customer_a"])

    response = client.get(
        f"/api/v1/tickets/{ticket.id}/comments"
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["message"] == "Existing comment"


def test_other_tenant_cannot_list_ticket_comments(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_b"].id,
        test_data["customer_b"].id,
    )

    authenticate_as(test_data["admin_a"])

    response = client.get(
        f"/api/v1/tickets/{ticket.id}/comments"
    )

    assert response.status_code == 404


def test_blank_comment_is_rejected(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a"].id,
    )

    authenticate_as(test_data["customer_a"])

    response = client.post(
        f"/api/v1/tickets/{ticket.id}/comments",
        json={"message": "   "},
    )

    assert response.status_code in (400, 422)


def test_comment_creation_records_audit_event(
    client, db_session, test_data
):
    ticket = create_ticket(
        db_session,
        test_data["tenant_a"].id,
        test_data["customer_a"].id,
    )

    authenticate_as(test_data["customer_a"])

    response = client.post(
        f"/api/v1/tickets/{ticket.id}/comments",
        json={"message": "Please investigate."},
    )

    assert response.status_code in (200, 201)

    audit = (
        db_session.query(TicketAuditLog)
        .filter(
            TicketAuditLog.ticket_id == ticket.id,
            TicketAuditLog.action == "comment_created",
        )
        .first()
    )

    assert audit is not None
    assert audit.actor_id == test_data["customer_a"].id
