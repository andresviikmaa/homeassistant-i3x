import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

# i3X demo server must be on sys.path for routers.*, data_sources.*, models.*
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_REPO_ROOT = _PROJECT_ROOT.parent
_I3X_SERVER = _REPO_ROOT / "i3X" / "demo" / "server"
if str(_I3X_SERVER) not in sys.path:
    sys.path.insert(0, str(_I3X_SERVER))

import pytest  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

DOMAIN = "i3x_gateway"


@pytest.fixture
async def i3x_client(hass, hass_client, enable_custom_integrations):
    """HA-native test client for the i3x Gateway.

    The i3x auth middleware is patched to approve any Bearer token so tests
    focus on data behaviour rather than token validation plumbing.  Tests that
    explicitly check 401 behaviour (no Bearer header) still work correctly
    because the middleware rejects before the mock is ever reached.
    """
    entry = MockConfigEntry(domain=DOMAIN)
    entry.add_to_hass(hass)

    ok_resp = MagicMock()
    ok_resp.status_code = 200
    mock_http_client = AsyncMock()
    mock_http_client.get = AsyncMock(return_value=ok_resp)

    with patch("custom_components.i3x_gateway.auth.httpx.AsyncClient") as MockAsync:
        MockAsync.return_value.__aenter__ = AsyncMock(return_value=mock_http_client)
        MockAsync.return_value.__aexit__ = AsyncMock(return_value=False)

        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        yield await hass_client()
