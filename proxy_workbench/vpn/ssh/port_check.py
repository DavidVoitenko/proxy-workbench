"""One private HTTPS measurement, inside the process owning the SSH listener."""

from __future__ import annotations

import asyncio
import time

from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base import secrets

_RESULTS = {
    'passed',
    'failed',
    'blocked',
    'timeout',
    'connect_timeout',
    'target_unavailable',
    'auth_failed',
    'tls',
    'size_rule',
}
# On Windows every connection starts an SSH client that has to log in first, and OpenSSH itself waits ten seconds.
_LOGIN_SECONDS = 10


def valid(row):
    """Only these counters and known verdicts may cross the worker pipe."""
    if type(row) is not dict or set(row) != {
        'result',
        'status',
        'ms',
        'bytes',
        'checked_at',
    }:
        return False
    status = row['status']
    return (
        type(row['result']) is str
        and row['result'] in _RESULTS
        and (status is None or type(status) is int and 100 <= status <= 599)
        and (row['result'] != 'passed' or status == 200)
        and (row['result'] != 'connect_timeout' or status is None and row['bytes'] == 0)
        and type(row['ms']) is int
        and 0 <= row['ms'] <= 86400000
        and type(row['bytes']) is int
        and 0 <= row['bytes'] <= 262144
        and type(row['checked_at']) is int
        and 0 < row['checked_at'] < 253402300800
    )


async def measure(plan, port, password, current):
    # This endpoint is the worker's own still-bound socket. Never import it
    # or relax the public-address policy for user-supplied personal proxies.
    endpoint = secrets.Endpoint('socks5', '127.0.0.1', port, ip_version=4)
    host = plan['label'] or plan['address']
    url = f'https://{host}:{plan["service"]}/'

    tls_failed = connecting = False

    async def trace(event, info):
        # HTTPX may wrap TLS failures as ConnectError. Keep only the stage.
        nonlocal tls_failed, connecting
        # A read timeout can lose the entire sample, including its status.
        # Require positive evidence of a dial or TLS handshake before GET.
        if event.endswith(('.connect_tcp.started', '.start_tls.started')):
            connecting = True
        elif event.endswith(('.connect_tcp.complete', '.start_tls.complete', '.send_request_headers.started')):
            connecting = False
        if event.endswith('.start_tls.failed'):
            tls_failed = True
        if event.endswith('.connect_tcp.started') and (
            info.get('host'),
            info.get('port'),
        ) != (endpoint.host, port):
            raise ValueError('unexpected_proxy')
        if (
            event.endswith(
                (
                    '.connect_tcp.started',
                    '.start_tls.started',
                    '.send_request_headers.started',
                )
            )
            and not current()
        ):
            raise ValueError('ssh_closed')

    async def watch(request):
        request.extensions['trace'] = trace

    def client(proxy, settings):
        if proxy != endpoint.canonical or not current():
            raise ValueError('ssh_closed')
        auth = ('workbench', password.decode('ascii'))
        instance = personal_check.private_client(endpoint, endpoint.host, auth, settings)
        instance.event_hooks['request'].append(watch)
        return instance

    start = time.monotonic()
    sample = {}
    try:
        config = personal_check.check_config(url, status=200)
        if plan.get('windows'):
            config.update(timeout=config['timeout'] + _LOGIN_SECONDS,
                          connect_timeout=config['connect_timeout'] + _LOGIN_SECONDS)
        (target,) = config['targets']
        async with asyncio.timeout(config['timeout']):
            sample = await proxytool.request_once(
                endpoint.canonical,
                target,
                config,
                proxytool.Rate(0),
                client_factory=client,
            )
        result, _ = personal_check._outcome(sample, secrets.MODE_SOCKS5, target, None)
        if tls_failed and result != 'timeout':
            result = 'tls'
        elif sample.get('error') == 'BODY_TOO_LARGE':
            result = 'size_rule'
        elif result == 'passed':
            wire = sample.get('wire', {})
            if wire.get('selection') != [5, 2] or wire.get('reply') != [5, 0]:
                result = 'failed'
    except TimeoutError:
        result = 'timeout'
    except (ValueError, OSError, RuntimeError):
        result = 'failed'
    if (result == 'timeout' and connecting and not sample.get('headers_sent')
            and sample.get('status') is None and not sample.get('bytes')):
        result = 'connect_timeout'
    return {
        'result': result,
        'status': sample.get('status'),
        'ms': round((time.monotonic() - start) * 1000),
        'bytes': sample.get('bytes', 0),
        'checked_at': int(time.time()),
    }
