"""No real cloud clients, production data stores or credentials in tests."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from helios.district import district
from helios.main import app

ROOT = Path(__file__).resolve().parents[2]
BASE = "/api/v1"


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    monkeypatch.setenv("HELIOS_DB_PATH", str(tmp_path / "helios.sqlite"))
    monkeypatch.setenv("HELIOS_MODE", "local")
    monkeypatch.setenv("HELIOS_WEB_URL", "https://helios.example")
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-south-1")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("AWS_SAM_LOCAL", raising=False)
    # Prevent user-defined endpoints and role configuration from influencing Moto.
    for key in (
        "AWS_ENDPOINT_URL",
        "AWS_ENDPOINT_URL_DYNAMODB",
        "AWS_ENDPOINT_URL_S3",
        "AWS_ROLE_ARN",
        "AWS_WEB_IDENTITY_TOKEN_FILE",
    ):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def client():
    with TestClient(app, base_url="http://testserver" + BASE + "/") as conn:
        yield conn


@pytest.fixture
def walk():
    return json.loads((ROOT / "contracts/walk.json").read_bytes())


@pytest.fixture
def snapshot(walk):
    area = district().area
    return dict(
        walk=walk,
        point=list(area.inspection),
        layer="route",
        lens=None,
        camera=dict(center=list(area.center), zoom=16, pitch=49, bearing=15),
    )


@pytest.fixture
def lens_reference():
    return json.loads((ROOT / "contracts/lens-reference.json").read_bytes())
