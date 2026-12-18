"""Archive integrity tests. Small fake layers never run and no registry is contacted."""

import hashlib
import json
import secrets
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import oci
import release
import yaml


class Archive(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.cache = self.root / "cache"
        self.cache.mkdir()
        self.enterContext(patch.object(release, "BUILD", self.root / "artifacts"))

    def test_verified_anonymous_download(self):
        expected = "sha256:" + hashlib.sha256(b"layer").hexdigest()
        base = oci.PublicBase(self.cache)
        auth = MagicMock()
        auth.json.return_value = {"token": secrets.token_urlsafe()}
        source = MagicMock()
        source.__enter__.return_value.iter_content.return_value = [b"layer"]
        with patch.object(base.session, "get", side_effect=[auth, source]) as get:
            file = base.fetch(expected, manifest=True)
            self.assertEqual(file.read_bytes(), b"layer")
            self.assertEqual(file, base.fetch(expected))
            self.assertEqual(get.call_count, 2)
            self.assertIn("/v2/lambda/python/manifests/", get.call_args.args[0])
            file.write_bytes(b"modified")
            with self.assertRaises(ValueError):
                base.fetch(expected)
        for name in ["../other", "sha256:not-an-address"]:
            with self.assertRaises(ValueError):
                base.fetch(name)

    def test_invalid_download_never_enters_cache(self):
        expected = "sha256:" + hashlib.sha256(b"valid").hexdigest()
        base = oci.PublicBase(self.cache)
        source = MagicMock()
        source.__enter__.return_value.iter_content.return_value = [b"wrong"]
        with (
            patch.object(base.session, "get", return_value=source),
            self.assertRaises(ValueError),
        ):
            base.fetch(expected)
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_archive_load_metadata_and_digest_failure(self):
        src = self.root / "work"
        src.mkdir()
        artifact = self.root / "demo.tar"
        layer = self.root / "base"
        with tarfile.open(layer, "w:gz") as tar:
            oci.add(tar, "base/fixture", b"hello")
        config = {
            "os": "linux",
            "architecture": "amd64",
            "rootfs": {"type": "layers", "diff_ids": [oci.digest(layer, expand=True)]},
            "history": [],
            "config": {"Env": ["BASE=1"], "Entrypoint": ["/lambda-entrypoint.sh"]},
        }
        config_file = self.root / "config"
        config_file.write_bytes(oci.packed(config))
        manifest = self.root / "upstream"
        manifest.write_bytes(
            oci.packed(
                {
                    "config": {"digest": oci.digest(config_file)},
                    "layers": [{"digest": oci.digest(layer)}],
                }
            )
        )

        def install(*args):
            self.assertIn("--require-hashes", args)
            self.assertIn("x86_64-manylinux_2_34", args)
            packages = Path(args[args.index("--target") + 1])
            (packages / "bin").mkdir(parents=True)
            (packages / "bin/ignored.exe").write_bytes(b"launcher")
            (packages / "native.so").write_bytes(b"local test")

        with (
            patch.object(
                oci.PublicBase, "fetch", side_effect=[manifest, config_file, layer]
            ),
            patch.object(release, "run", install),
        ):
            report = oci.write_archive(artifact, self.cache, src)
        oci.verify(artifact)
        self.assertEqual(report["layers"], 2)
        self.assertEqual(report["archive"], oci.digest(artifact))
        with tarfile.open(artifact) as tar:
            compat = json.load(tar.extractfile("manifest.json"))[0]
            self.assertEqual(compat["RepoTags"], [oci.TAG])
            cfg = json.load(tar.extractfile(compat["Config"]))
            self.assertEqual(cfg["config"]["Cmd"], ["helios.main.handler"])
            self.assertIn("PROJ_NETWORK=OFF", cfg["config"]["Env"])
            membership = tar.getmember(compat["Layers"][-1])
            with tarfile.open(fileobj=tar.extractfile(membership), mode="r:gz") as app:
                self.assertIn("var/task/native.so", app.getnames())
                self.assertIn("var/task/helios/main.py", app.getnames())
                self.assertIn("var/task/data/processed/area.json.gz", app.getnames())
                self.assertFalse(any(name.endswith(".exe") for name in app.getnames()))
        template = yaml.safe_load(
            (release.BUILD / "oci-template.yaml").read_text(encoding="utf-8")
        )
        self.assertEqual(
            template["Resources"]["ApiFunction"]["Properties"]["ImageUri"], oci.TAG
        )
        with artifact.open("r+b") as file:
            file.seek(membership.offset_data + 3)
            file.write(b"\xfe")
        with self.assertRaises(ValueError):
            oci.verify(artifact)
