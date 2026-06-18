from __future__ import annotations

import threading
from typing import TYPE_CHECKING

import uvicorn

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

DOMAIN = "i3x_gateway"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    from .api import create_app
    from .config import Config
    from .data_sources.ha_data_source import HADataSource

    config = Config()
    data_source = HADataSource(ha_url=config.ha_url, ha_token=config.ha_token)
    app = create_app(config, data_source, hass=hass)
    uv_config = uvicorn.Config(app, host="0.0.0.0", port=config.i3x_port, log_level="info")
    server = uvicorn.Server(uv_config)

    thread = threading.Thread(target=server.run, daemon=True, name="i3x_gateway_server")
    thread.start()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {"server": server, "thread": thread}
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    data = hass.data.get(DOMAIN, {}).pop(entry.entry_id, {})
    server = data.get("server")
    if server:
        server.should_exit = True
    return True
