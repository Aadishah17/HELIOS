"""Check the local service under overlapping ray, route and hourly studies."""

import argparse
import json
import platform
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from http.client import HTTPConnection
from pathlib import Path
from statistics import median
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
DEMO = json.loads((ROOT / "data/demo.json").read_bytes())
WALK = json.loads((ROOT / "contracts/walk.json").read_bytes())
WINTER = json.loads((ROOT / "contracts/winter.json").read_bytes())


def request(item):
    path, body = item
    client = HTTPConnection("127.0.0.1", 8000, timeout=30)
    start = perf_counter()
    try:
        client.request(
            "POST", "/api/v1/" + path, json.dumps(body), {"Content-Type": "application/json"}
        )
        response = client.getresponse()
        payload = json.loads(response.read())
        assert response.status == 200, (path, response.status)
        meta = payload["meta"]
        assert meta["source"] == "local" and meta["datasetVersion"] == WALK["datasetVersion"]
        assert meta["calculationId"] == response.getheader("X-Calculation-ID")
        return (perf_counter() - start) * 1000, meta, payload["data"]
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    tasks = []
    for minute in range(0, 60, 5):
        walk = {**WALK, "departure": f"2026-12-17T08:{minute:02d}:00+05:30"}
        tower = {**walk, "edits": [{**DEMO["parcel"], "heightM": 160}]}
        tasks.extend(
            [
                ("routes/compare", walk),
                ("routes/compare", tower),
                (
                    "simulation/winterverse",
                    {"walk": tower, "winter": WINTER, "point": DEMO["inspection"]},
                ),
            ]
        )
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(request, tasks + tasks))
    first = results[: len(tasks)]
    for i, (_, _, data) in enumerate(first):
        assert data == results[i + len(tasks)][2]
        if i % 3 == 2:
            sun = next(r for r in first[i - 1][2]["routes"] if r["preference"] == "sunniest")
            assert data["routeId"] == sun["id"] and data["simulated"]
            assert len(data["scenario"]["hours"]) == 24
    warm = [request(tasks[0]) for _ in range(10)]
    for _, meta, data in warm:
        assert meta["cacheHit"] and data == first[0][2]
    rows = results + warm
    assert len({m["calculationId"] for _, m, _ in rows}) == len(rows)
    report = {
        "source": "local",
        "checkedAt": datetime.now(UTC).isoformat(),
        "platform": platform.system(),
        "python": platform.python_version(),
        "model": first[0][1]["modelVersion"],
        "dataset": WALK["datasetVersion"],
        "method": "Loopback POST to parsed JSON. Repeated matched workloads and 10 serial hits.",
        "workers": 6,
        "parallelRequests": len(results),
        "parallelCacheMisses": sum(not meta["cacheHit"] for _, meta, _ in results),
        "parallelMaxMs": round(max(ms for ms, _, _ in results), 2),
        "identicalPairs": len(first),
        "distinctTraceIds": len(rows),
        "warmRouteMedianMs": round(median(ms for ms, _, _ in warm), 2),
        "warmRouteMaxMs": round(max(ms for ms, _, _ in warm), 2),
    }
    text = json.dumps(report, indent=2) + "\n"
    if args.record:
        (ROOT / "docs/evidence/concurrency.json").write_text(text, encoding="utf8")
    print(text)


if __name__ == "__main__":
    main()
