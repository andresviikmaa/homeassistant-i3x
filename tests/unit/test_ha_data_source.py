"""Unit tests for HADataSource — all httpx calls are mocked."""

from unittest.mock import MagicMock, patch

import pytest

from custom_components.i3x.data_sources.ha_data_source import (
    HA_NAMESPACE_URI,
    SUPPORTED_DOMAINS,
    HADataSource,
)

# ---------------------------------------------------------------------------
# Sample HA state payloads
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
SENSOR_TEMP = {
    "entity_id": "sensor.temperature",
    "state": "23.5",
    "attributes": {"friendly_name": "Temperature", "unit_of_measurement": "°C"},
    "last_changed": "2024-01-01T01:00:00.000000+00:00",
}
PERSON_UNSUPPORTED = {
    "entity_id": "person.john",
    "state": "home",
    "attributes": {},
    "last_changed": "2024-01-01T00:00:00.000000+00:00",
}
# T010: entity with no area assignment (for Unassigned area tests)
SWITCH_ORPHAN = {
    "entity_id": "switch.orphan",
    "state": "off",
    "attributes": {"friendly_name": "Orphan Switch"},
    "last_changed": "2024-01-01T00:00:00.000000+00:00",
}
ALL_STATES = [
    LIGHT_ON,
    LIGHT_UNAVAILABLE,
    SWITCH_UNKNOWN,
    SENSOR_TEMP,
    PERSON_UNSUPPORTED,
    SWITCH_ORPHAN,
]

# T010: Area fixtures
AREA_KITCHEN = {"area_id": "kitchen_abc", "name": "Kitchen"}
AREA_BEDROOM = {"area_id": "bedroom_xyz", "name": "Bedroom"}
ALL_AREAS = [AREA_KITCHEN, AREA_BEDROOM]

# T010: Entity registry — light.kitchen/bedroom and switch.garden assigned; switch.orphan unassigned
ENTITY_REGISTRY_WITH_AREAS = [
    {"entity_id": "light.kitchen", "area_id": "kitchen_abc"},
    {"entity_id": "light.bedroom", "area_id": "bedroom_xyz"},
    {"entity_id": "switch.garden", "area_id": "kitchen_abc"},
    {"entity_id": "sensor.temperature", "area_id": "bedroom_xyz"},
    {"entity_id": "switch.orphan", "area_id": None},
]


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


def _default_router(url, **kwargs):
    """Default URL-routing side_effect for mock_http."""
    if url == "/api/areas":
        return _ok(ALL_AREAS)
    if url == "/api/config/entity_registry/list":
        return _ok(ENTITY_REGISTRY_WITH_AREAS)
    if url == "/api/config/device_registry/list":
        return _ok([])  # no devices in the default scenario
    if url == "/api/states":
        return _ok(ALL_STATES)
    if url.startswith("/api/states/"):
        entity_id = url[len("/api/states/") :]
        state = next((s for s in ALL_STATES if s["entity_id"] == entity_id), None)
        return _ok(state) if state else _not_found()
    return _not_found()


# T011: helper to build a custom router for specific test scenarios
def _make_router(areas=None, registry=None, states=None, devices=None):
    _areas = areas if areas is not None else ALL_AREAS
    _registry = registry if registry is not None else ENTITY_REGISTRY_WITH_AREAS
    _states = states if states is not None else ALL_STATES
    _devices = devices if devices is not None else []

    def route(url, **kwargs):
        if url == "/api/areas":
            return _ok(_areas)
        if url == "/api/config/entity_registry/list":
            return _ok(_registry)
        if url == "/api/config/device_registry/list":
            return _ok(_devices)
        if url == "/api/states":
            return _ok(_states)
        if url.startswith("/api/states/"):
            entity_id = url[len("/api/states/") :]
            state = next((s for s in _states if s["entity_id"] == entity_id), None)
            return _ok(state) if state else _not_found()
        return _not_found()

    return route


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_http():
    """Patch httpx.Client with URL-routing side_effect (T011)."""
    with patch("custom_components.i3x.data_sources.ha_data_source.httpx.Client") as MockClient:
        mc = MagicMock()
        mc.get.side_effect = _default_router
        MockClient.return_value = mc
        yield mc


@pytest.fixture
def ds(mock_http):
    return HADataSource("http://localhost:8123", "test-token")


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------


def test_instantiation_satisfies_abc(mock_http):
    """All 14 abstract methods implemented — ABC raises TypeError otherwise."""
    ds = HADataSource("http://localhost:8123", "tok")
    assert isinstance(ds, HADataSource)


def test_start_stores_callback(ds):
    cb = MagicMock()
    ds.start(cb)
    assert ds._update_callback is cb


def test_start_no_callback(ds):
    ds.start()
    assert ds._update_callback is None


def test_stop_closes_client(ds, mock_http):
    ds.stop()
    mock_http.close.assert_called_once()


# ---------------------------------------------------------------------------
# Namespaces
# ---------------------------------------------------------------------------


def test_get_namespaces_returns_single_ha_namespace(ds):
    result = ds.get_namespaces()
    assert len(result) == 1
    assert result[0]["uri"] == HA_NAMESPACE_URI
    assert result[0]["displayName"] == "Home Assistant"


# ---------------------------------------------------------------------------
# Object types — updated for S05 (7 types, includes "area")
# ---------------------------------------------------------------------------


def test_get_object_types_returns_seven_types(ds):
    result = ds.get_object_types()
    assert len(result) == 7
    element_ids = {t["elementId"] for t in result}
    assert element_ids == set(SUPPORTED_DOMAINS) | {"area"}


def test_get_object_types_filter_matching_namespace(ds):
    result = ds.get_object_types(namespace_uri=HA_NAMESPACE_URI)
    assert len(result) == 7


def test_get_object_types_filter_non_matching_namespace(ds):
    result = ds.get_object_types(namespace_uri="https://example.com/other")
    assert result == []


def test_get_object_types_display_name_human_readable(ds):
    types_by_id = {t["elementId"]: t for t in ds.get_object_types()}
    assert types_by_id["binary_sensor"]["displayName"] == "Binary Sensor"
    assert types_by_id["light"]["displayName"] == "Light"


def test_get_object_type_by_id_found(ds):
    result = ds.get_object_type_by_id("sensor")
    assert result is not None
    assert result["elementId"] == "sensor"
    assert result["namespaceUri"] == HA_NAMESPACE_URI


def test_get_object_type_by_id_not_found(ds):
    assert ds.get_object_type_by_id("person") is None
    assert ds.get_object_type_by_id("nonexistent") is None


# T012: Area object type discovery
def test_get_object_types_includes_area(ds):
    result = ds.get_object_types()
    area_type = next((t for t in result if t["elementId"] == "area"), None)
    assert area_type is not None
    assert area_type["displayName"] == "Area"
    assert area_type["namespaceUri"] == HA_NAMESPACE_URI


def test_get_object_type_by_id_area(ds):
    result = ds.get_object_type_by_id("area")
    assert result is not None
    assert result["elementId"] == "area"
    assert result["displayName"] == "Area"
    assert result["namespaceUri"] == HA_NAMESPACE_URI


def test_get_object_type_by_id_area_does_not_break_entity_types(ds):
    result = ds.get_object_type_by_id("light")
    assert result is not None
    assert result["elementId"] == "light"


# ---------------------------------------------------------------------------
# Relationship types
# ---------------------------------------------------------------------------


def test_get_relationship_types_returns_empty(ds):
    assert ds.get_relationship_types() == []
    assert ds.get_relationship_types(namespace_uri=HA_NAMESPACE_URI) == []


def test_get_relationship_type_by_id_returns_none(ds):
    assert ds.get_relationship_type_by_id("any") is None


# ---------------------------------------------------------------------------
# Instances — entity queries (updated for S05 routing)
# ---------------------------------------------------------------------------


def test_get_instances_all(ds, mock_http):
    result = ds.get_instances()
    entity_ids = {i["elementId"] for i in result}
    # person.john must NOT appear
    assert "person.john" not in entity_ids
    # supported domain entities must appear
    assert "light.kitchen" in entity_ids
    assert "sensor.temperature" in entity_ids


def test_get_instances_filters_by_type_id(ds, mock_http):
    result = ds.get_instances(type_id="light")
    assert all(i["typeElementId"] == "light" for i in result)
    assert len(result) == 2  # kitchen + bedroom


def test_get_instances_excludes_unsupported_domains(ds, mock_http):
    result = ds.get_instances()
    unsupported = [i for i in result if i["typeElementId"] not in SUPPORTED_DOMAINS]
    assert unsupported == []


def test_get_instances_entity_shape(ds, mock_http):
    # T012: verify entity instance shape including the new parentId field
    result = ds.get_instances(type_id="light")
    kitchen = next(i for i in result if i["elementId"] == "light.kitchen")
    assert kitchen["displayName"] == "Kitchen Light"
    assert kitchen["typeElementId"] == "light"
    assert kitchen["parentId"] == "area.kitchen_abc"  # from ENTITY_REGISTRY_WITH_AREAS
    assert kitchen["isComposition"] is False
    assert kitchen["namespaceUri"] == HA_NAMESPACE_URI


def test_get_all_instances_same_as_get_instances(ds, mock_http):
    a = ds.get_instances()
    b = ds.get_all_instances()
    assert a == b


def test_get_instance_by_id_found(ds, mock_http):
    result = ds.get_instance_by_id("light.kitchen")
    assert result is not None
    assert result["elementId"] == "light.kitchen"


def test_get_instance_by_id_not_found_404(ds, mock_http):
    result = ds.get_instance_by_id("light.ghost")
    assert result is None


def test_get_instance_by_id_unsupported_domain(ds, mock_http):
    result = ds.get_instance_by_id("person.john")
    assert result is None
    # No HTTP call made for unsupported domain
    mock_http.get.assert_not_called()


def test_get_related_instances_returns_empty(ds):
    assert ds.get_related_instances("light.kitchen") == []
    assert ds.get_related_instances("light.kitchen", "HasComponent") == []


# ---------------------------------------------------------------------------
# T013: get_instances(type_id="area")
# ---------------------------------------------------------------------------


def test_get_area_instances_returns_seeded_areas(ds, mock_http):
    result = ds.get_instances(type_id="area")
    element_ids = {r["elementId"] for r in result}
    assert "area.kitchen_abc" in element_ids
    assert "area.bedroom_xyz" in element_ids


def test_get_area_instances_includes_unassigned_when_orphan_exists(ds, mock_http):
    # Default registry has switch.orphan with area_id=None
    result = ds.get_instances(type_id="area")
    element_ids = {r["elementId"] for r in result}
    assert "area.unassigned" in element_ids


def test_get_area_instances_no_unassigned_when_all_have_areas(ds, mock_http):
    registry_all_assigned = [
        {"entity_id": "light.kitchen", "area_id": "kitchen_abc"},
        {"entity_id": "light.bedroom", "area_id": "bedroom_xyz"},
        {"entity_id": "switch.garden", "area_id": "kitchen_abc"},
        {"entity_id": "sensor.temperature", "area_id": "bedroom_xyz"},
        {"entity_id": "switch.orphan", "area_id": "kitchen_abc"},
    ]
    mock_http.get.side_effect = _make_router(registry=registry_all_assigned)
    result = ds.get_instances(type_id="area")
    element_ids = {r["elementId"] for r in result}
    assert "area.unassigned" not in element_ids
    assert len(result) == 2


def test_get_area_instances_area_shape(ds, mock_http):
    result = ds.get_instances(type_id="area")
    kitchen = next(r for r in result if r["elementId"] == "area.kitchen_abc")
    assert kitchen["displayName"] == "Kitchen"
    assert kitchen["typeElementId"] == "area"
    assert kitchen["parentId"] is None
    assert kitchen["isComposition"] is True
    assert kitchen["namespaceUri"] == HA_NAMESPACE_URI


def test_get_area_instances_unassigned_shape(ds, mock_http):
    result = ds.get_instances(type_id="area")
    unassigned = next(r for r in result if r["elementId"] == "area.unassigned")
    assert unassigned["displayName"] == "Unassigned"
    assert unassigned["typeElementId"] == "area"
    assert unassigned["parentId"] is None
    assert unassigned["isComposition"] is True


def test_get_area_instances_stale_area_id_treated_as_unassigned(ds, mock_http):
    registry_with_stale = [
        {"entity_id": "light.kitchen", "area_id": "deleted_area"},  # stale
        {"entity_id": "sensor.temperature", "area_id": "bedroom_xyz"},
    ]
    mock_http.get.side_effect = _make_router(registry=registry_with_stale)
    result = ds.get_instances(type_id="area")
    element_ids = {r["elementId"] for r in result}
    # "deleted_area" not in ALL_AREAS → stale → Unassigned area present
    assert "area.unassigned" in element_ids
    # bedroom_xyz is valid
    assert "area.bedroom_xyz" in element_ids


def test_get_area_instances_no_areas_in_ha(ds, mock_http):
    mock_http.get.side_effect = _make_router(areas=[])
    result = ds.get_instances(type_id="area")
    # No HA areas, but entities exist → only Unassigned
    assert len(result) == 1
    assert result[0]["elementId"] == "area.unassigned"


# ---------------------------------------------------------------------------
# T014: Entity parentId and flat query
# ---------------------------------------------------------------------------


def test_get_instances_entity_parent_id_set_from_registry(ds, mock_http):
    result = ds.get_instances(type_id="light")
    kitchen = next(i for i in result if i["elementId"] == "light.kitchen")
    bedroom = next(i for i in result if i["elementId"] == "light.bedroom")
    assert kitchen["parentId"] == "area.kitchen_abc"
    assert bedroom["parentId"] == "area.bedroom_xyz"


def test_get_instances_entity_orphan_gets_unassigned_parent(ds, mock_http):
    result = ds.get_instances(type_id="switch")
    orphan = next(i for i in result if i["elementId"] == "switch.orphan")
    garden = next(i for i in result if i["elementId"] == "switch.garden")
    assert orphan["parentId"] == "area.unassigned"
    assert garden["parentId"] == "area.kitchen_abc"


def test_get_instances_entity_area_via_device_fallback(ds, mock_http):
    """Entity with no direct area_id but whose device has area_id gets correct parentId."""
    registry_via_device = [
        {"entity_id": "light.kitchen", "area_id": None, "device_id": "dev_abc"},
    ]
    device_registry = [
        {"id": "dev_abc", "area_id": "kitchen_abc"},
    ]
    states_subset = [LIGHT_ON]
    mock_http.get.side_effect = _make_router(
        registry=registry_via_device, devices=device_registry, states=states_subset
    )
    result = ds.get_instances(type_id="light")
    kitchen = next((i for i in result if i["elementId"] == "light.kitchen"), None)
    assert kitchen is not None
    assert kitchen["parentId"] == "area.kitchen_abc"


def test_get_instances_flat_query_no_area_objects(ds, mock_http):
    result = ds.get_instances()
    area_objs = [i for i in result if i.get("typeElementId") == "area"]
    assert area_objs == []


def test_get_instances_flat_query_all_parent_ids_populated(ds, mock_http):
    result = ds.get_instances()
    for inst in result:
        assert inst["parentId"] is not None, f"{inst['elementId']} has parentId=None"


def test_get_all_instances_delegates_entity_only(ds, mock_http):
    a = ds.get_instances()
    b = ds.get_all_instances()
    assert a == b
    # Must not contain area objects
    assert all(i["typeElementId"] != "area" for i in b)


# ---------------------------------------------------------------------------
# T015: get_instance_by_id with area IDs
# ---------------------------------------------------------------------------


def test_get_instance_by_id_area_found(ds, mock_http):
    result = ds.get_instance_by_id("area.kitchen_abc")
    assert result is not None
    assert result["elementId"] == "area.kitchen_abc"
    assert result["displayName"] == "Kitchen"
    assert result["typeElementId"] == "area"
    assert result["parentId"] is None
    assert result["isComposition"] is True


def test_get_instance_by_id_area_not_found(ds, mock_http):
    result = ds.get_instance_by_id("area.nonexistent")
    assert result is None


def test_get_instance_by_id_unassigned_present_when_orphan_exists(ds, mock_http):
    # Default registry has switch.orphan with area_id=None
    result = ds.get_instance_by_id("area.unassigned")
    assert result is not None
    assert result["elementId"] == "area.unassigned"
    assert result["displayName"] == "Unassigned"


def test_get_instance_by_id_unassigned_absent_when_all_assigned(ds, mock_http):
    registry_all_assigned = [
        {"entity_id": "light.kitchen", "area_id": "kitchen_abc"},
        {"entity_id": "light.bedroom", "area_id": "bedroom_xyz"},
    ]
    mock_http.get.side_effect = _make_router(registry=registry_all_assigned)
    result = ds.get_instance_by_id("area.unassigned")
    assert result is None


def test_get_instance_by_id_entity_still_works(ds, mock_http):
    result = ds.get_instance_by_id("light.kitchen")
    assert result is not None
    assert result["elementId"] == "light.kitchen"
    assert result["parentId"] == "area.kitchen_abc"


# ---------------------------------------------------------------------------
# VQT value methods — TC-2, TC-3, TC-4, TC-6
# ---------------------------------------------------------------------------


def test_get_instance_values_good_quality(ds, mock_http):
    result = ds.get_instance_values_by_id("light.kitchen")
    vqt = result["light.kitchen"]["data"][0]
    assert vqt["quality"] == "Good"
    assert vqt["value"] == "on"


def test_get_instance_values_bad_quality_unavailable(ds, mock_http):
    result = ds.get_instance_values_by_id("light.bedroom")
    vqt = result["light.bedroom"]["data"][0]
    assert vqt["quality"] == "Bad"
    assert vqt["value"] is None


def test_get_instance_values_goodnodata_quality_unknown(ds, mock_http):
    result = ds.get_instance_values_by_id("switch.garden")
    vqt = result["switch.garden"]["data"][0]
    assert vqt["quality"] == "GoodNoData"
    assert vqt["value"] is None


def test_get_instance_values_returns_none_for_missing_entity(ds, mock_http):
    result = ds.get_instance_values_by_id("light.ghost")
    assert result is None


def test_get_instance_values_timestamp_z_suffix(ds, mock_http):
    result = ds.get_instance_values_by_id("light.kitchen")
    ts = result["light.kitchen"]["data"][0]["timestamp"]
    assert ts.endswith("Z")
    assert "+00:00" not in ts


def test_get_instance_values_non_numeric_state(ds, mock_http):
    result = ds.get_instance_values_by_id("sensor.temperature")
    vqt = result["sensor.temperature"]["data"][0]
    assert vqt["quality"] == "Good"
    assert vqt["value"] == "23.5"


# ---------------------------------------------------------------------------
# Extra attributes
# ---------------------------------------------------------------------------


def test_get_instance_extra_attributes_existing_entity(ds, mock_http):
    result = ds.get_instance_extra_attributes("light.kitchen")
    assert result == {}


def test_get_instance_extra_attributes_missing_entity(ds, mock_http):
    result = ds.get_instance_extra_attributes("light.ghost")
    assert result is None


# ---------------------------------------------------------------------------
# Update — TC-8 (not supported)
# ---------------------------------------------------------------------------


def test_update_instance_value_returns_not_supported(ds):
    with pytest.raises(NotImplementedError, match="not supported"):
        ds.update_instance_value("light.kitchen", "on")
