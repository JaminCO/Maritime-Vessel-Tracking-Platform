"""
Tests for authentication endpoints.
Run with: pytest tests/ -v
"""
import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, patch, MagicMock

from app.main import app
from app.models.user import User


@pytest.fixture
def mock_user():
    user = MagicMock(spec=User)
    user.id = "test-user-id-123"
    user.email = "test@maritime.com"
    user.role = "fleet_operator"
    user.created_at = "2025-01-01T00:00:00"
    return user


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.mark.asyncio
async def test_register_success(client):
    with patch("app.api.v1.endpoints.auth.user_service.get_user_by_email", return_value=None), \
         patch("app.api.v1.endpoints.auth.user_service.create_user") as mock_create:
        mock_create.return_value = MagicMock(
            id="new-id", email="new@maritime.com", role="fleet_operator",
            created_at="2025-01-01T00:00:00"
        )
        response = await client.post("/api/v1/auth/register", json={
            "email": "new@maritime.com",
            "password": "securepass123",
        })
    assert response.status_code == 201
    assert response.json()["email"] == "new@maritime.com"


@pytest.mark.asyncio
async def test_register_duplicate_email(client):
    with patch("app.api.v1.endpoints.auth.user_service.get_user_by_email", return_value=MagicMock()):
        response = await client.post("/api/v1/auth/register", json={
            "email": "existing@maritime.com",
            "password": "securepass123",
        })
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_login_success(client, mock_user):
    with patch("app.api.v1.endpoints.auth.user_service.authenticate_user", return_value=mock_user):
        response = await client.post("/api/v1/auth/login", json={
            "email": "test@maritime.com",
            "password": "password123",
        })
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_invalid_credentials(client):
    with patch("app.api.v1.endpoints.auth.user_service.authenticate_user", return_value=None):
        response = await client.post("/api/v1/auth/login", json={
            "email": "test@maritime.com",
            "password": "wrongpassword",
        })
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_health_check(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
