
from datetime import datetime, timezone

from app.main import app
from app.core.dependencies import get_current_user
from app.models import (
    Conversation,
    ConversationMessage,
    User,
)


def authenticate_as(user):
    app.dependency_overrides[get_current_user] = lambda: user


def create_test_agent(db_session, tenant_id):
    agent = User(
        tenant_id=tenant_id,
        email="conversation-agent@test.com",
        full_name="Conversation Agent",
        password_hash="test-password-hash",
        role="support_agent",
        is_active=True,
    )

    db_session.add(agent)
    db_session.commit()
    db_session.refresh(agent)

    return agent


def create_test_conversation(
    db_session,
    customer,
    assigned_agent=None,
    status="open",
):
    conversation = Conversation(
        tenant_id=customer.tenant_id,
        customer_id=customer.id,
        assigned_agent_id=(
            assigned_agent.id if assigned_agent else None
        ),
        subject="Test Conversation",
        status=status,
        channel="web",
    )

    db_session.add(conversation)
    db_session.commit()
    db_session.refresh(conversation)

    return conversation


def test_customer_can_send_message(
    client, db_session, test_data
):
    customer = test_data["customer_a"]

    conversation = create_test_conversation(
        db_session,
        customer,
    )

    authenticate_as(customer)

    response = client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json={
            "content": "Hello, I need support."
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["conversation_id"] == str(conversation.id)
    assert data["sender_id"] == str(customer.id)
    assert data["sender_type"] == "customer"
    assert data["content"] == "Hello, I need support."


def test_customer_can_retrieve_own_messages(
    client, db_session, test_data
):
    customer = test_data["customer_a"]

    conversation = create_test_conversation(
        db_session,
        customer,
    )

    authenticate_as(customer)

    client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json={"content": "First message"},
    )

    client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json={"content": "Second message"},
    )

    response = client.get(
        f"/api/v1/conversations/{conversation.id}/messages"
    )

    assert response.status_code == 200

    messages = response.json()

    assert len(messages) == 2
    assert messages[0]["content"] == "First message"
    assert messages[1]["content"] == "Second message"


def test_assigned_agent_can_reply(
    client, db_session, test_data
):
    customer = test_data["customer_a"]
    agent = create_test_agent(
        db_session,
        customer.tenant_id,
    )

    conversation = create_test_conversation(
        db_session,
        customer,
        assigned_agent=agent,
    )

    authenticate_as(agent)

    response = client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json={
            "content": "I will help you with your request."
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["sender_id"] == str(agent.id)
    assert data["sender_type"] == "agent"
    assert data["content"] == (
        "I will help you with your request."
    )


def test_customer_cannot_access_another_customer_conversation(
    client, db_session, test_data
):
    customer_a = test_data["customer_a"]
    customer_b = test_data["customer_b"]

    conversation = create_test_conversation(
        db_session,
        customer_a,
    )

    authenticate_as(customer_b)

    response = client.get(
        f"/api/v1/conversations/{conversation.id}/messages"
    )

    assert response.status_code == 404


def test_agent_cannot_access_unassigned_conversation(
    client, db_session, test_data
):
    customer = test_data["customer_a"]

    agent = create_test_agent(
        db_session,
        customer.tenant_id,
    )

    conversation = create_test_conversation(
        db_session,
        customer,
    )

    authenticate_as(agent)

    response = client.get(
        f"/api/v1/conversations/{conversation.id}/messages"
    )

    assert response.status_code == 404


def test_tenant_admin_can_read_but_cannot_send_messages(
    client, db_session, test_data
):
    customer = test_data["customer_a"]
    admin = test_data["admin_a"]

    conversation = create_test_conversation(
        db_session,
        customer,
    )

    authenticate_as(customer)

    client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json={"content": "Customer message"},
    )

    authenticate_as(admin)

    read_response = client.get(
        f"/api/v1/conversations/{conversation.id}/messages"
    )

    assert read_response.status_code == 200
    assert len(read_response.json()) == 1

    send_response = client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json={"content": "Admin message"},
    )

    assert send_response.status_code == 403


def test_closed_conversation_rejects_new_messages(
    client, db_session, test_data
):
    customer = test_data["customer_a"]

    conversation = create_test_conversation(
        db_session,
        customer,
        status="closed",
    )

    authenticate_as(customer)

    response = client.post(
        f"/api/v1/conversations/{conversation.id}/messages",
        json={"content": "Can I still send this?"},
    )

    assert response.status_code == 409


def test_messages_are_returned_in_chronological_order(
    client, db_session, test_data
):
    customer = test_data["customer_a"]

    conversation = create_test_conversation(
        db_session,
        customer,
    )

    first_message = ConversationMessage(
        tenant_id=customer.tenant_id,
        conversation_id=conversation.id,
        sender_id=customer.id,
        sender_type="customer",
        content="First message",
        created_at=datetime(
            2026, 1, 1, 10, 0, tzinfo=timezone.utc
        ),
    )

    second_message = ConversationMessage(
        tenant_id=customer.tenant_id,
        conversation_id=conversation.id,
        sender_id=customer.id,
        sender_type="customer",
        content="Second message",
        created_at=datetime(
            2026, 1, 1, 10, 5, tzinfo=timezone.utc
        ),
    )

    db_session.add_all([second_message, first_message])
    db_session.commit()

    authenticate_as(customer)

    response = client.get(
        f"/api/v1/conversations/{conversation.id}/messages"
    )

    assert response.status_code == 200

    messages = response.json()

    assert len(messages) == 2
    assert messages[0]["content"] == "First message"
    assert messages[1]["content"] == "Second message"
