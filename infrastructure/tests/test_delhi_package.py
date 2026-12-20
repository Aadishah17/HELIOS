"""Offline coverage for the two reviewed Delhi image inputs."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import ANY, Mock, call, patch

import image_checks
import release


class DelhiPackage(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.work = Path(scratch.name).resolve()
        self.root = self.work / "checkout"
        self.city = self.root / "data/delhi"
        self.city.mkdir(parents=True)
        self.backend = self.root / "backend/helios"
        self.backend.mkdir(parents=True)
        (self.backend / "delhi.py").write_text("# test")
        (self.backend / "journeys.py").write_text("# test")
        (self.backend.parent / "requirements.txt").write_text("")
        (self.root / "data/manifest.json").write_text("{}")
        self.database = self.city / "city.sqlite3"
        self.database.write_bytes(b"fixture")
        self.metadata = {
            "file": self.database.name,
            "version": "delhi-test-1",
            "bytes": self.database.stat().st_size,
            "sha256": hashlib.sha256(self.database.read_bytes()).hexdigest(),
        }
        self.manifest = self.city / "manifest.json"
        self.manifest.write_text(json.dumps(self.metadata))
        self.enterContext(patch.object(release, "ROOT", self.root))

    def test_only_reviewed_sources_and_data_are_staged(self):
        for name in ["city.sqlite3-wal", "city.sqlite3-shm", ".env", "other.db"]:
            (self.city / name).write_bytes(b"ignore")
        (self.backend / "personal.log").write_bytes(b"ignore")
        release.stage(self.work)
        context = self.work / "build/context"
        files = {
            p.relative_to(context).as_posix() for p in context.rglob("*") if p.is_file()
        }
        self.assertSetEqual(
            files,
            {
                "Dockerfile",
                "requirements.txt",
                "data/processed/area.json.gz",
                "data/manifest.json",
                "data/delhi/manifest.json",
                "data/delhi/city.sqlite3",
                "helios/delhi.py",
                "helios/journeys.py",
            },
        )
        for source in [self.database, self.manifest]:
            self.assertEqual(
                (context / "data/delhi" / source.name).read_bytes(), source.read_bytes()
            )

    def test_invalid_manifest_never_selects_an_arbitrary_file(self):
        for key, value in [
            ("file", "../other.db"),
            ("version", "../wrong"),
            ("version", None),
            ("bytes", True),
            ("bytes", 0),
            ("sha256", "malformed"),
        ]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.manifest.write_text(json.dumps({**self.metadata, key: value}))
                release.delhi_identity(self.city)
        self.manifest.write_text("[]")
        with self.assertRaises(ValueError):
            release.delhi_identity(self.city)

    def test_fail_closed_on_changed_or_missing_input(self):
        for index, contents in enumerate([b"different", b"changed", None]):
            with (
                self.subTest(index=index),
                self.assertRaisesRegex(ValueError, "delhi|Delhi"),
            ):
                target = self.work / str(index)
                target.mkdir()
                if contents is None:
                    self.database.unlink()
                else:
                    self.database.write_bytes(contents)
                release.stage(target)
        self.manifest.unlink()
        with self.assertRaisesRegex(ValueError, "delhi|Delhi"):
            release.stage(self.work)

    def test_cp_only_checkout_is_still_supported(self):
        self.database.unlink()
        self.manifest.unlink()
        self.city.rmdir()
        (self.backend / "delhi.py").unlink()
        release.stage(self.work)
        self.assertTrue(
            (self.work / "build/context/data/processed/area.json.gz").is_file()
        )
        self.assertFalse((self.work / "build/context/data/delhi").exists())

    def test_missing_city_data_cannot_silently_disable_new_service(self):
        self.database.unlink()
        self.manifest.unlink()
        self.city.rmdir()
        with self.assertRaisesRegex(ValueError, "delhi"):
            release.stage(self.work)

    def test_image_checks_match_host_dataset_and_exercise_city_selection(self):
        expected = release.delhi_identity(self.city)
        version = self.metadata["version"]
        area_id = "delhi-77239-28612"
        request = Mock(
            side_effect=[
                {"version": version, "places": [{}], "boundary": [[]]},
                {"areas": [{"areaId": area_id}]},
                {"line": [[], [], []], "distanceM": 100, "durationSeconds": 80},
            ]
        )
        report = image_checks.check_delhi(self.city, expected, request)
        self.assertEqual(report, {**expected, "places": 1})
        self.assertEqual(
            request.call_args_list,
            [
                call("GET", "/geography/delhi", version=version),
                call("GET", "/locations", area_id=area_id),
                call("POST", "/routes/delhi", ANY, version=version),
            ],
        )

    def test_image_checks_reject_wrong_city_and_degenerate_route(self):
        expected = release.delhi_identity(self.city)
        index = {"version": expected["version"], "places": [{}], "boundary": [[]]}
        selected = {"areas": [{"areaId": "delhi-77239-28612"}]}
        route = {"line": [[], [], []], "distanceM": 100, "durationSeconds": 80}
        for invalid in [
            [{**index, "version": "other"}],
            [index, {"areas": [{"areaId": "connaught-place"}]}],
            [index, selected, {**route, "line": [[], []]}],
            [index, selected, {**route, "distanceM": 0}],
            [index, selected, {**route, "durationSeconds": -1}],
        ]:
            with (
                self.subTest(invalid=invalid),
                self.assertRaisesRegex(SystemExit, "Delhi"),
            ):
                image_checks.check_delhi(self.city, expected, Mock(side_effect=invalid))

    def test_image_checks_reject_a_different_build_before_serving_requests(self):
        expected = release.delhi_identity(self.city)
        request = Mock()
        for key, value in [
            ("bytes", 1),
            ("sha256", "0" * 64),
            ("manifestSha256", "0" * 64),
        ]:
            with self.subTest(key=key), self.assertRaisesRegex(SystemExit, "Delhi"):
                image_checks.check_delhi(self.city, {**expected, key: value}, request)
        request.assert_not_called()
