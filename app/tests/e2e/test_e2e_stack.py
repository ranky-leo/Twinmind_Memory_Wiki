import os

import httpx
import pytest


pytestmark = pytest.mark.e2e


@pytest.mark.skipif(
    os.getenv("RUN_E2E", "0") != "1",
    reason="Set RUN_E2E=1 and start docker-compose stack to run e2e tests",
)
def test_health_endpoint_live_stack():
    response = httpx.get("http://localhost:8000/health", timeout=10)
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
