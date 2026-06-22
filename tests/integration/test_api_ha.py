"""Integration tests for i3x Gateway API with HADataSource.

Entity state is seeded via hass.states.async_set() — no httpx mocking needed
for data access.  The i3x_client fixture patches i3x auth validation so tests
that include a Bearer token receive 200; tests without a Bearer token still
receive 401 (the middleware rejects before the mock is reached).
"""

from custom_components.i3x.data_sources.ha_data_source import HA_NAMESPACE_URI

BEARER = {"Authorization": "Bearer test-token"}


# ---------------------------------------------------------------------------
# T016 helpers — area / entity registry seeding
# ---------------------------------------------------------------------------


def _create_area(hass, name: str):
    """Create an area in the HA area registry and return the AreaEntry."""
    from homeassistant.helpers.area_registry import async_get as get_ar

    ar = get_ar(hass)
    return ar.async_create(name)


def _register_entity_in_area(hass, domain: str, unique_id: str, suggested_name: str, area):
    """Create an entity registry entry and assign it to an area. Returns entity_id."""
    from homeassistant.helpers.entity_registry import async_get as get_er

    er = get_er(hass)
    entry = er.async_get_or_create(
        domain, "i3x_test", unique_id, suggested_object_id=suggested_name
    )
    er.async_update_entity(entry.entity_id, area_id=area.id)
    return entry.entity_id


# ---------------------------------------------------------------------------
# Namespace & type discovery
# ---------------------------------------------------------------------------


async def test_get_namespaces_returns_ha(i3x_client):
    resp = await i3x_client.get("/api/i3x/v1/namespaces", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    uris = [ns["uri"] for ns in data["result"]]
    assert HA_NAMESPACE_URI in uris


async def test_get_objecttypes_returns_seven_types(i3x_client):
    resp = await i3x_client.get("/api/i3x/v1/objecttypes", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    assert len(data["result"]) == 7


async def test_get_objecttypes_filtered_by_namespace(i3x_client):
    resp = await i3x_client.get(
        f"/api/i3x/v1/objecttypes?namespaceUri={HA_NAMESPACE_URI}",
        headers=BEARER,
    )
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    assert len(data["result"]) == 7


# T016: area type is present
async def test_objecttypes_includes_area_type(i3x_client):
    resp = await i3x_client.get("/api/i3x/v1/objecttypes", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    type_ids = {t["elementId"] for t in data["result"]}
    assert "area" in type_ids


# ---------------------------------------------------------------------------
# Instance listing
# ---------------------------------------------------------------------------


async def test_get_objects_returns_instances(hass, i3x_client):
    await hass.states.async_set("light.kitchen", "on", {"friendly_name": "Kitchen Light"})
    resp = await i3x_client.get("/api/i3x/v1/objects", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    entity_ids = [o["elementId"] for o in data["result"]]
    assert "light.kitchen" in entity_ids


async def test_get_objects_filtered_by_type(hass, i3x_client):
    await hass.states.async_set("light.kitchen", "on", {})
    await hass.states.async_set("switch.garden", "off", {})
    resp = await i3x_client.get("/api/i3x/v1/objects?typeElementId=light", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    assert all(o["typeElementId"] == "light" for o in data["result"])


async def test_get_objects_excludes_unsupported_domains(hass, i3x_client):
    await hass.states.async_set("light.kitchen", "on", {})
    await hass.states.async_set("person.john", "home", {})
    resp = await i3x_client.get("/api/i3x/v1/objects", headers=BEARER)
    assert resp.status == 200
    entity_ids = [o["elementId"] for o in (await resp.json())["result"]]
    assert "person.john" not in entity_ids


# ---------------------------------------------------------------------------
# Instance lookup
# ---------------------------------------------------------------------------


async def test_list_objects_by_id_found(hass, i3x_client):
    await hass.states.async_set("light.kitchen", "on", {"friendly_name": "Kitchen Light"})
    resp = await i3x_client.post(
        "/api/i3x/v1/objects/list",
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
        "/api/i3x/v1/objects/list",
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
        "/api/i3x/v1/objects/value",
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
        "/api/i3x/v1/objects/value",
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
        "/api/i3x/v1/objects/value",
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
        "/api/i3x/v1/objects/value",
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
        "/api/i3x/v1/objects/value",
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
    resp = await i3x_client.get("/api/i3x/v1/info")
    assert resp.status == 200


async def test_namespaces_rejected_without_token(i3x_client):
    """No Bearer token → i3x auth middleware returns 401 before mock is reached."""
    resp = await i3x_client.get("/api/i3x/v1/namespaces")
    assert resp.status == 401
    data = await resp.json()
    assert data["success"] is False
    assert data["responseDetail"]["status"] == 401


async def test_namespaces_accepted_with_valid_token(i3x_client):
    """Valid Bearer token → auth mock returns 200 → namespaces returned."""
    resp = await i3x_client.get("/api/i3x/v1/namespaces", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True


# ---------------------------------------------------------------------------
# T016: Area integration tests
# ---------------------------------------------------------------------------


async def test_area_instances_returned_for_seeded_areas(hass, i3x_client):
    """Seeded areas with entities appear in /objects?typeElementId=area."""
    kitchen = _create_area(hass, "Kitchen")
    bedroom = _create_area(hass, "Bedroom")

    k_id = _register_entity_in_area(hass, "light", "light_k1", "kitchen_light", kitchen)
    await hass.states.async_set(k_id, "on", {"friendly_name": "Kitchen Light"})

    b_id = _register_entity_in_area(hass, "sensor", "sensor_b1", "bedroom_temp", bedroom)
    await hass.states.async_set(b_id, "22.0", {"friendly_name": "Bedroom Temp"})

    resp = await i3x_client.get("/api/i3x/v1/objects?typeElementId=area", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    assert data["success"] is True
    area_ids = {a["elementId"] for a in data["result"]}
    assert f"area.{kitchen.id}" in area_ids
    assert f"area.{bedroom.id}" in area_ids
    # All entities have areas → Unassigned must NOT appear
    assert "area.unassigned" not in area_ids


async def test_entity_parent_id_set_to_assigned_area(hass, i3x_client):
    """Entity registered in area has parentId matching that area."""
    kitchen = _create_area(hass, "Kitchen")
    k_id = _register_entity_in_area(hass, "light", "light_k2", "living_light", kitchen)
    await hass.states.async_set(k_id, "on", {"friendly_name": "Living Light"})

    resp = await i3x_client.get("/api/i3x/v1/objects?typeElementId=light", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    light = next((o for o in data["result"] if o["elementId"] == k_id), None)
    assert light is not None
    assert light["parentId"] == f"area.{kitchen.id}"


async def test_flat_query_returns_entities_only_no_area_objects(hass, i3x_client):
    """Flat /objects query (no typeId) contains only entity instances — not areas."""
    _create_area(hass, "Kitchen")
    await hass.states.async_set("light.hall", "on", {})
    await hass.states.async_set("switch.fan", "off", {})

    resp = await i3x_client.get("/api/i3x/v1/objects", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    area_objs = [o for o in data["result"] if o.get("typeElementId") == "area"]
    assert area_objs == []
    entity_ids = {o["elementId"] for o in data["result"]}
    assert "light.hall" in entity_ids
    assert "switch.fan" in entity_ids


async def test_unassigned_area_appears_when_entity_has_no_area(hass, i3x_client):
    """Unassigned area appears when at least one entity has no area assignment."""
    kitchen = _create_area(hass, "Kitchen")
    # One entity WITH area
    k_id = _register_entity_in_area(hass, "light", "light_k3", "kitchen_main", kitchen)
    await hass.states.async_set(k_id, "on", {})
    # One entity WITHOUT area (only in state machine, not entity registry)
    await hass.states.async_set("sensor.orphan", "ok", {})

    resp = await i3x_client.get("/api/i3x/v1/objects?typeElementId=area", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    area_ids = {a["elementId"] for a in data["result"]}
    assert f"area.{kitchen.id}" in area_ids
    assert "area.unassigned" in area_ids


async def test_entity_without_area_has_unassigned_parent(hass, i3x_client):
    """Entity with no area assignment gets parentId = 'area.unassigned'."""
    # Entity only in state machine, no entity registry entry
    await hass.states.async_set("switch.orphan", "off", {"friendly_name": "Orphan Switch"})

    resp = await i3x_client.get("/api/i3x/v1/objects?typeElementId=switch", headers=BEARER)
    assert resp.status == 200
    data = await resp.json()
    orphan = next((o for o in data["result"] if o["elementId"] == "switch.orphan"), None)
    assert orphan is not None
    assert orphan["parentId"] == "area.unassigned"
