"""Package a Linux Lambda image without a local daemon, for isolated verification.

The deploy workflow still uses release.py build and the reviewed Dockerfile.
No Docker, AWS account or registry write is required here.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import shlex
import tarfile
import tempfile
from pathlib import Path

import release
import requests
from samcli.yamlhelper import yaml_parse

TAG = "helios-local:py312-amd64"
REGISTRY = "https://public.ecr.aws"
REPOSITORY = "lambda/python"
MEDIA = "application/vnd.oci.image."


def digest(source: Path, *, expand: bool = False) -> str:
    with gzip.open(source, "rb") if expand else source.open("rb") as stream:
        return "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()


def packed(data: dict | list) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def blob_path(descriptor: dict) -> str:
    value = descriptor["digest"]
    if not re.fullmatch("sha256:[0-9a-f]{64}", value):
        raise ValueError("Expected a SHA-256 content address.")
    return "blobs/" + value.replace(":", "/")


def add(tar: tarfile.TarFile, name: str, source: bytes | Path) -> None:
    header = tarfile.TarInfo(name)
    header.mode = 0o644
    if isinstance(source, bytes):
        header.size = len(source)
        tar.addfile(header, io.BytesIO(source))
    else:
        if source.resolve() != source or not source.is_file():
            raise ValueError("Layer inputs must be regular files.")
        header.size = source.stat().st_size
        with source.open("rb") as file:
            tar.addfile(header, file)


def descriptor(tar: tarfile.TarFile, kind: str, source: bytes | Path) -> dict:
    data = {
        "mediaType": MEDIA + kind,
        "digest": digest(source)
        if isinstance(source, Path)
        else "sha256:" + hashlib.sha256(source).hexdigest(),
        "size": source.stat().st_size if isinstance(source, Path) else len(source),
    }
    add(tar, blob_path(data), source)
    return data


class PublicBase:
    """Read only the pinned public Lambda image, verifying every cached layer."""

    def __init__(self, cache: Path):
        self.cache = cache
        cache.mkdir(parents=True, exist_ok=True)
        self.session = requests.Session()
        self.session.trust_env = False

    def fetch(self, expected: str, *, manifest: bool = False) -> Path:
        path = self.cache / Path(blob_path({"digest": expected})).name
        if not path.exists():
            if "Authorization" not in self.session.headers:
                response = self.session.get(
                    REGISTRY + "/token/",
                    params={
                        "service": "public.ecr.aws",
                        "scope": f"repository:{REPOSITORY}:pull",
                    },
                    timeout=(5, 30),
                )
                response.raise_for_status()
                self.session.headers["Authorization"] = (
                    "Bearer " + response.json()["token"]
                )
            endpoint = "manifests" if manifest else "blobs"
            url = f"{REGISTRY}/v2/{REPOSITORY}/{endpoint}/{expected}"
            headers = (
                {"Accept": "application/vnd.docker.distribution.manifest.v2+json"}
                if manifest
                else {}
            )
            try:
                with self.session.get(
                    url, headers=headers, stream=True, timeout=(5, 90)
                ) as response:
                    response.raise_for_status()
                    with tempfile.TemporaryDirectory(dir=self.cache) as work:
                        temp = Path(work) / "layer"
                        with temp.open("wb") as output:
                            for chunk in response.iter_content(1024 * 1024):
                                output.write(chunk)
                        if digest(temp) != expected:
                            raise ValueError("Public Lambda layer failed its checksum.")
                        temp.replace(path)
            except requests.RequestException:
                raise SystemExit(
                    "Could not read the pinned public ECR image."
                ) from None
        if path.is_symlink() or digest(path) != expected:
            raise ValueError(
                "Corrupt cached image layer. Check the cache before retrying."
            )
        return path


def app_layer(context: Path, target: Path) -> Path:
    """Use the same locked x86-64 wheels, excluding host-specific CLI launchers."""
    deps = target / "packages"
    release.run(
        "uv",
        "pip",
        "install",
        "--python-version",
        "3.12",
        "--no-installer-metadata",
        "--no-compile-bytecode",
        "--python-platform",
        "x86_64-manylinux_2_34",
        "--only-binary",
        ":all:",
        "--require-hashes",
        "--target",
        str(deps),
        "-r",
        str(context / "requirements.txt"),
    )
    files = {
        p.relative_to(deps).as_posix(): p
        for p in deps.rglob("*")
        if p.is_file()
        and p.relative_to(deps).parts[0] not in {"bin", "Scripts", ".lock"}
    }
    files.update(
        {
            p.relative_to(context).as_posix(): p
            for p in context.rglob("*")
            if p.is_file() and p.name != "Dockerfile"
        }
    )
    result = target / "application.tar.gz"
    with (
        result.open("wb") as raw,
        gzip.GzipFile(
            fileobj=raw, mode="wb", filename="", mtime=0, compresslevel=5
        ) as stream,
        tarfile.open(fileobj=stream, mode="w|") as tar,
    ):
        for name, path in sorted(files.items()):
            if path.suffix.lower() in {".pyd", ".exe", ".dll", ".dylib", ".pyc"}:
                raise ValueError("A host-specific binary entered the Linux package.")
            add(tar, "var/task/" + name, path)
    return result


def write_archive(output: Path, cache: Path, work: Path) -> dict:
    release.prepare()
    template = release.stage(work)
    context = work / "build/context"
    dockerfile = (
        (context / "Dockerfile").read_text(encoding="utf-8").replace("\\\n", " ")
    )
    match = re.search(
        r"^FROM public\.ecr\.aws/lambda/python:3\.12@(sha256:[0-9a-f]{64})$",
        dockerfile,
        re.MULTILINE,
    )
    if not match:
        raise ValueError("Expected the reviewed, pinned Python 3.12 Lambda Dockerfile.")
    base = PublicBase(cache)
    upstream = json.loads(base.fetch(match[1], manifest=True).read_bytes())
    config = json.loads(base.fetch(upstream["config"]["digest"]).read_bytes())
    if (config["os"], config["architecture"]) != ("linux", "amd64"):
        raise ValueError("Unexpected Lambda platform.")
    runtime = config["config"]
    runtime["Env"].extend(
        shlex.split(
            next(
                line[4:] for line in dockerfile.splitlines() if line.startswith("ENV ")
            )
        )
    )
    runtime["Cmd"] = json.loads(
        next(line[4:] for line in dockerfile.splitlines() if line.startswith("CMD "))
    )
    runtime.pop("Image", None)
    config.pop("container", None)
    config.pop("container_config", None)
    application = app_layer(context, work)
    with tarfile.open(output, "w") as tar:
        layers = []
        for obj, expected in zip(
            upstream["layers"], config["rootfs"]["diff_ids"], strict=True
        ):
            path = base.fetch(obj["digest"])
            if digest(path, expand=True) != expected:
                raise ValueError("Base layer uncompressed digest mismatch.")
            layers.append(descriptor(tar, "layer.v1.tar+gzip", path))
        layers.append(descriptor(tar, "layer.v1.tar+gzip", application))
        config["rootfs"]["diff_ids"].append(digest(application, expand=True))
        config["history"].append({"created_by": "HELIOS verified package"})
        cfg = descriptor(tar, "config.v1+json", packed(config))
        manifest = {
            "schemaVersion": 2,
            "mediaType": MEDIA + "manifest.v1+json",
            "config": cfg,
            "layers": layers,
        }
        entry = descriptor(tar, "manifest.v1+json", packed(manifest))
        entry.update(
            platform={"os": "linux", "architecture": "amd64"},
            annotations={
                "org.opencontainers.image.ref.name": TAG,
                "io.containerd.image.name": "docker.io/library/" + TAG,
            },
        )
        add(tar, "oci-layout", packed({"imageLayoutVersion": "1.0.0"}))
        add(
            tar,
            "index.json",
            packed(
                {
                    "schemaVersion": 2,
                    "mediaType": MEDIA + "index.v1+json",
                    "manifests": [entry],
                }
            ),
        )
        add(
            tar,
            "manifest.json",
            packed(
                [
                    {
                        "Config": blob_path(cfg),
                        "RepoTags": [TAG],
                        "Layers": [blob_path(d) for d in layers],
                    }
                ]
            ),
        )
    built = yaml_parse(template.read_text(encoding="utf-8"))
    function = built["Resources"]["ApiFunction"]
    function.pop("Metadata")
    function["Properties"]["ImageUri"] = TAG
    release.write_template(release.BUILD / "oci-template.yaml", built)
    return {
        "base": match[1],
        "manifest": entry["digest"],
        "config": cfg["digest"],
        "tag": TAG,
        "layers": len(layers),
        "bytes": output.stat().st_size,
        "archive": digest(output),
    }


def verify(path: Path) -> None:
    """Read back every OCI descriptor and both compressed and unpacked digests."""
    with tarfile.open(path, "r:") as tar:

        def read(name: str) -> dict:
            return json.load(tar.extractfile(name))

        def check(obj: dict) -> str:
            name = blob_path(obj)
            if tar.getmember(name).size != obj["size"]:
                raise ValueError("OCI blob size differs.")
            with tar.extractfile(name) as stream:
                if (
                    "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()
                    != obj["digest"]
                ):
                    raise ValueError("Corrupt OCI content.")
            return name

        index = read("index.json")
        manifest = read(check(index["manifests"][0]))
        config = read(check(manifest["config"]))
        if (config["os"], config["architecture"], config["config"]["Cmd"]) != (
            "linux",
            "amd64",
            ["helios.main.handler"],
        ):
            raise ValueError("Invalid Lambda target.")
        for descriptor, expected in zip(
            manifest["layers"], config["rootfs"]["diff_ids"], strict=True
        ):
            with (
                tar.extractfile(check(descriptor)) as source,
                gzip.GzipFile(fileobj=source) as expanded,
            ):
                if (
                    "sha256:" + hashlib.file_digest(expanded, "sha256").hexdigest()
                    != expected
                ):
                    raise ValueError("Unpacked OCI layer checksum differs.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()
    path = args.output.absolute()
    if path.exists() or path.suffix != ".tar":
        parser.error("Use a new .tar file. Existing archives are never overwritten.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent, prefix="helios-oci-") as temp:
        work = Path(temp).resolve()
        result = write_archive(work / path.name, args.cache.resolve(), work)
        verify(work / path.name)
        (work / path.name).rename(path)
    report = json.dumps(result, indent=2)
    (release.BUILD / "oci-report.json").write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
