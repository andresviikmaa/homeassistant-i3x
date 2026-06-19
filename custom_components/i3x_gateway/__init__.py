from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

DOMAIN = "i3x_gateway"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    domain_data = hass.data.setdefault(DOMAIN, {})

    if "view" not in domain_data:
        # aiohttp router has no deregistration API — register exactly once per HA process.
        def _create_view():
            # All imports and object construction here — blocking I/O (SSL certs,
            # ujson dynamic import, router registration) must run off the event loop.
            from .api import create_app
            from .config import Config
            from .data_sources.ha_data_source import HADataSource
            from .ha_view import I3xGatewayView

            config = Config()
            data_source = HADataSource(
                ha_url=config.ha_url, ha_token=config.effective_token, hass=hass
            )
            app = create_app(config, data_source, hass=hass)
            return I3xGatewayView(app)

        view = await hass.async_add_executor_job(_create_view)
        hass.http.register_view(view)
        domain_data["view"] = view

    domain_data[entry.entry_id] = {}
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, {})
    return True
