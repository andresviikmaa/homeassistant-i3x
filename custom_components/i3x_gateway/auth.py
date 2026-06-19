import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse


def _unauthorized(detail: str, status: int = 401) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={
            "success": False,
            "responseDetail": {
                "title": "Unauthorized" if status == 401 else "Service Unavailable",
                "status": status,
                "detail": detail,
            },
        },
    )


def register_auth_middleware(app: FastAPI) -> None:
    """Register HA token validation middleware on the FastAPI app."""

    @app.middleware("http")
    async def ha_auth_middleware(request: Request, call_next) -> Response:
        # /info is exempt from auth per i3x spec
        if request.url.path == "/info":
            return await call_next(request)

        # hass=None means test mode — bypass auth
        if getattr(request.app.state, "hass", None) is None:
            return await call_next(request)

        # Extract Bearer token
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return _unauthorized("Missing or invalid Authorization header")
        token = auth_header[len("Bearer ") :]
        if not token:
            return _unauthorized("Missing or invalid Authorization header")

        # Validate token against HA's /api/ endpoint
        ha_url = request.app.state.app_config.get("ha_url", "http://localhost:8123")
        try:
            # verify=False avoids blocking SSL cert-load (load_verify_locations) on the event loop;
            # HA is accessed over plain HTTP in all supported deployment modes.
            async with httpx.AsyncClient(timeout=5.0, verify=False) as client:
                resp = await client.get(
                    f"{ha_url}/api/",
                    headers={"Authorization": f"Bearer {token}"},
                )
        except httpx.HTTPError as exc:
            return _unauthorized(f"HA auth endpoint unreachable: {exc}", status=503)

        if resp.status_code != 200:
            return _unauthorized("Invalid or expired HA access token")

        return await call_next(request)
