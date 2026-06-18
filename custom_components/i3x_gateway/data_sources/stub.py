import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

_env_path = os.environ.get("I3X_SERVER_PATH", "")
if _env_path:
    _I3X_SERVER = Path(_env_path)
else:
    _REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent
    _I3X_SERVER = _REPO_ROOT / "i3X" / "demo" / "server"
if str(_I3X_SERVER) not in sys.path:
    sys.path.insert(0, str(_I3X_SERVER))

from data_sources.data_interface import I3XDataSource  # noqa: E402


class StubDataSource(I3XDataSource):
    """No-op data source for S01 skeleton. All discovery methods return empty collections;
    all lookup methods return None. Replaced by HADataSource in S02."""

    def start(self, update_callback: Optional[Callable[[Dict[str, Any]], None]] = None) -> None:
        pass

    def stop(self) -> None:
        pass

    def get_namespaces(self) -> List[Dict[str, Any]]:
        return []

    def get_object_types(self, namespace_uri: Optional[str] = None) -> List[Dict[str, Any]]:
        return []

    def get_object_type_by_id(self, element_id: str) -> Optional[Dict[str, Any]]:
        return None

    def get_relationship_types(self, namespace_uri: Optional[str] = None) -> List[Dict[str, Any]]:
        return []

    def get_relationship_type_by_id(self, element_id: str) -> Optional[Dict[str, Any]]:
        return None

    def get_instances(
        self, type_id: Optional[str] = None, root: bool = False
    ) -> List[Dict[str, Any]]:
        return []

    def get_instance_by_id(self, element_id: str) -> Optional[Dict[str, Any]]:
        return None

    def get_instance_values_by_id(
        self,
        element_id: str,
        startTime: Optional[str] = None,
        endTime: Optional[str] = None,
        maxDepth: int = 1,
        returnHistory: bool = False,
    ) -> Optional[Dict[str, Any]]:
        return None

    def get_related_instances(
        self, element_id: str, relationship_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        return []

    def update_instance_value(self, element_id: str, value: Any) -> Dict[str, Any]:
        return {"error": "not_supported", "message": "Control operations not supported in stub"}

    def get_all_instances(self) -> List[Dict[str, Any]]:
        return []

    def get_instance_extra_attributes(self, element_id: str) -> Optional[Dict[str, Any]]:
        return {}
