"""Compatibility alias for proxy_workbench.scrapoxy.port."""
import sys

from .scrapoxy import port as _implementation

sys.modules[__name__] = _implementation
