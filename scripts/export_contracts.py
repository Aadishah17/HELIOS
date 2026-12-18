"""Generate the OpenAPI contract and portable offline responses from the real app."""

import argparse
import json
from pathlib import Path

from fastapi.testclient import TestClient
from helios.main import app
from openapi_spec_validator import validate

ROOT = Path(__file__).resolve().parents[1] / "contracts"


def export(verify: bool = False) -> None:
    client = TestClient(app)
    document = app.openapi()
    validate(document)
    out = ROOT / "fixtures"
    out.mkdir(exist_ok=True)
    schema = ROOT / "openapi.json"
    if verify:
        assert document == json.loads(schema.read_text(encoding="utf8")), (
            "Export the latest API schema"
        )
    else:
        schema.write_text(
            json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
        )
    walk = json.loads((ROOT / "walk.json").read_bytes())
    setup = json.loads((ROOT.parent / "data/demo.json").read_bytes())
    reference = json.loads((ROOT / "lens-reference.json").read_bytes())
    study = dict(walk={**walk, "edits": [setup["parcel"]]}, point=setup["inspection"])
    winter = json.loads((ROOT / "winter.json").read_bytes())
    stress = {
        **walk,
        "weather": dict(airC=2, windMps=4, humidityPct=85, cloudPct=65, fogPct=90),
        "edits": [{**setup["parcel"], "heightM": 160}],
    }
    scene = {
        k: walk[k] for k in ("areaId", "datasetVersion", "departure", "zone", "edits", "weather")
    }
    payloads = [
        ("locations", "locations", None),
        ("network", "geography/network", None),
        ("buildings", "geography/buildings", None),
        ("routes", "routes/compare", walk),
        ("solar", "solar/position", scene),
        ("shadows", "shadows/calculate", scene),
        ("point", "thermal/point", dict(scene=scene, point=setup["inspection"])),
        ("thermal", "thermal/grid", dict(scene=scene, resolution=16)),
        ("discover", "thermal/discover", dict(scene=scene, sort="next")),
        ("lens", "lens/estimate", reference),
        ("study", "simulation/compare", study),
        (
            "winterverse",
            "simulation/winterverse",
            dict(walk=walk, point=setup["inspection"], winter=winter),
        ),
        (
            "cold-wave",
            "simulation/winterverse",
            dict(walk=stress, point=setup["inspection"], winter=winter),
        ),
    ]
    for name, path, body in payloads:
        url = "/api/v1/" + path
        resp = client.get(url) if body is None else client.post(url, json=body)
        assert resp.status_code == 200, (path, resp.status_code, resp.text[:100])
        payload = resp.json()
        assert payload["meta"]["source"] == "local"
        target = out / f"{name}.json"
        if name == "locations":
            assert payload["data"]["areas"][0]["demo"] == walk
        if verify:
            existing = json.loads(target.read_bytes())
            for key in (
                "datasetVersion",
                "modelVersion",
                "schemaVersion",
                "zone",
                "units",
                "source",
            ):
                assert existing["meta"][key] == payload["meta"][key]
            if name in {"routes", "shadows", "solar"}:
                # Platform trigonometry may differ in the last binary digits.
                # The independent reference tests cover the actual values.
                if name == "routes":
                    for a, b in zip(
                        existing["data"]["routes"], payload["data"]["routes"], strict=True
                    ):
                        assert a["id"] == b["id"]
                        assert abs(a["sunSeconds"] - b["sunSeconds"]) < 1e-4
                        assert a["geometry"] == b["geometry"]
                if name == "shadows":
                    assert (
                        abs(existing["data"]["shadedAreaM2"] - payload["data"]["shadedAreaM2"])
                        < 1.0
                    )
                if name == "solar":
                    assert (
                        abs(existing["data"]["elevationDeg"] - payload["data"]["elevationDeg"])
                        < 1e-7
                    )
            elif name in {"winterverse", "cold-wave"}:
                assert payload["data"]["simulated"] and existing["data"]["settings"] == winter
                assert existing["data"]["routeId"] == payload["data"]["routeId"]
                for label in ("baseline", "weatherOnly", "scenario"):
                    for key, value in payload["data"][label]["totals"].items():
                        assert abs(existing["data"][label]["totals"][key] - value) < 1e-5
            elif name == "lens":
                assert abs(existing["data"]["lengthM"] - payload["data"]["lengthM"]) < 1e-4
                for a, b in zip(
                    existing["data"]["candidates"], payload["data"]["candidates"], strict=True
                ):
                    assert a["time"] == b["time"]
            elif name == "study":
                for label in ["fixedBefore", "fixedAfter"]:
                    assert existing["data"][label]["id"] == payload["data"][label]["id"]
                    assert (
                        abs(
                            existing["data"][label]["sunSeconds"]
                            - payload["data"][label]["sunSeconds"]
                        )
                        < 1e-4
                    )
            else:
                assert existing["data"] == payload["data"]
        elif (
            not target.exists()
            or any(
                json.loads(target.read_bytes())["meta"][key] != payload["meta"][key]
                for key in ("schemaVersion", "modelVersion", "datasetVersion")
            )
            or payload["data"] != json.loads(target.read_bytes())["data"]
        ):
            target.write_bytes(resp.content + b"\n")
        print(name, resp.status_code, len(resp.content))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--check", action="store_true")
    export(cli.parse_args().check)
