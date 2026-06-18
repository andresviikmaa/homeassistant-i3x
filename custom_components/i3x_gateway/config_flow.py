from __future__ import annotations

from homeassistant import config_entries


class I3xGatewayConfigFlow(config_entries.ConfigFlow, domain="i3x_gateway"):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        return self.async_create_entry(title="i3x Gateway", data={})
