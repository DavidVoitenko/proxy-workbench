"""Opt-in real network interface check. Outside unittest's test_*.py discovery."""
from tests.gateway import test_area_gateway_f17


class LiveLanRecipeTests(test_area_gateway_f17.LanRecipeTests):
    """Bind the host's LAN interface and verify the same port rejects loopback."""

    live = True
