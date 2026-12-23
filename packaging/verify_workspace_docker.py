"""Read on stdin by test_workspace_docker152.py inside an isolated test container."""
from contextlib import closing
import http.client
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys

from proxy_workbench.web.api import server as api
from proxy_workbench.gateway import container_health
from proxy_workbench.workspace import plan as workspace_plan


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def read(path, token):
    with closing(http.client.HTTPConnection('127.0.0.1', 8765, timeout=5)) as client:
        client.request('GET', path, headers={'Authorization': 'Bearer ' + token})
        with client.getresponse() as response:
            require(response.status == 200, f'{path} HTTP {response.status}')
            return json.load(response)


def probe(data):
    token = os.environ[container_health.API_TOKEN]
    require(read('/status', token)['available'] == 0, 'expected a fresh workspace')
    # The environment token only reads status and public exports. Issue a disposable
    # local read key for the two v1 resources without sending it outside this process.
    keys = api.key_manager(data)
    with closing(keys.conn):
        issued = keys.bootstrap_admin(local_trusted=True, name='fixture-reader',
                                      permissions=['pools.read', 'schedules.read'])
    pools = read('/v1/pools', issued.secret)['items']
    schedules = read('/v1/schedules', issued.secret)['items']
    for path in data.rglob('*'):
        if path.is_file():
            content = path.read_bytes()
            require(token.encode() not in content and issued.secret.encode() not in content,
                    'a plaintext key was saved')
    return {'pools': pools, 'schedules': schedules}


def restored(data, fmt):
    portable = data.parent / ('portable.' + fmt)
    model = workspace_plan.load_plan(portable, yaml=fmt == 'yaml')
    require('runtime' not in model.normalized_doc, 'runtime binding was exported')
    require(b'fixture-reader' not in portable.read_bytes(), 'key name was exported')
    with closing(sqlite3.connect((data / 'proxies.sqlite3').as_uri() + '?mode=ro', uri=True)) as conn:
        keys = conn.execute('SELECT count(*) FROM api_keys').fetchone()[0]
    # The driver checks all captured output for its synthetic environment token.
    return {'restored_keys': keys, 'portable': portable.read_text(encoding='utf-8')}


def main():
    require([name for _, name in socket.if_nameindex()] == ['lo'], 'expected loopback only')
    require((os.getuid(), os.getgid()) == (10001, 10001), 'wrong image user')
    require(os.statvfs('/').f_flag & os.ST_RDONLY, 'writable root')
    root = Path('/app/data')
    require(root.is_mount(), 'missing workspace volume')
    if sys.argv[1] == 'api':
        data = root / 'workspace'
        require(os.environ['PROXY_WORKBENCH_DATA'] == str(data), 'wrong API workspace')
        result = probe(data)
    else:
        require(container_health.API_TOKEN not in os.environ, 'setup container received API token')
        result = restored(root / 'restored', sys.argv[1])
    print(json.dumps(result))


if __name__ == '__main__':
    main()
