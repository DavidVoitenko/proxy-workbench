"""Small, path-free view of this Desktop instance's tray and login settings."""
from __future__ import annotations

from importlib.util import find_spec
import os
from pathlib import Path
import sys

from . import host as desktop, platform_tray


def _diagnostic(host, tray):
    if not host.tray_requested:
        return 'disabled'
    if tray.get('running'):
        return 'running'
    if tray.get('starting'):
        return 'starting'
    if host.platform == 'win32' and tray.get('issue') == 'explorer':
        return 'explorer'
    if host.platform == 'linux' and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
        return 'display'
    # Do not initialize a graphical backend on a request thread just to
    # inspect an unchecked option. Only the tray thread probes a real menu.
    try:
        if find_spec('pystray') is None or find_spec('PIL') is None:
            return 'packages'
    except (ImportError, ValueError):
        return 'packages'
    if tray.get('issue') in ('backend', 'icon'):
        return tray['issue']
    if tray:
        return 'failed'
    try:
        platform_tray.resolve_icon(host.platform_options.icon)
    except (platform_tray.TrayUnavailable, OSError):
        return 'icon'
    return 'off'


def _view(host, auto):
    prefs = desktop.read_preferences(host.layout)
    saved = prefs.get(platform_tray.PREFERENCE_KEY)
    login = prefs['autostart']
    tray = host.tray.status() if host.tray is not None else {}
    status = _diagnostic(host, tray)
    return dict(ok=True, supported=True, enabled=isinstance(saved, dict) and saved.get('enabled') is True,
                override=host.platform_options.source in ('argv', 'env'),
                status=status, autostart=auto.enabled,
                watch=host.platform == 'win32' and status in ('running', 'explorer'),
                login_supported=auto.supported,
                gateway=auto.enabled and login.get('enabled') is True
                and login.get('platform') == host.platform and login.get('gateway') is True)


def handler(app, payload):
    """Only an explicit, fully typed Save may alter the current user's choices."""
    if not isinstance(payload, dict) or payload.get('action') not in ('status', 'save'):
        return dict(ok=False, code='invalid_settings')
    save = payload['action'] == 'save'
    if save:
        fields = {'enabled', 'autostart', 'gateway', 'confirmed'}
        if (set(payload) != fields | {'action'} or any(type(payload[k]) is not bool for k in fields)
                or not payload['confirmed'] or (payload['gateway'] and not payload['autostart'])):
            return dict(ok=False, code='invalid_settings')
    elif set(payload) != {'action'}:
        return dict(ok=False, code='invalid_settings')

    host = getattr(app, '_desktop_host', None)
    if getattr(host, 'platform', sys.platform) not in platform_tray.SUPPORTED_PLATFORMS:
        return dict(ok=False, code='unsupported') if save else dict(ok=True, supported=False)
    if host is None or host.app is not app or host._quitting:
        return dict(ok=False, code='desktop_required')
    try:
        if Path(app.data).resolve() != host.layout.data.resolve():
            return dict(ok=False, code='desktop_required')
        with host.tray_lock:
            auto = desktop.autostart_status(host.layout, platform=host.platform)
            before = _view(host, auto)
            if not save:
                return before
            save_tray_separately = before['enabled'] != payload['enabled']
            if (before['autostart'], before['gateway']) != (payload['autostart'], payload['gateway']):
                if not auto.supported:
                    return dict(ok=False, code='login_unavailable')
                # On Windows the same Apply owns both the Run change and the
                # JSON preference. A second save could leave a partial choice.
                changes = {}
                if host.platform == 'win32' and save_tray_separately:
                    changes['tray_enabled'] = payload['enabled']
                    save_tray_separately = False
                if payload['autostart']:
                    auto = desktop.enable_autostart(host.layout, platform=host.platform,
                                                    gateway=payload['gateway'], **changes)
                else:
                    auto = desktop.disable_autostart(host.layout, platform=host.platform, **changes)
                if auto.enabled != payload['autostart']:
                    return dict(ok=False, code='login_unavailable')
            if save_tray_separately:
                stored = desktop.read_preferences(host.layout).get(platform_tray.PREFERENCE_KEY)
                icon = stored.get('icon') if isinstance(stored, dict) else None
                platform_tray.remember(host.layout, payload['enabled'],
                                       icon=icon if isinstance(icon, str) else None)
            host.sync_platform_tray()
            return _view(host, auto)
    except (desktop.DesktopError, OSError, RuntimeError, ValueError):
        # A partial OS write is possible. The page reloads both real states.
        return dict(ok=False, code='save_failed' if save else 'read_failed')
