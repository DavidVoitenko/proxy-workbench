"""Compatibility alias for proxy_workbench.scrapoxy.saved."""
import sys

from .scrapoxy import saved as _implementation

sys.modules[__name__] = _implementation
