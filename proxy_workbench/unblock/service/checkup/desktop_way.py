"""Linux desktops where some browser goes past the connection: what the page says about it, and a window on the right way.

Firefox follows the proxy settings of every desktop that has any. Chrome and its relatives follow them only where they know
the desktop, and on KDE the two read different places, see `system_proxy_kde`. The service cannot tell which browser a
person uses. The page knows its own, so it gets both answers and says what is true for itself.
"""
from __future__ import annotations

from functools import cache
import os
from pathlib import Path
import sys

from ..jobs import action
from ...nodes.model import UnblockError


@cache
def _settings(*_desktop):
    """Whether this login has the settings that Firefox reads. They do not come or go while somebody works."""
    from proxy_workbench.network.system_proxy_gnome import desktop_operations
    return desktop_operations().write_supported


def _installed():
    """Chrome or a relative that can keep a folder of ours. A browser from a snap sees only its own."""
    from proxy_workbench.gateway import launch_browser
    for kind, path in launch_browser.installed().items():
        with open(path, 'rb') as stream:
            if b'/snap/' not in stream.read(4096):
                return launch_browser.NAMES[kind], path
    return None, None


def view():
    """None where every browser follows, or where nobody sits in front of a screen."""
    from proxy_workbench.network.system_proxy_runtime import all_browsers
    names = [os.environ.get(name, '') for name in ('XDG_CURRENT_DESKTOP', 'DESKTOP_SESSION', 'WAYLAND_DISPLAY', 'DISPLAY')]
    if not sys.platform.startswith('linux') or not any(names):
        return None
    firefox = _settings(*names)
    chrome = all_browsers() and (firefox or 'KDE' in names[0].split(':'))
    return None if firefox and chrome else dict(firefox=firefox, chrome=chrome, window=None if chrome else _installed()[0])


@action('desktop.window', local=True)
def window(service):
    """Open Chrome or a relative with a folder of its own that uses only this connection. After its end nothing opens there."""
    from ..ports import _start, command
    session, (_, program) = service.connection.session, _installed()
    if program is None:
        raise UnblockError('browser_missing')
    if session is None or not session.serving():
        raise UnblockError('not_running')
    if not session.open_port:
        raise UnblockError('system_proxy_needs_open_port')
    folder = Path(service.folder) / 'browsers' / 'connection'
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    _start(command(program, folder, session.port))
