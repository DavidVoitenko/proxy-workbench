"""One-click travel kit builder reusing the existing offline handoff modules.

Builds a verified folder or ZIP archive containing:

* ``servers/`` — untouched Ed25519-signed server list(s) (``<CC>.txt`` and/or
  ``fresh.txt``) plus an encrypted ``trip-<cc>.pwopen`` bundle whose password is
  returned to the caller and never written into the kit;
* ``installers/`` — optional verified installers for the chosen devices;
* ``iphone/`` — optional sing-box JSON and Clash/Mihomo YAML profiles;
* ``README-<lang>.txt`` / ``README-<lang>.html`` — short memo in the user's
  language (all 24 UI languages supported, RTL-aware);
* ``updates.json`` — the signed note of the project about the installers, when a spare place has it, see ``spare_note``;
* ``SHA256SUMS.txt`` and ``TRIP-KIT.json`` — exact sizes and SHA-256 digests.

Nothing is installed, executed or sent anywhere. Every signed list, installer
container, checksum and iPhone profile invariant is verified before publication
and can be re-verified offline via :func:`verify_kit`.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import html
import inspect
import io
import json
import os
from pathlib import Path
import re
import stat
import time
import zipfile
import zlib

from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION
from proxy_workbench.base.local_files import local_path
from proxy_workbench.delivery import (
    fallback_sources,
    offline_delivery,
    offline_kit as kit,
    offline_pack as pack,
    spare_note,
    update_preflight as preflight,
)
from proxy_workbench.unblock.nodes import opens, public_nodes, signed_list
from proxy_workbench.unblock.nodes.model import UnblockError, unique
from proxy_workbench.unblock.service import countries
from proxy_workbench.unblock.sharing import handoff, iphone_profiles
from proxy_workbench.unblock.sharing.trip_kit_memo import MEMOS
from proxy_workbench.vpn import distribution as dist
from proxy_workbench.vpn.exits import VpnError


FORMAT = 'proxy-workbench/trip-kit/v1'
MANIFEST = 'TRIP-KIT.json'
SUMS = 'SHA256SUMS.txt'
OUTPUT_FORMATS = ('zip', 'folder')
MAX_KIT_BYTES = 2 << 30
MAX_SERVERS = 200
MAX_KIT_FILES = 32
_MAX_TEXT = 1 << 20
_MAX_MANIFEST = 256 << 10
_FIXED_TIME = (1980, 1, 1, 0, 0, 0)
_FILE_ATTR = (stat.S_IFREG | 0o600) << 16
_READ_CHUNK = 64 << 10
_SHA256_RE = re.compile(r'[0-9a-f]{64}')
_COUNTRY_RE = re.compile(r'[A-Z]{2}')
_SUM_LINE_RE = re.compile(r'([0-9a-f]{64})  ([A-Za-z0-9][A-Za-z0-9._/-]{0,200})')
_VERSION_RE = re.compile(r'[0-9]{1,9}(?:\.[0-9]{1,9}){2}(?:(?:a|b|rc)[0-9]{1,9})?')

LANGUAGES = (
    'en', 'ru', 'uk', 'de', 'es', 'fr', 'pt', 'it', 'pl', 'tr', 'zh', 'ja',
    'fa', 'ar', 'hi', 'id', 'vi', 'ko', 'ur', 'bn', 'uz', 'kk', 'az', 'my',
)
RTL_LANGUAGES = frozenset({'ar', 'fa', 'ur'})

PLATFORMS = {
    'windows-x64': 'proxy-workbench-{v}-windows-x64-setup.exe',
    'windows-arm64': 'proxy-workbench-{v}-windows-arm64-setup.exe',
    'macos-arm64': 'proxy-workbench-{v}-macos-arm64.dmg',
    'macos-x86_64': 'proxy-workbench-{v}-macos-x86_64.dmg',
    'linux-x86_64': 'proxy-workbench-{v}-linux-x86_64.AppImage',
    'linux-arm64': 'proxy-workbench-{v}-linux-arm64.AppImage',
    'android-arm64': 'workbench-vpn-{v}-android-arm64.apk',
}

# Conservative fallback sizes (bytes) when offline or when HEAD size is unavailable.
_ESTIMATED_BYTES = {
    'windows-x64': 95 << 20,
    'windows-arm64': 95 << 20,
    'macos-arm64': 110 << 20,
    'macos-x86_64': 115 << 20,
    'linux-x86_64': 110 << 20,
    'linux-arm64': 105 << 20,
    'android-arm64': 35 << 20,
}
_ESTIMATED_SERVERS_BYTES = 180 << 10
_ESTIMATED_IPHONE_BYTES = 96 << 10
_ESTIMATED_MEMO_BYTES = 24 << 10

_STORED_SUFFIXES = ('.exe', '.dmg', '.appimage', '.apk', '.pwopen')
#: What Finder and Explorer leave in a folder that somebody has only looked at. On a USB stick macOS also keeps a `._name`
#: beside every installer. Nothing of it is ever read.
_LITTER = frozenset(('.DS_Store', 'Thumbs.db', 'desktop.ini'))


def _load_memos() -> dict:
    return MEMOS


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_json(obj: dict) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + '\n').encode('utf-8')


def _format_utc(stamp: int) -> str:
    return datetime.fromtimestamp(int(stamp), timezone.utc).strftime('%Y-%m-%d %H:%M UTC')


def clean_country(code: object) -> str:
    if type(code) is not str:
        raise UnblockError('invalid_country')
    cc = code.strip().upper()
    if not _COUNTRY_RE.fullmatch(cc) or cc in countries.NOWHERE:
        raise UnblockError('invalid_country')
    return cc


def clean_platforms(platforms) -> tuple[str, ...]:
    if not platforms:
        return ()
    result = []
    seen = set()
    for item in platforms:
        if type(item) is not str:
            raise UnblockError('unsupported_platform')
        pid = item.strip()
        if pid not in PLATFORMS:
            raise UnblockError('unsupported_platform', pid)
        if pid not in seen:
            seen.add(pid)
            result.append(pid)
    return tuple(result)


def clean_format(fmt: object) -> str:
    if type(fmt) is not str:
        raise UnblockError('invalid_format')
    value = fmt.strip().lower()
    if value not in OUTPUT_FORMATS:
        raise UnblockError('invalid_format')
    return value


def clean_language(code: object) -> str:
    if type(code) is not str:
        return 'en'
    tag = code.strip().lower().replace('_', '-').split('-', 1)[0]
    return tag if tag in LANGUAGES else 'en'


def _clean_version(version: object | None) -> str:
    ver = PRODUCT_VERSION if version is None else version
    if type(ver) is not str or not _VERSION_RE.fullmatch(ver):
        raise UnblockError('invalid_release')
    return ver


def _asset_name(platform_id: str, version: str) -> str:
    return PLATFORMS[platform_id].format(v=version)


def _container_suffix(filename: str) -> str:
    lowered = filename.lower()
    if lowered.endswith('.apk'):
        return '.zip'
    for suffix in ('.exe', '.dmg', '.appimage', '.zip', '.tar.gz', '.msi', '.pkg', '.whl'):
        if lowered.endswith(suffix):
            return suffix
    return Path(filename).suffix.lower()


def _check_installer_bytes(filename: str, content: bytes) -> None:
    suffix = _container_suffix(filename)
    try:
        offline_delivery._check_app_container(io.BytesIO(content), suffix, len(content))
    except VpnError as exc:
        raise UnblockError(exc.code, filename) from None


def _verify_signed_list(path_name: str, raw: bytes, *, now: int | None = None,
                        allow_expired: bool = False) -> tuple[int, list]:
    """Verify Ed25519 signature, completeness, freshness and usable encrypted nodes."""
    if not isinstance(raw, (bytes, bytearray)) or not 0 < len(raw) <= public_nodes.MAX_BYTES:
        raise UnblockError('invalid_list')
    if getattr(raw, 'cut', False):
        raise UnblockError('expired_or_incomplete_list')
    data = bytes(raw)
    first, sep, body = data.partition(b'\n')
    if not sep or len(first) > preflight.MAX_MANIFEST or body.count(b'\n') > public_nodes.MAX_LISTED:
        raise UnblockError('invalid_list')
    sure = signed_list.proved(path_name, data, signed_list.KEYS)
    if not sure or sure != body:
        raise UnblockError('invalid_list_signature')
    parts = first.split()
    if len(parts) != 8:
        raise UnblockError('invalid_list_signature')
    stamp = opens.parse_utc(parts[4].decode('ascii', errors='strict'))
    sig_b64 = parts[7]
    try:
        sig_raw = base64.b64decode(sig_b64, validate=True)
    except ValueError:
        raise UnblockError('invalid_list_signature') from None
    if len(sig_raw) != 64 or base64.b64encode(sig_raw) != sig_b64:
        raise UnblockError('invalid_list_signature')
    current = int(time.time()) if now is None else int(now)
    if stamp is None or stamp > current:
        raise UnblockError('clock_wrong' if allow_expired and stamp is not None else 'expired_or_incomplete_list')
    if not allow_expired and not signed_list.whole(data, sure, current):
        raise UnblockError('expired_or_incomplete_list')
    if allow_expired:
        expected_blocks = parts[6].count(b',') + 1
        block_lines = int(parts[5])
        if block_lines <= 0 or len(signed_list._blocks(sure, block_lines)) != expected_blocks:
            raise UnblockError('expired_or_incomplete_list')
    nodes = unique(public_nodes._usable(sure, allow_plain=False)[0])
    if not nodes:
        raise UnblockError('no_usable_servers')
    return int(stamp), nodes


def _node_country(node) -> str | None:
    place = iphone_profiles._place(node)
    if place:
        return place
    return countries.from_title(node.name)


def _select_servers(country: str, country_nodes, fresh_nodes, own_nodes=()):
    """Put own nodes (if explicitly given) and matching country nodes first, then fresh reserve."""
    own_list = unique(list(own_nodes)) if own_nodes else []
    country_keys = {node.key for node in country_nodes}
    country_matched = []
    other_nodes = []
    seen = {node.key for node in own_list}
    for node in (*country_nodes, *fresh_nodes):
        if node.key in seen:
            continue
        seen.add(node.key)
        if _node_country(node) == country or node.key in country_keys:
            country_matched.append(node)
        else:
            other_nodes.append(node)
    all_nodes = unique([*own_list, *country_matched, *other_nodes])[:MAX_SERVERS]
    all_keys = {node.key for node in all_nodes}
    country_count = sum(1 for node in country_matched if node.key in all_keys)
    return all_nodes, country_matched, country_count


def _read_pack_header(pack_path: Path, public_key_file: Path | None) -> dict:
    """Read and Ed25519-verify ONLY the header line of a `.pwpack` file without unpacking."""
    try:
        public = pack._keys(public_key_file)
        with dist._read(dist._local(pack_path), private=False) as (source, info):
            if not (64 < info.st_size <= pack.MAX_PACK):
                raise VpnError('invalid_pack_size')
            document, _, size = pack.head(source, public)
            if size != info.st_size:
                raise VpnError('incomplete_pack')
        return document
    except (VpnError, preflight.Refusal) as exc:
        raise UnblockError(str(exc)) from None
    except (OSError, ValueError, TypeError, RecursionError):
        raise UnblockError('invalid_pack') from None


def _extract_pack_payload(pack_path: Path, public_key_file: Path | None, wanted_names: set[str]):
    """Verify the entire `.pwpack` file and extract `fresh.txt` and requested installers."""
    try:
        public = pack._keys(public_key_file)
        report, nodes = pack._read_pack(pack_path, public, None)
        files = report['files']
        fresh_raw = b''
        installers: dict[str, tuple[bytes, str]] = {}
        with dist._read(dist._local(pack_path), private=False) as (source, info):
            line = source.readline(preflight.MAX_MANIFEST + 1)
            source.read(64)
            fresh_size = files[pack._FRESH]['size']
            fresh_raw = source.read(fresh_size)
            if len(fresh_raw) != fresh_size or _sha256(fresh_raw) != files[pack._FRESH]['sha256']:
                raise VpnError('file_mismatch')
            for name in sorted(files.keys() - {pack._FRESH}):
                row = files[name]
                if name in wanted_names:
                    data = source.read(row['size'])
                    if len(data) != row['size'] or _sha256(data) != row['sha256']:
                        raise VpnError('file_mismatch')
                    installers[name] = (data, row['sha256'])
                else:
                    pack._copy(source, None, row)
        return report, fresh_raw, nodes, installers
    except (VpnError, preflight.Refusal) as exc:
        raise UnblockError(str(exc)) from None
    except (OSError, ValueError, TypeError, RecursionError):
        raise UnblockError('invalid_pack') from None


async def _call_fetch(fetch, url: str) -> bytes | None:
    if fetch is None:
        return None
    try:
        quick = inspect.iscoroutinefunction(fetch) or inspect.iscoroutinefunction(getattr(fetch, '__call__', None))
        body = fetch(url) if quick else await asyncio.to_thread(fetch, url)
        if inspect.isawaitable(body):
            body = await body
        if not isinstance(body, (bytes, bytearray)) or not body:
            return None
        return bytes(body)
    except Exception:
        return None


async def _call_head(head_fetch, url: str) -> int | None:
    if head_fetch is None:
        return None
    try:
        quick = inspect.iscoroutinefunction(head_fetch) or inspect.iscoroutinefunction(getattr(head_fetch, '__call__', None))
        result = head_fetch(url) if quick else await asyncio.to_thread(head_fetch, url)
        if inspect.isawaitable(result):
            result = await result
        if type(result) is int and 0 < result <= pack.MAX_APP:
            return result
        if isinstance(result, str) and result.strip().isdigit():
            val = int(result.strip())
            if 0 < val <= pack.MAX_APP:
                return val
    except Exception:
        return None
    return None


def _inspect_cached(cache_dir: Path | None, asset_names: list[str]) -> dict[str, handoff.Item]:
    if cache_dir is None or not asset_names:
        return {}
    folder = Path(cache_dir)
    if not folder.is_dir():
        return {}
    found: dict[str, handoff.Item] = {}
    for name in asset_names:
        candidate = folder / name
        if not candidate.is_file() or candidate.is_symlink():
            continue
        try:
            items = handoff.inspect_files([candidate])
        except UnblockError:
            continue
        if items and items[0].verdict.verified:
            found[name] = items[0]
    return found


async def _fetch_catalog_sizes(fetch, sources, public_hex: str | None) -> dict[str, tuple[int, str]]:
    if fetch is None or not sources:
        return {}
    for source in sources:
        raw = await _call_fetch(fetch, source.url(handoff.EVIDENCE))
        if raw is None or len(raw) > preflight.MAX_MANIFEST:
            continue
        try:
            payload = json.loads(raw, object_pairs_hook=preflight._unique)
            if public_hex is None and preflight._BUILTIN_PUBLISHER is None:
                continue
            candidates = preflight._verify_catalog(payload, public_hex, require_newer=False)
            return {name: (item.size, item.sha256.lower()) for name, item in candidates.items() if item.size}
        except Exception:
            continue
    return {}


async def _fetch_signed_source(fetch, source, rel_path: str, now: int) -> tuple[bytes, int, list] | None:
    if fetch is None:
        return None
    urls = (source.url, *source.mirrors)
    for url in urls:
        raw = await _call_fetch(fetch, url)
        if raw is None:
            continue
        try:
            stamp, nodes = _verify_signed_list(rel_path, raw, now=now)
            return raw, stamp, nodes
        except UnblockError:
            continue
    return None


def _render_memo(
    lang: str,
    country: str,
    created: int,
    expires: int,
    servers_count: int,
    country_count: int,
    installer_names: list[str],
    iphone_names: list[str],
    file_rows: list[dict],
) -> tuple[bytes, bytes]:
    memos = _load_memos()
    text = memos.get(lang) or memos['en']
    direction = 'rtl' if lang in RTL_LANGUAGES or text.get('dir') == 'rtl' else 'ltr'
    values = dict(
        country=country,
        date=_format_utc(created),
        count=servers_count,
        country_count=country_count,
    )
    expires_values = dict(country=country, date=_format_utc(expires), count=servers_count, country_count=country_count)
    title = text['title']
    subtitle = text['subtitle'].format(**values)
    created_line = text['created'].format(**values)
    expires_line = text['expires'].format(**expires_values)
    contents_lines = [text['item_servers'].format(**values)]
    if installer_names:
        contents_lines.append(text['item_installers'].format(count=len(installer_names), country=country, date=_format_utc(created), country_count=country_count))
    if iphone_names:
        contents_lines.append(text['item_iphone'])
    steps = [text['step_verify']]
    if installer_names:
        steps.append(text['step_install'])
    steps.append(text['step_servers'])
    if iphone_names:
        steps.append(text['step_iphone'])

    if installer_names:
        ps_target = r'.\installers\<file>'
    elif any(row['path'] == f'servers/{pack._FRESH}' for row in file_rows):
        ps_target = rf'.\servers\{pack._FRESH}'
    elif file_rows:
        ps_target = '.\\' + file_rows[0]['path'].replace('/', '\\')
    else:
        ps_target = r'.\servers\<file>'
    verify_cmds = [
        'shasum -a 256 -c SHA256SUMS.txt',
        'sha256sum -c SHA256SUMS.txt',
        f'Get-FileHash {ps_target} -Algorithm SHA256',
    ]

    txt_lines = [
        title,
        '=' * len(title),
        subtitle,
        created_line,
        expires_line,
        '',
        text['contents'],
        *(f'  - {line}' for line in contents_lines),
        '',
        text['steps_title'],
        *(f'  {idx}. {line}' for idx, line in enumerate(steps, 1)),
        '',
        text['password_note'],
        '',
        text['warning_public'],
        text['warning_local'],
        '',
        text['verify_title'],
        *(f'  {cmd}' for cmd in verify_cmds),
        '',
        text['files_title'],
        *(f'  {row["sha256"]}  {row["path"]} ({row["size"]} B)' for row in file_rows),
        '',
    ]
    txt_bytes = '\n'.join(txt_lines).encode('utf-8')

    esc = lambda v: html.escape(str(v), quote=True)
    contents_html = '\n'.join(f'      <li>{esc(line)}</li>' for line in contents_lines)
    steps_html = '\n'.join(f'      <li>{esc(line)}</li>' for line in steps)
    cmds_html = '\n'.join(esc(cmd) for cmd in verify_cmds)
    rows_html = '\n'.join(
        f'      <tr><td><code>{esc(row["path"])}</code></td><td>{row["size"]}</td><td><code>{esc(row["sha256"])}</code></td></tr>'
        for row in file_rows
    )
    page = f"""<!DOCTYPE html>
<html lang="{esc(lang)}" dir="{esc(direction)}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
  <title>{esc(title)} — {esc(country)}</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; line-height: 1.5; max-width: 900px; margin: 24px auto; padding: 0 16px; color: #1b1f23; background: #fff; }}
    .box {{ border: 1px solid #d0d7de; border-radius: 6px; padding: 12px 16px; margin: 12px 0; background: #f6f8fa; }}
    .warn {{ border-inline-start: 4px solid #9a6700; background: #fff8c5; padding: 12px 16px; margin: 12px 0; }}
    table {{ border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 0.9em; }}
    th, td {{ border: 1px solid #d0d7de; padding: 6px 8px; text-align: start; vertical-align: top; word-break: break-word; }}
    th {{ background: #f6f8fa; }}
    code, pre {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.9em; direction: ltr; unicode-bidi: embed; }}
    pre {{ background: #f6f8fa; border: 1px solid #d0d7de; border-radius: 6px; padding: 10px 12px; overflow-x: auto; }}
  </style>
</head>
<body>
  <h1>{esc(title)}</h1>
  <p><strong>{esc(subtitle)}</strong></p>
  <p>{esc(created_line)} · {esc(expires_line)}</p>
  <div class="box">
    <h2>{esc(text['contents'])}</h2>
    <ul>
{contents_html}
    </ul>
  </div>
  <h2>{esc(text['steps_title'])}</h2>
  <ol>
{steps_html}
  </ol>
  <div class="warn">
    <p><strong>{esc(text['password_note'])}</strong></p>
    <p>{esc(text['warning_public'])}</p>
    <p>{esc(text['warning_local'])}</p>
  </div>
  <h2>{esc(text['verify_title'])}</h2>
  <pre>{cmds_html}</pre>
  <h2>{esc(text['files_title'])}</h2>
  <table>
    <thead><tr><th>{esc(text.get('col_file', 'File'))}</th><th>{esc(text.get('col_bytes', 'Bytes'))}</th><th>SHA-256</th></tr></thead>
    <tbody>
{rows_html}
    </tbody>
  </table>
</body>
</html>
"""
    return txt_bytes, page.encode('utf-8')


def _check_note(raw: bytes):
    """The signed note of the project about the files of a release. It lets a kit prove its installers without a network."""
    try:
        return spare_note.read(raw)
    except spare_note.Refused as exc:
        raise UnblockError('invalid_list_signature' if exc.code == 'not_signed' else 'invalid_kit') from None


async def _find_note(fetch, installers: dict[str, bytes]) -> bytes | None:
    """That note, if GitHub has one about exactly these installers. Without it the kit is as good as before."""
    if fetch is None or not installers:
        return None
    raw = await _call_fetch(fetch, f'{fallback_sources.GITHUB_RAW_UPDATES}/{spare_note.NAME}')
    if raw is not None and len(raw) <= spare_note.MAX_NOTE:
        with suppress(spare_note.Refused):
            known = spare_note.read(raw).files
            if all(name in known and known[name].sha256 == _sha256(body) for name, body in installers.items()):
                return raw
    return None


def _sums_bytes(file_map: dict[str, bytes]) -> bytes:
    lines = [f'{_sha256(file_map[rel])}  {rel}' for rel in sorted(file_map)]
    return ('\n'.join(lines) + '\n').encode('utf-8')


def _build_zip_bytes(file_map: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', allowZip64=False) as archive:
        for rel in sorted(file_map):
            data = file_map[rel]
            info = zipfile.ZipInfo(rel, date_time=_FIXED_TIME)
            info.create_system = 3
            info.external_attr = _FILE_ATTR
            compress = zipfile.ZIP_STORED if rel.lower().endswith(_STORED_SUFFIXES) else zipfile.ZIP_DEFLATED
            info.compress_type = compress
            archive.writestr(info, data)
    return buf.getvalue()


async def plan(
    country: str,
    *,
    platforms=(),
    include_iphone: bool = True,
    output_format: str = 'zip',
    language: str = 'en',
    version: str | None = None,
    cache_dir: Path | None = None,
    pack_path: Path | None = None,
    public_key_file: Path | None = None,
    fetch=None,
    head_fetch=None,
    sources=None,
) -> dict:
    """Compute planned contents, sizes (before download) and verification method without writing."""
    cc = clean_country(country)
    chosen_platforms = clean_platforms(platforms)
    fmt = clean_format(output_format)
    lang = clean_language(language)
    ver = _clean_version(version)
    asset_map = {pid: _asset_name(pid, ver) for pid in chosen_platforms}

    pack_files: dict[str, dict] = {}
    if pack_path is not None:
        pack_files = _read_pack_header(Path(pack_path), public_key_file)['files']
        public_hex = None
        for name in asset_map.values():
            if name not in pack_files:
                raise UnblockError('missing_or_unknown_file', name)
        cached = {}
        uncached = []
        mirror_sources = ()
        catalog_sizes = {}
    else:
        public_hex = None
        if public_key_file is not None:
            public_hex = pack._publisher(public_key_file).hex()
        elif preflight._BUILTIN_PUBLISHER is not None:
            public_hex = preflight._BUILTIN_PUBLISHER.hex()
        cached = _inspect_cached(cache_dir, list(asset_map.values()))
        uncached = [name for name in asset_map.values() if name not in cached]
        mirror_sources = tuple(sources) if sources is not None else (handoff.mirrors(ver) if uncached and fetch else ())
        catalog_sizes = await _fetch_catalog_sizes(fetch, mirror_sources, public_hex) if uncached and fetch else {}

    items: list[dict] = []
    exact = True

    if pack_path is not None and pack._FRESH in pack_files:
        srv_bytes = pack_files[pack._FRESH]['size']
        items.append(dict(
            kind='servers',
            name=f'servers/{pack._FRESH}',
            bytes=srv_bytes,
            download_bytes=0,
            exact=True,
            cached=True,
            verified_by='pwpack',
        ))
    else:
        items.append(dict(
            kind='servers',
            name=f'servers/{cc}.txt + fresh.txt + trip-{cc.lower()}.pwopen',
            bytes=_ESTIMATED_SERVERS_BYTES,
            download_bytes=_ESTIMATED_SERVERS_BYTES,
            exact=False,
            cached=False,
            verified_by='ed25519',
        ))
        exact = False

    for pid in chosen_platforms:
        name = asset_map[pid]
        if name in pack_files:
            sz = pack_files[name]['size']
            items.append(dict(
                kind='installer',
                platform=pid,
                name=name,
                bytes=sz,
                download_bytes=0,
                exact=True,
                cached=True,
                verified_by='pwpack',
            ))
        elif name in cached:
            item = cached[name]
            items.append(dict(
                kind='installer',
                platform=pid,
                name=name,
                bytes=item.size,
                download_bytes=0,
                exact=True,
                cached=True,
                verified_by=item.verdict.code,
            ))
        elif name in catalog_sizes:
            sz, _ = catalog_sizes[name]
            items.append(dict(
                kind='installer',
                platform=pid,
                name=name,
                bytes=sz,
                download_bytes=sz,
                exact=True,
                cached=False,
                verified_by='signed_catalog',
            ))
        else:
            probed = None
            if head_fetch is not None and mirror_sources:
                for source in mirror_sources:
                    probed = await _call_head(head_fetch, source.url(name))
                    if probed is not None:
                        break
            if probed is not None:
                items.append(dict(
                    kind='installer',
                    platform=pid,
                    name=name,
                    bytes=probed,
                    download_bytes=probed,
                    exact=True,
                    cached=False,
                    verified_by='release_checksum',
                ))
            else:
                est = _ESTIMATED_BYTES[pid]
                items.append(dict(
                    kind='installer',
                    platform=pid,
                    name=name,
                    bytes=est,
                    download_bytes=est,
                    exact=False,
                    cached=False,
                    verified_by='release_checksum',
                ))
                exact = False

    if include_iphone:
        items.append(dict(
            kind='iphone',
            name=f'iphone/iphone-{cc.lower()}-singbox.json + clash.yaml',
            bytes=_ESTIMATED_IPHONE_BYTES,
            download_bytes=0,
            exact=False,
            cached=False,
            verified_by='profile_invariants',
        ))
        exact = False

    items.append(dict(
        kind='memo',
        name=f'README-{lang}.html + README-{lang}.txt + {SUMS}',
        bytes=_ESTIMATED_MEMO_BYTES,
        download_bytes=0,
        exact=False,
        cached=False,
        verified_by='sha256',
    ))

    total_bytes = sum(row['bytes'] for row in items)
    download_bytes = sum(row['download_bytes'] for row in items)
    exact = all(row['exact'] for row in items)
    return dict(
        country=cc,
        format=fmt,
        language=lang,
        version=ver,
        include_iphone=bool(include_iphone),
        items=items,
        total_bytes=total_bytes,
        download_bytes=download_bytes,
        exact=exact,
        verification=(
            'pwpack+ed25519+sha256' if pack_path is not None else 'ed25519+release_checksum+sha256'
        ),
    )


async def build(
    country: str,
    destination: Path,
    *,
    platforms=(),
    include_iphone: bool = True,
    output_format: str = 'zip',
    language: str = 'en',
    version: str | None = None,
    cache_dir: Path | None = None,
    pack_path: Path | None = None,
    public_key_file: Path | None = None,
    fetch=None,
    sources=None,
    own_nodes=(),
    clock=time.time,
) -> dict:
    """Build and self-verify a one-click travel kit as a folder or ZIP archive."""
    cc = clean_country(country)
    chosen_platforms = clean_platforms(platforms)
    fmt = clean_format(output_format)
    lang = clean_language(language)
    ver = _clean_version(version)
    target = local_path(str(destination))
    if os.path.lexists(target):
        raise UnblockError('destination_exists')

    now = int(clock())
    asset_map = {pid: _asset_name(pid, ver) for pid in chosen_platforms}
    wanted_assets = set(asset_map.values())

    server_files: dict[str, bytes] = {}
    installer_files: dict[str, bytes] = {}
    country_nodes = []
    fresh_nodes = []
    stamps: list[int] = []
    pack_installers: dict[str, tuple[bytes, str]] = {}

    if pack_path is not None:
        report, fresh_raw, nodes, pack_installers = await asyncio.to_thread(
            _extract_pack_payload, Path(pack_path), public_key_file, wanted_assets
        )
        stamp, verified_nodes = _verify_signed_list(pack._FRESH, fresh_raw, now=now)
        server_files[f'servers/{pack._FRESH}'] = fresh_raw
        fresh_nodes = verified_nodes
        stamps.append(stamp)
    else:
        country_res = await _fetch_signed_source(fetch, public_nodes.fresh_country(cc), f'servers/{cc}.txt', now)
        if country_res is not None:
            raw_cc, stamp_cc, nodes_cc = country_res
            server_files[f'servers/{cc}.txt'] = raw_cc
            country_nodes = nodes_cc
            stamps.append(stamp_cc)
        fresh_res = await _fetch_signed_source(fetch, public_nodes.FRESH, pack._FRESH, now)
        if fresh_res is not None:
            raw_fr, stamp_fr, nodes_fr = fresh_res
            server_files[f'servers/{pack._FRESH}'] = raw_fr
            fresh_nodes = nodes_fr
            stamps.append(stamp_fr)
        if not server_files:
            raise UnblockError('tripkit_no_servers')

    all_nodes, country_matched, country_count = _select_servers(cc, country_nodes, fresh_nodes, own_nodes)
    if not all_nodes:
        raise UnblockError('tripkit_no_servers')

    expires = min(stamps) + signed_list.FRESH
    if expires <= now:
        raise UnblockError('expired_or_incomplete_list')

    password = handoff.new_password()
    pwopen_name = f'servers/trip-{cc.lower()}{handoff.SUFFIX}'
    pwopen_bytes = handoff.bundle(all_nodes, [], password=password, expires=expires, clock=lambda: now)
    server_files[pwopen_name] = pwopen_bytes

    cached = _inspect_cached(cache_dir, list(asset_map.values())) if pack_path is None else {}
    mirror_sources = tuple(sources) if sources is not None else handoff.mirrors(ver)
    installer_names: list[str] = []
    for pid in chosen_platforms:
        name = asset_map[pid]
        if pack_path is not None:
            if name not in pack_installers:
                raise UnblockError('missing_or_unknown_file', name)
            raw_app, _ = pack_installers[name]
            _check_installer_bytes(name, raw_app)
        elif name in cached:
            raw_app = cached[name].read()
            _check_installer_bytes(name, raw_app)
        else:
            if fetch is None:
                raise UnblockError('file_unreadable', name)
            found = await handoff.download(name, mirror_sources, fetch)
            raw_app = found.item.read()
            _check_installer_bytes(name, raw_app)
            if cache_dir is not None:
                with suppress(UnblockError, OSError):
                    Path(cache_dir).mkdir(mode=0o700, parents=True, exist_ok=True)
                    await asyncio.to_thread(handoff.save, found.item, Path(cache_dir))
        installer_files[f'installers/{name}'] = raw_app
        installer_names.append(name)

    iphone_files: dict[str, bytes] = {}
    if include_iphone:
        pool = country_matched if country_matched else all_nodes
        sb_built = cl_built = None
        for candidate_pool in (pool, all_nodes):
            if sb_built is None:
                with suppress(UnblockError):
                    sb_built = iphone_profiles.build_singbox_profile(
                        candidate_pool, limit=iphone_profiles.COUNTRY_TARGET
                    )
            if cl_built is None:
                with suppress(UnblockError):
                    cl_built = iphone_profiles.build_clash_profile(
                        candidate_pool, limit=iphone_profiles.COUNTRY_TARGET
                    )
            if sb_built is not None and cl_built is not None:
                break
        if sb_built is not None:
            iphone_files[f'iphone/iphone-{cc.lower()}-singbox.json'] = sb_built.body
        if cl_built is not None:
            iphone_files[f'iphone/iphone-{cc.lower()}-clash.yaml'] = cl_built.body

    payload_files: dict[str, bytes] = {}
    note = await _find_note(fetch, {name.removeprefix('installers/'): body for name, body in installer_files.items()})
    if note is not None:
        payload_files[spare_note.NAME] = note
    payload_files.update(server_files)
    payload_files.update(installer_files)
    payload_files.update(iphone_files)

    file_rows = [
        dict(path=rel, size=len(payload_files[rel]), sha256=_sha256(payload_files[rel]))
        for rel in sorted(payload_files)
    ]
    txt_bytes, html_bytes = _render_memo(
        lang, cc, now, expires, len(all_nodes), country_count,
        installer_names, sorted(iphone_files), file_rows,
    )
    memo_txt = f'README-{lang}.txt'
    memo_html = f'README-{lang}.html'
    payload_files[memo_txt] = txt_bytes
    payload_files[memo_html] = html_bytes

    sums_bytes = _sums_bytes(payload_files)
    all_files = dict(payload_files)
    all_files[SUMS] = sums_bytes
    all_file_rows = [
        dict(path=rel, size=len(all_files[rel]), sha256=_sha256(all_files[rel]))
        for rel in sorted(all_files)
    ]
    manifest = dict(
        format=FORMAT,
        product=PRODUCT_NAME,
        version=ver,
        country=cc,
        language=lang,
        created=now,
        expires=expires,
        servers_count=len(all_nodes),
        country_servers_count=country_count,
        has_iphone=bool(iphone_files),
        installers=installer_names,
        verification='pwpack+ed25519+sha256' if pack_path is not None else 'ed25519+release_checksum+sha256',
        files=all_file_rows,
    )
    all_files[MANIFEST] = _canonical_json(manifest)

    if len(all_files) > MAX_KIT_FILES:
        raise UnblockError('too_many_files')
    total_size = sum(len(data) for data in all_files.values())
    if total_size > MAX_KIT_BYTES:
        raise UnblockError('bundle_too_large')

    if fmt == 'folder':
        with kit._errors('destination_unavailable'):
            parent_info = kit._folder(target.parent)
            if os.path.lexists(target):
                raise UnblockError('destination_exists')
        try:
            with kit._staged_folder(target, parent_info, 'destination_exists') as (staged, stage):
                made_dirs = set()
                for rel in sorted(all_files):
                    rel_path = Path(rel)
                    if rel_path.parent != Path('.') and rel_path.parent not in made_dirs:
                        stage.mkdir(staged / rel_path.parent)
                        made_dirs.add(rel_path.parent)
                    if rel.startswith('installers/'):
                        data = all_files[rel]
                        digest = hashlib.sha256(data).hexdigest() if os.name == 'nt' else None
                        with stage.write(staged / rel_path, sha256=digest) as stream:
                            if stream.write(data) != len(data):
                                raise UnblockError('storage_error')
                            stream.flush()
                            handoff._mark_downloaded(staged / rel_path)
                    else:
                        kit._write_new(staged / rel_path, all_files[rel], stage)
                verify_kit(staged, password=password, clock=lambda: now)
        except VpnError as exc:
            raise UnblockError(exc.code) from None
        output_size = total_size
    else:
        zip_bytes = _build_zip_bytes(all_files)
        with handoff._new_file(target, zip_bytes) as temporary:
            verify_kit(temporary, password=password, clock=lambda: now)
        output_size = len(zip_bytes)

    return dict(
        ok=True,
        path=str(target),
        format=fmt,
        country=cc,
        language=lang,
        version=ver,
        size=output_size,
        servers=len(all_nodes),
        country_servers=country_count,
        expires=expires,
        has_iphone=bool(iphone_files),
        installers=installer_names,
        memo=memo_html,
        files=all_file_rows,
        warnings=['iphone_unavailable'] if include_iphone and not iphone_files else [],
        verified=True,
        password=password,
    )


def _read_folder_files(folder: Path) -> dict[str, bytes]:
    if folder.is_symlink() or not folder.is_dir():
        raise UnblockError('invalid_kit')
    files: dict[str, bytes] = {}
    seen_lower: set[str] = set()
    total = 0
    for root, dirs, names in os.walk(folder, followlinks=False):
        root_path = Path(root)
        for d in dirs:
            if (root_path / d).is_symlink():
                raise UnblockError('unsafe_path')
        for name in names:
            full = root_path / name
            if full.is_symlink():
                raise UnblockError('unsafe_path')
            info = full.lstat()
            if not stat.S_ISREG(info.st_mode):
                raise UnblockError('unsafe_path')
            if name in _LITTER or name.startswith('._'):
                continue
            rel = full.relative_to(folder).as_posix()
            lowered = rel.casefold()
            if lowered in seen_lower:
                raise UnblockError('unsafe_path')
            seen_lower.add(lowered)
            if len(files) >= MAX_KIT_FILES:
                raise UnblockError('too_many_files')
            if info.st_size > pack.MAX_APP:
                raise UnblockError('file_too_large')
            remaining = MAX_KIT_BYTES - total
            if info.st_size > remaining:
                raise UnblockError('bundle_too_large')
            limit = min(pack.MAX_APP, remaining)
            with open(full, 'rb') as stream:
                data = stream.read(limit + 1)
            if len(data) > pack.MAX_APP:
                raise UnblockError('file_too_large')
            if len(data) > remaining:
                raise UnblockError('bundle_too_large')
            total += len(data)
            files[rel] = data
    return files


def _read_zip_files(archive_path: Path) -> dict[str, bytes]:
    if archive_path.is_symlink() or not archive_path.is_file():
        raise UnblockError('invalid_kit')
    size = archive_path.lstat().st_size
    if size <= 0 or size > MAX_KIT_BYTES:
        raise UnblockError('invalid_kit')
    files: dict[str, bytes] = {}
    seen_lower: set[str] = set()
    total = 0
    try:
        with zipfile.ZipFile(archive_path, 'r') as archive:
            infos = archive.infolist()
            if not 1 <= len(infos) <= MAX_KIT_FILES:
                raise UnblockError('invalid_kit')
            for info in infos:
                name = info.filename
                parts = name.split('/') if name else []
                if (not name or name.startswith('/') or '\\' in name or ':' in name
                        or name.endswith('/') or name in files
                        or any(part in ('', '.', '..') for part in parts)
                        or any(ord(ch) < 32 or ord(ch) == 127 for ch in name)):
                    raise UnblockError('unsafe_path')
                lowered = name.casefold()
                if lowered in seen_lower:
                    raise UnblockError('unsafe_path')
                seen_lower.add(lowered)
                mode = info.external_attr >> 16
                if mode and stat.S_ISLNK(mode):
                    raise UnblockError('unsafe_path')
                if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise UnblockError('invalid_kit')
                if info.file_size < 0 or info.file_size > pack.MAX_APP:
                    raise UnblockError('file_too_large')
                buf = bytearray()
                with archive.open(info, 'r') as member:
                    while True:
                        chunk = member.read(_READ_CHUNK)
                        if not chunk:
                            break
                        if len(buf) + len(chunk) > pack.MAX_APP:
                            raise UnblockError('file_too_large')
                        if total + len(buf) + len(chunk) > MAX_KIT_BYTES:
                            raise UnblockError('bundle_too_large')
                        buf.extend(chunk)
                if len(buf) != info.file_size:
                    raise UnblockError('invalid_kit')
                total += len(buf)
                files[name] = bytes(buf)
    except UnblockError:
        raise
    except (zipfile.BadZipFile, zipfile.LargeZipFile, zlib.error, EOFError, RuntimeError, OSError, ValueError):
        raise UnblockError('invalid_kit') from None
    return files


@dataclass(frozen=True)
class Kit:
    """A kit in which every byte was compared. Who made it is another question: see `verdict` of each installer."""

    version: str
    country: str
    format: str
    made: int                           # the oldest of its signed lists
    nodes: tuple = field(repr=False)
    installers: tuple = field(repr=False)
    iphone: bool = False
    summary: dict = field(default_factory=dict, repr=False)


def verify_kit(
    path: Path,
    *,
    password: str | None = None,
    clock=time.time,
    allow_expired: bool = False,
) -> dict:
    """Verify a travel kit folder or ZIP archive completely offline."""
    return _opened(path, password, clock, allow_expired).summary


def open_kit(path: Path, *, password: str | None = None, clock=time.time) -> Kit:
    """The same with what is inside. An old list is no error here, the caller says how old it is."""
    return _opened(path, password, clock, True)


def _opened(path, password, clock, allow_expired) -> Kit:
    target = Path(path)
    if target.is_symlink():
        raise UnblockError('unsafe_path')
    if target.is_dir():
        fmt = 'folder'
        files = _read_folder_files(target)
    elif target.is_file():
        fmt = 'zip'
        files = _read_zip_files(target)
    else:
        raise UnblockError('file_unreadable')

    if MANIFEST not in files or SUMS not in files:
        raise UnblockError('invalid_kit')
    if len(files[MANIFEST]) > _MAX_MANIFEST or len(files[SUMS]) > _MAX_TEXT:
        raise UnblockError('invalid_kit')

    try:
        manifest = json.loads(files[MANIFEST].decode('utf-8'), object_pairs_hook=preflight._unique)
    except (ValueError, RecursionError, preflight.Refusal):
        raise UnblockError('invalid_kit') from None

    expected_keys = {
        'format', 'product', 'version', 'country', 'language', 'created', 'expires',
        'servers_count', 'country_servers_count', 'has_iphone', 'installers', 'verification', 'files',
    }
    if not isinstance(manifest, dict) or set(manifest.keys()) != expected_keys:
        raise UnblockError('invalid_kit')
    if manifest['format'] != FORMAT:
        raise UnblockError('unsupported_version')
    cc = clean_country(manifest['country'])
    lang = manifest['language']
    if lang not in LANGUAGES:
        raise UnblockError('invalid_kit')
    ver = _clean_version(manifest['version'])
    if (type(manifest['expires']) is not int or type(manifest['created']) is not int
            or type(manifest['servers_count']) is not int or manifest['servers_count'] < 1
            or type(manifest['country_servers_count']) is not int
            or not 0 <= manifest['country_servers_count'] <= manifest['servers_count']
            or type(manifest['has_iphone']) is not bool
            or not isinstance(manifest['installers'], list)
            or not all(type(item) is str for item in manifest['installers'])):
        raise UnblockError('invalid_kit')

    # Verify manifest file table matches actual contents strictly.
    rows = manifest['files']
    if not isinstance(rows, list) or len(rows) != len(files) - 1:
        raise UnblockError('file_mismatch')
    manifest_map: dict[str, dict] = {}
    for row in rows:
        if (not isinstance(row, dict) or set(row.keys()) != {'path', 'size', 'sha256'}
                or type(row['path']) is not str or type(row['size']) is not int
                or type(row['sha256']) is not str or not _SHA256_RE.fullmatch(row['sha256'])
                or row['path'] in manifest_map or row['path'] == MANIFEST):
            raise UnblockError('invalid_kit')
        manifest_map[row['path']] = row
    if set(manifest_map.keys()) != set(files.keys()) - {MANIFEST}:
        raise UnblockError('unexpected_file')
    for rel, row in manifest_map.items():
        raw = files[rel]
        if len(raw) != row['size'] or _sha256(raw) != row['sha256']:
            raise UnblockError('file_mismatch', rel)

    # Verify SHA256SUMS.txt matches every payload file (excluding SHA256SUMS.txt and TRIP-KIT.json).
    try:
        sums_text = files[SUMS].decode('utf-8')
    except UnicodeDecodeError:
        raise UnblockError('invalid_kit') from None
    sums_map: dict[str, str] = {}
    for line in sums_text.splitlines():
        match = _SUM_LINE_RE.fullmatch(line)
        if not match or match[2] in sums_map:
            raise UnblockError('invalid_kit')
        sums_map[match[2]] = match[1]
    payload_keys = set(files.keys()) - {MANIFEST, SUMS}
    if set(sums_map.keys()) != payload_keys:
        raise UnblockError('file_mismatch', SUMS)
    for rel, digest in sums_map.items():
        if _sha256(files[rel]) != digest:
            raise UnblockError('file_mismatch', rel)

    now = int(clock())
    servers_verified = 0
    installers_verified = 0
    iphone_verified = 0
    has_pwopen = False
    verified_stamps: list[int] = []
    actual_installers: list[str] = []
    servers: list = []
    installers: list = []
    allowed_assets = {_asset_name(pid, ver) for pid in PLATFORMS}
    expected_pwopen = f'trip-{cc.lower()}{handoff.SUFFIX}'
    note = files.get(spare_note.NAME)
    if note is not None:
        _check_note(note)
    known = handoff._Known(() if note is None else (note,), listed=handoff._listed)

    for rel in sorted(payload_keys):
        raw = files[rel]
        if rel.startswith('servers/'):
            name = rel.removeprefix('servers/')
            if name == expected_pwopen:
                # Without password, verify ZIP structure and manifest layout only.
                if password is not None:
                    servers[:0] = handoff.open_bundle(raw, password, clock=lambda: now).nodes
                else:
                    try:
                        archive, found = handoff._directory(handoff._load(raw))
                        with archive:
                            handoff._read_manifest(archive, found)
                    except handoff._BROKEN:
                        raise UnblockError('bundle_damaged') from None
                has_pwopen = True
            else:
                if name == pack._FRESH:
                    list_id = pack._FRESH
                elif re.fullmatch(r'[A-Z]{2}\.txt', name):
                    list_id = f'servers/{name}'
                else:
                    raise UnblockError('unexpected_file', rel)
                stamp, listed = _verify_signed_list(list_id, raw, now=now, allow_expired=allow_expired)
                servers.extend(listed)
                verified_stamps.append(stamp)
                servers_verified += 1
        elif rel.startswith('installers/'):
            name = rel.removeprefix('installers/')
            if name not in allowed_assets:
                raise UnblockError('unexpected_file', rel)
            _check_installer_bytes(name, raw)
            # Check against trusted embedded checksums; never allow altered files.
            verdict = known.verdict(name, _sha256(raw))
            if verdict.code == 'altered':
                raise UnblockError('file_altered', name)
            actual_installers.append(name)
            installers.append(handoff.Item(name, len(raw), _sha256(raw), verdict, content=raw))
            installers_verified += 1
        elif rel.startswith('iphone/'):
            try:
                if rel.endswith('.json'):
                    cfg = json.loads(raw.decode('utf-8'))
                    iphone_profiles._assert_singbox_invariants(cfg)
                elif rel.endswith('.yaml'):
                    text = raw.decode('utf-8')
                    if text.startswith('#profile-update-interval:'):
                        _, _, text = text.partition('\n')
                    cfg = json.loads(text, object_pairs_hook=preflight._unique)
                    iphone_profiles._assert_clash_invariants(cfg)
                else:
                    raise UnblockError('unexpected_file', rel)
            except UnblockError:
                raise
            except Exception:
                raise UnblockError('invalid_core_config', rel) from None
            iphone_verified += 1
        elif rel in (f'README-{lang}.txt', f'README-{lang}.html', spare_note.NAME):
            continue
        else:
            raise UnblockError('unexpected_file', rel)

    if servers_verified < 1 or not has_pwopen:
        raise UnblockError('invalid_kit')
    if manifest['expires'] != min(verified_stamps) + signed_list.FRESH:
        raise UnblockError('invalid_kit')
    if len(actual_installers) != len(manifest['installers']) or sorted(actual_installers) != sorted(manifest['installers']):
        raise UnblockError('file_mismatch')
    if manifest['has_iphone'] != bool(iphone_verified):
        raise UnblockError('file_mismatch')

    return Kit(ver, cc, fmt, min(verified_stamps), tuple(unique(servers)), tuple(installers), bool(iphone_verified), dict(
        ok=True,
        country=cc,
        language=lang,
        version=ver,
        format=fmt,
        files_checked=len(files),
        servers_verified=servers_verified,
        installers_verified=installers_verified,
        iphone_verified=iphone_verified,
        expires=manifest['expires'],
    ))
