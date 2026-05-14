"""
Tests for the Maritime API.
Run with: pytest tests/ -v
"""
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from unittest.mock import AsyncMock, patch, MagicMock

from app.main import app


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def mock_user():
    user = MagicMock()
    user.id = "user-123"
    user.email = "test@example.com"
    user.role = "fleet_operator"
    user.created_at = "2025-01-01T00:00:00"
    return user


@pytest.fixture
def mock_admin():
    user = MagicMock()
    user.id = "admin-456"
    user.email = "admin@example.com"
    user.role = "admin"
    user.created_at = "2025-01-01T00:00:00"
    return user


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


# ── Health ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_health_check(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# ── Auth ──────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_register_success(client):
    with patch("app.api.v1.endpoints.auth.user_service.get_user_by_email", return_value=None), \
         patch("app.api.v1.endpoints.auth.user_service.create_user") as mock_create:
        mock_create.return_value = MagicMock(
            id="new-user-id",
            email="new@example.com",
            role="fleet_operator",
            created_at="2025-01-01T00:00:00",
        )
        response = await client.post("/api/v1/auth/register", json={
            "email": "new@example.com",
            "password": "securepass123",
            "role": "fleet_operator",
        })
    assert response.status_code == 201
    assert response.json()["email"] == "new@example.com"


@pytest.mark.asyncio
async def test_register_duplicate_email(client):
    with patch("app.api.v1.endpoints.auth.user_service.get_user_by_email", return_value=MagicMock()):
        response = await client.post("/api/v1/auth/register", json={
            "email": "existing@example.com",
            "password": "securepass123",
            "role": "fleet_operator",
        })
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_login_success(client):
    mock_user = MagicMock(id="u1", role="fleet_operator")
    with patch("app.api.v1.endpoints.auth.user_service.authenticate_user", return_value=mock_user):
        response = await client.post("/api/v1/auth/login", json={
            "email": "test@example.com",
            "password": "password123",
        })
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_bad_credentials(client):
    with patch("app.api.v1.endpoints.auth.user_service.authenticate_user", return_value=None):
        response = await client.post("/api/v1/auth/login", json={
            "email": "test@example.com",
            "password": "wrongpass",
        })
    assert response.status_code == 401


# ── Verification ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_submit_verification_invalid_mmsi(client, mock_user):
    """MMSI must be exactly 9 digits."""
    from app.core.security import create_access_token
    token = create_access_token(mock_user.id, mock_user.role)

    with patch("app.core.dependencies.get_user_by_id", return_value=mock_user):
        response = await client.post(
            "/api/v1/verification/submit",
            json={"mmsi": "12345", "vessel_name": "MV Test"},
            headers={"Authorization": f"Bearer {token}"},
        )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_submit_verification_already_verified(client, mock_user):
    from app.core.security import create_access_token
    token = create_access_token(mock_user.id, mock_user.role)

    with patch("app.core.dependencies.get_user_by_id", return_value=mock_user), \
         patch("app.api.v1.endpoints.verification.get_vessel_by_mmsi", return_value=MagicMock()):
        response = await client.post(
            "/api/v1/verification/submit",
            json={"mmsi": "123456789", "vessel_name": "MV Test"},
            headers={"Authorization": f"Bearer {token}"},
        )
    assert response.status_code == 409


# ── Traffic ───────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_active_count(client, mock_user):
    from app.core.security import create_access_token
    token = create_access_token(mock_user.id, mock_user.role)

    with patch("app.core.dependencies.get_user_by_id", return_value=mock_user), \
         patch("app.api.v1.endpoints.traffic.get_redis") as mock_redis:
        redis_mock = AsyncMock()
        redis_mock.scard.return_value = 42
        mock_redis.return_value = redis_mock

        response = await client.get(
            "/api/v1/traffic/active-count",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert response.status_code == 200
    assert response.json()["count"] == 42


# ── Schema validation ─────────────────────────────────────────────────────────

def test_mmsi_validation():
    from app.schemas.schemas import VerificationSubmitRequest
    import pytest

    # Valid
    req = VerificationSubmitRequest(mmsi="123456789", vessel_name="Test")
    assert req.mmsi == "123456789"

    # Too short
    with pytest.raises(Exception):
        VerificationSubmitRequest(mmsi="12345", vessel_name="Test")

    # Non-digits
    with pytest.raises(Exception):
        VerificationSubmitRequest(mmsi="12345678A", vessel_name="Test")


def test_register_role_validation():
    from app.schemas.schemas import RegisterRequest
    import pytest

    with pytest.raises(Exception):
        RegisterRequest(email="a@b.com", password="password123", role="superuser")
