"""Shared opt-in fallback download settings and source telemetry.

Disabled by default so existing behavior stays unchanged until the person enables
backup download places. Never exposes raw custom URLs in diagnostic snapshots.
"""
from __future__ import annotations

from contextlib import suppress
import json
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import urlsplit

from proxy_workbench.base import local_files, paths
from proxy_workbench.base.held import patiently
from proxy_workbench.unblock.servers.portmap import save_private

SETTINGS_FILE = 'fallback-sources.json'
MAX_BYTES = 64 * 1024
MAX_MIRROR_LEN = 512

# Built-in project mirror origins only — no new third-party services.
PROXYWORKBENCH_ORIGIN = 'https://proxyworkbench.com'
PROXYWORKBENCH_GH = 'https://proxyworkbench.com/gh'
# The branch with the signed note about the newest version, see spare_note. The note says who has the files as well:
# jsDelivr takes no file above 20 MB and does not want to be a store of files, so it has the note alone.
GITHUB_RAW_UPDATES = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/spare'
JSDELIVR_UPDATES = 'https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@spare'
PROXYWORKBENCH_UPDATES = 'https://proxyworkbench.com/gh/proxy-workbench/desktop'

_SOURCE_KINDS = frozenset({'github', 'github_raw', 'jsdelivr', 'proxyworkbench', 'custom', 'mirror'})
_VERIFIED_CODES = frozenset({'tls', 'ed25519', 'sha256', 'ed25519+sha256'})
_JSDELIVR_HOSTS = frozenset({'cdn.jsdelivr.net', 'fastly.jsdelivr.net', 'gcore.jsdelivr.net', 'testingcf.jsdelivr.net'})
_KNOWN_MIRROR_HOSTS = frozenset({'raw.githack.com', 'cdn.statically.io'})
_PUBLIC_HOSTS = frozenset({'github.com', 'raw.githubusercontent.com', 'proxyworkbench.com'}) | _JSDELIVR_HOSTS | _KNOWN_MIRROR_HOSTS
_URL_ALLOWED = re.compile(r'[\x21-\x7e]+')
_HOST_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')
_PATH_ALLOWED = re.compile(r'(?:/[A-Za-z0-9._~-]+)*')
_LOCAL_HOSTS = frozenset({'127.0.0.1', 'localhost', '::1'})
_LOCK = threading.RLock()


def validate_custom_mirror(url: str, *, allow_http_local: bool = False) -> str:
    """Validate and normalize a person's optional HTTPS base URL.

    Returns ``""`` for empty input. Raises ``ValueError('invalid_mirror')`` otherwise.
    """
    if url is None:
        return ''
    if type(url) is not str:
        raise ValueError('invalid_mirror')
    text = url.strip()
    if not text:
        return ''
    text = text.rstrip('/')
    if len(text) > MAX_MIRROR_LEN or not _URL_ALLOWED.fullmatch(text):
        raise ValueError('invalid_mirror')
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError:
        raise ValueError('invalid_mirror') from None
    if (parts.username is not None or parts.password is not None
            or parts.query or parts.fragment):
        raise ValueError('invalid_mirror')
    host = (parts.hostname or '').lower()
    if not host:
        raise ValueError('invalid_mirror')
    is_local = allow_http_local and host in _LOCAL_HOSTS
    if is_local:
        if parts.scheme not in ('http', 'https'):
            raise ValueError('invalid_mirror')
    else:
        if parts.scheme != 'https' or port not in (None, 443):
            raise ValueError('invalid_mirror')
        from proxy_workbench.unblock.nodes import public_nodes
        if (host.endswith('.alt')
                or not public_nodes.public_host(host)
                or not host.split('.')[-1][:1].isalpha()
                or any(not _HOST_LABEL.fullmatch(part) for part in host.split('.'))):
            raise ValueError('invalid_mirror')
    path = parts.path
    if path:
        segments = path.split('/')[1:]
        if (any(seg in ('', '.', '..') for seg in segments)
                or not _PATH_ALLOWED.fullmatch(path)):
            raise ValueError('invalid_mirror')
    port_part = f':{port}' if (is_local and port is not None) else ''
    host_out = f'[{host}]' if ':' in host else host
    return f'{parts.scheme}://{host_out}{port_part}{path}'


def _norm_prefix(url: str) -> str:
    text = (url or '').strip().rstrip('/')
    if not text:
        return ''
    try:
        parts = urlsplit(text)
    except ValueError:
        return text
    if not parts.scheme or not parts.hostname:
        return text
    host = parts.hostname.lower()
    host_out = f'[{host}]' if ':' in host else host
    port = parts.port
    default_port = 443 if parts.scheme.lower() == 'https' else 80 if parts.scheme.lower() == 'http' else None
    port_part = f':{port}' if (port is not None and port != default_port) else ''
    return f'{parts.scheme.lower()}://{host_out}{port_part}{parts.path}'


def classify_source(url_or_id: str, custom_mirror: str = '') -> tuple[str, str]:
    """Classify a download URL or source id into ``(kind, safe_host)``.

    Never returns unknown or private hostnames.
    """
    text = (url_or_id or '').strip()
    if not text:
        return ('', '')
    if text in ('github', 'github.com'):
        return ('github', 'github.com')
    if text in ('github_raw', 'raw.githubusercontent.com'):
        return ('github_raw', 'raw.githubusercontent.com')
    if text in ('jsdelivr', 'cdn.jsdelivr.net'):
        return ('jsdelivr', 'cdn.jsdelivr.net')
    if text in ('proxyworkbench', 'proxyworkbench.com'):
        return ('proxyworkbench', 'proxyworkbench.com')
    if text == 'custom':
        return ('custom', 'custom')
    if custom_mirror:
        base = _norm_prefix(custom_mirror)
        norm = _norm_prefix(text)
        if base and (norm == base or norm.startswith(base + '/')):
            return ('custom', 'custom')
    host = ''
    try:
        host = (urlsplit(text).hostname or '').lower()
    except ValueError:
        host = ''
    if host == 'github.com':
        return ('github', 'github.com')
    if host == 'raw.githubusercontent.com':
        return ('github_raw', 'raw.githubusercontent.com')
    if host in _JSDELIVR_HOSTS:
        return ('jsdelivr', host)
    if host == 'proxyworkbench.com':
        return ('proxyworkbench', 'proxyworkbench.com')
    if host in _KNOWN_MIRROR_HOSTS:
        return ('mirror', host)
    return ('mirror', 'mirror')


def _empty_state() -> dict:
    return dict(schema=1, enabled=False, custom_mirror='', lists=None, updates=None)


def _clean_entry(raw, extra_key: str) -> dict | None:
    if not isinstance(raw, dict):
        return None
    source = raw.get('source')
    host = raw.get('host')
    verified = raw.get('verified')
    at = raw.get('at')
    if source not in _SOURCE_KINDS or type(at) is not int or not 0 <= at < 10**12:
        return None
    if type(host) is not str or len(host) > 253:
        return None
    if source == 'custom':
        host = 'custom'
    elif source == 'mirror' and host not in _KNOWN_MIRROR_HOSTS:
        host = 'mirror'
    elif host not in _PUBLIC_HOSTS:
        host = 'mirror'
        source = 'mirror'
    if verified not in _VERIFIED_CODES:
        verified = ''
    extra = raw.get(extra_key, '')
    if type(extra) is not str or len(extra) > 80:
        extra = ''
    return {
        'source': source,
        'host': host,
        'verified': verified,
        'at': at,
        extra_key: extra,
    }


def _read_state(data: Path | None, *, strict_io: bool = False) -> dict:
    if data is None:
        return _empty_state()
    try:
        path = local_files.local_path(Path(data)) / SETTINGS_FILE     # The folder may be a disk of its own.
        def _load_text():
            info = path.lstat()
            if not paths.regular_file(info) or info.st_size > MAX_BYTES:
                return None
            return path.read_text(encoding='utf-8')
        text = patiently(_load_text)
        if text is None:
            return _empty_state()
        raw = json.loads(text)
    except FileNotFoundError:
        return _empty_state()
    except OSError:
        if strict_io:
            raise
        return _empty_state()
    except (ValueError, RecursionError):
        return _empty_state()
    if not isinstance(raw, dict):
        return _empty_state()
    enabled = raw.get('enabled')
    if type(enabled) is not bool:
        enabled = False
    raw_mirror = raw.get('custom_mirror')
    if type(raw_mirror) is not str or len(raw_mirror) > MAX_MIRROR_LEN:
        custom_mirror = ''
    else:
        try:
            custom_mirror = validate_custom_mirror(raw_mirror)
        except ValueError:
            custom_mirror = ''
    return {
        'schema': 1,
        'enabled': enabled,
        'custom_mirror': custom_mirror,
        'lists': _clean_entry(raw.get('lists'), 'list_id'),
        'updates': _clean_entry(raw.get('updates'), 'version'),
    }


def _write_state(data: Path, state: dict) -> None:
    target_dir = local_files.local_path(Path(data))
    target_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = target_dir / SETTINGS_FILE
    save_private(path, state, owner_only=True)


def load_settings(data: Path | None) -> dict:
    """Return ``{enabled, custom_mirror}``; defaults to disabled."""
    state = _read_state(data)
    return {'enabled': state['enabled'], 'custom_mirror': state['custom_mirror']}


def save_settings(data: Path, *, enabled: bool, custom_mirror: str = '',
                  allow_http_local: bool = False) -> dict:
    """Validate and save opt-in fallback settings while keeping source telemetry."""
    if type(enabled) is not bool:
        raise ValueError('invalid_mirror')
    cleaned = validate_custom_mirror(custom_mirror, allow_http_local=allow_http_local)
    with _LOCK:
        state = _read_state(data, strict_io=True)
        state['enabled'] = enabled
        state['custom_mirror'] = cleaned
        _write_state(data, state)
    return {'enabled': state['enabled'], 'custom_mirror': state['custom_mirror']}


def list_backup_roots(data: Path | None) -> tuple[str, ...]:
    """Return active backup roots for server lists, or ``()`` while opted out."""
    if data is None:
        return ()
    settings = load_settings(data)
    if not settings['enabled']:
        return ()
    roots = [PROXYWORKBENCH_GH]
    if settings['custom_mirror']:
        roots.append(settings['custom_mirror'])
    return tuple(dict.fromkeys(roots))


def update_fallback_origins(data: Path | None, *, include_custom: bool = True) -> tuple[tuple[str, str], ...]:
    """Return ordered ``(kind, base_url)`` pairs for Desktop updates when opted in."""
    if data is None:
        return ()
    settings = load_settings(data)
    if not settings['enabled']:
        return ()
    origins = [
        ('github_raw', GITHUB_RAW_UPDATES),
        ('jsdelivr', JSDELIVR_UPDATES),
        ('proxyworkbench', PROXYWORKBENCH_UPDATES),
    ]
    if include_custom and settings['custom_mirror']:
        origins.append(('custom', settings['custom_mirror']))
    return tuple(origins)


def record_list_source(data: Path | None, url: str, *, verified: str,
                       list_id: str = '', at: int | None = None) -> None:
    """Record where the latest verified server list came from (best-effort)."""
    if data is None or not url:
        return
    with suppress(OSError, ValueError), _LOCK:
        state = _read_state(data, strict_io=True)
        source, host = classify_source(url, state['custom_mirror'])
        if not source:
            return
        safe_verified = verified if verified in _VERIFIED_CODES else ''
        safe_id = str(list_id)[:80] if list_id else ''
        stamp = int(time.time()) if at is None else int(at)
        state['lists'] = {
            'source': source,
            'host': host,
            'verified': safe_verified,
            'at': stamp,
            'list_id': safe_id,
        }
        _write_state(Path(data), state)


def record_collected_lists(data: Path | None, reports) -> None:
    """Record the best verified project list (else first ok list) from collect reports."""
    if data is None or not reports:
        return
    chosen = None
    for report in reports:
        if report.state == 'ok' and report.source_url:
            if str(report.id).startswith('proxy-workbench-'):
                chosen = report
                break
            if chosen is None:
                chosen = report
    if chosen is None:
        return
    from proxy_workbench.unblock.nodes import signed_list
    verified = getattr(chosen, 'verified', '') or ('ed25519' if signed_list.path_of(chosen.source_url) else 'tls')
    record_list_source(data, chosen.source_url, verified=verified, list_id=chosen.id)


def record_update_source(data: Path | None, source_or_url: str, *, verified: str,
                         version: str = '', at: int | None = None) -> None:
    """Record where the latest update check or download came from (best-effort)."""
    if data is None or not source_or_url:
        return
    with suppress(OSError, ValueError), _LOCK:
        state = _read_state(data, strict_io=True)
        source, host = classify_source(source_or_url, state['custom_mirror'])
        if not source:
            return
        safe_verified = verified if verified in _VERIFIED_CODES else ''
        safe_version = str(version)[:32] if version else ''
        stamp = int(time.time()) if at is None else int(at)
        state['updates'] = {
            'source': source,
            'host': host,
            'verified': safe_verified,
            'at': stamp,
            'version': safe_version,
        }
        _write_state(Path(data), state)


def _offline_pack_history(data: Path | None) -> dict | None:
    if data is None:
        return None
    try:
        path = local_files.local_path(Path(data) / 'offline-pack' / 'history.json')
        info = path.lstat()
        if not paths.regular_file(info) or info.st_size > MAX_BYTES:
            return None
        raw = json.loads(path.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError, OSError, RecursionError):
        return None
    return raw if isinstance(raw, dict) else None


def diagnostic_snapshot(data: Path | None) -> dict:
    """Safe, redacted snapshot for ``/api/diagnostics`` and diagnostic bundles.

    Never includes the raw custom mirror URL or local filesystem paths.
    """
    state = _read_state(data)
    lists_entry = dict(state['lists']) if state['lists'] is not None else None
    updates_entry = dict(state['updates']) if state['updates'] is not None else None
    if lists_entry is None or updates_entry is None:
        history = _offline_pack_history(data)
        if history is not None:
            raw_source = history.get('source')
            if type(raw_source) is str and raw_source:
                kind, host = classify_source(raw_source, state['custom_mirror'])
                if lists_entry is None and type(history.get('stamp')) is int and history['stamp'] > 0:
                    lists_entry = {
                        'source': kind,
                        'host': host,
                        'verified': 'ed25519',
                        'at': history['stamp'],
                        'list_id': 'fresh.txt',
                    }
                if updates_entry is None and type(history.get('version')) is str and history['version']:
                    updates_entry = {
                        'source': kind,
                        'host': host,
                        'verified': 'ed25519+sha256',
                        'at': int(history.get('switched') or 0),
                        'version': history['version'][:32],
                    }
    return {
        'enabled': state['enabled'],
        'custom_mirror_set': bool(state['custom_mirror']),
        'lists': lists_entry,
        'updates': updates_entry,
    }
