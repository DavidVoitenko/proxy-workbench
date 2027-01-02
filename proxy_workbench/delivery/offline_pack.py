"""Receive a signed four-platform pack or explicitly fetch a signed list or Desktop update.

The file is one canonical JSON line, its 64-byte Ed25519 signature, fresh.txt
and the installers in name order. No archive paths, compression or executable
bootstrap. Both signatures must be trusted independently of the carrier.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
from contextlib import ExitStack, contextmanager, nullcontext
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import time
from types import SimpleNamespace
from urllib.parse import urljoin, urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
import httpx

from proxy_workbench.base import local_files, paths
from proxy_workbench.base.branding import PROJECT_URL
from proxy_workbench.base.maintenance import DataBusy, exclusive_lock
from proxy_workbench.base.storage import db
from proxy_workbench.unblock.nodes import opens, public_nodes, signed_list
from proxy_workbench.unblock.nodes.model import UnblockError, unique
from proxy_workbench.unblock.servers.portmap import save_private
from proxy_workbench.unblock.sharing import handoff
from proxy_workbench.vpn import distribution as dist
from proxy_workbench.vpn.exits import VpnError
from . import fallback_sources, offline_delivery, offline_kit as kit, release_provenance as origin, spare_note
from . import update_preflight as check, update_preflight_mirrors as updates
from .pipx_update import _DIGEST, _json, _require, _sha


DOMAIN = b'proxy-workbench/offline-pack/v1\0'
MAX_APP = 512 << 20
MAX_PACK = 2 << 30
HOUR = 3600
_PRIMARY = 'github'
_FRESH = 'fresh.txt'


def _now():
    return int(time.time())


def _publisher(path):
    if path is None:
        return bytes.fromhex(check._publisher_key(None))
    raw = offline_delivery._read_bounded(path, 66, 'invalid_public_key')
    _require(re.fullmatch(rb'[A-Fa-f0-9]{64}(?:\r?\n)?', raw), 'invalid_public_key')
    return bytes.fromhex(check._publisher_key(raw.strip().decode('ascii')))


def _keys(path):
    """Who may have signed a file: the key a person names, that of a provisioned build, or the spare update keys.

    The signed text begins with DOMAIN. So a list of servers or a note of the spare places never passes for this file.
    """
    if path is not None or check._BUILTIN_PUBLISHER is not None:
        return (_publisher(path),)
    return tuple(bytes.fromhex(key) for key in spare_note.KEYS if type(key) is str and spare_note._HEX64.fullmatch(key))


def _signature(keys, line, signature):
    _require(len(signature) == 64, 'invalid_pack_signature')
    for public in (keys,) if isinstance(keys, bytes) else keys:
        try:
            Ed25519PublicKey.from_public_bytes(public).verify(signature, DOMAIN + line)
            return
        except InvalidSignature:
            continue
    raise VpnError('invalid_pack_signature')


def _version(version, oldest=None):
    _require(type(version) is str and check.VERSION.fullmatch(version), 'invalid_version')
    _require(check.desktop.compare_versions(version, oldest or check.PRODUCT_VERSION) >= 0, 'version_rollback')


def platforms(version):
    _require(type(version) is str and check.VERSION.fullmatch(version), 'invalid_version')
    return {name: Path(name).suffix for name in origin.asset_names('v' + version)
            if name.endswith(('-setup.exe', '.dmg', '.AppImage', '.apk'))}


def _fresh(raw, *, stale=False):
    """The date and the servers of a signed list. With `stale` one older than three days counts as well, if it is complete."""
    _require(0 < len(raw) <= public_nodes.MAX_BYTES and not getattr(raw, 'cut', False), 'invalid_list')
    first, _, body = raw.partition(b'\n')
    _require(len(first) <= check.MAX_MANIFEST and body.count(b'\n') <= public_nodes.MAX_LISTED, 'invalid_list')
    sure = signed_list.proved(_FRESH, raw, signed_list.KEYS)
    _require(sure and sure == body, 'invalid_list_signature')
    stamp = opens.parse_utc(first.split()[4].decode('ascii'))
    signature = first.rsplit(b' ', 1)[1]
    _require(base64.b64encode(base64.b64decode(signature)) == signature, 'invalid_list_signature')
    now = _now()
    _require(not stale or stamp is None or stamp <= now, 'clock_wrong')
    _require(stamp is not None and stamp <= now and signed_list.whole(raw, sure, int(stamp) if stale else now),
             'expired_or_incomplete_list')
    nodes = unique(public_nodes._usable(sure, allow_plain=False)[0])
    _require(nodes, 'no_usable_servers')
    return int(stamp), nodes


def _inventory(document, *, oldest=None):
    _require(type(document) is dict and document.keys() == {'version', 'expires', 'files'}, 'invalid_pack')
    _version(document['version'], oldest)
    allowed = platforms(document['version'])
    files = document['files']
    _require(type(document['expires']) is int and type(files) is dict and _FRESH in files
             and files.keys() <= allowed.keys() | {_FRESH}
             and {allowed[n] for n in files if n != _FRESH} == {'.exe', '.dmg', '.AppImage', '.apk'},
             'missing_or_unknown_file')
    for name, row in files.items():
        limit = public_nodes.MAX_BYTES if name == _FRESH else MAX_APP
        _require(type(row) is dict and row.keys() == {'size', 'sha256'} and type(row['size']) is int
                 and 0 < row['size'] <= limit and type(row['sha256']) is str and _DIGEST.fullmatch(row['sha256']),
                 'invalid_pack')
    line = _json(document) + b'\n'
    size = len(line) + 64 + sum(row['size'] for row in files.values())
    _require(size <= MAX_PACK and len(line) <= check.MAX_MANIFEST, 'pack_too_large')
    return line, size


def _copy(source, output, row, tell=None):
    digest = hashlib.sha256()
    left = row['size']
    while left:
        if tell is not None:
            tell(source.tell())
        block = source.read(min(left, dist._CHUNK))
        _require(block, 'incomplete_pack')
        if output is not None:
            _require(output.write(block) == len(block), 'storage_error')
        digest.update(block)
        left -= len(block)
    _require(digest.hexdigest() == row['sha256'], 'file_mismatch')


def head(source, public, *, oldest=None):
    """The signed beginning of an open file: the inventory, its bytes with the signature, and how long the file has to be."""
    line = source.readline(check.MAX_MANIFEST + 1)
    _require(len(line) <= check.MAX_MANIFEST, 'invalid_pack')
    _require(line.endswith(b'\n'), 'incomplete_pack')
    signature = source.read(64)
    _signature(public, line, signature)
    document = json.loads(line, object_pairs_hook=check._unique)
    canonical, size = _inventory(document, oldest=oldest)
    _require(line == canonical, 'invalid_pack')
    return document, line + signature, size


def _read_pack(path, public, destination, *, oldest=None, stale=False, only=None, tell=None):
    """Check every byte. `destination` gets the installers, or those of `only`. `stale` is for a look: the caller says it."""
    with dist._read(dist._local(path), private=False) as (source, info):
        _require(64 < info.st_size <= MAX_PACK, 'invalid_pack_size')
        document, _, size = head(source, public, oldest=oldest)
        _require(size == info.st_size, 'incomplete_pack')
        files = document['files']
        raw = source.read(files[_FRESH]['size'])
        _require(len(raw) == files[_FRESH]['size'] and _sha(raw) == files[_FRESH]['sha256'], 'file_mismatch')
        stamp, nodes = _fresh(raw, stale=stale)
        _require(document['expires'] == stamp + signed_list.FRESH, 'invalid_expiry')
        for name in sorted(files.keys() - {_FRESH}):
            if destination is None or only is not None and name not in only:
                _copy(source, None, files[name], tell)
            else:
                folder, stage = destination
                with stage.write(folder / name, sha256=files[name]['sha256']) as stream:
                    _copy(source, stream, files[name], tell)
                    handoff._mark_downloaded(folder / name)
        _require(not source.read(1), 'invalid_pack')
    return dict(document, bytes=size, servers=len(nodes)), nodes


# A single high-water mark covers a new download and a copy carried in by hand.
def _record(path, limit=check.MAX_MANIFEST):
    try:
        raw = offline_delivery._read_bounded(path, limit, 'invalid_record')
    except FileNotFoundError:
        return None
    record = json.loads(raw, object_pairs_hook=check._unique)
    _require(type(record) is dict, 'invalid_record')
    return record


@contextmanager
def _history(data):
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    kit._folder(data)
    if os.name == 'posix':
        info = data.lstat()
        _require(info.st_uid == os.geteuid() and not info.st_mode & 0o022, 'unsafe_permissions')
    root = data / 'offline-pack'
    root.mkdir(mode=0o700, exist_ok=True)
    dist._safe(root.lstat(), directory=True)
    with dist._writer(root):
        path = root / 'history.json'
        empty = dict(version='', sums={}, stamp=0, digest='', source=_PRIMARY, switched=0)
        state = _record(path)
        if state is None:
            state = empty
        else:
            dist._safe(path.lstat())
            _require(state.keys() == empty.keys() and type(state['version']) is str
                     and type(state['sums']) is dict and bool(state['sums']) == bool(state['version'])
                     and (not state['version'] or state['sums'].keys() <= platforms(state['version']).keys() | {origin.CATALOG})
                     and all(type(v) is str and _DIGEST.fullmatch(v) for v in state['sums'].values())
                     and all(type(state[k]) is int and 0 <= state[k] < 10**12 for k in ('stamp', 'switched'))
                     and type(state['digest']) is str and (_DIGEST.fullmatch(state['digest']) if state['stamp']
                                                         else not state['digest'])
                     and type(state['source']) is str and len(state['source']) <= fallback_sources.MAX_MIRROR_LEN
                     and (state['source'] == _PRIMARY or state['switched'] > 0), 'invalid_history')
        yield (path, dist._destination(path)), state


def _advance(state, *, data=None, version=None, sums=None, stamp=None, digest=None):
    next_state = dict(state, sums=dict(state['sums']))
    if version is not None:
        from proxy_workbench.desktop.updates.desktop import STATE_NAME

        updates._require_history(version, data / STATE_NAME)
        previous = next_state['version']
        if previous:
            _require(check.desktop.compare_versions(version, previous) >= 0, 'version_rollback')
        if version != previous:
            next_state.update(version=version, sums={})
        for name, value in sums.items():
            _require(next_state['sums'].get(name, value) == value, 'release_changed')
            next_state['sums'][name] = value
    if stamp is not None:
        _require(stamp > next_state['stamp'] or stamp == next_state['stamp'] and digest == next_state['digest'],
                 'list_rollback')
        _require(stamp <= _now() < stamp + signed_list.FRESH, 'expired_list')
        next_state.update(stamp=stamp, digest=digest)
    return next_state


@contextmanager
def _network(data, consent):
    """The CLI has no live tunnel. A running service or a promise to stay closed takes precedence."""
    from proxy_workbench.unblock.service import promise
    from proxy_workbench.unblock.service.guard import Guard

    _require(consent is True, 'network_consent_required')
    folder = dist._local(data / 'unblock')
    folder.mkdir(mode=0o700, exist_ok=True)
    lock = dist._local(folder / 'service.lock')
    if lock.exists():
        dist._safe(lock.lstat(), private=False)
    with exclusive_lock(lock):
        saved = _record(folder / 'service.json', 1 << 20) or {}
        options = saved.get('options', {})
        _require(type(options) is dict and not saved.get('wanted') and not saved.get('resume')
                 and not _record(folder / 'running.json', 1 << 20), 'connection_active')
        _require(type(saved.get('forged', {})) is dict and all(
            type(options.get(key, default)) is type(default) for key, default in promise.WISHES.items()),
            'invalid_protection_settings')
        wishes = {**promise.WISHES, **options, **Guard.completed(options)}
        _require(promise.may_be_open(wishes, promise.DIRECT, False) and not options.get('use_tor')
                 and not options.get('chain') and not options.get('strict_network')
                 and options.get('only') not in ('double', 'sealed', 'tor'), 'protection_active')
        service = SimpleNamespace(folder=folder, private=saved)
        service.guard = Guard(service)
        yield service


def _check_servers(service, data, nodes, expires):
    from proxy_workbench.unblock.connection import controller
    from proxy_workbench.unblock.service.reserve import Reserve, RESERVE_SIZE

    reserve = Reserve(service)
    before = dist._destination(dist._local(reserve.path))
    if before is not None:
        _require(before[2] <= 8 << 20, 'invalid_reserve')
        document, saved = reserve._read(sure=True)
        _require(type(document.get('nodes')) is list and len(document['nodes']) == len(saved) <= RESERVE_SIZE
                 and type(document.get('checked_at')) is int
                 and type(document.get('worked', [])) is list, 'invalid_reserve')
    offered = [node for node in nodes if not service.guard.bad(node)][:RESERVE_SIZE]
    _require(offered, 'no_usable_servers')
    until = time.monotonic() + 90
    rows = controller.check(data, offered, timeout=5.0, parallel=16, jobs=1,
                            cancelled=lambda: time.monotonic() >= until or _now() >= expires)
    alive = [row.node for row in rows if row.ok]
    _require(alive, 'no_working_node')
    _require(_now() < expires, 'expired_list')
    _require(before == dist._destination(reserve.path), 'changed_file')
    previous = {node.key for node, _ in reserve._read(sure=True)[1]}
    reserve.merge(alive, _now())
    kept = {node.key for node, _ in reserve._read(sure=True)[1]}
    return dict(checked=len(rows), working=len(alive), added=len(kept - previous))


def _stage(path):
    target = local_files.local_path(path)
    _require(not os.path.lexists(target), 'destination_exists')
    return kit._staged_folder(target, kit._folder(target.parent), 'destination_exists')


def receive(path, *, public_key_file=None, data=None, output=None, check_servers=False, consent=False):
    """Verify every byte before publishing any installer or testing a server."""
    _require(not check_servers or consent is True, 'network_consent_required')
    public = _keys(public_key_file)
    data = dist._local(data or paths.default_data())
    with _history(data) as (history, state), (_network(data, consent) if check_servers else nullcontext()) as service:
        with _stage(output) if output is not None else nullcontext() as destination:
            report, nodes = _read_pack(path, public, destination)
            files = report['files']
            next_state = _advance(state, data=data, version=report['version'],
                                  sums={name: row['sha256'] for name, row in files.items() if name != _FRESH},
                                  stamp=report['expires'] - signed_list.FRESH, digest=files[_FRESH]['sha256'])
            _remember(history, next_state)
        if check_servers:
            report.update(_check_servers(service, data, nodes, report['expires']))
    return dict(report, ok=True, unpacked=output is not None)


def _sources(state, backup, *, data=None, extra_mirrors=()):
    """Use a successful alternative for one hour, then try GitHub first again."""
    extras = tuple(dict.fromkeys(
        fallback_sources.validate_custom_mirror(item) for item in (extra_mirrors or ()) if item))
    if not backup and not extras:
        return (_PRIMARY,)
    roots = list(public_nodes.backup_roots())
    if backup and data is not None:
        roots.extend(fallback_sources.list_backup_roots(data))
    roots.extend(extras)
    deduped = tuple(dict.fromkeys(r for r in roots if r))
    if not deduped:
        return (_PRIMARY,)
    _require(len(deduped) <= 5, 'invalid_mirrors')
    if state['switched'] and 0 <= _now() - state['switched'] < HOUR:
        _require(state['source'] in (_PRIMARY, *deduped), 'backup_changed')
        return (state['source'],)
    return (_PRIMARY, *deduped)


def _remember(history, state, source=None, backup=False):
    path, before = history
    _require(dist._destination(path) == before, 'changed_history')
    if backup and state['source'] != source:
        state.update(source=source, switched=_now())
    save_private(path, state)


class _Unavailable(Exception):
    """Only transport failures and unavailable objects allow the next source."""


async def _get(client, url, output, limit, *, release=False):
    from proxy_workbench.desktop.updates.self_release import HOSTS

    try:
        async with asyncio.timeout(600 if limit > public_nodes.MAX_BYTES else public_nodes.FETCH_TIMEOUT):
            for _ in range(public_nodes.MAX_REDIRECTS + 1):
                async with client.stream('GET', url) as response:
                    if response.status_code in (403, 404, 408, 410, 429, 451, 500, 502, 503, 504):
                        raise _Unavailable
                    if release and response.is_redirect and response.headers.get('location'):
                        url = urljoin(url, response.headers['location'])
                        parts = urlsplit(url)
                        _require(parts.scheme == 'https' and parts.netloc in HOSTS, 'unsafe_redirect')
                        continue
                    length = response.headers.get('content-length')
                    _require(response.status_code == 200 and 'content-range' not in response.headers
                             and response.headers.get('content-encoding', 'identity').lower() == 'identity'
                             and (length is None or re.fullmatch('[0-9]{1,10}', length) and int(length) <= limit),
                             'invalid_response')
                    count = 0
                    async for block in response.aiter_raw(64 << 10):
                        count += len(block)
                        _require(count <= limit, 'download_too_large')
                        _require(output.write(block) == len(block), 'storage_error')
                    _require(count and (length is None or count == int(length)), 'incomplete_download')
                    return
            raise VpnError('unsafe_redirect')
    except (httpx.TransportError, TimeoutError) as exc:
        if public_nodes._is_tls(exc):
            raise VpnError('tls_error') from None
        raise _Unavailable from None


async def _list(client, source, output, history, state, backup):
    url = public_nodes.FRESH_URL if source == _PRIMARY else source + public_nodes.BACKUP_PATH + _FRESH
    with io.BytesIO() as buffer:
        await _get(client, url, buffer, public_nodes.MAX_BYTES)
        raw = buffer.getvalue()
    stamp, nodes = _fresh(raw)
    next_state = _advance(state, stamp=stamp, digest=_sha(raw))
    _remember(history, next_state, source, backup)
    local_files.publish_private_file(output, raw)
    return dict(servers=len(nodes), bytes=len(raw), expires=stamp + signed_list.FRESH, sha256=_sha(raw))


async def _update(client, source, output, history, state, backup, data, version, pin, name, public):
    github = source == _PRIMARY
    base = (f'{PROJECT_URL}/releases/download/v{version}/' if github else
            f'{source}/proxy-workbench/desktop/v{version}/')
    with io.BytesIO() as buffer:
        await _get(client, base + origin.CATALOG, buffer, check.MAX_MANIFEST, release=github)
        raw = buffer.getvalue()
    _require(_sha(raw) == pin, 'catalog_mismatch')
    payload = json.loads(raw, object_pairs_hook=check._unique)
    candidates = check._verify_catalog(payload, public.hex(), require_newer=True)
    _require(payload['version'] == version and name in candidates, 'target_not_in_catalog')
    candidate = candidates[name]
    check._check_schema(candidate, db.SCHEMA_VERSION)
    _require(0 < candidate.size <= MAX_APP, 'invalid_app_size')
    sums = {origin.CATALOG: pin, name: candidate.sha256}
    next_state = _advance(state, data=data, version=version, sums=sums)
    with _stage(output) as (folder, stage):
        kit._write_new(folder / origin.CATALOG, raw, stage)
        with stage.write(folder / name, sha256=candidate.sha256) as stream:
            await _get(client, base + name, stream, candidate.size, release=github)
            handoff._mark_downloaded(folder / name)
        check._verify_package(folder / name, candidate)
        stage.check()
        next_state = _advance(state, data=data, version=version, sums=sums)
        _remember(history, next_state, source, backup)
    return dict(version=version, name=name, bytes=candidate.size, sha256=candidate.sha256, applied=False)


async def fetch(output, *, data=None, consent=False, backup=False, version=None, pin=None,
                target=None, public_key_file=None, mirrors=()):
    """Fetch fresh.txt, or a pinned Desktop catalog and its signed installer. Never install."""
    _require(consent is True, 'network_consent_required')
    output = local_files.local_path(output)
    _require(not os.path.lexists(output), 'destination_exists')
    data = dist._local(data or paths.default_data())
    extra_mirrors = tuple(mirrors or ())
    if version is not None:
        _version(version)
        _require(type(pin) is str and _DIGEST.fullmatch(pin) and (target is None or target in check.FETCH_TARGETS),
                 'invalid_update_request')
        # Our staged folder has its own ACL support even before Python 3.13.
        name, public = updates._artifact_name(version, pin, target), _publisher(public_key_file)
        kit._check_private_directory_support(output)
    with _history(data) as (history, state), _network(data, consent):
        if version is not None:
            _advance(state, data=data, version=version, sums={origin.CATALOG: pin})
        sources = _sources(state, backup or bool(extra_mirrors), data=data, extra_mirrors=extra_mirrors)
        for source in sources:
            try:
                # A new client per origin keeps cookies and connections apart. Use the configured proxy.
                async with httpx.AsyncClient(follow_redirects=False, timeout=public_nodes.FETCH_TIMEOUT,
                                             verify=public_nodes._tls(),
                                             headers={'Accept-Encoding': 'identity',
                                                      'User-Agent': public_nodes.USER_AGENT}) as client:
                    if version is None:
                        report = await _list(client, source, output, history, state, backup or bool(extra_mirrors))
                        fallback_sources.record_list_source(data, source, verified='ed25519', list_id=_FRESH)
                    else:
                        report = await _update(client, source, output, history, state, backup or bool(extra_mirrors), data,
                                               version, pin, name, public)
                        fallback_sources.record_update_source(data, source, verified='ed25519+sha256', version=version)
                return dict(report, ok=True, source=source)
            except _Unavailable:
                continue
    raise VpnError('download_failed')


@contextmanager
def new_file(target):
    """A stream for a new file, which gets its name only when everything is in it."""
    with ExitStack() as stack:
        parent = target.parent
        fd = stack.enter_context(local_files._directory(parent))
        stage = kit._Stage(parent, kit._folder(parent), fd, stack)
        tmp = parent / ('.pwb-pack-' + os.urandom(16).hex())
        try:
            with stage.write(tmp) as stream:
                yield stream
            stage.check()
            local_files._publish(fd, tmp if fd is None else tmp.name, target if fd is None else target.name)
        except BaseException:
            stage.cleanup()
            raise


class _Hashed:
    def __init__(self, stream):
        self._stream, self.digest = stream, hashlib.sha256()

    def write(self, block):
        self.digest.update(block)
        return self._stream.write(block)


async def make(output, *, data=None, consent=False):
    """Put the file without internet together: its signed beginning from the project, the installers from the release."""
    _require(consent is True, 'network_consent_required')
    output = local_files.local_path(output)
    _require(not os.path.lexists(output), 'destination_exists')
    data = dist._local(data or paths.default_data())
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    with _network(data, consent):
        async with httpx.AsyncClient(follow_redirects=False, timeout=public_nodes.FETCH_TIMEOUT, verify=public_nodes._tls(),
                                     headers={'Accept-Encoding': 'identity', 'User-Agent': public_nodes.USER_AGENT}) as client:
            start, fresh = io.BytesIO(), io.BytesIO()
            try:
                await _get(client, fallback_sources.GITHUB_RAW_UPDATES + '/one/head', start, check.MAX_MANIFEST + 64)
                await _get(client, fallback_sources.GITHUB_RAW_UPDATES + '/one/' + _FRESH, fresh, public_nodes.MAX_BYTES)
            except _Unavailable:
                raise VpnError('pack_not_published') from None
            document, line, size = head(io.BytesIO(start.getvalue()), _keys(None))
            files, raw = document['files'], fresh.getvalue()
            _require(len(line) == len(start.getvalue()), 'invalid_pack')
            _require(len(raw) == files[_FRESH]['size'] and _sha(raw) == files[_FRESH]['sha256'], 'file_mismatch')
            _, nodes = _fresh(raw)
            _require(shutil.disk_usage(output.parent).free > size + (64 << 20), 'disk_full')
            with new_file(output) as stream:
                _require(stream.write(line + raw) == len(line) + len(raw), 'storage_error')
                for name in sorted(files.keys() - {_FRESH}):
                    part = _Hashed(stream)
                    try:
                        await _get(client, f'{PROJECT_URL}/releases/download/v{document["version"]}/{name}', part, files[name]['size'], release=True)
                    except _Unavailable:
                        raise VpnError('download_failed') from None
                    _require(part.digest.hexdigest() == files[name]['sha256'], 'file_mismatch')
                _require(stream.tell() == size, 'incomplete_pack')
    return dict(document, ok=True, bytes=size, servers=len(nodes))


def result(run):
    try:
        report = run()
    except (VpnError, UnblockError) as exc:
        report = dict(ok=False, code=exc.code)
    except check.Refusal as exc:
        report = dict(ok=False, code=str(exc))
    except DataBusy:
        report = dict(ok=False, code='profile_busy')
    except (OSError, ValueError, TypeError, RecursionError, OverflowError, check.desktop.UpdateError, httpx.HTTPError):
        report = dict(ok=False, code='invalid_or_unavailable_file')
    print(json.dumps(report, sort_keys=True))
    return int(not report['ok'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('verify', 'unpack', 'check-servers', 'make', 'fetch-list', 'fetch-update'):
        sub = commands.add_parser(name, allow_abbrev=False)
        sub.add_argument('--data', type=Path, help='local Workbench profile for protection and rollback checks')
        if name not in ('make', 'fetch-list'):
            sub.add_argument('--public-key-file', type=Path, help='trusted publisher public key obtained separately')
        if name in ('verify', 'unpack', 'check-servers'):
            sub.add_argument('pack', type=Path)
        elif name != 'make':
            sub.add_argument('--allow-backup', action='store_true', help='also try approved backup hosts')
            sub.add_argument('--mirror', action='append', default=[],
                             help='optional backup HTTPS base address (repeatable, implies --allow-backup)')
        if name in ('unpack', 'make', 'fetch-list', 'fetch-update'):
            sub.add_argument('--output', type=Path, required=True, help='new file for make and fetch-list, otherwise a new folder')
        if name in ('check-servers', 'make', 'fetch-list', 'fetch-update'):
            sub.add_argument('--allow-network', action='store_true',
                             help='allow this request outside the Workbench VPN, including public server tests')
        if name == 'fetch-update':
            sub.add_argument('--version', required=True)
            sub.add_argument('--catalog-sha256', required=True, help='independently trusted SHA-256 of updates.json')
            sub.add_argument('--target', choices=check.FETCH_TARGETS)
    args = parser.parse_args(argv)
    if args.command == 'make':
        return result(lambda: asyncio.run(make(args.output, data=args.data, consent=args.allow_network)))
    if args.command.startswith('fetch-'):
        return result(lambda: asyncio.run(fetch(
            args.output, data=args.data, consent=args.allow_network, backup=args.allow_backup,
            version=getattr(args, 'version', None), pin=getattr(args, 'catalog_sha256', None),
            target=getattr(args, 'target', None), public_key_file=getattr(args, 'public_key_file', None),
            mirrors=getattr(args, 'mirror', ()))))
    return result(lambda: receive(
        args.pack, data=args.data, public_key_file=args.public_key_file, output=getattr(args, 'output', None),
        check_servers=args.command == 'check-servers', consent=getattr(args, 'allow_network', False)))


if __name__ == '__main__':
    raise SystemExit(main())
