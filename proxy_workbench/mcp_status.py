"""Opt-in, read-only MCP tools for local Workbench counters. No proxy or job issuance."""
from __future__ import annotations

import argparse
from collections import deque
from http.client import HTTPConnection, HTTPException
import json
import os
import re
import sys
import threading
import time

from .branding import PRODUCT_VERSION
from .secrets import proxy_authorization, SecretError


class Monitor:
    """Bounded access to two fixed loopback listeners. No URL or port is a tool argument."""

    def __init__(self, *, api_port=8765, gateway_port=8899, per_minute=30,
                 max_bytes=8_000_000, now=time.monotonic):
        if (not all(type(n) is int and 1 <= n <= 65535 for n in (api_port, gateway_port))
                or gateway_port == api_port or not 1 <= per_minute <= 600 or not 1 <= max_bytes <= 500_000_000):
            raise ValueError('invalid monitor limits or ports')
        self.api_port = api_port
        self.gateway_port = gateway_port
        self._now = now
        self._minutes = deque()
        self._rate = per_minute
        self._remaining = max_bytes
        self._lock = threading.Lock()

    def _read(self, path, *, gateway=False, key=False):
        with self._lock:
            now = self._now()
            while self._minutes and self._minutes[0] <= now - 60:
                self._minutes.popleft()
            if len(self._minutes) >= self._rate or self._remaining <= 0:
                return {'error': 'monitor_limit'}
            self._minutes.append(now)
            port = self.gateway_port if gateway else self.api_port
            conn = HTTPConnection('127.0.0.1', port, timeout=3)
            try:
                headers = {'Accept': 'application/json', 'Accept-Encoding': 'identity'}
                if key:
                    token = os.environ.get('PROXY_WORKBENCH_MCP_KEY', '')
                    if not token:
                        return {'error': 'job_key_required'}
                    headers['Authorization'] = 'Bearer ' + token
                if gateway:
                    secret = os.environ.get('PROXY_WORKBENCH_MCP_GATEWAY_TOKEN')
                    if secret:
                        headers['Proxy-Authorization'] = proxy_authorization('workbench', secret)
                conn.request('GET', path, headers=headers)
                with conn.getresponse() as response:
                    if response.status in (401, 403, 407):
                        return {'error': 'access_denied'}
                    if response.status == 429:
                        return {'error': 'service_limit'}
                    if response.status != 200:
                        return {'error': 'service_unavailable'}
                    cap = min(self._remaining, 256 * 1024)
                    length = response.getheader('Content-Length')
                    if length is None or not length.isdecimal() or not 0 < int(length) <= cap:
                        return {'error': 'response_limit'}
                    self._remaining -= int(length)
                    payload = response.read(int(length))
                    if len(payload) != int(length):
                        return {'error': 'invalid_response'}
                    value = json.loads(payload)
                    return value if isinstance(value, dict) else {'error': 'invalid_response'}
            except (OSError, ValueError, RecursionError, HTTPException, SecretError):
                return {'error': 'unavailable'}
            finally:
                conn.close()

    @staticmethod
    def _project(value, fields):
        if 'error' in value:
            # Even a successful HTTP response can contain untrusted content.
            code = value['error']
            allowed = ('monitor_limit', 'access_denied', 'service_limit', 'service_unavailable',
                       'response_limit', 'invalid_response', 'unavailable', 'job_key_required')
            return {'error': code if code in allowed else 'invalid_response'}
        return {k:value[k] for k in fields if type(value.get(k)) is int and 0 <= value[k] <= 2**63 - 1}

    def pool(self):
        value = self._read('/v1/health')
        result = self._project(value, ('available',))
        if 'error' not in result:
            if value.get('state') not in ('ok', 'error') or 'available' not in result:
                return {'error': 'invalid_response'}
            result['state'] = value['state']
        return result

    def gateway(self):
        result = self._project(self._read('/status', gateway=True),
                               ('connections', 'failed', 'retries', 'active', 'proxies', 'available', 'resting'))
        return result if 'available' in result or 'error' in result else {'error': 'invalid_response'}

    def job(self, job_id):
        if not isinstance(job_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', job_id):
            return {'error': 'invalid_job'}
        value = self._read('/v1/jobs/' + job_id + '?progress=true', key=True)
        counters = self._project(value, ('checked', 'pending', 'passed', 'requests', 'bytes', 'active_requests'))
        if 'error' not in counters:
            state = value.get('state')
            if state not in ('queued', 'running', 'paused', 'cancelled', 'failed', 'succeeded', 'partial'):
                return {'error': 'invalid_response'}
            counters['state'] = state
        return counters


def build_server(monitor):
    from mcp.server import MCPServer
    from mcp.types import ToolAnnotations
    server = MCPServer('Proxy Workbench status', version=PRODUCT_VERSION)
    policy = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)

    @server.tool(annotations=policy)
    def pool_status() -> dict:
        """Return the number of available matches in the local publication."""
        return monitor.pool()

    @server.tool(annotations=policy)
    def gateway_status() -> dict:
        """Return aggregate local gateway counters without client or proxy addresses."""
        return monitor.gateway()

    @server.tool(annotations=policy)
    def job_status(job_id: str) -> dict:
        """Read counters for a known job using the operator's scoped jobs.read key."""
        return monitor.job(job_id)

    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--api-port', type=int, default=8765)
    parser.add_argument('--gateway-port', type=int, default=8899)
    parser.add_argument('--per-minute', type=int, default=30)
    parser.add_argument('--max-bytes', type=int, default=8_000_000)
    try:
        monitor = Monitor(**vars(parser.parse_args(argv)))
    except ValueError as exc:
        parser.error(str(exc))
    try:
        server = build_server(monitor)
    except ImportError:
        print('Install the optional proxy-workbench[mcp] dependencies first.', file=sys.stderr)
        return 2
    server.run(transport='stdio')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
