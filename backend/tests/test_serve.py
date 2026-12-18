"""Check that the preview can immediately follow the API test run on Linux."""

import os
import socket

import pytest

from scripts.serve import HOST, require_free


@pytest.mark.skipif(os.name != "posix", reason="POSIX socket reuse semantics")
def test_restart_after_server_close() -> None:
    with socket.socket() as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((HOST, 0))
        port = server.getsockname()[1]
        server.listen()
        with pytest.raises(SystemExit, match="in use"):
            require_free(port)
        with socket.create_connection((HOST, port), timeout=3) as client:
            # The server closes first, leaving this port in TIME_WAIT.
            server.accept()[0].close()
            assert client.recv(1) == b""
    require_free(port)
