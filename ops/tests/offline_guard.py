"""Hermetic defaults for the Wayback/preservation worker tests.

Import this first in any test module that touches wayback_worker (directly or
through the preservation owner). It makes a plain `python -m unittest discover`
behave like `ops/tests/run_offline.py`: fixture credentials (never the server's
real keys file), loopback-only sockets (no request can reach archive.org, GitHub
or the wiki), and a synthetic account-status receipt. Tests that exercise
capacity themselves patch spn2_user_status over this default.
"""
import ipaddress
import os
import socket
import sys
from pathlib import Path
from unittest.mock import patch

FIXTURE_ACCESS = FIXTURE_SECRET = "offline-fixture"
_installed = False


def local_address(address):
    if not isinstance(address, tuple):  # AF_UNIX path or other non-IP address
        return True
    host = address[0]
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def install():
    global _installed
    if _installed:
        return
    _installed = True
    # Set before wayback_worker is imported: it reads the credentials at import.
    os.environ["IA_S3_ACCESS"] = FIXTURE_ACCESS
    os.environ["IA_S3_SECRET"] = FIXTURE_SECRET
    # The stall alarm (#1359 G) shells out to the phone notifier; never from tests.
    os.environ["WAYBACK_ALERT_NOTIFY"] = "/nonexistent/swccg-ntfy-send"
    # A proxy on this machine has a local address, and requests would get out through it.
    for name in [n for n in os.environ if n.lower() in ("http_proxy", "https_proxy", "all_proxy")]:
        del os.environ[name]
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    create_connection, connect = socket.create_connection, socket.socket.connect

    def loopback_connection(address, *rest, **kwargs):
        if not local_address(address):
            raise AssertionError("External network is forbidden in worker tests")
        return create_connection(address, *rest, **kwargs)

    def loopback_connect(sock, address):
        if not local_address(address):
            raise AssertionError("External network is forbidden in worker tests")
        return connect(sock, address)

    socket.create_connection = loopback_connection
    socket.socket.connect = loopback_connect
    import wayback_worker
    # Another module may have imported the worker before this guard ran.
    wayback_worker.AUTH = "LOW %s:%s" % (FIXTURE_ACCESS, FIXTURE_SECRET)
    patch.object(wayback_worker, "spn2_user_status",
                 return_value={"available": 1000, "processing": 0}).start()


install()
