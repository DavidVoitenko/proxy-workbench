"""Small public JSON responses for scheduled reports. No redirects or compressed bodies."""
from __future__ import annotations

import asyncio
import json

import httpx


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate field')
        result[key] = value
    return result


async def get_bytes(url, *, limit):
    try:
        async with asyncio.timeout(12), httpx.AsyncClient(timeout=8) as client:
            async with client.stream('GET', url, headers={'Accept-Encoding': 'identity',
                                                         'Accept': '*/*'}) as response:
                if response.status_code != 200 or response.headers.get('content-encoding', 'identity') != 'identity':
                    return None
                raw = bytearray()
                async for chunk in response.aiter_raw():
                    if len(raw) + len(chunk) > limit:
                        return None
                    raw.extend(chunk)
                return bytes(raw)
    except (OSError, httpx.HTTPError, ValueError):
        return None


async def get_json(url, *, limit=512_000):
    raw = await get_bytes(url, limit=limit)
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=unique) if raw else None
    except (ValueError, RecursionError):
        return None
