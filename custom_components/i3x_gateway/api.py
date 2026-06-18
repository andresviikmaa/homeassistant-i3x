import os
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import Config

_env_path = os.environ.get("I3X_SERVER_PATH", "")
if _env_path:
    _I3X_SERVER = Path(_env_path)
else:
    _REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
    _I3X_SERVER = _REPO_ROOT / "i3X" / "demo" / "server"
if str(_I3X_SERVER) not in sys.path:
    sys.path.insert(0, str(_I3X_SERVER))


def create_app(config: Config, data_source) -> FastAPI:
    # Deferred imports: rely on sys.path set above (also set by conftest.py in tests)
    from routers.info import info
    from routers.namespaces import ns
    from routers.objects import explore, query, update
    from routers.subscriptions import subs
    from routers.typeDefinitions import typeDefinitions

    app = FastAPI(title="i3x Gateway", version="0.1.0")

    # State expected by i3x routers
    app.state.data_source = data_source
    app.state.I3X_DATA_SUBSCRIPTIONS = []
    app.state.subscription_ttl_seconds = 300
    app.state.app_config = {}
    app.state.capabilities_config = {}

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(info)
    app.include_router(ns)
    app.include_router(typeDefinitions)
    app.include_router(explore)
    app.include_router(query)
    app.include_router(update)
    app.include_router(subs)

    return app
