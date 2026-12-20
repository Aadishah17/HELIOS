"""Request-level contract, rejection, privacy, concurrency and failure recovery."""

from __future__ import annotations

import json
import logging
import secrets
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helios import MODEL_VERSION, SCHEMA_VERSION, http, main
from helios.district import district
from helios.http import MAX_REQUEST_BYTES, Limits, configure
from helios.models import Problem

JSON = {"Content-Type": "application/json"}
WEB = "http://127.0.0.1:5173"


def error(response, expected, code):
    assert response.status_code == expected
    assert response.headers["cache-control"] == "no-store"
    detail = response.json()["error"]
    assert detail["requestId"] == response.headers["x-calculation-id"]
    assert detail["code"] == code and detail["message"]
    return detail


def test_all_reads_and_compute_operations(client, walk, lens_reference):
    scene = {
        k: walk[k] for k in ("areaId", "datasetVersion", "departure", "zone", "edits", "weather")
    }
    point = list(district().area.inspection)
    simulation = {"walk": walk, "point": point}
    calls = {
        "health": None,
        "locations": None,
        "geography/buildings": None,
        "geography/network": None,
        "geography/delhi": None,
        "routes/delhi": {
            "origin": [77.2245, 28.6299],
            "destination": [77.2341, 28.6259],
            "speedMps": 1.25,
        },
        "solar/position": scene,
        "solar/day-profile": scene,
        "shadows/calculate": scene,
        "shadows/compare": scene,
        "routes/compare": walk,
        "routes/calculate": walk,
        "thermal/grid": {"scene": scene, "resolution": 6},
        "thermal/point": {"scene": scene, "point": point},
        "thermal/discover": {"scene": scene, "sort": "daily"},
        "lens/estimate": lens_reference,
        "simulation/run": simulation,
        "simulation/compare": simulation,
        "simulation/winterverse": {**simulation, "winter": {}},
    }
    paths = main.app.openapi()["paths"]
    assert sum(len(ops) for ops in paths.values()) == len(calls) + 6
    traces = set()
    for path, data in calls.items():
        response = client.get(path) if data is None else client.post(path, json=data)
        assert response.status_code == 200, path
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["x-content-type-options"] == "nosniff"
        payload = response.json()
        assert set(payload) == {"meta", "data"}
        meta = payload["meta"]
        assert meta["scenarioVersion"] == 1
        if path == "geography/delhi":
            city_version = payload["data"]["version"]
            assert city_version.startswith("dl-")
            assert meta["datasetVersion"] == city_version
        elif path == "routes/delhi":
            assert meta["datasetVersion"] == city_version
            assert len(payload["data"]["line"]) > 2
        else:
            assert meta["datasetVersion"] == walk["datasetVersion"]
        assert meta["zone"] == walk["zone"] and meta["source"] == "local"
        assert meta["modelVersion"] == MODEL_VERSION and meta["schemaVersion"] == SCHEMA_VERSION
        assert datetime.fromisoformat(meta["instantUtc"]).tzinfo == UTC
        assert datetime.fromisoformat(meta["generatedAt"]).tzinfo == UTC
        assert meta["calculationId"] == response.headers["x-calculation-id"]
        assert meta["units"]["duration"] == "s" and meta["units"]["distance"] == "m"
        assert meta["calculationId"] not in traces
        traces.add(meta["calculationId"])


def test_cache_retains_production_time_not_transport_time(client, walk):
    walk["departure"] = "2026-12-18T08:01:48+05:30"
    first, second = [client.post("routes/compare", json=walk).json() for _ in range(2)]
    assert first["data"] == second["data"]
    assert first["meta"]["calculationId"] != second["meta"]["calculationId"]
    assert second["meta"]["cacheHit"]
    assert first["meta"]["generatedAt"] == second["meta"]["generatedAt"]


@pytest.mark.parametrize(
    "body",
    [
        b"{",
        b'{"foo":-Infinity}',
        b'{"foo":NaN}',
        b'{"foo":1e999}',
        b'{"scene":{"point":[],"point":[]}}',
        b'{"x":"\xff"}',
        b"[" * 1200 + b"]" * 1200,
        b"null",
        b"[]",
    ],
)
def test_json_is_an_unambiguous_finite_object(client, body):
    error(client.post("routes/compare", headers=JSON, content=body), 400, "INVALID_JSON")


def test_private_input_not_echoed(client, caplog):
    caplog.set_level(logging.INFO, logger="helios")
    private = secrets.token_urlsafe(24)
    for request in [
        {"token": private},
        {"token": private, private: private},
        {"photo": private, "url": "https://example.org/"},
    ]:
        response = client.post("shares/resolve", json=request)
        error(response, 422, "INVALID_INPUT")
        assert private not in response.text
    assert private not in caplog.text
    records = [json.loads(r.message) for r in caplog.records if r.name == "helios"]
    assert len(records) == 3
    assert all(
        set(r) == {"calculationId", "source", "route", "status", "durationMs", "cacheHit"}
        for r in records
    )


def test_size_type_and_method_limits(client):
    error(
        client.post("lens/estimate", content=b"fake", headers={"Content-Type": "image/jpeg"}),
        415,
        "UNSUPPORTED_MEDIA",
    )
    error(
        client.post("routes/compare", content=b" " * MAX_REQUEST_BYTES + b"{}", headers=JSON),
        413,
        "REQUEST_TOO_LARGE",
    )
    chunks = iter([b"{" + b" " * 48000, b" " * 18000 + b"}"])
    error(client.post("lens/estimate", content=chunks, headers=JSON), 413, "REQUEST_TOO_LARGE")
    error(
        client.post("lens/estimate", content=b"{}", headers={**JSON, "Content-Length": "bad"}),
        413,
        "REQUEST_TOO_LARGE",
    )
    error(client.get("routes/compare"), 405, "HTTP_ERROR")
    error(client.get("missing"), 404, "HTTP_ERROR")


def test_authorization_challenge(client):
    response = client.get("scenarios/" + "0" * 32)
    error(response, 401, "OWNER_REQUIRED")
    assert response.headers["www-authenticate"] == "Bearer"


def test_invalid_area_cannot_reuse_cached_shadow_geometry(client, walk):
    scene = {
        k: walk[k] for k in ("areaId", "datasetVersion", "departure", "zone", "edits", "weather")
    }
    assert client.post("shadows/calculate", json=scene).status_code == 200
    scene["areaId"] = "unmapped"
    error(client.post("shadows/calculate", json=scene), 422, "UNSUPPORTED_AREA")


def test_restricted_browser_origins(client):
    headers = {
        "Origin": WEB,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type",
    }
    allowed = client.options("simulation/winterverse", headers=headers)
    assert allowed.status_code == 200 and allowed.headers["access-control-allow-origin"] == WEB
    for change in (
        {"Origin": WEB + ".invalid"},
        {"Access-Control-Request-Method": "PUT"},
        {"Access-Control-Request-Headers": "X-Arbitrary"},
    ):
        assert client.options("simulation/run", headers={**headers, **change}).status_code == 400
    blocked = client.get("locations", headers={"Origin": "https://other.invalid"})
    assert "access-control-allow-origin" not in blocked.headers
    invalid = client.post("routes/calculate", headers={"Origin": WEB}, json={})
    assert invalid.headers["access-control-allow-origin"] == WEB
    assert "x-calculation-id" in invalid.headers["access-control-expose-headers"].lower()


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "https://*.example.org",
        "http://demo.example.org",
        "https://demo.example.org/app",
        "https://user@demo.example.org",
        "https://demo.example.org:65536",
        "https://",
        "",
    ],
)
def test_bad_cloud_config_rejected_before_serving(monkeypatch, origin):
    monkeypatch.setenv("HELIOS_MODE", "aws")
    monkeypatch.setenv("HELIOS_ORIGINS", origin)
    with pytest.raises(RuntimeError, match="origins"):
        configure(FastAPI())


def test_recovery_after_failure_and_throttle(monkeypatch, client):
    value = secrets.token_urlsafe(24)

    def broken(*args):
        raise RuntimeError(value)

    with monkeypatch.context() as patch:
        patch.setattr(main, "envelope", broken)
        detail = error(client.get("health"), 500, "UNAVAILABLE")
        assert value not in detail["message"]
    with monkeypatch.context() as patch:
        patch.setattr(Limits, "allow", lambda *args: False)
        response = client.get("health")
        error(response, 429, "RATE_LIMIT")
        assert int(response.headers["retry-after"]) > 0
    with monkeypatch.context() as patch:
        patch.setattr(http, "MAX_REPLY_BYTES", 3000)
        error(client.get("geography/buildings"), 413, "RESPONSE_TOO_LARGE")
    assert client.get("health").status_code == 200


def test_deadline_and_unavailable_handled_without_partial_response():
    app = FastAPI()
    configure(app)

    @app.get("/timeout")
    def slow():
        raise TimeoutError()

    @app.get("/missing")
    def gone():
        raise Problem("DATA_UNAVAILABLE", "Retry later.", 503)

    with TestClient(app) as conn:
        error(conn.get("/timeout"), 504, "TIMEOUT")
        response = conn.get("/missing")
        error(response, 503, "DATA_UNAVAILABLE")
        assert response.headers["retry-after"]


def test_rate_limit_is_bounded_and_recovers():
    limit = Limits(main.app)
    assert all(limit.allow("test", 10) for _ in range(240))
    assert not limit.allow("test", 15)
    assert limit.allow("test", 71)
    for i in range(600):
        assert limit.allow(str(i), 72)
    assert len(limit.buckets) == 512


def test_concurrent_hits_do_not_relabel_a_slow_miss():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from helios.results import observe, result_cache

    running, release = Event(), Event()

    @result_cache(4)
    def work(key: int):
        if key == 2:
            running.set()
            assert release.wait(5)
        return key

    _, cold = observe(work, 1)
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(observe, work, 2)
        assert running.wait(5)
        _, warm = observe(work, 1)
        release.set()
        _, slow = future.result(timeout=5)
    assert warm.hit and not slow.hit and not cold.hit
    assert cold.created == warm.created
    assert observe(work, 2)[1].created == slow.created


def test_nested_cache_reports_only_outer_creation():
    from helios.results import observe, result_cache

    @result_cache(4)
    def inner(key: int):
        return key

    @result_cache(4)
    def outer(key: int):
        return inner(key) + 1

    inner(1)
    result, cold = observe(outer, 1)
    _, warm = observe(outer, 1)
    assert result == 2 and not cold.hit and warm.hit and cold.created == warm.created
