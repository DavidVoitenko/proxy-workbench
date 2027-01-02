"""Sign, verify or fetch releases. Select filters and bundles, install profiles, GeoIP or a pinned core offline."""
from __future__ import annotations

from contextlib import closing
from dataclasses import replace
from http.client import HTTPException, IncompleteRead
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from . import mirrors as asset_catalog_mirrors, resume as asset_catalog_resume
from proxy_workbench.proxies.results import check_bundle
from .. import delivery_signature, offline_delivery, offline_kit as kit
from proxy_workbench.proxies.sources import domain_blocklist
from proxy_workbench.base import local_files as files
from proxy_workbench.base.storage import db
from proxy_workbench.integrations.gallery import bundle as gallery_bundle
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.checks import service_catalog as servicecatalog
from .. import pipx_mirror
from proxy_workbench.integrations.gallery import profiles as profile_gallery
from proxy_workbench.proxies.sources import bundle as source_bundle
from proxy_workbench.vpn import distribution as dist
from ..pipx_update import _json, _require, _sha
from proxy_workbench.vpn.exits import VpnError


_DOMAIN = b'proxy-workbench/asset-catalog/v1\0'
_CATALOG = 'catalog.json'
_SIGNATURE = 'catalog.sig'
_MAX_CATALOG = 65536
_LIMITS = {'geodata': 1024 * 1024, 'filter': domain_blocklist.MAX_DOCUMENT_BYTES,
           'profile': profile_gallery.MAX_FILE_BYTES, 'profile_bundle': gallery_bundle.MAX_BUNDLE_BYTES,
           'source_bundle': source_bundle.MAX_BYTES,
           'check_bundle': check_bundle.MAX_BUNDLE_BYTES, 'geoip': geoip.MAX_DOWNLOAD_BYTES,
           'mihomo': 64 * 1024}


# Only packaging/build_asset_wheel.py sets this in a private build tree.
_BUILTIN_PUBLISHER = None


def _publisher(public):
    """A supplied key may confirm a distribution pin, never replace it."""
    if _BUILTIN_PUBLISHER is None:
        _require(public is not None, 'public_key_missing')
        return public
    _require(type(_BUILTIN_PUBLISHER) is bytes and len(_BUILTIN_PUBLISHER) == 32, 'invalid_public_key')
    _require(public is None or public == _BUILTIN_PUBLISHER, 'publisher_changed')
    return _BUILTIN_PUBLISHER


def _key(root, path):
    return _publisher(None if path is None else pipx_mirror._key(root, path))


def _publishers(args):
    """Report only the compiled pins. Workspace key files must not satisfy this check."""
    from .. import update_preflight

    pins = {}
    for role, public, expected in (('assets', _BUILTIN_PUBLISHER, args.expect_assets),
                                   ('desktop', update_preflight._BUILTIN_PUBLISHER, args.expect_desktop)):
        _require(public is None or type(public) is bytes and len(public) == 32, 'invalid_public_key')
        pins[role] = None if public is None else _sha(public)
        if expected is not None:
            _require(len(expected) == 1 and re.fullmatch('[a-f0-9]{64}', expected[0]), 'invalid_digest')
            _require(pins[role] is not None, 'publisher_not_embedded')
            _require(pins[role] == expected[0], 'publisher_changed')
    _require(pins['assets'] is None or pins['assets'] != pins['desktop'], 'publisher_reuse')
    return dict(ok=True, publishers=pins)


def _workspace_key(data):
    from .geoip import _stamp

    path = data / 'asset-publisher.pub'
    if not _stamp(path):
        _require(_BUILTIN_PUBLISHER is not None, 'public_key_missing')
        return None
    if _BUILTIN_PUBLISHER is not None:
        _key(data / 'signed-assets', path)
    return path


def _asset_name(kind):
    return geoip.DB_NAME if kind == 'geoip' else kind + '.json'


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
        if kind == 'mihomo':
            from . import core as asset_catalog_core
            return asset_catalog_core.parse(raw)
        if kind == 'geoip':
            return geoip.inspect_country_asset(raw)
        if kind == 'source_bundle':
            return source_bundle.parse_bundle(raw)
        if kind == 'check_bundle':
            return check_bundle.parse_bundle(raw)
        if kind == 'profile_bundle':
            return gallery_bundle._parse_bundle([(Path(_asset_name(kind)), True, raw)], servicecatalog.load_catalog())
        doc = profile_gallery._parse_entry_bytes(raw, kind)
        if kind == 'profile':
            return profile_gallery.validate_entry(doc)
        if kind == 'filter':
            blocklist = domain_blocklist.Blocklist.from_document(doc)
            if not len(blocklist):
                raise ValueError
            return blocklist
        if kind != 'geodata' or not _regions(doc):
            raise ValueError
        return doc
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise VpnError('invalid_asset') from None


def _profile_summary(entry):
    return dict(kind='profile', id=entry.entry_id, entry_class=entry.entry_class,
                maintainer=entry.maintainer, name=entry.name, digest=entry.digest,
                targets=[target.id for target in entry.spec.targets])


def _preview(kind, data, args):
    """Summarize the validated in-memory object without reopening or activating it."""
    if kind == 'mihomo':
        summary = dict(version=data['version'], platforms=sorted(data['targets']))
        if 'compatible' in data:
            summary['compatible'] = sorted(data['compatible'])
        return summary
    if kind == 'geoip':
        return data
    if kind == 'source_bundle':
        specs, duplicates = data
        return dict(unique=len(specs), duplicates=duplicates)
    if kind == 'check_bundle':
        return dict(checks=len(data.checks), hosts=len(data.hosts), rule_types=data.rule_types,
                    config_sha256=data.config_sha256)
    if kind == 'profile_bundle':
        return [_profile_summary(item.entry) for item in data.items]
    if kind == 'profile':
        return dict(entry_class=data.entry_class, digest=data.digest)
    if kind == 'filter':
        result = dict(rules=len(data), exceptions=len(data.exceptions()))
        if args.target is not None:
            try:
                match = data.match(args.target)
            except domain_blocklist.BlocklistError:
                raise VpnError('invalid_target') from None
            result.update(blocked=match['blocked'], reason=match['reason'])
        return result
    result = dict(tzdb=data['tzdb'], cldr=data['cldr'], countries=len(data['regions']))
    if args.country is not None:
        row = data['regions'].get(args.country)
        _require(row is not None, 'country_unavailable')
        result.update(country=args.country, language=row[0], zones=row[1:])
    return result


def _confirm(doc, expected_sha256):
    digest = _sha(_json(doc))
    _require(expected_sha256 is None or expected_sha256 == digest, 'catalog_mismatch')
    return digest


def _catalog(root, public, version, *, current=True):
    raw = offline_delivery._read_bounded(root / _CATALOG, _MAX_CATALOG, 'invalid_catalog')
    signature = offline_delivery._read_bounded(root / _SIGNATURE, 64, 'invalid_catalog_signature')
    return _parse_catalog(raw, signature, public, version, current=current)


def _parse_catalog(raw, signature, public, version, *, current=True):
    public = _publisher(public)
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


def _checked_asset(kind, pin, raw):
    _require(len(raw) == pin['size'] and _sha(raw) == pin['sha256'], 'asset_mismatch')
    return _validate(kind, raw)


def _verify(root, public, args, expected=None, *, guard=None, bundles=None, verified_filter=None):
    doc = _catalog(root, public, args.version)
    _require(expected is None or expected == doc, 'changed_file')
    digest = _confirm(doc, args.confirm_sha256)
    preview = {}
    if args.preview:
        _require(args.target is None or 'filter' in doc['assets'], 'filter_unavailable')
        _require(args.country is None or 'geodata' in doc['assets'], 'geodata_unavailable')
    names = {_CATALOG, _SIGNATURE, *(_asset_name(kind) for kind in doc['assets'])}
    pipx_mirror._names(root, names)
    before = kit._inventory(root, names)
    profile = profile_bundle = country = core = None
    for kind, pin in doc['assets'].items():
        raw = offline_delivery._read_bounded(root / _asset_name(kind), pin['size'], 'asset_mismatch')
        data = _checked_asset(kind, pin, raw)
        if verified_filter is not None and kind == 'filter':
            verified_filter['filter'] = data
        if bundles is not None and kind in ('source_bundle', 'check_bundle'):
            bundles[kind] = raw
        if kind == 'profile':
            profile = raw
        if kind == 'profile_bundle':
            profile_bundle = data
        if kind == 'geoip':
            country = raw
        if kind == 'mihomo':
            core = data
        if args.preview:
            preview[kind] = _preview(kind, data, args)

    def unchanged():
        if guard is not None:
            guard()
        _require(before == kit._inventory(root, names) and not before[1]
                 and public == _key(root, args.public_key_file)
                 and doc == _catalog(root, public, args.version), 'changed_file')

    unchanged()
    code = {'create': 'catalog_created', 'fetch': 'catalog_fetched',
            'verify': 'catalog_verified', 'update-set': 'catalog_verified',
            'update-core': 'catalog_verified'}[args.command]
    result = dict(ok=True, code=code, catalog_sha256=digest, **doc)
    if args.preview:
        result['preview'] = preview
    if args.command == 'update-core':
        from . import core as asset_catalog_core
        _require(core is not None, 'mihomo_unavailable')
        result.update(asset_catalog_core.prepare(args, core, unchanged))
    if args.command == 'update-set':
        from . import bundles as asset_catalog_bundles
        _require(country is not None, 'geoip_unavailable')
        signature = offline_delivery._read_bounded(root / _SIGNATURE, 64, 'invalid_catalog_signature')
        unchanged()
        result.update(asset_catalog_bundles.update_set(args, public, doc, signature, country, unchanged))
    if args.command == 'verify' and getattr(args, 'filter', None) is not None:
        from . import filter as asset_catalog_filter
        result.update(asset_catalog_filter.select(args, public, doc, unchanged))
    if args.command == 'verify' and getattr(args, 'bundles', None) is not None:
        from . import bundles as asset_catalog_bundles
        result.update(asset_catalog_bundles.select(args, public, doc, unchanged))
    if args.command == 'verify' and args.data is not None:
        from . import geoip as asset_catalog_geoip
        _require(country is not None, 'geoip_unavailable')
        signature = offline_delivery._read_bounded(root / _SIGNATURE, 64, 'invalid_catalog_signature')
        unchanged()
        result.update(asset_catalog_geoip.install(args, public, doc, signature, country, unchanged))
    if args.command == 'verify' and args.db is not None:
        selected = getattr(args, 'profile_id', None)
        source = _select_profiles(profile_bundle, selected) if selected else None
        if source is None:
            _require(profile is not None, 'profile_unavailable')
        try:
            result.update(_profile_import(args, profile, digest, unchanged, source=source))
        except profile_gallery.GalleryError as exc:
            raise VpnError(exc.code) from None
        except (db.DbError, sqlite3.Error):
            raise VpnError('profile_database_unavailable') from None
    return result


def _select_profiles(bundle, selected):
    _require(bundle is not None, 'profile_bundle_unavailable')
    _require(type(selected) is list and 0 < len(selected) <= len(bundle.items)
             and all(type(value) is str for value in selected), 'invalid_profile_selection')
    wanted = set(selected)
    items = tuple(item for item in bundle.items if item.entry.entry_id in wanted)
    _require(len(items) == len(selected), 'invalid_profile_selection')
    # Keep the full authenticated hash and bind the chosen entries in publisher order.
    return replace(bundle, items=items)


def _database_identity(path):
    info = dist._local(path).lstat()
    dist._safe(info, private=False)
    if os.name == 'posix':
        _require(info.st_uid == os.geteuid(), 'unsafe_permissions')
    return info.st_dev, info.st_ino, info.st_uid


def _archive_digest(conn, digest, identity, revision, profiles):
    return _sha(_json(dict(kind='proxy-workbench/asset-profiles-archive/v1', catalog_sha256=digest,
                           database=identity, path=gallery_bundle._database_target(conn),
                           local_revision=revision, profiles=profiles)))


def _profile_import(args, raw, digest, unchanged, *, initialize=None, source=None):
    catalog = servicecatalog.load_catalog()
    batch = source is not None
    if not batch:
        # Feed the exact authenticated bytes through the bundle's stricter screening.
        source = gallery_bundle._parse_bundle([(Path('profile.json'), False, raw)], catalog)
    install = args.install_profiles if batch else args.install_profile
    archive = args.archive_profiles if batch else None
    summaries = [_profile_summary(item.entry) for item in source.items]
    gallery_bundle._roundtrip_all(source, catalog=catalog)
    target = dist._local(args.db)
    # Desktop can bootstrap its fixed database on explicit confirmation only.
    # A missing database and an existing empty database are distinct plans.
    fresh = initialize is not None and not os.path.lexists(target)
    _require(not fresh or archive is None, 'archive_plan_mismatch')
    database = target if fresh else gallery_bundle._workbench_db(target)
    if initialize is not None:
        _require(database == target, 'profile_database_unavailable')
    planned_identity = None if fresh else _database_identity(database)
    identity = planned_identity

    def plan(revision, confirmation):
        _require(confirmation is not None, 'profile_conflict')
        # The gallery confirmation covers the actual open path, profile rows and action.
        pin = _sha(_json(dict(kind='proxy-workbench/asset-profile-install/v1',
                              catalog_sha256=digest, gallery_sha256=confirmation, database=planned_identity)))
        _require(install is None or pin == install, 'install_plan_mismatch')
        result = dict(applied=False, install_sha256=pin, local_revision=revision)
        if batch:
            return dict(result, code='profiles_planned', profiles=summaries)
        return dict(result, code='profile_planned', profile=summaries[0])

    def evaluate(conn):
        _require(identity == _database_identity(database), 'changed_file')
        db.assert_current(conn)
        if archive is not None:
            revision = gallery_bundle.store_revision(conn)[0]
            store = gallery_bundle._HeldStore(conn, verify=False)
            records = []
            for item, summary in zip(source.items, summaries):
                record = store.find(item.entry.name)
                _require(record is not None and record.revision == 1 and not record.is_default
                         and record.digest == item.entry.digest and record.spec.as_dict() == item.entry.spec.as_dict(),
                         'archive_plan_mismatch')
                records.append(dict(summary, **record.ref.as_dict()))
            _require(archive == _archive_digest(conn, digest, identity, revision, records), 'archive_plan_mismatch')
            return dict(local_revision=revision, profiles=records)
        revision, _, _, _, confirmation = gallery_bundle._evaluate_plan(
            conn, source, storage_mode='db', on_conflict='fail')
        return plan(revision, confirmation)

    # Do not open a writable connection for a stale confirmation or foreign database.
    if fresh:
        empty = gallery_bundle.EMPTY_STORE_REVISION
        result = plan(empty, gallery_bundle._plan_digest(source, str(database.resolve()), empty,
                                                         'db', 'fail', ['create'] * len(source.items)))
    else:
        with closing(db.connect(database, read_only=True)) as reader:
            reader.execute('BEGIN')
            result = evaluate(reader)
        _require(identity == _database_identity(database), 'changed_file')
    unchanged()
    if install is None and archive is None:
        return result

    # Repeat the decision under the writer lock and recheck the release before commit.
    if fresh:
        _require(not os.path.lexists(dist._local(database)), 'changed_file')
    with (initialize() if fresh else closing(db.connect(database))) as conn, conn:
        if fresh:
            identity = _database_identity(database)
        conn.execute(f'PRAGMA busy_timeout={gallery_bundle.INSTALL_BUSY_TIMEOUT_MS}')
        conn.execute('BEGIN IMMEDIATE')
        result = evaluate(conn)
        store = gallery_bundle._HeldStore(conn, verify=False)
        if archive is not None:
            for record in result['profiles']:
                store.archive(record['profile_id'])
                _require(store.head(record['profile_id']).archived, 'profile_mismatch')
            result.update(code='profiles_archived', applied=True)
        else:
            records = []
            for item, summary in zip(source.items, summaries):
                entry = item.entry
                ref = profile_gallery.install(store, entry, on_conflict='fail', catalog=catalog)
                saved = store.head(ref.profile_id)
                _require(saved.revision == ref.revision == 1 and saved.name == entry.name
                         and saved.digest == entry.digest and not saved.archived and not saved.is_default
                         and saved.spec.as_dict() == entry.spec.as_dict(), 'profile_mismatch')
                records.append(dict(summary, **ref.as_dict()))
            if batch:
                result.update(code='profiles_installed', applied=True, profiles=records)
            else:
                result.update(code='profile_installed', applied=True, **ref.as_dict())
        result['local_revision_after'] = gallery_bundle.store_revision(conn)[0]
        if batch and archive is None:
            result['archive_sha256'] = _archive_digest(conn, digest, identity, result['local_revision_after'], records)
        _require(identity == _database_identity(database), 'changed_file')
        unchanged()
    return result


def _create(args):
    target = dist._local(args.output)
    _require(not os.path.lexists(target), 'destination_exists')
    _require(1 <= args.valid_days <= 90 and len(args.asset) <= len(_LIMITS), 'invalid_catalog_options')
    public = _key(target, args.public_key_file)
    assets = {}
    with kit._staged_folder(target, kit._folder(target.parent), 'destination_exists') as (root, stage):
        for kind, path in args.asset:
            _require(kind in _LIMITS and kind not in assets, 'invalid_asset_kind')
            raw = offline_delivery._read_bounded(Path(path), _LIMITS[kind], 'asset_too_large')
            _validate(kind, raw)
            assets[kind] = dict(size=len(raw), sha256=_sha(raw))
            kit._write_new(root / _asset_name(kind), raw, stage)
        now = int(time.time())
        doc = dict(format='proxy-workbench-assets-v1', publisher=_sha(public), version=args.version,
                   issued_at=now, expires_at=now + 86400 * args.valid_days, assets=assets)
        raw = _json(doc)
        signature = delivery_signature.sign_from_stdin(_DOMAIN + raw, public)
        kit._write_new(root / _CATALOG, raw, stage)
        kit._write_new(root / _SIGNATURE, signature, stage)
        return _verify(root, public, args, expected=doc)


def _read_asset(response, limit, deadline, *, signed_size=False):
    """Read one complete metadata or data object with unambiguous HTTP framing."""
    _require(not 300 <= response.status < 400, 'download_refused')
    _require(response.status != 206 and response.getheader('Content-Range') is None, 'asset_mismatch')
    _require(response.status == 200, 'download_failed')
    size = response.getheader('Content-Length')
    transfer = response.getheader('Transfer-Encoding')
    _require(response.getheader('Content-Encoding', 'identity').lower() == 'identity'
             and (transfer is None or (transfer.lower() == 'chunked' and size is None))
             and (size is None or re.fullmatch('[0-9]{1,10}', size) and int(size) <= limit),
             'asset_mismatch')
    raw = response.read(limit + 1)
    dist._remaining(deadline)
    if signed_size and size == str(limit) and len(raw) < limit:
        # The server promised the signed length but disconnected. Discard
        # the prefix and retry this object from byte zero on the next mirror.
        raise VpnError('download_failed')
    _require(len(raw) <= limit and (size is None or size == str(len(raw))), 'asset_mismatch')
    return raw


def _get(source, version, name, limit, deadline):
    path = f'/proxy-workbench/assets/v{version}/{name}'
    try:
        with asset_catalog_mirrors.response(source, path, deadline) as response:
            return _read_asset(response, limit, deadline, signed_size=name not in (_CATALOG, _SIGNATURE))
    except VpnError:
        raise
    except IncompleteRead:
        # The line was cut in a chunked answer. Without a signed size, as for the catalog, it stays a mismatch.
        raise VpnError('asset_mismatch' if name in (_CATALOG, _SIGNATURE) else 'download_failed') from None
    except (OSError, HTTPException, ValueError):
        raise VpnError('download_failed') from None


class _Mirrors:
    """Only advance on unavailability. Keep already authenticated metadata across attempts."""

    def __init__(self, sources, version, *, before_request=None):
        self.before_request = before_request
        self.sources = list(sources)
        self.tunnel = (self.sources.pop() if self.sources and self.sources[-1].startswith(
            asset_catalog_mirrors.TUN_ROOT) else None)
        self.version = version
        self.deadline = dist.monotonic() + dist._DOWNLOAD_SECONDS

    def get(self, name, limit):
        return self.request(lambda source, until: _get(source, self.version, name, limit, until))

    def request(self, operation):
        # Stay with the last working mirror, but a missing object does not
        # disqualify that source for other files. At most one lap per object.
        # A tunnel is always the last resort for an object, even if it worked last time.
        for remaining in range(len(self.sources) + int(self.tunnel is not None), 0, -1):
            if self.before_request is not None:
                self.before_request()
            until = self.deadline - dist._remaining(self.deadline) * (remaining - 1) / remaining
            try:
                return operation(self.tunnel if self.tunnel and remaining == 1 else self.sources[0], until)
            except VpnError as exc:
                if exc.code not in ('download_failed', 'download_timeout') or remaining == 1:
                    raise
                self.sources.append(self.sources.pop(0))


def _history(cache, public, version, stage=None, *, allow_current=False):
    # The versioned folders themselves are the record. An expired release
    # still establishes a lower bound. Never reset on malformed local state.
    highest = 0
    for path in cache.iterdir():
        if path.name == '.lock' or path == stage:
            continue
        if re.fullmatch(r'\.pwb-(?:kit-[0-9a-f]{32}|resume-[0-9a-f]{64})', path.name):
            # Neither an abandoned stage nor a partial download establishes a version.
            dist._safe(path.lstat(), directory=True)
            continue
        _require(re.fullmatch('v[1-9][0-9]{0,14}', path.name), 'invalid_cache')
        dist._safe(path.lstat(), directory=True)
        highest = max(highest, int(path.name[1:]))
    if highest:
        _catalog(cache / f'v{highest}', public, highest, current=False)
        _require(version > highest or allow_current and version == highest, 'version_not_newer')
    return highest


def _manifest(root, public, args, required, *, download=None):
    if download is not None:
        mirrors, stage = download
        kit._write_new(root / _CATALOG, mirrors.get(_CATALOG, _MAX_CATALOG), stage)
        kit._write_new(root / _SIGNATURE, mirrors.get(_SIGNATURE, 64), stage)
    doc = _catalog(root, public, args.version)
    _confirm(doc, args.confirm_sha256)
    for kind in required:
        _require(kind in doc['assets'], kind + '_unavailable')
    return doc


def _cached_asset(path, kind, pin):
    """Only a content mismatch is a cache miss. Unsafe paths and races stop the operation."""
    try:
        raw = offline_delivery._read_bounded(path, pin['size'], 'asset_mismatch')
        _checked_asset(kind, pin, raw)
        return raw
    except VpnError as exc:
        if exc.code != 'asset_mismatch':
            raise
        return None


def _seed_set(cache, public, doc, versions, reused, save):
    """Copy independent, reauthenticated objects before requesting any missing data."""
    for version, digest in (versions or {}).items():
        if len(reused) == len(doc['assets']):
            break
        old = dist._local(cache / f'v{version}')
        dist._safe(old.lstat(), directory=True)
        previous = _catalog(old, public, version, current=False)
        _confirm(previous, digest)
        for kind, pin in doc['assets'].items():
            if kind in reused or previous['assets'].get(kind) != pin:
                continue
            name = _asset_name(kind)
            path = dist._local(old / name)
            try:
                dist._safe(path.lstat())
            except FileNotFoundError:
                continue
            raw = _cached_asset(path, kind, pin)
            if raw is not None:
                save(name, raw)
                reused.append(kind)


def _saved_assets(root, doc, *, repair):
    """Authenticate a private snapshot without creating files or approving any requests."""
    names = {_CATALOG, _SIGNATURE, *(_asset_name(kind) for kind in doc['assets'])}
    parts = {kind: asset_catalog_resume.part_name(kind) for kind in doc['assets']}
    names.update(parts.values())
    # A single writer can die between fsync of one object and its exclusive rename.
    # Accept at most one private temporary file of the writer's exact shape.
    residue = None
    with os.scandir(root) as entries:
        for entry in entries:
            if entry.name not in names:
                _require(residue is None and re.fullmatch(r'\.pwb-write-[0-9a-f]{32}', entry.name),
                         'unexpected_mirror_file')
                residue = entry.name
                names.add(residue)
    present, unexpected = kit._inventory(root, names)
    _require(not unexpected, 'unexpected_mirror_file')
    for name in present:
        dist._safe((root / name).lstat())

    reused, damaged = [], {}
    for kind, pin in doc['assets'].items():
        name = _asset_name(kind)
        if name in present:
            if _cached_asset(root / name, kind, pin) is not None:
                reused.append(kind)
            else:
                _require(repair, 'asset_mismatch')
                dev, ino, links, size, mtime, ctime = present[name]
                _require(links == 1, 'unsafe_path')
                damaged[name] = (dev, ino, size, mtime, ctime)

    orphan = None
    if residue:
        missing = {kind: pin for kind, pin in doc['assets'].items() if _asset_name(kind) not in present}
        stamp = dist._destination(root / residue)
        _require(stamp and missing and stamp[2] <= max(p['size'] for p in missing.values()),
                 'unexpected_mirror_file')
        target = None
        for kind, pin in missing.items():
            if stamp[2] == pin['size'] and _cached_asset(root / residue, kind, pin) is not None:
                target = _asset_name(kind)
                reused.append(kind)
                break
        orphan = (residue, stamp, target)
    checkpoints = {kind: dist._destination(root / name) for kind, name in parts.items() if name in present}
    _require(kit._inventory(root, names) == (present, False), 'changed_file')
    return reused, damaged, orphan, checkpoints


def _resume(args, mirrors, target, parent, public, highest, required, versions):
    """Under the cache writer lock, isolate byte checkpoints until full verification."""
    _require(args.confirm_sha256 is not None, 'catalog_pin_required')
    cache = target.parent
    root = dist._local(cache / ('.pwb-resume-' + args.confirm_sha256))
    if not root.exists():
        with kit._staged_folder(root, parent, 'destination_exists') as (folder, stage):
            _manifest(folder, public, args, required, download=(mirrors, stage))

    original = root.lstat()
    dist._safe(original, directory=True)
    doc = _manifest(root, public, args, required)
    signature = offline_delivery._read_bounded(root / _SIGNATURE, 64, 'invalid_catalog_signature')
    release = [args.confirm_sha256, _sha(signature)]

    def guard():
        _require(os.path.samestat(parent, dist._local(cache).lstat())
                 and os.path.samestat(original, dist._local(root).lstat())
                 and highest == _history(cache, public, args.version)
                 and public == _key(cache, args.public_key_file)
                 and _manifest(root, public, args, required) == doc
                 and offline_delivery._read_bounded(root / _SIGNATURE, 64, 'invalid_catalog_signature') == signature,
                 'changed_file')

    reused, damaged, orphan, checkpoints = _saved_assets(root, doc, repair=versions is not None)
    if orphan:
        residue, stamp, target_name = orphan
        with files._directory(root) as fd:
            guard()
            _require(fd is None or os.path.samestat(original, os.fstat(fd)), 'changed_file')
            _require(dist._destination(root / residue) == stamp, 'changed_file')
            temp = residue if fd is not None else root / residue
            if target_name:
                files._publish(fd, temp, target_name if fd is not None else root / target_name)
            else:
                # Only the unpublished writer scratch file can be discarded.
                os.unlink(temp, dir_fd=fd)

    def save(name, raw):
        if name not in damaged:
            files.publish_private_file(root / name, raw, expected_parent=original)
            return
        # Only replace the exact damaged file in this unpublished, private stage.
        from .geoip import _replace
        with files._directory(root) as fd:
            _require(fd is None or os.path.samestat(original, os.fstat(fd)), 'changed_file')
            _replace((fd, (original.st_dev, original.st_ino)), root / name, raw, damaged[name], guard)

    _seed_set(cache, public, doc, versions, reused, save)
    for kind, pin in doc['assets'].items():
        part = root / asset_catalog_resume.part_name(kind)
        stamp = checkpoints.get(kind)
        if kind in reused:
            if stamp:
                guard()
                asset_catalog_resume.discard(part, original, stamp)
            continue
        name = _asset_name(kind)
        raw = asset_catalog_resume.download(mirrors, part, original, stamp, name, pin, release, guard)
        _checked_asset(kind, pin, raw)
        save(name, raw)

    with files._directory(cache) as fd:
        if fd is not None:
            _require(os.path.samestat(parent, os.fstat(fd)), 'changed_file')
        report = _verify(root, public, args, expected=doc, guard=guard)
        try:
            files._publish(fd, root if fd is None else root.name, target if fd is None else target.name)
        except FileExistsError:
            raise VpnError('destination_exists') from None
    return dict(report, reused_assets=sorted(reused))


def _fetch(args, *, required=(), resume=False, mirrors=None, reuse=None):
    sources = asset_catalog_mirrors.sources(args.mirror, assets=True)
    cache = dist._local(args.cache)
    public = _key(cache, args.public_key_file)
    _require(os.name != 'nt' or sys.version_info >= (3, 13), 'private_storage_unavailable')
    cache.mkdir(mode=0o700, exist_ok=True)
    parent = cache.lstat()
    dist._safe(parent, directory=True)
    with dist._writer(cache):
        highest = _history(cache, public, args.version)
        target = cache / f'v{args.version}'
        if mirrors is None:
            mirrors = _Mirrors(sources, args.version)
        # After a rollback, the active set and the latest cached release can differ.
        versions = dict(reuse) if reuse is not None else None
        if reuse is not None and highest:
            versions.setdefault(highest, None)
        if resume:
            return _resume(args, mirrors, target, parent, public, highest, required, versions)
        with kit._staged_folder(target, parent, 'destination_exists') as (root, stage):
            doc = _manifest(root, public, args, required, download=(mirrors, stage))
            reused = []
            _seed_set(cache, public, doc, versions, reused,
                      lambda name, raw: kit._write_new(root / name, raw, stage))
            for kind, pin in doc['assets'].items():
                if kind in reused:
                    continue
                name = _asset_name(kind)
                raw = mirrors.get(name, pin['size'])
                _require(len(raw) == pin['size'] and _sha(raw) == pin['sha256'], 'asset_mismatch')
                kit._write_new(root / name, raw, stage)
            _require(public == _key(cache, args.public_key_file)
                     and highest == _history(cache, public, args.version, root), 'changed_file')
            report = _verify(root, public, args, expected=doc)
            if reuse is not None:
                report['reused_assets'] = sorted(reused)
            return report


def _parser():
    parser = dist._Parser(prog='proxy-workbench asset-catalog', description=__doc__, allow_abbrev=False)
    parser.set_defaults(preview=False, confirm_sha256=None)
    mirror_help = ('approve up to five mirrors in priority order: gcs:BUCKET, s3:BUCKET, https://HOST/PATH, '
                   'github:OWNER/REPO@COMMIT or jsdelivr:OWNER/REPO@COMMIT (40 lowercase hex digits), '
                   'plus optional tun+https://HOST/PATH last for an already active personal tunnel')
    from . import prepare as asset_catalog_prepare
    commands = parser.add_subparsers(dest='command', required=True)
    asset_catalog_prepare.add_parser(commands)
    pins = commands.add_parser('publishers', allow_abbrev=False,
                               help='show the built-in publisher fingerprints offline')
    for role in ('assets', 'desktop'):
        pins.add_argument('--expect-' + role, action='append', metavar='SHA256',
                          help=f'require this built-in {role} publisher fingerprint')
    for action in ('create', 'verify', 'fetch', 'restore-geoip', 'restore-set', 'update-bundles', 'update-set', 'update-core'):
        cmd = commands.add_parser(action, allow_abbrev=False)
        if action not in ('restore-set', 'update-bundles', 'update-set', 'update-core'):
            cmd.add_argument('--public-key-file', type=Path, required=action == 'create' or _BUILTIN_PUBLISHER is None,
                             help='trusted Ed25519 hex file, must match any built-in asset publisher')
        cmd.add_argument('--version', type=_version, required=True, help='exact positive release number')
        if action != 'create':
            cmd.add_argument('--confirm-sha256', help='require this exact catalog_sha256 (64 lowercase hex digits)')
        if action == 'create':
            cmd.add_argument('--output', type=Path, required=True, help='new release directory')
            cmd.add_argument('--asset', nargs=2, action='append', required=True, metavar=('KIND', 'FILE'),
                             help='one data file per kind: ' + ', '.join(_LIMITS))
            cmd.add_argument('--valid-days', type=int, default=30, help='1 to 90 days (default 30)')
            cmd.add_argument('--key-stdin', action='store_true', required=True,
                             help='read Ed25519 seed as 64 hex digits from redirected stdin')
        elif action == 'verify':
            cmd.add_argument('--directory', type=Path, required=True, help='local release directory')
            destination = cmd.add_mutually_exclusive_group()
            destination.add_argument('--data', type=Path, help='existing Workbench data folder for GeoIP')
            destination.add_argument('--db', type=Path, help='existing Workbench database for profile operations')
            destination.add_argument('--bundles', type=Path, metavar='DATA',
                                     help='Workbench data folder for @signed sources and checks')
            destination.add_argument('--filter', type=Path, metavar='DATA',
                                     help='Workbench folder for the opt-in signed domain blocklist')
            cmd.add_argument('--profile-id', action='append', metavar='ID',
                             help='with --db, choose a profile_bundle entry. Repeat for each approved ID')
            action_group = cmd.add_mutually_exclusive_group()
            action_group.add_argument('--preview', action='store_true',
                                      help='offline review. With --db and --confirm-sha256, plan the selected profile import')
            action_group.add_argument('--install-profile', metavar='SHA256',
                                      help='use install_sha256 from --preview with --db and --confirm-sha256')
            action_group.add_argument('--install-profiles', metavar='SHA256',
                                      help='use install_sha256 from --preview with --db and --profile-id')
            action_group.add_argument('--archive-profiles', metavar='SHA256',
                                      help='undo the unchanged batch with archive_sha256 and the same profile IDs')
            action_group.add_argument('--install-geoip', metavar='SHA256',
                                      help='use install_sha256 from --preview with --data and --confirm-sha256')
            action_group.add_argument('--select-filter', metavar='SHA256',
                                      help='use select_sha256 from --preview with --filter and --confirm-sha256')
            action_group.add_argument('--select-bundles', metavar='SHA256',
                                      help='use select_sha256 from --preview with --bundles and --confirm-sha256')
            action_group.add_argument('--restore-bundles', metavar='SHA256',
                                      help='use restore_sha256 from previewing the previous signed bundles')
            cmd.add_argument('--target', help='with --preview, test one name against the signed filter locally')
            cmd.add_argument('--country', help='with --preview, look up a two-letter code in the signed geodata')
        elif action in ('update-bundles', 'update-set', 'update-core'):
            cmd.add_argument('--data', type=Path, required=True, help='Workbench folder (asset-publisher.pub required unless built in)')
            cmd.add_argument('--mirror', action='append',
                             help=mirror_help + ' for --preview')
            cmd.add_argument('--resume', action='store_true',
                             help='with --preview and --mirror, resume interrupted files and verify complete downloads')
            choice = cmd.add_mutually_exclusive_group(required=True)
            choice.add_argument('--preview', action='store_true', help='review the update with --confirm-sha256')
            if action == 'update-core':
                choice.add_argument('--install-core', metavar='SHA256',
                                    help='install the verified Mihomo archive offline with install_sha256')
            elif action == 'update-set':
                cmd.add_argument('--with-filter', action='store_true',
                                 help='require and select the signed domain filter in this same set')
                cmd.add_argument('--recover-set', metavar='ORIGINAL_SHA256',
                                 help='offline only, recover lost bundle history from an interrupted set with '
                                      'the original set_sha256, then approve the new plan')
                choice.add_argument('--apply-set', metavar='SHA256',
                                    help='select sources and checks and install GeoIP offline with set_sha256')
            else:
                choice.add_argument('--select-bundles', metavar='SHA256',
                                    help='offline activation with select_sha256 from the reviewed pair')
        elif action in ('restore-geoip', 'restore-set'):
            if action == 'restore-set':
                cmd.add_argument('--original-sha256', required=True,
                                 help='first set_sha256 of the update to undo, saved outside the workspace')
            cmd.add_argument('--data', type=Path, required=True, help='existing Workbench data folder')
            choice = cmd.add_mutually_exclusive_group(required=True)
            choice.add_argument('--preview', action='store_true', help='plan recovery from the last local backup')
            choice.add_argument('--restore-sha256', help='use restore_sha256 from the recovery preview')
        else:
            cmd.add_argument('--cache', type=Path, required=True, help='private directory for all releases')
            cmd.add_argument('--mirror', action='append', required=True,
                             help=mirror_help)
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        if args.confirm_sha256 is not None:
            _require(re.fullmatch('[a-f0-9]{64}', args.confirm_sha256), 'invalid_digest')
        if args.command == 'verify':
            _require(args.preview or args.target is None and args.country is None, 'preview_required')
            if args.filter is not None:
                _require(args.confirm_sha256 is not None, 'catalog_pin_required')
                _require(args.preview or args.select_filter is not None, 'preview_required')
            if args.select_filter is not None:
                _require(args.filter is not None, 'filter_selection_required')
                _require(re.fullmatch('[a-f0-9]{64}', args.select_filter), 'invalid_digest')
            if args.bundles is not None:
                _require(args.confirm_sha256 is not None, 'catalog_pin_required')
                _require(args.preview or args.select_bundles is not None or args.restore_bundles is not None,
                         'preview_required')
            for value in (args.select_bundles, args.restore_bundles):
                if value is not None:
                    _require(args.bundles is not None, 'bundles_required')
                    _require(re.fullmatch('[a-f0-9]{64}', value), 'invalid_digest')
            if args.profile_id:
                _require(args.db is not None, 'database_required')
                _require(args.install_profile is None, 'invalid_profile_selection')
            for value in (args.install_profiles, args.archive_profiles):
                if value is not None:
                    _require(args.profile_id, 'profile_selection_required')
                    _require(re.fullmatch('[a-f0-9]{64}', value), 'invalid_digest')
            if args.install_profile is not None:
                _require(args.db is not None, 'database_required')
                _require(re.fullmatch('[a-f0-9]{64}', args.install_profile), 'invalid_digest')
            if args.install_geoip is not None:
                _require(args.data is not None, 'data_required')
                _require(re.fullmatch('[a-f0-9]{64}', args.install_geoip), 'invalid_digest')
            if args.data is not None:
                _require(args.preview or args.install_geoip is not None, 'preview_required')
                _require(args.confirm_sha256 is not None, 'catalog_pin_required')
            if args.db is not None:
                _require(args.preview or args.install_profile is not None or args.install_profiles is not None
                         or args.archive_profiles is not None, 'preview_required')
                _require(args.confirm_sha256 is not None, 'catalog_pin_required')
            if args.country is not None:
                _require(re.fullmatch('[A-Za-z]{2}', args.country), 'invalid_country')
                args.country = args.country.upper()
        with kit._errors('file_unavailable'):
            if args.command == 'publishers':
                result = _publishers(args)
            elif args.command == 'prepare':
                from . import prepare as asset_catalog_prepare
                result = asset_catalog_prepare.run(args)
            elif args.command == 'create':
                result = _create(args)
            elif args.command == 'update-core':
                from . import core as asset_catalog_core
                result = asset_catalog_core.update(args)
            elif args.command in ('update-bundles', 'update-set'):
                from . import bundles as asset_catalog_bundles
                result = asset_catalog_bundles.update(args)
            elif args.command in ('restore-geoip', 'restore-set'):
                _require(args.confirm_sha256 is not None, 'catalog_pin_required')
                if args.restore_sha256 is not None:
                    _require(re.fullmatch('[a-f0-9]{64}', args.restore_sha256), 'invalid_digest')
                if args.command == 'restore-set':
                    from . import restore as asset_catalog_restore
                    result = asset_catalog_restore.restore(args)
                else:
                    from . import geoip as asset_catalog_geoip
                    result = asset_catalog_geoip.restore(args)
            elif args.command == 'fetch':
                result = _fetch(args)
            else:
                root = dist._local(args.directory)
                result = _verify(root, _key(root, args.public_key_file), args)
    except VpnError as exc:
        result = dict(ok=False, code=exc.code)
    except UnsupportedAlgorithm:
        result = dict(ok=False, code='signature_check_unavailable')
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
