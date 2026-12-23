"""Read the same personal Desktop approval as Crawlee, without requiring its SDK."""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, fields
from http.client import HTTPConnection, HTTPException
import json
import os
import re
import sys

from proxy_workbench.sites import browser_check
from proxy_workbench.base import route_policy
from .pages import MonitorError


@dataclass(frozen=True, repr=False)
class DesktopSession:
    api_port: int
    api_token: str
    access_id: str

    def __post_init__(self):
        if (type(self.api_port) is not int or not 1 <= self.api_port <= 65535
                or type(self.api_token) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{43}', self.api_token)
                or type(self.access_id) is not str or not re.fullmatch(r'acc_[0-9a-f]{24}', self.access_id)):
            raise MonitorError('invalid_desktop_session')

    @classmethod
    def from_stdin(cls):
        # The owner token must stay out of argv, the environment and terminal echo.
        try:
            if sys.stdin is not None and not sys.stdin.isatty():
                raw = sys.stdin.read(1025)
                if len(raw) <= 1024:
                    data = json.loads(raw, object_pairs_hook=route_policy.unique_fields)
                    if isinstance(data, dict) and set(data) == {field.name for field in fields(cls)}:
                        return cls(**data)
        except (OSError, ValueError, RecursionError):
            pass
        raise MonitorError('invalid_desktop_session')

    def _post(self, path, body):
        try:
            with closing(HTTPConnection('127.0.0.1', self.api_port, timeout=3)) as conn:
                conn.request('POST', path, json.dumps(body), headers={
                    'Content-Type': 'application/json', 'X-Workbench-Token': self.api_token,
                })
                with conn.getresponse() as response:
                    if response.status == 200:
                        raw = response.read(65537)
                        if len(raw) <= 65536:
                            data = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
                            if isinstance(data, dict):
                                return data
        except (OSError, ValueError, HTTPException, RecursionError):
            pass
        raise MonitorError('desktop_unavailable')

    def approved_route(self, owner):
        try:
            if browser_check.normalize_domain(owner) != owner:
                raise ValueError
        except ValueError:
            raise MonitorError('owned_page_required') from None
        if os.environ.get('PROXY_WORKBENCH_GATEWAY_TOKEN'):
            raise MonitorError('passwordless_gateway_required')
        profile = self._post('/api/developer-export', {'tool': 'browser-use', 'gateway': 'personal'})
        port = profile.get('port')
        if (profile.get('tool') != 'browser-use' or profile.get('gateway') != 'personal'
                or profile.get('approved') != [owner] or type(port) is not int
                or not 1024 <= port <= 65535 or port == self.api_port):
            raise MonitorError('personal_route_unavailable')
        listener = self._post('/api/personal/listener-status', {}).get('listener')
        if (not isinstance(listener, dict) or listener.get('id') != self.access_id
                or listener.get('url') != f'http://127.0.0.1:{port}'
                or listener.get('device_metered') is not True or listener.get('device_revoked', False) is not False):
            raise MonitorError('personal_route_unavailable')
        limits = {}
        for key in ('device_budget', 'budget', 'provider_budget', 'account_budget'):
            if key not in listener:
                continue
            budget = listener[key]
            if (not isinstance(budget, dict) or budget.get('exhausted') is not False
                    or type(budget.get('remaining_bytes')) is not int or type(budget.get('limit_bytes')) is not int
                    or not 0 < budget['remaining_bytes'] <= budget['limit_bytes']):
                raise MonitorError('personal_route_unavailable')
            limits[key] = budget['limit_bytes']
        return port, limits


@dataclass(frozen=True, repr=False)
class TrustedSession(DesktopSession):
    """The owner pins the final port and its original Desktop assignment."""

    port: int
    assignment: str

    def __post_init__(self):
        super().__post_init__()
        if (type(self.port) is not int or not 1024 <= self.port <= 65535 or self.port == self.api_port
                or type(self.assignment) is not str or not re.fullmatch('[a-f0-9]{32}', self.assignment)):
            raise MonitorError('invalid_desktop_session')

    def check_assignment(self):
        view = self._post('/api/network-trust', {'action': 'status'})
        row = view.get('port')
        if (view.get('state') != 'trusted' or view.get('watching') is not True
                or view.get('failed') is not False or view.get('route_failed') is not False
                or not isinstance(row, dict) or row.get('number') != self.port
                or row.get('revocation') != self.assignment or row.get('auto') is not True
                or any(row.get(k) is not False for k in ('paused', 'suspended', 'phone'))):
            raise MonitorError('personal_route_unavailable')
        networks, exits = row.get('networks'), row.get('routes')
        if (not isinstance(networks, list) or not isinstance(exits, list)
                or len(networks) != 2 or len(exits) != 2
                or any(type(n) is not int or n < 0 for n in networks)
                or any(type(n) is not int or n < 1 for n in exits)
                or len(set(networks)) != 2 or len(set(exits)) != 2
                or type(row.get('rule')) is not int or type(row.get('exit')) is not int
                or dict(zip(networks, exits)).get(row['rule']) != row['exit']):
            raise MonitorError('personal_route_unavailable')
        return (networks, exits), row['exit']

    def approved_route(self, owner):
        self.check_assignment()
        port, limits = super().approved_route(owner)
        if port != self.port or 'device_budget' not in limits:
            raise MonitorError('personal_route_changed')
        return port, limits


class AssignedMeter:
    """One device session per command. Share Desktop's refusal hold with browser probes."""

    def __init__(self, desktop, owner, url, limit):
        from ..dev import export as developer_export
        self.desktop = desktop
        self.args = desktop, developer_export._playwright_settings(url, [owner]), owner
        self.mapping, self.exit = desktop.check_assignment()
        self.current = self._read()
        if not self.current.routed or self.current.limit != limit:
            raise MonitorError('personal_route_changed')
        self.measured = 0

    def _read(self, **options):
        from ..mcp.playwright import _meter
        return _meter(*self.args, **options)

    def verify(self, **options):
        current = self._read(**options)
        if (not self.current.same_session(current) or current.left > self.current.left
                or self.desktop.check_assignment() != (self.mapping, self.exit)):
            raise MonitorError('personal_route_changed')
        self.current = current

    def begin(self):
        self.verify(action='browser-begin', revision=self.current.revision)

    def finish(self):
        # Only a complete, verified HTTP 200 may release the reservation.
        before = self.current
        self.verify(action='browser-finish', revision=before.revision, ticket=before.ticket, status=200)
        if self.current.left >= before.left:
            raise MonitorError('measurement_unavailable')
        self.measured += before.left - self.current.left

    def report(self):
        return dict(limit_bytes=self.current.limit, remaining_bytes=self.current.left, measured_bytes=self.measured)
