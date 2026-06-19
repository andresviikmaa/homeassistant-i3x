# Home Assistant i3X Server

A Home Assistant custom component that exposes HA entities via the i3x API specification.

The component registers a `HomeAssistantView` on HA's built-in HTTP server. All i3x API
endpoints (`/info`, `/namespaces`, `/objecttypes`, `/objects`, subscriptions, etc.) are served
at `http://<ha-host>:8123/api/i3x/v1/` by forwarding requests to the FastAPI ASGI app
in-process via `httpx.ASGITransport` — no separate port or thread required.

## Quickstart

```bash
cd i3x_gateway

# Create virtual environment and install deps
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # Linux/Mac
pip install -e ".[dev]"

# Copy env template
copy .env.example .env        # Windows
cp .env.example .env          # Linux/Mac
```

## Tests

Tests require Linux (the `homeassistant` package uses POSIX-only `fcntl`).
Run in the provided devcontainer:

```bash
pytest -v
```

## Lint & Format

```bash
black custom_components/ tests/
ruff check custom_components/ tests/
```

## Installing into Home Assistant

```bash
cp -r custom_components/i3x /path/to/ha/config/custom_components/
# Restart HA, then: Settings → Integrations → Add → search "i3X Server"
```

## Migration note (S04)

Prior to S04 the component was named `i3x_gateway` and served API requests at:

```
http://<ha-host>:8123/api/i3x_gateway/
```

From S04 onward the domain is `i3x`, the package directory is `custom_components/i3x/`, and
the API URL prefix is:

```
http://<ha-host>:8123/api/i3x/v1/
```

If you have an existing `i3x_gateway` config entry in Home Assistant, remove it via
Settings → Integrations → i3x Gateway → Delete, then re-add the `i3X Server` integration.

## Migration note (S03)

Prior to S03 the component served requests on a separate port (default 8000) via uvicorn.
That port is gone. Update any i3x consumer base URLs from:

```
http://<ha-host>:8000/
```

to:

```
http://<ha-host>:8123/api/i3x_gateway/
```
