"""Integration tests for i3x Gateway API with HADataSource.

Entity state is seeded via hass.states.async_set() — no httpx mocking needed
for data access.  The i3x_client fixture patches i3x auth validation so tests
that include a Bearer token receive 200; tests without a Bearer token still
receive 401 (the middleware rejects before the mock is reached).
"""


from custom_components.i3x_gateway.data_sources.ha_data_source import HA_NAMESPACE_URI

BEARER = {"Authorization": "Bearer test-token"}


# ---------------------------------------------------------------------------
# Namespace & type discovery
# ---------------------------------------------------------------------------


async def test_get_namespaces_returns_ha(i3x_client):
    resp = await i3x_client.get("/api/i3x_gateway/namespaces", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    uris = [ns["uri"] for ns in data["result"]]
    assert HA_NAMESPACE_URI in uris


async def test_get_objecttypes_returns_six_types(i3x_client):
    resp = await i3x_client.get("/api/i3x_gateway/objecttypes", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    assert len(data["result"]) == 6


async def test_get_objecttypes_filtered_by_namespace(i3x_client):
    resp = await i3x_client.get(
        f"/api/i3x_gateway/objecttypes?namespaceUri={HA_NAMESPACE_URI}",
        headers=BEARER,
    )
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    assert len(data["result"]) == 6


# ---------------------------------------------------------------------------
# Instance listing
# ---------------------------------------------------------------------------


async def test_get_objects_returns_instances(hass, i3x_client):
    await hass.states.async_set("light.kitchen", "on", {"friendly_name": "Kitchen Light"})
    resp = await i3x_client.get("/api/i3x_gateway/objects", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    entity_ids = [o["elementId"] for o in data["result"]]
    assert "light.kitchen" in entity_ids


async def test_get_objects_filtered_by_type(hass, i3x_client):
    await hass.states.async_set("light.kitchen", "on", {})
    await hass.states.async_set("switch.garden", "off", {})
    resp = await i3x_client.get("/api/i3x_gateway/objects?typeElementId=light", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    assert all(o["typeElementId"] == "light" for o in data["result"])


async def test_get_objects_excludes_unsupported_domains(hass, i3x_client):
    await hass.states.async_set("light.kitchen", "on", {})
    await hass.states.async_set("person.john", "home", {})
    resp = await i3x_client.get("/api/i3x_gateway/objects", headers=BEARER)
    assert resp.status == 200
    entity_ids = [o["elementId"] for o in (await resp.json())["result"]]
    assert "person.john" not in entity_ids


# ---------------------------------------------------------------------------
# Instance lookup
# ---------------------------------------------------------------------------


async def test_list_objects_by_id_found(hass, i3x_client):
    await hass.states.async_set("light.kitchen", "on", {"friendly_name": "Kitchen Light"})
    resp = await i3x_client.post(
        "/api/i3x_gateway/objects/list",
        json={"elementIds": ["light.kitchen"]},
        headers=BEARER,
    )
    assert resp.status == 200
    data = await resp.json()
    result = data["results"][0]
    assert result["success"] is True
    assert result["elementId"] == "light.kitchen"


async def test_list_objects_by_id_not_found(i3x_client):
    resp = await i3x_client.post(
        "/api/i3x_gateway/objects/list",
        json={"elementIds": ["light.ghost"]},
        headers=BEARER,
    )
    assert resp.status == 200
    data = await resp.json()
    result = data["results"][0]
    assert result["success"] is False


# ---------------------------------------------------------------------------
# Value queries
# ---------------------------------------------------------------------------


async def test_query_value_good_quality(hass, i3x_client):
    await hass.states.async_set("light.kitchen", "on", {"friendly_name": "Kitchen Light"})
    resp = await i3x_client.post(
        "/api/i3x_gateway/objects/value",
        json={"elementIds": ["light.kitchen"]},
        headers=BEARER,
    )
    assert resp.status == 200
    data = await resp.json()
    result = data["results"][0]
    assert result["success"] is True
    vqt = result["result"]
    assert vqt["quality"] == "Good"
    assert vqt["value"] == "on"


async def test_query_value_bad_quality_unavailable(hass, i3x_client):
    await hass.states.async_set("light.bedroom", "unavailable", {})
    resp = await i3x_client.post(
        "/api/i3x_gateway/objects/value",
        json={"elementIds": ["light.bedroom"]},
        headers=BEARER,
    )
    assert resp.status == 200
    data = await resp.json()
    result = data["results"][0]
    assert result["success"] is True
    assert result["result"]["quality"] == "Bad"
    assert result["result"]["value"] is None


async def test_query_value_goodnodata_unknown(hass, i3x_client):
    await hass.states.async_set("switch.garden", "unknown", {})
    resp = await i3x_client.post(
        "/api/i3x_gateway/objects/value",
        json={"elementIds": ["switch.garden"]},
        headers=BEARER,
    )
    assert resp.status == 200
    data = await resp.json()
    result = data["results"][0]
    assert result["success"] is True
    assert result["result"]["quality"] == "GoodNoData"
    assert result["result"]["value"] is None


async def test_query_value_not_found(i3x_client):
    resp = await i3x_client.post(
        "/api/i3x_gateway/objects/value",
        json={"elementIds": ["light.ghost"]},
        headers=BEARER,
    )
    assert resp.status == 200
    data = await resp.json()
    result = data["results"][0]
    assert result["success"] is False


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------


async def test_update_value_returns_not_supported(i3x_client):
    resp = await i3x_client.put(
        "/api/i3x_gateway/objects/value",
        json={"updates": [{"elementId": "light.kitchen", "value": {"value": "on"}}]},
        headers=BEARER,
    )
    assert resp.status == 200
    data = await resp.json()
    result = data["results"][0]
    assert result["success"] is False


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


async def test_info_accessible_without_token(i3x_client):
    """GET /info is exempt from i3x auth."""
    resp = await i3x_client.get("/api/i3x_gateway/info")
    assert resp.status == 200


async def test_namespaces_rejected_without_token(i3x_client):
    """No Bearer token → i3x auth middleware returns 401 before mock is reached."""
    resp = await i3x_client.get("/api/i3x_gateway/namespaces")
    assert resp.status == 401
    data = await resp.json()
    assert data["success"] is False
    assert data["responseDetail"]["status"] == 401


async def test_namespaces_accepted_with_valid_token(i3x_client):
    """Valid Bearer token → auth mock returns 200 → namespaces returned."""
    resp = await i3x_client.get("/api/i3x_gateway/namespaces", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
