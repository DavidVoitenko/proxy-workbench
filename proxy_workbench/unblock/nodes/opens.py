"""Per-country AI service openness (`opens.json`) published beside `fresh.txt`.

The file tells in which countries ChatGPT, Claude, Gemini and Copilot opened right now.
It holds only aggregate per-country counts (`asked`, `opened`, `refused`), never server
addresses or keys. Direct GitHub downloads are trusted by TLS; mirror downloads must be
proven by a signed `manifest.txt` and `manifest.sig` from the exact same mirror base.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time

import httpx

from proxy_workbench.base.held import BRIEF, patiently
from . import public_nodes, signed_list
from .model import UnblockError


SCHEMA = 1
REFRESH_SECONDS = 3 * 3600
MAX_AGE_SECONDS = 24 * 3600
FUTURE_SKEW_SECONDS = 3600
MAX_BYTES = 1_000_000
MANIFEST_MAX_BYTES = 256 * 1024
SIG_MAX_BYTES = 1024
MAX_SERVICES = 64
MAX_COUNTRIES = 300
MAX_NAME_LEN = 64
MAX_ASKED = 10_000
NOWHERE = frozenset({'AP', 'EU', 'UN', 'XX', 'ZZ'})
PREFERRED = ('DE', 'NL', 'FR', 'GB', 'US', 'FI', 'SE', 'CH', 'PL', 'CA', 'SG', 'JP')
_PREFERRED_RANK = {code: index for index, code in enumerate(PREFERRED)}
_GITHUB = 'https://raw.githubusercontent.com/'
_TIME_RE = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$')
_ID_RE = re.compile(r'^[a-z0-9][a-z0-9._-]{0,63}$')
_COUNTRY_RE = re.compile(r'^[A-Z]{2}$')
_ENTRY_RE = re.compile(r'^([0-9a-f]{64}) (\d+) ([A-Za-z0-9_./-]+)$')
_SILENT = frozenset({
    'source_timeout', 'source_unreachable', 'source_dns_error',
    'source_private_address', 'source_tls_error',
})

_sink: ContextVar = ContextVar('proxy_workbench_unblock_opens', default=None)


def current_sink():
    """The `Opens` sink active for the current `public_nodes.collect`, or None."""
    return _sink.get()


@contextmanager
def with_opens(sink):
    """Attach an `Opens` sink to `public_nodes.collect` without changing its call signature."""
    token = _sink.set(sink)
    try:
        yield
    finally:
        _sink.reset(token)


def _urls_for(filename: str) -> tuple[str, ...]:
    """Derive branch file URLs strictly from `public_nodes.FRESH` and its mirrors."""
    base_urls = []
    for url in (public_nodes.FRESH.url, *public_nodes.FRESH.mirrors):
        if url.endswith('/fresh.txt'):
            base_urls.append(url[:-len('fresh.txt')] + filename)
        elif url.endswith('@servers/fresh.txt'):
            base_urls.append(url[:-len('fresh.txt')] + filename)
    return public_nodes._expanded_mirrors(tuple(base_urls))


def parse_utc(value) -> float | None:
    """Parse a strict `YYYY-MM-DDTHH:MM:SSZ` UTC timestamp into epoch seconds."""
    if type(value) is not str or not _TIME_RE.fullmatch(value):
        return None
    try:
        return datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def is_fresh(doc: dict | None, now: float | None = None) -> bool:
    """True when `doc` has a `checked_at` timestamp not older than 24 h and not far in the future."""
    if not isinstance(doc, dict):
        return False
    ts = parse_utc(doc.get('checked_at'))
    if ts is None:
        return False
    current = time.time() if now is None else now
    return -FUTURE_SKEW_SECONDS <= (current - ts) <= MAX_AGE_SECONDS


def parse_opens(raw) -> dict | None:
    """Strictly validate and sanitize an `opens.json` payload. Returns None when damaged or hostile."""
    if isinstance(raw, (bytes, bytearray)):
        if len(raw) > MAX_BYTES:
            return None
        try:
            data = json.loads(bytes(raw).decode('utf-8'))
        except (ValueError, RecursionError):
            return None
    elif type(raw) is str:
        if len(raw.encode('utf-8', errors='replace')) > MAX_BYTES:
            return None
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            return None
    elif type(raw) is dict:
        data = raw
    else:
        return None

    if type(data) is not dict:
        return None
    if type(data.get('schema')) is not int or data.get('schema') != SCHEMA:
        return None
    checked_at = data.get('checked_at')
    if parse_utc(checked_at) is None:
        return None

    raw_services = data.get('services')
    if type(raw_services) is not list or not 1 <= len(raw_services) <= MAX_SERVICES:
        return None
    services = []
    seen_ids = set()
    for item in raw_services:
        if type(item) is not dict:
            return None
        sid = item.get('id')
        name = item.get('name')
        if type(sid) is not str or not _ID_RE.fullmatch(sid) or sid in seen_ids:
            return None
        if type(name) is not str:
            return None
        clean_name = name.strip()
        if not 1 <= len(clean_name) <= MAX_NAME_LEN or any(ord(ch) < 32 for ch in clean_name):
            return None
        seen_ids.add(sid)
        services.append({'id': sid, 'name': clean_name})

    raw_countries = data.get('countries')
    if type(raw_countries) is not dict or not 1 <= len(raw_countries) <= MAX_COUNTRIES:
        return None
    service_order = [item['id'] for item in services]
    countries = {}
    for code, stats in raw_countries.items():
        if type(code) is not str or not _COUNTRY_RE.fullmatch(code) or code in NOWHERE:
            continue
        if type(stats) is not dict:
            continue
        clean_stats = {}
        for sid in service_order:
            cell = stats.get(sid)
            if type(cell) is not dict:
                continue
            asked = cell.get('asked')
            opened = cell.get('opened')
            refused = cell.get('refused')
            if type(asked) is not int or type(opened) is not int or type(refused) is not int:
                continue
            if not 0 < asked <= MAX_ASKED or opened < 0 or refused < 0 or opened + refused > asked:
                continue
            clean_stats[sid] = {'asked': asked, 'opened': opened, 'refused': refused}
        if clean_stats:
            countries[code] = clean_stats

    if not countries:
        return None
    return {
        'schema': SCHEMA,
        'checked_at': checked_at,
        'services': services,
        'countries': {code: countries[code] for code in sorted(countries)},
    }


def verify_manifest_file(
    rel_path: str,
    content_bytes: bytes,
    manifest_bytes: bytes,
    sig_bytes: bytes,
    *,
    keys=signed_list.KEYS,
    now: float | None = None,
) -> bool:
    """Verify `rel_path` matches an Ed25519-signed, fresh `manifest.txt` and `manifest.sig`."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    if not isinstance(content_bytes, (bytes, bytearray)):
        return False
    if not isinstance(manifest_bytes, (bytes, bytearray)) or len(manifest_bytes) > MANIFEST_MAX_BYTES:
        return False
    if not isinstance(sig_bytes, (bytes, bytearray)) or len(sig_bytes) > SIG_MAX_BYTES:
        return False

    try:
        sig_text = bytes(sig_bytes).decode('ascii').strip()
        decoded_sig = base64.b64decode(sig_text.encode('ascii'), validate=True)
    except (UnicodeDecodeError, binascii.Error, ValueError):
        return False
    if len(decoded_sig) != 64:
        return False

    manifest_raw = bytes(manifest_bytes)
    verified = False
    for key in keys:
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(decoded_sig, manifest_raw)
            verified = True
            break
        except (InvalidSignature, ValueError):
            continue
    if not verified:
        return False

    try:
        text = manifest_raw.decode('utf-8')
    except UnicodeDecodeError:
        return False
    if not text.endswith('\n') or '\r' in text:
        return False
    lines = text[:-1].split('\n')
    if len(lines) < 2 or lines[0] != f'version {SCHEMA}' or not lines[1].startswith('time '):
        return False
    stamp_ts = parse_utc(lines[1][5:])
    current = time.time() if now is None else now
    if stamp_ts is None or not -FUTURE_SKEW_SECONDS <= (current - stamp_ts) <= MAX_AGE_SECONDS:
        return False

    expected = None
    seen = set()
    prev = None
    for line in lines[2:]:
        match = _ENTRY_RE.fullmatch(line)
        if match is None:
            return False
        digest, size_text, entry_path = match.groups()
        if entry_path in seen or (prev is not None and entry_path < prev):
            return False
        seen.add(entry_path)
        prev = entry_path
        if entry_path == rel_path:
            expected = (digest, int(size_text))
    if expected is None:
        return False

    expected_hash, expected_size = expected
    data = bytes(content_bytes)
    return len(data) == expected_size and hashlib.sha256(data).hexdigest() == expected_hash


async def _fetch_whole(fetch, url: str, limit: int) -> bytes:
    raw = await public_nodes.download(fetch, url)
    if getattr(raw, 'cut', False) or len(raw) > limit:
        raise UnblockError('source_invalid')
    return bytes(raw)


async def fetch_opens(
    fetch,
    *,
    consent,
    now: float | None = None,
    keys=signed_list.KEYS,
    silent: set | None = None,
) -> dict | None:
    """Download, verify and validate `opens.json` using the same hosts and mirrors as `fresh.txt`."""
    if consent is not True:
        raise UnblockError('public_nodes_need_consent')

    shared_silent = silent if silent is not None else set()

    async def ask(url: str, ear: public_nodes.Ear):
        public_nodes._ear.set(ear)
        detail = None
        try:
            async with asyncio.timeout(public_nodes.FETCH_TIMEOUT + public_nodes.NEXT_MIRROR + 1):
                raw = await _fetch_whole(fetch, url, MAX_BYTES)
                doc = parse_opens(raw)
                if doc is None or not is_fresh(doc, now=now):
                    return None, 'source_invalid', None
                if not url.startswith(_GITHUB):
                    base = url[:-len('opens.json')]
                    manifest_raw = await _fetch_whole(fetch, base + 'manifest.txt', MANIFEST_MAX_BYTES)
                    sig_raw = await _fetch_whole(fetch, base + 'manifest.sig', SIG_MAX_BYTES)
                    if not verify_manifest_file('opens.json', raw, manifest_raw, sig_raw, keys=keys, now=now):
                        return None, 'source_invalid', None
                ear.at = float('inf')
                return doc, None, None
        except UnblockError as exc:
            code, detail = exc.code, exc.detail
        except TimeoutError:
            code = 'source_timeout'
        except Exception:
            code = 'source_failed'
        return None, code, detail

    left = [(url, httpx.URL(url).host) for url in _urls_for('opens.json')]
    running = {}
    try:
        while left or running:
            if left:
                left.sort(key=lambda item: (public_nodes.backed_off(item[1]), item[1] in shared_silent))
                url, host = left.pop(0)
                if public_nodes.backed_off(host) and (left or running):
                    continue
                ear = public_nodes.Ear()
                running[asyncio.ensure_future(ask(url, ear))] = host, ear
            if left:
                done = await public_nodes.silence(running, public_nodes.NEXT_MIRROR, [ear for _, ear in running.values()])
            else:
                done, _ = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
            if not done:
                shared_silent.update(host for host, _ in running.values())
            for task in done:
                (host, _), (doc, code, detail) = running.pop(task), task.result()
                throttled = code == 'source_http_error' and type(detail) is int and (
                    detail == 429 or 500 <= detail <= 599)
                if throttled:
                    public_nodes.note_backoff(host, detail)
                if code in _SILENT or throttled:
                    shared_silent.add(host)
                elif code is None:
                    shared_silent.discard(host)
                if doc is not None:
                    return doc
        return None
    finally:
        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)


def service_state(doc: dict | None, service_id: str, country: str | None) -> str | None:
    """`'opened'`, `'refused'`, `'unknown'`, or None when `doc` is absent or lacks `service_id`."""
    if not doc or not any(item['id'] == service_id for item in doc.get('services', ())):
        return None
    if not country:
        return 'unknown'
    code = country.upper()
    cell = doc.get('countries', {}).get(code, {}).get(service_id)
    if not cell:
        return 'unknown'
    if cell['opened'] > 0:
        return 'opened'
    if cell['refused'] > 0:
        return 'refused'
    return 'unknown'


def _rank_candidates(doc: dict, codes, service_ids, *, counts=None):
    counts = counts or {}
    countries = doc.get('countries', {})

    def key(code):
        cells = [countries[code][sid] for sid in service_ids]
        any_refused = any(cell['refused'] > 0 for cell in cells)
        min_ratio = min(cell['opened'] / cell['asked'] for cell in cells if cell['asked'] > 0)
        return (any_refused, -counts.get(code, 0), _PREFERRED_RANK.get(code, len(PREFERRED)), -min_ratio, code)

    return sorted(codes, key=key)


def suggest_countries(
    doc: dict | None,
    service_ids,
    *,
    counts=None,
    avoid=(),
    exclude: str | None = None,
    limit: int = 2,
) -> list[str]:
    """Countries where every requested service known to `doc` opened, ranked for a person to try."""
    if not doc or limit <= 0:
        return []
    known = {item['id'] for item in doc.get('services', ())}
    wanted = [sid for sid in dict.fromkeys(service_ids) if sid in known]
    if not wanted:
        return []
    excluded = {str(code).upper() for code in avoid if code}
    if exclude:
        excluded.add(exclude.upper())
    eligible = [
        code for code, stats in doc.get('countries', {}).items()
        if code not in excluded and all(stats.get(sid, {}).get('opened', 0) > 0 for sid in wanted)
    ]
    return _rank_candidates(doc, eligible, wanted, counts=counts)[:limit]


def build_view(doc: dict | None, *, counts=None) -> dict | None:
    """Compact summary sent by `ai.services` and consumed by the UI and CLI."""
    if not doc:
        return None
    countries = doc.get('countries', {})
    services_view = {}
    for item in doc.get('services', ()):
        sid = item['id']
        total = 0
        opened = 0
        refused = []
        good = []
        for code, stats in countries.items():
            cell = stats.get(sid)
            if not cell:
                continue
            total += 1
            if cell['opened'] > 0:
                opened += 1
                good.append(code)
            elif cell['refused'] > 0:
                refused.append(code)
        if total:
            services_view[sid] = {
                'opened': opened,
                'total': total,
                'refused': sorted(refused),
                'good': _rank_candidates(doc, good, (sid,), counts=counts),
            }
    if not services_view:
        return None
    return {'checked_at': doc['checked_at'], 'services': services_view}


class Opens:
    """Cached local `opens.json` for one `Service` data folder."""

    def __init__(self, service):
        self._service = service
        self.path = Path(service.folder) / 'opens.json'
        self._cache = (None, None)
        self._last_attempt = None

    def _read_file(self) -> dict | None:
        try:
            if self.path.is_symlink():
                return None
            info = self.path.stat()
            if info.st_size > MAX_BYTES:
                return None
            stamp = (info.st_mtime_ns, info.st_size, info.st_ino)
        except OSError:
            self._cache = (None, None)
            return None
        if self._cache[0] != stamp:
            try:
                raw = patiently(self.path.read_bytes, BRIEF)
            except OSError:
                return None
            self._cache = (stamp, parse_opens(raw))
        return self._cache[1]

    def current(self, now: float | None = None) -> dict | None:
        """Return the sanitized cached document if it exists and is younger than 24 h, else None."""
        doc = self._read_file()
        return doc if is_fresh(doc, now=now) else None

    def due(self, now: float | None = None) -> bool:
        """True when at least 3 hours have passed since the last attempt and current data."""
        current_time = time.time() if now is None else now
        saved_at = self._service.private.get('opens_at')
        for stamp in (self._last_attempt, saved_at if type(saved_at) in (int, float) else None):
            if stamp is not None and 0 <= current_time - stamp < REFRESH_SECONDS:
                return False
        doc = self.current(now=current_time)
        if doc is not None:
            checked_ts = parse_utc(doc.get('checked_at'))
            if checked_ts is not None and 0 <= current_time - checked_ts < REFRESH_SECONDS:
                return False
        return True

    def note_attempt(self, now: float | None = None) -> None:
        """Record the attempt time in memory and `service.private` so we ask at most once in 3 hours."""
        stamp = int(time.time() if now is None else now)
        self._last_attempt = stamp
        with suppress(UnblockError):
            self._service.private.set(opens_at=stamp)

    def save(self, doc: dict, attempted_at: float | None = None) -> None:
        """Atomically persist a validated `opens.json` to disk with private permissions."""
        clean = parse_opens(doc)
        if clean is None:
            return
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        payload = (json.dumps(clean, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
        fd, tmp_name = tempfile.mkstemp(prefix='.opens.', dir=self.path.parent)
        try:
            if hasattr(os, 'fchmod'):
                os.fchmod(fd, 0o600)
            with os.fdopen(fd, 'wb') as handle:
                handle.write(payload)
            os.replace(tmp_name, self.path)
        except BaseException:
            with suppress(OSError):
                os.unlink(tmp_name)
            raise
        try:
            info = self.path.stat()
            self._cache = ((info.st_mtime_ns, info.st_size, info.st_ino), clean)
        except OSError:
            self._cache = (None, clean)
        self.note_attempt(attempted_at)

    async def refresh_with(
        self,
        fetch,
        *,
        consent=True,
        silent: set | None = None,
        now: float | None = None,
    ) -> dict | None:
        """Refresh via an existing `fetch` function if consented and due. Never raises on network failure."""
        if consent is not True:
            raise UnblockError('public_nodes_need_consent')
        if not self.due(now=now):
            return self.current(now=now)
        self.note_attempt(now=now)
        with suppress(Exception):
            doc = await fetch_opens(fetch, consent=True, now=now, silent=silent)
            if doc is not None:
                self.save(doc, attempted_at=now)
                return doc
        return None

    async def refresh(self, *, strict: bool = False, consent=None, now: float | None = None) -> dict | None:
        """Refresh using the service's own fetch route; requires explicit consent."""
        allowed = self._service.options()['allow_public'] if consent is None else consent
        if allowed is not True:
            raise UnblockError('public_nodes_need_consent')
        return await self.refresh_with(self._service.fetch(partial=True, strict=strict), consent=True, now=now)

    def view(self, now: float | None = None) -> dict | None:
        """Summary dict for `ai.services`, or None when there is no fresh file."""
        doc = self.current(now=now)
        if doc is None:
            return None
        counts = self._service.lists.summary()[1] if self._service.options()['allow_public'] else {}
        return build_view(doc, counts=counts)
