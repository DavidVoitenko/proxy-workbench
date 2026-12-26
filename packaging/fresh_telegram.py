"""Check public SOCKS5 and MTProxy endpoints twice for the servers branch.

    python packaging/fresh_telegram.py --out-dir DIR

Only the initial req_pq_multi exchange, without an account or a login.
https://core.telegram.org/mtproto/mtproto-transports#intermediate
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import struct
import sys
import time
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from itertools import zip_longest
from pathlib import Path
from urllib.parse import urlencode

_PACKAGING = str(Path(__file__).resolve().parent)
if _PACKAGING not in sys.path:
    sys.path.insert(0, _PACKAGING)
from fresh_proxies import fresh_servers, parse_global_proxy
from public_stats import get_bytes, unique

from proxy_workbench.integrations.telegram import probe, profile
from proxy_workbench.unblock.ways import telegram_ws

SOURCES = {
    'socks5': 'https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt',
    'mtproto': 'https://raw.githubusercontent.com/0xRadikal/Free-Telegram-Proxy/main/top100.txt',
}
MAX_SOURCE = 128 * 1024
MAX_SNAPSHOT = 32 * 1024
PER_SOURCE = 64
WORKERS = 12
TIMEOUT = 3
PAUSE = 10
LIMIT = 20


@dataclass(frozen=True)
class Proxy:
    server: str
    port: int
    secret: bytes = field(default=b'', repr=False)

    def fields(self):
        fields = {'server': self.server, 'port': self.port}
        if self.secret:
            fields['secret'] = probe.encode_secret(self.secret)
        return fields

    def link(self):
        return ('tg://proxy?' if self.secret else 'tg://socks?') + urlencode(self.fields())


def candidates(kind, raw, unwanted):
    if kind not in SOURCES or not isinstance(raw, bytes) or len(raw) > MAX_SOURCE:
        return []
    found = {}
    for data in raw.splitlines()[:2048]:
        if not 1 <= len(data) <= 1024 or not data.isascii():
            continue
        line = data.decode('ascii').strip()
        secret = b''
        if kind == 'mtproto':
            try:
                host, port, secret = profile._any_mtproto(line)
            except ValueError:
                continue
            line = f'{host}:{port}'
        if not re.fullmatch(r'[0-9.]{7,15}:[1-9][0-9]{0,4}', line):
            continue
        parsed = parse_global_proxy(line)
        if not parsed:
            continue
        _, ip, port, _ = parsed
        if not fresh_servers.left_out.wanted_out([ip], unwanted):
            found.setdefault(ip, Proxy(ip, port, secret))
        if len(found) == PER_SOURCE:
            break
    return list(found.values())


async def socks_exchange(item, dc):
    connect = telegram_ws.through_socks(f'socks5://{item.server}:{item.port}')
    reader, writer = await connect(telegram_ws.DIRECT[dc], 443)
    try:
        nonce = os.urandom(16)
        msg_id = ((time.time_ns() << 32) // 1_000_000_000) & ~3
        writer.write(telegram_ws.INTERMEDIATE + struct.pack('<IQQII16s', 40, 0, msg_id, 20, probe._REQUEST, nonce))
        await writer.drain()
        length = int.from_bytes(await reader.readexactly(4), 'little')
        if not 4 <= length <= 512 or length % 4:
            return 'invalid_reply'
        return probe._response(await reader.readexactly(length), nonce)
    finally:
        writer.close()
        with suppress(OSError):
            await writer.wait_closed()


async def measure(items, dc):
    pending = iter(items)
    passed = {}
    limited = False

    async def worker():
        nonlocal limited
        for item in pending:
            if limited:
                return
            start = time.monotonic()
            try:
                async with asyncio.timeout(TIMEOUT):
                    if item.secret:
                        # MTProxy selects DC 2 in the transport header.
                        result = await probe._exchange(item.server, item.port, item.secret, {})
                    else:
                        result = await socks_exchange(item, dc)
            except (OSError, EOFError, ValueError):
                continue
            if result == 'rate_limited':
                limited = True
            if result == 'response_received':
                passed[item] = max(1, round((time.monotonic() - start) * 1000))

    async with asyncio.TaskGroup() as group:
        for _ in range(min(WORKERS, len(items))):
            group.create_task(worker())
    return passed, limited


async def check():
    unwanted = fresh_servers.left_out.load()
    async with asyncio.TaskGroup() as group:
        downloads = {k: group.create_task(get_bytes(url, limit=MAX_SOURCE)) for k, url in SOURCES.items()}
    lists = [candidates(k, task.result(), unwanted) for k, task in downloads.items()]
    items = [item for pair in zip_longest(*lists) for item in pair if item]
    first, limited = await measure(items, 2)
    if not first or limited:
        return []
    await asyncio.sleep(PAUSE)
    second, _ = await measure(first, 4)
    return [(item, first[item], ms) for item, ms in second.items()]


def write_lists(folder, results, checked_at):
    rows, links, seen = [], [], set()
    for item, first, second in sorted(results, key=lambda x: (max(x[1:]), sum(x[1:]), x[0].server, x[0].port)):
        if item.server in seen:
            continue
        seen.add(item.server)
        rows.append(dict(kind='mtproto' if item.secret else 'socks5', **item.fields(),
                         first_ms=first, second_ms=second, latency_ms=max(first, second)))
        links.append(item.link())
        if len(rows) == LIMIT:
            break
    doc = {'schema': 1, 'checked_at': checked_at, 'proxies': rows, 'sources': SOURCES,
           'licenses': {kind: 'MIT' for kind in SOURCES}}
    folder.mkdir(parents=True, exist_ok=True)
    fresh_servers._atomic_write(folder / 'telegram.txt', ''.join(link + '\n' for link in links))
    fresh_servers._atomic_write(folder / 'telegram.json', json.dumps(doc, indent=2) + '\n')
    return len(rows)


def sync(new_dir, out_dir, now):
    """Rebuild both files from this run only. Never copy links or stale results."""
    path = new_dir / 'telegram.json'
    try:
        if path.is_symlink() or not path.is_file():
            return 0
        with path.open('rb') as handle:
            raw = handle.read(MAX_SNAPSHOT + 1)
        if len(raw) > MAX_SNAPSHOT:
            return 0
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=unique)
        if type(doc) is not dict or type(doc.get('schema')) is not int or doc['schema'] != 1:
            return 0
        stamp, rows = doc.get('checked_at'), doc.get('proxies')
        if type(stamp) is not str or len(stamp) != 20 or type(rows) is not list or len(rows) > LIMIT:
            return 0
        dt = datetime.strptime(stamp, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=UTC)
        if dt.strftime('%Y-%m-%dT%H:%M:%SZ') != stamp or not now - timedelta(hours=1) <= dt <= now + timedelta(minutes=5):
            return 0
        unwanted = fresh_servers.left_out.load()
        results = []
        for row in rows:
            if type(row) is not dict or row.get('kind') not in ('socks5', 'mtproto'):
                continue
            host, port = row.get('server'), row.get('port')
            first, second = row.get('first_ms'), row.get('second_ms')
            if (type(host) is not str or len(host) > 15 or type(port) is not int or not 1 <= port <= 65535
                    or any(type(ms) is not int or not 1 <= ms <= 60000 for ms in (first, second))):
                continue
            parsed = parse_global_proxy(f'{host}:{port}')
            if not parsed or parsed[1] != host or fresh_servers.left_out.wanted_out([host], unwanted):
                continue
            secret = b''
            if row['kind'] == 'mtproto':
                encoded = row.get('secret')
                if type(encoded) is not str or len(encoded) > 398:
                    continue
                try:
                    secret = probe.decode_secret(encoded)
                except ValueError:
                    continue
            elif 'secret' in row:
                continue
            results.append((Proxy(host, port, secret), first, second))
    except (OSError, ValueError, RecursionError):
        return 0
    return write_lists(out_dir / 'proxies', results, stamp)


def run(folder):
    try:
        results = asyncio.run(check())
        stamp = datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')
        count = write_lists(folder, results, stamp)
    except (OSError, ValueError, ExceptionGroup) as exc:
        print(f'Telegram check failed ({type(exc).__name__}).', file=sys.stderr)
        return 1
    print(f'Telegram proxies checked twice: {count}')
    return 0 if count else 2


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--out-dir', type=Path, required=True)
    raise SystemExit(run(parser.parse_args().out_dir))
