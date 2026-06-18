# i3x Gateway

A Home Assistant custom component that exposes HA entities via the i3x API specification.

The component runs a FastAPI/uvicorn server inside the HA process on a configurable port
(default 8000). All i3x API endpoints (`/info`, `/namespaces`, `/objecttypes`, `/objects`,
subscriptions, etc.) are served by reusing the i3x demo server routers from `i3X/demo/server/`.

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

## Running standalone (without HA)

```bash
# From i3x_gateway/
python -c "
import sys
from pathlib import Path
sys.path.insert(0, str(Path('..') / 'i3X' / 'demo' / 'server'))
from custom_components.i3x_gateway.config import Config
from custom_components.i3x_gateway.data_sources.stub import StubDataSource
from custom_components.i3x_gateway.api import create_app
import uvicorn
config = Config()
app = create_app(config, StubDataSource())
uvicorn.run(app, host='0.0.0.0', port=config.i3x_port)
"
```

Verify: `curl http://localhost:8000/info`

## Tests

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
cp -r custom_components/i3x_gateway /path/to/ha/config/custom_components/
# Restart HA, then: Settings → Integrations → Add → search "i3x Gateway"
```
