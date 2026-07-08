from datetime import datetime
from collections import defaultdict
from os.path import basename
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.dependencies import get_current_user, get_db
from app.db.redis import get_redis
from app.main import app


SUMMARY_ORDER = [
    "test_api.py",
    "test_auth.py",
    "test_collision_avoidance.py",
    "test_traffic.py",
    "test_verification.py",
    "test_vessel_service.py",
    "test_websocket_manager.py",
]


class MockUser:
    def __init__(self, role="admin"):
        self.id = "test_user_123"
        self.role = role
        self.email = "test@example.com"
        self.created_at = datetime(2026, 1, 1)


class MockRedis:
    def __init__(self):
        self.hashes = {
            "vessel:123456789:position": {
                "lat": "5.0",
                "lon": "4.0",
                "heading": "0",
                "speed": "15",
                "timestamp": "2026-07-05T10:00:00Z",
            },
            "vessel:123456789:static": {
                "name": "Test Vessel",
                "imo": "IMO1234",
                "ship_type": "Cargo",
                "flag": "NG",
            },
        }
        self.sets = {"active:vessels": {"123456789", "987654321"}}
        self.values = {}

    async def hgetall(self, key):
        return self.hashes.get(key, {})

    async def hget(self, key, field):
        return self.hashes.get(key, {}).get(field)

    async def smembers(self, key):
        return self.sets.get(key, set())

    async def scard(self, key):
        return len(self.sets.get(key, set()))

    async def get(self, key):
        return self.values.get(key)

    async def setex(self, key, ttl, value):
        self.values[key] = value
        return True

    async def sadd(self, key, value):
        self.sets.setdefault(key, set()).add(value)
        return 1


async def mock_get_current_user():
    return MockUser(role="admin")


async def mock_get_db():
    yield None


async def mock_get_redis():
    return MockRedis()


app.dependency_overrides[get_current_user] = mock_get_current_user
app.dependency_overrides[get_db] = mock_get_db
app.dependency_overrides[get_redis] = mock_get_redis


@pytest.fixture
def redis_mock():
    return MockRedis()


@pytest.fixture(autouse=True)
def mock_redis_dependency(redis_mock):
    with patch("app.db.redis.get_redis", return_value=redis_mock), patch(
        "app.api.v1.endpoints.vessels.get_redis", return_value=redis_mock
    ), patch("app.api.v1.endpoints.traffic.get_redis", return_value=redis_mock), patch(
        "app.api.v1.endpoints.verification.get_redis", return_value=redis_mock
    ):
        yield redis_mock


@pytest.fixture
def client():
    return TestClient(app)


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    rows = defaultdict(lambda: {"passed": 0, "failed": 0})

    for report in terminalreporter.stats.get("passed", []):
        if report.when == "call":
            rows[basename(str(report.fspath))]["passed"] += 1

    for outcome in ("failed", "error"):
        for report in terminalreporter.stats.get(outcome, []):
            if report.when == "call":
                rows[basename(str(report.fspath))]["failed"] += 1

    terminalreporter.write_sep("=", "Test Summary Table")
    terminalreporter.write_line(
        f"{'Test File':<32} {'Test Count':>10} {'Passed':>8} {'Failed':>8} {'Status':>16}"
    )
    terminalreporter.write_line("-" * 80)

    total_count = 0
    total_passed = 0
    total_failed = 0
    for file_name in SUMMARY_ORDER:
        passed = rows[file_name]["passed"]
        failed = rows[file_name]["failed"]
        count = passed + failed
        total_count += count
        total_passed += passed
        total_failed += failed
        status = "✓ PASSED" if failed == 0 and count > 0 else "✗ FAILED"
        terminalreporter.write_line(
            f"{file_name:<32} {count:>10} {passed:>8} {failed:>8} {status:>16}"
        )

    terminalreporter.write_line("-" * 80)
    total_status = "✓ ALL PASSED" if total_failed == 0 else "✗ FAILURES"
    terminalreporter.write_line(
        f"{'TOTAL':<32} {total_count:>10} {total_passed:>8} {total_failed:>8} {total_status:>16}"
    )
