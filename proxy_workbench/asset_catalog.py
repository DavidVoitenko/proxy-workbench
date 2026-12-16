"""Sign, verify or fetch a versioned set of Workbench data files without activating it."""
from __future__ import annotations

from http.client import HTTPException, IncompleteRead
import json
import os
from pathlib import Path
import re
import sys
import time

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from . import delivery_signature, domain_blocklist, offline_delivery, offline_kit as kit
from . import pipx_mirror, profile_gallery, vpn_distribution as dist
from .pipx_update import _json, _require, _sha
from .vpn_exits import VpnError


_DOMAIN = b'proxy-workbench/asset-catalog/v1\0'
_CATALOG = 'catalog.json'
_SIGNATURE = 'catalog.sig'
_MAX_CATALOG = 65536
_LIMITS = {'geodata': 1024 * 1024, 'filter': domain_blocklist.MAX_DOCUMENT_BYTES,
           'profile': profile_gallery.MAX_FILE_BYTES}


def _version(value):
    if not re.fullmatch('[1-9][0-9]{0,14}', value):
        raise ValueError
    return int(value)


def _regions(doc):
    # Same locale and zone syntax as exit_regions._load, rejecting partial tables.
    return (type(doc) is dict and doc.keys() == {'tzdb', 'cldr', 'regions'}
            and type(doc['tzdb']) is str and re.fullmatch('[0-9]{4}[a-z]+', doc['tzdb'])
            and type(doc['cldr']) is str and re.fullmatch(r'[0-9]+(?:\.[0-9]+)*', doc['cldr'])
            and type(doc['regions']) is dict and doc['regions']
            and all(re.fullmatch('[A-Z]{2}', code) and type(row) is list and len(row) >= 2
                    and all(type(value) is str for value in row)
                    and re.fullmatch('[a-z]{2,3}-' + code, row[0])
                    and all(re.fullmatch('[A-Za-z]+(?:/[A-Za-z0-9_+-]+)+', zone) for zone in row[1:])
                    for code, row in doc['regions'].items()))


def _validate(kind, raw):
    try:
        doc = profile_gallery._parse_entry_bytes(raw, kind)
        if kind == 'profile':
            profile_gallery.validate_entry(doc)
        elif kind == 'filter':
            if not len(domain_blocklist.Blocklist.from_document(doc)):
                raise ValueError
        elif kind != 'geodata' or not _regions(doc):
            raise ValueError
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise VpnError('invalid_asset') from None


def _catalog(root, public, version, *, current=True):
    raw = offline_delivery._read_bounded(root / _CATALOG, _MAX_CATALOG, 'invalid_catalog')
    signature = offline_delivery._read_bounded(root / _SIGNATURE, 64, 'invalid_catalog_signature')
    try:
        Ed25519PublicKey.from_public_bytes(public).verify(signature, _DOMAIN + raw)
    except (InvalidSignature, ValueError):
        raise VpnError('invalid_catalog_signature') from None
    try:
        doc = json.loads(raw.decode('ascii'), object_pairs_hook=dist._unique)
        if _json(doc) != raw:
            raise ValueError
    except (ValueError, RecursionError):
        raise VpnError('invalid_catalog') from None
    _require(type(doc) is dict and doc.keys() == {'format', 'publisher', 'version', 'issued_at',
                                                 'expires_at', 'assets'}
             and doc['format'] == 'proxy-workbench-assets-v1' and doc['publisher'] == _sha(public)
             and type(doc['version']) is int, 'invalid_catalog')
    _require(doc['version'] == version, 'version_mismatch')
    if current:
        pipx_mirror.require_current(doc)
    assets = doc['assets']
    _require(type(assets) is dict and assets and assets.keys() <= _LIMITS.keys(), 'invalid_catalog')
    for kind, pin in assets.items():
        _require(type(pin) is dict and pin.keys() == {'size', 'sha256'}
                 and type(pin['size']) is int and 0 < pin['size'] <= _LIMITS[kind]
                 and type(pin['sha256']) is str and re.fullmatch('[a-f0-9]{64}', pin['sha256']),
                 'invalid_catalog')
    return doc


def _verify(root, public, args):
    doc = _catalog(root, public, args.version)
    names = {_CATALOG, _SIGNATURE, *(kind + '.json' for kind in doc['assets'])}
    pipx_mirror._names(root, names)
    before = kit._inventory(root, names)
    for kind, pin in doc['assets'].items():
        raw = offline_delivery._read_bounded(root / (kind + '.json'), pin['size'], 'asset_mismatch')
        _require(len(raw) == pin['size'] and _sha(raw) == pin['sha256'], 'asset_mismatch')
        _validate(kind, raw)
    _require(before == kit._inventory(root, names) and not before[1]
             and public == pipx_mirror._key(root, args.public_key_file)
             and doc == _catalog(root, public, args.version), 'changed_file')
    return dict(ok=True, code='catalog_' + {'create': 'created', 'fetch': 'fetched', 'verify': 'verified'}[args.command],
                catalog_sha256=_sha(_json(doc)), **doc)


def _create(args):
    target = dist._local(args.output)
    _require(not os.path.lexists(target), 'destination_exists')
    _require(1 <= args.valid_days <= 90 and len(args.asset) <= len(_LIMITS), 'invalid_catalog_options')
    public = pipx_mirror._key(target, args.public_key_file)
    assets = {}
    with kit._staged_folder(target, kit._folder(target.parent), 'destination_exists') as (root, stage):
        for kind, path in args.asset:
            _require(kind in _LIMITS and kind not in assets, 'invalid_asset_kind')
            raw = offline_delivery._read_bounded(Path(path), _LIMITS[kind], 'asset_too_large')
            _validate(kind, raw)
            assets[kind] = dict(size=len(raw), sha256=_sha(raw))
            kit._write_new(root / (kind + '.json'), raw, stage)
        now = int(time.time())
        doc = dict(format='proxy-workbench-assets-v1', publisher=_sha(public), version=args.version,
                   issued_at=now, expires_at=now + 86400 * args.valid_days, assets=assets)
        raw = _json(doc)
        signature = delivery_signature.sign_from_stdin(_DOMAIN + raw, public)
        kit._write_new(root / _CATALOG, raw, stage)
        kit._write_new(root / _SIGNATURE, signature, stage)
        return _verify(root, public, args)


def _get(source, version, name, limit, deadline):
    provider, _, bucket = source.partition(':')
    path = f'/{bucket}/proxy-workbench/assets/v{version}/{name}'
    try:
        with dist._response(dist._BUCKET_HOSTS[provider], path, deadline) as response:
            _require(not 300 <= response.status < 400, 'download_refused')
            _require(response.status != 206 and response.getheader('Content-Range') is None, 'asset_mismatch')
            _require(response.status == 200, 'download_failed')
            size = response.getheader('Content-Length')
            _require(response.getheader('Content-Encoding', 'identity').lower() == 'identity'
                     and (size is None or re.fullmatch('[0-9]{1,10}', size) and int(size) <= limit),
                     'asset_mismatch')
            raw = response.read(limit + 1)
            dist._remaining(deadline)
            _require(len(raw) <= limit and (size is None or size == str(len(raw))), 'asset_mismatch')
            return raw
    except VpnError:
        raise
    except IncompleteRead:
        raise VpnError('asset_mismatch') from None
    except (OSError, HTTPException, ValueError):
        raise VpnError('download_failed') from None


class _Mirrors:
    """Only advance on unavailability. Keep already authenticated metadata across attempts."""

    def __init__(self, sources, version):
        self.sources = list(sources)
        self.version = version
        self.deadline = dist.monotonic() + dist._DOWNLOAD_SECONDS
        self.until = self.deadline - dist._DOWNLOAD_SECONDS * (len(sources) - 1) / len(sources)

    def get(self, name, limit):
        while True:
            try:
                return _get(self.sources[0], self.version, name, limit, self.until)
            except VpnError as exc:
                if exc.code not in ('download_failed', 'download_timeout') or len(self.sources) == 1:
                    raise
                self.sources.pop(0)
                remaining = dist._remaining(self.deadline)
                self.until = self.deadline - remaining * (len(self.sources) - 1) / len(self.sources)


def _history(cache, public, version, stage=None):
    # The versioned folders themselves are the record. An expired release
    # still establishes a lower bound. Never reset on malformed local state.
    highest = 0
    for path in cache.iterdir():
        if path.name == '.lock' or path == stage:
            continue
        _require(re.fullmatch('v[1-9][0-9]{0,14}', path.name), 'invalid_cache')
        dist._safe(path.lstat(), directory=True)
        highest = max(highest, int(path.name[1:]))
    if highest:
        _catalog(cache / f'v{highest}', public, highest, current=False)
        _require(version > highest, 'version_not_newer')
    return highest


def _fetch(args):
    sources = dist._sources(args.mirror)
    _require('github' not in sources, 'invalid_mirrors')
    cache = dist._local(args.cache)
    public = pipx_mirror._key(cache, args.public_key_file)
    _require(os.name != 'nt' or sys.version_info >= (3, 13), 'private_storage_unavailable')
    cache.mkdir(mode=0o700, exist_ok=True)
    parent = cache.lstat()
    dist._safe(parent, directory=True)
    with dist._writer(cache):
        highest = _history(cache, public, args.version)
        target = cache / f'v{args.version}'
        with kit._staged_folder(target, parent, 'destination_exists') as (root, stage):
            mirrors = _Mirrors(sources, args.version)
            kit._write_new(root / _CATALOG, mirrors.get(_CATALOG, _MAX_CATALOG), stage)
            kit._write_new(root / _SIGNATURE, mirrors.get(_SIGNATURE, 64), stage)
            doc = _catalog(root, public, args.version)
            for kind, pin in doc['assets'].items():
                name = kind + '.json'
                raw = mirrors.get(name, pin['size'])
                _require(len(raw) == pin['size'] and _sha(raw) == pin['sha256'], 'asset_mismatch')
                kit._write_new(root / name, raw, stage)
            _require(public == pipx_mirror._key(cache, args.public_key_file)
                     and highest == _history(cache, public, args.version, root), 'changed_file')
            return _verify(root, public, args)


def _parser():
    parser = dist._Parser(prog='proxy-workbench asset-catalog', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for action in ('create', 'verify', 'fetch'):
        cmd = commands.add_parser(action, allow_abbrev=False)
        cmd.add_argument('--public-key-file', type=Path, required=True, help='trusted external Ed25519 hex file')
        cmd.add_argument('--version', type=_version, required=True, help='exact positive release number')
        if action == 'create':
            cmd.add_argument('--output', type=Path, required=True, help='new release directory')
            cmd.add_argument('--asset', nargs=2, action='append', required=True, metavar=('KIND', 'FILE'),
                             help='one JSON file per kind: geodata, filter, profile')
            cmd.add_argument('--valid-days', type=int, default=30, help='1 to 90 days (default 30)')
            cmd.add_argument('--key-stdin', action='store_true', required=True,
                             help='read Ed25519 seed as 64 hex digits from redirected stdin')
        elif action == 'verify':
            cmd.add_argument('--directory', type=Path, required=True, help='local release directory')
        else:
            cmd.add_argument('--cache', type=Path, required=True, help='private directory for all releases')
            cmd.add_argument('--mirror', action='append', required=True, help='gcs:BUCKET or s3:BUCKET, in order')
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        with kit._errors('file_unavailable'):
            if args.command == 'create':
                result = _create(args)
            elif args.command == 'fetch':
                result = _fetch(args)
            else:
                root = dist._local(args.directory)
                result = _verify(root, pipx_mirror._key(root, args.public_key_file), args)
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    except UnsupportedAlgorithm:
        result = dict(ok=False, code='signature_check_unavailable')
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
