"""Build, validate, and exercise HELIOS locally. No AWS resources are changed."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BUILD = HERE / "build"
SAM_DIR = HERE / ".aws-sam" / "build"
DEFAULT_REGION = "ap-south-1"
APP_ID = "dev.helios.walk"
VERSION = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}")
ORIGIN = re.compile(r"https://[a-z0-9][a-z0-9.-]{1,250}[a-z0-9]")
FINGERPRINT = re.compile(r"(?:[A-F0-9]{2}:){31}[A-F0-9]{2}")
DOCUMENT = ROOT / "data" / "processed" / "area.json.gz"
FIXTURE = ROOT / "contracts" / "walk.json"
GOLDEN = ROOT / "contracts" / "fixtures" / "routes.json"


def run(
    *args: str, cwd: Path = HERE, **options: Any
) -> subprocess.CompletedProcess[str]:
    """Use the activated toolchain, never interpret a shell string."""
    executable = shutil.which(args[0])
    if not executable:
        raise SystemExit(f"{args[0]} missing from PATH. See docs/AWS_SETUP.md.")
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("VITE_", "HELIOS_"))
    }
    if args[:2] not in (("sam", "deploy"), ("sam", "package")):
        # Never forward a caller's AWS session to the browser build or local Lambda.
        env = {k: v for k, v in env.items() if not k.startswith("AWS_")}
        env.update(
            AWS_EC2_METADATA_DISABLED="true",
            AWS_CONFIG_FILE=os.devnull,
            AWS_SHARED_CREDENTIALS_FILE=os.devnull,
        )
    env.update(SAM_CLI_TELEMETRY="0", **options.pop("env", {}))
    return subprocess.run(
        [executable, *args[1:]],
        cwd=cwd,
        env=env,
        check=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=options.pop("timeout", 900),
        **options,
    )


def dataset() -> tuple[str, str]:
    """Never seed a changed file under an existing dataset identifier."""
    manifest = json.loads((ROOT / "data/manifest.json").read_text(encoding="utf-8"))
    version = manifest["datasetVersion"]
    digest = hashlib.sha256(DOCUMENT.read_bytes()).hexdigest()
    if not VERSION.fullmatch(version) or digest != manifest["processed"]["sha256"]:
        raise ValueError(
            "Check the dataset version and processed SHA-256 in the manifest."
        )
    return version, digest


def delhi_identity(directory: Path) -> dict[str, Any]:
    """Only the manifest needs to travel alongside an already-built offline image."""
    path = directory / "manifest.json"
    if path.resolve() != path or not path.is_file():
        raise ValueError("Missing or invalid Delhi manifest.")
    raw = path.read_bytes()
    document = json.loads(raw)
    if (
        not isinstance(document, dict)
        or document.get("file") != "city.sqlite3"
        or not isinstance(document.get("version"), str)
        or not VERSION.fullmatch(document["version"])
        or type(document.get("bytes")) is not int
        or document["bytes"] <= 0
        or not isinstance(document.get("sha256"), str)
        or not re.fullmatch("[a-f0-9]{64}", document["sha256"])
    ):
        raise ValueError("Check the Delhi file name, version, size and SHA-256.")
    return {
        "version": document["version"],
        "bytes": document["bytes"],
        "sha256": document["sha256"],
        "manifestSha256": hashlib.sha256(raw).hexdigest(),
    }


def event(body: dict[str, Any]) -> dict[str, Any]:
    """API Gateway HTTP payload v2, using only the public demo route."""
    path = "/api/v1/routes/compare"
    route = "ANY /api/v1/{proxy+}"
    return {
        "version": "2.0",
        "routeKey": route,
        "rawPath": path,
        "rawQueryString": "",
        "headers": {"content-type": "application/json", "host": "localhost"},
        "requestContext": {
            "routeKey": route,
            "stage": "$default",
            "requestId": "sam-local",
            "http": {
                "path": path,
                "method": "POST",
                "sourceIp": "127.0.0.1",
                "protocol": "HTTP/1.1",
                "userAgent": "helios-local",
            },
        },
        "body": json.dumps(body),
        "isBase64Encoded": False,
    }


def prepare() -> None:
    version, digest = dataset()
    walk = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if walk["datasetVersion"] != version:
        raise ValueError("The public fixture and the packaged study area differ.")
    BUILD.mkdir(exist_ok=True)
    (BUILD / "event.json").write_text(json.dumps(event(walk)), encoding="utf-8")
    local = {
        "HELIOS_MODE": "local",
        "HELIOS_DATA_SHA256": digest,
        "HELIOS_DATA_PATH": "/var/task/data/processed/area.json.gz",
        "HELIOS_DB_PATH": "/tmp/helios.sqlite",
        "HELIOS_ORIGINS": "http://127.0.0.1:5173,http://localhost:5173",
        "HELIOS_WEB_URL": "https://helios.example",
        "HELIOS_BUCKET": "",
        "HELIOS_DATA_KEY": "",
        "HELIOS_TABLE": "",
    }
    (BUILD / "env.json").write_text(
        json.dumps({"ApiFunction": local}), encoding="utf-8"
    )


def stage(directory: Path) -> Path:
    """The Docker daemon sees a new allow-listed directory, never the full checkout."""
    template = directory / "template.yaml"
    shutil.copyfile(HERE / template.name, template)
    context = directory / "build" / "context"
    context.mkdir(parents=True)
    files = [
        (HERE / "Dockerfile", "Dockerfile"),
        (ROOT / "backend/requirements.txt", "requirements.txt"),
        (DOCUMENT, "data/processed/area.json.gz"),
        (ROOT / "data/manifest.json", "data/manifest.json"),
    ]
    sources = ROOT / "backend" / "helios"
    city = ROOT / "data/delhi"
    include_delhi = (
        city.exists() or city.is_symlink() or (sources / "delhi.py").exists()
    )
    if include_delhi:
        # Never follow a manifest-supplied path or pick up SQLite sidecar files.
        files.extend(
            [
                (city / "manifest.json", "data/delhi/manifest.json"),
                (city / "city.sqlite3", "data/delhi/city.sqlite3"),
            ]
        )
    files.extend(
        (p, p.relative_to(sources.parent).as_posix())
        for p in sorted(sources.rglob("*.py"))
    )
    for source, name in files:
        if source.resolve() != source or not source.is_file():
            raise ValueError(f"Invalid build input {name}")
        (context / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, context / name)
    if include_delhi:
        # Verify the actual copy consumed by both the OCI and BuildKit workflows.
        staged = context / "data/delhi"
        expected = delhi_identity(staged)
        with (staged / "city.sqlite3").open("rb") as stream:
            if (
                os.fstat(stream.fileno()).st_size != expected["bytes"]
                or hashlib.file_digest(stream, "sha256").hexdigest()
                != expected["sha256"]
            ):
                raise ValueError(
                    "The packaged Delhi database differs from its manifest."
                )
    return template


def build(region: str = DEFAULT_REGION) -> None:
    prepare()
    with tempfile.TemporaryDirectory(prefix="helios-sam-") as work:
        template = stage(Path(work))
        run(
            "sam",
            "build",
            "--use-buildkit",
            "--template-file",
            str(template),
            "--build-dir",
            str(SAM_DIR),
            "--region",
            region,
        )
        clean_template(SAM_DIR / "template.yaml")


def clean_template(template: Path) -> None:
    """Discard SAM's absolute local DockerContext before sending a template to AWS."""
    content = yaml.safe_load(template.read_text(encoding="utf-8"))
    function = content["Resources"]["ApiFunction"]
    if not function["Properties"].get("ImageUri"):
        raise ValueError("SAM did not build a Lambda image.")
    for name in ["DockerContext", "Dockerfile", "DockerTag"]:
        function["Metadata"].pop(name, None)
    write_template(template, content)


def write_template(path: Path, content: dict[str, Any]) -> None:
    # SAM may install an OrderedDict constructor in PyYAML's global safe loader.
    ordinary = json.loads(json.dumps(content))
    path.write_text(yaml.safe_dump(ordinary, sort_keys=False), encoding="utf-8")


def summary(result: dict[str, Any], expected_source: str) -> dict[str, Any]:
    """Keep only public, aggregate evidence. Never dump a gateway response."""
    meta, comparison = result["meta"], result["data"]
    version, digest = dataset()
    if meta["source"] != expected_source or meta["datasetVersion"] != version:
        raise ValueError(
            "Unexpected source or dataset. Check mode and fixture version."
        )
    if meta["zone"] != "Asia/Kolkata" or not meta["calculationId"]:
        raise ValueError("Missing trace ID or wrong time zone.")
    routes = comparison["routes"]
    fastest = next(route for route in routes if route["preference"] == "fastest")
    sunny = next(route for route in routes if route["preference"] == "sunniest")
    extra = sunny["durationSeconds"] - fastest["durationSeconds"]
    if not 0 <= extra <= 180 or comparison["candidateCount"] < 2:
        raise ValueError(
            "The reference walk must compare at least two feasible routes."
        )
    canonical = json.dumps(
        routes, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return {
        "source": expected_source,
        "routesSha256": hashlib.sha256(canonical.encode()).hexdigest(),
        "datasetVersion": version,
        "datasetSha256": digest,
        "modelVersion": meta["modelVersion"],
        "calculationId": meta["calculationId"],
        "generatedAt": meta["generatedAt"],
        "candidateCount": comparison["candidateCount"],
        "fastestId": fastest["id"],
        "sunniestId": sunny["id"],
        "extraSeconds": extra,
        "gainedSunSeconds": sunny["sunSeconds"] - fastest["sunSeconds"],
    }


def fixture_error(result: dict[str, Any]) -> float:
    """Check every route field including geometry. Allow only numerical rounding noise."""
    expected = json.loads(GOLDEN.read_text(encoding="utf-8"))
    largest = 0.0

    def compare(actual: Any, reference: Any) -> None:
        nonlocal largest
        if type(reference) in (float, int) and type(actual) in (float, int):
            if not math.isclose(actual, reference, rel_tol=0.0, abs_tol=1e-7):
                raise ValueError("Reference walk numeric tolerance exceeded.")
            largest = max(largest, abs(actual - reference))
        elif isinstance(reference, list) and isinstance(actual, list):
            for item, target in zip(actual, reference, strict=True):
                compare(item, target)
        elif (
            isinstance(reference, dict)
            and isinstance(actual, dict)
            and actual.keys() == reference.keys()
        ):
            for key in reference:
                compare(actual[key], reference[key])
        elif type(actual) is not type(reference) or actual != reference:
            raise ValueError("Reference route structure or content differs.")

    for key in ["datasetVersion", "modelVersion"]:
        compare(result["meta"][key], expected["meta"][key])
    compare(result["data"]["routes"], expected["data"]["routes"])
    return largest


def invocation_template(oci: bool) -> Path:
    return BUILD / "oci-template.yaml" if oci else SAM_DIR / "template.yaml"


def invoke(region: str = DEFAULT_REGION, *, oci: bool = False) -> None:
    prepare()
    response = run(
        "sam",
        "local",
        "invoke",
        "ApiFunction",
        "--template-file",
        str(invocation_template(oci)),
        "--skip-pull-image",
        "--event",
        str(BUILD / "event.json"),
        "--env-vars",
        str(BUILD / "env.json"),
        "--region",
        region,
        timeout=300,
        stdout=subprocess.PIPE,
    )
    envelope = json.loads(response.stdout)
    if envelope.get("statusCode") != 200 or envelope.get("isBase64Encoded", False):
        raise SystemExit(
            "SAM did not return an HTTP 200 JSON result. Inspect runtime diagnostics."
        )
    result = json.loads(envelope["body"])
    report = summary(result, "local")
    report["packaging"] = "OCI archive" if oci else "SAM BuildKit"
    report["goldenMaxAbsoluteDifference"] = fixture_error(result)
    text = json.dumps({"execution": "SAM Local, Linux x86_64", **report}, indent=2)
    (BUILD / "sam-local.json").write_text(text + "\n", encoding="utf-8")
    print(text)


def winter_input() -> dict[str, Any]:
    walk = json.loads(FIXTURE.read_text(encoding="utf-8"))
    setup = json.loads((ROOT / "data/demo.json").read_text(encoding="utf-8"))
    walk["edits"] = [{**setup["parcel"], "heightM": 160}]
    walk["weather"] = {
        "airC": 2,
        "fogPct": 90,
        "cloudPct": 65,
        "windMps": 4,
        "humidityPct": 85,
    }
    return {
        "walk": walk,
        "point": setup["inspection"],
        "winter": json.loads(
            (ROOT / "contracts/winter.json").read_text(encoding="utf-8")
        ),
    }


def suite(*, oci: bool = False, cp_only: bool = False) -> None:
    """Invoke all routes inside the exact local SAM image. Only /tmp is writable."""
    prepare()
    baseline = json.loads((BUILD / "sam-local.json").read_text(encoding="utf-8"))
    if baseline["source"] != "local" or baseline["datasetSha256"] != dataset()[1]:
        raise ValueError("Run build and invoke before the isolated image suite.")
    inputs = {
        "event": json.loads((BUILD / "event.json").read_text(encoding="utf-8")),
        "study": winter_input(),
        "lens": json.loads(
            (ROOT / "contracts/lens-reference.json").read_text(encoding="utf-8")
        ),
        "routesSha256": baseline["routesSha256"],
    }
    if not cp_only:
        inputs["delhi"] = delhi_identity(ROOT / "data/delhi")
    local = json.loads((BUILD / "env.json").read_text(encoding="utf-8"))["ApiFunction"]
    variables = [
        item for key, value in local.items() for item in ["--env", f"{key}={value}"]
    ]
    built = yaml.safe_load(invocation_template(oci).read_text(encoding="utf-8"))
    image = built["Resources"]["ApiFunction"]["Properties"]["ImageUri"]
    result = run(
        "docker",
        "run",
        "--rm",
        "--interactive",
        "--pull=never",
        "--network",
        "none",
        "--read-only",
        "--user",
        "10001:10001",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=128m",
        "--memory",
        "2048m",
        "--cpus",
        "1",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        *variables,
        "--entrypoint",
        "python",
        image,
        "-c",
        (HERE / "image_checks.py").read_text(encoding="utf-8"),
        input=json.dumps(inputs),
        stdout=subprocess.PIPE,
        timeout=240,
    )
    report = json.loads(result.stdout)
    if report["source"] != "local" or report["architecture"] != "x86_64":
        raise ValueError("Unexpected source or architecture.")
    verify_winter(report)
    report["packaging"] = "OCI archive" if oci else "SAM BuildKit"
    text = json.dumps(
        {"execution": "Isolated Docker, built Lambda image", **report}, indent=2
    )
    (BUILD / "image-suite.json").write_text(text + "\n", encoding="utf-8")
    print(f"Passed {report['requests']} requests in the read-only Lambda image.")


def verify_winter(report: dict[str, Any]) -> None:
    reference = json.loads(
        (ROOT / "contracts/fixtures/cold-wave.json").read_text(encoding="utf-8")
    )["data"]
    if (
        report["winterModel"] != reference["modelVersion"]
        or report["winterRoute"] != reference["routeId"]
    ):
        raise ValueError("Unexpected winter model or recommended route.")
    for key, value in reference["scenario"]["totals"].items():
        if not math.isclose(
            value, report["winterTotals"][key], rel_tol=0.0, abs_tol=1e-6
        ):
            raise ValueError(f"Cold wave total differs for {key}.")


def asset_links(fingerprints: list[str]) -> bytes:
    values = sorted({item.upper() for item in fingerprints})
    if not values or not all(FINGERPRINT.fullmatch(item) for item in values):
        raise ValueError(
            "Use the colon-separated SHA-256 of the installed app signing certificate."
        )
    target = {
        "namespace": "android_app",
        "package_name": APP_ID,
        "sha256_cert_fingerprints": values,
    }
    return json.dumps(
        [
            {
                "relation": ["delegate_permission/common.handle_all_urls"],
                "target": target,
            }
        ],
        indent=2,
    ).encode()


def zip_web(dist: Path, archive: Path, fingerprints: list[str]) -> None:
    """Build a deterministic archive with index.html at its root and no link credentials."""
    if not (dist / "index.html").is_file():
        raise ValueError("Missing web/dist/index.html. Run the production build first.")
    files: dict[str, bytes] = {}
    for path in sorted(dist.rglob("*")):
        relative = path.relative_to(dist)
        if path.is_symlink() or path.resolve() != path:
            raise ValueError("Symlinks are not public build assets.")
        if (
            not path.is_file()
            or path.suffix == ".map"
            or relative.as_posix() == ".vite/manifest.json"
        ):
            continue
        if any(
            part.startswith(".") for part in relative.parts
        ) or path.suffix.lower() in {
            ".pem",
            ".key",
            ".p12",
            ".jks",
            ".keystore",
            ".sqlite",
            ".db",
            ".log",
        }:
            raise ValueError("A hidden or private file was found in the web build.")
        files[relative.as_posix()] = path.read_bytes()
    if fingerprints:
        files[".well-known/assetlinks.json"] = asset_links(fingerprints)
    with zipfile.ZipFile(archive, mode="w") as output:
        for name, content in files.items():
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            output.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED)


def notices_present(content: bytes) -> bool:
    """Require both map attribution and dependency notices in the hosted text."""
    return b"OpenStreetMap contributors" in content and b"react@" in content


def web(api: str, origin: str, fingerprints: list[str]) -> Path:
    if not ORIGIN.fullmatch(api) or not ORIGIN.fullmatch(origin):
        raise ValueError(
            "Use two HTTPS origins without paths, fragments, credentials or trailing slashes."
        )
    env = {"VITE_API_BASE_URL": f"{api}/api/v1", "VITE_WEB_URL": origin}
    BUILD.mkdir(exist_ok=True)
    target = BUILD / "hosting.zip"
    with tempfile.TemporaryDirectory(prefix="helios-hosting-") as work:
        folder = Path(work) / "web"
        for source in ["web", "contracts"]:
            staged = Path(work) / source
            shutil.copytree(
                ROOT / source,
                staged,
                symlinks=True,
                ignore=shutil.ignore_patterns(
                    "node_modules",
                    "dist",
                    ".env*",
                    ".*",
                    "*.log",
                    "coverage",
                    "test-results",
                    "playwright-report",
                ),
            )
            if any(p.is_symlink() for p in staged.rglob("*")):
                raise ValueError("Only regular files may enter the hosting build.")
        run("npm", "ci", cwd=folder)
        run("npm", "run", "build", cwd=folder, env=env)
        zip_web(folder / "dist", target, fingerprints)
    with zipfile.ZipFile(target) as package:
        files = package.namelist()
        scripts = [name for name in files if name.endswith(".js")]
        if package.testzip() or not all(
            any(value.encode() in package.read(name) for name in scripts)
            for value in env.values()
        ):
            raise ValueError(
                "The final archive must contain both configured service origins."
            )
        manifest = json.loads(package.read("manifest.webmanifest"))
        icons = {icon["src"].lstrip("/") for icon in manifest["icons"]}
        worker = package.read("sw.js")
        if (
            "NOTICES.txt" not in files
            or b"/NOTICES.txt" not in worker
            or not notices_present(package.read("NOTICES.txt"))
        ):
            raise ValueError(
                "Missing or incomplete third-party notices in offline shell."
            )
        if (
            not icons
            or not icons.issubset(files)
            or b"__REVISION__" in worker
            or b"/* injected-assets */" in worker
        ):
            raise ValueError("The web manifest or service worker is incomplete.")
        report = {
            "execution": "Local Amplify Hosting package",
            "published": False,
            "files": len(files),
            "javascriptModules": sum(name.endswith(".mjs") for name in files),
            "bytes": target.stat().st_size,
            "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "apiAndWebOriginsPresent": True,
            "pwaIcons": len(icons),
            "serviceWorkerSha256": hashlib.sha256(worker).hexdigest(),
            "noticesSha256": hashlib.sha256(package.read("NOTICES.txt")).hexdigest(),
            "appLinksFileIncluded": ".well-known/assetlinks.json" in files,
        }
    text = json.dumps(report, indent=2)
    (BUILD / "web-package.json").write_text(text + "\n", encoding="utf-8")
    print(text)
    return target


def check(region: str = DEFAULT_REGION) -> None:
    for flag in [[], ["--lint"]]:
        run("sam", "validate", *flag, "--region", region, "-t", "template.yaml")
    run("cfn-lint", "--regions", region, "--template", "bootstrap.yaml")
    run("cfn-lint", "--regions", "us-east-1", "--template", "budget.yaml")
    run(sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", default=DEFAULT_REGION)
    subs = parser.add_subparsers(dest="action", required=True)
    steps = {"check": check, "build": build}
    for task in steps:
        subs.add_parser(task)
    subs.add_parser("prepare")
    for command in ("invoke", "suite"):
        sub = subs.add_parser(command)
        sub.add_argument(
            "--oci",
            action="store_true",
            help="Use the local image loaded from the archive produced by oci.py.",
        )
        if command == "suite":
            sub.add_argument(
                "--cp-only",
                action="store_true",
                help="Replay the Connaught Place checks against a pre-Delhi image.",
            )
    site = subs.add_parser("web")
    site.add_argument("--api-origin", required=True)
    site.add_argument("--web-origin", required=True)
    site.add_argument("--fingerprint", action="append", default=[])
    args = parser.parse_args()
    if args.action == "web":
        web(args.api_origin, args.web_origin, args.fingerprint)
    elif args.action == "prepare":
        prepare()
    elif args.action == "suite":
        suite(oci=args.oci, cp_only=args.cp_only)
    elif args.action == "invoke":
        invoke(args.region, oci=args.oci)
    else:
        steps[args.action](args.region)


if __name__ == "__main__":
    main()
