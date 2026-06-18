"""Integration tests for the i3x Gateway API with HADataSource.

hass=None → auth middleware bypass (test mode).
httpx.Client inside HADataSource is mocked to avoid real HA calls.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from custom_components.i3x_gateway.api import create_app
from custom_components.i3x_gateway.config import Config
from custom_components.i3x_gateway.data_sources.ha_data_source import (
    HA_NAMESPACE_URI,
    HADataSource,
)

# ---------------------------------------------------------------------------
# Sample HA states
# ---------------------------------------------------------------------------

LIGHT_ON = {
    "entity_id": "light.kitchen",
    "state": "on",
    "attributes": {"friendly_name": "Kitchen Light"},
    "last_changed": "2024-01-01T00:00:00.000000+00:00",
}
LIGHT_UNAVAILABLE = {
    "entity_id": "light.bedroom",
    "state": "unavailable",
    "attributes": {"friendly_name": "Bedroom Light"},
    "last_changed": "2024-01-01T12:00:00.000000+00:00",
}
SWITCH_UNKNOWN = {
    "entity_id": "switch.garden",
    "state": "unknown",
    "attributes": {},
    "last_changed": "2024-01-01T06:00:00.000000+00:00",
}
PERSON_UNSUPPORTED = {
    "entity_id": "person.john",
    "state": "home",
    "attributes": {},
    "last_changed": "2024-01-01T00:00:00.000000+00:00",
}
ALL_STATES = [LIGHT_ON, LIGHT_UNAVAILABLE, SWITCH_UNKNOWN, PERSON_UNSUPPORTED]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _ok(data):
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = data
    resp.raise_for_status = MagicMock()
    return resp


def _not_found():
    resp = MagicMock()
    resp.status_code = 404
    return resp


# ---------------------------------------------------------------------------
# Fixture: HA client with bypassed auth (hass=None) and mocked httpx
# ---------------------------------------------------------------------------


@pytest.fixture
def ha_client():
    """TestClient backed by HADataSource with mocked HA REST calls.

    hass=None → auth middleware is bypassed (no Bearer token required).
    All httpx.Client calls return canned responses based on the URL path.
    """
    with patch(
        "custom_components.i3x_gateway.data_sources.ha_data_source.httpx.Client"
    ) as MockClient:
        mock_http = MagicMock()
        MockClient.return_value = mock_http

        def side_effect(path, **kwargs):
            if path == "/api/states":
                return _ok(ALL_STATES)
            if path.startswith("/api/states/"):
                entity_id = path[len("/api/states/") :]
                state = next((s for s in ALL_STATES if s["entity_id"] == entity_id), None)
                return _ok(state) if state else _not_found()
            return _not_found()

        mock_http.get.side_effect = side_effect

        ds = HADataSource("http://localhost:8123", "test-token")
        app = create_app(Config(), ds, hass=None)
        with TestClient(app) as c:
            yield c


# ---------------------------------------------------------------------------
# Fixture: HA client with REAL auth enforcement (hass is not None)
# ---------------------------------------------------------------------------


@pytest.fixture
def ha_client_auth():
    """TestClient with auth middleware active (hass is a mock object)."""
    with patch(
        "custom_components.i3x_gateway.data_sources.ha_data_source.httpx.Client"
    ) as MockClient:
        mock_http = MagicMock()
        MockClient.return_value = mock_http
        mock_http.get.return_value = _ok([LIGHT_ON])

        ds = HADataSource("http://localhost:8123", "test-token")
        # hass=object() → truthy → auth middleware is active
        app = create_app(Config(), ds, hass=object())
        with TestClient(app, raise_server_exceptions=False) as c:
            yield c


# ---------------------------------------------------------------------------
# Namespace & type discovery — TC-1
# ---------------------------------------------------------------------------


def test_get_namespaces_returns_ha(ha_client):
    response = ha_client.get("/namespaces")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    uris = [ns["uri"] for ns in data["result"]]
    assert HA_NAMESPACE_URI in uris


def test_get_objecttypes_returns_six_types(ha_client):
    response = ha_client.get("/objecttypes")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert len(data["result"]) == 6


def test_get_objecttypes_filtered_by_namespace(ha_client):
    response = ha_client.get(f"/objecttypes?namespaceUri={HA_NAMESPACE_URI}")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert len(data["result"]) == 6


# ---------------------------------------------------------------------------
# Instance listing — TC-3 (domain filter), TC-7 (unsupported domains excluded)
# ---------------------------------------------------------------------------


def test_get_objects_returns_instances(ha_client):
    response = ha_client.get("/objects")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    entity_ids = [o["elementId"] for o in data["result"]]
    assert "light.kitchen" in entity_ids


def test_get_objects_filtered_by_type(ha_client):
    response = ha_client.get("/objects?typeElementId=light")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert all(o["typeElementId"] == "light" for o in data["result"])


def test_get_objects_excludes_unsupported_domains(ha_client):
    response = ha_client.get("/objects")
    assert response.status_code == 200
    entity_ids = [o["elementId"] for o in response.json()["result"]]
    assert "person.john" not in entity_ids


# ---------------------------------------------------------------------------
# Instance lookup — TC-6 (not found)
# ---------------------------------------------------------------------------


def test_list_objects_by_id_found(ha_client):
    response = ha_client.post("/objects/list", json={"elementIds": ["light.kitchen"]})
    assert response.status_code == 200
    data = response.json()
    result = data["results"][0]
    assert result["success"] is True
    assert result["elementId"] == "light.kitchen"


def test_list_objects_by_id_not_found(ha_client):
    response = ha_client.post("/objects/list", json={"elementIds": ["light.ghost"]})
    assert response.status_code == 200
    data = response.json()
    result = data["results"][0]
    assert result["success"] is False


# ---------------------------------------------------------------------------
# Value queries — TC-2 (Good), TC-3 (Bad), TC-4 (GoodNoData)
# ---------------------------------------------------------------------------


def test_query_value_good_quality(ha_client):
    response = ha_client.post("/objects/value", json={"elementIds": ["light.kitchen"]})
    assert response.status_code == 200
    data = response.json()
    result = data["results"][0]
    assert result["success"] is True
    vqt = result["result"]
    assert vqt["quality"] == "Good"
    assert vqt["value"] == "on"


def test_query_value_bad_quality_unavailable(ha_client):
    response = ha_client.post("/objects/value", json={"elementIds": ["light.bedroom"]})
    assert response.status_code == 200
    data = response.json()
    result = data["results"][0]
    assert result["success"] is True
    assert result["result"]["quality"] == "Bad"
    assert result["result"]["value"] is None


def test_query_value_goodnodata_unknown(ha_client):
    response = ha_client.post("/objects/value", json={"elementIds": ["switch.garden"]})
    assert response.status_code == 200
    data = response.json()
    result = data["results"][0]
    assert result["success"] is True
    assert result["result"]["quality"] == "GoodNoData"
    assert result["result"]["value"] is None


def test_query_value_not_found(ha_client):
    response = ha_client.post("/objects/value", json={"elementIds": ["light.ghost"]})
    assert response.status_code == 200
    data = response.json()
    result = data["results"][0]
    assert result["success"] is False


# ---------------------------------------------------------------------------
# Update — TC-8 (not supported)
# ---------------------------------------------------------------------------


def test_update_value_returns_not_supported(ha_client):
    response = ha_client.put(
        "/objects/value",
        json={"updates": [{"elementId": "light.kitchen", "value": {"value": "on"}}]},
    )
    assert response.status_code == 200
    data = response.json()
    result = data["results"][0]
    assert result["success"] is False


# ---------------------------------------------------------------------------
# Auth — TC-5 (reject unauthenticated requests)
# ---------------------------------------------------------------------------


def test_info_accessible_without_token(ha_client_auth):
    """GET /info is exempt from auth."""
    response = ha_client_auth.get("/info")
    assert response.status_code == 200


def test_namespaces_rejected_without_token(ha_client_auth):
    # No Bearer token → auth middleware rejects immediately (no HA call needed)
    response = ha_client_auth.get("/namespaces")
    assert response.status_code == 401
    data = response.json()
    assert data["success"] is False
    assert data["responseDetail"]["status"] == 401


def test_namespaces_accepted_with_valid_token(ha_client_auth):
    """Valid token (HA returns 200) → request passes through."""
    async_resp = MagicMock()
    async_resp.status_code = 200

    with patch("custom_components.i3x_gateway.auth.httpx.AsyncClient") as MockAsync:
        mock_async_client = AsyncMock()
        MockAsync.return_value.__aenter__ = AsyncMock(return_value=mock_async_client)
        MockAsync.return_value.__aexit__ = AsyncMock(return_value=False)
        mock_async_client.get = AsyncMock(return_value=async_resp)

        response = ha_client_auth.get(
            "/namespaces", headers={"Authorization": "Bearer valid-token"}
        )
    assert response.status_code == 200
