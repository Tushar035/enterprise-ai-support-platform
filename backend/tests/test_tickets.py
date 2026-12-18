from app.models import Ticket


def test_tenant_cannot_access_another_tenants_ticket(
    client,
    db_session,
    test_data,
):
    tenant_b = test_data["tenant_b"]
    customer_b = test_data["customer_b"]
    admin_a = test_data["admin_a"]

    # Create a ticket belonging to Tenant B.
    ticket = Ticket(
        tenant_id=tenant_b.id,
        created_by=customer_b.id,
        title="Tenant B private ticket",
        description="This ticket belongs only to Tenant B.",
        status="open",
        priority="medium",
    )

    db_session.add(ticket)
    db_session.commit()
    db_session.refresh(ticket)

    # Authenticate as Tenant A administrator.
    def override_current_user():
        return admin_a

    from app.core.dependencies import get_current_user

    from app.main import app

    app.dependency_overrides[get_current_user] = (
        override_current_user
    )

    # Tenant A tries to retrieve Tenant B's ticket.
    response = client.get(
        f"/api/v1/tickets/{ticket.id}"
    )

    assert response.status_code == 404

    app.dependency_overrides.pop(get_current_user, None)