from datetime import datetime
from unittest.mock import AsyncMock, patch

from app.models.user import User


@patch("app.services.user_service.get_user_by_email", new_callable=AsyncMock)
@patch("app.services.user_service.create_user", new_callable=AsyncMock)
def test_register_user(mock_create_user, mock_get_user, client):
    mock_get_user.return_value = None
    mock_create_user.return_value = User(
        id="1",
        email="new@example.com",
        password_hash="hashed",
        role="fleet_operator",
        created_at=datetime(2026, 1, 1),
    )

    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new@example.com",
            "password": "SecurePassword123!",
            "role": "fleet_operator",
        },
    )

    assert response.status_code == 201
    assert response.json()["email"] == "new@example.com"


@patch("app.services.user_service.authenticate_user", new_callable=AsyncMock)
@patch("app.api.v1.endpoints.auth.create_access_token")
@patch("app.api.v1.endpoints.auth.create_refresh_token")
def test_login_user(mock_refresh, mock_access, mock_auth, client):
    mock_auth.return_value = User(
        id="1",
        email="test@example.com",
        password_hash="hashed",
        role="admin",
        created_at=datetime(2026, 1, 1),
    )
    mock_access.return_value = "access_token_123"
    mock_refresh.return_value = "refresh_token_123"

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "test@example.com", "password": "SecurePassword123!"},
    )

    assert response.status_code == 200
    assert response.json()["access_token"] == "access_token_123"
    assert response.json()["refresh_token"] == "refresh_token_123"


@patch("app.services.user_service.get_user_by_id", new_callable=AsyncMock)
@patch("app.api.v1.endpoints.auth.decode_token")
@patch("app.api.v1.endpoints.auth.create_access_token")
@patch("app.api.v1.endpoints.auth.create_refresh_token")
def test_refresh_token(mock_refresh, mock_access, mock_decode, mock_get_user, client):
    mock_decode.return_value = {"type": "refresh", "sub": "1"}
    mock_get_user.return_value = User(
        id="1",
        email="test@example.com",
        password_hash="hashed",
        role="admin",
        created_at=datetime(2026, 1, 1),
    )
    mock_access.return_value = "new_access"
    mock_refresh.return_value = "new_refresh"

    response = client.post("/api/v1/auth/refresh", json={"refresh_token": "refresh"})

    assert response.status_code == 200
    assert response.json()["access_token"] == "new_access"
    assert response.json()["refresh_token"] == "new_refresh"
