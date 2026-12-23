"""Status and autostart controls for the Desktop host."""
from __future__ import annotations

from contextlib import suppress
from pathlib import Path

from .documents import dataclass_as_dict


class DesktopHostMixin:
    # --- desktop layer -----------------------------------------------
    #
    # `desktop.py` runs the menu bar, the single instance, the login item and
    # sleep/wake, and it keeps a journal of what it did.  The interface had no
    # route to any of it, so a user whose application was already running, or
    # who wanted it to start at login, had no way to see or change that from
    # where everything else is done.  The tokens in the instance record are
    # never read here: they are the control channel, not page content.

    def desktop_layout(self):
        from proxy_workbench.desktop import host as desktop
        try:
            return desktop.resolve_layout()
        except (desktop.DesktopError, OSError):
            return None

    def desktop_view(self):
        """What the background layer is, what it did and how it is set up."""
        from proxy_workbench.desktop import host as desktop
        from proxy_workbench.proxies.jobs import schedule as scheduler_module
        body = dict(available=False, instance=None, autostart=None, journal=[],
                    environment=None, power=None, frozen=desktop.frozen())
        layout = self.desktop_layout()
        if layout is None:
            body['error'] = 'Фоновый слой на этой платформе недоступен.'
            return body
        body['available'] = True
        body['layout'] = layout.as_dict()
        # The interface can be pointed at a different folder with `--data`
        # than the one the background layer resolves.  Saying so is honest;
        # quietly reading another folder's journal would not be.
        body['layout_matches_interface'] = Path(layout.data).resolve() == self.data.resolve()
        with suppress(Exception):
            body['environment'] = desktop.describe_environment(layout)
        with suppress(Exception):
            body['autostart'] = dataclass_as_dict(desktop.autostart_status(layout))
        with suppress(Exception):
            instance = desktop.read_instance(layout)
            # `Instance` carries the control token and the control address:
            # they are how a second launch reaches this process, and a page
            # has no business holding either.
            body['instance'] = dict(pid=instance.pid, url=instance.url,
                                    started_at=instance.started_at, tray_pid=instance.tray_pid,
                                    version=instance.version, platform=instance.platform) \
                if instance is not None else None
        with suppress(Exception):
            body['journal'] = [dict(item) for item in desktop.read_journal(layout, limit=40)]
        with suppress(Exception):
            # Sleep, wake and the network are what the background layer exists
            # for; the identity of the current path is what it reacts to.
            body['power'] = scheduler_module.read_system_signal().to_dict()
            body['network'] = list(desktop.network_fingerprint())
        return body

    def desktop_action(self, payload):
        """Turn the login item on or off -- the only write here, and explicit."""
        from proxy_workbench.desktop import host as desktop
        payload = payload or {}
        action = str(payload.get('action') or '').strip()
        layout = self.desktop_layout()
        if layout is None:
            raise ValueError('Фоновый слой на этой платформе недоступен.')
        if action not in ('autostart-on', 'autostart-off'):
            raise ValueError('Неизвестное действие с фоновым слоем: ' + (action or '—'))
        try:
            if action == 'autostart-on':
                status = desktop.enable_autostart(layout)
            else:
                status = desktop.disable_autostart(layout)
        except (desktop.DesktopError, OSError) as exc:
            raise ValueError(str(exc) or 'Не удалось изменить автозапуск.') from None
        with suppress(Exception):
            desktop.journal(layout, 'gui.autostart', enabled=bool(status.enabled))
        return dict(action=action, autostart=dataclass_as_dict(status))
