"""Offline built-in guide pages and compressed language packs (no session, no user data)."""
from __future__ import annotations

import hashlib
import lzma
from pathlib import Path
import re
import threading

from proxy_workbench.base import paths

LANGS = frozenset((
    'en', 'ru', 'uk', 'de', 'es', 'fr', 'pt', 'it', 'pl', 'tr', 'zh', 'ja',
    'fa', 'ar', 'hi', 'id', 'vi', 'ko', 'ur', 'bn', 'uz', 'kk', 'az', 'my',
))
NAME_RE = re.compile(r'^(?:program/)?[a-z0-9-]{1,80}\Z')
LANG_RE = re.compile(r'^[a-z]{2}\Z')

GUIDE_HTML = (
    '<!doctype html>\n'
    '<html lang="en">\n'
    '<head>\n'
    '  <meta charset="utf-8">\n'
    '  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
    '  <title>Proxy Workbench</title>\n'
    '  <link rel="stylesheet" href="/guide.css">\n'
    '  <script src="/guide.js" defer></script>\n'
    '</head>\n'
    '<body>\n'
    '  <a class="g-skip" id="guide-skip" href="#guide-main">Skip to content</a>\n'
    '  <header class="g-top" id="guide-top"></header>\n'
    '  <main class="g-main" id="guide-main" tabindex="-1"></main>\n'
    '</body>\n'
    '</html>\n'
).encode('utf-8')
GUIDE_HTML_ETAG = hashlib.sha256(GUIDE_HTML).hexdigest()[:32]

_CACHE_LOCK = threading.Lock()
_PACK_CACHE: dict[tuple[str, str], tuple[int, int, str, bytes]] = {}


def normalize_lang(raw: str) -> str:
    code = (raw or '').strip()
    if code.lower() == 'zh-cn':
        return 'zh'
    code = code.lower()
    if LANG_RE.fullmatch(code) and code in LANGS:
        return code
    return ''


def load_pack(lang: str, *, root: Path | None = None) -> tuple[bytes, str] | None:
    """Lazily read and decompress proxy_workbench/guides/<lang>.xz, cached by (mtime_ns, size)."""
    code = normalize_lang(lang)
    if not code:
        return None
    base = root if root is not None else paths.PACKAGE
    pack_path = base / 'guides' / f'{code}.xz'
    try:
        stat = pack_path.stat()
    except OSError:
        return None
    cache_key = (str(pack_path), code)
    with _CACHE_LOCK:
        cached = _PACK_CACHE.get(cache_key)
        if cached is not None and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
            return cached[3], cached[2]
    try:
        raw_xz = pack_path.read_bytes()
        payload = lzma.decompress(raw_xz)
    except (OSError, lzma.LZMAError):
        return None
    etag = hashlib.sha256(payload).hexdigest()[:32]
    with _CACHE_LOCK:
        _PACK_CACHE[cache_key] = (stat.st_mtime_ns, stat.st_size, etag, payload)
    return payload, etag


def serve(handler, path) -> None:
    """Serve /guide, /guide/, /guide/<name>, and /guide-data/<lang> without a session."""
    route = path.path
    if route.startswith('/guide-data/'):
        lang_part = route[len('/guide-data/'):]
        if '/' in lang_part or lang_part != lang_part.strip():
            return handler.respond(404, dict(error='Guide pack not found.'))
        loaded = load_pack(lang_part)
        if loaded is None:
            return handler.respond(404, dict(error='Guide pack not found.'))
        payload, etag = loaded
        return handler.respond(200, payload, 'application/json; charset=utf-8', etag=etag, cache='no-cache')

    if route == '/guide':
        name = ''
    elif route.startswith('/guide/'):
        name = route[len('/guide/'):]
    else:
        return handler.respond(404, dict(error='Guide not found.'))

    if name and not NAME_RE.fullmatch(name):
        return handler.respond(404, dict(error='Guide not found.'))

    return handler.respond(200, GUIDE_HTML, 'text/html; charset=utf-8', etag=GUIDE_HTML_ETAG, cache='no-cache')
