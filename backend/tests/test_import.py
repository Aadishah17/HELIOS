"""Pedestrian and provenance rules are validated independently of routing."""

import pytest

from scripts.import_area import allowed_node, height, walkable


@pytest.mark.parametrize(
    "tags,accepted",
    [
        ({"highway": "footway", "footway": "crossing"}, True),
        ({"highway": "footway", "access": "private"}, False),
        ({"highway": "service", "service": "driveway"}, False),
        ({"highway": "residential", "access": "customers"}, False),
        ({"highway": "path", "access": "private", "foot": "yes"}, True),
        ({"highway": "secondary", "foot": "yes"}, True),
        ({"highway": "secondary", "sidewalk": "separate"}, False),
        ({"highway": "footway", "indoor": "yes"}, False),
        ({"highway": "motorway"}, False),
        ({"highway": "residential", "foot": "no"}, False),
        ({"highway": "construction"}, False),
    ],
)
def test_access(tags: dict[str, str], accepted: bool) -> None:
    assert walkable(tags) is accepted


def test_nodes_and_heights() -> None:
    assert not allowed_node({"barrier": "gate", "access": "private"})
    assert not allowed_node({"barrier": "gate"})
    assert allowed_node({"barrier": "bollard"})
    assert allowed_node({"barrier": "gate", "foot": "designated"})
    assert height({"height": "12.5 m", "building:levels": "7"}) == (12.5, 7.0, "recorded")
    assert height({"building:levels": "2"}) == (6.4, 2.0, "levels")
    assert height({"building": "commercial", "height": "10000"})[2] == "category"
    assert height({"building": "yes", "height": "unknown"})[2] == "fallback"
