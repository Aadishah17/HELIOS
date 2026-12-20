"""Small synthetic OSM topologies with independent distance and connectivity checks."""

from __future__ import annotations

import math
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from itertools import pairwise
from pathlib import Path

import networkx as nx
import pytest
from helios import journeys
from helios.geo import PROJECT, UNPROJECT, Coord, make_geo, using_geo
from helios.models import Problem


def point(x: float, y: float) -> Coord:
    lon, lat = UNPROJECT.transform(x, y)
    return round(lon, 7), round(lat, 7)


def network(folder: Path, points: list[Coord], edges: list[tuple[int, int]]) -> Path:
    path = folder / "walk map #1.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute(
            "CREATE TABLE walk(a INTEGER,b INTEGER,ax INTEGER,ay INTEGER,bx INTEGER,by INTEGER)"
        )
        for a, b in edges:
            # Adjacent integers here would collide if ids were stored as floating-point.
            row = [2**54 + a, 2**54 + b, *(round(x * 1e7) for x in (*points[a], *points[b]))]
            db.execute("INSERT INTO walk VALUES(?,?,?,?,?,?)", row)
        db.commit()
    return path


def test_all_pairs_match_independent_shortest_paths(tmp_path):
    points = [
        point(-450, 20),
        point(-220, -100),
        point(100, 80),
        point(420, -10),
        point(-180, 600),
        point(300, -220),
        point(470, 320),
    ]
    edges = [(1, 0), (1, 2), (3, 2), (0, 4), (4, 3), (5, 1), (5, 3), (3, 6), (4, 6)]
    path = network(tmp_path, points, edges)
    reference = nx.Graph()
    for a, b in edges:
        length = math.dist(PROJECT.transform(*points[a]), PROJECT.transform(*points[b]))
        reference.add_edge(a, b, weight=length)

    for a, lengths in nx.all_pairs_dijkstra_path_length(reference):
        for b, length in lengths.items():
            if a == b:
                continue
            result = journeys.route(path, points[a], points[b], 1.25)
            assert set(result) == {
                "line",
                "distanceM",
                "durationSeconds",
                "originSnapM",
                "destinationSnapM",
            }
            line = result["line"]
            assert all(isinstance(p, list) for p in line)
            nodes = [points.index(tuple(p)) for p in line]
            assert (nodes[0], nodes[-1]) == (a, b)
            assert len(nodes) == len(set(nodes))
            assert all(reference.has_edge(u, v) for u, v in pairwise(nodes))
            assert result["distanceM"] == pytest.approx(length)
            assert result["durationSeconds"] == pytest.approx(length / 1.25)
            assert result["originSnapM"] == pytest.approx(0, abs=1e-8)
            assert result["destinationSnapM"] == pytest.approx(0, abs=1e-8)


def test_long_segment_and_partial_turn_ignore_off_network_gaps(tmp_path):
    points = [point(-500, 0), point(500, 0), point(500, 500)]
    path = network(tmp_path, points, [(0, 1), (1, 2)])
    start = point(-150, 55)
    straight = journeys.route(path, start, point(200, -67), 1.4)
    assert straight["distanceM"] == pytest.approx(350, abs=0.05)
    assert straight["originSnapM"] == pytest.approx(55, abs=0.05)
    assert straight["destinationSnapM"] == pytest.approx(67, abs=0.05)
    assert len(straight["line"]) == 2
    assert PROJECT.transform(*straight["line"][0]) == pytest.approx((-150, 0), abs=0.05)
    assert PROJECT.transform(*straight["line"][1]) == pytest.approx((200, 0), abs=0.05)

    with using_geo(make_geo("other", (77.10, 28.70))):
        turn = journeys.route(path, start, point(540, 300), 1)
    assert turn["distanceM"] == pytest.approx(950, abs=0.05)
    assert turn["line"][1:-1] == [list(points[1])]
    assert turn["destinationSnapM"] == pytest.approx(40, abs=0.05)


def test_partial_segments_can_make_the_farther_junction_optimal(tmp_path):
    # A rectangular block. The east end of the first street is nearer, but
    # leaving via the west saves 200 m once the final street is counted.
    points = [point(-500, 0), point(500, 0), point(500, 300), point(-500, 300)]
    path = network(tmp_path, points, [(0, 1), (1, 2), (2, 3), (3, 0)])
    start, end = point(300, -20), point(-400, 315)
    route = journeys.route(path, start, end, 1)
    assert route["line"][1:-1] == [list(points[0]), list(points[3])]
    assert route["distanceM"] == pytest.approx(1200, abs=0.05)
    reverse = journeys.route(path, end, start, 1)
    assert reverse["line"] == route["line"][::-1]
    assert reverse["distanceM"] == pytest.approx(route["distanceM"])


def test_nearest_common_component_beats_isolated_stubs_and_farther_road(tmp_path):
    points = [
        point(-500, 0),
        point(-490, 0),
        point(490, 0),
        point(500, 0),
        point(-500, -120),
        point(500, -120),
        point(-500, 42),
        point(500, 42),
    ]
    path = network(tmp_path, points, [(0, 1), (2, 3), (4, 5), (6, 7)])
    result = journeys.route(path, points[0], points[3], 1)
    assert result["originSnapM"] == pytest.approx(42, abs=0.05)
    assert result["destinationSnapM"] == pytest.approx(42, abs=0.05)
    assert result["distanceM"] == pytest.approx(1000, abs=0.05)
    assert all(abs(PROJECT.transform(*p)[1] - 42) < 0.05 for p in result["line"])
    assert journeys.route(path, points[0], points[1], 1)["distanceM"] == pytest.approx(10, abs=0.05)


def test_coincident_nodes_do_not_connect_an_overpass(tmp_path):
    points = [
        point(-500, 0),
        point(0, 0),
        point(500, 0),
        point(0, -500),
        point(0, 0),
        point(0, 500),
    ]
    path = network(tmp_path, points, [(0, 1), (1, 2), (3, 4), (4, 5)])
    with pytest.raises(Problem) as error:
        journeys.route(path, points[0], points[-1], 1)
    assert (error.value.code, error.value.status) == ("NO_ROUTE", 422)


def test_snap_limit_and_same_endpoint(tmp_path):
    points = [point(-500, 0), point(500, 0)]
    path = network(tmp_path, points, [(0, 1)])
    result = journeys.route(path, point(0, 199.9), points[1], 1)
    assert result["originSnapM"] == pytest.approx(199.9, abs=0.05)
    for a, b, code in [
        (point(0, 200.1), points[1], "NO_NEARBY_PATH"),
        (points[0], point(0, -200.1), "NO_NEARBY_PATH"),
        (point(20, 30), point(20, 30), "SAME_ENDPOINT"),
        (point(-550, 30), point(-550, -30), "SAME_ENDPOINT"),
    ]:
        with pytest.raises(Problem) as error:
            journeys.route(path, a, b, 1)
        assert (error.value.code, error.value.status) == (code, 422)


def test_cold_threads_share_one_graph_and_keep_searches_separate(tmp_path, monkeypatch):
    points = [point(-500, 0), point(0, 200), point(500, 0)]
    path = network(tmp_path, points, [(0, 1), (1, 2)])
    connect, opens = sqlite3.connect, []

    def spy(database, **kwargs):
        opens.append((database, kwargs))
        return connect(database, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", spy)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(
            pool.map(lambda speed: journeys.route(path, points[0], points[2], speed), [1, 2, 1, 2])
        )
    assert opens == [(path.resolve().as_uri() + "?mode=ro&immutable=1", {"uri": True})]
    assert results[0] == results[2] and results[1] == results[3]
    assert results[0]["durationSeconds"] == 2 * results[1]["durationSeconds"]
    results[0]["line"].clear()
    assert len(results[2]["line"]) == 3


def test_missing_or_invalid_map_fails_without_creating_a_file(tmp_path):
    start, end = point(0, 0), point(200, 100)
    path = tmp_path / "missing.db"
    with pytest.raises(Problem) as error:
        journeys.route(path, start, end, 1)
    assert (error.value.code, error.value.status) == ("DATA_UNAVAILABLE", 503)
    assert not path.exists()

    path = network(tmp_path, [start, end], [])
    for row in [None, (1, 1, 0, 0, 0, 0), (1, 2, 1, 2, 3, 4)]:
        if row:
            with closing(sqlite3.connect(path)) as db:
                db.execute("INSERT INTO walk VALUES(?,?,?,?,?,?)", row)
                db.commit()
        with pytest.raises(Problem) as error:
            journeys.route(path, start, end, 1)
        assert (error.value.code, error.value.status) == ("DATA_UNAVAILABLE", 503)
