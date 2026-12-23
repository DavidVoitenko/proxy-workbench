"""Digest-pinned OCI cache. Only explicit pulls or fixed owner bindings may go upstream."""
from __future__ import annotations

import argparse
import asyncio
from contextlib import ExitStack, asynccontextmanager, closing, contextmanager
import getpass
import hashlib
from http.client import HTTPException, HTTPSConnection
from http.server import BaseHTTPRequestHandler
import io
import json
import logging
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import stat
import sys
import tempfile
import threading
import time
from urllib.parse import urlencode
import warnings

from proxy_workbench.base.storage import backup_guard
from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.vpn import distribution as files
from proxy_workbench.base.local_network import BoundedLocalHTTPServer
from proxy_workbench.vpn.exits import VpnError


HOST = '127.0.0.1'
INDEX = 'application/vnd.oci.image.index.v1+json'
MANIFEST = 'application/vnd.oci.image.manifest.v1+json'
CONFIG = 'application/vnd.oci.image.config.v1+json'
LAYERS = tuple('application/vnd.oci.image.layer.v1.tar' + suffix for suffix in ('', '+gzip', '+zstd'))
DOCUMENTS = (INDEX, MANIFEST)
MAX_JSON = 4 << 20
MAX_LAYER = 2 << 30
MAX_TOTAL = 8 << 30
DIGEST = re.compile('sha256:[0-9a-f]{64}')
NAME = re.compile(r'[a-z0-9]+(?:(?:[._/]|__|-+)[a-z0-9]+)*')
TAG = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}')
ROUTE = re.compile(r'/v2/([^?#%]{1,220})/(manifests|blobs)/(sha256:[0-9a-f]{64})')
PUBLIC_ISSUERS = {
    'https://registry-1.docker.io': ('https://auth.docker.io/token', 'registry.docker.io'),
    'https://ghcr.io': ('https://ghcr.io/token', 'ghcr.io'),
}


def _validate(name, digest):
    if (len(name) > 220 or not NAME.fullmatch(name) or not DIGEST.fullmatch(digest)
            or backup_guard.contains_credential(name)):
        raise VpnError('invalid_reference')


def _json(raw):
    def invalid(_):
        raise ValueError
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=files._unique, parse_constant=invalid)
        if not isinstance(doc, dict):
            raise ValueError
        if backup_guard.contains_credential(doc):
            raise VpnError('sensitive_metadata')
        return doc
    except VpnError:
        raise
    except (ValueError, RecursionError):
        raise VpnError('invalid_json') from None


def _small(path, *, private=False):
    with files._read(files._local(path), private=private) as (stream, info):
        if not 0 < info.st_size <= MAX_JSON:
            raise VpnError('invalid_size')
        return stream.read(info.st_size + 1)


def _descriptor(desc, allowed):
    if not isinstance(desc, dict) or set(desc).intersection(('urls', 'data', 'artifactType')):
        raise VpnError('unsupported_descriptor')
    digest, size, media = (desc.get(field) for field in ('digest', 'size', 'mediaType'))
    if (not isinstance(digest, str) or not DIGEST.fullmatch(digest) or media not in allowed
            or type(size) is not int or not 0 <= size <= (MAX_LAYER if media in LAYERS else MAX_JSON)):
        raise VpnError('invalid_descriptor')
    return digest, size, media


def _document(doc, media):
    if (type(doc.get('schemaVersion')) is not int or doc['schemaVersion'] != 2
            or doc.get('mediaType', media) != media or 'subject' in doc or 'artifactType' in doc):
        raise VpnError('unsupported_manifest')
    children = doc.get('manifests' if media == INDEX else 'layers')
    if not isinstance(children, list) or len(children) > 1024 or (media == INDEX and not children):
        raise VpnError('invalid_manifest')
    return children


def _graph(root, read):
    """Walk only pinned edges. Repeated descriptors must agree, including size."""
    nodes = {}
    total = 0

    def visit(desc, allowed, depth):
        nonlocal total
        digest, size, media = _descriptor(desc, allowed)
        if digest in nodes:
            if nodes[digest] != (size, media):
                raise VpnError('conflicting_descriptor')
            return
        total += size
        if depth > 12 or len(nodes) >= 1024 or total > MAX_TOTAL:
            raise VpnError('image_limit')
        nodes[digest] = size, media
        raw = read(digest, size, media)
        if media in LAYERS:
            return
        doc = _json(raw)
        if media == CONFIG:
            return
        children = _document(doc, media)
        if media == MANIFEST:
            visit(doc.get('config'), (CONFIG,), depth + 1)
        for child in children:
            visit(child, DOCUMENTS if media == INDEX else LAYERS, depth + 1)

    visit(root, DOCUMENTS, 0)
    return nodes


def _checked(path, digest, size, output, *, private=True):
    with files._read(files._local(path), private=private) as (stream, info):
        if info.st_size != size:
            raise VpnError('size_mismatch')
        files._verify(stream, size, digest[7:], 'digest_mismatch', output)


def _ref(folder, name, digest):
    return folder / ('ref-' + hashlib.sha256(f'{name}@{digest}'.encode()).hexdigest())


def _cache(folder, create=False):
    folder = files._local(folder)
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
    files._safe(folder.lstat(), directory=True)
    return folder


def _reference(folder, name, digest):
    _validate(name, digest)
    desc = _json(_small(_ref(folder, name, digest), private=True))
    if desc.get('digest') != digest:
        raise VpnError('wrong_reference')
    return desc


def _verified(folder, name, digest, *, verified=None):
    desc = _reference(folder, name, digest)
    return _verified_graph(folder, desc, verified)


def _verified_graph(folder, desc, verified, *, private=True):
    def read(key, size, media):
        # A selection can reuse opaque layers already hashed in this pass.
        # Always walk JSON again to account for every root's descendants.
        if media in LAYERS and verified is not None and verified.get(key) == (size, media):
            return None
        buf = None if media in LAYERS else io.BytesIO()
        _checked(folder / key[7:], key, size, buf, private=private)
        return buf.getvalue() if buf is not None else None

    return _graph(desc, read)


def _layout_paths(cache, layout):
    layout = files._local(layout)
    cache = files._local(cache)
    if cache.is_relative_to(layout) or layout.is_relative_to(cache):
        raise VpnError('separate_cache_required')
    return cache, layout


def add(cache, layout, name, digest):
    _validate(name, digest)
    cache, layout = _layout_paths(cache, layout)
    if _json(_small(layout / 'oci-layout')).get('imageLayoutVersion') != '1.0.0':
        raise VpnError('invalid_layout')
    index = _small(layout / 'index.json')
    children = _document(_json(index), INDEX)
    root_index = hashlib.sha256(index).hexdigest() == digest[7:]
    if root_index:
        desc = dict(digest=digest, size=len(index), mediaType=INDEX)
    else:
        matches = [item for item in children if isinstance(item, dict) and item.get('digest') == digest]
        if not matches:
            raise VpnError('digest_not_listed')
        _, size, media = _descriptor(matches[0], DOCUMENTS)
        if any(_descriptor(item, DOCUMENTS) != (digest, size, media) for item in matches[1:]):
            raise VpnError('conflicting_descriptor')
        desc = dict(digest=digest, size=size, mediaType=media)
    folder = _cache(cache, True)
    with tempfile.TemporaryDirectory(dir=folder, prefix='.import-') as tmp:
        stage = Path(tmp)

        def read(key, size, media):
            path = stage / key[7:]
            existing = folder / key[7:]
            if os.path.lexists(existing):
                # Deduplicate storage and staging. Even a cache hit must not
                # conceal a damaged or missing input from the local layout.
                if not root_index or key != digest:
                    _checked(layout / 'blobs/sha256' / key[7:], key, size, None, private=False)
                buf = None if media in LAYERS else io.BytesIO()
                _checked(existing, key, size, buf)
                return buf.getvalue() if buf is not None else None
            with path.open('xb') as output:
                os.chmod(path, 0o600)
                if root_index and key == digest:
                    output.write(index)
                else:
                    _checked(layout / 'blobs/sha256' / key[7:], key, size, output, private=False)
                output.flush()
                os.fsync(output.fileno())
            return path.read_bytes() if media not in LAYERS else None

        return _publish_graph(folder, stage, name, desc, _graph(desc, read))


def _new_destination(folder, target, exists_code):
    if os.path.lexists(target):
        raise VpnError(exists_code)
    source = folder.lstat()
    # Also catch alternate spellings of the cache on case-insensitive volumes.
    if any(os.path.samestat(parent.lstat(), source) for parent in target.parents):
        raise VpnError('separate_cache_required')
    return target.parent.lstat()


@contextmanager
def _publication(target, before, prefix, exists_code):
    """Build a private sibling, then publish the whole directory without replacement."""
    parent = target.parent
    with corporate_bundle._directory(parent) as fd, tempfile.TemporaryDirectory(
            dir=parent, prefix=prefix) as tmp:
        stage = Path(tmp) / 'content'
        stage.mkdir(mode=0o700)
        created = stage.lstat()
        yield stage
        if (not os.path.samestat(created, files._local(stage).lstat())
                or not os.path.samestat(before, files._local(parent).lstat())
                or fd is not None and not os.path.samestat(before, os.fstat(fd))):
            raise VpnError('changed_file')
        try:
            corporate_bundle._publish(fd, stage if fd is None else stage.relative_to(parent),
                                      target if fd is None else target.name)
        except FileExistsError:
            raise VpnError(exists_code) from None


def _copy_object(folder, path, key, size, *, private=True):
    with path.open('xb') as output:
        os.chmod(path, 0o600)
        _checked(folder / key[7:], key, size, output, private=private)
        output.flush()
        os.fsync(output.fileno())


def _record(desc):
    return json.dumps(desc, sort_keys=True).encode()


def _layout_metadata(roots, approved=None):
    index = dict(schemaVersion=2, mediaType=INDEX, manifests=roots)
    if approved is not None:
        # Detect a mismatched selection without exporting repository names.
        index['annotations'] = {'workbench.allow.v1': hashlib.sha256(_record([approved, roots])).hexdigest()}
    return {'oci-layout': b'{"imageLayoutVersion":"1.0.0"}', 'index.json': _record(index)}


def _check_layout(layout, nodes, metadata, *, private):
    blobs = layout / 'blobs/sha256'
    for folder, expected in ((layout, {'oci-layout', 'index.json', 'blobs'}),
                             (blobs.parent, {'sha256'}), (blobs, {key[7:] for key in nodes})):
        files._safe(files._local(folder).lstat(), directory=True, private=private)
        # Reject the first extra entry without listing an unbounded input directory.
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.name not in expected:
                    raise VpnError('unexpected_layout')
                expected.remove(entry.name)
        if expected:
            raise VpnError('incomplete_layout')
    if any(_small(layout / key, private=private) != raw for key, raw in metadata.items()):
        raise VpnError('changed_file')


def _finish_layout(stage, nodes, metadata):
    for filename, raw in metadata.items():
        corporate_bundle.publish_private_file(stage / filename, raw)
    for key, (size, _) in nodes.items():
        _checked(stage / 'blobs/sha256' / key[7:], key, size, None)
    _check_layout(stage, nodes, metadata, private=True)


def export(cache, layout, name, digest):
    """Copy one admitted root and its verified descendants to a new OCI layout."""
    cache, layout = _layout_paths(cache, layout)
    folder = _cache(cache)
    desc = _reference(folder, name, digest)
    before = _new_destination(folder, layout, 'layout_exists')
    with _publication(layout, before, '.export-', 'layout_exists') as stage:
        blobs = stage / 'blobs' / 'sha256'
        for directory in (blobs.parent, blobs):
            directory.mkdir(mode=0o700)

        def read(key, size, media):
            path = blobs / key[7:]
            _copy_object(folder, path, key, size)
            if media not in LAYERS:
                # Only authenticated JSON can authorize another cache read.
                buf = io.BytesIO()
                _checked(path, key, size, buf)
                return buf.getvalue()

        nodes = _graph(desc, read)
        # Never pass through unpinned reference metadata or sibling descriptors.
        size, media = nodes[digest]
        root = dict(mediaType=media, size=size, digest=digest)
        _finish_layout(stage, nodes, _layout_metadata([root]))
    return dict(ok=True, objects=len(nodes), bytes=sum(size for size, _ in nodes.values()))


def _approved(allow):
    if not 1 <= len(allow) <= 64:
        raise VpnError('allow_list_required')
    if len(set(allow)) != len(allow):
        raise VpnError('duplicate_reference')
    approved = []
    for reference in sorted(allow):
        name, _, digest = reference.partition('@')
        _validate(name, digest)
        approved.append((name, digest))
    return approved


def _selection(folder, approved, *, layout_roots=None):
    """Verify every approved graph before writing anything, sharing layer checks."""
    objects = {}
    records = {}
    shared = set()
    logical = 0
    for name, digest in approved:
        if layout_roots is None:
            nodes = _verified(folder, name, digest, verified=objects)
        else:
            nodes = _verified_graph(folder, layout_roots[digest], objects, private=False)
        for key, descriptor in nodes.items():
            logical += descriptor[0]
            if key in objects:
                if objects[key] != descriptor:
                    raise VpnError('conflicting_descriptor')
                shared.add(key)
            objects[key] = descriptor
        size, media = nodes[digest]
        ref = _ref(folder, name, digest)
        record = _record(dict(digest=digest, size=size, mediaType=media))
        if layout_roots is None and _small(ref, private=True) != record:
            raise VpnError('wrong_reference')
        records[ref.name] = record

    unique = sum(size for size, _ in objects.values())
    counts = dict(roots=len(records), objects=len(objects), logical_bytes=logical, bytes=unique,
                  shared_bytes=sum(objects[key][0] for key in shared), saved_bytes=logical - unique)
    return objects, records, counts


def _stage_cache(folder, stage, objects, records, *, from_layout=False):
    for key, (size, _) in objects.items():
        _copy_object(folder, stage / key[7:], key, size, private=not from_layout)
    for filename, record in records.items():
        corporate_bundle.publish_private_file(stage / filename, record)
    for key, (size, _) in objects.items():
        _checked(stage / key[7:], key, size, None)
    for filename, record in records.items():
        if ((not from_layout and _small(folder / filename, private=True) != record)
                or _small(stage / filename, private=True) != record):
            raise VpnError('changed_file')
    if set(os.listdir(stage)) != set(records) | {key[7:] for key in objects}:
        raise VpnError('changed_file')


def pack(cache, layout, allow):
    """Write one portable OCI layout containing exactly the approved graphs."""
    approved = _approved(allow)
    cache, layout = _layout_paths(cache, layout)
    folder = _cache(cache)
    before = _new_destination(folder, layout, 'layout_exists')
    objects, _, counts = _selection(folder, approved)
    roots = []
    for digest in sorted({digest for _, digest in approved}):
        size, media = objects[digest]
        roots.append(dict(digest=digest, size=size, mediaType=media))
    with _publication(layout, before, '.pack-', 'layout_exists') as stage:
        blobs = stage / 'blobs/sha256'
        for directory in (blobs.parent, blobs):
            directory.mkdir(mode=0o700)
        for key, (size, _) in objects.items():
            _copy_object(folder, blobs / key[7:], key, size)
        _finish_layout(stage, objects, _layout_metadata(roots, approved))
    return dict(counts, ok=True)


def unpack(cache, layout, allow):
    """Check a complete pack against local pins before publishing a fresh cache."""
    approved = _approved(allow)
    cache, layout = _layout_paths(cache, layout)
    before = _new_destination(layout, cache, 'cache_exists')
    index = _small(layout / 'index.json')
    children = _document(_json(index), INDEX)
    digests = sorted({digest for _, digest in approved})
    if len(children) != len(digests):
        raise VpnError('selection_mismatch')
    roots = {}
    for expected, child in zip(digests, children):
        digest, size, media = _descriptor(child, DOCUMENTS)
        if digest != expected:
            raise VpnError('selection_mismatch')
        roots[digest] = dict(digest=digest, size=size, mediaType=media)
    metadata = _layout_metadata(list(roots.values()), approved)
    if index != metadata['index.json'] or _small(layout / 'oci-layout') != metadata['oci-layout']:
        raise VpnError('selection_mismatch')

    blobs = layout / 'blobs/sha256'
    objects, records, counts = _selection(blobs, approved, layout_roots=roots)
    _check_layout(layout, objects, metadata, private=False)
    with _publication(cache, before, '.unpack-', 'cache_exists') as stage:
        _stage_cache(blobs, stage, objects, records, from_layout=True)
        _check_layout(layout, objects, metadata, private=False)
    return dict(counts, ok=True)


def compact(cache, output, allow, max_bytes, confirm=None):
    """Plan a verified subset or materialize exactly the confirmed plan offline."""
    if type(max_bytes) is not int or max_bytes < 1:
        raise VpnError('invalid_limit')
    approved = _approved(allow)
    folder, output = _layout_paths(cache, output)
    folder = _cache(folder)
    before = _new_destination(folder, output, 'cache_exists')
    objects, records, counts = _selection(folder, approved)
    reference_bytes = sum(map(len, records.values()))
    total = counts['bytes'] + reference_bytes
    result = dict(counts, ok=total <= max_bytes, published=False, reference_bytes=reference_bytes,
                  total_bytes=total, max_bytes=max_bytes)
    if total > max_bytes:
        return dict(result, code='byte_limit')

    # Verified root digests pin every descendant. Bind both paths and the budget
    # without including local paths or repository names in the public receipt.
    plan = ['oci-compact-v1', str(folder), str(output), sorted(allow), result]
    result['plan_id'] = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    if confirm is None:
        return result
    if confirm != result['plan_id']:
        raise VpnError('plan_mismatch')

    with _publication(output, before, '.compact-', 'cache_exists') as stage:
        _stage_cache(folder, stage, objects, records)
    return dict(result, published=True)


def _publish_graph(folder, stage, name, desc, nodes, *, deadline=None):
    # Publish the allow record last, after rechecking every final object.
    # Races may reuse an identical object, never replace an existing one.
    ref = _ref(folder, name, desc['digest'])
    added = 0
    with corporate_bundle._directory(folder) as fd:
        for key, (size, _) in nodes.items():
            if deadline is not None and time.monotonic() >= deadline:
                raise VpnError('pull_timeout')
            target = folder / key[7:]
            source = stage / key[7:]
            if source.exists():
                try:
                    corporate_bundle._publish(fd, source if fd is None else source.relative_to(folder),
                                              target if fd is None else target.name)
                    added += size
                except FileExistsError:
                    pass
            _checked(target, key, size, None)
    if deadline is not None and time.monotonic() >= deadline:
        raise VpnError('pull_timeout')
    record = _record(desc)
    try:
        corporate_bundle.publish_private_file(ref, record, expected_parent=folder.lstat())
    except FileExistsError:
        if _small(ref, private=True) != record:
            raise VpnError('wrong_reference') from None
    total = sum(size for size, _ in nodes.values())
    return dict(ok=True, objects=len(nodes), bytes=total, added_bytes=added, reused_bytes=total-added)


async def _private_gateway(proxy):
    """Only this numeric loopback URL is ever contacted without a proxy."""
    import httpx

    headers = {'Accept': 'text/plain', 'Accept-Encoding': 'identity'}
    async with httpx.AsyncClient(trust_env=False, timeout=3, follow_redirects=False) as local:
        async with local.stream('GET', proxy + '/metrics', headers=headers) as response:
            if (response.status_code != 200 or 'content-encoding' in response.headers
                    or response.headers.get('content-type', '').partition(';')[0] != 'text/plain'):
                raise VpnError('private_gateway_required')
            raw = bytearray()
            async for block in response.aiter_raw():
                if len(raw) + len(block) > 65536:
                    raise VpnError('private_gateway_required')
                raw.extend(block)
    prefix = b'proxy_workbench_gateway_pool_addresses{'
    samples = [line for line in bytes(raw).splitlines() if line.startswith(prefix)]
    # A normal rotating gateway or a numbered group must never qualify.
    for state in (b'matching', b'available'):
        expected = prefix + b'group="private",state="' + state + b'"} 1'
        if samples.count(expected) != 1:
            raise VpnError('private_gateway_required')
    if any(not line.startswith(prefix + b'group="private",') for line in samples):
        raise VpnError('private_gateway_required')


def _checked_bearer(token):
    if not isinstance(token, str) or len(token) > 8192 or not re.fullmatch(r'[A-Za-z0-9._~+/-]+=*', token):
        raise VpnError('invalid_bearer')
    return token


def _read_bearer(source, registry, name):
    """One opaque token, scoped to this pull. Never fall back to echoed input."""
    if os.environ.get('SSLKEYLOGFILE'):
        raise VpnError('tls_key_logging_enabled')
    try:
        if source == 'prompt':
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                token = getpass.getpass(f'Read-only Bearer for {registry}/{name}: ')
        elif source == 'stdin':
            if (sys.stdin is None or sys.stdin.isatty() or not hasattr(sys.stdin, 'buffer')
                    or not stat.S_ISFIFO(os.fstat(sys.stdin.fileno()).st_mode)):
                raise VpnError('bearer_pipe_required')
            # Allow CRLF and read one extra byte to detect excess input.
            token = sys.stdin.buffer.read(8192 + 3).decode('ascii')
            if token.endswith('\n'):
                token = token[:-1].removesuffix('\r')
        else:
            raise VpnError('invalid_bearer_input')
    except UnicodeError:
        raise VpnError('invalid_bearer') from None
    except (EOFError, OSError, KeyboardInterrupt, getpass.GetPassWarning):
        raise VpnError('bearer_input_unavailable') from None
    return _checked_bearer(token)


def _issuer_url(headers, registry, name):
    # Compare against a closed set. No part of the target comes from a server header.
    realm, service = PUBLIC_ISSUERS[registry]
    scope = f'repository:{name}:pull'
    expected = {f'realm="{realm}"', f'service="{service}"', f'scope="{scope}"'}
    challenges = headers.get_list('www-authenticate')
    if len(challenges) != 1 or len(challenges[0]) > 1024:
        raise VpnError('invalid_registry_challenge')
    scheme, _, fields = challenges[0].partition(' ')
    params = [field.strip(' \t') for field in fields.split(',')]
    if scheme.lower() != 'bearer' or len(params) != 3 or set(params) != expected:
        raise VpnError('invalid_registry_challenge')
    return realm + '?' + urlencode({'service': service, 'scope': scope})


def _public_token(raw):
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=files._unique)
    except (ValueError, RecursionError):
        raise VpnError('invalid_bearer') from None
    if not isinstance(doc, dict) or doc.keys() - {'token', 'access_token', 'expires_in', 'issued_at'}:
        raise VpnError('invalid_bearer')
    token = _checked_bearer(doc.get('token', doc.get('access_token')))
    expiry = doc.get('expires_in', 60)
    if (doc.get('access_token', token) != token or type(expiry) is not int or expiry <= 0
            or not isinstance(doc.get('issued_at', ''), str)):
        raise VpnError('invalid_bearer')
    return token


class _Pull:
    """Serial transfers for one repository with a shared deadline and body budget."""

    def __init__(self, registry, name, port, max_requests, max_bytes, timeout, *,
                 bearer_input=None, public_bearer=False, docker_storage=False):
        from proxy_workbench.sites import browser_check

        match = re.fullmatch(r'https://([a-z0-9.-]{1,253})', registry)
        try:
            if not match or browser_check.normalize_domain(match[1]) != match[1]:
                raise VpnError('invalid_registry')
        except browser_check.BrowserCheckError:
            raise VpnError('invalid_registry') from None
        if (type(port) is not int or not 1024 <= port <= 65535
                or type(max_requests) is not int or not 1 <= max_requests <= 1024
                or type(max_bytes) is not int or not 1 <= max_bytes <= MAX_TOTAL
                or type(timeout) is not int or not 1 <= timeout <= 900):
            raise VpnError('invalid_pull_limits')
        if type(public_bearer) is not bool or (public_bearer and bearer_input is not None):
            raise VpnError('invalid_bearer_input')
        if public_bearer:
            if registry not in PUBLIC_ISSUERS or '/' not in name:
                raise VpnError('invalid_public_registry')
            if os.environ.get('SSLKEYLOGFILE'):
                raise VpnError('tls_key_logging_enabled')
        if type(docker_storage) is not bool or (docker_storage and (
                not public_bearer or registry != 'https://registry-1.docker.io')):
            raise VpnError('invalid_storage_mode')
        self.docker_storage = docker_storage
        self.public_registry = registry if public_bearer else None
        self.name = name
        self._bearer = None if bearer_input is None else _read_bearer(bearer_input, registry, name)
        self.prefix = registry + '/v2/' + name + '/'
        self.proxy = f'http://{HOST}:{port}'
        self.deadline = time.monotonic() + timeout
        self.max_requests, self.max_bytes = max_requests, max_bytes
        self.requests = self.received = 0

    def remaining(self):
        seconds = self.deadline - time.monotonic()
        if seconds <= 0:
            raise VpnError('pull_timeout')
        return seconds

    @asynccontextmanager
    async def _get(self, target, accept, bearer=None):
        import httpx

        if self.requests >= self.max_requests:
            raise VpnError('request_limit')
        if self.public_registry and os.environ.get('SSLKEYLOGFILE'):
            raise VpnError('tls_key_logging_enabled')
        # Use the transport directly: no cookie jar, auth discovery, redirect
        # preparation, HTTPX request logging or response body buffering.
        await _private_gateway(self.proxy)
        async with httpx.AsyncHTTPTransport(proxy=httpx.Proxy(self.proxy), trust_env=False,
                                            verify=True, retries=0) as transport:
            timeout = httpx.Timeout(min(30, self.remaining()))
            request = httpx.Request('GET', target, headers={
                'Accept': accept, 'Accept-Encoding': 'identity',
            }, extensions={'timeout': timeout.as_dict()})
            if str(request.url) != target:
                raise VpnError('invalid_registry_target')
            if bearer is not None:
                if not target.startswith(self.prefix):
                    raise VpnError('invalid_registry_target')
                request.headers['Authorization'] = 'Bearer ' + bearer
            self.requests += 1
            response = await transport.handle_async_request(request)
            try:
                yield response
            finally:
                await response.aclose()

    async def _auth_body(self, response):
        """Bound both control messages, including chunked token responses."""
        headers = response.headers
        if headers.get('content-encoding', 'identity').lower() != 'identity' or 'content-range' in headers:
            raise VpnError('invalid_registry_response')
        length = None
        if 'transfer-encoding' in headers:
            if headers['transfer-encoding'].lower() != 'chunked' or 'content-length' in headers:
                raise VpnError('invalid_length')
        else:
            value = headers.get('content-length', '')
            if not re.fullmatch('[0-9]{1,12}', value):
                raise VpnError('invalid_length')
            length = int(value)
            if length > min(65536, self.max_bytes - self.received):
                raise VpnError('byte_limit')
        body = bytearray()
        async for block in response.aiter_raw():
            self.remaining()
            if len(block) > min(65536 - len(body), self.max_bytes - self.received):
                raise VpnError('byte_limit')
            self.received += len(block)
            body.extend(block)
        if length is not None and len(body) != length:
            raise VpnError('size_mismatch')
        return body

    async def _object(self, response, path, digest, size, media, is_document):
        # Only a descriptor-pinned blob may leave the registry. Never
        # forward Authorization, cookies or an arbitrary Location.
        if not self.docker_storage or is_document or response.status_code != 307:
            return await self._receive(response, path, digest, size, media, is_document)
        locations = response.headers.get_list('location')
        checksum = digest[7:]
        target = ('https://production.cloudfront.docker.com/registry-v2/docker/registry/v2/blobs/'
                  f'sha256/{checksum[:2]}/{checksum}/data')
        if (len(locations) != 1 or size is None or not DIGEST.fullmatch(digest)
                or locations[0].partition('?')[0] != target):
            raise VpnError('redirect_refused')
        query = locations[0].partition('?')[2]
        if not re.fullmatch(r"[a-zA-Z0-9._~%&=+,-]{1,4096}", query):
            raise VpnError('redirect_refused')
        await self._auth_body(response)
        if size > self.max_bytes - self.received:
            raise VpnError('byte_limit')
        async with self._get(target + '?' + query, 'application/octet-stream') as stored:
            return await self._receive(stored, path, digest, size, media, False)

    async def download(self, path, digest, size=None, media=None):
        import httpx

        if self.requests >= self.max_requests:
            raise VpnError('request_limit')
        minimum = size if size is not None else 1
        if minimum > self.max_bytes - self.received:
            raise VpnError('byte_limit')
        is_document = media is None or media in DOCUMENTS
        target = self.prefix + ('manifests/' if is_document else 'blobs/') + digest
        accept = ', '.join(DOCUMENTS) if is_document else 'application/octet-stream'
        try:
            async with asyncio.timeout(self.remaining()):
                async with self._get(target, accept, self._bearer) as response:
                    if not self.public_registry or response.status_code != 401:
                        return await self._object(response, path, digest, size, media, is_document)
                    issuer = _issuer_url(response.headers, self.public_registry, self.name)
                    await self._auth_body(response)
                # Only request a token if we can afford the exact same object GET.
                if self.requests + 2 > self.max_requests:
                    raise VpnError('request_limit')
                if minimum >= self.max_bytes - self.received:
                    raise VpnError('byte_limit')
                async with self._get(issuer, 'application/json') as response:
                    self._require_success(response.status_code)
                    kind = response.headers.get('content-type', '').partition(';')[0].strip().lower()
                    if kind != 'application/json':
                        raise VpnError('invalid_registry_response')
                    token = _public_token(await self._auth_body(response))
                if minimum > self.max_bytes - self.received:
                    raise VpnError('byte_limit')
                async with self._get(target, accept, token) as response:
                    return await self._object(response, path, digest, size, media, is_document)
        except (TimeoutError, httpx.TimeoutException):
            raise VpnError('pull_timeout') from None
        except (OSError, httpx.HTTPError, httpx.InvalidURL):
            raise VpnError('pull_unavailable') from None

    @staticmethod
    def _require_success(status):
        if status in (429, 503):
            raise VpnError('registry_paused')
        if 300 <= status < 400:
            raise VpnError('redirect_refused')
        if status != 200:
            raise VpnError('registry_refused')

    async def _receive(self, response, path, digest, size, media, is_document):
        self._require_success(response.status_code)
        headers = response.headers
        if (headers.get('content-encoding', 'identity').lower() != 'identity'
                or 'content-range' in headers or 'transfer-encoding' in headers
                or headers.get('docker-content-digest', digest) != digest):
            raise VpnError('invalid_registry_response')
        length = headers.get('content-length', '')
        if not re.fullmatch('[0-9]{1,12}', length):
            raise VpnError('invalid_length')
        length = int(length)
        if size is not None and length != size:
            raise VpnError('size_mismatch')
        if length > self.max_bytes - self.received:
            raise VpnError('byte_limit')
        if is_document:
            kind = headers.get('content-type', '').partition(';')[0].strip().lower()
            if kind not in DOCUMENTS or (media is not None and media != kind) or not 0 < length <= MAX_JSON:
                raise VpnError('unsupported_manifest')
            media = kind
        hasher = hashlib.sha256()
        written = 0
        with path.open('xb') as output:
            os.chmod(path, 0o600)
            async for block in response.aiter_raw():
                self.remaining()
                if len(block) > length - written:
                    raise VpnError('size_mismatch')
                self.received += len(block)
                hasher.update(block)
                if output.write(block) != len(block):
                    raise VpnError('cache_write_failed')
                written += len(block)
            if written != length or hasher.hexdigest() != digest[7:]:
                raise VpnError('digest_mismatch')
            output.flush()
            os.fsync(output.fileno())
        return dict(digest=digest, size=length, mediaType=media)


def pull(cache, registry, name, digest, gateway_port, *, max_requests=32, max_bytes=256 << 20,
         timeout=120, bearer_input=None, public_bearer=False, docker_storage=False):
    """Materialize exactly one operator-approved graph."""
    _validate(name, digest)
    job = _Pull(registry, name, gateway_port, max_requests, max_bytes, timeout,
                bearer_input=bearer_input, public_bearer=public_bearer, docker_storage=docker_storage)
    folder = _cache(cache, True)
    with ExitStack() as stack:
        if bearer_input is not None or public_bearer:
            # Debug traces include response headers, which may echo the token.
            # As in corporate_pac_status, only silence this pull's thread.
            thread = threading.get_ident()

            def other_thread(_record):
                return threading.get_ident() != thread

            for logger_name in ('httpx', 'httpcore.connection', 'httpcore.proxy', 'httpcore.http11'):
                logger = logging.getLogger(logger_name)
                logger.addFilter(other_thread)
                stack.callback(logger.removeFilter, other_thread)
        result, _ = _materialize(folder, name, digest, job)
    return dict(result, registry_requests=job.requests, downloaded_bytes=job.received)


def _materialize(folder, name, digest, job):
    """Both the explicit and on-demand paths publish only complete verified graphs."""
    job.remaining()
    with tempfile.TemporaryDirectory(dir=folder, prefix='.pull-') as tmp, asyncio.Runner() as runner:
        stage = Path(tmp)
        root = folder / digest[7:]
        if os.path.lexists(root):
            raw = _small(root, private=True)
            if hashlib.sha256(raw).hexdigest() != digest[7:]:
                raise VpnError('digest_mismatch')
            doc = _json(raw)
            kind = doc.get('mediaType', INDEX if 'manifests' in doc else MANIFEST)
            desc = dict(digest=digest, size=len(raw), mediaType=kind)
        else:
            desc = runner.run(job.download(stage / digest[7:], digest))

        def read(key, size, media):
            job.remaining()
            cached = folder / key[7:]
            path = stage / key[7:]
            if os.path.lexists(cached):
                buf = None if media in LAYERS else io.BytesIO()
                _checked(cached, key, size, buf)
                return buf.getvalue() if buf is not None else None
            if key != digest:
                runner.run(job.download(path, key, size, media))
            return path.read_bytes() if media not in LAYERS else None

        nodes = _graph(desc, read)
        result = _publish_graph(folder, stage, name, desc, nodes, deadline=job.deadline)
        return result, nodes


def _paths(folder, name, nodes):
    paths = {}
    for key, (size, media) in nodes.items():
        kind = 'manifests' if media in DOCUMENTS else 'blobs'
        paths[name, kind, key] = (folder / key[7:], size, media)
    return paths


def routes(cache, allow):
    folder = _cache(cache)
    if not 1 <= len(allow) <= 64:
        raise VpnError('allow_list_required')
    paths = {}
    for reference in allow:
        name, _, digest = reference.partition('@')
        paths.update(_paths(folder, name, _verified(folder, name, digest)))
    return paths


def _tag_routes(allow, tags):
    """Alias exact local manifest paths to approved roots, never to other tags."""
    aliases = {}
    for rule in tags:
        reference, _, digest = rule.partition('=')
        name, _, tag = reference.partition(':')
        _validate(name, digest)
        path = f'/v2/{name}/manifests/{tag}'
        if (not TAG.fullmatch(tag) or backup_guard.contains_credential(tag)
                or f'{name}@{digest}' not in allow or path in aliases):
            raise VpnError('invalid_tag_binding')
        aliases[path] = (name, 'manifests', digest)
    return aliases


class _PullThrough:
    """A fixed allowlist and one serial writer per listener, shared across all clients."""

    def __init__(self, cache, allow, upstream, gateway_port, max_requests, max_bytes, timeout):
        if not 1 <= len(allow) <= 64 or not 1 <= len(upstream) <= len(allow):
            raise VpnError('allow_list_required')
        approved = {}
        for ref in allow:
            name, _, digest = ref.partition('@')
            _validate(name, digest)
            if ref in approved:
                raise VpnError('duplicate_reference')
            approved[ref] = (name, digest)

        # Only startup options can populate this table. No part of a URL,
        # including its repository name, comes from a request or a descriptor.
        self.bindings = {}
        origins = {}
        for rule in upstream:
            ref, sep, origin = rule.partition('=')
            if not sep or ref not in approved or ref in self.bindings:
                raise VpnError('invalid_upstream_binding')
            name, digest = approved[ref]
            if origins.setdefault(name, origin) != origin:
                raise VpnError('ambiguous_registry')
            # Validate the immutable origin and budget before opening a listener.
            _Pull(origin, name, gateway_port, max_requests, max_bytes, timeout)
            self.bindings[ref] = (origin, name, digest)

        self.folder = _cache(cache, create=True)
        self.gateway_port = gateway_port
        self.max_requests = max_requests
        self.max_bytes = max_bytes
        self.timeout = timeout
        self.requests = self.received = 0
        self.paused = set()
        self.failures = {}
        self._state = threading.Lock()
        self._writer = threading.Lock()
        self._paths = {}
        self._source = {}
        for ref, (name, digest) in approved.items():
            if ref in self.bindings:
                self._source[name, 'manifests', digest] = ref
                if not os.path.lexists(_ref(self.folder, name, digest)):
                    continue
            try:
                nodes = _verified(self.folder, name, digest)
            except FileNotFoundError:
                # Only a missing file is a miss. Never replace corrupt bytes,
                # follow links or grant authority to unknown descendants.
                if ref in self.bindings:
                    continue
                raise
            self._admit(ref, name, nodes)

    def _admit(self, ref, name, nodes):
        graph = _paths(self.folder, name, nodes)
        with self._state:
            if any(key in self._paths and self._paths[key] != value for key, value in graph.items()):
                raise VpnError('conflicting_descriptor')
            self._paths.update(graph)
            if ref in self.bindings:
                for key in graph:
                    self._source.setdefault(key, ref)

    def _find(self, route):
        with self._state:
            hit = self._paths.get(route)
            ref = self._source.get(route)
        if hit is not None and os.path.lexists(hit[0]):
            return hit, None
        return None, ref

    def lookup(self, route):
        hit, ref = self._find(route)
        if hit is not None or ref is None:
            return hit
        # Cache hits do not wait. Serialize all fills, including different
        # roots sharing layers, then recheck the miss after the first writer.
        deadline = time.monotonic() + self.timeout
        if not self._writer.acquire(timeout=self.timeout):
            raise VpnError('pull_timeout')
        try:
            hit, ref = self._find(route)
            if hit is not None or ref is None:
                return hit
            origin, name, digest = self.bindings[ref]
            if origin in self.paused:
                raise VpnError('registry_paused')
            if ref in self.failures:
                raise VpnError(self.failures[ref])
            job = _Pull(origin, name, self.gateway_port, self.max_requests, self.max_bytes, self.timeout)
            job.deadline = deadline
            job.requests, job.received = self.requests, self.received
            try:
                _, nodes = _materialize(self.folder, name, digest, job)
                self._admit(ref, name, nodes)
            except (OSError, ValueError, RuntimeError) as exc:
                # No retry storm when a client probes a failed manifest with
                # both HEAD and GET. Throttling also stops sibling repositories.
                code = exc.code if isinstance(exc, VpnError) else 'pull_unavailable'
                self.failures[ref] = code
                if code == 'registry_paused':
                    self.paused.add(origin)
                raise VpnError(code) from None
            finally:
                # A failed digest or interrupted response also consumes budget.
                self.requests, self.received = job.requests, job.received
            return self._find(route)[0]
        finally:
            self._writer.release()


class _Reader(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *args):
        pass

    def _headers(self, status, size, media, digest=None):
        self.close_connection = True
        self.send_response_only(status)
        self.send_header('Connection', 'close')
        self.send_header('Docker-Distribution-Api-Version', 'registry/2.0')
        self.send_header('Content-Type', media)
        self.send_header('Content-Length', str(size))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Cache-Control', 'no-store')
        if digest:
            self.send_header('Docker-Content-Digest', digest)
        if status == 405:
            self.send_header('Allow', 'GET, HEAD')
        self.end_headers()

    def _reply(self, status, code='DENIED'):
        body = b'{}' if status == 200 else json.dumps({'errors': [{'code': code, 'message': code}]}).encode()
        self._headers(status, len(body), 'application/json')
        if self.command != 'HEAD':
            self.wfile.write(body)

    def send_error(self, code, message=None, explain=None):
        self._reply(405 if code == 501 else 400, 'UNSUPPORTED')

    def do_GET(self):
        host, port = self.server.server_address
        allowed_hosts = [[f'{host}:{port}']]
        if not self.server.mutual_tls:
            if self.client_address[0] != HOST:
                return self._reply(403)
            allowed_hosts.append([f'localhost:{port}'])
        if (self.headers.get_all('Host') not in allowed_hosts
                or any(k in self.headers for k in ('Origin', 'Authorization', 'Proxy-Authorization',
                                                   'Cookie', 'Transfer-Encoding'))
                or self.headers.get_all('Content-Length') not in (None, ['0'])
                or self.requestline.split()[1] != self.path):
            return self._reply(403)
        if self.path == '/v2/':
            return self._reply(200)
        match = ROUTE.fullmatch(self.path)
        route = match.groups() if match else self.server.tag_routes.get(self.path)
        item = None
        if route:
            if self.server.through is None:
                item = self.server.routes.get(route)
            else:
                # Reject browser, routing and registry credential metadata
                # before a miss can spend the operator's shared budget.
                if any(k in self.headers for k in ('Sec-Fetch-Site', 'Referer', 'Forwarded',
                                                   'X-Forwarded-Host', 'X-Original-URL', 'X-Upstream',
                                                   'X-Gateway-Port', 'X-Registry-Auth', 'X-Api-Key')):
                    return self._reply(403)
                try:
                    item = self.server.through.lookup(route)
                except VpnError as exc:
                    if exc.code in ('registry_paused', 'byte_limit', 'request_limit'):
                        return self._reply(429, 'TOOMANYREQUESTS')
                    if exc.code == 'pull_timeout':
                        return self._reply(504, 'UNKNOWN')
                    if exc.code == 'private_gateway_required':
                        return self._reply(503, 'UNAVAILABLE')
                    return self._reply(502, 'UNKNOWN')
        if item is None:
            return self._reply(404, 'BLOB_UNKNOWN' if '/blobs/' in self.path else 'MANIFEST_UNKNOWN')
        _, kind, digest = route
        path, size, media = item
        # Keep a verified response snapshot. A concurrent change to a cache
        # file must never change the bytes sent after the successful headers.
        with tempfile.SpooledTemporaryFile(max_size=1 << 20) as snapshot:
            try:
                _checked(path, digest, size, None if self.command == 'HEAD' else snapshot)
            except (OSError, ValueError):
                return self._reply(500, 'UNKNOWN')
            self._headers(200, size, media if kind == 'manifests' else 'application/octet-stream', digest)
            if self.command != 'HEAD':
                snapshot.seek(0)
                shutil.copyfileobj(snapshot, self.wfile, length=1 << 20)

    do_HEAD = do_GET


def server(cache, allow, port=0, *, tags=None, upstream=None, gateway_port=None,
           max_requests=None, max_bytes=None, timeout=None, private_bind=None,
           tls_cert=None, tls_key=None, client_ca=None, clients=None, confirm_runner_fill=False):
    if type(port) is not int or port != 0 and not 1024 <= port <= 65535:
        raise VpnError('invalid_port')
    fleet_options = (private_bind, tls_cert, tls_key, client_ca, clients)
    fleet = None
    if type(confirm_runner_fill) is not bool:
        raise VpnError('invalid_runner_fill')
    if confirm_runner_fill or any(value is not None for value in fleet_options):
        if any(value is None for value in fleet_options):
            raise VpnError('fleet_tls_required')
        if confirm_runner_fill:
            if tags is not None:
                raise VpnError('fleet_digests_only')
            if upstream is None or gateway_port is None:
                raise VpnError('upstream_binding_required')
        elif any(value is not None for value in (tags, upstream, gateway_port, max_requests, max_bytes, timeout)):
            raise VpnError('fleet_offline_digests_only')
        from .oci_fleet import FleetServer, FleetTLS
        fleet = FleetTLS(private_bind, files._local(cache), tls_cert, tls_key, client_ca, clients)
    aliases = _tag_routes(allow, tags or ())
    if upstream is None:
        if any(value is not None for value in (gateway_port, max_requests, max_bytes, timeout)):
            raise VpnError('upstream_binding_required')
        selected, through = routes(cache, allow), None
    else:
        if port == gateway_port:
            raise VpnError('invalid_port')
        through = _PullThrough(cache, allow, upstream, gateway_port,
                               32 if max_requests is None else max_requests,
                               256 << 20 if max_bytes is None else max_bytes,
                               120 if timeout is None else timeout)
        selected = {}
    if fleet is None:
        service = BoundedLocalHTTPServer((HOST, port), _Reader)
    else:
        service = FleetServer(fleet, port, _Reader)
    service.mutual_tls = fleet is not None
    service.routes = selected
    service.tag_routes = aliases
    service.through = through
    return service


def _runner_manifest(response, digest, max_bytes):
    size = response.getheader('Content-Length', '')
    if not re.fullmatch('[1-9][0-9]{0,11}', size):
        raise VpnError('invalid_length')
    if int(size) > max_bytes:
        raise VpnError('byte_limit')
    media = response.getheader('Content-Type')
    if media not in DOCUMENTS:
        raise VpnError('unsupported_manifest')
    if response.getheader('Docker-Content-Digest') != digest:
        raise VpnError('digest_mismatch')
    raw = response.read(int(size))
    if len(raw) != int(size) or hashlib.sha256(raw).hexdigest() != digest[7:]:
        raise VpnError('digest_mismatch')
    doc = _json(raw)
    children = _document(doc, media)
    if media == MANIFEST:
        _descriptor(doc.get('config'), (CONFIG,))
    for child in children:
        _descriptor(child, DOCUMENTS if media == INDEX else LAYERS)
    return dict(ok=True, digest=digest, bytes=len(raw), media_type=media)


def _runner_request(host, port, tls, deadline, *, name=None, digest=None, max_bytes=None):
    """Request only the API root or one exact digest, never follow response URLs."""
    manifest = digest is not None
    path = f'/v2/{name}/manifests/{digest}' if manifest else '/v2/'
    headers = {'Accept': ', '.join(DOCUMENTS) if manifest else 'application/json',
               'Accept-Encoding': 'identity', 'Connection': 'close'}

    def remaining():
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise VpnError('runner_timeout')
        return seconds

    with closing(HTTPSConnection(host, port, context=tls)) as connection:
        # Connect once to the numeric address, with no resolver or proxy.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as raw:
            raw.settimeout(remaining())
            raw.connect((host, port))
            raw.settimeout(remaining())
            sock = connection.sock = tls.wrap_socket(raw, server_hostname=host)

        def expire():
            # An idle timeout alone would allow an indefinitely slow response.
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        watchdog = threading.Timer(remaining(), expire)
        watchdog.daemon = True
        watchdog.start()
        try:
            connection.request('GET' if manifest else 'HEAD', path, headers=headers)
            with connection.getresponse() as response:
                if 300 <= response.status < 400:
                    raise VpnError('redirect_refused')
                if response.status in (401, 403):
                    raise VpnError('runner_refused')
                if manifest and response.status == 404:
                    raise VpnError('manifest_unavailable')
                if response.status != 200:
                    raise VpnError('cache_http_error')
                if (response.getheader('Docker-Distribution-Api-Version') != 'registry/2.0'
                        or response.getheader('Content-Encoding', 'identity').lower() != 'identity'
                        or response.getheader('Transfer-Encoding') is not None
                        or response.getheader('Content-Range') is not None):
                    raise VpnError('invalid_cache_response')
                if manifest:
                    return _runner_manifest(response, digest, max_bytes)
        finally:
            watchdog.cancel()
            remaining()


def runner_check(host, port, allow, cert, key, ca, server_ca_sha256, *, max_bytes=MAX_JSON, timeout=10):
    from .oci_fleet import runner_tls

    if type(port) is not int or not 1024 <= port <= 65535:
        raise VpnError('invalid_port')
    if (type(max_bytes) is not int or not 1 <= max_bytes <= MAX_JSON
            or type(timeout) is not int or not 1 <= timeout <= 120):
        raise VpnError('invalid_runner_limits')
    (name, digest), = _approved([allow])
    tls = runner_tls(host, cert, key, ca, server_ca_sha256)
    deadline = time.monotonic() + timeout
    stage = 'api'
    try:
        _runner_request(host, port, tls, deadline)
        stage = 'manifest'
        return _runner_request(host, port, tls, deadline, name=name, digest=digest, max_bytes=max_bytes)
    except VpnError as exc:
        code = exc.code
    except TimeoutError:
        code = 'runner_timeout'
    except ssl.SSLCertVerificationError:
        code = 'server_certificate_refused'
    except ssl.SSLError:
        code = 'runner_tls_failed'
    except (OSError, HTTPException):
        code = 'runner_connection_failed'
    return dict(ok=False, stage=stage, code=code)


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error('duplicate_option')
        setattr(namespace, self.dest, values)


def _parser() -> argparse.ArgumentParser:
    parser = files._Parser(prog='proxy-workbench oci-cache', description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest='command', required=True)
    check = actions.add_parser('runner-check', allow_abbrev=False,
                               description='Check one approved private cache manifest over mutual TLS.')
    check.add_argument('--private-host', required=True, action=_Once, metavar='IP',
                       help='exact RFC 1918 IPv4 cache address or 127.0.0.1')
    check.add_argument('--port', required=True, action=_Once, type=int, help='cache port (1024..65535)')
    check.add_argument('--server-ca', required=True, action=_Once, type=Path, help='single cache CA root PEM')
    check.add_argument('--server-ca-sha256', required=True, action=_Once, metavar='HEX',
                       help='independently approved SHA-256 of root DER (64 lowercase hex digits)')
    check.add_argument('--tls-cert', required=True, action=_Once, type=Path, help='PEM runner certificate chain')
    check.add_argument('--tls-key', required=True, action=_Once, type=Path, help='owner-only PEM runner key')
    check.add_argument('--allow', required=True, action=_Once, metavar='NAME@sha256:HEX')
    check.add_argument('--max-bytes', type=int, action=_Once, help='manifest bytes (1..4194304, default 4194304)')
    check.add_argument('--timeout', type=int, action=_Once, help='total network deadline (1..120 seconds, default 10)')
    transfer_help = {
        'pack': 'Copy 1–64 approved references into one new offline OCI layout. Repeat --allow for each.',
        'unpack': 'Verify a pack against the same --allow references and publish a new cache directory.',
    }
    for action in ('add', 'export', 'pack', 'unpack', 'compact', 'pull', 'verify', 'serve'):
        sub = actions.add_parser(action, allow_abbrev=False, description=transfer_help.get(action))
        single = _Once if action in ('export', 'pack', 'unpack', 'compact', 'pull', 'serve') else 'store'
        sub.add_argument('--cache', type=Path, required=True, action=single,
                         help='new local cache directory' if action == 'unpack' else 'local cache directory')
        if action in ('add', 'export', 'pull'):
            sub.add_argument('--name', required=True, action=single)
            sub.add_argument('--digest', required=True, action=single)
        else:
            sub.add_argument('--allow', action='append', required=True, metavar='NAME@sha256:HEX')
        if action in ('add', 'export', 'pack', 'unpack'):
            sub.add_argument('--layout', type=Path, required=True, action=single,
                             help='new output directory' if action in ('export', 'pack') else 'local OCI image layout')
        if action == 'compact':
            sub.add_argument('--output', type=Path, required=True, action=_Once, help='new local cache directory')
            sub.add_argument('--max-bytes', type=int, required=True, action=_Once,
                             help='positive limit on all new cache files including references')
            sub.add_argument('--confirm', action=_Once, metavar='PLAN_ID',
                             help='publish the verified selection, omitted for a read-only preview')
        if action == 'pull':
            sub.add_argument('--allow-registry', required=True, action=_Once, metavar='HTTPS_ORIGIN',
                             help='authorize this single HTTPS registry for the selected image')
            auth = sub.add_mutually_exclusive_group()
            auth.add_argument('--bearer-prompt', action='store_const', dest='bearer_input', const='prompt',
                              help='prompt privately for a short-lived pull-only token for this origin and repository')
            auth.add_argument('--bearer-stdin', action='store_const', dest='bearer_input', const='stdin',
                              help='read one short-lived pull-only token from a dedicated stdin pipe')
            sub.add_argument('--docker-storage', action='store_true',
                             help='allow one Docker Hub storage hop per pinned blob with --public-bearer')
            auth.add_argument('--public-bearer', action='store_true',
                              help='allow anonymous pull-only challenges on registry-1.docker.io or ghcr.io')
            sub.add_argument('--gateway-port', type=int, required=True, action=_Once,
                             help='active private Workbench loopback port')
            sub.add_argument('--max-requests', type=int, action=_Once,
                             help='GET limit including any public token exchanges (1..1024, default 32)')
            sub.add_argument('--max-bytes', type=int, action=_Once, help='total response body budget (default 268435456)')
            sub.add_argument('--timeout', type=int, action=_Once, help='total pull deadline in seconds (1..900, default 120)')
        if action == 'serve':
            sub.add_argument('--port', type=int, action=_Once, help='0 (automatic, default) or 1024..65535')
            fleet = sub.add_argument_group('Private HTTPS (all five TLS and client options required, no tags)')
            fleet.add_argument('--private-bind', action=_Once, metavar='IP',
                               help='one RFC 1918 IPv4 address or 127.0.0.1 for local TLS')
            fleet.add_argument('--tls-cert', action=_Once, type=Path, help='PEM server chain with matching IP SAN')
            fleet.add_argument('--tls-key', action=_Once, type=Path, help='owner-only PEM server key file')
            fleet.add_argument('--client-ca', action=_Once, type=Path, help='dedicated runner CA root PEM')
            fleet.add_argument('--client', dest='clients', action='append', metavar='IP=sha256:HEX',
                               help='exact source IPv4 and SHA-256 of runner leaf DER, repeatable')
            fleet.add_argument('--confirm-runner-fill', action='store_true',
                               help='let authenticated runners spend the shared --upstream budget via --gateway-port')
            sub.add_argument('--tag', action='append', metavar='NAME:TAG=sha256:HEX',
                             help='local manifest alias for an exact --allow root, repeatable')
            sub.add_argument('--upstream', action='append', metavar='NAME@sha256:HEX=HTTPS_ORIGIN',
                             help='opt in to pull-through for this exact --allow root only, repeatable')
            sub.add_argument('--gateway-port', type=int, action=_Once, help='active private Workbench loopback port')
            sub.add_argument('--max-requests', type=int, action=_Once, help='registry GETs across this listener (default 32)')
            sub.add_argument('--max-bytes', type=int, action=_Once, help='shared registry body budget (default 268435456)')
            sub.add_argument('--timeout', type=int, action=_Once, help='seconds per fill including queue time (default 120)')
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        if args.command == 'add':
            result = add(args.cache, args.layout, args.name, args.digest)
        elif args.command == 'export':
            result = export(args.cache, args.layout, args.name, args.digest)
        elif args.command == 'pack':
            result = pack(args.cache, args.layout, args.allow)
        elif args.command == 'unpack':
            result = unpack(args.cache, args.layout, args.allow)
        elif args.command == 'compact':
            result = compact(args.cache, args.output, args.allow, args.max_bytes, args.confirm)
        elif args.command == 'pull':
            result = pull(args.cache, args.allow_registry, args.name, args.digest, args.gateway_port,
                          max_requests=32 if args.max_requests is None else args.max_requests,
                          max_bytes=256 << 20 if args.max_bytes is None else args.max_bytes,
                          timeout=120 if args.timeout is None else args.timeout, bearer_input=args.bearer_input,
                          public_bearer=args.public_bearer, docker_storage=args.docker_storage)
        elif args.command == 'runner-check':
            result = runner_check(args.private_host, args.port, args.allow, args.tls_cert, args.tls_key,
                                  args.server_ca, args.server_ca_sha256,
                                  max_bytes=MAX_JSON if args.max_bytes is None else args.max_bytes,
                                  timeout=10 if args.timeout is None else args.timeout)
        elif args.command == 'verify':
            selected = routes(args.cache, args.allow)
            unique = {path: size for path, size, _ in selected.values()}
            result = dict(ok=True, objects=len(unique), bytes=sum(unique.values()))
        else:
            with server(args.cache, args.allow, 0 if args.port is None else args.port, tags=args.tag,
                        private_bind=args.private_bind, tls_cert=args.tls_cert, tls_key=args.tls_key,
                        client_ca=args.client_ca, clients=args.clients, confirm_runner_fill=args.confirm_runner_fill,
                        upstream=args.upstream, gateway_port=args.gateway_port,
                        max_requests=args.max_requests, max_bytes=args.max_bytes, timeout=args.timeout) as service:
                scheme = 'https' if service.mutual_tls else 'http'
                ready = dict(ok=True, url=f'{scheme}://{service.server_address[0]}:{service.server_port}/v2/')
                if service.mutual_tls:
                    ready.update(mutual_tls=True, clients=len(args.clients))
                if service.tag_routes:
                    ready['bound_tags'] = len(service.tag_routes)
                if service.through is not None:
                    policy = service.through
                    ready.update(pull_through=True, bound_roots=len(policy.bindings),
                                 max_requests=policy.max_requests, max_bytes=policy.max_bytes,
                                 timeout=policy.timeout)
                print(json.dumps(ready), flush=True)
                try:
                    service.serve_forever()
                except KeyboardInterrupt:
                    pass
                return 0
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    except (OSError, ValueError, RuntimeError):
        result = dict(ok=False, code='cache_unavailable')
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
