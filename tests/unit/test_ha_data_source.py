"""Unit tests for HADataSource — all httpx calls are mocked."""

from unittest.mock import MagicMock, patch

import pytest

from custom_components.i3x_gateway.data_sources.ha_data_source import (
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
ALL_STATES = [LIGHT_ON, LIGHT_UNAVAILABLE, SWITCH_UNKNOWN, SENSOR_TEMP, PERSON_UNSUPPORTED]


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
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_http():
    """Patch httpx.Client used inside ha_data_source module."""
    with patch(
        "custom_components.i3x_gateway.data_sources.ha_data_source.httpx.Client"
    ) as MockClient:
        mc = MagicMock()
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
# Object types
# ---------------------------------------------------------------------------


def test_get_object_types_returns_six_types(ds):
    result = ds.get_object_types()
    assert len(result) == 6
    element_ids = {t["elementId"] for t in result}
    assert element_ids == set(SUPPORTED_DOMAINS)


def test_get_object_types_filter_matching_namespace(ds):
    result = ds.get_object_types(namespace_uri=HA_NAMESPACE_URI)
    assert len(result) == 6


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


# ---------------------------------------------------------------------------
# Relationship types
# ---------------------------------------------------------------------------


def test_get_relationship_types_returns_empty(ds):
    assert ds.get_relationship_types() == []
    assert ds.get_relationship_types(namespace_uri=HA_NAMESPACE_URI) == []


def test_get_relationship_type_by_id_returns_none(ds):
    assert ds.get_relationship_type_by_id("any") is None


# ---------------------------------------------------------------------------
# Instances — TC-1, TC-7 (domain filtering)
# ---------------------------------------------------------------------------


def test_get_instances_all(ds, mock_http):
    mock_http.get.return_value = _ok(ALL_STATES)
    result = ds.get_instances()
    entity_ids = {i["elementId"] for i in result}
    # person.john must NOT appear
    assert "person.john" not in entity_ids
    # supported domain entities must appear
    assert "light.kitchen" in entity_ids
    assert "sensor.temperature" in entity_ids


def test_get_instances_filters_by_type_id(ds, mock_http):
    mock_http.get.return_value = _ok(ALL_STATES)
    result = ds.get_instances(type_id="light")
    assert all(i["typeElementId"] == "light" for i in result)
    assert len(result) == 2  # kitchen + bedroom


def test_get_instances_excludes_unsupported_domains(ds, mock_http):
    mock_http.get.return_value = _ok(ALL_STATES)
    result = ds.get_instances()
    unsupported = [i for i in result if i["typeElementId"] not in SUPPORTED_DOMAINS]
    assert unsupported == []


def test_get_instances_instance_shape(ds, mock_http):
    mock_http.get.return_value = _ok([LIGHT_ON])
    result = ds.get_instances()
    inst = result[0]
    assert inst["elementId"] == "light.kitchen"
    assert inst["displayName"] == "Kitchen Light"
    assert inst["typeElementId"] == "light"
    assert inst["parentId"] is None
    assert inst["isComposition"] is False
    assert inst["namespaceUri"] == HA_NAMESPACE_URI


def test_get_all_instances_same_as_get_instances(ds, mock_http):
    mock_http.get.return_value = _ok([LIGHT_ON, SENSOR_TEMP])
    a = ds.get_instances()
    mock_http.get.return_value = _ok([LIGHT_ON, SENSOR_TEMP])
    b = ds.get_all_instances()
    assert a == b


def test_get_instance_by_id_found(ds, mock_http):
    mock_http.get.return_value = _ok(LIGHT_ON)
    result = ds.get_instance_by_id("light.kitchen")
    assert result is not None
    assert result["elementId"] == "light.kitchen"


def test_get_instance_by_id_not_found_404(ds, mock_http):
    mock_http.get.return_value = _not_found()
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
# VQT value methods — TC-2, TC-3, TC-4, TC-6
# ---------------------------------------------------------------------------


def test_get_instance_values_good_quality(ds, mock_http):
    mock_http.get.return_value = _ok(LIGHT_ON)
    result = ds.get_instance_values_by_id("light.kitchen")
    vqt = result["light.kitchen"]["data"][0]
    assert vqt["quality"] == "Good"
    assert vqt["value"] == "on"


def test_get_instance_values_bad_quality_unavailable(ds, mock_http):
    mock_http.get.return_value = _ok(LIGHT_UNAVAILABLE)
    result = ds.get_instance_values_by_id("light.bedroom")
    vqt = result["light.bedroom"]["data"][0]
    assert vqt["quality"] == "Bad"
    assert vqt["value"] is None


def test_get_instance_values_goodnodata_quality_unknown(ds, mock_http):
    mock_http.get.return_value = _ok(SWITCH_UNKNOWN)
    result = ds.get_instance_values_by_id("switch.garden")
    vqt = result["switch.garden"]["data"][0]
    assert vqt["quality"] == "GoodNoData"
    assert vqt["value"] is None


def test_get_instance_values_returns_none_for_missing_entity(ds, mock_http):
    mock_http.get.return_value = _not_found()
    result = ds.get_instance_values_by_id("light.ghost")
    assert result is None


def test_get_instance_values_timestamp_z_suffix(ds, mock_http):
    mock_http.get.return_value = _ok(LIGHT_ON)
    result = ds.get_instance_values_by_id("light.kitchen")
    ts = result["light.kitchen"]["data"][0]["timestamp"]
    assert ts.endswith("Z")
    assert "+00:00" not in ts


def test_get_instance_values_non_numeric_state(ds, mock_http):
    mock_http.get.return_value = _ok(SENSOR_TEMP)
    result = ds.get_instance_values_by_id("sensor.temperature")
    vqt = result["sensor.temperature"]["data"][0]
    assert vqt["quality"] == "Good"
    assert vqt["value"] == "23.5"


# ---------------------------------------------------------------------------
# Extra attributes
# ---------------------------------------------------------------------------


def test_get_instance_extra_attributes_existing_entity(ds, mock_http):
    mock_http.get.return_value = _ok(LIGHT_ON)
    result = ds.get_instance_extra_attributes("light.kitchen")
    assert result == {}


def test_get_instance_extra_attributes_missing_entity(ds, mock_http):
    mock_http.get.return_value = _not_found()
    result = ds.get_instance_extra_attributes("light.ghost")
    assert result is None


# ---------------------------------------------------------------------------
# Update — TC-8 (not supported)
# ---------------------------------------------------------------------------


def test_update_instance_value_returns_not_supported(ds):
    with pytest.raises(NotImplementedError, match="not supported"):
        ds.update_instance_value("light.kitchen", "on")
