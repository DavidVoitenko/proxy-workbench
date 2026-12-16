"""Measure a configured static reference alongside an existing private GET."""
from __future__ import annotations

import hashlib
import zlib
from urllib.parse import urlsplit

import httpx


# These public, versioned files are deliberately inert. A changed fixture
# needs a new path so old reports cannot silently use a new expected body.
SITE_FILES = {
    '/.well-known/proxy-workbench/v1/check.txt': b'Proxy Workbench integrity check v1\n',
    '/.well-known/proxy-workbench/v1/check.js': b'/* Proxy Workbench integrity check v1 */\nvoid 0;\n',
}
_SITE_HASHES = {path: hashlib.sha256(body).hexdigest() for path, body in SITE_FILES.items()}


def builtin(target):
    """Recognize a selected static asset. Never derive or request another URL."""
    url = target.get('url')
    if (not isinstance(url, str) or '/.well-known/proxy-workbench/v1/' not in url
            or '?' in url or '#' in url or target.get('method', 'GET') != 'GET'
            or target.get('contains') is not None or target.get('headers')
            or 200 not in target.get('statuses', (200,))):
        return None
    parts = urlsplit(url)
    digest = _SITE_HASHES.get(parts.path)
    if (not digest or parts.scheme not in ('http', 'https') or not parts.hostname
            or '@' in parts.netloc or target.get('sha256') not in (None, digest)):
        return None
    return {'sha256': digest, 'bytes': len(SITE_FILES[parts.path])}


# HTTP deflate requires the zlib wrapper and checksum. Never auto-detect
# raw DEFLATE or accept a gzip member under a deflate header.
_WBITS = {'gzip': 16 + zlib.MAX_WBITS, 'deflate': zlib.MAX_WBITS}


async def _compressed_chunks(response, usage, framing, encoding):
    """Decode a single gzip or zlib stream, including its trailer."""
    decoder = zlib.decompressobj(_WBITS[encoding])
    try:
        async for part in response.aiter_raw():
            framing['wire'] += len(part)
            if framing['wire'] > usage['max_bytes']:
                raise ValueError('BODY_TOO_LARGE')
            # Keep counting wire bytes without accumulating trailing junk.
            if decoder.unused_data:
                continue
            # Bound expansion even if a compressed chunk is unexpectedly large.
            remaining = usage['max_bytes'] - usage['bytes']
            yield decoder.decompress(part, remaining + 1)
    except zlib.error as exc:
        raise httpx.DecodingError('Invalid compressed body') from exc
    framing['complete'] = decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail


def _complete(response, wire_bytes):
    headers = response.headers
    if response.status_code != 200 or 'content-range' in headers:
        return False
    # Combined duplicate fields contain a comma, even for equal lengths.
    if 'transfer-encoding' in headers:
        return ('content-length' not in headers and response.http_version == 'HTTP/1.1'
                and headers.get('transfer-encoding', '').strip().lower() == 'chunked')
    if 'content-length' in headers:
        return headers.get('content-length') == str(wire_bytes)
    return response.http_version in ('HTTP/2', 'HTTP/3')


async def measure(response, usage, reference, read_body):
    """Return decoded bytes for the normal check plus an independent verdict."""
    encoding = response.headers.get('content-encoding', 'identity').strip(' \t').lower()
    if encoding in _WBITS and isinstance(response, httpx.Response) and not response.is_stream_consumed:
        framing = {'wire': 0, 'complete': False}
        chunks = _compressed_chunks(response, usage, framing, encoding)
        body = await read_body(response, usage, chunks=chunks)
        complete = framing['complete'] and _complete(response, framing['wire'])
    else:
        body = await read_body(response, usage)
        complete = encoding == 'identity' and _complete(response, len(body))
    # The reader returns at its cap without asking for another chunk.
    # A matching Content-Length alone does not establish a clean EOF.
    if not complete or len(body) >= usage['max_bytes']:
        return body, 'unverified'
    matches = len(body) == reference['bytes'] and hashlib.sha256(body).hexdigest() == reference['sha256']
    return body, 'matched' if matches else 'changed'
