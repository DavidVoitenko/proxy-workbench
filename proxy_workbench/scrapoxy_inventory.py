"""Compatibility alias for proxy_workbench.scrapoxy.inventory."""
import sys

from .scrapoxy import inventory as _implementation

sys.modules[__name__] = _implementation
