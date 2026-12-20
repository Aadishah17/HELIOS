"""Build-path tests use the repository dataset and never contact AWS."""

import io
import json
import os
import subprocess
import tempfile
import unittest
import uuid
import zipfile
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import release
import yaml
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def ephemeral_fingerprint():
    """Make a real in-memory parser fixture, discarded before any hosting build."""
    key = Ed25519PrivateKey.generate()
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "test.invalid")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .serial_number(x509.random_serial_number())
        .public_key(key.public_key())
        .not_valid_before(now)
        .not_valid_after(now + timedelta(minutes=5))
        .sign(key, None)
    )
    return certificate.fingerprint(hashes.SHA256()).hex(":")


def example(source="local"):
    version, _ = release.dataset()
    return {
        "meta": {
            "source": source,
            "datasetVersion": version,
            "modelVersion": "sample",
            "calculationId": str(uuid.uuid4()),
            "zone": "Asia/Kolkata",
            "generatedAt": "test",
        },
        "data": {
            "candidateCount": 2,
            "routes": [
                {
                    "id": "one",
                    "preference": "fastest",
                    "durationSeconds": 200,
                    "sunSeconds": 10,
                },
                {
                    "id": "two",
                    "preference": "sunniest",
                    "durationSeconds": 250,
                    "sunSeconds": 70,
                },
            ],
        },
    }


class Packaging(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name).resolve()
        self.build = self.work / "build"
        self.enterContext(patch.object(release, "BUILD", self.build))

    def test_local_protection(self):
        isolate = {
            "AWS_PROFILE": "private",
            "VITE_DEBUG": "private",
            "HELIOS_ALERT_EMAIL": "private",
        }
        with patch.dict(os.environ, isolate), patch("subprocess.run") as process:
            release.run("python", "-V")
            env = process.call_args.kwargs["env"]
            self.assertFalse(isolate.keys() & env.keys())
            self.assertEqual(env["AWS_SHARED_CREDENTIALS_FILE"], os.devnull)
        with self.assertRaises(SystemExit):
            release.run("missing-helios-compiler")

    def test_local_environment(self):
        release.prepare()
        body = json.loads((self.build / "event.json").read_text())
        variables = json.loads((self.build / "env.json").read_text())["ApiFunction"]
        self.assertEqual(body["version"], "2.0")
        self.assertEqual(body["requestContext"]["http"]["method"], "POST")
        self.assertEqual(
            json.loads(body["body"]), json.loads(release.FIXTURE.read_text())
        )
        self.assertEqual(variables["HELIOS_MODE"], "local")
        self.assertEqual(variables["HELIOS_DATA_SHA256"], release.dataset()[1])
        self.assertEqual(variables["HELIOS_BUCKET"], "")
        self.assertEqual(variables["HELIOS_TABLE"], "")

    def test_reject_tampered_dataset_and_mixed_versions(self):
        file = self.work / "bad"
        file.write_bytes(b"changed")
        with patch.object(release, "DOCUMENT", file), self.assertRaises(ValueError):
            release.dataset()
        file.write_text('{"datasetVersion":"wrong"}')
        with patch.object(release, "FIXTURE", file), self.assertRaises(ValueError):
            release.prepare()

    def test_build_context(self):
        template = release.stage(self.work)
        self.assertEqual(
            template.read_bytes(), (release.HERE / "template.yaml").read_bytes()
        )
        files = {
            p.relative_to(self.build / "context").as_posix()
            for p in (self.build / "context").rglob("*")
            if p.is_file()
        }
        self.assertIn("helios/main.py", files)
        expected = {
            "Dockerfile",
            "requirements.txt",
            "data/processed/area.json.gz",
            "data/manifest.json",
        }
        if (release.ROOT / "data/delhi").exists():
            expected.update({"data/delhi/manifest.json", "data/delhi/city.sqlite3"})
        backend = release.ROOT / "backend"
        expected.update(
            p.relative_to(backend).as_posix()
            for p in (backend / "helios").rglob("*.py")
        )
        self.assertSetEqual(files, expected)

    def test_build_discards_host_paths(self):
        def fake_sam(*args):
            self.assertIn("--use-buildkit", args)
            self.assertIn("ap-south-1", args)
            function = {
                "Properties": {"ImageUri": "local:built"},
                "Metadata": {
                    "DockerContext": str(self.work),
                    "SamResourceId": "ApiFunction",
                },
            }
            (self.build / "template.yaml").write_text(
                yaml.safe_dump({"Resources": {"ApiFunction": function}}),
                encoding="utf-8",
            )

        with (
            patch.object(release, "SAM_DIR", self.build),
            patch.object(release, "run", fake_sam),
        ):
            release.build()
        built = (self.build / "template.yaml").read_text(encoding="utf-8")
        self.assertNotIn(str(self.work), built)
        self.assertIn("ImageUri: local:built", built)

    def test_evidence_only_contains_aggregates(self):
        payload = json.loads(release.GOLDEN.read_text(encoding="utf-8"))
        payload["data"]["ownerKey"] = "must stay out of reports"
        result = {"statusCode": 200, "body": json.dumps(payload)}
        output = io.StringIO()
        with patch.object(release, "run") as run, redirect_stdout(output):
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(result))
            release.invoke()
        self.assertNotIn("ownerKey", output.getvalue())
        self.assertLessEqual(json.loads(output.getvalue())["extraSeconds"], 180)
        self.assertIn("routesSha256", json.loads(output.getvalue()))

    def test_reference_allows_roundoff_but_rejects_changed_geometry_and_ids(self):
        result = json.loads(release.GOLDEN.read_text(encoding="utf-8"))
        route = result["data"]["routes"][0]
        route["durationSeconds"] += 1e-9
        self.assertLess(release.fixture_error(result), 1e-7)
        route["geometry"]["coordinates"][0][0] += 0.001
        with self.assertRaises(ValueError):
            release.fixture_error(result)
        result = json.loads(release.GOLDEN.read_text(encoding="utf-8"))
        result["data"]["routes"][0]["id"] = "invalid"
        with self.assertRaises(ValueError):
            release.fixture_error(result)

    def test_suite_requires_isolation_and_linux_amd64(self):
        release.prepare()
        baseline = release.summary(example(), "local")
        (self.build / "sam-local.json").write_text(json.dumps(baseline))
        template = {
            "Resources": {"ApiFunction": {"Properties": {"ImageUri": "unit:built"}}}
        }
        (self.build / "template.yaml").write_text(yaml.safe_dump(template))
        with (
            patch.object(release, "SAM_DIR", self.build),
            patch.object(release, "run") as run,
            redirect_stdout(io.StringIO()),
        ):
            cold = json.loads(
                (release.ROOT / "contracts/fixtures/cold-wave.json").read_text(
                    encoding="utf-8"
                )
            )["data"]
            result = {
                "source": "local",
                "architecture": "x86_64",
                "requests": 30,
                "winterTotals": cold["scenario"]["totals"],
                "winterRoute": cold["routeId"],
                "winterModel": cold["modelVersion"],
            }
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(result))
            release.suite()
            args = run.call_args.args
            self.assertEqual(args[args.index("--network") + 1], "none")
            self.assertEqual(args[args.index("--user") + 1], "10001:10001")
            self.assertIn("--read-only", args)
            self.assertIn("--pull=never", args)
            self.assertIn("HELIOS_MODE=local", args)
            self.assertNotIn("HELIOS_MODE=aws", args)
            self.assertIn("unit:built", args)
            result["winterTotals"]["constrainedHours"] += 1
            with self.assertRaises(ValueError):
                release.verify_winter(result)
            result["architecture"] = "aarch64"
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(result))
            with self.assertRaises(ValueError):
                release.suite()

    def test_check_targets_regions_and_unittests(self):
        with patch.object(release, "run") as run:
            release.check()
        calls = [item.args for item in run.call_args_list]
        self.assertIn("--lint", calls[1])
        self.assertIn("ap-south-1", calls[2])
        self.assertIn("us-east-1", calls[3])
        self.assertIn("unittest", calls[4])

    def test_reject_invalid_evidence(self):
        response = example()
        with self.assertRaises(ValueError):
            release.summary(response, "aws")
        response["data"]["routes"][1]["durationSeconds"] = 381
        with self.assertRaises(ValueError):
            release.summary(response, "local")
        with patch.object(release, "run") as run, self.assertRaises(SystemExit):
            run.return_value = subprocess.CompletedProcess([], 0, '{"statusCode":503}')
            release.invoke()

    def test_web_environment_and_archive(self):
        root = self.work / "checkout"
        for folder in ["web", "contracts"]:
            (root / folder).mkdir(parents=True)
        (root / "web/.env.local").write_text("private")
        (root / "web/node_modules").mkdir()
        notices = "OpenStreetMap contributors"

        def fake_npm(*args, cwd, env=None):
            self.assertNotEqual(cwd, root / "web")
            self.assertFalse((cwd / ".env.local").exists())
            if args[-1] == "ci":
                self.assertFalse((cwd / "node_modules").exists())
            if args[-1] == "build":
                self.assertEqual(
                    env,
                    {
                        "VITE_API_BASE_URL": "https://api.example/api/v1",
                        "VITE_WEB_URL": "https://web.example",
                    },
                )
                (cwd / "dist/.vite").mkdir(parents=True)
                (cwd / "dist/.vite/manifest.json").write_text("{}")
                (cwd / "dist/index.html").write_text("index")
                (cwd / "dist/app.js").write_text(json.dumps(env))
                (cwd / "dist/manifest.webmanifest").write_text(
                    '{"icons":[{"src":"/icon.png"}]}'
                )
                (cwd / "dist/icon.png").write_bytes(b"fixture")
                (cwd / "dist/sw.js").write_text('const shell=["/NOTICES.txt"]')
                (cwd / "dist/NOTICES.txt").write_text(notices)
                (cwd / "dist/chunk.js.map").write_text("debug")

        with (
            patch.object(release, "ROOT", root),
            patch.object(release, "run", fake_npm),
            redirect_stdout(io.StringIO()),
        ):
            with self.assertRaisesRegex(ValueError, "notices"):
                release.web("https://api.example", "https://web.example", [])
            notices += "\nreact@19"
            package = release.web("https://api.example", "https://web.example", [])
        with zipfile.ZipFile(package) as bundle:
            self.assertCountEqual(
                bundle.namelist(),
                [
                    "app.js",
                    "icon.png",
                    "index.html",
                    "manifest.webmanifest",
                    "sw.js",
                    "NOTICES.txt",
                ],
            )
        with self.assertRaises(ValueError):
            release.web("http://localhost", "https://web.example", [])

    def test_asset_links_require_certificate(self):
        fingerprint = ephemeral_fingerprint()
        doc = json.loads(release.asset_links([fingerprint, fingerprint.upper()]))
        self.assertEqual(doc[0]["target"]["package_name"], "dev.helios.walk")
        self.assertEqual(
            doc[0]["target"]["sha256_cert_fingerprints"], [fingerprint.upper()]
        )
        for invalid in [[], [""], ["placeholder"], [fingerprint[:-1]]]:
            with self.assertRaises(ValueError):
                release.asset_links(invalid)

    def test_web_zip_private_files_and_determinism(self):
        dist = self.work / "dist"
        archive = self.work / "archive.zip"
        dist.mkdir()
        with self.assertRaises(ValueError):
            release.zip_web(dist, archive, [])
        (dist / "index.html").write_text("ok")
        fingerprints = [ephemeral_fingerprint()]
        release.zip_web(dist, archive, fingerprints)
        with zipfile.ZipFile(archive) as zipped:
            self.assertEqual(
                zipped.read(".well-known/assetlinks.json"),
                release.asset_links(fingerprints),
            )
        first = archive.read_bytes()
        release.zip_web(dist, archive, fingerprints)
        self.assertEqual(first, archive.read_bytes())
        for name in [".env", "id.pem", "demo.keystore", "debug.log"]:
            (dist / name).write_text("private")
            with self.assertRaises(ValueError):
                release.zip_web(dist, archive, [])
            (dist / name).unlink()
