"""Verify owner and read capabilities over HTTP and both persistence adapters."""

import json
import logging
import os
import secrets
import sqlite3
from datetime import timedelta
from pathlib import Path

import boto3
import pytest
from helios import scenarios
from helios.district import district
from helios.storage import Dynamo, Sqlite
from moto import mock_aws


@pytest.fixture(params=["sqlite", "dynamo"])
def adapter(request, monkeypatch):
    if request.param == "sqlite":
        yield None
        return
    with mock_aws():
        conn = boto3.client("dynamodb")
        table = "helios-test"
        conn.create_table(
            TableName=table,
            BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"}],
        )
        monkeypatch.setenv("HELIOS_TABLE", table)
        monkeypatch.setattr(scenarios, "store", lambda: Dynamo(table))
        yield conn


def save(client, body):
    response = client.post("scenarios", json=body)
    assert response.status_code == 201, response.json().get("error")
    data = response.json()["data"]
    capability = data.pop("ownerKey")
    assert len(capability) == 43
    return data["snapshot"], {"Authorization": "Bearer " + capability}


def share(client, key, auth, consent=False):
    resp = client.post(
        f"scenarios/{key}/shares", headers=auth, json=dict(ttlMinutes=4, includeLocation=consent)
    )
    assert resp.status_code == 201, resp.json().get("error")
    return resp.json()["data"]


def resolve(client, link):
    return client.post("shares/resolve", json={"token": link["token"]})


def test_immutable_round_trip_and_revoke(adapter, snapshot, client, caplog):
    caplog.set_level(logging.INFO, logger="helios")
    snapshot["walk"]["edits"] = [district().area.parcel.model_dump(mode="json")]
    saved, auth = save(client, snapshot)
    assert saved["winterverse"]["simulated"] is True
    assert saved["scenario"] == {**snapshot, "winter": saved["winterverse"]["settings"]}
    assert (
        saved["comparison"] == client.post("routes/compare", json=snapshot["walk"]).json()["data"]
    )
    path = "scenarios/" + saved["id"]
    assert client.get(path, headers=auth).json()["data"] == saved
    link = share(client, saved["id"], auth)
    assert link["url"] == "https://helios.example/share#" + link["token"]
    assert len(link["token"]) == 43
    owner = auth["Authorization"].split()[1]
    assert owner not in json.dumps(link)
    stored = (
        repr(adapter.scan(TableName="helios-test"))
        if adapter
        else repr(Path(os.environ["HELIOS_DB_PATH"]).read_bytes())
    )
    assert all(secret not in stored + caplog.text for secret in (owner, link["token"]))
    read = resolve(client, link)
    assert read.json()["data"] == saved
    assert not any(secret in read.text for secret in (owner, link["token"]))
    wrong = {"Authorization": "Bearer " + link["token"]}
    assert client.get(path).status_code == 401
    assert client.get(path, headers=wrong).status_code == 403
    assert client.post(path + "/shares", json={}, headers=wrong).status_code == 403
    assert client.delete(path, headers=wrong).status_code == 403
    revoke = f"shares/{link['shareId']}"
    assert client.delete(revoke, headers=wrong).status_code == 403
    assert client.delete(revoke, headers=auth).status_code == 204
    assert resolve(client, link).status_code in (404, 410)
    second = share(client, saved["id"], auth)
    assert second["token"] != link["token"]
    assert client.delete(path, headers=auth).status_code == 204
    assert client.get(path, headers=auth).status_code == 404
    assert resolve(client, second).status_code in (404, 410)


def test_expiry_does_not_rely_on_ttl_sweeper(adapter, snapshot, client, monkeypatch):
    now = scenarios.now()
    monkeypatch.setattr(scenarios, "now", lambda: now)
    stored, auth = save(client, snapshot)
    link = share(client, stored["id"], auth)
    now = now + timedelta(minutes=4)
    assert resolve(client, link).status_code == 410
    assert client.get("scenarios/" + stored["id"], headers=auth).status_code == 200
    now = now + timedelta(days=7)
    assert client.get("scenarios/" + stored["id"], headers=auth).status_code == 410


def test_lens_is_independently_verified(snapshot, client, lens_reference):
    candidate = client.post("lens/estimate", json=lens_reference).json()["data"]["candidates"][0]
    snapshot["lens"] = {"input": lens_reference, "candidate": candidate}
    snapshot["walk"]["departure"] = candidate["time"]
    saved, auth = save(client, snapshot)
    link = share(client, saved["id"], auth)
    recovered = resolve(client, link).json()["data"]["scenario"]
    assert (
        recovered["lens"]["candidate"] == candidate
        and recovered["walk"]["departure"] == candidate["time"]
    )
    candidate["shadowBearingDeg"] = 100
    assert client.post("scenarios", json=snapshot).status_code == 422


def test_consent_is_enforced_on_server(snapshot, client):
    snapshot["walk"]["origin"][0] += 0.00001
    saved, auth = save(client, snapshot)
    path = "scenarios/" + saved["id"] + "/shares"
    assert client.post(path, json={}, headers=auth).status_code == 422
    assert client.post(path, json={"ttlMinutes": 1441}, headers=auth).status_code == 422
    assert resolve(client, share(client, saved["id"], auth, True)).status_code == 200
    snapshot["walk"]["origin"] = list(district().area.demo.origin)
    snapshot["point"][1] += 0.00001
    saved, auth = save(client, snapshot)
    assert (
        client.post("scenarios/" + saved["id"] + "/shares", json={}, headers=auth).status_code
        == 422
    )


def test_bad_snapshot_or_token(snapshot, client):
    assert client.post("scenarios", json=dict(snapshot, comparison={})).status_code == 422
    assert client.post("scenarios", json=dict(snapshot, point=[0, 0])).status_code == 422
    assert client.post("shares/resolve", json={"token": "bad.format"}).status_code == 422
    assert (
        client.post("shares/resolve", json={"token": secrets.token_urlsafe(32)}).status_code == 404
    )
    snapshot["walk"]["datasetVersion"] = "stale"
    assert client.post("scenarios", json=snapshot).status_code == 409


def test_corruption_and_unsupported_model(snapshot, client, monkeypatch):
    saved, auth = save(client, snapshot)
    link = share(client, saved["id"], auth)
    with monkeypatch.context() as m:
        m.setattr(scenarios, "MODEL_VERSION", "different")
        assert resolve(client, link).status_code == 409
    with sqlite3.connect(os.environ["HELIOS_DB_PATH"]) as db:
        db.execute("UPDATE records SET payload=? WHERE pk LIKE 'SCENARIO#%'", (b"broken",))
    assert resolve(client, link).status_code == 503
    assert client.get("scenarios/" + saved["id"], headers=auth).status_code == 503


def test_newer_database_is_untouched(tmp_path):
    path = tmp_path / "version.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA user_version = 23")
    with pytest.raises(Exception, match="version"):
        Sqlite(path).get("SCENARIO#unknown")
