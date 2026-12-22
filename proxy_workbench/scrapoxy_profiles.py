"""Compatibility alias for proxy_workbench.scrapoxy.profiles."""
import sys

from .scrapoxy import profiles as _implementation

sys.modules[__name__] = _implementation
