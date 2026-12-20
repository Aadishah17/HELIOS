"""HTTP size, time, error and log boundaries for API Gateway and Uvicorn."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import re
import time
import uuid
from collections import OrderedDict, deque
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from . import MODEL_VERSION, SCHEMA_VERSION
from .district import cloud, district
from .geo import AREA_ID, ZONE, get_geo, using_geo
from .models import Error, ErrorDetail, Meta, Problem, Reply, Scene
from .results import observe

MAX_REQUEST_BYTES = 64 * 1024
MAX_REPLY_BYTES = 4 * 1024 * 1024
logger = logging.getLogger("helios")
logger.setLevel(logging.INFO)


@dataclass
class Trace:
    id: str
    source: str
    hit: bool = False
    created: datetime | None = None


context: ContextVar[Trace] = ContextVar("request_trace")


def cached[T](fn: Callable[..., T], *args: Any) -> T:
    """Report a hit only for a lookup of an already computed result."""
    value, lookup = observe(fn, *args)
    trace = context.get()
    trace.hit = lookup.hit and lookup.created is not None
    trace.created = lookup.created
    return value


def envelope[T](
    data: T,
    when: datetime | None = None,
    warnings: list[str] | None = None,
    scene: Scene | None = None,
    dataset_version: str | None = None,
) -> Reply[T]:
    trace = context.get()
    now = datetime.now(UTC)
    instant = (scene.departure if scene else when) or now
    notes = list(warnings or [])
    if get_geo().area_id != AREA_ID and (note := district().area.coverage_note):
        notes.append(note)
    if scene:
        from .solar import angles

        notes.append("Building heights are largely estimated. Trees and terrain are not modelled.")
        alt = angles(instant)[1]
        if alt <= 0:
            notes.append("Sun below the geometric horizon. Direct sunlight is unavailable.")
        elif alt < 15:
            notes.append("Low sun. Shadow casters outside the mapped buffer may be missing.")
        if scene.edits:
            notes.append("Virtual buildings affect shade only. The walking network is unchanged.")
    meta = Meta(
        schema_version=SCHEMA_VERSION,
        scenario_version=1,
        dataset_version=dataset_version
        or (scene.dataset_version if scene else district().area.dataset_version),
        model_version=MODEL_VERSION,
        units={
            "distance": "m",
            "duration": "s",
            "angle": "deg",
            "area": "m²",
            "sun": "min",
            "speed": "m/s",
        },
        instant_utc=instant.astimezone(UTC),
        zone=ZONE,
        source="aws" if trace.source == "aws" else "local",
        calculation_id=trace.id,
        warnings=notes,
        generated_at=trace.created or now,
        cache_hit=trace.hit,
    )
    return Reply(meta=meta, data=data)


def failure(status: int, code: str, message: str) -> JSONResponse:
    headers = {"Cache-Control": "no-store"}
    if status in (429, 503):
        headers["Retry-After"] = "60" if status == 429 else "5"
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(
        Error(
            error=ErrorDetail(code=code, message=message, request_id=context.get().id)
        ).model_dump(),
        status_code=status,
        headers=headers,
    )


def unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Ambiguous JSON")
    return obj


def finite(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Nonfinite JSON")
    return number


def validate_json(payload: bytearray) -> dict[str, Any]:
    """Accept one UTF-8 object. FastAPI subsequently validates its typed fields."""
    root = json.loads(
        payload.decode("utf-8"),
        object_pairs_hook=unique_fields,
        parse_float=finite,
        parse_constant=finite,
    )
    if not isinstance(root, dict):
        raise ValueError("Expected an object")
    pending: list[tuple[dict[str, Any] | list[Any], int]] = [(root, 1)]
    while pending:
        item, depth = pending.pop()
        if depth > 16:
            raise ValueError("Nested too deeply")
        values = item.values() if isinstance(item, dict) else item
        pending.extend((v, depth + 1) for v in values if isinstance(v, (dict, list)))
    return root


def requested_area(scope: Scope, document: dict[str, Any]) -> str:
    """Scope geometry by the scene used by this operation, never by a global selection."""
    path = scope["path"].removeprefix("/api/v1/").rstrip("/")
    if scope["method"] == "GET" and path in {
        "locations",
        "geography/buildings",
        "geography/network",
    }:
        values = Request(scope).query_params.getlist("areaId")
        if len(values) > 1:
            raise Problem("UNSUPPORTED_AREA", "Choose one Delhi neighbourhood.")
        return values[0] if values else AREA_ID
    if scope["method"] == "POST" and (
        path.startswith(("thermal/", "simulation/", "solar/", "shadows/", "routes/"))
        or path == "scenarios"
    ):
        scene = document.get("scene", document.get("walk", document))
        if isinstance(scene, dict):
            area = scene.get("areaId", scene.get("area_id", AREA_ID))
            if isinstance(area, str):
                return area
    return AREA_ID


def valid_origin(value: str, *, https_only: bool) -> bool:
    """Only exact scheme, DNS hostname or IPv4 address, and optional port."""
    if not re.fullmatch(r"https?://[a-zA-Z0-9.-]{1,253}(?::[0-9]{1,5})?", value):
        return False
    try:
        url = urlsplit(value)
        return (
            (not https_only or url.scheme == "https")
            and url.port != 0
            and all(
                re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                for label in (url.hostname or "").split(".")
            )
        )
    except ValueError:
        return False


class ReplyTooLarge(Exception):
    """Intercept an oversized reply before its ASGI start message is forwarded."""


class Limits:
    """Process-local guard. The deployed HTTP API also enforces a stage limit."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.buckets: OrderedDict[str, deque[float]] = OrderedDict()

    def allow(self, addr: str, now: float) -> bool:
        if addr not in self.buckets and len(self.buckets) >= 512:
            self.buckets.popitem(last=False)
        recent = self.buckets.setdefault(addr, deque())
        self.buckets.move_to_end(addr)
        while recent and recent[0] < now - 60:
            recent.popleft()
        if len(recent) >= 240:
            return False
        recent.append(now)
        return True

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.monotonic()
        aws_request = getattr(scope.get("aws.context"), "aws_request_id", None)
        deployed = bool(
            cloud()
            and aws_request
            and not os.getenv("AWS_SAM_LOCAL")
            and os.getenv("AWS_LAMBDA_FUNCTION_NAME")
        )
        trace = Trace(str(aws_request or uuid.uuid4().hex), "aws" if deployed else "local")
        reset = context.set(trace)
        status = 500
        sent = False

        async def safe_send(message: Message) -> None:
            nonlocal status, sent
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = list(message.get("headers", []))
                length = int(dict(headers).get(b"content-length", b"0"))
                if length > MAX_REPLY_BYTES:
                    raise ReplyTooLarge
                headers.extend(
                    [
                        (b"x-calculation-id", trace.id.encode("ascii")),
                        (b"x-content-type-options", b"nosniff"),
                        (b"referrer-policy", b"no-referrer"),
                    ]
                )
                if not any(key == b"cache-control" for key, _ in headers):
                    headers.append((b"cache-control", b"no-store"))
                message["headers"] = headers
                sent = True
            await send(message)

        async def run() -> None:
            headers = dict(scope.get("headers", []))
            if scope["method"] == "OPTIONS":
                await self.app(scope, receive, safe_send)
                return
            client = scope.get("client")
            if not self.allow(str(client[0] if client else "local"), started):
                raise Problem("RATE_LIMIT", "Too many calculations. Wait a minute and retry.", 429)
            raw_length = headers.get(b"content-length", b"0")
            if (
                not raw_length.isdigit()
                or len(raw_length) > 9
                or int(raw_length) > MAX_REQUEST_BYTES
            ):
                raise Problem("REQUEST_TOO_LARGE", "Send measurements only, up to 64 KiB.", 413)
            if (
                scope["method"] == "POST"
                and headers.get(b"content-type", b"").split(b";")[0].strip().lower()
                != b"application/json"
            ):
                raise Problem(
                    "UNSUPPORTED_MEDIA",
                    "Send JSON measurements. Photographs stay on your device.",
                    415,
                )
            payload = bytearray()
            while True:
                event = await receive()
                if event["type"] == "http.disconnect":
                    return
                payload.extend(event.get("body", b""))
                if len(payload) > MAX_REQUEST_BYTES:
                    raise Problem("REQUEST_TOO_LARGE", "Send measurements only, up to 64 KiB.", 413)
                if not event.get("more_body", False):
                    break
            document: dict[str, Any] = {}
            if payload:
                try:
                    document = validate_json(payload)
                except (ValueError, RecursionError, UnicodeError):
                    raise Problem("INVALID_JSON", "Use a bounded JSON object.", 400) from None
            replayed = False

            async def replay() -> Message:
                nonlocal replayed
                if replayed:
                    return await receive()
                replayed = True
                return {"type": "http.request", "body": bytes(payload), "more_body": False}

            area_id = requested_area(scope, document)
            if area_id == AREA_ID:
                await self.app(scope, replay, safe_send)
            else:
                from .delhi import study_context

                geometry = await run_in_threadpool(study_context, area_id)
                with using_geo(geometry):
                    await self.app(scope, replay, safe_send)

        try:
            try:
                async with asyncio.timeout(22):
                    await run()
            except Problem as exc:
                if not sent:
                    await failure(exc.status, exc.code, exc.message)(scope, receive, safe_send)
            except ReplyTooLarge:
                if not sent:
                    await failure(413, "RESPONSE_TOO_LARGE", "Reduce the requested result.")(
                        scope, receive, safe_send
                    )
            except TimeoutError:
                if not sent:
                    await failure(
                        504, "TIMEOUT", "The calculation timed out. Retry with a smaller grid."
                    )(scope, receive, safe_send)
            except Exception:
                if not sent:
                    await failure(
                        500, "UNAVAILABLE", "The calculation failed. Check the service and retry."
                    )(scope, receive, safe_send)
        finally:
            route = getattr(scope.get("route"), "path", None)
            logger.info(
                json.dumps(
                    dict(
                        calculationId=trace.id,
                        source=trace.source,
                        route=route,
                        status=status,
                        durationMs=round((time.monotonic() - started) * 1000, 2),
                        cacheHit=trace.hit,
                    )
                )
            )
            context.reset(reset)


def configure(app: FastAPI) -> None:
    @app.exception_handler(Problem)
    async def problem(_: Request, exc: Problem) -> JSONResponse:
        return failure(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0]
        loc = [str(key) for key in first["loc"] if key not in ("body", "query", "path")]
        # Do not echo untrusted JSON keys, nested values or capability strings.
        field = (
            loc[0]
            if loc
            and first["type"] != "extra_forbidden"
            and loc[0].isidentifier()
            and len(loc[0]) < 30
            else "request"
        )
        msg = str(first["msg"]).removeprefix("Value error, ")
        if first["type"] in ("extra_forbidden", "json_invalid"):
            msg = "Use the documented fields only."
        return failure(422, "INVALID_INPUT", f"Check {field}. {msg}")

    @app.exception_handler(HTTPException)
    async def protocol(_: Request, exc: HTTPException) -> JSONResponse:
        return failure(exc.status_code, "HTTP_ERROR", "Check the requested operation and URL.")

    origins = os.getenv(
        "HELIOS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:4173"
    ).split(",")
    allowed = [v.strip() for v in origins if v.strip()]
    if not allowed or not all(valid_origin(v, https_only=cloud()) for v in allowed):
        raise RuntimeError("Configure explicit HTTPS browser origins for AWS")
    app.add_middleware(Limits)
    app.add_middleware(GZipMiddleware, minimum_size=1200, compresslevel=4)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Calculation-ID"],
    )
