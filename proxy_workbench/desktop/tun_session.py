"""Independent native consent for the installed tunnel panel on a local Desktop only."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time

from proxy_workbench.base.branding import PRODUCT_NAME
from proxy_workbench.base.i18n import tr

_ENV = 'PROXY_WORKBENCH_HOST_VPN'
_PANELS = {'linux': '_linux_tun_panel', 'win32': '_windows_tun_panel', 'darwin': '_macos_tun_panel'}


def _confirm(platform):
    """Fixed local dialog only. Cancel is the default. No helper or system service runs."""
    from proxy_workbench.vpn.exits import VpnError
    text = tr(
        'Показать панель установленного туннеля во всех локальных вкладках до выхода из Proxy Workbench?',
        'Show the installed tunnel panel in all local tabs until you quit Proxy Workbench?')
    if platform == 'darwin':
        from .updates.desktop_macos import dialog
        return dialog(text + '\n\n' + tr('На Mac доступна только проверка состояния.',
                                         'On Mac, only status checks are available.'),
                      confirm=True, action=tr('Показать панель', 'Show panel'))
    text += '\n\n' + tr(
        'Сейчас сеть не изменится. Панель позволяет отдельно подтвердить действия со службой для всех пользователей.',
        'This will not change the network. The panel allows separate approval of service actions for all users.')
    if platform == 'win32':
        from .updates.desktop_install import _dialog
        return _dialog(text, confirm=True)
    if platform != 'linux' or not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
        raise VpnError('native_dialog_unavailable')
    result = subprocess.run(
        ['/usr/bin/zenity', '--question', '--default-cancel', '--no-markup', '--timeout=60',
         '--title=' + PRODUCT_NAME, '--text=' + text, '--ok-label=' + tr('Показать панель', 'Show panel')],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=65)
    if result.returncode not in (0, 1, 5):
        raise VpnError('native_dialog_unavailable')
    return result.returncode == 0


def _panel(host, platform):
    from proxy_workbench.vpn.exits import VpnError
    if platform == 'darwin':
        from proxy_workbench.vpn.macos.status_panel import Panel
        return Panel(host)
    if platform == 'win32':
        from proxy_workbench.vpn.windows.service import Panel
    elif platform == 'linux':
        from proxy_workbench.vpn.linux.controls import Panel
    else:
        raise VpnError('unavailable')
    return Panel()


class Session:
    def __init__(self, host):
        self.host = host
        self.platform = host.platform
        self._prompt = threading.Lock()
        self._installed = None

    def matches(self, app, server, platform):
        host = self.host
        return (platform == sys.platform == self.platform == host.platform and platform in _PANELS
                and _ENV not in os.environ and not host.layout.portable and not host._quitting
                and host.app is app and host.server is server and host.observer is not None
                and server.server_address[0] == '127.0.0.1' and server.server_port == app._gui_port
                and app._tun_session is self and app.vpn_preview is not None and not app.vpn_preview.closed)

    def enabled(self, app, server, platform):
        return (self._installed is not None and self.matches(app, server, platform)
                and getattr(app, _PANELS[platform], None) is self._installed)

    def open(self, app, server, platform, payload):
        from proxy_workbench.vpn.exits import VpnError
        if (type(payload) is not dict or set(payload) != {'action', 'confirm'}
                or payload['action'] != 'enable' or payload['confirm'] is not True):
            raise VpnError('invalid_request')
        if not self._prompt.acquire(blocking=False):
            raise VpnError('busy')
        try:
            if not self.matches(app, server, platform):
                raise VpnError('unavailable')
            if self._installed is not None:
                raise VpnError('preview_expired')
            preview = app.vpn_preview
            observer = self.host.observer
            state = preview.delivery.state()
            if state['sleeping'] or observer._native_sleeping:
                raise VpnError('unavailable')
            started = time.monotonic()
            try:
                accepted = _confirm(platform)
            except (OSError, RuntimeError, ValueError, AttributeError, subprocess.SubprocessError):
                raise VpnError('native_dialog_unavailable') from None
            if accepted is not True:
                return dict(enabled=False, platform=platform)
            panel = _panel(self.host, platform)
            # Never hold the GUI's shutdown or sleep locks during the OS prompt.
            with app._vpn_session_lock, observer._native_lock:
                if (not self.matches(app, server, platform) or self.host.observer is not observer
                        or preview is not app.vpn_preview or observer._native_sleeping
                        or not preview.delivery.matches_revision(state['revision'])
                        or not 0 <= time.monotonic() - started < 60):
                    raise VpnError('preview_expired')
                setattr(app, _PANELS[platform], panel)
                self._installed = panel
            return dict(enabled=True, platform=platform)
        finally:
            self._prompt.release()
