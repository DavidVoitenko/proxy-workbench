"""Validate local ProxyBroker filters and select saved results and cursor pages."""
from __future__ import annotations

import asyncio
from dataclasses import replace
import hashlib
import io
import ipaddress
import json
import os
import re
import stat
import struct
import sys
from typing import NamedTuple
from urllib.parse import urlsplit

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base.storage.backup_guard import contains_credential
from proxy_workbench.base.route_policy import unique_fields


_TYPES = ('HTTP', 'HTTPS', 'SOCKS5', 'SOCKS5H')
_REPORT_TYPES = frozenset((*_TYPES, 'SOCKS4', 'CONNECT:80', 'CONNECT:25'))
#: The 0.3.2 protocol names in its display order, with the scheme that reaches each one.
_LIVE_SCHEMES = {'HTTP': 'http', 'HTTPS': 'http', 'SOCKS4': 'socks4', 'SOCKS5': 'socks5',
                 'CONNECT:80': 'http', 'CONNECT:25': 'http'}
#: A list of the user's own to check now, for example a report of `grab --public`. 0.3.2 has no cap.
_LIVE_ROWS = 100_000
_HTTP_LEVELS = {'transparent': 'Transparent', 'anonymous': 'Anonymous', 'elite': 'High'}
_REPORT_HTTP_LABELS = frozenset(f'HTTP: {level}' for level in _HTTP_LEVELS.values())
_STRICT_TYPES = frozenset(('HTTP', 'HTTPS', 'SOCKS5'))
_COUNTRY = re.compile('[A-Z]{2}')
_IPV4_COLUMNS = re.compile(r'((?:[0-9]{1,3}\.){3}[0-9]{1,3})(?:[ \t]+|[,;][ \t]*)([1-9][0-9]{1,4})')
_REPORT_LINE = re.compile(
    r'<Proxy (?:[A-Z]{2}|--|\?) (?:[0-9]+\.[0-9]{2}s|\?) '
    r'\[(?P<types>[A-Za-z0-9:, ]*)\] (?P<address>[^<>\s/]+)>'
)
_MAX_PAGE = 100
_CURSOR = re.compile(r'q1[0-9a-f]{84}')  # 10-byte position and SHA-256 checksum
_UNSET = object()
_FILE_STREAMS = (io.TextIOWrapper, io.BufferedReader, io.BufferedRandom, io.FileIO)
_ADDRESS_STREAMS = (io.StringIO, io.BytesIO, *_FILE_STREAMS)


class BrokerError(ValueError):
    """Fixed codes only. Never copy a path or input row to an error."""


def _number(value):
    return type(value) in (float, int) and 0 <= value <= sys.float_info.max


def _local_path(file):
    try:
        path = os.fspath(file)
        if type(path) is not str or '://' in path or path.replace('\\', '/').startswith('//'):
            raise ValueError
        return path
    except (ValueError, TypeError):
        raise BrokerError('invalid_file') from None


def _valid_metadata(country, checked, until, latency):
    return ((country is None or type(country) is str and _COUNTRY.fullmatch(country))
            and _number(checked) and _number(until) and 0 < checked < until < 253402300800
            and (latency is None or _number(latency)))


def _codes(values, *, countries=False, allowed=_TYPES):
    if values is None:
        return None
    if type(values) is str:
        values = [values]
    if not countries and type(values) is dict:
        values = list(values.items())
    if type(values) not in (list, tuple, set, frozenset) or not values:
        raise BrokerError('invalid_filter')
    result = set()
    for value in values:
        # A bare protocol and a (protocol, None) pair are interchangeable.
        if not countries and type(value) in (tuple, list) and len(value) == 2 and value[1] is None:
            value = value[0]
        if type(value) is not str or not value.isascii():
            raise BrokerError('invalid_filter')
        code = value.upper()
        if not (_COUNTRY.fullmatch(code) if countries else code in allowed):
            raise BrokerError('invalid_filter')
        result.add(code)
    return result


def _find_types(types, judges, allowed=_TYPES):
    """Split only HTTP level pairs. Address hints and account schemes still use _codes."""
    if type(types) is dict:
        types = list(types.items())
    if type(types) not in (list, tuple, set, frozenset):
        return _codes(types, allowed=allowed), None
    names, levels = [], None
    for item in types:
        if type(item) in (list, tuple) and len(item) == 2 and item[1] is not None:
            item, values = item
            if (judges is None or levels is not None or type(item) is not str
                    or not item.isascii() or item.upper() != 'HTTP'):
                raise BrokerError('invalid_filter')
            if type(values) is str:
                values = values.split()
            if (type(values) not in (list, tuple, set, frozenset) or not values
                    or any(type(v) is not str or not v.isascii() or v.title() not in _HTTP_LEVELS.values()
                           for v in values)):
                raise BrokerError('invalid_filter')
            levels = frozenset(v.title() for v in values)
        names.append(item)
    requested = _codes(names, allowed=allowed)
    if levels and len(names) != len(requested):
        raise BrokerError('invalid_filter')
    return requested, levels


def _serve_levels(types, prefer_connect):
    """Split a level that must be measured from the schemes of the stored account.

    A CONNECT listener never sends the absolute-form request that a level
    describes, so prefer_connect keeps the older reading of these pairs.
    """
    if type(types) is dict:
        types = list(types.items())
    if (prefer_connect is True or type(types) not in (list, tuple, set, frozenset)
            or not any(type(item) in (list, tuple) and len(item) == 2 and item[1] is not None for item in types)):
        return types, None
    requested, levels = _find_types(types, ())
    return sorted(requested), levels


def _post_scheme(post, verify_ssl):
    # The adapter never runs a POST. Choose one exact evidence contract
    # for the invocation, including any filters imposed by its host.
    return ('https' if verify_ssl else 'http') if post else None


def _protocols(types, strict, source, verified_types=False, verify_ssl=False, judges=None):
    if type(strict) is not bool or strict and (source is None or types is None):
        raise BrokerError('unsupported_mode')
    requested, levels = _find_types(types, judges)
    if (verified_types or verify_ssl) and source is None:
        raise BrokerError('unsupported_mode')
    if (strict or verified_types or verify_ssl) and requested and not requested <= _STRICT_TYPES:
        raise BrokerError('unsupported_mode')
    if verify_ssl and requested and not requested.intersection(('HTTPS', 'SOCKS5')):
        raise BrokerError('invalid_arguments')
    return requested, levels


def _serve_protocols(types, prefer_connect):
    # Legacy non-strict types are alternatives. A CONNECT:80 listener
    # qualifies solely on that branch, never on an unmeasured HTTP level.
    if prefer_connect is not True or type(types) not in (list, tuple, set, frozenset):
        return _codes(types)
    if not any(type(item) is str and item.upper() == 'CONNECT:80' for item in types):
        return _codes(types)
    schemes = {'HTTP', 'HTTPS'}
    for value in types:
        if type(value) is str and value.upper() == 'CONNECT:80':
            continue
        if (type(value) in (tuple, list) and len(value) == 2 and value[0] == 'HTTP'
                and value[1] in ('High', 'Anonymous', 'Transparent')):
            continue  # Unavailable alternative. Never a qualification.
        schemes.update(_codes([value]))
    return schemes


def _quality_limits(min_req_proxy, max_error_rate, http_allowed_codes, max_resp_time, max_tries):
    from proxy_workbench.gateway.rotation.broker_limits import Limits
    if type(max_tries) is not int or not 1 <= max_tries <= 3:
        raise BrokerError('unsupported_mode')
    if min_req_proxy is None and max_error_rate is None and http_allowed_codes is None and max_tries == 1:
        return None
    values = dict(min_req_proxy=min_req_proxy, max_error_rate=max_error_rate, http_allowed_codes=http_allowed_codes,
                  max_resp_time=max_resp_time, max_tries=max_tries)
    try:
        return Limits.parse({name: value for name, value in values.items() if value is not None})
    except ValueError:
        raise BrokerError('unsupported_mode') from None


def _serve_filter(types, countries, limit, max_resp_time=None, *, prefer_connect=False,
                  strict=False, addresses=None, providers=None):
    """Apply the legacy pool cap and filters to exactly one approved upstream."""
    if type(limit) is not int or limit <= 0:
        raise BrokerError('invalid_limit')
    if max_resp_time is not None and (not _number(max_resp_time) or max_resp_time == 0):
        raise BrokerError('invalid_response_time')
    if type(strict) is not bool or strict and types is None:
        raise BrokerError('unsupported_mode')
    # Strict admission is about the account's one stored transport. Never
    # interpret CONNECT:80 or a requested level as extra measured schemes.
    schemes = _codes(types) if strict else _serve_protocols(types, prefer_connect)
    regions = _codes(countries, countries=True)

    def matches(item):
        uri = item['proxy']
        scheme = uri.partition(':')[0].upper()
        return ((schemes is None or scheme in schemes and (not strict or schemes == {scheme}))
                and _selected_uri(uri, addresses) and _selected_uri(uri, providers)
                and (regions is None or item['country'] in regions)
                and (max_resp_time is None or _number(item.get('latency_ms'))
                     and item['latency_ms'] / 1000 <= max_resp_time))

    return matches


def _check_defaults(timeout, max_conn, max_tries, judges, verify_ssl, *, personal=False, streams=False,
                    max_concurrent_conn=_UNSET, attempts_conn=_UNSET):
    # Accept deprecated 0.3.2 constructor keywords only as explicit offline
    # defaults. A second spelling can never override an unsupported setting.
    for value, default in ((max_concurrent_conn, 200), (attempts_conn, 3)):
        if value is not _UNSET and (personal or type(value) is not int or value != default):
            raise BrokerError('unsupported_mode')
    # Explicit legacy defaults remain valid. Only an async personal lease
    # can constrain its own loopback connections to tighter bounds.
    if (type(timeout) is not int or timeout != 8 and not (streams and 1 <= timeout <= 3)
            or type(max_conn) is not int or max_conn != 200 and not (streams and 1 <= max_conn <= 24)
            or type(max_tries) is not int or max_tries != 3 and not (personal and max_tries == 1)
            or personal and judges is not None or type(verify_ssl) is not bool):
        raise BrokerError('unsupported_mode')


def _judge_urls(values, *, smtp=False):
    """Validate exact judge URLs. Only a live check of CONNECT:25 can use smtp://host."""
    from proxy_workbench.proxies.checks import anonymity

    if type(values) is str:
        values = [values]
    if type(values) not in (list, tuple, set, frozenset) or not 1 <= len(values) <= 64:
        raise BrokerError('invalid_arguments')
    for url in values:
        try:
            if (type(url) is not str or any(c.isspace() or not c.isprintable() for c in url)
                    or '#' in url or '\\' in url or urlsplit(url).username is not None or contains_credential(url)):
                raise ValueError
            if smtp and url.lower().startswith('smtp://'):
                parts = urlsplit(url)
                if not parts.hostname or parts.port not in (None, 25) or parts.path not in ('', '/') or parts.query:
                    raise ValueError
            elif not anonymity.validate_judge(dict(judge_url=url)):
                raise ValueError
        except (ValueError, RecursionError):
            raise BrokerError('invalid_arguments') from None
    return tuple(dict.fromkeys(values))


def _judges(values, source):
    """Keep the caller's exact URL choices out of Broker objects and diagnostics."""
    if values is None:
        return None
    if source is None:
        raise BrokerError('unsupported_mode')
    return frozenset(hashlib.sha256(url.encode()).hexdigest() for url in _judge_urls(values))


def _dnsbl(values, source, *, cli=False):
    if values is None:
        return None
    from .dnsbl import zones

    try:
        selected = zones(values)
    except ValueError:
        raise BrokerError('invalid_arguments' if cli else 'invalid_filter') from None
    if source is None:
        raise BrokerError('unsupported_mode')
    return selected


def _pipe_block(fd, size):
    if os.name == 'nt':
        import _winapi
        import msvcrt

        # Windows select() only supports sockets. Peek before a single
        # bounded raw read, including on 3.11 without nonblocking pipes.
        try:
            available, _ = _winapi.PeekNamedPipe(msvcrt.get_osfhandle(fd), 0)
        except BrokenPipeError:
            return b''
        if not available:
            return None
        size = min(size, available)
    try:
        return os.read(fd, size)
    except BlockingIOError:
        return None


def _pipe_text(stream):
    """Yield None while waiting, then one complete ASCII filter at EOF."""
    from .queue import _PIPE_SECONDS, time

    deadline = time.monotonic() + _PIPE_SECONDS
    raw = bytearray()
    while time.monotonic() < deadline:
        fd = stream.fileno()
        remaining = personal.MAX_INPUT + 1 - len(raw)
        restore = os.name == 'posix' and os.get_blocking(fd)
        if restore:
            os.set_blocking(fd, False)
        try:
            block = _pipe_block(fd, min(65536, remaining))
            if block == b'':
                # A previous readline() can leave a prefix in both text and
                # binary buffers. Only ask the wrapper to drain it at EOF.
                prefix = stream.read(remaining)
        finally:
            # Never suspend the producer with a modified descriptor.
            if restore:
                os.set_blocking(fd, True)
        if block is None:
            yield None
        elif not block:
            if type(prefix) is bytes:
                prefix = prefix.decode('ascii')
            if type(prefix) is not str or not prefix.isascii() or len(prefix) >= remaining:
                raise ValueError
            yield prefix + raw.decode('ascii')
            return
        else:
            raw.extend(block)
            if len(raw) > personal.MAX_INPUT:
                raise ValueError
    raise ValueError


def _is_pipe(stream):
    if type(stream) not in _FILE_STREAMS:
        return False
    try:
        binary = stream.buffer if type(stream) is io.TextIOWrapper else stream
        raw = binary.raw if type(binary) in (io.BufferedReader, io.BufferedRandom) else binary
        if type(raw) is not io.FileIO or not stream.readable():
            raise ValueError
        if type(stream) is io.TextIOWrapper and stream.errors != 'strict' and not (
                stream is sys.stdin and stream.errors == 'surrogateescape'):
            raise ValueError
        info = os.fstat(stream.fileno())
        if stat.S_ISFIFO(info.st_mode):
            return True
        if not stat.S_ISREG(info.st_mode) or info.st_size > personal.MAX_INPUT:
            raise ValueError
        return False
    except (OSError, ValueError, TypeError):
        raise BrokerError('invalid_filter') from None


async def _async_input(data):
    # Keep pipe waits cancellable. A worker left behind by to_thread could
    # consume the caller's next input after broker.stop().
    if not _is_pipe(data):
        return data
    try:
        for text in _pipe_text(data):
            if text is not None:
                return text
            await asyncio.sleep(0.01)
    except (OSError, ValueError, TypeError):
        raise BrokerError('invalid_filter') from None


def _address_stream(stream):
    """Consume only bounded local input from the caller's current position."""
    from .queue import time

    try:
        if _is_pipe(stream):
            for text in _pipe_text(stream):
                if text is not None:
                    return text
                time.sleep(0.01)
        text = stream.read(personal.MAX_INPUT + 1)
        if type(text) is bytes:
            text = text.decode('ascii')
        if type(text) is not str or not text.isascii():
            raise ValueError
        return text
    except (OSError, ValueError, TypeError):
        raise BrokerError('invalid_filter') from None


class _VerifiedAddresses(NamedTuple):
    plain: set[str]
    hints: dict[str, list[set[str]]]


def _report_pair(row):
    """Validate a 0.3.2 Proxy.as_json() record, retaining no old evidence."""
    if type(row) is not dict or row.keys() != {'host', 'port', 'geo', 'types', 'avg_resp_time', 'error_rate'}:
        raise BrokerError('invalid_filter')
    latency, rate = row['avg_resp_time'], row['error_rate']
    if (type(row['port']) is not int or latency is not None and not _number(latency)
            or rate is not None and (not _number(rate) or rate > 1)):
        raise BrokerError('invalid_filter')

    location = row['geo']
    if type(location) is not dict or location.keys() != {'country', 'region', 'city'}:
        raise BrokerError('invalid_filter')
    country, region = location['country'], location['region']
    if any(type(part) is not dict or part.keys() != {'code', 'name'} for part in (country, region)):
        raise BrokerError('invalid_filter')
    for value in (country['code'], country['name'], region['code'], region['name'], location['city']):
        if value is not None and (type(value) is not str or not 1 <= len(value) <= 256
                                  or not value.isprintable() or '@' in value or contains_credential(value)):
            raise BrokerError('invalid_filter')
    if country['code'] not in (None, '--') and not _COUNTRY.fullmatch(country['code']):
        raise BrokerError('invalid_filter')

    types = row['types']
    if type(types) is not list or len(types) > len(_REPORT_TYPES):
        raise BrokerError('invalid_filter')
    seen = set()
    for item in types:
        if type(item) is not dict or item.keys() != {'type', 'level'}:
            raise BrokerError('invalid_filter')
        name, level = item['type'], item['level']
        if (type(name) is not str or name not in _REPORT_TYPES or name in seen or type(level) is not str
                or level and (name != 'HTTP' or level not in _HTTP_LEVELS.values())):
            raise BrokerError('invalid_filter')
        seen.add(name)
    return row['host'], row['port']


def _report_uri(row, live=False):
    """Keep the Workbench queue's exact endpoint, never its past measurements."""
    fields = {'host', 'port', 'scheme', 'country', 'avg_resp_time', 'checked_at', 'valid_until'}
    if type(row) is not dict or row.keys() - {'types'} != fields:
        raise BrokerError('invalid_filter')
    host, port, scheme = row['host'], row['port'], row['scheme']
    stamps = row['checked_at'], row['valid_until']
    if live and stamps == (None, None) and row['avg_resp_time'] is None:
        stamps = 1, 2  # An unchecked grab makes no claim about time.
    if (type(host) is not str or len(host) > 4096 or type(port) is not int or not 1 <= port <= 65535
            or type(scheme) is not str
            or scheme not in ('http', 'https', 'socks5', 'socks5h', *(('socks4',) if live else ()))
            or not _valid_metadata(row['country'], *stamps, row['avg_resp_time'])):
        raise BrokerError('invalid_filter')
    if 'types' in row:
        types, known = row['types'], _LIVE_SCHEMES.keys() if live else _STRICT_TYPES
        if (type(types) is not dict or not types or not types.keys() <= known
                or any(level is not None and (name != 'HTTP' or type(level) is not str
                                              or level not in _HTTP_LEVELS.values()) for name, level in types.items())):
            raise BrokerError('invalid_filter')
    # The common address validator below checks spelling and credentials.
    address = f'[{host}]' if ':' in host else host
    return f'{scheme}://{address}:{port}'


def _addresses(data, *, required=None, verified=False, launch=False, personal_port=False, live=False):
    """Legacy data only narrows a saved selection. A live search alone checks it as its own list."""
    if data is None:
        return None
    most = _LIVE_ROWS if live else personal.MAX_ROWS
    if type(data) in _ADDRESS_STREAMS:
        data = _address_stream(data)
    if type(data) is str:
        if len(data) > personal.MAX_INPUT:
            raise BrokerError('invalid_filter')
        # A leading bracket can also be a bare IPv6 address.
        if data.lstrip().startswith(('[', '{')) and not re.match(r'\[[0-9A-Fa-f:.]+\]:', data):
            try:
                if not data.isascii():
                    raise ValueError
                data = json.loads(data, object_pairs_hook=unique_fields)
                if type(data) not in (dict, list) or type(data) is list and data and type(data[0]) is not dict:
                    raise ValueError
            except (ValueError, RecursionError):
                raise BrokerError('invalid_filter') from None
        else:
            # A scalar is inline text, never a path or a URL to fetch.
            if data and ':' not in data and not re.search(r'[ \t,;]', data):
                raise BrokerError('unsupported_mode')
            data = data.replace('\r\n', '\n').removesuffix('\n').split('\n', most) if data else []
    if type(data) is dict:
        # A saved page is a filter for just the rows shown. Never follow its cursor.
        items, cursor = data.get('items'), data.get('next_cursor')
        if (personal_port or data.keys() != {'items', 'next_cursor'}
                or type(items) is not list or len(items) > _MAX_PAGE or items and type(items[0]) is not dict
                or cursor is not None and (not items or type(cursor) is not str or not _CURSOR.fullmatch(cursor))):
            raise BrokerError('invalid_filter')
        data = items
    if type(data) not in (list, tuple, set, frozenset):
        raise BrokerError('unsupported_mode')
    if len(data) > most:
        raise BrokerError('invalid_filter')
    if type(data) is list and data and type(data[0]) is dict:
        # Select one schema for the whole report. A legacy pair inside a
        # scheme-specific report could otherwise admit a different endpoint.
        if not personal_port and 'scheme' in data[0]:
            data = [_report_uri(row, live) for row in data]
        else:
            data = [_report_pair(row) for row in data]
    addresses = set()
    hints_by_address = {}
    for item in data:
        expected = None
        if type(item) in (tuple, list) and len(item) in (2, 3):
            host, port = item[:2]
            if len(item) == 3:
                hints = item[2]
                allowed = _LIVE_SCHEMES if live else _TYPES
                if (type(hints) not in (tuple, list, set, frozenset) or len(hints) > len(allowed)
                        or any(type(hint) is not str for hint in hints)):
                    raise BrokerError('invalid_filter')
                expected = _codes(hints, allowed=allowed)
                if verified and not launch and not expected <= _STRICT_TYPES:
                    raise BrokerError('unsupported_mode')
            if type(host) is not str or len(host) > 4096:
                raise BrokerError('invalid_filter')
            if type(port) is int and 1 <= port <= 65535:
                port = str(port)
            if type(port) is not str or not re.fullmatch('[0-9]{1,5}', port):
                raise BrokerError('invalid_filter')
            item = f'[{host}]:{port}' if ':' in host else f'{host}:{port}'
        if type(item) is not str or len(item) > 4096 or not item.isascii() or '@' in item or '%' in item:
            raise BrokerError('invalid_filter')
        item = item.removesuffix('\n').removesuffix('\r')
        if item.startswith('<Proxy '):
            # The 0.3.2 text loader keeps just host and port. Require the
            # whole report line, then validate the bare address as usual.
            report = _REPORT_LINE.fullmatch(item)
            if not report:
                raise BrokerError('invalid_filter')
            labels = report['types'].split(', ') if report['types'] else []
            names = ['HTTP' if label in _REPORT_HTTP_LABELS else label for label in labels]
            if len(set(names)) != len(names) or any(name not in _REPORT_TYPES for name in names):
                raise BrokerError('invalid_filter')
            item = report['address']
        elif columns := _IPV4_COLUMNS.fullmatch(item):
            # 0.3.2 extracts an IP and port from arbitrary text. Accept only
            # complete two-column rows, never discard credentials or metadata.
            host, port = columns.groups()
            try:
                ipaddress.IPv4Address(host)
            except ValueError:
                raise BrokerError('invalid_filter') from None
            item = f'{host}:{port}'
        uri = item if '://' in item else 'http://' + item
        if live and uri.startswith('socks4://'):
            # A personal account cannot use SOCKS4. The same address rules apply.
            uri = item.replace('socks4', 'http', 1)
        try:
            entry = personal.parse_entry(uri)
        except personal.PersonalError:
            raise BrokerError('invalid_filter') from None
        if entry.username is not None or entry.endpoint.canonical != uri or contains_credential(uri):
            raise BrokerError('invalid_filter')
        # A legacy (host, port, types) can only narrow the address list.
        # In strict mode HTTPS can be witnessed on an http:// endpoint.
        if expected is None:
            addresses.add(item)
        elif verified:
            # Preserve each triple separately. Two hints cannot satisfy one strict request.
            hints_by_address.setdefault(item, []).append(expected)
        elif live:
            # A 0.3.2 hint names a protocol to test, not the scheme of the endpoint.
            addresses.update(f'{_LIVE_SCHEMES[name]}://{item}' for name in expected)
        elif required is None:
            addresses.update(f'{scheme.lower()}://{item}' for scheme in expected)
        elif required <= expected:
            addresses.add(item)
    return _VerifiedAddresses(addresses, hints_by_address) if verified else addresses


def _selected(row, addresses):
    return _selected_uri(row.uri, addresses)


def _selected_uri(uri, addresses):
    return addresses is None or uri in addresses or uri.partition('://')[2] in addresses


def _live_providers(providers):
    """Separate the directory URLs of a live search from its local .txt and .list filters."""
    from proxy_workbench.proxies.sources import catalog_settings as settings

    if providers is None:
        return (), None
    if type(providers) not in (tuple, list) or not 1 <= len(providers) <= 64:
        raise BrokerError('invalid_arguments')
    urls, files = [], []
    for value in providers:
        if type(value) is not str or '://' not in value:
            files.append(value)
            continue
        # An unnamed format reads every address on the page, as 0.3.2 did.
        spec = value if len(value.split()) > 1 else 'text ' + value
        try:
            settings.source_spec(spec)
            if contains_credential(value):
                raise ValueError
        except ValueError:
            raise BrokerError('invalid_arguments') from None
        urls.append(spec)
    return tuple(dict.fromkeys(urls)), _provider_lists(files, cli=True) if files else None


def _provider_lists(providers, *, cli=False, reader=None):
    """Pin the union of bounded local lists. Never instantiate a provider."""
    from .queue import _read_bytes

    if providers is None:
        return None
    error = 'invalid_arguments' if cli else 'unsupported_mode'
    if type(providers) not in (tuple, list) or not 1 <= len(providers) <= 16:
        raise BrokerError(error)
    entries = []
    size = 0
    for file in providers:
        path = _local_path(file)
        if not path.lower().endswith(('.txt', '.list')):
            raise BrokerError(error)
        raw = (reader or _read_bytes)(path)
        size += len(raw)
        if size > personal.MAX_INPUT:
            raise BrokerError('invalid_filter')
        try:
            text = raw.decode('ascii')
        except UnicodeError:
            raise BrokerError('invalid_filter') from None
        if text:
            entries.extend(text.replace('\r\n', '\n').removesuffix('\n').split('\n', personal.MAX_ROWS))
        if len(entries) > personal.MAX_ROWS:
            raise BrokerError('invalid_filter')
    return frozenset(_addresses(entries))


def _latency_options(max_latency_ms, sort):
    if max_latency_ms is not None and (not _number(max_latency_ms) or max_latency_ms <= 0):
        raise BrokerError('invalid_max_latency')
    if sort is not None and (type(sort) is not str or sort not in ('latency', 'speed')):
        raise BrokerError('invalid_sort')
    return None if max_latency_ms is None else float(max_latency_ms) / 1000, sort is not None


def _verified_types(proxy, protocols, strict, launch, selection):
    """Intersect one witnessed result with both the launch and the script's address filters."""
    matched = (protocols or _STRICT_TYPES).intersection(proxy._checked_types)
    if not matched or strict and matched != protocols:
        return ()
    for addresses in (launch, selection):
        if addresses is None or _selected(proxy, addresses.plain):
            continue
        hints = addresses.hints.get(proxy.uri.partition('://')[2], ())
        if strict:
            if not any(matched <= hint for hint in hints):
                return ()
        else:
            matched = matched.intersection(code for hint in hints for code in hint)
    return tuple(sorted(matched))


def _matches(rows, protocols, regions, limit, maximum, fastest, addresses, *, at=None, strict=False,
             launch=None, verified_types=False, verify_ssl=False, judges=None, dnsbl=None, levels=None):
    from .queue import time

    seen = set()
    matches = []
    requested = tuple(sorted(protocols)) if strict else ()
    for proxy in rows:
        if dnsbl:
            if proxy._dnsbl is None:
                continue
            proxy = replace(proxy, valid_until=min(proxy.valid_until, proxy._dnsbl[1]), _dnsbl=None)
        if judges is not None and (not proxy._judge or proxy._judge[0] not in judges):
            continue
        if verify_ssl and not proxy._tls_routes:
            continue
        if verified_types or verify_ssl:
            requested = _verified_types(proxy, protocols, strict, launch, addresses)
            if not requested or verify_ssl and not ('HTTPS' in requested or 'SOCKS5' in requested):
                continue
        else:
            if strict:
                if not protocols.issubset(proxy._checked_types):
                    continue
            elif protocols is not None and proxy.scheme.upper() not in protocols:
                continue
            if not _selected(proxy, launch) or not _selected(proxy, addresses):
                continue
        if levels and ('HTTP' not in requested or not proxy._judge or len(proxy._judge) != 3
                       or proxy._judge[2] not in levels):
            continue
        if (regions is not None and proxy.geo.code not in regions
                or maximum is not None and (proxy.avg_resp_time is None or proxy.avg_resp_time > maximum)
                or not proxy.checked_at <= (time.time() if at is None else at) < proxy.valid_until):
            continue
        if proxy.uri not in seen:
            seen.add(proxy.uri)
            if proxy._checked_types != requested or proxy._judge or proxy._post_digest:
                proxy = replace(proxy, _checked_types=requested, _judge=None, _post_digest=None,
                                _http_level=proxy._judge[2] if levels else None)
            matches.append(proxy)
            if not fastest and limit and len(seen) == limit:
                break
    if fastest:
        # Preserve the first eligible duplicate and the source order for ties.
        matches.sort(key=lambda row: row.avg_resp_time if row.avg_resp_time is not None else float('inf'))
    return matches[:limit] if limit else matches


def _results(file, types, countries, limit, page_size, cursor, *, source=None, max_latency_ms=None, sort=None,
             data=None, strict=False, providers=None, details=False, verified_types=False, verify_ssl=False,
             judges=None, dnsbl=None, post=False):
    from .queue import _read_source, time

    if type(limit) is not int or limit < 0 or source is not None and limit > personal.MAX_ROWS:
        raise BrokerError('invalid_limit')
    if page_size is not None and (type(page_size) is not int or not 1 <= page_size <= _MAX_PAGE or limit):
        raise BrokerError('invalid_page_size')
    if cursor is not None and (page_size is None or type(cursor) is not str or not _CURSOR.fullmatch(cursor)):
        raise BrokerError('invalid_cursor')
    verified_types = verified_types or judges is not None or dnsbl is not None or post
    protocols, levels = _protocols(types, strict, source, verified_types, verify_ssl, judges)
    regions = _codes(countries, countries=True)
    typed_addresses = verify_ssl or judges is not None or dnsbl is not None or post
    addresses = _addresses(data, required=protocols if strict else None, verified=typed_addresses)
    maximum, fastest = _latency_options(max_latency_ms, sort)
    # Validate and fingerprint the same read, including rows outside this page.
    evidence = details or strict or verified_types or verify_ssl or page_size is not None
    raw, rows = _read_source(file, source, evidence=evidence, require_judge=judges is not None,
                             dnsbl=dnsbl, levels=levels, post=_post_scheme(post, verify_ssl))
    if providers is not None:
        rows = [row for row in rows if _selected(row, providers)]
    # CLI filters carry no protocol hints. Keep the original set for the cursor.
    selection = (_VerifiedAddresses(addresses, {}) if verified_types and addresses is not None and not typed_addresses
                 else addresses)
    if page_size is None:
        return _matches(rows, protocols, regions, limit, maximum, fastest, selection,
                        strict=strict, verified_types=verified_types, verify_ssl=verify_ssl,
                        judges=judges, dnsbl=dnsbl, levels=levels), None

    filters = [sorted(protocols or ()), sorted(regions or ())]
    if strict:
        filters.append('strict')
    if verified_types:
        filters.append('verified_types')
    if verify_ssl:
        filters.append('verify_ssl')
    if post:
        filters.append('post')
    if judges is not None:
        filters.append(dict(judges=sorted(judges)))
    if levels:
        filters.append(dict(levels=sorted(levels)))
    if dnsbl:
        filters.append(dict(dnsbl=sorted(dnsbl)))
    if maximum is not None or fastest:
        filters.extend((maximum, fastest))
    if addresses is not None:
        if typed_addresses:
            filters.append(dict(plain=sorted(addresses.plain), hints=sorted(
                (host, sorted(sorted(types) for types in hints)) for host, hints in addresses.hints.items())))
        else:
            filters.append(sorted(addresses))
    if providers is not None:
        filters.append(dict(providers=sorted(providers)))
    scope = hashlib.sha256(raw).digest() + json.dumps(filters).encode()

    def token(started, offset):
        position = struct.pack('>dH', started, offset)
        return 'q1' + position.hex() + hashlib.sha256(scope + position).hexdigest()

    now = time.time()
    started, offset = now, 0
    if cursor is not None:
        started, offset = struct.unpack('>dH', bytes.fromhex(cursor[2:22]))
        if not 0 < started <= now or not offset or cursor != token(started, offset):
            raise BrokerError('invalid_cursor')

    # Rebuild the original order *before* skipping newly expired entries.
    # Expiry must neither shift the offset nor promote a later duplicate.
    original = _matches(rows, protocols, regions, 0, maximum, fastest, selection, at=started,
                        strict=strict, verified_types=verified_types, verify_ssl=verify_ssl,
                        judges=judges, dnsbl=dnsbl, levels=levels)
    if cursor is not None and offset >= len(original):
        raise BrokerError('invalid_cursor')
    page = []
    for index in range(offset, len(original)):
        row = original[index]
        if row.checked_at <= now < row.valid_until:
            if len(page) == page_size:
                return page, token(started, index)
            page.append(row)
    return page, None
