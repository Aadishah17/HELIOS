"""Verification must reject misleading trace, hosting, origin and ownership evidence."""

import base64
import io
import json
import secrets
import tempfile
import unittest
import uuid
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import release
import requests
import smoke
from test_release import example

ORIGIN = "https://web.example"
API = "https://api.example"


def response(status, body=None, **headers):
    result = requests.Response()
    result.status_code = status
    result.headers.update(headers)
    result._content = json.dumps(body).encode()
    return result


def trace_page(identifier):
    entry = {
        "route": "/api/v1/routes/compare",
        "status": 200,
        "source": "aws",
        "calculationId": identifier,
        "durationMs": 21.5,
        "cacheHit": False,
    }
    return {
        "events": [
            {"message": "[INFO]\t" + json.dumps(entry)},
            {"message": "REPORT RequestId: " + identifier},
        ]
    }


class Verification(unittest.TestCase):
    def setUp(self):
        self.probe = smoke.Probe(API + "/api/v1", ORIGIN)
        self.addCleanup(self.probe.session.close)
        self.enterContext(patch("smoke.time.sleep"))
        self.http = self.enterContext(patch.object(self.probe.session, "request"))

    def test_real_trace_requires_matching_runtime_and_app(self):
        logs = Mock()
        identifier = str(uuid.uuid4())
        logs.get_paginator.return_value.paginate.return_value = [trace_page(identifier)]
        evidence = smoke.trace(logs, "group", identifier)
        self.assertTrue(evidence["lambdaReport"])
        self.assertNotIn("message", evidence)
        with self.assertRaises(SystemExit):
            smoke.trace(logs, "group", "untrusted filter")
        with (
            patch("smoke.time.monotonic", side_effect=[0, 1, 130]),
            self.assertRaises(SystemExit),
        ):
            smoke.trace(logs, "group", str(uuid.uuid4()))

    def test_cors(self):
        valid = response(204, **{"Access-Control-Allow-Origin": ORIGIN})
        self.http.side_effect = [valid, response(403)]
        self.probe.cors()
        self.http.side_effect = [
            valid,
            response(204, **{"Access-Control-Allow-Origin": "*"}),
        ]
        with self.assertRaises(SystemExit):
            self.probe.cors()

    def test_api_identity_and_errors(self):
        data = example("aws")
        headers = {
            "Access-Control-Allow-Origin": ORIGIN,
            "X-Calculation-ID": data["meta"]["calculationId"],
        }
        self.http.side_effect = [
            response(200, data, **headers),
            response(422, {"error": {"code": "INVALID"}}, **headers),
            response(204, **headers),
            response(200, example("local"), **headers),
            response(302, **headers),
            requests.ConnectionError("sensitive"),
        ]
        self.assertEqual(self.probe.api("POST", "/routes/compare"), data)
        self.assertEqual(self.probe.api("POST", "/routes/compare", expected=(422,)), {})
        self.assertEqual(
            self.probe.api("DELETE", "/scenarios/id", owner="test", expected=(204,)), {}
        )
        self.assertFalse(self.http.call_args.kwargs["allow_redirects"])
        for _ in range(3):
            with self.assertRaises(SystemExit) as failure:
                self.probe.api("GET", "/health")
            self.assertNotIn("sensitive", str(failure.exception))

    def test_unsigned_hosting_keeps_well_known_outside_spa(self):
        index = response(
            200,
            "html",
            **{
                "Content-Type": "text/html",
                "Content-Security-Policy": "connect-src " + API,
            },
        )
        worker = response(
            200,
            **{"Content-Type": "application/javascript", "Cache-Control": "no-cache"},
        )
        manifest = response(
            200, {"icons": [{}]}, **{"Content-Type": "application/manifest+json"}
        )
        notices = response(
            200, "OpenStreetMap contributors react@19", **{"Content-Type": "text/plain"}
        )
        self.http.side_effect = [index, index, worker, manifest, notices, response(404)]
        self.probe.hosting(API, [])
        self.http.side_effect = [index, index, worker, manifest, notices, index]
        with self.assertRaises(SystemExit):
            self.probe.hosting(API, [])
        self.http.side_effect = [index, index, worker, manifest, index]
        with self.assertRaisesRegex(SystemExit, "notices"):
            self.probe.hosting(API, [])

    def test_owner_session_cleans_up_on_failure(self):
        area = {"inspection": [0, 0], "center": [0, 0]}
        token = secrets.token_urlsafe(32)
        snapshot = {"id": "id", "winterverse": {"simulated": True}}
        created = {
            "data": {"snapshot": snapshot, "ownerKey": secrets.token_urlsafe(32)}
        }
        share = {
            "data": {"shareId": "id", "token": token, "url": ORIGIN + "/share#" + token}
        }
        with patch.object(self.probe, "api") as api:
            api.side_effect = [
                created,
                {},
                {"data": snapshot},
                share,
                {"data": {"id": "changed"}},
                {},
            ]
            with self.assertRaises(SystemExit):
                self.probe.scenario({}, area)
            self.assertEqual(api.call_args.args, ("DELETE", "/scenarios/id"))
            api.side_effect = [
                created,
                {},
                {"data": snapshot},
                share,
                {"data": snapshot},
                {},
                {},
                {},
                {},
            ]
            self.probe.scenario({}, area)
            self.assertEqual(api.call_args.args, ("GET", "/scenarios/id"))

    def test_end_to_end_aggregation(self):
        target = Mock()
        target.outputs.side_effect = [
            {
                "ApiBaseUrl": API + "/api/v1",
                "ApiOrigin": API,
                "CalculationLogGroup": "group",
                "DatasetKey": "file",
            },
            {"DatasetBucket": "bucket", "WebOrigin": ORIGIN},
        ]
        route = json.loads(release.GOLDEN.read_text(encoding="utf-8"))
        local = release.summary(route, "local")
        local["goldenMaxAbsoluteDifference"] = release.fixture_error(route)
        route["meta"].update(source="aws", calculationId=str(uuid.uuid4()))
        evidence_client = target.session.client.return_value
        evidence_client.get_public_access_block.return_value = {
            "PublicAccessBlockConfiguration": {k: True for k in range(4)}
        }
        digest = release.dataset()[1]
        evidence_client.head_object.return_value = {
            "ChecksumSHA256": base64.b64encode(bytes.fromhex(digest))
        }
        evidence_client.get_paginator.return_value.paginate.return_value = [
            trace_page(route["meta"]["calculationId"])
        ]
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(release, "BUILD", Path(temp)),
            patch.object(smoke, "Probe") as factory,
            redirect_stdout(io.StringIO()),
        ):
            (Path(temp) / "sam-local.json").write_text(json.dumps(local))
            factory.return_value.api.side_effect = [
                {},
                {"data": {"areas": [{}]}},
                route,
                json.loads(
                    (release.ROOT / "contracts/fixtures/cold-wave.json").read_text(
                        encoding="utf-8"
                    )
                ),
            ]
            smoke.verify(target, Namespace(hosting=True, fingerprint=[], trace=None))
            result = json.loads((Path(temp) / "aws-verification.json").read_text())
        self.assertTrue(result["hostingChecked"])
        self.assertFalse(result["appLinksChecked"])
        self.assertTrue(result["probeTrace"]["lambdaReport"])
        self.assertNotIn("clientTraces", result)
        self.assertNotIn("token", json.dumps(result).lower())
