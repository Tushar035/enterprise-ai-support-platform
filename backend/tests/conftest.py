import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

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

    customer_b = User(
        tenant_id=tenant_b.id,
        email="customer-b@test.com",
        full_name="Customer B",
        password_hash=hash_password("CustomerPassword@123"),
        role="customer",
    )

    db_session.add_all([admin_a, customer_b])
    db_session.commit()

    return {
        "tenant_a": tenant_a,
        "tenant_b": tenant_b,
        "admin_a": admin_a,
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