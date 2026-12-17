"""Desktop state takes precedence over a live gateway when painting the Linux tray."""

import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench import desktop, platform_tray
from tests.test_platform_tray import TrayTestCase


class LinuxIndicator(TrayTestCase):
    @unittest.skipUnless(importlib.util.find_spec("PIL"), "tray extra")
    def test_idle_gateway_check_error_and_recovery(self):
        with patch.object(desktop, "network_fingerprint", return_value=()):
            host = desktop.DesktopHost(self.layout, platform="linux", tray=False)
        backend = platform_tray.PystrayBackend(platform="linux")
        asset = Path(__file__).resolve().parents[1] / "docs/assets/social-preview.png"
        original = backend.load_icon(asset)
        backend._icon = SimpleNamespace(icon=original)
        seen = {}
        states = [
            ({}, "idle"),
            ({"gateway": {"address": "127.0.0.1:8899"}}, "gateway"),
            ({"running": True}, "checking"),
            ({"error": "synthetic"}, "error"),
            ({"running": False, "error": None}, "gateway"),
            ({"gateway": None}, "idle"),
        ]
        source = {}
        host.app = SimpleNamespace(state=lambda: source)
        with patch.object(host, "describe_vault", return_value={"state": "session"}):
            for change, expected in states:
                source.update(change)
                status = host.status()
                self.assertEqual(status["indicator"], expected)
                backend.set_indicator(status["indicator"])
                pixels = backend._icon.icon.tobytes()
                self.assertEqual(seen.setdefault(expected, pixels), pixels)
        self.assertEqual(len(set(seen.values())), 4)
        self.assertIs(backend._icon.icon, original)
