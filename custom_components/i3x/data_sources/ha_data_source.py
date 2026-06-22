import os
import sys
from datetime import timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx

_env_path = os.environ.get("I3X_SERVER_PATH", "")
if _env_path:
    _I3X_SERVER = Path(_env_path)
else:
    _I3X_SERVER = Path(__file__).resolve().parent.parent / "_i3x_server"
if str(_I3X_SERVER) not in sys.path:
    sys.path.insert(0, str(_I3X_SERVER))

from data_sources.data_interface import I3XDataSource  # noqa: E402

SUPPORTED_DOMAINS = ["light", "switch", "sensor", "binary_sensor", "climate", "cover"]
HA_NAMESPACE_URI = "https://home-assistant.io"

# T002: Area type constant — added alongside the 6 entity domain types
_AREA_TYPE: Dict[str, Any] = {
    "elementId": "area",
    "displayName": "Area",
    "namespaceUri": HA_NAMESPACE_URI,
    "sourceTypeId": "area",
    "schema": {"type": "object", "properties": {"name": {"type": "string"}}},
}

_OBJECT_TYPES = [
    {
        "elementId": domain,
        "displayName": domain.replace("_", " ").title(),
        "namespaceUri": HA_NAMESPACE_URI,
        "sourceTypeId": domain,
        "schema": {"type": "object", "properties": {"state": {"type": "string"}}},
    }
    for domain in SUPPORTED_DOMAINS
] + [_AREA_TYPE]
_OBJECT_TYPES_BY_ID = {t["elementId"]: t for t in _OBJECT_TYPES}

# T003: Synthetic area for entities with no HA area assignment
_UNASSIGNED_AREA: Dict[str, str] = {"area_id": "unassigned", "name": "Unassigned"}


# T004: area_id param sets parentId; None → "area.unassigned"
def _make_instance(state: Dict[str, Any], area_id: Optional[str] = None) -> Dict[str, Any]:
    entity_id = state["entity_id"]
    return {
        "elementId": entity_id,
        "displayName": state.get("attributes", {}).get("friendly_name", entity_id),
        "typeElementId": entity_id.split(".")[0],
        "parentId": f"area.{area_id}" if area_id else "area.unassigned",
        "isComposition": False,
        "namespaceUri": HA_NAMESPACE_URI,
    }


# T003: Area instance helper
def _make_area_instance(area: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "elementId": f"area.{area['area_id']}",
        "displayName": area["name"],
        "typeElementId": "area",
        "parentId": None,
        "isComposition": True,
        "namespaceUri": HA_NAMESPACE_URI,
    }


def _make_vqt(state: Dict[str, Any]) -> Dict[str, Any]:
    raw_state = state["state"]
    if raw_state == "unavailable":
        quality, value = "Bad", None
    elif raw_state == "unknown":
        quality, value = "GoodNoData", None
    else:
        quality, value = "Good", raw_state
    timestamp = state.get("last_changed", "")
    # HA returns "+00:00" suffix; RFC 3339 requires "Z"
    if timestamp.endswith("+00:00"):
        timestamp = timestamp[:-6] + "Z"
    return {"value": value, "quality": quality, "timestamp": timestamp}


def _ha_state_to_dict(state: Any) -> Dict[str, Any]:
    """Convert a HA StateMachine State object to the REST-API-equivalent dict."""
    ts = state.last_changed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"
    return {
        "entity_id": state.entity_id,
        "state": state.state,
        "attributes": dict(state.attributes),
        "last_changed": ts,
    }


class HADataSource(I3XDataSource):
    """I3XDataSource backed by hass.states (inside HA) or the HA REST API (dev/test)."""

    def __init__(self, ha_url: str, ha_token: str, hass: Optional[Any] = None) -> None:
        self._ha_url = ha_url.rstrip("/")
        self._hass = hass
        headers = {"Authorization": f"Bearer {ha_token}"} if ha_token else {}
        self._client = httpx.Client(
            base_url=self._ha_url,
            headers=headers,
            timeout=10.0,
        )
        self._update_callback: Optional[Callable] = None

    # ── Lifecycle ──────────────────────────────────────────────────────────────

    def start(self, update_callback: Optional[Callable[[Dict[str, Any]], None]] = None) -> None:
        self._update_callback = update_callback

    def stop(self) -> None:
        self._client.close()

    # ── Namespaces ─────────────────────────────────────────────────────────────

    def get_namespaces(self) -> List[Dict[str, Any]]:
        return [{"uri": HA_NAMESPACE_URI, "displayName": "Home Assistant"}]

    # ── Object types ───────────────────────────────────────────────────────────

    def get_object_types(self, namespace_uri: Optional[str] = None) -> List[Dict[str, Any]]:
        if namespace_uri is not None and namespace_uri != HA_NAMESPACE_URI:
            return []
        return list(_OBJECT_TYPES)

    def get_object_type_by_id(self, element_id: str) -> Optional[Dict[str, Any]]:
        return _OBJECT_TYPES_BY_ID.get(element_id)

    # ── Relationship types ─────────────────────────────────────────────────────

    def get_relationship_types(self, namespace_uri: Optional[str] = None) -> List[Dict[str, Any]]:
        return []

    def get_relationship_type_by_id(self, element_id: str) -> Optional[Dict[str, Any]]:
        return None

    # ── State fetching (hass.states when inside HA, HTTP otherwise) ────────────

    def _fetch_all_states(self) -> List[Dict[str, Any]]:
        if self._hass is not None:
            return [_ha_state_to_dict(s) for s in self._hass.states.async_all()]
        response = self._client.get("/api/states")
        response.raise_for_status()
        return response.json()

    def _fetch_state(self, entity_id: str) -> Optional[Dict[str, Any]]:
        if self._hass is not None:
            state = self._hass.states.get(entity_id)
            return _ha_state_to_dict(state) if state is not None else None
        try:
            response = self._client.get(f"/api/states/{entity_id}")
        except httpx.HTTPError as exc:
            raise RuntimeError(f"HA REST error fetching {entity_id}: {exc}") from exc
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()

    # ── Area fetching (T005, T006) ─────────────────────────────────────────────

    def _fetch_areas(self) -> List[Dict[str, Any]]:
        """Return HA areas. Hass-native: area registry; REST: GET /api/areas."""
        if self._hass is not None:
            from homeassistant.helpers.area_registry import async_get as _get_ar  # noqa: PLC0415

            ar = _get_ar(self._hass)
            return [{"area_id": a.id, "name": a.name} for a in ar.areas.values()]
        try:
            response = self._client.get("/api/areas")
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as exc:
            raise RuntimeError(f"HA REST error fetching areas: {exc}") from exc

    def _fetch_entity_area_map(self) -> Dict[str, Optional[str]]:
        """Return {entity_id: effective_area_id} for all HA entities.

        Effective area: entity-level area_id takes precedence; falls back to
        the parent device's area_id (HA commonly assigns areas at device level).
        Returns None when neither entity nor device has an area assignment.
        """
        if self._hass is not None:
            from homeassistant.helpers.device_registry import async_get as _get_dr  # noqa: PLC0415
            from homeassistant.helpers.entity_registry import async_get as _get_er  # noqa: PLC0415

            er = _get_er(self._hass)
            dr = _get_dr(self._hass)
            result: Dict[str, Optional[str]] = {}
            for e in er.entities.values():
                if e.area_id is not None:
                    result[e.entity_id] = e.area_id
                elif e.device_id is not None:
                    device = dr.async_get(e.device_id)
                    result[e.entity_id] = device.area_id if device else None
                else:
                    result[e.entity_id] = None
            return result
        try:
            entity_resp = self._client.get("/api/config/entity_registry/list")
            entity_resp.raise_for_status()
            entities = entity_resp.json()

            device_resp = self._client.get("/api/config/device_registry/list")
            device_resp.raise_for_status()
            device_area: Dict[str, Optional[str]] = {
                d["id"]: d.get("area_id") for d in device_resp.json()
            }

            result = {}
            for e in entities:
                entity_area = e.get("area_id")
                if entity_area is not None:
                    result[e["entity_id"]] = entity_area
                elif e.get("device_id") is not None:
                    result[e["entity_id"]] = device_area.get(e["device_id"])
                else:
                    result[e["entity_id"]] = None
            return result
        except httpx.HTTPError as exc:
            raise RuntimeError(f"HA REST error fetching entity/device registry: {exc}") from exc

    # ── Instances ──────────────────────────────────────────────────────────────

    def get_instances(
        self, type_id: Optional[str] = None, root: bool = False
    ) -> List[Dict[str, Any]]:
        # T008: area query branch
        if type_id == "area":
            return self._get_area_instances()

        # Entity query: fetch area context first, then states
        areas = self._fetch_areas()
        known_area_ids = {a["area_id"] for a in areas}
        entity_area_map = self._fetch_entity_area_map()

        try:
            states = self._fetch_all_states()
        except httpx.HTTPError as exc:
            raise RuntimeError(f"HA REST error fetching states: {exc}") from exc

        result = []
        for state in states:
            domain = state["entity_id"].split(".")[0]
            if domain not in SUPPORTED_DOMAINS:
                continue
            if type_id is not None and domain != type_id:
                continue
            raw_area_id = entity_area_map.get(state["entity_id"])
            # Stale area_id (entity references deleted area) → treat as unassigned
            area_id = raw_area_id if raw_area_id in known_area_ids else None
            result.append(_make_instance(state, area_id=area_id))
        return result

    def _get_area_instances(self) -> List[Dict[str, Any]]:
        areas = self._fetch_areas()
        entity_area_map = self._fetch_entity_area_map()
        known_area_ids = {a["area_id"] for a in areas}

        # Unassigned area present when any SUPPORTED_DOMAINS entity has no/stale area
        has_unassigned = any(
            v is None or v not in known_area_ids
            for k, v in entity_area_map.items()
            if k.split(".")[0] in SUPPORTED_DOMAINS
        )

        result = [_make_area_instance(a) for a in areas]
        if has_unassigned:
            result.append(_make_area_instance(_UNASSIGNED_AREA))
        return result

    def get_instance_by_id(self, element_id: str) -> Optional[Dict[str, Any]]:
        # T009: area ID detection by "area." prefix
        if element_id.startswith("area."):
            return self._get_area_instance_by_id(element_id)

        domain = element_id.split(".")[0]
        if domain not in SUPPORTED_DOMAINS:
            return None
        entity_area_map = self._fetch_entity_area_map()
        area_id = entity_area_map.get(element_id)
        state = self._fetch_state(element_id)
        return _make_instance(state, area_id=area_id) if state is not None else None

    def _get_area_instance_by_id(self, element_id: str) -> Optional[Dict[str, Any]]:
        if element_id == "area.unassigned":
            entity_area_map = self._fetch_entity_area_map()
            areas = self._fetch_areas()
            known_area_ids = {a["area_id"] for a in areas}
            has_unassigned = any(
                v is None or v not in known_area_ids
                for k, v in entity_area_map.items()
                if k.split(".")[0] in SUPPORTED_DOMAINS
            )
            return _make_area_instance(_UNASSIGNED_AREA) if has_unassigned else None
        ha_area_id = element_id[5:]  # strip "area." prefix
        areas = self._fetch_areas()
        match = next((a for a in areas if a["area_id"] == ha_area_id), None)
        return _make_area_instance(match) if match else None

    def get_related_instances(
        self, element_id: str, relationship_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        return []

    def get_all_instances(self) -> List[Dict[str, Any]]:
        return self.get_instances()

    # ── Values ─────────────────────────────────────────────────────────────────

    def get_instance_values_by_id(
        self,
        element_id: str,
        startTime: Optional[str] = None,
        endTime: Optional[str] = None,
        maxDepth: int = 1,
        returnHistory: bool = False,
    ) -> Optional[Dict[str, Any]]:
        state = self._fetch_state(element_id)
        if state is None:
            return None
        return {element_id: {"data": [_make_vqt(state)]}}

    def get_instance_extra_attributes(self, element_id: str) -> Optional[Dict[str, Any]]:
        instance = self.get_instance_by_id(element_id)
        return {} if instance is not None else None

    def update_instance_value(self, element_id: str, value: Any) -> None:
        raise NotImplementedError("Control operations not supported in S02")
