"""Compatibility alias for proxy_workbench.scrapoxy.group."""
import sys

from .scrapoxy import group as _implementation

sys.modules[__name__] = _implementation
