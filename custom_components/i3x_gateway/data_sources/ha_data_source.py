import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx

_env_path = os.environ.get("I3X_SERVER_PATH", "")
if _env_path:
    _I3X_SERVER = Path(_env_path)
else:
    _REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent
    _I3X_SERVER = _REPO_ROOT / "i3X" / "demo" / "server"
if str(_I3X_SERVER) not in sys.path:
    sys.path.insert(0, str(_I3X_SERVER))

from data_sources.data_interface import I3XDataSource  # noqa: E402

SUPPORTED_DOMAINS = ["light", "switch", "sensor", "binary_sensor", "climate", "cover"]
HA_NAMESPACE_URI = "https://home-assistant.io"

_OBJECT_TYPES = [
    {
        "elementId": domain,
        "displayName": domain.replace("_", " ").title(),
        "namespaceUri": HA_NAMESPACE_URI,
        "sourceTypeId": domain,
        "schema": {"type": "object", "properties": {"state": {"type": "string"}}},
    }
    for domain in SUPPORTED_DOMAINS
]
_OBJECT_TYPES_BY_ID = {t["elementId"]: t for t in _OBJECT_TYPES}


def _make_instance(state: Dict[str, Any]) -> Dict[str, Any]:
    entity_id = state["entity_id"]
    return {
        "elementId": entity_id,
        "displayName": state.get("attributes", {}).get("friendly_name", entity_id),
        "typeElementId": entity_id.split(".")[0],
        "parentId": None,
        "isComposition": False,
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
    ts = state.last_changed.isoformat()
    if ts.endswith("+00:00"):
        ts = ts[:-6] + "Z"
    elif not ts.endswith("Z"):
        ts += "Z"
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

    # ── Instances ──────────────────────────────────────────────────────────────

    def get_instances(
        self, type_id: Optional[str] = None, root: bool = False
    ) -> List[Dict[str, Any]]:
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
            result.append(_make_instance(state))
        return result

    def get_instance_by_id(self, element_id: str) -> Optional[Dict[str, Any]]:
        domain = element_id.split(".")[0]
        if domain not in SUPPORTED_DOMAINS:
            return None
        state = self._fetch_state(element_id)
        return _make_instance(state) if state is not None else None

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
