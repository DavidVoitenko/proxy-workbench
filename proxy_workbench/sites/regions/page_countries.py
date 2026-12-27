"""One static page, through up to three current public exits per country."""
import asyncio
from collections import OrderedDict
from contextlib import suppress
import csv
from io import StringIO
from itertools import islice
import re
import threading
import time
from urllib.parse import urljoin, urlsplit

import httpcore
import httpx
from socksio.exceptions import SOCKSError

from proxy_workbench.base.browser_origin import public_ipv4
from proxy_workbench.gateway.pool import Pool
from proxy_workbench.proxies.checks import probe_transport, wire_report
from proxy_workbench.proxies.export.service import _csv_safe
from proxy_workbench.proxies.own import check_ipv6
from proxy_workbench.proxies.sources import http as sources
from proxy_workbench.proxies.sources.catalog_settings import _parse_source_url
from ..browser_check import normalize_domain
from .page_data import extract


MAX_BYTES = 512 * 1024
TIMEOUT = 12
FIELDS = ('country', 'opened', 'reason', 'status', 'ms', 'title', 'language', 'price', 'price_note', 'checked_at',
          'attempts')
#: Default list size and the most proxies to ask per poll.
ENOUGH, ASKED = 10, 60
SAMPLE = 10
MAX_PLACES, MAX_CURSORS = 16384, 128
#: Tells the country where sites see whoever asks. The connection part of the application asks it as well.
WHERE = 'https://1.1.1.1/cdn-cgi/trace'
_places, _placing = OrderedDict(), threading.Lock()  # proxy -> (until, country or '')
_polls = {}                                # data directory -> event set when its poll finishes
_last = OrderedDict()                      # data directory -> last proxy asked


def _public(host):
    if sources._is_blocked_source_hostname(host):
        raise ValueError('address')
    if ':' in host:
        return check_ipv6.public_address(host, 6)
    return public_ipv4(host)


def address(url):
    if not isinstance(url, str) or not 1 <= len(url) <= 2048:
        raise ValueError('address')
    url = url.strip().split('#', 1)[0]
    _, host, _ = _parse_source_url(url)
    if sources._source_ip_literal(host) is not None:
        _public(host)
    else:
        normalize_domain(host)
    try:
        target = httpx.URL(url)
    except httpx.InvalidURL:
        raise ValueError('address') from None
    if target.raw_host.decode('ascii') != host:
        raise ValueError('address')
    return str(target)


def _code(*values):
    """First usable two-letter country code."""
    for value in values:
        if isinstance(value, str) and re.fullmatch('[A-Za-z]{2}', value) and value.upper() != 'ZZ':
            return value.upper()
    return ''


def _usable(data):
    """(proxy, country or '') of the current public results."""
    pool, now = Pool(data), time.monotonic()
    with _placing:
        for proxy in [proxy for proxy, (until, _) in _places.items() if until <= now]:
            del _places[proxy]
        places = {proxy: country for proxy, (_, country) in _places.items()}
    for proxy in pool.refresh():
        row = pool.row_for(proxy)
        if (not row or row.get('cert_check') == 'forged' or row.get('access_id') not in (None, 'default')
                or row.get('collection_id') not in (None, 'public-base')):
            continue
        country = _code(row.get('exit_country'), places.get(proxy), row.get('country'))
        try:
            parts = urlsplit(proxy)
            if (parts.username is not None or not parts.port or not parts.hostname or parts.path
                    or parts.query or parts.fragment or parts.scheme == 'socks4a'):
                continue
            _public(parts.hostname)
        except (ValueError, TypeError):
            continue
        yield proxy, country


def collection(data):
    grouped = {}
    for proxy, country in _usable(data):
        if country:
            grouped.setdefault(country, {})[proxy] = None
    return {code: list(grouped[code])[:3] for code in sorted(grouped, key=lambda c: (-len(grouped[c]), c))}


def _client(proxy, url, timeout):
    client = probe_transport.proxy_client(proxy, dict(timeout=timeout))
    if proxy.startswith(('socks5://', 'socks5h://')):
        # A failed SOCKS handshake has no pooled HTTP connection to close.
        wire_report.watch(client, proxy, {'url': url}, {})
    return client


async def _where(proxy):
    """The country where sites see this proxy, or ''. A forged certificate ends the question."""
    with suppress(TimeoutError, httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, AssertionError,
                  sources.SourceFetchError, SOCKSError):
        async with asyncio.timeout(6), _client(proxy, WHERE, 5) as client:
            async with client.stream('GET', WHERE) as reply:
                text = await sources._read_bounded_body(reply, {'used': 0}, 4096) if reply.status_code == 200 else b''
                found = re.search(rb'(?m)^loc=([A-Z]{2})\r?$', text)
                return _code(found[1].decode()) if found and found[1] != b'XX' else ''
    return ''


async def _learn(proxies, missing=None):
    """Whether somebody answered, and the last one asked. Ten come first: when all are silent, the line may be down."""
    answers = {}
    rest = iter(proxies[SAMPLE:])
    limit = SAMPLE if missing else 30

    async def one(proxy):
        answers[proxy] = await _where(proxy)

    with suppress(TimeoutError):
        async with asyncio.timeout(TIMEOUT), asyncio.TaskGroup() as tasks:
            pending = {tasks.create_task(one(proxy)) for proxy in proxies[:SAMPLE]}
            while pending:
                _, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                if not any(answers.values()):
                    continue
                if missing:
                    missing.difference_update(answers.values())
                    if not missing:
                        for task in pending:
                            task.cancel()
                        break
                for proxy in islice(rest, limit - len(pending)):
                    pending.add(tasks.create_task(one(proxy)))
    answered, last = any(answers.values()), next((proxy for proxy in reversed(proxies) if proxy in answers), None)
    if not answered and len(answers) >= SAMPLE:
        return False, last
    with _placing:
        now = time.monotonic()
        # Keep poll order, even when replies arrived out of order.
        for proxy in proxies:
            if proxy in answers:
                country = answers[proxy]
                _places[proxy] = now + (7200 if country else 600), country
                _places.move_to_end(proxy)
        while len(_places) > MAX_PLACES:
            _places.popitem(last=False)
    return answered, last


def available(data, countries=None):
    """Share one poll between simultaneous lists and scheduled checks."""
    with _placing:
        pending = _polls.get(data)
        if pending is None:
            _polls[data] = threading.Event()
    if pending is not None:
        pending.wait(TIMEOUT)
        return collection(data)
    try:
        return _discover(data, countries)
    finally:
        with _placing:
            _polls.pop(data).set()


def _discover(data, countries):
    pool = collection(data)
    missing = None
    if type(countries) is list:
        missing = {c.upper() for c in countries if type(c) is str} - pool.keys()
        if not missing:
            return pool
    elif len(pool) >= ENOUGH:
        return pool
    with _placing:
        last = _last.get(data)
        asked = set(_places)
    # Go on after the last batch: neither expired answers nor ten dead proxies at the start keep the others waiting.
    unknown, resume = [], 0
    for proxy, country in _usable(data):
        if not country and proxy not in asked:
            unknown.append(proxy)
        if proxy == last:
            resume = len(unknown)
    unknown = (unknown[resume:] + unknown[:resume])[:ASKED]
    if not unknown:
        return pool
    answered, last = asyncio.run(_learn(unknown, missing))
    with _placing:
        _last[data] = last
        _last.move_to_end(data)
        while len(_last) > MAX_CURSORS:
            _last.popitem(last=False)
    return collection(data) if answered else pool


def selection(countries, pool):
    if countries is None:
        countries = list(pool)[:10]
    if (type(countries) is not list or not 1 <= len(countries) <= 20
            or any(type(c) is not str or not re.fullmatch('[A-Za-z]{2}', c) for c in countries)):
        raise ValueError('countries')
    return list(dict.fromkeys(c.upper() for c in countries))


async def _pin(url):
    """One checked address of the site. Few free proxies reach IPv6 and SOCKS4 has no words for it, so IPv4 comes first."""
    reason = ValueError('address')
    for found in sorted((await sources._source_addresses(url))[3], key=lambda found: ':' in found):
        try:
            return _public(found)
        except ValueError as exc:
            reason = exc
    raise reason


def _write_host(pool, host):
    """HTTPcore puts host and port together as they are. An IPv6 address needs its brackets there."""
    send = pool.handle_async_request

    async def bracketed(request):
        url = request.url
        request.url = httpcore.URL(scheme=url.scheme, host=host, port=url.port, target=url.target)
        return await send(request)
    pool.handle_async_request = bracketed


async def _fetch(proxy, url, pin):
    for hop in range(4):
        target = httpx.URL(url)
        hostname = target.raw_host.decode('ascii')
        # HTTP CONNECT normally uses the tunnel address as the TLS name.
        # Keep the verified numeric destination but authenticate the original host.
        async with _client(proxy, url, TIMEOUT) as client:
            transport = client._transport_for_url(target)
            pool = transport._pool
            outer = urlsplit(proxy).hostname if proxy.startswith('https://') else None
            written = f'[{pin}]' if ':' in pin and proxy.startswith(('http://', 'https://')) else pin
            if target.scheme == 'https':
                pool._network_backend = check_ipv6._Backend(pool._network_backend, written, hostname, outer, False)
            if written != pin:
                _write_host(pool, written)
            headers = {'Host': target.netloc.decode('ascii'), 'Accept-Encoding': 'identity',
                       'Accept': 'text/html, application/xhtml+xml, text/plain'}
            async with client.stream('GET', target.copy_with(host=pin), headers=headers) as reply:
                code = reply.status_code
                if code in sources.SOURCE_REDIRECT_STATUSES:
                    if hop == 3 or not reply.headers.get('location'):
                        return dict(reason='redirect', status=code)
                    try:
                        url = address(urljoin(url, reply.headers['location']))
                        if target.scheme == 'https' and urlsplit(url).scheme != 'https':
                            raise ValueError
                        pin = await _pin(url)
                    except ValueError:
                        return dict(reason='redirect', status=code)
                    continue
                media = reply.headers.get('content-type', '').split(';')[0].strip().lower()
                if code == 401:
                    return dict(reason='login', status=code)
                if code == 407 or 'x-squid-error' in reply.headers or 'proxy-authenticate' in reply.headers:
                    return dict(reason='proxy', status=code)
                if reply.headers.get('cf-mitigated') == 'challenge':
                    return dict(reason='captcha', status=code)
                if media not in ('', 'text/html', 'application/xhtml+xml', 'text/plain'):
                    return dict(reason='http' if code >= 400 else 'empty', status=code)
                raw = await sources._read_bounded_body(reply, {'used': 0}, MAX_BYTES)
                encoding = reply.charset_encoding or 'utf-8'
                if encoding.lower() not in ('utf-8', 'iso-8859-1', 'windows-1252', 'windows-1251', 'shift_jis'):
                    encoding = 'utf-8'
                return dict(extract(raw.decode(encoding, 'replace'), code,
                                    reply.headers.get('content-language', ''), target.path), status=code)


async def _country(country, proxies, url, pin):
    started = time.monotonic()
    best = dict(reason='missing')
    attempts = 0
    for proxy in proxies[:3]:
        attempts += 1
        try:
            async with asyncio.timeout(TIMEOUT):
                witness = await probe_transport.check_cert_forgery_status(proxy, {'timeout': 2})
                if witness == 'forged':
                    result = dict(reason='certificate')
                elif witness != 'checked':
                    result = dict(reason='failed')
                else:
                    result = await _fetch(proxy, url, pin)
        except (TimeoutError, httpx.TimeoutException):
            result = dict(reason='timeout')
        except sources.SourceFetchError as exc:
            result = dict(reason='large' if exc.code == 'SOURCE_TOO_LARGE' else 'failed')
        except httpx.ProxyError as exc:
            result = dict(reason='proxy' if str(exc).startswith('407') else 'failed')
        except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, AssertionError, SOCKSError) as exc:
            result = dict(reason='certificate' if probe_transport._is_forged_cert_error(exc) else 'failed')
        if best['reason'] in ('missing', 'failed', 'timeout') or result['reason'] == 'open':
            best = result
        if result['reason'] in ('open', 'captcha', 'login', 'large', 'redirect') or result.get('status') == 429:
            best = result
            break
    row = dict(country=country, opened=best['reason'] == 'open', status=None, attempts=attempts,
               title='', language='', price='', price_note='', checked_at=int(time.time()), ms=round((time.monotonic() - started) * 1000))
    return row | best


async def compare(url, countries, pool):
    url = address(url)
    if not any(pool.get(c) for c in countries):
        return [await _country(c, [], url, None) for c in countries]
    async with asyncio.timeout(10):
        pin = await _pin(url)
    if ':' in pin:
        pool = {country: [proxy for proxy in ways if not proxy.startswith('socks4://')] for country, ways in pool.items()}
    return await asyncio.gather(*(_country(c, pool.get(c, []), url, pin) for c in countries))


def table(rows):
    stream = StringIO(newline='')
    writer = csv.writer(stream)
    writer.writerow(FIELDS)
    for row in rows:
        writer.writerow([_csv_safe(row[key]) for key in FIELDS])
    return stream.getvalue()
