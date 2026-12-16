"""Offline digest-only OCI image cache for a dedicated local CI runner."""
from __future__ import annotations

import argparse
import hashlib
from http.server import BaseHTTPRequestHandler
import io
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

from . import backup_guard, corporate_bundle, vpn_distribution as files
from .local_network import BoundedLocalHTTPServer
from .vpn_exits import VpnError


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
ROUTE = re.compile(r'/v2/([^?#%]{1,220})/(manifests|blobs)/(sha256:[0-9a-f]{64})')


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


def _verified(folder, name, digest):
    _validate(name, digest)
    desc = _json(_small(_ref(folder, name, digest), private=True))
    if desc.get('digest') != digest:
        raise VpnError('wrong_reference')

    def read(key, size, media):
        buf = None if media in LAYERS else io.BytesIO()
        _checked(folder / key[7:], key, size, buf)
        return buf.getvalue() if buf is not None else None

    return _graph(desc, read)


def add(cache, layout, name, digest):
    _validate(name, digest)
    layout = files._local(layout)
    cache = files._local(cache)
    if cache.is_relative_to(layout) or layout.is_relative_to(cache):
        raise VpnError('separate_cache_required')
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
    ref = _ref(folder, name, digest)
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

        nodes = _graph(desc, read)
        added = 0
        # The allow record is published last. A failed transfer cannot make
        # an incomplete graph available under a new repository name.
        with corporate_bundle._directory(folder) as fd:
            for key, (size, _) in nodes.items():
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
        record = json.dumps(desc, sort_keys=True).encode()
        try:
            corporate_bundle.publish_private_file(ref, record, expected_parent=folder.lstat())
        except FileExistsError:
            if _small(ref, private=True) != record:
                raise VpnError('wrong_reference') from None
    total = sum(size for size, _ in nodes.values())
    return dict(ok=True, objects=len(nodes), bytes=total, added_bytes=added, reused_bytes=total-added)


def routes(cache, allow):
    folder = _cache(cache)
    if not 1 <= len(allow) <= 64:
        raise VpnError('allow_list_required')
    paths = {}
    for reference in allow:
        name, _, digest = reference.partition('@')
        for key, (size, media) in _verified(folder, name, digest).items():
            kind = 'manifests' if media in DOCUMENTS else 'blobs'
            paths[name, kind, key] = (folder / key[7:], size, media)
    return paths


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
        port = self.server.server_port
        if (self.client_address[0] != HOST
                or self.headers.get_all('Host') not in ([f'{HOST}:{port}'], [f'localhost:{port}'])
                or any(k in self.headers for k in ('Origin', 'Authorization', 'Proxy-Authorization',
                                                   'Cookie', 'Transfer-Encoding'))
                or self.headers.get_all('Content-Length') not in (None, ['0'])
                or self.requestline.split()[1] != self.path):
            return self._reply(403)
        if self.path == '/v2/':
            return self._reply(200)
        match = ROUTE.fullmatch(self.path)
        if not match or match.groups() not in self.server.routes:
            return self._reply(404, 'BLOB_UNKNOWN' if '/blobs/' in self.path else 'MANIFEST_UNKNOWN')
        _, kind, digest = match.groups()
        path, size, media = self.server.routes[match.groups()]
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


def server(cache, allow, port=0):
    if type(port) is not int or port != 0 and not 1024 <= port <= 65535:
        raise VpnError('invalid_port')
    selected = routes(cache, allow)
    service = BoundedLocalHTTPServer((HOST, port), _Reader)
    service.routes = selected
    return service


def _parser() -> argparse.ArgumentParser:
    parser = files._Parser(prog='proxy-workbench oci-cache', description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest='command', required=True)
    for action in ('add', 'verify', 'serve'):
        sub = actions.add_parser(action, allow_abbrev=False)
        sub.add_argument('--cache', type=Path, required=True)
        if action == 'add':
            sub.add_argument('--layout', type=Path, required=True)
            sub.add_argument('--name', required=True)
            sub.add_argument('--digest', required=True)
        else:
            sub.add_argument('--allow', action='append', required=True, metavar='NAME@sha256:HEX')
        if action == 'serve':
            sub.add_argument('--port', type=int, default=0)
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        if args.command == 'add':
            result = add(args.cache, args.layout, args.name, args.digest)
        elif args.command == 'verify':
            selected = routes(args.cache, args.allow)
            unique = {path: size for path, size, _ in selected.values()}
            result = dict(ok=True, objects=len(unique), bytes=sum(unique.values()))
        else:
            with server(args.cache, args.allow, args.port) as service:
                print(json.dumps(dict(ok=True, url=f'http://{HOST}:{service.server_port}/v2/')), flush=True)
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
