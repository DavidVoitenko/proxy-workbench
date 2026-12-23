"""Read on stdin by the isolated Compose acceptance test, inside the image."""
from contextlib import closing
import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import struct
import sys
import time

from proxy_workbench.gateway import container_health as health
from proxy_workbench.base.storage import db
from proxy_workbench.base import paths
from proxy_workbench.gateway.rotation import pools


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def initialize(data):
    require(not any(data.iterdir()), 'refusing to seed a nonempty volume')
    with closing(pools.PoolStore.open(data / db.DB_FILENAME, migrate=db.migrate)) as store:
        for name, desired in (('eu-basic', 5), ('qa-demo', 2)):
            store.create(name, collection_id=db.PUBLIC_COLLECTION_ID, profile_id='fixture', desired=desired)
    (data / 'gui-settings.json').write_text('{"lang": "ru"}', encoding='utf-8')
    now = time.time()
    # Synthetic ranking only. The probes request local status, never a proxy target.
    row = dict(proxy='http://11.0.0.1:8080', reliability=1, min_target_reliability=1,
               latency_ms=100, jitter_ms=1, score=90, successes=3, requests=3,
               checked_at=now, valid_until=now + 3600, samples=[], country=None)
    (data / 'exports').mkdir()
    (data / 'exports/ranked.json').write_text(json.dumps([row]), encoding='utf-8')


def snapshot(data):
    require(health.database_ready(data), 'missing database')
    with closing(pools.PoolStore.open(data / db.DB_FILENAME)) as store:
        targets = [store.get(name).desired for name in ('eu-basic', 'qa-demo')]
    require(targets == [5, 2], 'unexpected saved pools')
    return [hashlib.sha256((data / name).read_bytes()).hexdigest()
            for name in ('gui-settings.json', 'exports/ranked.json')]


def probe(role):
    api = role == 'api'
    token, other = health.API_TOKEN, health.GATEWAY_TOKEN
    if not api:
        token, other = other, token
    require(token in os.environ and other not in os.environ, 'incorrect role credentials')
    headers = ({'Authorization': 'Bearer ' + os.environ[token]} if api else
               {'Proxy-Authorization': health.proxy_authorization('workbench', os.environ[token])})
    for auth in (False, True):
        with closing(http.client.HTTPConnection('127.0.0.1', 8765 if api else 8899, timeout=3)) as client:
            client.request('GET', '/status', headers=headers if auth else {})
            with client.getresponse() as response:
                expected = 200 if auth else (401 if api else 407)
                require(response.status == expected, f'{role} unexpected HTTP {response.status}')
                if auth:
                    require(json.load(response)['available'] == 1, 'saved ranking missing')


def main():
    role = sys.argv[1]
    require(role in ('seed', 'api', 'gateway', 'saved'), 'unknown role')
    data = paths.default_data()
    require(data == Path('/app/data') and data.is_mount(), 'expected a data mount')
    require((os.getuid(), os.getgid()) == (10001, 10001), 'wrong image user')
    require(os.statvfs('/').f_flag & os.ST_RDONLY, 'writable root')
    interfaces = {'lo', 'eth0'} if sys.argv[2:] == ['bridge'] else {'lo'}
    require({name for _, name in socket.if_nameindex()} == interfaces, 'unexpected network interfaces')
    with open(sys.executable, 'rb') as binary:
        header = binary.read(20)
    require(header.startswith(b'\x7fELF\x02\x01'), 'expected 64-bit little-endian ELF')
    runtime = [os.uname().machine, struct.unpack_from('<H', header, 18)[0]]
    if role == 'seed':
        initialize(data)
    if role in ('api', 'gateway'):
        probe(role)
    print(json.dumps({'runtime': runtime, 'saved': snapshot(data)}))


if __name__ == '__main__':
    main()
