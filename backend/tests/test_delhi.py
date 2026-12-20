"""Public Delhi coverage and isolation from the pinned Delhi demo."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from helios.geo import AREA_ID


def ok(res):
    assert res.status_code == 200, res.text[:350]
    return res.json()


def test_discovery_is_bounded_and_default_survives(client):
    catalog = ok(client.get("geography/delhi"))["data"]
    west, south, east, north = catalog["bounds"]
    assert west < 76.9 < 77.3 < east and south < 28.45 < 28.85 < north
    assert len(catalog["boundary"][0]) > 15
    assert all(r[0] == r[-1] for r in catalog["boundary"])
    names = {p["name"].casefold() for p in catalog["places"]}
    for word in ("dwarka", "rohini", "mehrauli", "narela", "najafgarh", "shahdara"):
        assert any(word in name for name in names), word
    assert len({p["id"] for p in catalog["places"]}) == len(catalog["places"])
    assert ok(client.get("locations"))["data"]["areas"][0]["areaId"] == AREA_ID


@pytest.mark.parametrize(
    "area",
    [
        "../bad",
        "delhi-00000-00000",
        "delhi-77035-28460",
        "delhi-77390-28550",
        "a",
        "delhi-77200-28600&areaId=connaught-place",
    ],
)
def test_no_silent_cp_fallback(client, area):
    for path in ("locations", "geography/buildings", "geography/network"):
        assert client.get(f"{path}?areaId={area}").status_code == 422


def test_distinct_studies_and_geo_isolation(client):
    ids = ["delhi-77070-28592", "delhi-77239-28612", AREA_ID]

    def load(area):
        return ok(client.get("locations", params={"areaId": area}))["data"]["areas"][0]

    with ThreadPoolExecutor(max_workers=3) as pool:
        areas = list(pool.map(load, ids))
    assert [a["areaId"] for a in areas] == ids
    assert len({a["datasetVersion"] for a in areas}) == 3

    def position(area):
        scene = {
            k: area["demo"][k]
            for k in ("areaId", "datasetVersion", "zone", "departure", "edits", "weather")
        }
        r = ok(client.post("solar/position", json=scene))
        assert r["meta"]["datasetVersion"] == area["datasetVersion"]
        return r["data"]["elevationDeg"]

    with ThreadPoolExecutor(max_workers=3) as pool:
        suns = list(pool.map(position, areas * 2))
    assert suns[:3] == suns[3:] and len(set(suns)) == 3
    assert ok(client.get("locations"))["data"]["areas"] == [areas[-1]]
