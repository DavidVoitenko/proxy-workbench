"""Opt-in local totals for one night of a home gateway. No file, page or regular log."""
from __future__ import annotations

import asyncio
from contextlib import suppress
from datetime import datetime
import ipaddress
import os
from pathlib import Path
import re
import sys
import threading
import time

from proxy_workbench.base.i18n import tr, utf8_output
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.sharing.share_page import _is_home
from .home_dns import site


LIMIT, FLOWS, KEEP = 512, 2048, 24 * 3600
_MAX = (1 << 63) - 1


def _bytes(value):
    return type(value) is int and 0 <= value <= _MAX


def _target(value):
    if type(value) is not str or len(value) > 253 or '%' in value:
        raise ValueError
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return site(value)


def _device(value):
    return type(value) is str and len(value) <= 15 and _is_home(value)


class Night:
    """Owned by the gateway loop. A local command can read a copy from another thread."""

    def __init__(self, *, gateway=False, enabled=False, now=datetime.now, clock=time.monotonic):
        self.enabled = gateway is True and enabled is True
        self._now, self._clock = now, clock
        self._day, self._until, self._lock = None, 0, threading.Lock()
        self._rows, self._flows = {}, {}
        self.full = False

    def _expire(self):
        now, tick = self._now(), self._clock()
        if now.date() != self._day or tick >= self._until:
            self._rows.clear()
            self._flows.clear()
            self._day, self._until, self.full = now.date(), tick + KEEP, False
        return now.hour < 6

    def active(self):
        if not self.enabled:
            return False
        with self._lock:
            if self._expire():
                return True
            self._flows.clear()
            return False

    def _add(self, device, destination, up, down):
        if not up and not down:
            return
        key = device, destination
        if key not in self._rows and len(self._rows) >= LIMIT:
            self.full = True
            return
        sent, received = self._rows.get(key, (0, 0))
        self._rows[key] = min(sent + up, _MAX), min(received + down, _MAX)

    def transfer(self, device, destination, *, up=0, down=0):
        """Actual bytes relayed on the desktop, without any payload or URL."""
        if not self.enabled or not _device(device) or not _bytes(up) or not _bytes(down):
            return
        with self._lock, suppress(ValueError):
            if self._expire():
                self._add(device, _target(destination), up, down)

    def sample(self, rows, allowed):
        """Changes of the Linux core's cumulative counters. Never bill bytes from before the first sample."""
        if not self.enabled or type(rows) is not list:
            return
        with self._lock:
            if not self._expire():
                self._flows.clear()
                return
            fresh = {}
            if len(rows) > FLOWS:
                self.full = True
            for row in rows[:FLOWS]:
                meta = row.get('metadata') if type(row) is dict else None
                if type(meta) is not dict or meta.get('type') == 'Inner':
                    continue
                device, ident = meta.get('sourceIP'), row.get('id')
                up, down = row.get('upload'), row.get('download')
                if (not _device(device) or not allowed(device) or not _bytes(up) or not _bytes(down)
                        or type(ident) is not str or not re.fullmatch('[0-9a-f-]{36}', ident) or ident in fresh):
                    continue
                try:
                    destination = _target(meta.get('host') or meta.get('destinationIP'))
                except ValueError:
                    continue
                fresh[ident] = device, destination, up, down
                before = self._flows.get(ident)
                if before and before[:2] == (device, destination) and up >= before[2] and down >= before[3]:
                    self._add(device, destination, up - before[2], down - before[3])
            self._flows = fresh

    def view(self):
        with self._lock:
            self._expire()
            return dict(full=self.full, rows=[[dev, host, up, down] for (dev, host), (up, down) in self._rows.items()])

    def close(self):
        with self._lock:
            self.enabled = False
            self._rows.clear()
            self._flows.clear()
            self.full = False


def report(view):
    rows = view.get('rows') if type(view) is dict else None
    if type(rows) is not list or len(rows) > LIMIT or type(view.get('full')) is not bool:
        raise ValueError
    for row in rows:
        if (type(row) is not list or len(row) != 4 or not _device(row[0]) or _target(row[1]) != row[1]
                or not _bytes(row[2]) or not _bytes(row[3])):
            raise ValueError
    lines = [tr('Устройство  Получено (байт)  Отправлено (байт)  Куда',
                'Device  Received (bytes)  Sent (bytes)  Destination')]
    for device, host, up, down in sorted(rows, key=lambda row: (row[0], -row[3], row[1])):
        lines.append(f'{device}  {down}  {up}  {host}')
    if not rows:
        lines.append(tr('С полуночи до 06:00 пока нет данных.', 'No data yet for midnight to 06:00.'))
    if view['full']:
        lines.append(tr('Достигнут предел. Показана часть данных.', 'Limit reached. Only part of the traffic is shown.'))
    return '\n'.join(lines)


async def _watch(service, night, allowed):
    from proxy_workbench.unblock.service.jobs import blocking
    while True:
        session = service.connection.session
        core = getattr(session, '_core', None)
        if night.active() and core is not None:
            with suppress(UnblockError, OSError):
                data = await blocking(core.controller._object, '/connections')
                if type(data) is dict:
                    night.sample(data.get('connections') or [], allowed)
        else:
            night.sample([], allowed)
        await asyncio.sleep(2)


def _gateway(data, env):
    """Use the ordinary container entry point, including its wall, signal handlers and shutdown."""
    from proxy_workbench.unblock.service import jobs
    from . import container
    night = Night(gateway=True, enabled=True)
    network = ipaddress.IPv4Network(container.network_info(env)['subnet'])
    allowed = tuple(map(ipaddress.ip_network, container._wall_args(env)[1]))

    def includes(address):
        ip = ipaddress.IPv4Address(address)
        return ip in network and any(ip in prefix for prefix in allowed)

    def start(*args, **kwargs):
        service = container.Service(*args, **kwargs)
        try:
            service.loop.submit(_watch(service, night, includes))
        except BaseException:
            service.close()
            raise
        return service

    @jobs.action('home.night')
    def results(service):
        if service.home is None:
            raise UnblockError('not_running')
        return night.view()

    try:
        return container._run_gateway(data, env, service_factory=start, page_port=container.PAGE_PORT)
    finally:
        jobs.ACTIONS.pop('home.night', None)
        night.close()


def main(argv=None):
    utf8_output()
    args = list(sys.argv[1:] if argv is None else argv)
    if args not in (['--gateway'], ['show']):
        print('python -m proxy_workbench.vpn.home_night {--gateway,show}')
        return 0 if args == ['--help'] else 2
    from proxy_workbench.base import paths
    from proxy_workbench.unblock.service.service import ask
    from . import container
    try:
        if (sys.platform != 'linux' or not Path('/.dockerenv').exists()
                or container.mode_of(os.environ) != 'gateway'):
            raise ValueError
        data = paths.default_data()
        if args == ['show']:
            reply = ask(data / 'unblock', {'action': 'home.night'}, timeout=5)
            if type(reply) is not dict or reply.get('ok') is not True:
                raise ValueError
            print(report(reply))
            return 0
        container.working_folder(data)
        return _gateway(data, os.environ)
    except (OSError, ValueError, UnblockError):
        print(tr('Проверьте запуск шлюза с ночным подсчётом в Docker.',
                 'Check that the Docker gateway is running with night totals enabled.'), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
