"""Per-device random order among servers of similar speed and renewal jitter.

Each device makes one random 53-bit seed, keeps it locally, and never sends it anywhere.
Matching math lives in Java (`Spread.java`) and Go (`spread.go`).
"""
from __future__ import annotations

import secrets

GOOD_FACTOR = 1.5
GOOD_MARGIN_MS = 100
JITTER_SECONDS = 30 * 60

_MASK64 = (1 << 64) - 1
_FNV_OFFSET = 0xcbf29ce484222325
_FNV_PRIME = 0x100000001b3


def new_seed() -> int:
    """Return a positive 53-bit seed, lossless in JSON across Python, Java and Go."""
    return secrets.randbits(53) or 1


def hash_key(seed: int, key: str) -> int:
    """Unsigned 64-bit FNV-1a seeded with `seed` over UTF-8 `key`, finalized with SplitMix64."""
    h = (_FNV_OFFSET ^ (seed & _MASK64)) & _MASK64
    for byte in key.encode('utf-8'):
        h = ((h ^ byte) * _FNV_PRIME) & _MASK64
    h = ((h ^ (h >> 30)) * 0xbf58476d1ce4e5b9) & _MASK64
    h = ((h ^ (h >> 27)) * 0x94d049bb133111eb) & _MASK64
    return (h ^ (h >> 31)) & _MASK64


def good_limit(best_ms: int) -> int:
    """Upper delay bound for the good-speed band: max(best_ms + 100, round(best_ms * 1.5))."""
    if best_ms <= 0:
        return 0
    return max(best_ms + GOOD_MARGIN_MS, round(best_ms * GOOD_FACTOR))


def is_good(ms: int, best_ms: int) -> bool:
    """True when `ms` is positive and within the good-speed band of `best_ms`."""
    return ms > 0 and best_ms > 0 and ms <= good_limit(best_ms)


def shuffle_order(items, key_of, seed: int | None):
    """Order items by this device's hash when `seed` is set, otherwise copy in input order."""
    rows = list(items)
    if not seed or len(rows) <= 1:
        return rows
    return sorted(rows, key=lambda item: (hash_key(seed, key_of(item)), key_of(item)))


def order_by_speed(items, delay_of, key_of, seed: int | None):
    """Put servers in the good-speed band first in device-random order, slower ones after by delay."""
    rows = list(items)
    if not seed or len(rows) <= 1:
        return sorted(rows, key=delay_of)
    positive = [delay_of(item) for item in rows if delay_of(item) and delay_of(item) > 0]
    if not positive:
        return rows
    limit = good_limit(min(positive))
    good, slow = [], []
    for item in rows:
        ms = delay_of(item)
        if ms and 0 < ms <= limit:
            good.append(item)
        else:
            slow.append(item)
    good.sort(key=lambda item: (hash_key(seed, key_of(item)), key_of(item)))
    slow.sort(key=lambda item: (delay_of(item) or 0, hash_key(seed, key_of(item)), key_of(item)))
    return good + slow


def jitter_seconds(seed: int | None, tag: str, max_seconds: int = JITTER_SECONDS) -> int:
    """Deterministic per-device delay in [0, max_seconds]. Returns 0 when `seed` is empty."""
    if not seed or max_seconds <= 0:
        return 0
    return hash_key(seed, tag) % (max_seconds + 1)
