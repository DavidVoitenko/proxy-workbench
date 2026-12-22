"""Compatibility alias for proxy_workbench.scrapoxy.migration."""
import sys

from .scrapoxy import migration as _implementation

sys.modules[__name__] = _implementation
