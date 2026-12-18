
import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.db.base import Base
from app.db.session import get_db
from app.core.dependencies import get_current_user
from app.models import Tenant, User
from app.core.security import hash_password


TEST_DATABASE_URL = (
    "postgresql+psycopg://support_user:"
    "local_dev_password@localhost:5432/support_platform_test"
)

test_engine = create_engine(TEST_DATABASE_URL)

TestingSessionLocal = sessionmaker(
    bind=test_engine,
    autoflush=False,
    autocommit=False,
)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=test_engine)

    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture
def test_data(db_session):
    tenant_a = Tenant(
        name="Test Company A",
        slug="test-company-a",
        status="active",
    )

    tenant_b = Tenant(
        name="Test Company B",
        slug="test-company-b",
        status="active",
    )

    db_session.add_all([tenant_a, tenant_b])
    db_session.flush()

    admin_a = User(
        tenant_id=tenant_a.id,
        email="admin-a@test.com",
        full_name="Admin A",
        password_hash=hash_password("AdminPassword@123"),
        role="tenant_admin",
    )

    agent_a = User(
        tenant_id=tenant_a.id,
        email="agent-a@test.com",
        full_name="Agent A",
        password_hash=hash_password("AgentPassword@123"),
        role="support_agent",
    )

    unassigned_agent_a = User(
        tenant_id=tenant_a.id,
        email="unassigned-agent-a@test.com",
        full_name="Unassigned Agent A",
        password_hash=hash_password("AgentPassword@123"),
        role="support_agent",
    )

    customer_a = User(
        tenant_id=tenant_a.id,
        email="customer-a@test.com",
        full_name="Customer A",
        password_hash=hash_password("CustomerPassword@123"),
        role="customer",
    )

    customer_a2 = User(
        tenant_id=tenant_a.id,
        email="customer-a2@test.com",
        full_name="Customer A2",
        password_hash=hash_password("CustomerPassword@123"),
        role="customer",
    )

    admin_b = User(
        tenant_id=tenant_b.id,
        email="admin-b@test.com",
        full_name="Admin B",
        password_hash=hash_password("AdminPassword@123"),
        role="tenant_admin",
    )

    customer_b = User(
        tenant_id=tenant_b.id,
        email="customer-b@test.com",
        full_name="Customer B",
        password_hash=hash_password("CustomerPassword@123"),
        role="customer",
    )

    db_session.add_all([
        admin_a,
        agent_a,
        unassigned_agent_a,
        customer_a,
        customer_a2,
        admin_b,
        customer_b,
    ])

    db_session.commit()

    return {
        "tenant_a": tenant_a,
        "tenant_b": tenant_b,
        "admin_a": admin_a,
        "agent_a": agent_a,
        "unassigned_agent_a": unassigned_agent_a,
        "customer_a": customer_a,
        "customer_a2": customer_a2,
        "admin_b": admin_b,
        "customer_b": customer_b,
    }


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
