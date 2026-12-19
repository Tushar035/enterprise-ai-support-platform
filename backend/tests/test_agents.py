from sqlalchemy import select

from app.main import app
from app.core.dependencies import get_current_user
from app.models import Ticket, User


def authenticate_as(user):
    app.dependency_overrides[get_current_user] = lambda: user


def create_agent(db_session, tenant_id, email, name):
    agent = User(
        tenant_id=tenant_id,
        email=email,
        full_name=name,
        password_hash="test-password-hash",
        role="support_agent",
        is_active=True,
    )

    db_session.add(agent)
    db_session.commit()
    db_session.refresh(agent)

    return agent


def create_assigned_ticket(
    db_session,
    tenant_id,
    admin_id,
    agent_id,
    title,
    status,
):
    ticket = Ticket(
        tenant_id=tenant_id,
        created_by=admin_id,
        assigned_to=agent_id,
        title=title,
        description=f"Description for {title}",
        status=status,
        priority="medium",
    )

    db_session.add(ticket)
    db_session.commit()
    db_session.refresh(ticket)

    return ticket


def test_agent_workload_counts_tickets(
    client, db_session, test_data
):
    admin = test_data["admin_a"]
    tenant = test_data["tenant_a"]

    agent = create_agent(
        db_session,
        tenant.id,
        "agent1@test.com",
        "Agent One",
    )

    create_assigned_ticket(
        db_session,
        tenant.id,
        admin.id,
        agent.id,
        "Open Ticket",
        "open",
    )

    create_assigned_ticket(
        db_session,
        tenant.id,
        admin.id,
        agent.id,
        "In Progress Ticket",
        "in_progress",
    )

    create_assigned_ticket(
        db_session,
        tenant.id,
        admin.id,
        agent.id,
        "Resolved Ticket",
        "resolved",
    )

    authenticate_as(admin)

    response = client.get("/api/v1/agents/workload")

    assert response.status_code == 200

    data = response.json()

    assert agent.id is not None
    assert data["total_agents"] == len(data["items"])

    agent_workload = next(
        (
            item
            for item in data["items"]
            if item["agent_id"] == str(agent.id)
        ),
        None,
    )

    assert agent_workload is not None
    assert agent_workload["agent_name"] == "Agent One"
    assert agent_workload["total_assigned"] == 3
    assert agent_workload["open_tickets"] == 1
    assert agent_workload["in_progress_tickets"] == 1


def test_agent_with_zero_tickets_is_included(
    client, db_session, test_data
):
    admin = test_data["admin_a"]
    tenant = test_data["tenant_a"]

    agent = create_agent(
        db_session,
        tenant.id,
        "agent2@test.com",
        "Agent Two",
    )

    authenticate_as(admin)

    response = client.get("/api/v1/agents/workload")

    assert response.status_code == 200

    data = response.json()

    agent_workload = next(
        (
            item
            for item in data["items"]
            if item["agent_id"] == str(agent.id)
        ),
        None,
    )

    assert agent_workload is not None
    assert agent_workload["total_assigned"] == 0
    assert agent_workload["open_tickets"] == 0
    assert agent_workload["in_progress_tickets"] == 0


def test_agent_workload_is_tenant_isolated(
    client, db_session, test_data
):
    tenant_b = test_data["tenant_b"]
    admin_a = test_data["admin_a"]

    agent_b = create_agent(
        db_session,
        tenant_b.id,
        "agentb@test.com",
        "Tenant B Agent",
    )

    authenticate_as(admin_a)

    response = client.get("/api/v1/agents/workload")

    assert response.status_code == 200

    data = response.json()

    # All returned agents must belong to Tenant A.
    returned_agent_ids = {
        item["agent_id"]
        for item in data["items"]
    }

    # Tenant B agent must never appear in Tenant A's response.
    assert str(agent_b.id) not in returned_agent_ids

    # The reported count must match the returned agent list.
    assert data["total_agents"] == len(data["items"])


def test_customer_cannot_view_agent_workload(
    client, test_data
):
    customer = test_data["customer_b"]

    authenticate_as(customer)

    response = client.get("/api/v1/agents/workload")

    assert response.status_code == 403


def test_auto_assignment_selects_least_loaded_agent(
    client, db_session, test_data
):
    admin = test_data["admin_a"]
    tenant = test_data["tenant_a"]

    # Deactivate all existing support agents in this tenant.
    existing_agents = db_session.scalars(
        select(User).where(
            User.tenant_id == tenant.id,
            User.role == "support_agent",
        )
    ).all()

    for existing_agent in existing_agents:
        existing_agent.is_active = False

    db_session.commit()

    # Create exactly two active agents for this test.
    agent_a = create_agent(
        db_session,
        tenant.id,
        "least1@test.com",
        "Agent A",
    )

    agent_b = create_agent(
        db_session,
        tenant.id,
        "least2@test.com",
        "Agent B",
    )

    # Agent A receives five active tickets.
    for number in range(5):
        create_assigned_ticket(
            db_session,
            tenant.id,
            admin.id,
            agent_a.id,
            f"Agent A Ticket {number}",
            "open",
        )

    # Agent B receives one active ticket.
    create_assigned_ticket(
        db_session,
        tenant.id,
        admin.id,
        agent_b.id,
        "Agent B Ticket",
        "open",
    )

    # Create an unassigned ticket.
    ticket = Ticket(
        tenant_id=tenant.id,
        created_by=admin.id,
        title="New Automatic Assignment Ticket",
        description="Needs automatic assignment",
        status="open",
        priority="medium",
    )

    db_session.add(ticket)
    db_session.commit()
    db_session.refresh(ticket)

    authenticate_as(admin)

    response = client.post(
        f"/api/v1/tickets/{ticket.id}/auto-assign"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["assigned_to"] == str(agent_b.id)
    assert data["agent_name"] == "Agent B"
    assert data["active_workload"] == 1
