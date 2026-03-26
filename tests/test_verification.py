"""Tests for vessel verification endpoints."""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.core.security import create_access_token


def auth_headers(user_id="user-123", role="fleet_operator"):
    token = create_access_token(subject=user_id, role=role)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def mock_user():
    u = MagicMock()
    u.id = "user-123"
    u.email = "operator@maritime.com"
    u.role = "fleet_operator"
    u.created_at = "2025-01-01T00:00:00"
    return u


@pytest.fixture
def mock_application():
    a = MagicMock()
    a.id = "app-uuid-001"
    a.submitted_mmsi = "123456789"
    a.submitted_name = "MV Test Vessel"
    a.ais_name = "TEST VESSEL"
    a.status = "pending"
    a.rejection_reason = None
    a.created_at = "2025-01-01T00:00:00"
    a.reviewed_at = None
    return a


@pytest.mark.asyncio
async def test_submit_verification_success(client, mock_user, mock_application):
    with patch("app.core.dependencies.get_user_by_id", return_value=mock_user), \
         patch("app.api.v1.endpoints.verification.get_vessel_by_mmsi", return_value=None), \
         patch("app.api.v1.endpoints.verification.verification_service.has_pending_application", return_value=False), \
         patch("app.api.v1.endpoints.verification.get_redis") as mock_redis, \
         patch("app.api.v1.endpoints.verification.verification_service.create_application", return_value=mock_application):

        mock_redis.return_value = AsyncMock()
        mock_redis.return_value.hgetall = AsyncMock(return_value={})

        response = await client.post(
            "/api/v1/verification/submit",
            json={"mmsi": "123456789", "vessel_name": "MV Test Vessel"},
            headers=auth_headers(),
        )
    assert response.status_code == 201
    assert response.json()["mmsi"] == "123456789"
    assert response.json()["status"] == "pending"


@pytest.mark.asyncio
async def test_submit_verification_already_verified(client, mock_user):
    with patch("app.core.dependencies.get_user_by_id", return_value=mock_user), \
         patch("app.api.v1.endpoints.verification.get_vessel_by_mmsi", return_value=MagicMock()):
        response = await client.post(
            "/api/v1/verification/submit",
            json={"mmsi": "123456789", "vessel_name": "MV Test"},
            headers=auth_headers(),
        )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_submit_verification_invalid_mmsi(client, mock_user):
    with patch("app.core.dependencies.get_user_by_id", return_value=mock_user):
        response = await client.post(
            "/api/v1/verification/submit",
            json={"mmsi": "12345", "vessel_name": "MV Test"},  # too short
            headers=auth_headers(),
        )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_admin_list_pending(client):
    admin_user = MagicMock()
    admin_user.id = "admin-001"
    admin_user.role = "admin"
    admin_user.created_at = "2025-01-01T00:00:00"

    with patch("app.core.dependencies.get_user_by_id", return_value=admin_user), \
         patch("app.api.v1.endpoints.verification.verification_service.get_pending_applications", return_value=[]):
        response = await client.get(
            "/api/v1/admin/verification/pending",
            headers=auth_headers(user_id="admin-001", role="admin"),
        )
    assert response.status_code == 200
    assert isinstance(response.json(), list)


@pytest.mark.asyncio
async def test_admin_approve_forbidden_for_operator(client, mock_user):
    with patch("app.core.dependencies.get_user_by_id", return_value=mock_user):
        response = await client.post(
            "/api/v1/admin/verification/app-uuid-001/approve",
            headers=auth_headers(role="fleet_operator"),
        )
    assert response.status_code == 403
