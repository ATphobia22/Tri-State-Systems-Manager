"""Unimplemented service scaffolds must never report false readiness or empty success."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVICES = (
    ("asset-service", "services/asset-service/main.py", "/api/assets", "asset_inventory"),
    ("twin-service", "services/twin-service/main.py", "/api/twins", "twin_inventory"),
    ("telemetry-service", "services/telemetry-service/main.py", "/api/telemetry", "telemetry_stream"),
)


def load_service_app(service: str, relative_path: str):
    source = REPO_ROOT / relative_path
    spec = importlib.util.spec_from_file_location(f"tsm_{service.replace('-', '_')}", source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.app


@pytest.mark.parametrize(("service", "path", "endpoint", "capability"), SERVICES)
def test_unimplemented_service_is_not_ready(service: str, path: str, endpoint: str, capability: str):
    client = TestClient(load_service_app(service, path))
    response = client.get("/health")
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["code"] == "SERVICE_NOT_IMPLEMENTED"
    assert detail["service"] == service
    assert detail["status"] == "not_ready"
    assert detail["capability"] == "readiness"


@pytest.mark.parametrize(("service", "path", "endpoint", "capability"), SERVICES)
def test_unimplemented_service_never_returns_empty_data_as_success(
    service: str, path: str, endpoint: str, capability: str
):
    client = TestClient(load_service_app(service, path))
    response = client.get(endpoint)
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert detail["code"] == "SERVICE_NOT_IMPLEMENTED"
    assert detail["service"] == service
    assert detail["capability"] == capability
