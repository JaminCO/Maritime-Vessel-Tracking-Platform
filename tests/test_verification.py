from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch


def test_submit_verification_rejects_invalid_mmsi(client):
    response = client.post(
        "/api/v1/verification/submit",
        data={"mmsi": "123", "vessel_name": "Short MMSI"},
    )

    assert response.status_code == 422


@patch("app.api.v1.endpoints.verification.get_vessel_by_mmsi", new_callable=AsyncMock)
@patch(
    "app.api.v1.endpoints.verification.verification_service.get_pending_or_approved_by_user",
    new_callable=AsyncMock,
)
@patch(
    "app.api.v1.endpoints.verification.verification_service.auto_approve_application",
    new_callable=AsyncMock,
)
def test_submit_verification_auto_approves(
    mock_auto_approve, mock_existing_app, mock_existing_vessel, client
):
    mock_existing_vessel.return_value = None
    mock_existing_app.return_value = None
    application = SimpleNamespace(
        id="app-1",
        submitted_mmsi="123456789",
        submitted_name="Test Vessel",
        ais_name="Test Vessel",
        status="approved",
        rejection_reason=None,
        created_at=datetime(2026, 1, 1),
        reviewed_at=datetime(2026, 1, 1),
    )
    mock_auto_approve.return_value = (application, SimpleNamespace(mmsi="123456789"))

    response = client.post(
        "/api/v1/verification/submit",
        data={"mmsi": "123456789", "vessel_name": "Test Vessel"},
    )

    assert response.status_code == 201
    assert response.json()["status"] == "approved"
