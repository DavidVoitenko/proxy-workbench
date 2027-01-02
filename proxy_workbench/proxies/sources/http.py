"""Bounded reads, address validation and HTTP redirects for source lists and catalogs."""
from __future__ import annotations

from contextlib import asynccontextmanager
import hashlib
import ipaddress
import re
import socket
from urllib.parse import urljoin, urlsplit
import zlib

import httpx

from proxy_workbench.network import pace

# Source fetching is deliberately bounded before a response is handed to a parser.
# These defaults are finite so a public list cannot consume unbounded memory or CPU.
DEFAULT_SOURCE_MAX_BYTES = 32 * 1024 * 1024
PREVIEW_MAX_BYTES = DEFAULT_SOURCE_MAX_BYTES
DEFAULT_SOURCE_MAX_LINE_BYTES = 64 * 1024
DEFAULT_SOURCE_MAX_CANDIDATES = 500_000
PREVIEW_MAX_CANDIDATES = 200_000
#: What a *check* spends.  ``PREVIEW_MAX_CANDIDATES`` is the bound a caller of
#: :func:`preview_collect` gets; an interactive check wants to answer "is this
#: list readable and what is in it", and reading 200 000 rows of a 3 MB public
#: list to answer that keeps the page waiting for a minute.  The check stops
#: here and reports the truncation as a fact about the check.
PREVIEW_CHECK_CANDIDATES = 5_000
DEFAULT_SOURCE_MAX_REDIRECTS = 5
#: Pages one fetch of a paginated source will walk.  A provider that keeps
#: returning full pages must not be able to hold a collection open forever.
DEFAULT_SOURCE_PAGES = 200
MAX_SOURCE_BYTES = 512 * 1024 * 1024
MAX_SOURCE_LINE_BYTES = 16 * 1024 * 1024
MAX_SOURCE_CANDIDATES = 10_000_000
MAX_SOURCE_REDIRECTS = 20
MAX_SOURCE_PAGES = 5_000


SOURCE_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
SOURCE_METADATA_HOSTS = frozenset({
    'metadata', 'metadata.google.internal', 'metadata.goog', 'metadata.azure.internal',
    'metadata.azure.com', 'metadata.oraclecloud.com', 'metadata.tencentyun.com',
    'metadata.hetzner.cloud', 'metadata.platformequinix.com', 'metadata.packet.net',
    'instance-data', 'instance-data.ec2.internal', 'host.docker.internal',
    'kubernetes.default.svc', '169.254.169.254', '168.63.129.16',
    '169.254.0.23', '169.254.42.42', '169.254.170.2', '100.100.100.200',
    '147.75.207.207',
})


class SourceFetchError(ValueError):
    """A source error that can be recorded without exposing response contents."""

    def __init__(self, code, *, retryable=False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable


class PinnedSourceTransport(httpx.AsyncBaseTransport):
    """Resolve once, then connect to the validated IP while preserving Host/SNI."""

    def __init__(self, address, hostname):
        from ..checks.engine import TLS

        self.address = address
        self.hostname = hostname
        self.transport = pace.paced(httpx.AsyncHTTPTransport(verify=TLS))

    async def handle_async_request(self, request):
        # httpx keys headers in lower case; dropping every Host variant avoids sending two.
        headers = {key: value for key, value in request.headers.items() if key.lower() != 'host'}
        host_header = f'[{self.hostname}]' if ':' in self.hostname else self.hostname
        port = request.url.port
        if port and port != (443 if request.url.scheme == 'https' else 80):
            host_header += f':{port}'
        headers['Host'] = host_header
        url = request.url.copy_with(host=self.address)
        extensions = dict(request.extensions)
        if request.url.scheme == 'https':
            extensions['sni_hostname'] = self.hostname
        pinned = httpx.Request(request.method, url, headers=headers, stream=request.stream, extensions=extensions)
        return await self.transport.handle_async_request(pinned)

    async def aclose(self):
        await self.transport.aclose()


def _source_ip_literal(value):
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        try:
            return ipaddress.ip_address(socket.inet_aton(value))
        except (OSError, TypeError, ValueError, OverflowError):
            return None


def _is_blocked_source_ip(value):
    try:
        address = ipaddress.ip_address(str(value).split('%', 1)[0])
    except (TypeError, ValueError):
        return True
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return (address.is_loopback or address.is_private or address.is_link_local
            or address.is_reserved or address.is_unspecified or address.is_multicast
            or getattr(address, 'is_site_local', False) or not address.is_global)


def _is_blocked_source_hostname(host):
    host = host.rstrip('.').lower()
    return (host in SOURCE_METADATA_HOSTS or host == 'localhost' or host.endswith('.localhost')
            or host.endswith(('.local', '.localdomain', '.internal', '.lan', '.home.arpa')))


async def _validate_source_destination(value, allow_private=False):
    """Validate a source URL and all addresses returned for its hostname."""
    parsed, host, port, addresses = await _source_addresses(value, allow_private)
    return parsed, host, port, addresses and addresses[0]


async def _source_addresses(value, allow_private=False):
    """The same check with every address, in the order of the resolver."""
    from ..checks.engine import _parse_source_url, asyncio

    try:
        parsed, host, port = _parse_source_url(value)
    except ValueError as exc:
        raise SourceFetchError('SOURCE_URL_INVALID') from exc
    if allow_private:
        return parsed, host, port, None
    if _is_blocked_source_hostname(host):
        raise SourceFetchError('SOURCE_PRIVATE_DESTINATION')
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        alternate = _source_ip_literal(host)
        if alternate is not None:
            # Do not let alternate numeric IPv4 spellings diverge between the
            # validator and httpx/libc URL parsers.
            if _is_blocked_source_ip(alternate):
                raise SourceFetchError('SOURCE_PRIVATE_DESTINATION')
            raise SourceFetchError('SOURCE_URL_INVALID')
        address = None
    if address is not None:
        if _is_blocked_source_ip(address):
            raise SourceFetchError('SOURCE_PRIVATE_DESTINATION')
        return parsed, host, port, [str(address)]
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, ValueError) as exc:
        raise SourceFetchError('SOURCE_DNS_ERROR', retryable=True) from exc
    addresses = [entry[4][0] for entry in infos if entry[4]]
    if not addresses or any(_is_blocked_source_ip(address) for address in addresses):
        raise SourceFetchError('SOURCE_PRIVATE_DESTINATION' if addresses else 'SOURCE_DNS_ERROR', retryable=not addresses)
    return parsed, host, port, [str(address) for address in addresses]


@asynccontextmanager
async def _source_stream(client, url, allow_private=False, headers=None):
    from ..checks.engine import PinnedSourceTransport, TLS, _validate_source_destination

    _, hostname, _, address = await _validate_source_destination(url, allow_private)
    # ``If-None-Match``/``If-Modified-Since`` are how a 304 happens at all, so
    # the conditional headers travel with the very first request of a source
    # whose validators were stored by the previous fetch.
    request_headers = dict(headers or {})
    if not any(key.lower() == 'accept-encoding' for key in request_headers):
        request_headers['Accept-Encoding'] = 'gzip, deflate'
    try:
        if address is None:
            async with client.stream('GET', url, headers=request_headers) as response:
                yield response
            return
        transport = PinnedSourceTransport(address, hostname)
        pinned_client = httpx.AsyncClient(transport=transport, trust_env=False, verify=TLS,
                                          follow_redirects=False, timeout=15)
        try:
            async with pinned_client.stream('GET', url, headers=request_headers) as response:
                yield response
        finally:
            await pinned_client.aclose()
    except httpx.InvalidURL:
        # httpx parses the Location of a redirect even when it does not follow
        # it, and this error is not an HTTPError: it ended the whole collection.
        raise SourceFetchError('SOURCE_REDIRECT_INVALID') from None


def _source_limit(value, name, *, minimum=1, maximum=None):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum or (maximum is not None and value > maximum):
        raise ValueError(f'{name}: ожидается целое число от {minimum} до {maximum or "∞"}')
    return value


def _declared_response_length(response):
    try:
        value = response.headers.get('content-length')
    except AttributeError:
        return None
    if value is None:
        return None
    try:
        length = int(value)
    except (TypeError, ValueError):
        return None
    return length if length >= 0 else None


COLLECT_BUDGET_ERRORS = frozenset(('SOURCE_REQUEST_BUDGET', 'SOURCE_ITEM_BUDGET', 'SOURCE_BYTE_BUDGET'))
#: One source's own limits: the origin answered, the answer did not fit.
SOURCE_LIMIT_ERRORS = frozenset(('SOURCE_TOO_LARGE', 'SOURCE_LINE_TOO_LARGE', 'SOURCE_CANDIDATE_LIMIT',
                                 'SOURCE_RECORD_LIMIT', 'SOURCE_PAGE_LIMIT', 'SOURCE_TRUNCATED'))


def _collection_budget_error(budget, code):
    if code not in budget['exhausted']:
        budget['exhausted'].append(code)
    raise SourceFetchError(code)


def _collection_body_budget(budget, size, *, declared=False):
    """Bound decoded source payload across every response in a collection."""
    if budget is None:
        return
    maximum = budget['max_bytes']
    if maximum is not None and size > maximum - budget['bytes']:
        if not declared:
            budget['bytes'] = maximum
        _collection_budget_error(budget, 'SOURCE_BYTE_BUDGET')
    if not declared:
        budget['bytes'] += size


async def _iter_decoded_chunks(response, max_bytes, *, keep_prefix=False):
    """Yield decoded response chunks without letting compressed bodies inflate unbounded."""
    if not hasattr(response, 'aiter_raw'):
        async for chunk in response.aiter_bytes():
            yield chunk
        return
    if hasattr(response, '_content'):
        content = response._content
        if content:
            limit_total = max(0, max_bytes) + 1
            for offset in range(0, min(len(content), limit_total), 65536):
                yield content[offset:min(offset + 65536, limit_total)]
        return
    encoding = (response.headers.get('content-encoding') or '').strip().lower()
    tokens = [token.strip() for token in encoding.split(',')
              if token.strip() and token.strip() != 'identity']
    if not tokens:
        async for raw_chunk in response.aiter_raw():
            if raw_chunk:
                yield raw_chunk
        return
    if len(tokens) != 1 or tokens[0] not in ('gzip', 'x-gzip', 'deflate'):
        raise SourceFetchError('SOURCE_UNSUPPORTED_ENCODING')
    token = tokens[0]
    gzip_mode = token in ('gzip', 'x-gzip')
    wbits = (zlib.MAX_WBITS | 16) if gzip_mode else zlib.MAX_WBITS
    decoder = zlib.decompressobj(wbits)
    tried_raw_deflate = token != 'deflate'
    first_chunk = True
    emitted = 0
    saw_data = False
    done_stream = False
    pending = b''
    limit_total = max(0, max_bytes) + 1
    try:
        async for raw_chunk in response.aiter_raw():
            if done_stream:
                break
            if not raw_chunk:
                continue
            saw_data = True
            data = pending + raw_chunk
            pending = b''
            if decoder is None:
                if len(data) == 1:
                    if data == b'\x1f':
                        pending = data
                        continue
                    done_stream = True
                    break
                if data.startswith(b'\x1f\x8b'):
                    decoder = zlib.decompressobj(zlib.MAX_WBITS | 16)
                else:
                    done_stream = True
                    break
            while data and decoder is not None:
                step = max(1, min(65536, limit_total - emitted))
                try:
                    out = decoder.decompress(data, step)
                except zlib.error:
                    if first_chunk and not tried_raw_deflate:
                        tried_raw_deflate = True
                        decoder = zlib.decompressobj(-zlib.MAX_WBITS)
                        out = decoder.decompress(data, step)
                    else:
                        raise
                first_chunk = False
                if out:
                    emitted += len(out)
                    yield out
                    if emitted >= limit_total:
                        return
                if decoder.eof:
                    rest = decoder.unused_data
                    if gzip_mode:
                        if not rest:
                            decoder = None
                            break
                        if len(rest) == 1:
                            if rest == b'\x1f':
                                pending = rest
                                decoder = None
                                break
                            done_stream = True
                            break
                        if rest.startswith(b'\x1f\x8b'):
                            decoder = zlib.decompressobj(zlib.MAX_WBITS | 16)
                            data = rest
                            continue
                    done_stream = True
                    break
                data = decoder.unconsumed_tail
        while decoder is not None and emitted < limit_total:
            step = max(1, min(65536, limit_total - emitted))
            out = decoder.flush(step)
            if not out:
                break
            emitted += len(out)
            yield out
        if (decoder is not None and saw_data and not done_stream
                and emitted < limit_total and not decoder.eof and not keep_prefix):
            raise SourceFetchError('SOURCE_BAD_ENCODING')       # A list that was cut must not replace a whole one.
    except zlib.error as exc:
        if not keep_prefix:
            raise SourceFetchError('SOURCE_BAD_ENCODING') from exc
        raise httpx.DecodingError(str(exc), request=getattr(response, 'request', None)) from exc


async def _read_bounded_body(response, budget, max_bytes, *, keep_prefix=False, collection_budget=None):
    """Read a body within budget.

    ``keep_prefix`` is the check's mode: past the budget it returns what it read
    and the caller reports ``SOURCE_TRUNCATED`` as a fact about the check.  A
    real collection passes ``keep_prefix=False`` and refuses the whole body, so
    a public list cannot be walked into memory.  The prefix of a JSON array is
    not valid JSON, so the difference is what keeps a truncated check from being
    reported as "this source's format cannot be read".
    """
    remaining = max_bytes - budget['used']
    declared = _declared_response_length(response)
    if declared is not None:
        _collection_body_budget(collection_budget, declared, declared=True)
    truncated = False
    # ``Content-Length`` already says the body is past the bound, so the read
    # stops as soon as the bound is reached -- but not before: the flag is set
    # here and the loop below only stops once it has actually filled up.
    full = False
    if declared is not None and declared > remaining:
        if not keep_prefix:
            raise SourceFetchError('SOURCE_TOO_LARGE')
        truncated = True
        full = True
    body = bytearray()
    try:
        async for chunk in _iter_decoded_chunks(response, remaining, keep_prefix=keep_prefix):
            _collection_body_budget(collection_budget, len(chunk))
            if len(chunk) > remaining:
                if not keep_prefix:
                    raise SourceFetchError('SOURCE_TOO_LARGE')
                chunk, truncated = chunk[:remaining], True
            if chunk:
                body.extend(chunk)
                budget['used'] += len(chunk)
                remaining -= len(chunk)
            if full and not remaining:
                break
            if truncated and not full:
                break
    except httpx.HTTPError:
        if not keep_prefix:
            raise
        # A check stops reading at its own bound, and the origin closes the
        # connection when it does; the prefix it kept is the answer.
        truncated = True
    if truncated:
        budget['truncated'] = True
    return bytes(body)


_LINE_BREAK = re.compile(rb'\r\n?|\n')


async def _read_bounded_lines(response, budget, max_bytes, max_line_bytes, on_line, *,
                             keep_prefix=False, collection_budget=None):
    remaining = max_bytes - budget['used']
    declared = _declared_response_length(response)
    if declared is not None:
        _collection_body_budget(collection_budget, declared, declared=True)
    truncated = False
    # As in ``_read_bounded_body``: a declared length past the bound means the
    # read stops *at* the bound, not before the first chunk.
    full = False
    if declared is not None and declared > remaining:
        if not keep_prefix:
            raise SourceFetchError('SOURCE_TOO_LARGE')
        truncated = True
        full = True
    pending = bytearray()
    chunks = _iter_decoded_chunks(response, remaining, keep_prefix=keep_prefix)
    try:
        async for chunk in chunks:
            _collection_body_budget(collection_budget, len(chunk))
            if len(chunk) > remaining:
                if not keep_prefix:
                    raise SourceFetchError('SOURCE_TOO_LARGE')
                chunk, truncated = chunk[:remaining], True
            budget['used'] += len(chunk)
            remaining -= len(chunk)
            # Scan each incoming byte once. Searching the whole suffix for
            # both CR and LF at every line was quadratic on LF-only uploads.
            # Keep just an unfinished line across reads, never a body copy.
            start = 0
            for separator in _LINE_BREAK.finditer(chunk):
                end = separator.start()
                if len(pending) + end - start > max_line_bytes:
                    if not keep_prefix:
                        raise SourceFetchError('SOURCE_LINE_TOO_LARGE')
                    truncated = True
                if pending:
                    pending.extend(chunk[start:end])
                    on_line(bytes(pending))
                    pending.clear()
                else:
                    on_line(chunk[start:end])
                start = separator.end()
            if len(pending) + len(chunk) - start > max_line_bytes:
                if not keep_prefix:
                    raise SourceFetchError('SOURCE_LINE_TOO_LARGE')
                truncated = True
            if start < len(chunk):
                pending.extend(chunk[start:])
            if full and not remaining:
                break
            if truncated and not full:
                break
    except httpx.HTTPError:
        if not keep_prefix:
            raise
        truncated = True
    if pending and not truncated:
        if len(pending) > max_line_bytes:
            if not keep_prefix:
                raise SourceFetchError('SOURCE_LINE_TOO_LARGE')
            truncated = True
        else:
            on_line(bytes(pending))
    if truncated:
        budget['truncated'] = True


def _source_headers(plan, state):
    """Conditional-request headers from the stored state (F13: 304 matters)."""
    headers = {}
    if (state or {}).get('generation_status') == 206:
        # Older stores could mark a byte range as the last good list.
        return headers
    etag = (state or {}).get('etag')
    modified = (state or {}).get('last_modified')
    if etag:
        headers['If-None-Match'] = etag
    if modified:
        headers['If-Modified-Since'] = modified
    return headers


async def fetch_catalog(url, *, current=None, timeout=20, max_bytes=8 * 1024 * 1024,
                        allow_private_sources=False, etag=None, last_modified=None):
    """The single bounded owner for fetching a remote source catalog.

    It reuses the same URL validation, DNS pinning, redirect and downgrade
    policy as a proxy source, sends the stored validators so a publisher with
    nothing new costs a 304 instead of a body, and decodes the answer only
    through the pure catalog validator -- no response data is imported or
    evaluated.  The caller decides whether to accept it; this function never
    writes anything.
    """
    from ..checks.engine import (
        DEFAULT_SOURCE_MAX_REDIRECTS, SOURCE_REDIRECT_STATUSES, TLS, _parse_source_url, _read_bounded_body,
        _source_stream,
    )
    from . import catalog as source_catalog
    current_url = str(url or '').strip()
    if not current_url:
        raise ValueError('Не указан адрес каталога источников.')
    try:
        allowed_host = urlsplit(current_url).hostname
    except ValueError:
        allowed_host = None
    validators = {}
    if etag:
        validators['If-None-Match'] = etag
    if last_modified:
        validators['If-Modified-Since'] = last_modified
    for redirect_count in range(DEFAULT_SOURCE_MAX_REDIRECTS + 1):
        try:
            if allowed_host and urlsplit(current_url).hostname != allowed_host:
                raise SourceFetchError('SOURCE_REDIRECT_HOST')
            async with httpx.AsyncClient(trust_env=False, verify=TLS, follow_redirects=False,
                                         timeout=timeout) as client:
                async with _source_stream(client, current_url, allow_private_sources,
                                          validators if not redirect_count else None) as response:
                    if response.status_code == 304:
                        return dict(state='not_modified', catalog=current, etag=etag,
                                    last_modified=last_modified)
                    if response.status_code in SOURCE_REDIRECT_STATUSES:
                        location = response.headers.get('location')
                        if not isinstance(location, str) or not location.strip():
                            raise SourceFetchError('SOURCE_REDIRECT_INVALID')
                        if redirect_count >= DEFAULT_SOURCE_MAX_REDIRECTS:
                            raise SourceFetchError('SOURCE_REDIRECT_TOO_MANY')
                        next_url = urljoin(current_url, location.strip())
                        old_scheme = _parse_source_url(current_url)[0].scheme
                        new_scheme = _parse_source_url(next_url)[0].scheme
                        if old_scheme == 'https' and new_scheme != 'https':
                            raise SourceFetchError('SOURCE_REDIRECT_DOWNGRADE')
                        current_url = next_url
                        continue
                    if response.status_code >= 400:
                        raise SourceFetchError('SOURCE_HTTP_ERROR',
                                               retryable=response.status_code >= 500)
                    body = await _read_bounded_body(response, {'used': 0}, max_bytes)
                    catalog = source_catalog.decode_catalog_bytes(body, current, max_bytes=max_bytes)
                    return dict(state='available', catalog=catalog,
                                etag=response.headers.get('etag'),
                                last_modified=response.headers.get('last-modified'),
                                body_sha256=hashlib.sha256(body).hexdigest())
        except SourceFetchError:
            raise
    raise SourceFetchError('SOURCE_REDIRECT_TOO_MANY')
