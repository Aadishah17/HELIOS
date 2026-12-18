"""Opt-in AWS verification. Only cloud.py verify invokes these live checks."""

from __future__ import annotations

import base64
import json
import re
import time
from typing import Any

import release
import requests


def check(passed: bool, message: str) -> None:
    if not passed:
        raise SystemExit(message)


def trace(logs: Any, group: str, identifier: str) -> dict[str, Any]:
    """Match the runtime and the HTTP log, retaining no raw CloudWatch events."""
    check(
        bool(re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", identifier)),
        "Expected a Lambda request UUID.",
    )
    since = int((time.time() - 1800) * 1000)
    deadline = time.monotonic() + 120
    runtime = False
    result = {}
    while time.monotonic() < deadline:
        pages = logs.get_paginator("filter_log_events").paginate(
            logGroupName=group,
            startTime=since,
            filterPattern=f'"{identifier}"',
        )
        for page in pages:
            for event in page["events"]:
                message = event["message"]
                if f"REPORT RequestId: {identifier}" in message:
                    runtime = True
                elif "calculationId" in message:
                    try:
                        data = json.loads(message[message.index("{") :])
                    except ValueError:
                        continue
                    if (
                        data["calculationId"] == identifier
                        and data["source"] == "aws"
                        and data["status"] == 200
                        and data["route"] == "/api/v1/routes/compare"
                    ):
                        result = {
                            k: data[k]
                            for k in ("calculationId", "durationMs", "cacheHit")
                        }
        if runtime and result:
            return {**result, "lambdaReport": True}
        time.sleep(5)
    raise SystemExit(
        "No matching Lambda REPORT and successful route log within the trace window."
    )


class Probe:
    def __init__(self, base: str, origin: str):
        self.base = base
        self.origin = origin
        self.session = requests.Session()
        self.session.trust_env = False

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        # Stay under the demo throttle. Never follow a redirect carrying capabilities.
        time.sleep(0.25)
        try:
            return self.session.request(
                method, url, timeout=(5, 35), allow_redirects=False, **kwargs
            )
        except requests.RequestException:
            raise SystemExit(
                "HTTPS request failed. Check service status and retry."
            ) from None

    def api(
        self,
        method: str,
        endpoint: str,
        payload: Any = None,
        *,
        expected: tuple[int, ...] = (200,),
        owner: str | None = None,
    ) -> dict[str, Any]:
        headers = {"Origin": self.origin}
        if owner:
            headers["Authorization"] = f"Bearer {owner}"
        response = self.request(
            method, self.base + endpoint, json=payload, headers=headers
        )
        check(
            response.status_code in expected,
            f"Unexpected HTTP {response.status_code} from API.",
        )
        check(
            response.headers.get("Access-Control-Allow-Origin") == self.origin,
            "Unexpected browser origin allowance.",
        )
        if response.status_code == 204:
            return {}
        data = response.json()
        if response.status_code >= 400:
            check(bool(data["error"]["code"]), "Missing structured error.")
            return {}
        check(data["meta"]["source"] == "aws", "Missing cloud execution marker.")
        check(
            response.headers.get("X-Calculation-ID") == data["meta"]["calculationId"],
            "Trace header and API envelope differ.",
        )
        return data

    def cors(self) -> None:
        for origin in [self.origin, "https://untrusted.invalid"]:
            response = self.request(
                "OPTIONS",
                self.base + "/routes/compare",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization,content-type",
                },
            )
            allowed = response.headers.get("Access-Control-Allow-Origin")
            if origin == self.origin:
                check(
                    response.status_code in {200, 204} and allowed == origin,
                    "Approved origin failed CORS preflight.",
                )
            else:
                check(
                    allowed not in {origin, "*"},
                    "Disallowed origin passed CORS preflight.",
                )

    def hosting(self, api: str, fingerprints: list[str]) -> None:
        root = self.request("GET", self.origin + "/")
        check(
            root.status_code == 200
            and "text/html" in root.headers.get("Content-Type", ""),
            "Hosting root did not serve the web app.",
        )
        check(
            api in root.headers.get("Content-Security-Policy", ""),
            "CSP missing the API origin.",
        )
        fallback = self.request("GET", self.origin + "/share")
        check(
            fallback.status_code == 200 and fallback.content == root.content,
            "Broken SPA rewrite.",
        )
        worker = self.request("GET", self.origin + "/sw.js")
        check(
            worker.status_code == 200
            and "javascript" in worker.headers.get("Content-Type", "")
            and "no-cache" in worker.headers.get("Cache-Control", ""),
            "Service worker is missing or incorrectly cached.",
        )
        manifest = self.request("GET", self.origin + "/manifest.webmanifest")
        check(
            manifest.status_code == 200
            and "application/manifest+json" in manifest.headers.get("Content-Type", "")
            and bool(manifest.json()["icons"]),
            "PWA manifest is missing or has the wrong type.",
        )
        notices = self.request("GET", self.origin + "/NOTICES.txt")
        check(
            notices.status_code == 200
            and "text/plain" in notices.headers.get("Content-Type", "")
            and release.notices_present(notices.content),
            "Missing or incorrectly served third-party notices.",
        )
        app_links = self.request("GET", self.origin + "/.well-known/assetlinks.json")
        if fingerprints:
            check(
                app_links.status_code == 200
                and "application/json" in app_links.headers.get("Content-Type", "")
                and app_links.json() == json.loads(release.asset_links(fingerprints)),
                "App Links file, content type or signing identity mismatch.",
            )
        else:
            check(
                app_links.status_code == 404,
                "Unsigned site must leave App Links unclaimed.",
            )

    def scenario(self, study: dict[str, Any], area: dict[str, Any]) -> None:
        payload = {
            **study,
            "layer": "twin",
            "lens": None,
            "camera": {"center": area["center"], "zoom": 16, "pitch": 30, "bearing": 0},
        }
        created = self.api("POST", "/scenarios", payload, expected=(201,))["data"]
        snapshot, owner = created["snapshot"], created["ownerKey"]
        path = "/scenarios/" + snapshot["id"]
        try:
            check(
                snapshot["winterverse"]["simulated"] is True,
                "Missing hourly study in the immutable save.",
            )
            self.api("GET", path, expected=(401, 403, 404))
            check(
                self.api("GET", path, owner=owner)["data"] == snapshot,
                "Owner read changed snapshot.",
            )
            share = self.api(
                "POST",
                path + "/shares",
                {"ttlMinutes": 5, "includeLocation": False},
                owner=owner,
                expected=(201,),
            )["data"]
            check(
                share["url"] == self.origin + "/share#" + share["token"],
                "Share URL is inconsistent with the approved origin.",
            )
            body = {"token": share["token"]}
            check(
                self.api("POST", "/shares/resolve", body)["data"] == snapshot,
                "Read-only snapshot differs from immutable save.",
            )
            self.api(
                "DELETE", "/shares/" + share["shareId"], owner=owner, expected=(204,)
            )
            self.api("POST", "/shares/resolve", body, expected=(404, 410))
        finally:
            self.api("DELETE", path, owner=owner, expected=(204,))
        self.api("GET", path, owner=owner, expected=(404, 410))


def verify(target: Any, args: Any) -> None:
    api = target.outputs(target.api)
    assets = target.outputs(target.assets)
    probe = Probe(api["ApiBaseUrl"], assets["WebOrigin"])
    fixture = json.loads(release.FIXTURE.read_text(encoding="utf-8"))
    local = json.loads((release.BUILD / "sam-local.json").read_text(encoding="utf-8"))
    check(
        local["source"] == "local" and local["datasetSha256"] == release.dataset()[1],
        "Rebuild and invoke this revision locally before verifying AWS.",
    )
    bucket = assets["DatasetBucket"]
    s3 = target.session.client("s3")
    block = s3.get_public_access_block(
        Bucket=bucket, ExpectedBucketOwner=target.account
    )
    check(
        sum(block["PublicAccessBlockConfiguration"].values()) == 4,
        "Public access block incomplete.",
    )
    head = s3.head_object(
        Bucket=bucket,
        Key=api["DatasetKey"],
        ExpectedBucketOwner=target.account,
        ChecksumMode="ENABLED",
    )
    check(
        base64.b64decode(head["ChecksumSHA256"]).hex() == local["datasetSha256"],
        "S3 and local dataset digests differ.",
    )
    probe.cors()
    probe.api("POST", "/routes/compare", {}, expected=(422,))
    area = probe.api("GET", "/locations")["data"]["areas"][0]
    route = probe.api("POST", "/routes/compare", fixture)
    result = release.summary(route, "aws")
    result["goldenMaxAbsoluteDifference"] = release.fixture_error(route)
    check(
        local["goldenMaxAbsoluteDifference"] <= 1e-7
        and local["modelVersion"] == result["modelVersion"],
        "Model or route results diverge.",
    )
    study = release.winter_input()
    winter = probe.api("POST", "/simulation/winterverse", study)["data"]
    check(
        winter["simulated"] is True
        and len(winter["scenario"]["hours"]) == 24
        and winter["scenario"]["totals"]["constrainedHours"] > 0,
        "Winter simulation failed.",
    )
    result["constrainedHours"] = winter["scenario"]["totals"]["constrainedHours"]
    release.verify_winter(
        {
            "winterModel": winter["modelVersion"],
            "winterRoute": winter["routeId"],
            "winterTotals": winter["scenario"]["totals"],
        }
    )
    probe.scenario(study, area)
    if args.hosting:
        probe.hosting(api["ApiOrigin"], args.fingerprint)
    logs = target.session.client("logs")
    result["probeTrace"] = trace(
        logs, api["CalculationLogGroup"], result["calculationId"]
    )
    if args.trace:
        check(
            len(set(args.trace)) == len(args.trace)
            and result["calculationId"] not in args.trace,
            "Provide distinct client request IDs.",
        )
        result["clientTraces"] = [
            trace(logs, api["CalculationLogGroup"], item) for item in args.trace
        ]
    result["hostingChecked"] = args.hosting
    result["appLinksChecked"] = bool(args.hosting and args.fingerprint)
    report = json.dumps(result, indent=2)
    (release.BUILD / "aws-verification.json").write_text(
        report + "\n", encoding="utf-8"
    )
    print(report)
