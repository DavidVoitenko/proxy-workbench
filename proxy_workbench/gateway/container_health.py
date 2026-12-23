"""Local Docker checks without external destinations or credential output."""
import argparse
from contextlib import closing
import http.client
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

from proxy_workbench.base.secrets import SOCKS5_FIELD_MAX, proxy_authorization


API_TOKEN = 'PROXY_WORKBENCH_API_TOKEN'
GATEWAY_TOKEN = 'PROXY_WORKBENCH_GATEWAY_TOKEN'


def _credential(env, name):
    token = env.get(name, '')
    if not (token and token.isascii() and token.isprintable() and token == token.strip()):
        raise ValueError(f'Set {name} to printable ASCII without surrounding whitespace.')
    if name == GATEWAY_TOKEN and len(token) > SOCKS5_FIELD_MAX:
        raise ValueError('The gateway password must fit SOCKS5 (255 bytes).')
    return token


def gateway_options(env):
    from .server import STRATEGIES

    _credential(env, GATEWAY_TOKEN)
    strategy = env.get('PW_ROTATE', 'round-robin')
    try:
        limit = int(env.get('PW_MAX_PER_PROXY', '0'))
        ttl = float(env.get('PW_SESSION_TTL', '10')) * 60
    except ValueError:
        raise ValueError('Invalid PW_MAX_PER_PROXY or PW_SESSION_TTL.') from None
    if strategy not in STRATEGIES or limit < 0 or not math.isfinite(ttl) or ttl < 0:
        raise ValueError('Invalid PW_ROTATE, PW_MAX_PER_PROXY or PW_SESSION_TTL.')
    return dict(strategy=strategy, max_per_proxy=limit, session_ttl=ttl)


def preflight(data, env):
    api = _credential(env, API_TOKEN)
    gateway_options(env)
    gateway = env[GATEWAY_TOKEN]
    if api == gateway:
        raise ValueError('The API token and gateway password must differ.')
    # A one-shot check with restart: unless-stopped would run continuously.
    try:
        interval = float(env.get('PW_WATCH_MINUTES', '30'))
    except ValueError:
        interval = 0
    if not math.isfinite(interval) or interval <= 0:
        raise ValueError('PW_WATCH_MINUTES must be positive.')
    # Refuse an unwritable existing volume. Never replace, migrate or chown it.
    with tempfile.TemporaryFile(dir=data):
        pass
    for name in ('proxies.sqlite3', 'proxies.sqlite3-wal', 'proxies.sqlite3-shm', 'exports'):
        target = data / name
        if target.exists() and not os.access(target, os.R_OK | os.W_OK | (os.X_OK if target.is_dir() else 0)):
            raise PermissionError(name)


def database_ready(data):
    # The watcher sleeps between batches. Its DB should remain readable even
    # when the pool has no results. A probe must never create a new DB.
    path = (data / 'proxies.sqlite3').resolve()
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=1)) as db:
        return bool(db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='endpoints'").fetchone())


def service_ready(role, env, *, port=None):
    if role == 'api':
        headers = {'Authorization': 'Bearer ' + env[API_TOKEN]}
        port = port or 8765
    else:
        headers = {'Proxy-Authorization': proxy_authorization('workbench', env[GATEWAY_TOKEN])}
        port = port or 8899
    # A relative /status is handled by the gateway itself. No upstream proxy,
    # environment proxy or redirect target is contacted.
    with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=3)) as client:
        client.request('GET', '/status', headers=headers)
        with client.getresponse() as response:
            if response.status != 200:
                return False
            limit = 1024 * 1024
            raw = response.read(limit + 1)
            if len(raw) > limit:
                return False
            body = json.loads(raw)
    if not isinstance(body, dict) or type(body.get('available')) is not int or body['available'] < 0:
        return False
    if role == 'api':
        return body.get('reader_state') in ('ok', 'missing', 'legacy')
    return type(body.get('proxies')) is int and body['proxies'] >= body['available']


def vpn_ready(data):
    """Whether the connection works now. The process that holds it is asked, and no site is opened for that."""
    from proxy_workbench.unblock.nodes.model import UnblockError
    from proxy_workbench.unblock.service.service import ask

    try:
        session = ask(data / 'unblock', {'action': 'state'}, timeout=8).get('session')
    except UnblockError:                # Nobody holds the connection yet.
        return False
    return isinstance(session, dict) and session.get('phase') == 'connected'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('role', choices=('preflight', 'check', 'api', 'gateway', 'vpn'))
    role = parser.parse_args(argv).role
    data = Path(os.environ.get('PROXY_WORKBENCH_DATA', '/app/data'))
    if role == 'preflight':
        try:
            preflight(data, os.environ)
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 1
        except OSError:
            print('Cannot write the data volume. Check UID/GID access in docs/automation/docker.md.', file=sys.stderr)
            return 1
        return 0
    try:
        ok = (database_ready(data) if role == 'check' else vpn_ready(data) if role == 'vpn'
              else service_ready(role, os.environ))
    except (http.client.HTTPException, OSError, ValueError, KeyError, RecursionError, sqlite3.Error):
        ok = False
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
