"""Loopback Groq proxy: sends Groq traffic through the Mac SOCKS egress.

Only used because Groq blocks the VPS datacenter IP (Cloudflare 1010). The
caller's Authorization header is forwarded untouched; nothing is stored here.
"""
from __future__ import annotations

import os
from typing import Any

import httpx
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

TARGET = "https://api.groq.com/openai/v1"
SOCKS = os.environ.get("GROQ_SOCKS", "socks5://127.0.0.1:1080")
HOP = {
    "host", "content-length", "connection", "keep-alive", "proxy-authenticate",
    "proxy-authorization", "te", "trailers", "transfer-encoding", "upgrade",
}


async def health(request: Request) -> Response:
    return JSONResponse({"ok": True})


async def proxy(request: Request) -> Response:
    path = request.url.path.lstrip("/")
    if not path:
        return JSONResponse({"error": "not found"}, status_code=404)
    url = f"{TARGET}/{path}"
    if request.url.query:
        url += "?" + request.url.query
    headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP}
    body = await request.body()
    client = httpx.AsyncClient(proxy=SOCKS, timeout=None, follow_redirects=False)
    try:
        upstream = client.build_request(request.method, url, content=body, headers=headers)
        response = await client.send(upstream, stream=True)
    except Exception as exc:
        await client.aclose()
        return JSONResponse({"error": f"Groq egress unavailable: {type(exc).__name__}"}, status_code=502)
    out_headers = {
        k: v for k, v in response.headers.items()
        if k.lower() not in {"connection", "keep-alive", "proxy-authenticate",
                             "proxy-authorization", "te", "trailers", "transfer-encoding"}
    }

    async def chunks():
        try:
            async for chunk in response.aiter_raw():
                yield chunk
        finally:
            await response.aclose()
            await client.aclose()

    return StreamingResponse(chunks(), status_code=response.status_code, headers=out_headers)


app = Starlette(routes=[
    Route("/health", health, methods=["GET"]),
    Route("/{path:path}", proxy, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]),
])

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8899")), log_level="warning")
