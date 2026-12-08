"""S2-only routes installed exclusively in the private S1 host when enabled."""
import asyncio
import json
import re

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from backend.app.services.product_web_publication import PublicationError

from backend.app.local_product_web import AuthError, LOGIN, PREFIX
from backend.app.services.product_web_bridge import BODY_LIMIT, REVIEW_LIMIT, BridgeError, admit, require
from backend.app.services.product_web_precommit import PRECOMMIT_JSON_LIMIT, PrecommitError

SELECTOR = r"[0-9a-f]{32}"
BASE = PREFIX + "/documents"


class PublicationFence:
    """Recheck live authority at actual ASGI publication, after S1 middleware.

    Already-transmitted bytes cannot be recalled. No custody lock is taken.
    """
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope.get("path", "").startswith(BASE):
            return await self.app(scope, receive, send)
        start, parts, size = None, [], 0
        async def buffered(message):
            nonlocal start, size
            if message["type"] == "http.response.start":
                start = message
                return
            if message["type"] != "http.response.body":
                return
            size += len(message.get("body", b""))
            require(size <= REVIEW_LIMIT, 503, "response_limit")
            parts.append(message.get("body", b""))
            if not message.get("more_body", False):
                fence = scope.get("state", {}).get("s2_fence")
                try:
                    if fence:
                        fence()
                except (BridgeError, AuthError):
                    response = JSONResponse({"error": {"code": "authority_revoked"}}, status_code=401,
                                            headers={"Cache-Control": "no-store"})
                    await response(scope, receive, send)
                    return
                await send(start)
                # Check immediately before body publication as well.
                try:
                    if fence:
                        fence()
                except (BridgeError, AuthError):
                    # ASGI has no replacement-status/abort event after start.
                    # Return incomplete: Uvicorn closes the upstream connection.
                    # Node never publishes an incomplete buffered response.
                    return
                await send({"type": "http.response.body", "body": b"".join(parts)})
        await self.app(scope, receive, buffered)


async def body(request, *, limit=BODY_LIMIT):
    headers = request.state.s1_headers
    length = headers.get("content-length", "")
    require(re.fullmatch(r"0|[1-9][0-9]{0,6}", length) is not None, 400, "invalid_framing")
    require("transfer-encoding" not in headers and "content-encoding" not in headers, 400, "invalid_framing")
    require(int(length) <= limit, 413, "body_limit")
    data = bytearray()
    async with asyncio.timeout(5):
        async for part in request.stream():
            require(len(data) + len(part) <= limit, 413, "body_limit")
            data.extend(part)
    require(len(data) == int(length), 400, "invalid_framing")
    return bytes(data)


def install_routes(app, sessions, bridge):
    app.add_middleware(PublicationFence)
    @app.api_route(BASE, methods=["POST"])
    @app.api_route(BASE + "/precommit", methods=["POST"])
    @app.api_route(BASE + "/{selector}", methods=["DELETE"])
    @app.api_route(BASE + "/{selector}/{action}", methods=["GET", "POST"])
    @app.get(BASE + "/{selector}/revisions/{revision}/artifacts/{filename}")
    @app.get(BASE + "/{selector}/revisions/{revision}/business/{template_language}/artifacts/{filename}")
    async def document(
        request: Request, selector: str = "", action: str = "",
        revision: str = "", template_language: str = "", filename: str = "",
    ):
        try:
            require(request.scope.get("raw_path") == request.url.path.encode(), 404)
            headers = request.state.s1_headers
            token = request.state.s1_cookies.get(LOGIN)
            sessions.authority(token, headers.get("x-aiip-csrf"), mutation=request.method != "GET")
            if selector:
                require(re.fullmatch(SELECTOR, selector), 404)
            if request.method == "GET":
                require(headers.get("content-length", "0") == "0"
                        and "transfer-encoding" not in headers and "content-encoding" not in headers, 400)
            if filename:
                require(request.method == "GET" and re.fullmatch(r"[1-9][0-9]{0,8}", revision), 404)
                if template_language:
                    require(template_language in {"en", "vi"}, 404)
                    data = {"revision": int(revision), "template_language": template_language, "filename": filename}
                    action = "download-business"
                else:
                    data = {"revision": int(revision), "filename": filename}
                    action = "download"
            elif request.method == "GET":
                if action == "precommit":
                    action = "precommit-view"
                elif action == "precommit-status":
                    action = "precommit-status"
                else:
                    require(action == "review", 404)
                data = {}
            else:
                if not selector and request.url.path == BASE + "/precommit":
                    require(request.method == "POST", 404)
                    ingress_mono = sessions.clock()
                    raw = await body(request, limit=BODY_LIMIT)
                    source = (headers.get("x-aiip-filename"), headers.get("content-type"), raw)
                    admit(*source)
                    result, fence = await bridge.execute(
                        token, "", "precommit-intake", {}, source=source,
                        request_path=request.url.path, ingress_started_monotonic=ingress_mono,
                    )
                    request.state.s2_fence = fence
                    return result
                if not selector:
                    require(request.method == "POST", 404)
                    raw = await body(request, limit=BODY_LIMIT)
                    source = (headers.get("x-aiip-filename"), headers.get("content-type"), raw)
                    admit(*source)
                    result, fence = await bridge.execute(token, "", "intake", {}, source=source,
                                                        request_path=request.url.path)
                    request.state.s2_fence = fence
                    return result
                json_limit = PRECOMMIT_JSON_LIMIT if action in {"prior", "classification", "decision", "commit"} else BODY_LIMIT
                raw = await body(request, limit=json_limit)
                def unique(pairs):
                    result = {}
                    for key, value in pairs:
                        require(key not in result, 400)
                        result[key] = value
                    return result
                data = json.loads(raw, object_pairs_hook=unique,
                                  parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite")))
                require(type(data) is dict, 400)
                if request.method == "DELETE":
                    require(data == {}, 400)
                    await run_in_threadpool(bridge.cancel, token, selector)
                    return JSONResponse({"state": "cancelled"})
                precommit_map = {
                    "prior": "precommit-prior",
                    "classification": "precommit-classification",
                    "decision": "precommit-decision",
                    "commit": "precommit-commit",
                }
                if action in precommit_map:
                    action = precommit_map[action]
                else:
                    require(action in {"ack-content", "ack-claims", "render", "render-business"}, 404)
            result, fence = await bridge.execute(token, selector, action, data, request_path=request.url.path)
            request.state.s2_fence = fence
            return result
        except (BridgeError, PrecommitError, AuthError, PublicationError) as exc:
            return JSONResponse({"error": {"code": exc.code}}, status_code=exc.status)
        except (ValueError, UnicodeError, TimeoutError):
            return JSONResponse({"error": {"code": "request_rejected"}}, status_code=400)
