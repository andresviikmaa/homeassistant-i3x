from __future__ import annotations

from homeassistant import config_entries


class I3xConfigFlow(config_entries.ConfigFlow, domain="i3x"):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        return self.async_create_entry(title="Home Assistant i3X Server", data={})
