"""Preview completed publications or explicitly post counts to a loopback webhook."""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
import time

from . import exportsvc
from .maintenance import exclusive_lock


WEBHOOK_ENV = 'PROXY_WORKBENCH_EXPORT_WEBHOOK'
JOURNAL = 'export-events.sqlite3'
LOCK = 'export-events.lock'
POLL_SECONDS = 3
TIMEOUT = 5
# A fixed origin and a restricted origin-form request target. No URL join,
# credentials, arbitrary authority, encoded separators or ambiguous whitespace.
_LOCAL_URL = re.compile(
    r'http://127\.0\.0\.1:([1-9][0-9]{0,4})'
    r'((?:/[a-zA-Z0-9._~-]+)+/?(?:\?[a-zA-Z0-9._~-]+=[a-zA-Z0-9._~-]+(?:&[a-zA-Z0-9._~-]+=[a-zA-Z0-9._~-]+)*)?)')
_FINISHED = {'complete', 'want_reached', 'want_short_endpoint', 'want_short_ip', 'want_short_exit',
             'want_unreachable_endpoint', 'want_unreachable_ip', 'want_unreachable_exit'}


def _endpoint(value):
    match = _LOCAL_URL.fullmatch(value) if value and len(value) <= 2048 else None
    if not match or int(match[1]) > 65535 or set(match[2].partition('?')[0].split('/')) & {'.', '..'}:
        return None
    return int(match[1]), match[2]


def _pointer(root):
    if root.is_symlink() or (root / 'generations').is_symlink():
        raise ValueError
    try:
        pointer = exportsvc._report_json(root / exportsvc.POINTER_NAME)
    except FileNotFoundError:
        return None
    if (not isinstance(pointer, dict) or pointer.get('kind') != 'published'
            or not exportsvc.valid_generation_name(pointer.get('generation')) or len(pointer['generation']) > 128):
        raise ValueError
    return pointer


def _status(root, pointer):
    """Return the generation folder and its status, which must match the pointer."""
    folder = root / 'generations' / pointer['generation']
    if folder.is_symlink():
        raise ValueError
    status = exportsvc._report_json(folder / 'status.json')
    if (not isinstance(status, dict) or type(status.get('schema_version')) is not int
            or status['schema_version'] not in exportsvc.SUPPORTED_SCHEMA_VERSIONS
            or type(status.get('exported')) is not int or not 0 <= status['exported'] < 2**53
            or type(status.get('published_at')) not in (int, float) or not 0 < status['published_at'] < 8.64e12
            or any(status.get(k) != pointer.get(k) for k in
                   ('generation', 'kind', 'state', 'published_at', 'expires_at', 'schema_version', 'manifest'))):
        raise ValueError
    return folder, status


def _verify_files(folder, status):
    """Check every manifest file's type, size and checksum. Raise ValueError on a mismatch."""
    # Hash in bounded blocks, only once per new publication. A malformed
    # manifest must not turn a filename into an arbitrary path to read.
    manifest = status['manifest']
    allowed = exportsvc._REPORT_FILES
    if not isinstance(manifest, dict) or not allowed <= manifest.keys() <= allowed | {'singbox.json'}:
        raise ValueError
    for name, entry in manifest.items():
        path = folder / name
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or not isinstance(entry, dict)
                or type(entry.get('bytes')) is not int or info.st_size != entry['bytes']):
            raise ValueError
        with path.open('rb') as handle:
            if name == 'proxies.txt':
                # status.json is outside its own manifest. Check exported
                # against the exact bytes being hashed, one address per line.
                digest = hashlib.sha256()
                lines, at_start = 0, True
                while block := handle.read(256 * 1024):
                    if (at_start and block.startswith(b'\n')) or b'\n\n' in block:
                        raise ValueError
                    digest.update(block)
                    lines += block.count(b'\n')
                    at_start = block.endswith(b'\n')
                if not at_start or lines != status['exported']:
                    raise ValueError
            else:
                digest = hashlib.file_digest(handle, 'sha256')
            if digest.hexdigest() != entry.get('sha256'):
                raise ValueError


def _event(root, pointer):
    """Read only fixed fields of a committed generation. Never read legacy root files."""
    folder, status = _status(root, pointer)
    reason = status.get('stop_reason')
    if (status['state'] not in ('complete', 'partial', 'empty') or reason not in _FINISHED
            or status.get('selection_requested') != 0):
        return None
    counts = {name: status.get(name) for name in ('checked', 'passed', 'exported', 'scope_candidates')}
    at = status['published_at']
    if (any(type(v) is not int or not 0 <= v < 2**53 for v in counts.values())
            or counts['passed'] > counts['checked']):
        raise ValueError
    if reason != 'want_reached' and counts['checked'] < counts['scope_candidates']:
        return None
    _verify_files(folder, status)
    return dict(published_at=at, **counts)


def _post(endpoint, event, key):
    # HTTPConnection ignores ambient proxy settings and never follows a redirect.
    # Do not log request/response data or exceptions: the path can be secret.
    port, target = endpoint
    with closing(HTTPConnection('127.0.0.1', port, timeout=TIMEOUT)) as connection:
        connection.set_debuglevel(0)
        connection.request('POST', target, body=json.dumps(event).encode('ascii'),
                           headers={'Content-Type': 'application/json', 'Idempotency-Key': key,
                                    'Connection': 'close'})
        with connection.getresponse() as response:
            return response.status


def _log(result, **fields):
    print(json.dumps(dict(result=result, **fields)), flush=True)


def _deliver(db, root, pointer, event, endpoint, key):
    for attempt in range(1, 4):
        if _pointer(root) != pointer:
            _log('superseded')
            return 0
        try:
            status = _post(endpoint, event, key)
        except (HTTPException, OSError):
            status = 0
        success = 200 <= status < 300
        now = int(time.time())
        with db:
            db.execute('INSERT OR REPLACE INTO delivery VALUES(?,?,?,?,?,?)',
                       (key, event['published_at'], now, attempt, status, now if success else None))
        if success:
            _log('delivered', status=status, attempt=attempt)
            return 0
        if status == 429 or (status and status < 500) or attempt == 3:
            _log('rate_limited' if status == 429 else 'delivery_failed', status=status, attempt=attempt)
            return 1
        _log('retry', status=status, attempt=attempt)
        time.sleep(attempt)
    return 1


def _watch(root, once, db=None, endpoint=None):
    seen = None
    while True:
        pointer = _pointer(root)
        if pointer is None:
            if once:
                _log('no_publication')
        elif pointer['generation'] != seen:
            seen = pointer['generation']
            key = hashlib.sha256(seen.encode('ascii')).hexdigest()
            if db is not None and db.execute(
                    'SELECT 1 FROM delivery WHERE event_id=? AND delivered_at IS NOT NULL', (key,)).fetchone():
                _log('already_delivered')
            else:
                event = _event(root, pointer)
                if event is None:
                    _log('incomplete')
                elif db is None:
                    _log('preview', event=event)
                elif _deliver(db, root, pointer, event, endpoint, key):
                    return 1
        if once:
            return 0
        time.sleep(POLL_SECONDS)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Even an accidental --url argument must not get echoed to stderr.
        super().error('Invalid arguments. Use --help. Never put the webhook URL on the command line.')


def main(argv=None):
    parser = _Parser(prog='python -m proxy_workbench.export_events', description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', type=Path, required=True, help='existing Workbench data directory')
    parser.add_argument('--once', action='store_true', help='inspect the current publication once and exit')
    parser.add_argument('--send', action='store_true', help=f'opt in to local delivery using {WEBHOOK_ENV}')
    args = parser.parse_args(argv)
    root = args.data / 'exports'
    try:
        if not args.data.is_dir():
            raise ValueError
        if not args.send:
            return _watch(root, args.once)
        endpoint = _endpoint(os.environ.get(WEBHOOK_ENV))
        if endpoint is None:
            _log('invalid_webhook')
            return 2
        journal, lock = args.data / JOURNAL, args.data / LOCK
        if journal.is_symlink() or lock.is_symlink():
            raise ValueError
        with exclusive_lock(lock), closing(sqlite3.connect(journal)) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS delivery(
                event_id TEXT PRIMARY KEY, published_at REAL, attempted_at INTEGER,
                attempt INTEGER, http_status INTEGER, delivered_at INTEGER)''')
            return _watch(root, args.once, db, endpoint)
    except KeyboardInterrupt:
        return 130
    except (OSError, sqlite3.Error, RuntimeError, ValueError, TypeError, KeyError, OverflowError):
        _log('local_state_error')
        return 2


if __name__ == '__main__':
    sys.exit(main())
