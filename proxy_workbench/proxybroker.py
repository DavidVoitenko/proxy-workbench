"""ProxyBroker-style queues over one explicit Workbench Fresh JSON file. Offline only."""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
import json
import os
import re
import sys
import time
from typing import NamedTuple

from . import core, personal
from .backup_guard import contains_credential
from .route_policy import unique_fields
from .vpn_conflicts import read_export


_FIELDS = {'proxy', 'country', 'checked_at', 'valid_until', 'latency_ms', 'min_target_reliability'}
_TYPES = ('HTTP', 'HTTPS', 'SOCKS5', 'SOCKS5H')
_COUNTRY = re.compile('[A-Z]{2}')


class BrokerError(ValueError):
    """Fixed codes only. Never copy a path or input row to an error."""


class Geo(NamedTuple):
    code: str | None


@dataclass(frozen=True, slots=True, repr=False)
class Proxy:
    host: str
    port: int
    scheme: str
    geo: Geo
    avg_resp_time: float | None
    checked_at: float
    valid_until: float

    @property
    def types(self):
        # Only the stored endpoint scheme is known. No anonymity level.
        return {self.scheme.upper(): None}

    def __str__(self):
        host = f'[{self.host}]' if ':' in self.host else self.host
        return f'{self.scheme}://{host}:{self.port}'

    def as_json(self):
        return dict(host=self.host, port=self.port, scheme=self.scheme, country=self.geo.code,
                    avg_resp_time=self.avg_resp_time, checked_at=self.checked_at, valid_until=self.valid_until)


def _codes(values, *, countries=False):
    if values is None:
        return None
    if type(values) is str:
        values = [values]
    if type(values) not in (list, tuple, set, frozenset) or not values:
        raise BrokerError('invalid_filter')
    result = set()
    for value in values:
        if type(value) is not str or not value.isascii():
            raise BrokerError('invalid_filter')
        code = value.upper()
        if not (_COUNTRY.fullmatch(code) if countries else code in _TYPES):
            raise BrokerError('invalid_filter')
        result.add(code)
    return result


def _number(value):
    return type(value) in (float, int) and 0 <= value <= sys.float_info.max


def _read(file):
    try:
        path = os.fspath(file)
        if type(path) is not str or '://' in path or path.replace('\\', '/').startswith('//'):
            raise ValueError
        raw = read_export(path)
    except (OSError, ValueError, TypeError):
        raise BrokerError('invalid_file') from None
    try:
        rows = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
        if type(rows) is not list or len(rows) > personal.MAX_ROWS:
            raise ValueError
        result = []
        for row in rows:
            if type(row) is not dict or row.keys() != _FIELDS:
                raise ValueError
            uri, country = row['proxy'], row['country']
            checked, until = row['checked_at'], row['valid_until']
            latency, quality = row['latency_ms'], row['min_target_reliability']
            if (type(uri) is not str or not uri.isascii() or '@' in uri or '%' in uri or contains_credential(uri)
                    or country is not None and (type(country) is not str or not _COUNTRY.fullmatch(country))
                    or not _number(checked) or not _number(until) or not 0 < checked < until < 253402300800
                    or latency is not None and not _number(latency)
                    or quality is not None and (not _number(quality) or quality > 1)):
                raise ValueError
            entry = personal.parse_entry(uri)
            endpoint = entry.endpoint
            if (entry.username is not None or entry.password is not None or uri != endpoint.canonical
                    or endpoint.scheme.upper() not in _TYPES):
                raise ValueError
            if quality:
                result.append(Proxy(endpoint.host, endpoint.port, endpoint.scheme, Geo(country),
                                    None if latency is None else latency / 1000, checked,
                                    min(until, checked + core.DEFAULT_MAX_AGE_SECONDS)))
        return result
    except (ValueError, TypeError, RecursionError, personal.PersonalError):
        raise BrokerError('invalid_results') from None


def _matches(file, types, countries, limit):
    if type(limit) is not int or limit < 0:
        raise BrokerError('invalid_limit')
    protocols = _codes(types)
    regions = _codes(countries, countries=True)
    # Validate the entire input before emitting even the first address.
    seen = set()
    for proxy in _read(file):
        if (protocols is not None and proxy.scheme.upper() not in protocols
                or regions is not None and proxy.geo.code not in regions
                or not proxy.checked_at <= time.time() < proxy.valid_until):
            continue
        if str(proxy) not in seen:
            seen.add(str(proxy))
            yield proxy
            if limit and len(seen) == limit:
                break


class Broker:
    """One local producer. Consume the supplied asyncio.Queue through its None marker."""

    def __init__(self, queue, *, file):
        if not isinstance(queue, asyncio.Queue):
            raise BrokerError('invalid_queue')
        self.queue = queue
        self.file = file

    async def find(self, types=None, countries=None, limit=0):
        """Read a fresh snapshot for each call. There are no background workers."""
        try:
            rows = await asyncio.to_thread(lambda: list(_matches(self.file, types, countries, limit)))
            for row in rows:
                now = time.time()
                if not row.checked_at <= now < row.valid_until:
                    continue
                try:
                    async with asyncio.timeout(row.valid_until - now):
                        await self.queue.put(row)
                except TimeoutError:
                    continue
        except Exception:
            await self.queue.put(None)
            raise
        await self.queue.put(None)

    # Legacy grab callers get the same verified subset, never unchecked rows.
    grab = find


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise BrokerError('invalid_arguments')


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog='proxy-workbench proxybroker', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('find', 'grab'):
        command = commands.add_parser(name, allow_abbrev=False, help='Filter local checked results')
        command.add_argument('--file', required=True, help='Workbench Fresh JSON for your own endpoints')
        command.add_argument('-p', '--types', nargs='+', help='Endpoint schemes: ' + ', '.join(_TYPES))
        command.add_argument('-c', '--countries', nargs='+', help='Two-letter endpoint country codes')
        command.add_argument('-l', '--limit', type=int, default=0, help='Maximum results, 0 for all')
        output = command.add_mutually_exclusive_group()
        output.add_argument('--format', choices=('text', 'json'), default='text')
        output.add_argument('--json', dest='format', action='store_const', const='json')
    return parser


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        rows = list(_matches(args.file, args.types, args.countries, args.limit))
    except BrokerError as error:
        print(json.dumps(dict(error=str(error))), file=sys.stderr)
        return 2
    if args.format == 'json':
        print(json.dumps([row.as_json() for row in rows]))
    else:
        for row in rows:
            print(row)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
