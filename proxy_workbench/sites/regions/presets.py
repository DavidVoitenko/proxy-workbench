"""Verify, install and review signed check presets. Never starts a check."""
from __future__ import annotations

import argparse
import base64
from contextlib import contextmanager, nullcontext
import hashlib
import hmac
from importlib.resources import files
import json
import math
import os
from pathlib import Path
import re
import signal
import stat
import tempfile
import threading
import time

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from proxy_workbench.base.branding import REQUEST_PROFILES
from proxy_workbench.base.file_vault import _durable_file, _sync_directory
from proxy_workbench.base.maintenance import exclusive_lock
from proxy_workbench.base.route_policy import MAX_RULES, unique_fields


_MAX_FILE = 256 * 1024
_MAX_UPDATES = 128
_MAX_REVISION = 2**53 - 1
_LIMITS = {'timeout': (1, 60), 'rate': (1, 100), 'workers': (1, 128), 'max_bytes': (1024, 1048576)}
_FIELDS = {'schema', 'revision', 'issued_at', 'expires_at', 'countries'}
_LANGUAGES = ('en', 'ru')
# The signed schema must not expand automatically when a renderer gains a new scheme.
_EXIT_PROTOCOLS = ('http', 'https', 'socks5', 'socks5h')
DNS_PROFILE_ID = re.compile(r'[a-z][a-z0-9-]{0,31}')


class PresetError(ValueError):
    """Fixed refusal codes only."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def signing_bytes(payload):
    """Canonical representation for an operator's separate offline signing tool."""
    if type(payload) is not dict or payload.keys() != _FIELDS:
        raise PresetError('invalid_package')
    return b'proxy-workbench-region-presets-v1\0' + json.dumps(
        payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')


def _clock(now):
    value = time.time() if now is None else now
    if type(value) not in (int, float) or not 0 < value < 253402300800 or not math.isfinite(value):
        raise PresetError('invalid_clock')
    return value


def _countries():
    # The pinned tzdata package supplies the ISO table on all supported platforms.
    try:
        table = files('tzdata.zoneinfo').joinpath('iso3166.tab').read_text(encoding='utf-8')
    except (ImportError, OSError, UnicodeError):
        raise PresetError('country_table_unavailable') from None
    return {line.split('\t', 1)[0] for line in table.splitlines() if line and not line.startswith('#')}


def _bucket_sources(value, error):
    from proxy_workbench.vpn.distribution import _sources
    from proxy_workbench.vpn.exits import VpnError

    try:
        roots = _sources(value)
    except VpnError:
        raise PresetError(error) from None
    if not all(root.startswith(('gcs:', 's3:')) for root in roots):
        raise PresetError(error)
    return roots


def _validate(payload):
    if (type(payload['schema']) is not int or payload['schema'] != 1
            or type(payload['revision']) is not int or not 1 <= payload['revision'] <= _MAX_REVISION):
        raise PresetError('invalid_package')
    start, end = payload['issued_at'], payload['expires_at']
    if type(start) is not int or type(end) is not int or not 0 < start < end < 253402300800:
        raise PresetError('invalid_time')
    countries = payload['countries']
    if type(countries) is not dict or not countries or countries.keys() - _countries():
        raise PresetError('invalid_country')
    for item in countries.values():
        optional = {'dns_lab', 'asset_mirrors', 'subscription_rules'}
        if type(item) is not dict or item.keys() - optional != {'warning', 'options'}:
            raise PresetError('invalid_preset')
        if 'subscription_rules' in item:
            rules = item['subscription_rules']
            if (type(rules) is not dict or rules.keys() - {'allowed_ports', 'allowed_protocols'} != {'count', 'block'}
                    or type(rules['count']) is not int or not 1 <= rules['count'] <= MAX_RULES
                    or type(rules['block']) is not list or len(rules['block']) > rules['count']
                    or any(type(n) is not int or not 1 <= n <= rules['count'] for n in rules['block'])
                    or rules['block'] != sorted(set(rules['block']))):
                raise PresetError('invalid_subscription_rules')
            if 'allowed_ports' in rules:
                from proxy_workbench.vpn.clients.policy_review import valid_ports

                ports = rules['allowed_ports']
                if type(ports) is not list or not valid_ports(ports):
                    raise PresetError('invalid_subscription_rules')
            if 'allowed_protocols' in rules:
                protocols = rules['allowed_protocols']
                if (type(protocols) is not list or len(protocols) > len(_EXIT_PROTOCOLS)
                        or any(type(p) is not str or p not in _EXIT_PROTOCOLS for p in protocols)
                        or protocols != sorted(set(protocols))):
                    raise PresetError('invalid_subscription_rules')
        if 'asset_mirrors' in item:
            _bucket_sources(item['asset_mirrors'], 'invalid_asset_mirrors')
        if 'dns_lab' in item:
            ref = item['dns_lab']
            if (type(ref) is not dict or ref.keys() != {'profile', 'transport'}
                    or type(ref['profile']) is not str or not DNS_PROFILE_ID.fullmatch(ref['profile'])
                    or ref['transport'] not in ('dot', 'doh')):
                raise PresetError('invalid_dns_reference')
        warning = item['warning']
        if (type(warning) is not dict or warning.keys() != set(_LANGUAGES)
                or any(type(text) is not str or not 1 <= len(text) <= 400 or not text.isprintable()
                       or text != text.strip() or any(char in text for char in '<>') for text in warning.values())):
            raise PresetError('invalid_warning')
        options = item['options']
        if (type(options) is not dict or options.keys() != {*_LIMITS, 'request_profile'}
                or type(options['request_profile']) is not str or options['request_profile'] not in REQUEST_PROFILES
                or any(type(options[k]) is not int or not lo <= options[k] <= hi for k, (lo, hi) in _LIMITS.items())):
            raise PresetError('invalid_options')


def _read(path, *, dir_fd=None):
    if str(path).replace('\\', '/').startswith('//'):
        raise PresetError('local_file_required')
    try:
        path = Path(path)
        before = os.stat(path, dir_fd=dir_fd, follow_symlinks=False)
        if (not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= _MAX_FILE
                or getattr(before, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise PresetError('invalid_file')
        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        with os.fdopen(os.open(path, flags, dir_fd=dir_fd), 'rb') as stream:
            if not os.path.samestat(before, os.fstat(stream.fileno())):
                raise PresetError('invalid_file')
            raw = stream.read(_MAX_FILE + 1)
        if len(raw) != before.st_size:
            raise PresetError('invalid_file')
        return raw
    except PresetError:
        raise
    except (OSError, TypeError, ValueError):
        raise PresetError('invalid_file') from None


def _check_public_key(public_key):
    if type(public_key) is not str or not re.fullmatch('[a-fA-F0-9]{64}', public_key):
        raise PresetError('invalid_public_key')


def _verified(raw, public_key):
    _check_public_key(public_key)
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)
        if type(doc) is not dict or doc.keys() != _FIELDS | {'signature'}:
            raise PresetError('invalid_package')
        encoded = doc.pop('signature')
        signature = base64.b64decode(encoded, validate=True)
        if len(signature) != 64 or base64.b64encode(signature).decode('ascii') != encoded:
            raise PresetError('invalid_signature')
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key)).verify(signature, signing_bytes(doc))
    except (InvalidSignature, UnsupportedAlgorithm):
        raise PresetError('invalid_signature') from None
    except PresetError:
        raise
    except (TypeError, ValueError, RecursionError):
        raise PresetError('invalid_package') from None
    _validate(doc)
    return doc


def _current(payload, now):
    if now < payload['issued_at']:
        raise PresetError('not_yet_valid')
    if now >= payload['expires_at']:
        raise PresetError('expired')
    return payload


def _summary(payload):
    return dict(schema=1, revision=payload['revision'], issued_at=payload['issued_at'],
                expires_at=payload['expires_at'], countries=sorted(payload['countries']))


def verify(path, public_key, *, now=None):
    return _summary(_current(_verified(_read(path), public_key), _clock(now)))


def _directory(data, *, create=False):
    if str(data).replace('\\', '/').startswith('//'):
        raise PresetError('unsafe_storage')
    root = Path(data)
    folder = root / 'region-presets'
    if root.is_symlink() or folder.is_symlink():
        raise PresetError('unsafe_storage')
    if create:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not folder.exists():
        raise PresetError('not_installed')
    info = folder.lstat()
    if (not stat.S_ISDIR(info.st_mode) or os.name == 'posix'
            and (info.st_uid != os.getuid() or info.st_mode & 0o077)):
        raise PresetError('unsafe_storage')
    return folder


def _latest(folder):
    # The signed revision and digest are part of the immutable filename.
    # An interrupted staging file cannot supersede a published revision.
    names = [entry.name for entry in folder.iterdir() if entry.name.endswith('.json')]
    if not names:
        return None
    if any(not re.fullmatch('[0-9]{16}-[0-9a-f]{64}\\.json', name) for name in names):
        raise PresetError('invalid_store')
    if len({name[:16] for name in names}) != len(names):
        raise PresetError('invalid_store')
    return folder / max(names)


def _release_name(revision, digest):
    return f"{revision:016d}-{digest}.json"


def _filename(payload, raw):
    return _release_name(payload['revision'], hashlib.sha256(raw).hexdigest())


def _stored_release(path, public_key):
    raw = _read(path)
    payload = _verified(raw, public_key)
    if path.name != _filename(payload, raw):
        raise PresetError('invalid_store')
    return raw, payload


def _stored(path, public_key):
    return _stored_release(path, public_key)[1]


def install(data, path, public_key, *, confirmed=False, now=None):
    """Publish one fully verified release. Retain the high-water mark across restarts."""
    if confirmed is not True:
        raise PresetError('confirmation_required')
    raw = _read(path)
    payload = _current(_verified(raw, public_key), _clock(now))
    return _publish(data, raw, payload, public_key, now)


def desktop_package(data, encoded, country, public_key, *, install_digest=None, revision=None, preview_sha256=None,
                    preview=None):
    """Review a local upload or install exactly the previously reviewed bytes."""
    if type(encoded) is not str or not 0 < len(encoded) <= 4 * ((_MAX_FILE + 2) // 3):
        raise PresetError('invalid_file')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise PresetError('invalid_file') from None
    if not 0 < len(raw) <= _MAX_FILE:
        raise PresetError('invalid_file')
    if type(country) is not str or not re.fullmatch('[A-Za-z]{2}', country):
        raise PresetError('invalid_country')
    code = country.upper()
    payload = _current(_verified(raw, public_key), _clock(None))
    if code not in payload['countries']:
        raise PresetError('country_unavailable')
    review, baseline = _preview_update(data, raw, payload, public_key, [code], None, strict=True)
    digest = review.pop('release_sha256')
    plan = json.dumps(['desktop-region-v2', str(data), baseline, public_key.lower(), code, digest]).encode()
    result = dict(country=code, digest=digest, **payload['countries'][code])
    if install_digest is not None and (digest != install_digest or type(revision) is not int
                                       or payload['revision'] != revision):
        raise PresetError('revision_changed')

    @contextmanager
    def reviewed():
        if preview is None:
            snapshot = nullcontext(([], hashlib.sha256(plan).hexdigest()))
        else:
            from proxy_workbench.vpn.sharing.region import package_impact
            snapshot = package_impact(preview, payload, public_key, digest, plan)
        with snapshot as (rows, approval):
            if install_digest is not None and (type(preview_sha256) is not str or not preview_sha256.isascii()
                                               or not hmac.compare_digest(preview_sha256, approval)):
                raise PresetError('plan_changed')
            yield rows, approval

    with reviewed() as (rows, approval):
        if install_digest is None:
            return dict(result, subscription_impact=rows, preview_sha256=approval, **review)
    # Recheck after staging, with the current grant snapshot open through the rename.
    published = _publish(data, raw, payload, public_key, None, updating=True, expected_previous=baseline,
                         publication_guard=reviewed)
    if 'warning' in published:
        result['storage_warning'] = published.pop('warning')
    return dict(result, **published)


def _install_lock(folder, *, blocking):
    """Serialize release installation and publication of a reviewed country choice."""
    lock = folder / '.install.lock'
    if lock.is_symlink() or lock.exists() and (not lock.is_file() or lock.stat().st_nlink != 1):
        raise PresetError('unsafe_storage')
    return exclusive_lock(lock, blocking=blocking)


def _check_revision(payload, previous, *, updating):
    """An expired release still sets the revision floor."""
    if updating and payload['revision'] == previous['revision']:
        if payload != previous:
            raise PresetError('revision_conflict')
    elif payload['revision'] <= previous['revision']:
        raise PresetError('revision_not_newer')


def _publish(data, raw, payload, public_key, now, *, updating=False, expected_previous=None,
             publication_guard=nullcontext):
    try:
        folder = _directory(data, create=True)
        with _install_lock(folder, blocking=not updating):
            current = _latest(folder)
            if expected_previous is not None and (current.name if current else '') != expected_previous:
                raise PresetError('plan_changed')
            if current is not None:
                previous = _stored(current, public_key)
                _check_revision(payload, previous, updating=updating)
                if payload == previous:
                    return dict(status='unchanged', **_summary(_current(previous, _clock(now))))
            fd, temp = tempfile.mkstemp(dir=folder)
            try:
                with os.fdopen(fd, 'wb') as pending:
                    pending.write(raw)
                    pending.flush()
                    _durable_file(pending.fileno())
                with publication_guard():
                    _current(payload, _clock(now))
                    os.replace(temp, folder / _filename(payload, raw))
            except BaseException:
                Path(temp).unlink(missing_ok=True)
                raise
            try:
                _sync_directory(folder)
            except OSError:
                # The atomic rename already made the new revision visible.
                if not updating:
                    raise
                return dict(status='installed', warning='directory_sync_failed', **_summary(payload))
        if updating:
            return dict(status='installed', **_summary(payload))
        return _summary(payload)
    except PresetError:
        raise
    except (OSError, ValueError, TypeError, RuntimeError):
        raise PresetError('storage_error') from None


def _required_countries(country):
    """Accept the original single code or repeated CLI filters as one requirement."""
    if country is None:
        return frozenset()
    codes = (country,) if type(country) is str else country
    if type(codes) not in (tuple, list) or not codes:
        raise PresetError('invalid_country')
    known = _countries()
    required = set()
    for code in codes:
        if type(code) is not str or not re.fullmatch('[A-Za-z]{2}', code) or code.upper() not in known:
            raise PresetError('invalid_country')
        required.add(code.upper())
    return frozenset(required)


def _newest(source, public_key, required, now):
    """Keep only the highest eligible release and its exact verified bytes."""
    from proxy_workbench.base.local_files import _directory as open_directory, _real_directory, local_path

    best = None
    conflict = False
    count = rejected = 0
    try:
        folder = local_path(source)
        if not _real_directory(folder.lstat()):
            raise PresetError('invalid_source')
        # Pin the directory on POSIX. On Windows scandir returns full paths.
        with open_directory(folder) as fd, os.scandir(folder if fd is None else fd) as entries:
            for entry in entries:
                if not entry.name.endswith('.json'):
                    continue
                count += 1
                if count > _MAX_UPDATES:
                    raise PresetError('too_many_releases')
                try:
                    raw = _read(entry.path, dir_fd=fd)
                    payload = _current(_verified(raw, public_key), now)
                except PresetError:
                    rejected += 1
                    continue
                if not required.issubset(payload['countries']):
                    rejected += 1
                    continue
                if best is None or payload['revision'] > best['revision']:
                    best, best_raw, conflict = payload, raw, False
                elif payload['revision'] == best['revision'] and payload != best:
                    conflict = True
    except PresetError:
        raise
    except (OSError, ValueError, TypeError):
        raise PresetError('invalid_source') from None
    if best is None:
        raise PresetError('no_matching_release')
    if conflict:
        raise PresetError('revision_conflict')
    return best_raw, best, rejected


def _remote(mirrors, public_key, required, now):
    """Fetch one signed country catalog. The fixed path denotes schema 1."""
    from proxy_workbench.delivery.catalog import releases as asset_catalog, mirrors as asset_catalog_mirrors
    from proxy_workbench.vpn.exits import VpnError

    # These are command-line approvals, separate from signed bucket recommendations.
    # Require the pinned github: syntax for raw GitHub and exclude tunnel plans.
    if type(mirrors) not in (list, tuple) or not 1 <= len(mirrors) <= 3:
        raise PresetError('invalid_mirrors')
    for root in mirrors:
        if (type(root) is not str or not root.startswith(('gcs:', 's3:', 'https://', 'github:'))
                or root.startswith(f'https://{asset_catalog_mirrors._RAW}/')):
            raise PresetError('invalid_mirrors')
    try:
        sources = asset_catalog_mirrors.sources(mirrors)
        transport = asset_catalog._Mirrors(sources, version=1)
        raw = transport.get('region-presets.json', _MAX_FILE)
    except VpnError as exc:
        raise PresetError(exc.code) from None
    payload = _current(_verified(raw, public_key), _clock(now))
    if not required.issubset(payload['countries']):
        raise PresetError('no_matching_release')
    return raw, payload, 0


def _installed_path(data):
    try:
        return _latest(_directory(data))
    except PresetError as error:
        if error.code != 'not_installed':
            raise
        return None


def _country_changes(before, after):
    return dict(added=sorted(after.keys() - before.keys()), removed=sorted(before.keys() - after.keys()),
                changed=sorted(code for code in before.keys() & after.keys() if before[code] != after[code]))


def _relaxes_rules(old, new):
    if new is None or not set(old['block']).issubset(new['block']):
        return True
    return any(field in old and (field not in new or not set(new[field]).issubset(old[field]))
               for field in ('allowed_ports', 'allowed_protocols'))


def _subscription_changes(old, new):
    """Compare signed settings only. Active grants can have stricter accepted limits."""
    result = dict(before=old, after=new)
    if new is not None and 'allowed_ports' in new:
        # Sorted inclusive ranges, including the empty allowlist case.
        bounds = [0, *new['allowed_ports'], 65536]
        result['denied_tcp_ranges'] = [[a + 1, b - 1] for a, b in zip(bounds, bounds[1:]) if b > a + 1]
    if new is not None and 'allowed_protocols' in new:
        result['denied_protocols'] = [p for p in _EXIT_PROTOCOLS if p not in new['allowed_protocols']]
    if old is not None:
        result['would_relax'] = _relaxes_rules(old, new)
    return result


def _preview_update(data, raw, payload, public_key, required, now, *, strict=False):
    """Read the revision floor without creating a directory or taking a writable lock."""
    try:
        current = _installed_path(data)
        previous = _stored(current, public_key) if current else None
        if previous:
            _check_revision(payload, previous, updating=not strict)
        if current != _installed_path(data):
            raise PresetError('revision_changed')
    except PresetError:
        raise
    except (OSError, ValueError, TypeError, RuntimeError):
        raise PresetError('storage_error') from None
    before = previous['countries'] if previous else {}
    after = payload['countries']
    changes = _country_changes(before, after)
    details = {}
    for code in changes['added'] + changes['removed'] + changes['changed']:
        old, new = before.get(code, {}), after.get(code, {})
        # Show bounded settings. Keep warning text and DNS names out of the comparison.
        details[code] = dict(before=old.get('options'), after=new.get('options'),
                             warning_changed=old.get('warning') != new.get('warning'),
                             dns_lab_changed=old.get('dns_lab') != new.get('dns_lab'))
        if old.get('asset_mirrors') != new.get('asset_mirrors'):
            details[code]['asset_mirrors_changed'] = True
        if old.get('subscription_rules') != new.get('subscription_rules'):
            details[code]['subscription_rules_changed'] = True
            details[code]['subscription_rules'] = _subscription_changes(
                old.get('subscription_rules'), new.get('subscription_rules'))
    review = dict(status='preview', previous_revision=previous and previous['revision'],
                  required_countries=sorted(required), release_sha256=hashlib.sha256(raw).hexdigest(),
                  changes=details, **changes, **_summary(_current(payload, _clock(now))))
    return review, current.name if current else ''


def update(data, source, public_key, *, country=None, confirmed=False, now=None,
           mirrors=None, allow_download=False, preview=False, release_sha256=None):
    """Review or install a signed local release or explicitly opt in to an operator's mirrors."""
    from proxy_workbench.base.local_files import local_path

    if preview is True and (confirmed or release_sha256 is not None):
        raise PresetError('invalid_arguments')
    if preview is not True and confirmed is not True:
        raise PresetError('confirmation_required')
    if release_sha256 is not None and (type(release_sha256) is not str
                                       or not re.fullmatch('[0-9a-fA-F]{64}', release_sha256)):
        raise PresetError('release_digest_mismatch')
    _check_public_key(public_key)
    required = _required_countries(country)
    try:
        data = local_path(data)
    except (OSError, ValueError, TypeError):
        raise PresetError('unsafe_storage') from None
    if mirrors is None:
        if allow_download or source is None:
            raise PresetError('invalid_arguments')
        raw, payload, rejected = _newest(source, public_key, required, _clock(now))
    else:
        if source is not None:
            raise PresetError('invalid_arguments')
        if allow_download is not True:
            raise PresetError('download_confirmation_required')
        raw, payload, rejected = _remote(mirrors, public_key, required, now)
    if preview is True:
        result, _ = _preview_update(data, raw, payload, public_key, required, now)
    else:
        if release_sha256 is not None and hashlib.sha256(raw).hexdigest() != release_sha256.lower():
            raise PresetError('release_digest_mismatch')
        result = _publish(data, raw, payload, public_key, now, updating=True)
    return dict(result, rejected=rejected)


def _update_once(args):
    return update(args.data, args.source, args.public_key, country=args.country, confirmed=args.confirm,
                  mirrors=args.mirror, allow_download=args.allow_download, preview=args.preview,
                  release_sha256=args.sha256)


def _watch(args):
    if not 1 <= args.watch <= 86400:
        raise PresetError('invalid_interval')
    stop = threading.Event()

    def request_stop(signum, frame):
        stop.set()

    handlers = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            handlers[sig] = signal.signal(sig, request_stop)
        while not stop.is_set():
            try:
                result = _update_once(args)
            except PresetError as exc:
                if exc.code not in ('no_matching_release', 'revision_conflict', 'revision_not_newer',
                                    'too_many_releases', 'storage_error', 'expired', 'not_yet_valid',
                                    'download_failed', 'download_timeout'):
                    raise
                result = dict(error=exc.code)
            print(json.dumps(result, sort_keys=True), flush=True)
            stop.wait(args.watch)
    finally:
        for sig, previous in handlers.items():
            signal.signal(sig, previous)
    return 0


def _installed_country(data, country, public_key, now, release_sha256):
    if type(country) is not str or not re.fullmatch('[A-Za-z]{2}', country):
        raise PresetError('invalid_country')
    code = country.upper()
    try:
        folder = _directory(data)
        path = _latest(folder)
        if path is None:
            raise PresetError('not_installed')
        payload = _current(_stored(path, public_key), _clock(now))
        if release_sha256 is not None and (type(release_sha256) is not str
                                           or path.stem.split('-')[1] != release_sha256.lower()):
            raise PresetError('release_digest_mismatch')
        if path != _latest(folder):
            raise PresetError('revision_changed')
    except PresetError:
        raise
    except (OSError, ValueError, TypeError):
        raise PresetError('storage_error') from None
    if code not in payload['countries']:
        raise PresetError('country_unavailable')
    return code, payload, path.stem.split('-')[1]


def desktop_selection(data, country, public_key, *, revision=None, digest=None):
    """Read both translations, the available countries and the exact same signed profile once."""
    code, payload, actual = _installed_country(data, country, public_key, None, digest)
    if revision is not None and revision != payload['revision']:
        raise PresetError('revision_changed')
    return dict(country=code, digest=actual, **_summary(payload), **payload['countries'][code])


def show(data, country, public_key, *, language='en', now=None, release_sha256=None):
    """Review all check settings and one localized warning without applying them."""
    if language not in _LANGUAGES:
        raise PresetError('invalid_language')
    code, payload, _ = _installed_country(data, country, public_key, now, release_sha256)
    item = payload['countries'][code]
    result = dict(country=code, revision=payload['revision'], expires_at=payload['expires_at'],
                  warning=item['warning'][language], options=item['options'])
    for field in ('dns_lab', 'asset_mirrors', 'subscription_rules'):
        if field in item:
            result[field] = item[field]
    return result


def select(data, country, public_key, *, confirmed=False, language='en', now=None, release_sha256=None):
    """Return reviewed settings after explicit approval and fresh verification."""
    if confirmed is not True:
        raise PresetError('confirmation_required')
    return show(data, country, public_key, language=language, now=now, release_sha256=release_sha256)


def _dns_details(payload, raw, country, key):
    if not re.fullmatch('[a-zA-Z]{2}', country):
        raise PresetError('invalid_country')
    code = country.upper()
    item = payload['countries'].get(code)
    if item is None:
        raise PresetError('country_unavailable')
    if 'dns_lab' not in item:
        raise PresetError('dns_reference_unavailable')
    return dict(**_summary(payload), country=code, **item,
                publisher_sha256=hashlib.sha256(bytes.fromhex(key)).hexdigest(),
                release_sha256=hashlib.sha256(raw).hexdigest())


def _export_dns(args, data):
    from proxy_workbench.base.local_files import local_path, publish_private_file

    folder = _directory(data)
    with _install_lock(folder, blocking=False):
        path = _latest(folder)
        if path is None:
            raise PresetError('not_installed')
        raw, payload = _stored_release(path, args.public_key)
        _current(payload, _clock(None))
        if payload['revision'] != args.revision:
            raise PresetError('revision_changed')
        result = _dns_details(payload, raw, args.country, args.public_key)
        try:
            target = local_path(args.output)
            for managed in (folder, data / 'dns-lab'):
                if managed.exists() and os.path.samefile(target.parent, managed):
                    raise PresetError('output_unavailable')
            publish_private_file(target, raw)
        except PresetError:
            raise
        except FileExistsError:
            raise PresetError('output_exists') from None
        except (ValueError, OSError, NotImplementedError):
            raise PresetError('output_unavailable') from None
    return dict(result, status='exported')


def _import_dns(args, data):
    """Review exactly one release. Bind consent to both the candidate and the local revision floor."""
    from proxy_workbench.base.local_files import local_path

    raw = _read(local_path(args.file))
    if hashlib.sha256(raw).hexdigest() != args.sha256.lower():
        raise PresetError('release_digest_mismatch')
    payload = _current(_verified(raw, args.public_key), _clock(None))
    result = _dns_details(payload, raw, args.country, args.public_key)
    current = _installed_path(data)
    previous = _stored(current, args.public_key) if current else None
    if previous:
        if payload['revision'] < previous['revision']:
            raise PresetError('revision_not_newer')
        if payload['revision'] == previous['revision']:
            if current.name != _filename(payload, raw):
                raise PresetError('revision_conflict')
            return dict(result, status='unchanged')

    before = previous['countries'] if previous else {}
    after = payload['countries']
    result.update(previous_revision=previous and previous['revision'],
                  previous_dns_lab=before.get(result['country'], {}).get('dns_lab'),
                  **_country_changes(before, after))
    baseline = current.name if current else ''
    plan = json.dumps(['region-dns-import-v1', str(data), baseline, result], sort_keys=True).encode()
    preview = hashlib.sha256(plan).hexdigest()
    if args.confirm_import is None:
        return dict(result, status='preview', preview_sha256=preview)
    if args.confirm_import.lower() != preview:
        raise PresetError('plan_changed')
    published = _publish(data, raw, payload, args.public_key, None, updating=True, expected_previous=baseline)
    if 'warning' in published:
        result['storage_warning'] = published['warning']
    return dict(result, status=published['status'])


def _transfer_dns(args):
    from proxy_workbench.base.local_files import local_path

    try:
        data = local_path(args.data)
        if args.command == 'export-dns':
            return _export_dns(args, data)
        return _import_dns(args, data)
    except PresetError:
        raise
    except (OSError, ValueError, RuntimeError):
        raise PresetError('storage_error') from None


def sign(path, output, public_key):
    """Sign a bounded, validated local file, publishing only a complete verified result."""
    from proxy_workbench.base.local_files import publish_private_file
    from proxy_workbench.delivery.delivery_signature import sign_from_stdin
    from proxy_workbench.vpn.exits import VpnError
    _check_public_key(public_key)
    try:
        doc = json.loads(_read(path).decode('utf-8'), object_pairs_hook=unique_fields)
        message = signing_bytes(doc)
        _validate(doc)
        _current(doc, _clock(None))
        signature = sign_from_stdin(message, bytes.fromhex(public_key))
        raw = (json.dumps(dict(doc, signature=base64.b64encode(signature).decode('ascii')),
                          sort_keys=True, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
        if len(raw) > _MAX_FILE:
            raise PresetError('invalid_file')
        verified = _current(_verified(raw, public_key), _clock(None))
    except PresetError:
        raise
    except VpnError as exc:
        raise PresetError(exc.code) from None
    except (TypeError, ValueError, RecursionError, OSError, UnsupportedAlgorithm):
        raise PresetError('invalid_package') from None
    try:
        publish_private_file(output, raw)
    except FileExistsError:
        raise PresetError('output_exists') from None
    except (ValueError, OSError, NotImplementedError):
        raise PresetError('output_unavailable') from None
    return _summary(verified)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise PresetError('invalid_arguments')


class _Once(argparse.Action):
    """A joint approval must identify just one workspace, release and local selection."""
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise PresetError('invalid_arguments')
        setattr(namespace, self.dest, values)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog='python -m proxy_workbench.region_presets', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    signer = commands.add_parser('sign', allow_abbrev=False)
    signer.add_argument('file')
    signer.add_argument('--output', required=True)
    signer.add_argument('--public-key', required=True)
    signer.add_argument('--key-stdin', required=True, action='store_true')
    prepare = commands.add_parser('prepare', allow_abbrev=False,
                                  help='Review check options, asset mirrors and a saved DNS Lab selection offline')
    prepare.add_argument('--data', required=True, action=_Once)
    prepare.add_argument('--public-key', required=True, action=_Once, help='Independent Ed25519 public key in hex')
    prepare.add_argument('--country', required=True, action=_Once)
    prepare.add_argument('--language', choices=_LANGUAGES, action=_Once)
    prepare.add_argument('--revision', required=True, type=int, action=_Once, help='Reviewed installed revision')
    prepare.add_argument('--sha256', required=True, action=_Once, help='Approved SHA-256 of the signed release')
    prepare.add_argument('--local-profile', nargs=4, metavar=('ID', 'INPUT', 'SELECTION', 'BINDING_SHA256'),
                         required=True, action=_Once, help='One previously approved local DNS Lab selection')
    prepare.add_argument('--ca-file', required=True, action=_Once)
    prepare.add_argument('--confirm-credentials', action='store_true', help='Allow reading a private input with a login')
    prepare.add_argument('--confirm-plan', metavar='HEX', action=_Once,
                         help='Approve preview_sha256 and replace the mirror order only. No checks or downloads')
    for name in ('verify', 'install', 'show', 'select', 'update', 'export-dns', 'import-dns', 'asset-mirrors'):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument('--public-key', required=True, help='Independent Ed25519 public key in hex')
        if name in ('verify', 'install', 'import-dns'):
            command.add_argument('file')
        if name != 'verify':
            command.add_argument('--data', required=True)
        if name in ('show', 'select', 'export-dns', 'import-dns', 'asset-mirrors'):
            command.add_argument('--country', required=True)
        if name == 'export-dns':
            command.add_argument('--revision', type=int, required=True, help='reviewed installed revision')
            command.add_argument('--output', required=True, help='new local file for the complete signed release')
        if name == 'import-dns':
            command.add_argument('--sha256', required=True, help='independently approved release_sha256')
            command.add_argument('--confirm-import', metavar='HEX', help='install the exact preview_sha256 plan')
        if name == 'asset-mirrors':
            command.add_argument('--confirm-mirrors', metavar='HEX', action='append',
                                 help='replace only asset mirror roots after reviewing preview_sha256')
        if name in ('show', 'select', 'asset-mirrors'):
            command.add_argument('--language', choices=_LANGUAGES, default='en')
        if name == 'update':
            origin = command.add_mutually_exclusive_group(required=True)
            origin.add_argument('--source', help='Local directory of signed .json releases')
            origin.add_argument('--mirror', action='append',
                                help='Approved gcs:BUCKET, s3:BUCKET, https://host/path or '
                                     'github:OWNER/REPO@COMMIT (full commit ID, up to 3 mirrors)')
            command.add_argument('--allow-download', action='store_true',
                                 help='Allow HTTPS downloads from the specified mirrors for this command')
            command.add_argument('--country', action='append', metavar='CC',
                                 help='Repeat to require all listed countries in one signed release')
            mode = command.add_mutually_exclusive_group()
            mode.add_argument('--preview', action='store_true', help='Review all country changes without installing')
            mode.add_argument('--sha256', metavar='HEX', help='With --confirm, require the reviewed release_sha256')
            mode.add_argument('--watch', type=int, metavar='SECONDS', help='Repeat every 1..86400 seconds')
        if name in ('install', 'select', 'update'):
            command.add_argument('--confirm', action='store_true')
    return parser


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        if args.command == 'sign':
            result = sign(args.file, args.output, args.public_key)
        elif args.command == 'prepare':
            from . import mirrors as region_mirrors
            result = region_mirrors.prepare(args)
        elif args.command == 'asset-mirrors':
            from . import mirrors as region_mirrors
            result = region_mirrors.run(args)
        elif args.command in ('export-dns', 'import-dns'):
            result = _transfer_dns(args)
        elif args.command == 'verify':
            result = verify(args.file, args.public_key)
        elif args.command == 'install':
            result = install(args.data, args.file, args.public_key, confirmed=args.confirm)
        elif args.command == 'update':
            if args.watch is not None:
                return _watch(args)
            result = _update_once(args)
        elif args.command == 'show':
            result = show(args.data, args.country, args.public_key, language=args.language)
        else:
            result = select(args.data, args.country, args.public_key, language=args.language, confirmed=args.confirm)
    except PresetError as error:
        print(json.dumps(dict(error=error.code)))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == '__main__':
    # Share PresetError with CLI extensions importing this module by package name.
    from . import presets as region_presets
    raise SystemExit(region_presets.main())
