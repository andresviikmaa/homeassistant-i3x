import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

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

    # Patch HA token validation — any Bearer token is accepted in tests.
    # No-token requests still get 401 (middleware rejects before this is reached).
    with patch.object(hass.auth, "async_validate_access_token", return_value=MagicMock()):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        yield await hass_client()
