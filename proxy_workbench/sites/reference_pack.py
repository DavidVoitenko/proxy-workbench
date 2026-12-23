"""Preview, merge and undo trusted local page fingerprints for one HTTP(S) origin."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import hmac
import json
import os
from pathlib import Path
import sys

from . import integrity, reference_store as store
from proxy_workbench.base import route_policy
from .reference_store import ReferenceError


_LIMIT = integrity.MAX_BUNDLE_FILES
_MANIFEST_LIMIT = 64 * 1024


def _local(value):
    if (not value or '://' in value or value.replace('\\', '/').startswith('//')
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ReferenceError('local_path_required')
    return Path(value)


def _manifest(path):
    try:
        raw = integrity.read_reference(path, _MANIFEST_LIMIT, stable=True)
        obj = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=route_policy.unique_fields)
        if (type(obj) is not dict or obj.keys() != {'schema', 'entries'}
                or type(obj['schema']) is not int or obj['schema'] != 1
                or type(obj['entries']) is not list or not 1 <= len(obj['entries']) <= _LIMIT):
            raise ValueError
        for item in obj['entries']:
            if (type(item) is not dict or item.keys() not in (
                    {'url', 'file'}, {'url', 'file', 'expected_sha256'})):
                raise ValueError
            expected = item.get('expected_sha256')
            if expected is not None and (type(expected) is not str or not store._DIGEST.fullmatch(expected)):
                raise ValueError
        return hashlib.sha256(raw).hexdigest(), obj['entries']
    except (ValueError, RecursionError):
        raise ReferenceError('invalid_manifest') from None


def _source(folder, name):
    # A pack can only refer to a sibling file. No arbitrary absolute path,
    # stream, alternate drive, parent traversal or symlinked subdirectory.
    if (type(name) is not str or not name or len(name) > 255 or name in ('.', '..')
            or any(c in name for c in '/\\:') or not name.isprintable()
            or name.endswith(('.', ' ')) or name != name.strip()):
        raise ValueError
    path = folder / name
    if os.name == 'nt' and path.is_reserved():
        raise ValueError
    raw = integrity.read_reference(path, store._MAX_BYTES, stable=True)
    if b'\x00' in raw:
        raise ValueError
    raw.decode('utf-8')
    return dict(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))


def _identity(path):
    return hashlib.sha256(os.fsencode(os.path.normcase(os.path.abspath(path)))).hexdigest()


def _report(data, origin, revision, refs, undo, rows, *, source=None):
    counts = Counter(row['change'] for row in rows)
    state = 'conflict' if counts['conflict'] else 'unchanged' if counts['unchanged'] == len(rows) else 'ready'
    operation = 'undo' if source is None else 'apply'
    report = dict(operation=operation, state=state, revision=revision, count=len(refs),
                  counts={k: counts[k] for k in ('added', 'changed', 'unchanged', 'conflict', 'restored', 'removed')},
                  rows=rows, review=None)
    if state == 'ready':
        binding = ['reference-review/1', _identity(data), origin, refs, undo, source, report]
        report['review'] = store._digest(json.dumps(binding, sort_keys=True))
    return report


def _pack(data, path):
    digest, entries = _manifest(path)
    targets = []
    for item in entries:
        try:
            owner, suffix = store._split(item['url'])
            targets.append((owner, store._path_key(suffix)))
        except ValueError:
            targets.append(None)
    origin = next((target[0] for target in targets if target), None)
    if origin is None:
        raise ReferenceError('invalid_target')
    revision, refs, previous = store._load_record(store._location(data, origin))
    if revision >= 2**53 - 2:
        raise ReferenceError('revision_exhausted')
    duplicates = Counter(targets)
    additions = {key for owner, key in filter(None, targets) if owner == origin and key not in refs}
    over_limit = len(additions) + len(refs) > _LIMIT
    rows, updated, undo = [], refs.copy(), {}
    for index, (entry, target) in enumerate(zip(entries, targets), 1):
        row = dict(index=index, change='conflict')
        rows.append(row)
        if target is None:
            row['reason'] = 'invalid_target'
            continue
        owner, key = target
        if owner != origin:
            row['reason'] = 'other_origin'
            continue
        if duplicates[target] > 1:
            row['reason'] = 'duplicate_target'
            continue
        old = refs.get(key)
        row['before'] = old
        try:
            new = _source(path.parent, entry['file'])
        except (ValueError, OSError):
            row['reason'] = 'invalid_reference'
            continue
        row['after'] = new
        if 'expected_sha256' in entry and entry['expected_sha256'] != (old and old['sha256']):
            row['reason'] = 'unexpected_previous'
        elif old is None and over_limit:
            row['reason'] = 'reference_limit'
        elif new == old:
            row['change'] = 'unchanged'
        else:
            row['change'] = 'added' if old is None else 'changed'
            updated[key] = new
            undo[key] = dict(index=index, previous=old)
    report = _report(data, origin, revision, refs, previous, rows, source=[_identity(path), digest])
    return origin, report, updated, undo


def _rollback(data, url):
    try:
        origin, suffix = store._split(url)
        if suffix not in ('', '/'):
            raise ValueError
    except ValueError:
        raise ReferenceError('invalid_origin') from None
    revision, refs, undo = store._load_record(store._location(data, origin))
    if not undo:
        raise ReferenceError('undo_unavailable')
    updated, rows = refs.copy(), []
    for key, entry in sorted(undo.items(), key=lambda pair: pair[1]['index']):
        old = entry['previous']
        rows.append(dict(index=entry['index'], change='removed' if old is None else 'restored',
                         before=refs[key], after=old))
        if old is None:
            del updated[key]
        else:
            updated[key] = old
    return origin, _report(data, origin, revision, refs, undo, rows), updated, None


def _approve(report, supplied):
    if report['state'] == 'conflict':
        raise ReferenceError('pack_conflict')
    if not report['review'] or not hmac.compare_digest(report['review'], supplied):
        raise ReferenceError('review_changed')


def _run(args):
    data = _local(args.data)
    write = args.command in ('apply', 'undo')
    if write and (not args.confirm or not store._DIGEST.fullmatch(args.review)):
        raise ReferenceError('confirmation_required')
    if args.command in ('preview', 'apply'):
        build, source = _pack, _local(args.manifest)
    else:
        build, source = _rollback, args.origin
    origin, report, _, _ = build(data, source)
    if not write:
        return report
    # Reject stale approvals even before creating a new storage directory.
    _approve(report, args.review)
    with store._edit(data, origin, report['revision'], create=args.command == 'apply') as (path, revision, _):
        current, fresh, updated, undo = build(data, source)
        if current != origin or fresh['revision'] != revision:
            raise ReferenceError('revision_changed')
        _approve(fresh, args.review)
        store._save(path, revision + 1, updated, undo=undo)
    return dict(state='applied' if args.command == 'apply' else 'undone',
                revision=revision + 1, count=len(updated), counts=fresh['counts'])


def _parser() -> argparse.ArgumentParser:
    parser = store._Parser(prog='proxy-workbench reference-pack', description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('preview', 'apply', 'undo-preview', 'undo'):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument('--data', required=True, help='Same local data directory used by Desktop')
        if name in ('preview', 'apply'):
            command.add_argument('--manifest', required=True, help='Local UTF-8 manifest beside your trusted files')
        else:
            command.add_argument('--origin', required=True, help='Exact HTTP(S) origin of the last pack')
        if name in ('apply', 'undo'):
            command.add_argument('--review', required=True, help='Digest from the matching preview')
            command.add_argument('--confirm', action='store_true', help='Confirm ownership and the reviewed change')
    return parser


def main(argv=None):
    try:
        result = _run(_parser().parse_args(argv))
    except (ReferenceError, ValueError, OSError, RecursionError) as exc:
        code = str(exc) if isinstance(exc, ReferenceError) else 'unavailable'
        print(json.dumps(dict(error=code)), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 1 if result['state'] == 'conflict' else 0


if __name__ == '__main__':
    raise SystemExit(main())
