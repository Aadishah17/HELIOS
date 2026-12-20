"""Exercise one warm Lambda image, fully offline. Run with release.py suite."""

import hashlib
import json
import os
import platform
import sys
import time
import uuid
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace


def require(condition, check):
    if not condition:
        raise SystemExit(f"Image check failed at {check}.")


def check_delhi(directory, expected, call):
    """Match the package to the host manifest before exercising the city APIs."""
    manifest = (directory / "manifest.json").read_bytes()
    require(
        hashlib.sha256(manifest).hexdigest() == expected["manifestSha256"],
        "Delhi manifest",
    )
    database = directory / "city.sqlite3"
    require(database.stat().st_size == expected["bytes"], "Delhi database size")
    with database.open("rb") as stream:
        require(
            hashlib.file_digest(stream, "sha256").hexdigest() == expected["sha256"],
            "Delhi database SHA-256",
        )
    index = call("GET", "/geography/delhi", version=expected["version"])
    require(
        index["version"] == expected["version"]
        and index["places"]
        and index["boundary"],
        "Delhi geography",
    )
    # India Gate is a fixed public sample. Do not record query strings or locations.
    area_id = "delhi-77239-28612"
    selection = call("GET", "/locations", area_id=area_id)["areas"]
    require(
        len(selection) == 1 and selection[0]["areaId"] == area_id,
        "Delhi location selection",
    )
    journey = call(
        "POST",
        "/routes/delhi",
        {
            "origin": [77.2245, 28.6299],
            "destination": [77.2341, 28.6259],
            "speedMps": 1.25,
        },
        version=expected["version"],
    )
    require(
        len(journey["line"]) > 2
        and journey["distanceM"] > 0
        and journey["durationSeconds"] > 0,
        "Delhi walking route",
    )
    return {**expected, "places": len(index["places"])}


def main():
    from helios.main import handler

    require(os.environ["HELIOS_MODE"] == "local", "local storage")
    shared = json.load(sys.stdin)
    walk = json.loads(shared["event"]["body"])
    timings = []

    def call(
        method,
        endpoint,
        body=None,
        *,
        status=(200,),
        owner=None,
        version=None,
        area_id=None,
    ):
        gateway = deepcopy(shared["event"])
        path = "/api/v1" + endpoint
        gateway["rawPath"] = path
        if area_id:
            gateway["rawQueryString"] = "areaId=" + area_id
            gateway["queryStringParameters"] = {"areaId": area_id}
        gateway["requestContext"]["http"].update(method=method, path=path)
        gateway["headers"]["origin"] = "http://localhost:5173"
        if owner:
            gateway["headers"]["authorization"] = "Bearer " + owner
        gateway["body"] = json.dumps(body) if body is not None else ""
        identifier = str(uuid.uuid4())
        start = time.perf_counter()
        result = handler(gateway, SimpleNamespace(aws_request_id=identifier))
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        code = result["statusCode"]
        # Never print payloads, paths with identifiers, headers or tokens.
        parts = endpoint.split("/")
        if (
            parts[1] in {"scenarios", "shares"}
            and len(parts) > 2
            and parts[2] != "resolve"
        ):
            parts[2] = "{id}"
        operation = f"{method} {'/'.join(parts)}"
        require(code in status, f"{operation} HTTP {code}")
        require(elapsed < 25000, "Lambda timeout budget")
        require(
            len(json.dumps(result).encode()) < 6 * 1024 * 1024,
            "synchronous response size",
        )
        headers = {key.lower(): value for key, value in result["headers"].items()}
        require(
            headers.get("access-control-allow-origin") == "http://localhost:5173",
            "CORS",
        )
        require(headers.get("x-calculation-id") == identifier, "request trace")
        timings.append({"operation": operation, "status": code, "durationMs": elapsed})
        if code == 204:
            return None
        response = json.loads(result["body"])
        if code >= 400:
            require(response["error"]["requestId"] == identifier, "error trace")
            return None
        meta = response["meta"]
        require(
            meta["source"] == "local" and meta["calculationId"] == identifier,
            "source label",
        )
        if area_id:
            version = response["data"]["areas"][0]["datasetVersion"]
            require(version and version != walk["datasetVersion"], "area dataset")
        require(
            meta["datasetVersion"] == (version or walk["datasetVersion"]),
            "dataset identity",
        )
        timings[-1]["cacheHit"] = meta["cacheHit"]
        return response["data"]

    # Reject malformed and oversized requests, then serve the canonical route twice.
    call("POST", "/routes/compare", {}, status=(422,))
    call("POST", "/routes/compare", {"extra": "x" * 65536}, status=(413,))
    routes = call("POST", "/routes/compare", walk)
    repeated = call("POST", "/routes/compare", walk)
    require(routes == repeated and timings[-1]["cacheHit"], "warm reuse")
    canonical = json.dumps(
        routes["routes"], sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    require(
        hashlib.sha256(canonical.encode()).hexdigest() == shared["routesSha256"],
        "SAM route parity",
    )
    call("POST", "/routes/calculate", walk)
    call("GET", "/health")
    city = {}
    if "delhi" in shared:
        directory = Path(os.environ.get("LAMBDA_TASK_ROOT", "/var/task")) / "data/delhi"
        city["delhi"] = check_delhi(directory, shared["delhi"], call)
    area = call("GET", "/locations")["areas"][0]
    require(area["areaId"] == walk["areaId"], "default area after location selection")
    for feature in ("buildings", "network"):
        geo = call("GET", "/geography/" + feature)
        require(len(geo["features"]) > 0, "geometry")
    scene = {
        k: walk[k]
        for k in ("areaId", "datasetVersion", "zone", "weather", "edits", "departure")
    }
    point = area["inspection"]
    edited = {**walk, "edits": [area["parcel"]]}
    for path in ("/solar/position", "/solar/day-profile", "/shadows/calculate"):
        call("POST", path, scene)
    call("POST", "/shadows/compare", {**scene, "edits": edited["edits"]})
    call("POST", "/thermal/point", {"scene": scene, "point": point})
    grid = call("POST", "/thermal/grid", {"scene": scene, "resolution": 8})
    require(0 < len(grid["cells"]) <= 64, "outdoor thermal cells")
    call("POST", "/thermal/discover", {"scene": scene, "sort": "next"})
    simulation = {"walk": edited, "point": point}
    call("POST", "/simulation/run", simulation)
    study = call("POST", "/simulation/compare", simulation)
    require(
        study["fixedAfter"]["sunSeconds"] <= study["fixedBefore"]["sunSeconds"] + 0.001,
        "fixed walk shade",
    )
    lens = call("POST", "/lens/estimate", shared["lens"])
    require(len(lens["candidates"]) == 1, "synthetic calibration")
    winter = shared["study"]
    reference = call(
        "POST",
        "/simulation/winterverse",
        {"walk": walk, "point": point, "winter": winter["winter"]},
    )
    require(
        reference["simulated"] is True
        and len(reference["scenario"]["hours"]) == 24
        and reference["scenario"]["totals"]["constrainedHours"] == 0,
        "reference winter simulation",
    )
    report = call("POST", "/simulation/winterverse", winter)
    require(
        report["simulated"] is True
        and len(report["scenario"]["hours"]) == 24
        and report["scenario"]["totals"]["constrainedHours"] > 0,
        "cold wave simulation",
    )
    winter_time = timings[-1]["durationMs"]
    snapshot = {
        **winter,
        "layer": "twin",
        "camera": {"center": area["center"], "zoom": 16, "pitch": 30, "bearing": 0},
        "lens": None,
    }
    saved = call("POST", "/scenarios", snapshot, status=(201,))
    owner = saved["ownerKey"]
    key = "/scenarios/" + saved["snapshot"]["id"]
    call("GET", key, status=(401, 403, 404))
    restored = call("GET", key, owner=owner)
    require(restored == saved["snapshot"], "immutable save")
    require(restored["winterverse"] == report, "frozen hourly study")
    share = call(
        "POST",
        key + "/shares",
        {"ttlMinutes": 5, "includeLocation": False},
        owner=owner,
        status=(201,),
    )
    token = {"token": share["token"]}
    require(call("POST", "/shares/resolve", token) == restored, "shared snapshot")
    call("DELETE", "/shares/" + share["shareId"], owner=owner, status=(204,))
    call("POST", "/shares/resolve", token, status=(404, 410))
    call("DELETE", key, owner=owner, status=(204,))
    call("GET", key, owner=owner, status=(404, 410))
    print(
        json.dumps(
            {
                "source": "local",
                "architecture": platform.machine(),
                "python": platform.python_version(),
                "model": restored["modelVersion"],
                "dataset": walk["datasetVersion"],
                **city,
                "winterverseMs": winter_time,
                "constrainedHours": report["scenario"]["totals"]["constrainedHours"],
                "winterModel": report["modelVersion"],
                "winterTotals": report["scenario"]["totals"],
                "winterRoute": report["routeId"],
                "requests": len(timings),
                "timings": timings,
            }
        )
    )


if __name__ == "__main__":
    main()
