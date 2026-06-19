from __future__ import annotations

from typing import TYPE_CHECKING, Any

import httpx
from aiohttp.web import Response
from homeassistant.components.http import HomeAssistantView

if TYPE_CHECKING:
    from aiohttp.web import Request


class I3xGatewayView(HomeAssistantView):
    url = "/api/i3x_gateway/{tail:.*}"
    name = "api:i3x_gateway"
    extra_urls = ["/api/i3x_gateway"]
    requires_auth = False
    cors_allowed = True

    def __init__(self, fastapi_app: Any) -> None:
        self._transport = httpx.ASGITransport(app=fastapi_app)

    async def _proxy(self, request: Request, tail: str = "") -> Response:
        qs = request.query_string if request.query_string else ""
        path = f"/{tail}" if tail else "/"
        url = f"http://i3x{path}{'?' + qs if qs else ''}"

        skip_req_headers = {"host", "content-length", "transfer-encoding"}
        req_headers = {
            k: v for k, v in request.headers.items() if k.lower() not in skip_req_headers
        }

        async with httpx.AsyncClient(
            transport=self._transport, base_url="http://i3x", timeout=30.0
        ) as client:
            proxied = await client.request(
                method=request.method,
                url=url,
                headers=req_headers,
                content=await request.read(),
            )

        skip_resp_headers = {"transfer-encoding", "content-length"}
        resp_headers = {
            k: v for k, v in proxied.headers.items() if k.lower() not in skip_resp_headers
        }

        return Response(
            status=proxied.status_code,
            headers=resp_headers,
            body=proxied.content,
        )

    get = post = put = delete = patch = _proxy
