"""A Windows 11 per-session hotspot for a console. No persistent Wi-Fi settings are written."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time

from proxy_workbench.unblock.connection import elevated_windows as win
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service.jobs import blocking
from proxy_workbench.unblock.service.tools import Tool
from . import hotspot_winrt
from .hotspot_wall import Wall


def _luid(value):
    return type(value) is int and 0 < value < 2**64


def _digest(value):
    return type(value) is str and re.fullmatch('[a-f0-9]{64}', value)


def _valid(row):
    if type(row) is not dict or set(row) != {'off', 'before', 'vpn', 'guid', 'wifi', 'owner'}:
        return False
    wifi = row['wifi']
    return (row['off'] is True and _digest(row['before']) and _digest(row['owner'])
            and row['before'] != row['owner'] and _luid(row['vpn']) and type(row['guid']) is str
            and re.fullmatch('[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}', row['guid'])
            and type(wifi) is list and 1 <= len(wifi) <= 8 and all(map(_luid, wifi))
            and wifi == sorted(set(wifi)) and row['vpn'] not in wifi)


def _protected(service):
    """Check the configuration actually loaded by the session, including per-app exceptions."""
    connection = service.connection
    if service._closed or not connection.steady():
        return None
    session = connection.session
    view = service.shield.shown(connection.view())
    options = getattr(session, '_loaded', None)
    # Tor carries no UDP: the console would ask for names and hear nothing.
    if (view.get('current') or {}).get('tool') == 'tor':
        return None
    if (view['phase'] == 'connected' and view['device'] and view['way'] in ('key', 'public', 'chain', 'double', 'sealed')
            and (view.get('current') or {}).get('tool') != 'tor'        # It carries no UDP, so a console finds no names.
            and session.closes and session._locked and options and options.tun and options.platform == 'windows'
            and options.mode == 'all' and not (options.direct_apps or options.bypass_addresses or options.fail_open
                                               # With mode='all' and no fragment, desync_port is unused (profile.py).
                                               or options.fragment or options.proving or options.gateway)):
        return session
    return None


class Hotspot:
    def __init__(self, service):
        self.service = service
        self.path = service.folder / 'windows-hotspot.json'
        self.wall = Wall()
        self.lock = threading.Lock()
        self.session = self.record = None
        self.next_check = 0.0
        self.status = 'restore' if os.path.lexists(self.path) else 'off'

    def view(self):
        return dict(status=self.status, running=self.status == 'on')

    def _active(self, found):
        row = self.record
        return (type(found) is dict and set(found) == {'public', 'private', 'owner'}
                and found['public'] == row['guid'] and found['owner'] == row['owner']
                and _luid(found['private']) and found['private'] in row['wifi'])

    def _restore(self):
        from proxy_workbench.integrations.dev import tool_files
        self.status = 'restore'
        self.wall.close()
        saved = tool_files.read(self.path)
        text = saved[0]
        if text is None and self.record is None:
            self.status = 'off'
            return
        if not text or len(text) > 1024:
            raise ValueError
        row = json.loads(text)
        if (not _valid(row) or json.dumps(row, sort_keys=True) != text
                or self.record is not None and row != self.record):
            raise ValueError
        stopped = hotspot_winrt.run('stop', **row)
        if type(stopped) is not dict or stopped.get('off') is not True or stopped.get('before') != row['before']:
            return
        # A failed or interrupted stop must leave the persistent blocks for the next recovery.
        self.wall.remove(row)
        tool_files.write(self.path, saved, None)
        self.session = self.record = None
        self.status = 'off'

    def stop(self):
        with self.lock:
            try:
                if win.administrator():
                    self._restore()
                else:
                    self.status = 'restore'
            except Exception:
                self.status = 'restore'

    async def close(self):
        await blocking(self.stop)

    def refresh(self):
        """The service calls this in its watch. The kernel enforces the block between observations."""
        if not self.lock.acquire(False):
            return
        try:
            if self.status != 'on':
                return
            try:
                if _protected(self.service) is self.session:
                    if time.monotonic() < self.next_check:
                        return
                    self.next_check = time.monotonic() + 30
                    if self._active(hotspot_winrt.run('check', **self.record)):
                        return
            except Exception:
                pass
            self.status = 'restore'
            self.wall.close()
            self.service.loop.submit(self.service.drop('winhot'))
        finally:
            self.lock.release()

    def start(self):
        from proxy_workbench.integrations.dev import tool_files
        if not self.lock.acquire(False):
            return dict(status='busy')
        try:
            if self.status != 'off' or os.path.lexists(self.path):
                if self.status == 'on':
                    return dict(status='on')
                self.status = 'restore'
                return dict(status='restore')
            session = _protected(self.service)
            if session is None:
                return dict(status='vpn')
            if not win.administrator():
                return dict(status='admin')
            before = hotspot_winrt.run('probe')
            if type(before) is not dict:
                return dict(status='failed')
            if before.get('problem') in ('unsupported', 'adapter', 'vpn', 'busy'):
                return dict(status=before['problem'])
            ssid = 'PWB-' + secrets.token_hex(5)
            password = secrets.token_urlsafe(15)
            row = dict(before, owner=hashlib.sha256(ssid.encode('ascii')).hexdigest())
            if not _valid(row) or _protected(self.service) is not session:
                return dict(status='adapter')
            text = json.dumps(row, sort_keys=True)
            tool_files.write(self.path, (None, None), text)
            self.status, self.record = 'restore', row
            if tool_files.read(self.path)[0] != text:
                raise ValueError
            self.wall.protect(row)
            found = hotspot_winrt.run('start', **row, ssid=ssid, password=password)
            if not self._active(found) or _protected(self.service) is not session:
                raise ValueError
            self.session = session
            self.next_check = time.monotonic() + 30
            self.wall.allow(row, found['private'])
            self.status = 'on'
            tool = Tool(self.view, self.close, refresh=self.refresh)
            self.service.loop.run(self.service.hold('winhot', tool))
            return dict(status='on', ssid=ssid, password=password)
        except Exception:
            if self.record is not None:
                try:
                    self._restore()
                except Exception:
                    self.status = 'restore'
            return dict(status='restore' if self.status == 'restore' else 'failed')
        finally:
            self.lock.release()


def panel(service):
    """Only the desktop owner can start it. A restart can only turn it off."""
    if sys.platform != 'win32' or getattr(getattr(service.application, '_unblock', None), 'service', None) is not service:
        return None
    with service._life:
        if not hasattr(service, '_winhot'):
            service._winhot = Hotspot(service)
            if service._winhot.status == 'restore' and not service._closed:
                service.loop.submit(service._winhot.close())
        return service._winhot


def change(service, operation):
    if operation not in ('start', 'stop'):
        raise UnblockError('invalid_request')
    if sys.platform != 'win32' or service.application is None:
        raise UnblockError('disabled')
    service.open()
    spot = panel(service)
    if spot is None:
        raise UnblockError('disabled')
    if operation == 'start':
        return spot.start()
    if not service.loop.run(service.drop('winhot'), 22):
        spot.stop()
    return spot.view()
