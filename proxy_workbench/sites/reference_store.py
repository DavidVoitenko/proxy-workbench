"""Private per-origin defaults for the existing one-GET personal reference check."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

from . import browser_check, integrity
from proxy_workbench.proxies.own import reference as personal_reference
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base import route_policy
from proxy_workbench.base.file_vault import _durable_file, _sync_directory
from proxy_workbench.base.maintenance import exclusive_lock


_MAX_BYTES = 128 * 1024
_DIGEST = re.compile('[a-f0-9]{64}')
_PATH = re.compile(r'(?:/[A-Za-z0-9._~-]+)+')


class ReferenceError(ValueError):
    """Fixed codes only, without paths, URLs or content."""


def _digest(value):
    return hashlib.sha256(value.encode('ascii')).hexdigest()


def _split(url):
    if (type(url) is not str or len(url) > 2048 or url != url.strip() or '?' in url or '#' in url):
        raise ValueError
    parts, host, port = proxytool._parse_source_url(url)
    if not parts.netloc.isascii() or parts.hostname != host or browser_check.normalize_domain(host) != host:
        raise ValueError
    return _digest(f'{parts.scheme}://{host}:{port}'), parts.path


def _path_key(path):
    if (type(path) is not str or not _PATH.fullmatch(path) or path in personal_reference.SITE_FILES
            or any(label in ('.', '..') for label in path.split('/'))):
        raise ValueError
    return _digest(path)


def _location(data, origin_id, *, create=False):
    root = Path(data)
    folder = root / 'personal-references'
    if str(data).replace('\\', '/').startswith('//') or root.is_symlink() or folder.is_symlink():
        raise ReferenceError('unsafe_storage')
    if create:
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    try:
        info = folder.lstat()
    except FileNotFoundError:
        return None
    if (not stat.S_ISDIR(info.st_mode) or os.name == 'posix'
            and (info.st_uid != os.getuid() or info.st_mode & 0o077)):
        raise ReferenceError('unsafe_storage')
    return folder / (origin_id + '.json')


def _valid_reference(ref):
    return (type(ref) is dict and ref.keys() == {'sha256', 'bytes'}
            and type(ref['sha256']) is str and _DIGEST.fullmatch(ref['sha256']) is not None
            and type(ref['bytes']) is int and 1 <= ref['bytes'] <= _MAX_BYTES)


def _pack_digest(origin, revision, refs, undo):
    # Bind the rollback to exactly one state, including the unchanged paths.
    return _digest(json.dumps(['reference-pack/1', origin, revision, refs, undo], sort_keys=True))


def _valid_undo(undo, refs):
    if type(undo) is not dict or not undo or not undo.keys() <= refs.keys():
        return False
    indices = set()
    for key, entry in undo.items():
        if type(entry) is not dict or entry.keys() != {'index', 'previous'}:
            return False
        index, previous = entry['index'], entry['previous']
        if (type(index) is not int or not 1 <= index <= integrity.MAX_BUNDLE_FILES
                or index in indices or previous == refs[key]
                or previous is not None and not _valid_reference(previous)):
            return False
        indices.add(index)
    return True


def _load_record(path):
    if path is None:
        return 0, {}, None
    try:
        info = path.lstat()
    except FileNotFoundError:
        return 0, {}, None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or os.name == 'posix' and (info.st_uid != os.getuid() or info.st_mode & 0o077)):
        raise ReferenceError('unsafe_storage')
    try:
        raw = integrity.read_reference(path, 16384, stable=True)
        doc = json.loads(raw.decode('ascii'), object_pairs_hook=route_policy.unique_fields)
        if type(doc) is not dict or type(doc.get('schema')) is not int or doc['schema'] not in (1, 2):
            raise ValueError
        fields = {'schema', 'origin', 'revision', 'references'}
        if doc['schema'] == 2:
            fields.update(('undo', 'pack_digest'))
        if (doc.keys() != fields or doc['origin'] != path.stem
                or type(doc['revision']) is not int or not 1 <= doc['revision'] <= 2**53 - 1
                or type(doc['references']) is not dict or len(doc['references']) > integrity.MAX_BUNDLE_FILES):
            raise ValueError
        for key, ref in doc['references'].items():
            if not _DIGEST.fullmatch(key) or not _valid_reference(ref):
                raise ValueError
        if doc['schema'] == 2:
            if (not _valid_undo(doc['undo'], doc['references'])
                    or doc['pack_digest'] != _pack_digest(path.stem, doc['revision'], doc['references'], doc['undo'])):
                raise ValueError
        return doc['revision'], doc['references'], doc.get('undo')
    except (ValueError, RecursionError):
        raise ReferenceError('invalid_store') from None


def _load(path):
    revision, refs, _ = _load_record(path)
    return revision, refs


def _lookup(data, url, snapshots):
    try:
        origin_id, path = _split(url)
        key = _path_key(path)
    except ValueError:
        return None
    if origin_id not in snapshots:
        try:
            _, snapshots[origin_id] = _load(_location(data, origin_id))
        except OSError:
            raise ReferenceError('unavailable') from None
    return snapshots[origin_id].get(key)


def lookup(data, url):
    """Return one immutable-by-value reference, or None for an unrelated URL."""
    return _lookup(data, url, {})


def bind_defaults(data, config):
    """Pin one revision per origin, before the CLI computes a durable profile identity."""
    snapshots = {}
    refs = []
    for target in config['targets']:
        eligible = (target['method'] == 'GET' and 200 in target['statuses'] and not target['headers']
                    and target['contains'] is None and target['sha256'] is None
                    and proxytool._RESPONSE_CHECKS.isdisjoint(target))
        refs.append(_lookup(data, target['url'], snapshots) if eligible else None)
    if any(refs):
        config['reference_defaults'] = refs


def indexed(config):
    """Validate persisted rules once. Map target identities to the exact approved fingerprint."""
    refs = config['reference_defaults']
    targets = config['targets']
    if type(refs) is not list or len(refs) != len(targets):
        raise ReferenceError('invalid_profile')
    result = {}
    for target, ref in zip(targets, refs):
        if ref is None:
            continue
        if (not _valid_reference(ref) or target.get('method') != 'GET'
                or target.get('contains') is not None or target.get('sha256') is not None
                or target.get('headers') or 200 not in target.get('statuses', ())
                or not proxytool._RESPONSE_CHECKS.isdisjoint(target)):
            raise ReferenceError('invalid_profile')
        result[id(target)] = ref.copy()
    return result


def _save(path, revision, refs, *, undo=None):
    body = dict(schema=1, origin=path.stem, revision=revision, references=refs)
    # An ordinary edit or rollback consumes the undo opportunity. A new pack
    # atomically replaces it, so there is never a separate stale backup file.
    if undo is not None:
        if not _valid_undo(undo, refs):
            raise ReferenceError('invalid_store')
        body.update(schema=2, undo=undo, pack_digest=_pack_digest(path.stem, revision, refs, undo))
    fd, pending = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(json.dumps(body, sort_keys=True).encode('ascii'))
            stream.flush()
            _durable_file(stream.fileno())
        os.replace(pending, path)
    except BaseException:
        Path(pending).unlink(missing_ok=True)
        raise
    _sync_directory(path.parent)


@contextmanager
def _edit(data, origin_id, expected, *, create):
    """CLI and desktop writers share the same lock and origin revision."""
    location = _location(data, origin_id, create=create)
    if location is None:
        raise ReferenceError('not_configured')
    lock = location.parent / '.write.lock'
    if lock.is_symlink() or lock.exists() and (not lock.is_file() or lock.stat().st_nlink != 1):
        raise ReferenceError('unsafe_storage')
    with exclusive_lock(lock, blocking=True):
        revision, refs = _load(location)
        if revision != expected or revision >= 2**53 - 1:
            raise ReferenceError('revision_changed')
        yield location, revision, refs


def _binding(origin_id, key, revision):
    # A revision number alone is shared by every path at the same origin.
    return _digest(f'reference-v1:{origin_id}:{key}:{revision}')


def _status(origin_id, key, revision, refs):
    return dict(configured=key in refs, revision=revision, binding=_binding(origin_id, key, revision))


def action(data, body):
    """Local authenticated desk action. Accept fingerprints only, never local file paths."""
    from proxy_workbench.proxies.own.desk import PersonalError
    if type(body) is not dict or body.get('action') not in ('status', 'save', 'remove'):
        raise PersonalError('invalid_request')
    operation = body['action']
    fields = {'action', 'target'}
    if operation != 'status':
        fields.update(('revision', 'binding', 'confirm'))
    if operation == 'save':
        fields.add('reference')
    if body.keys() != fields:
        raise PersonalError('invalid_request')
    try:
        origin_id, path = _split(body['target'])
        key = _path_key(path)
    except ValueError:
        raise PersonalError('invalid_target') from None
    try:
        if operation == 'status':
            revision, refs = _load(_location(data, origin_id))
            return _status(origin_id, key, revision, refs)
        if body['confirm'] is not True:
            raise PersonalError('confirmation_required')
        revision = body['revision']
        if (type(revision) is not int or not 0 <= revision < 2**53 - 1 or type(body['binding']) is not str
                or body['binding'] != _binding(origin_id, key, revision)):
            raise PersonalError('revision_changed')
        if operation == 'save' and not _valid_reference(body['reference']):
            raise PersonalError('invalid_request')
        with _edit(data, origin_id, revision, create=operation == 'save') as (location, current, refs):
            if operation == 'save':
                if key not in refs and len(refs) >= integrity.MAX_BUNDLE_FILES:
                    raise PersonalError('reference_limit')
                refs[key] = body['reference'].copy()
            else:
                if key not in refs:
                    raise PersonalError('revision_changed')
                del refs[key]
            _save(location, current + 1, refs)
            return _status(origin_id, key, current + 1, refs)
    except ReferenceError as error:
        raise PersonalError(error.args[0]) from None
    except OSError:
        raise PersonalError('unavailable') from None


def _run(args):
    try:
        origin_id, suffix = _split(args.origin)
        if suffix not in ('', '/'):
            raise ValueError
    except ValueError:
        raise ReferenceError('invalid_origin') from None
    if args.command == 'show':
        revision, refs = _load(_location(args.data, origin_id))
        return dict(revision=revision, count=len(refs))
    if args.confirm is not True:
        raise ReferenceError('confirmation_required')
    refs = {}
    if args.command == 'set':
        if len(args.pair) > integrity.MAX_BUNDLE_FILES:
            raise ReferenceError('invalid_reference')
        for path, source in args.pair:
            try:
                key = _path_key(path)
                if key in refs or len(args.origin.rstrip('/') + path) > 2048:
                    raise ValueError
                raw = integrity.read_reference(source, _MAX_BYTES, stable=True)
                if b'\x00' in raw:
                    raise ValueError
                raw.decode('utf-8')
            except ValueError:
                raise ReferenceError('invalid_reference') from None
            refs[key] = dict(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
    with _edit(args.data, origin_id, args.revision, create=bool(refs)) as (location, revision, old):
        if not refs and not old:
            raise ReferenceError('not_configured')
        _save(location, revision + 1, refs)
    return dict(revision=revision + 1, count=len(refs))


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ReferenceError('invalid_arguments')


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog='proxy-workbench reference-store', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('show', 'set', 'remove'):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument('--data', required=True, help='Workbench data directory')
        command.add_argument('--origin', required=True, help='Your HTTP(S) origin without path or query')
        if name != 'show':
            command.add_argument('--revision', type=int, default=0, help='Current revision from show')
            command.add_argument('--confirm', action='store_true', help='Confirm ownership and replace this origin')
        if name == 'set':
            command.add_argument('--pair', nargs=2, metavar=('PATH', 'FILE'), action='append', required=True,
                                 help='Exact URL path and local trusted file, repeat up to eight times')
    return parser


def main(argv=None):
    try:
        result = _run(_parser().parse_args(argv))
    except (ReferenceError, ValueError, OSError) as exc:
        print(json.dumps(dict(error=str(exc) if isinstance(exc, ReferenceError) else 'unavailable')), file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
