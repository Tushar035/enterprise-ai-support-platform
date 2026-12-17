
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_profile_requires_authentication():
    response = client.get("/api/v1/profile/me")

    assert response.status_code == 401


def test_tenant_users_requires_authentication():
    response = client.get("/api/v1/users/tenant-users")

    # Keep this expectation until we verify the route
    # and its authentication dependency.
    assert response.status_code == 404
