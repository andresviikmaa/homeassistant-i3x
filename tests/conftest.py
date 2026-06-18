import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

# i3x_gateway/ must be on sys.path for custom_components.* imports
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

# i3X demo server must be on sys.path for routers.*, data_sources.*, models.*
_REPO_ROOT = _PROJECT_ROOT.parent
_I3X_SERVER = _REPO_ROOT / "i3X" / "demo" / "server"
if str(_I3X_SERVER) not in sys.path:
    sys.path.insert(0, str(_I3X_SERVER))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from custom_components.i3x_gateway.api import create_app  # noqa: E402
from custom_components.i3x_gateway.config import Config  # noqa: E402
from custom_components.i3x_gateway.data_sources.ha_data_source import HADataSource  # noqa: E402
from custom_components.i3x_gateway.data_sources.stub import StubDataSource  # noqa: E402


@pytest.fixture
def client() -> TestClient:
    """TestClient backed by StubDataSource — used by existing S01 tests."""
    app = create_app(Config(), StubDataSource())
    with TestClient(app) as c:
        yield c


@pytest.fixture
def ha_data_source():
    """HADataSource with httpx.Client mocked — hass=None bypasses auth in TestClient."""
    with patch(
        "custom_components.i3x_gateway.data_sources.ha_data_source.httpx.Client"
    ) as MockClient:
        mock_http = MagicMock()
        MockClient.return_value = mock_http
        ds = HADataSource("http://localhost:8123", "test-token")
        yield ds, mock_http
