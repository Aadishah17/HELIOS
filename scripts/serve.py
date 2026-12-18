"""Start the local HELIOS API and React client together, without cloud access."""

from __future__ import annotations

import argparse
import http.client
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"


def require_free(port: int) -> None:
    with socket.socket() as probe:
        # Match the POSIX server's restart behaviour after connections enter TIME_WAIT.
        if os.name == "posix":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((HOST, port))
        except OSError as exc:
            raise SystemExit(
                f"Port {port} is in use. Stop the previous local session first."
            ) from exc


def ready(child: subprocess.Popen[bytes], port: int, url: str) -> dict[str, Any]:
    deadline = time.monotonic() + 35
    while time.monotonic() < deadline:
        if child.poll() is not None:
            break
        connection = http.client.HTTPConnection(HOST, port, timeout=3)
        try:
            connection.request("GET", url)
            response = connection.getresponse()
            if response.status == 200:
                payload: dict[str, Any] = json.loads(response.read())
                if payload["meta"]["source"] != "local" or payload["data"]["status"] != "ok":
                    raise SystemExit("The local study service is unavailable.")
                return payload
        except (OSError, http.client.HTTPException, json.JSONDecodeError):
            pass
        finally:
            connection.close()
        time.sleep(0.2)
    raise SystemExit(f"Startup failed on {port}. Check the process output above.")


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--preview", action="store_true", help="Use the production build on port 4173")
    cli.add_argument("--check", action="store_true", help="Verify both health requests and stop")
    cli.add_argument("--api-only", action="store_true", help="Run only Uvicorn")
    args = cli.parse_args()
    port = 4173 if args.preview else 5173
    web = ROOT / "web"
    vite = web / "node_modules/vite/bin/vite.js"
    node = shutil.which("node")
    require_free(8000)
    if not args.api_only:
        require_free(port)
        if not node or not vite.is_file():
            raise SystemExit("Install Node.js and run npm ci --prefix web first.")
        if args.preview and not (web / "dist/index.html").is_file():
            raise SystemExit("Run npm run build --prefix web first.")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("AWS_", "VITE_"))}
    env.update(
        HELIOS_MODE="local",
        AWS_EC2_METADATA_DISABLED="true",
        OPENBLAS_NUM_THREADS="1",
        VITE_API_BASE_URL="/api/v1",
        VITE_WEB_URL=env.get("HELIOS_WEB_URL", "https://helios.example"),
    )
    children: list[subprocess.Popen[bytes]] = []

    def stop(_signal: int, _frame: Any) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    try:
        children.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "helios.main:app",
                    "--app-dir",
                    "backend",
                    "--host",
                    HOST,
                    "--port",
                    "8000",
                    "--no-access-log",
                ],
                cwd=ROOT,
                env=env,
            )
        )
        result = ready(children[0], 8000, "/api/v1/health")
        print(
            "HELIOS local model",
            result["meta"]["modelVersion"],
            "on",
            result["meta"]["datasetVersion"],
            flush=True,
        )
        if not args.api_only and node:
            children.append(
                subprocess.Popen(
                    [
                        node,
                        str(vite),
                        *(["preview"] if args.preview else []),
                        "--host",
                        HOST,
                        "--port",
                        str(port),
                        "--strictPort",
                    ],
                    cwd=web,
                    env=env,
                )
            )
            check = ready(children[1], port, "/api/v1/health")
            if check["meta"]["datasetVersion"] != result["meta"]["datasetVersion"]:
                raise SystemExit("Unexpected dataset at the web proxy.")
            print(f"Open http://{HOST}:{port}/route", flush=True)
        if not args.check:
            while all(child.poll() is None for child in children):
                time.sleep(0.5)
            raise SystemExit("A local service exited. Review its output and restart.")
    except KeyboardInterrupt:
        pass
    finally:
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


if __name__ == "__main__":
    main()
