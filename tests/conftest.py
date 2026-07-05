import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app
from app.core.dependencies import get_current_user, get_db
from app.db.redis import get_redis

# Mock classes
class MockUser:
    def __init__(self, role="admin"):
        self.id = "test_user_123"
        self.role = role
        self.email = "test@example.com"

async def mock_get_current_user():
    return MockUser(role="admin")

async def mock_get_db():
    yield None  # Mock DB session

async def mock_get_redis():
    return None

@pytest.fixture(autouse=True)
def mock_redis_dependency():
    class MockRedis:
        async def hgetall(self, key):
            return {"lat": "5.0", "lon": "4.0", "heading": "0", "speed": "15"}
            
    with patch("app.api.v1.endpoints.vessels.get_redis", return_value=MockRedis()) as p1, \
         patch("app.db.redis.get_redis", return_value=MockRedis()) as p2:
        yield

# Apply overrides
app.dependency_overrides[get_current_user] = mock_get_current_user
app.dependency_overrides[get_db] = mock_get_db
app.dependency_overrides[get_redis] = mock_get_redis

@pytest.fixture
def client():
    """Test client for FastAPI app."""
    return TestClient(app)
