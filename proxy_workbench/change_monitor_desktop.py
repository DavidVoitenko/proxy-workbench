"""Read the same personal Desktop approval as Crawlee, without requiring its SDK."""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
import json
import os
import re
import sys

from . import browser_check, route_policy
from .change_monitor import MonitorError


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
                    if isinstance(data, dict) and set(data) == {'api_port', 'api_token', 'access_id'}:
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
