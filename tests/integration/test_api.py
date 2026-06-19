"""Smoke tests for i3x Gateway API — empty HA state machine.

Uses the i3x_client fixture (HADataSource backed by an empty hass.states).
HADataSource always returns the HA namespace and six object types regardless
of entity count; objects/value queries return failure for non-existent entities.
"""


BEARER = {"Authorization": "Bearer test-token"}


async def test_info_returns_success(i3x_client):
    resp = await i3x_client.get("/api/i3x_gateway/info")
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    assert "result" in data


async def test_namespaces_returns_ha_namespace(i3x_client):
    resp = await i3x_client.get("/api/i3x_gateway/namespaces", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    assert len(data["result"]) == 1
    assert data["result"][0]["uri"] == "https://home-assistant.io"


async def test_objecttypes_returns_six_types(i3x_client):
    resp = await i3x_client.get("/api/i3x_gateway/objecttypes", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    assert len(data["result"]) == 6


async def test_objects_returns_empty_list(i3x_client):
    resp = await i3x_client.get("/api/i3x_gateway/objects", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    assert data["result"] == []


async def test_query_values_not_found(i3x_client):
    resp = await i3x_client.post(
        "/api/i3x_gateway/objects/value",
        json={"elementIds": ["nonexistent-id"]},
        headers=BEARER,
    )
    assert resp.status == 200
    data = await resp.json()
    assert "results" in data
    assert data["results"][0]["success"] is False


async def test_update_values_not_found(i3x_client):
    resp = await i3x_client.put(
        "/api/i3x_gateway/objects/value",
        json={"updates": [{"elementId": "nonexistent-id", "value": {"value": 42}}]},
        headers=BEARER,
    )
    assert resp.status == 200
    data = await resp.json()
    assert "results" in data
    assert data["results"][0]["success"] is False


async def test_create_subscription_succeeds(i3x_client):
    resp = await i3x_client.post(
        "/api/i3x_gateway/subscriptions",
        json={"clientId": "test-client"},
        headers=BEARER,
    )
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    assert "subscriptionId" in data["result"]
