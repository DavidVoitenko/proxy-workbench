"""Measure a configured static reference alongside an existing private GET."""
from __future__ import annotations

import hashlib
import zlib

import httpx


async def _gzip_chunks(response, usage, framing):
    """Decode once and require a complete, single gzip member including its trailer."""
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        async for part in response.aiter_raw():
            framing['wire'] += len(part)
            if framing['wire'] > usage['max_bytes']:
                raise ValueError('BODY_TOO_LARGE')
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
    encoding = response.headers.get('content-encoding', 'identity').strip().lower()
    if encoding == 'gzip' and isinstance(response, httpx.Response) and not response.is_stream_consumed:
        framing = {'wire': 0, 'complete': False}
        body = await read_body(response, usage, chunks=_gzip_chunks(response, usage, framing))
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
