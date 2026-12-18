"""Winter Walk policy, real street geometry and strict second-based eligibility."""

import json
from pathlib import Path
from types import SimpleNamespace

import networkx as nx
import pytest
from helios.district import district
from helios.models import Walk, WinterWalk
from helios.routes import compare, options, winter_decision


@pytest.fixture
def winter(walk):
    return {**walk, "winterWalk": {}}


def test_real_walk_fixture(winter):
    fixture = json.loads((Path(__file__).parents[2] / "contracts/winter-walk.json").read_bytes())
    assert fixture["request"] == winter
    for case in fixture["cases"]:
        walk = Walk.model_validate(
            {
                **winter,
                "departure": winter["departure"][:11] + case["localTime"] + ":00+05:30",
                "winterWalk": {"weatherScenario": case["weatherScenario"]},
                "edits": [district().area.parcel] if case["demoTower"] else [],
            }
        )
        result = compare(walk)
        assert result.winter_walk.model_dump() == case["decision"]
        for route, expected in zip(result.routes[:2], case["routes"], strict=True):
            actual = route.model_dump()
            for key, value in expected.items():
                if isinstance(value, float):
                    assert actual[key] == pytest.approx(value, rel=0, abs=1e-6)
                else:
                    assert actual[key] == value


def test_inclusive_unrounded_limit(winter):
    graph = nx.Graph()
    for i, extra in enumerate([0, 180, 180.00000001, 180.4], start=1):
        graph.add_edge(0, i, distance=50)
        graph.add_edge(i, 5, distance=50 + extra)
    walk = Walk.model_validate(
        {**winter, "speedMps": 1, "detour": {"unit": "minutes", "value": 15}}
    )
    city = SimpleNamespace(graph=graph, snap=lambda p: 0 if p == walk.origin else 5)
    paths, limit, complete = options(city, walk)
    assert complete and limit == 180
    assert paths == [(0, 1, 5), (0, 2, 5)]
    assert all(len(path) == len(set(path)) for path in paths)
    tight = walk.model_copy(update={"detour": walk.detour.model_copy(update={"value": 2})})
    assert options(city, tight)[0] == [(0, 1, 5)]


def test_scenarios_cache_and_legacy(client, winter, walk):
    def fetch(payload):
        result = client.post("routes/compare", json=payload)
        assert result.status_code == 200
        return result.json()["data"]

    legacy = fetch(walk)
    assert "winterWalk" not in legacy
    clear = fetch(winter)
    fog_input = {**winter, "winterWalk": {"weatherScenario": "fog"}}
    fog = fetch(fog_input)
    assert clear == fetch({**winter, "winterWalk": {"weatherScenario": "clear"}})
    assert fog == fetch(fog_input)
    assert clear["routes"] == fog["routes"] == legacy["routes"]
    fast, sun = clear["routes"][:2]
    assert fast["id"] == "walk-705b7200d857e6fe"
    assert sun["id"] == "walk-4204a85daea0de61"
    assert sun["addedSeconds"] == sun["durationSeconds"] - fast["durationSeconds"] <= 180
    assert sun["gainedSunSeconds"] == sun["sunSeconds"] - fast["sunSeconds"] > 0
    for data, weather, choice, reason in [
        (clear, "clear", sun, "SUN_GAIN"),
        (fog, "fog", fast, "FOG"),
    ]:
        decision = data["winterWalk"]
        assert decision["weatherScenario"] == weather
        assert decision["fastestRouteId"] == fast["id"]
        assert decision["sunnierRouteId"] == sun["id"]
        assert decision["recommendedRouteId"] == choice["id"]
        assert data["recommended"] == choice["preference"]
        assert decision["reasonCode"] == reason and not decision["coverageWarnings"]
    assert client.post("routes/calculate", json=fog_input).json()["data"] == fast
    for invalid in ["rain", None, 0, True, {}]:
        assert (
            client.post(
                "routes/compare", json={**winter, "winterWalk": {"weatherScenario": invalid}}
            ).status_code
            == 422
        )


def test_twin_uses_same_instant_edits_and_policy(client, winter):
    area = district().area
    payload = {
        **winter,
        "winterWalk": {"weatherScenario": "fog"},
        "edits": [area.parcel.model_dump()],
    }

    def post(walk):
        return client.post("routes/compare", json=walk).json()["data"]

    twin = client.post(
        "simulation/compare", json={"walk": payload, "point": area.inspection}
    ).json()["data"]
    before, after = (twin[side]["comparison"] for side in ("before", "after"))
    assert after == post(payload)
    assert before == post({**payload, "edits": []})
    assert after["routes"][1] != before["routes"][1]
    assert after["recommended"] == "fastest"
    assert post({**payload, "departure": "2026-12-17T02:30:00Z"}) == after
    assert post({**payload, "departure": "2026-12-17T09:00:00+05:30"})["routes"] != after["routes"]


def test_fallbacks(winter):
    walk = Walk.model_validate(winter)
    dark = compare(walk.model_copy(update={"departure": walk.departure.replace(hour=22)}))
    assert dark.winter_walk.reason_code == "NIGHT" and dark.recommended == "fastest"
    assert len(dark.routes) == 1 and not dark.winter_walk.sunnier_route_id
    fast, sun = compare(walk).routes[:2]

    def decide(**updates):
        return winter_decision(WinterWalk(), [fast, sun.model_copy(update=updates)], 2, True, 180)

    assert decide(duration_seconds=fast.duration_seconds + 180).recommended_route_id == sun.id
    for result, code in [
        (decide(duration_seconds=fast.duration_seconds + 180.00001), "NO_ALTERNATIVE"),
        (decide(sun_seconds=fast.sun_seconds), "NO_GAIN"),
        (decide(id=fast.id), "SAME_PATH"),
        (winter_decision(WinterWalk(), [fast, sun], 1, True, 180), "NO_ALTERNATIVE"),
    ]:
        assert result.reason_code == code
        assert result.recommended_route_id == fast.id and result.sunnier_route_id is None
    for index in (0, 1):
        choices = [fast, sun]
        choices[index] = choices[index].model_copy(update={"unknown_seconds": 2})
        gap = winter_decision(WinterWalk(), choices, 2, False, 180)
        assert gap.reason_code == "INCOMPLETE" and gap.recommended_route_id == fast.id
        assert len(gap.coverage_warnings) == 2 and gap.sunnier_route_id == sun.id
