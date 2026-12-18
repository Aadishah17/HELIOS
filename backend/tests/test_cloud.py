"""No live AWS credentials. Synthetic HTTP API v2 events plus Moto's S3 service."""

from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from pathlib import Path
from types import SimpleNamespace

import boto3
import pytest
from helios import district as maps
from helios.main import handler
from moto import mock_aws

ROOT = Path(__file__).resolve().parents[2]
REGION = "ap-south-1"


def invoke(path, body=None):
    path = "/api/v1/" + path
    method = "GET" if body is None else "POST"
    identifier = str(uuid.uuid4())
    event = {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": path,
        "rawQueryString": "",
        "headers": {"host": "helios.example", "content-type": "application/json"},
        "requestContext": {
            "requestId": str(uuid.uuid4()),
            "http": {
                "method": method,
                "path": path,
                "protocol": "HTTP/1.1",
                "sourceIp": "192.0.2.1",
            },
        },
        "body": json.dumps(body) if body is not None else "",
        "isBase64Encoded": False,
    }
    response = handler(event, SimpleNamespace(aws_request_id=identifier))
    assert response["headers"]["x-calculation-id"] == identifier
    result = json.loads(response["body"])
    if response["statusCode"] < 400:
        assert result["meta"]["calculationId"] == identifier
    else:
        assert result["error"]["requestId"] == identifier
    return response["statusCode"], result


def test_winter_walk_lambda_adapter(walk):
    status, result = invoke("routes/compare", {**walk, "winterWalk": {"weatherScenario": "fog"}})
    assert status == 200 and result["meta"]["source"] == "local"
    assert result["data"]["winterWalk"]["reasonCode"] == "FOG"
    assert result["data"]["recommended"] == "fastest"


@pytest.fixture
def storage(monkeypatch):
    with mock_aws():
        s3 = boto3.client("s3", region_name=REGION)
        manifest = json.loads((ROOT / "data/manifest.json").read_bytes())
        record = manifest["processed"]
        bucket = "helios-bounded-test"
        key = f"maps/{manifest['datasetVersion']}/area.json.gz"
        s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": REGION})
        blob = (ROOT / "data" / record["path"]).read_bytes()
        s3.put_object(Bucket=bucket, Key=key, Body=blob)
        assert all(
            "URI" not in grant["Grantee"]
            for grant in s3.get_object_acl(Bucket=bucket, Key=key)["Grants"]
        )
        monkeypatch.setenv("HELIOS_BUCKET", bucket)
        monkeypatch.setenv("HELIOS_DATA_KEY", key)
        monkeypatch.setenv("HELIOS_DATA_SHA256", record["sha256"])
        monkeypatch.setenv("HELIOS_MODE", "aws")
        monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "helios-test-function")
        maps.district.cache_clear()
        try:
            yield s3, bucket, key
        finally:
            maps.district.cache_clear()


def test_s3_warm_reuse_digest_recovery_and_source_detection(storage, monkeypatch, walk):
    s3, bucket, key = storage
    # This branch verifies the classification of synthetic inputs only. Never
    # treat a mock identifier as evidence from CloudWatch.
    monkeypatch.setenv("AWS_SAM_LOCAL", "true")
    code, local = invoke("routes/compare", walk)
    assert code == 200 and local["meta"]["source"] == "local"
    s3.delete_object(Bucket=bucket, Key=key)
    monkeypatch.delenv("AWS_SAM_LOCAL")
    code, simulated = invoke("routes/compare", walk)
    assert code == 200 and simulated["meta"]["source"] == "aws"
    assert simulated["data"] == local["data"] and simulated["meta"]["cacheHit"]
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME")
    assert invoke("health")[1]["meta"]["source"] == "local"
    maps.district.cache_clear()
    code, missing = invoke("health")
    assert code == 503 and missing["error"]["code"] == "DATA_UNAVAILABLE"
    bad = secrets.token_bytes(80)
    s3.put_object(Bucket=bucket, Key=key, Body=bad)
    code, corrupt = invoke("health")
    assert code == 503 and bucket not in json.dumps(corrupt)
    monkeypatch.setenv("HELIOS_DATA_SHA256", hashlib.sha256(bad).hexdigest())
    assert invoke("health")[0] == 503
    monkeypatch.setenv("HELIOS_MODE", "local")
    code, back = invoke("health")
    assert code == 200 and back["meta"]["source"] == "local"


def test_unavailable_dynamo_never_falls_back_to_local_records(
    storage, monkeypatch, snapshot, tmp_path
):
    monkeypatch.setenv("HELIOS_TABLE", "unavailable-table")
    code, result = invoke("scenarios", snapshot)
    assert code == 503
    assert result["error"]["code"] == "STORAGE_UNAVAILABLE"
    assert not (tmp_path / "helios.sqlite").exists()


def test_compression_limits(monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(maps, "MAX_COMPRESSED", 10)
        with pytest.raises(ValueError, match="size"):
            maps.load_data()
    with monkeypatch.context() as patch:
        patch.setattr(maps, "MAX_EXPANDED", 1000)
        with pytest.raises(ValueError, match="expanded"):
            maps.load_data()
