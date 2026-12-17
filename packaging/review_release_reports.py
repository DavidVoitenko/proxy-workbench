"""Read existing VirusTotal v3 file reports by SHA-256. Never send a binary."""
from __future__ import annotations

import argparse
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import stat
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from proxy_workbench import update_preflight as files


_HOST = 'www.virustotal.com'
_MAX = 4 * 1024 * 1024
_MAX_AGE = 7 * 86400
_COUNTS = ('malicious', 'suspicious', 'harmless', 'undetected')
_TYPES = ('.exe', '.zip', '.dmg', '.whl', '.tar.gz', '.AppImage', '.pkg', '.msi')


class Refused(Exception):
    """Fixed diagnostic codes only. Do not copy service responses into CI logs."""


def _lookup(digest, key):
    # No redirect, proxy from the environment, cookies, file name or upload endpoint.
    connection = http.client.HTTPSConnection(_HOST, context=ssl.create_default_context(), timeout=20)
    try:
        connection.request('GET', '/api/v3/files/' + digest,
                           headers={'x-apikey': key, 'Accept': 'application/json'})
        with connection.getresponse() as response:
            if response.status == 404:
                return None
            if response.status == 429:
                raise Refused('quota_exceeded')
            if response.status != 200:
                raise Refused('lookup_failed')
            return response.read(_MAX + 1)
    finally:
        connection.close()


def _load(directory, digest):
    path = directory / (digest + '.json')
    try:
        before = files._stamp(path)
    except FileNotFoundError:
        return None
    with files._checked_open(path, before) as stream:
        return stream.read(_MAX + 1)


def _classify(raw, digest, size, now):
    if raw is None:
        return dict(status='no_report')
    if not 0 < len(raw) <= _MAX:
        raise Refused('invalid_report')
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=files._unique)['data']
        attrs = data['attributes']
        if (data['type'] != 'file' or data['id'] != digest or attrs['sha256'] != digest
                or type(attrs['size']) is not int or attrs['size'] != size):
            raise Refused('wrong_artifact')
        when = attrs['last_analysis_date']
        counts = attrs['last_analysis_stats']
        if (type(when) is not int or not 0 < when <= now + 300 or not isinstance(counts, dict)
                or not set(_COUNTS).issubset(counts)
                or not all(type(v) is int and 0 <= v <= 10000 for v in counts.values())):
            raise Refused('invalid_report')
    except (KeyError, TypeError, RecursionError, ValueError, files.Refusal):
        raise Refused('invalid_report') from None
    if counts['malicious'] or counts['suspicious']:
        status = 'review_required'
    elif now - when > _MAX_AGE:
        status = 'stale_report'
    elif not counts['harmless'] + counts['undetected']:
        status = 'inconclusive'
    else:
        status = 'no_alert_reported'
    return dict(status=status, last_analysis_date=when,
                counts={field: counts[field] for field in _COUNTS})


def review(paths, *, reports=None, lookup=False):
    """Check all files before any network access. Recheck changes before returning."""
    if bool(lookup) == (reports is not None) or not 1 <= len(paths) <= 32:
        raise Refused('invalid_selection')
    key = None
    if lookup:
        key = os.environ.get('PWB_VT_API_KEY', '')
        if not re.fullmatch(r'[!-~]{16,256}', key) or os.environ.get('SSLKEYLOGFILE'):
            raise Refused('private_key_input_required')
    elif (str(reports).startswith(('//', '\\\\')) or reports.is_symlink() or not reports.is_dir()
          or getattr(reports.lstat(), 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise Refused('reports_directory_required')
    identities = {}
    seen = set()
    for path in paths:
        if not path.name.endswith(_TYPES) or path.name.casefold() in seen:
            raise Refused('invalid_selection')
        seen.add(path.name.casefold())
        stamp = files._stamp(path)
        with files._checked_open(path, stamp) as stream:
            digest = files._digest(stream, stamp[2])
        identities[path] = stamp, digest
    results = []
    by_hash = {}
    for index, (path, (stamp, digest)) in enumerate(identities.items(), start=1):
        files._require_unchanged(path, stamp)
        if digest not in by_hash:
            raw = _lookup(digest, key) if lookup else _load(reports, digest)
            by_hash[digest] = _classify(raw, digest, stamp[2], int(time.time()))
        results.append(dict(item=index, sha256=digest, **by_hash[digest]))
    for path, (stamp, _) in identities.items():
        files._require_unchanged(path, stamp)
    return dict(accepted=all(x['status'] == 'no_alert_reported' for x in results),
                mode='lookup' if lookup else 'offline', files=results,
                files_uploaded=False, new_scan=False, safety_guaranteed=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--reports', type=Path, help='Local directory containing SHA256.json reports')
    source.add_argument('--lookup-hashes', action='store_true',
                        help='Send SHA-256 only, with a permitted account and PWB_VT_API_KEY')
    parser.add_argument('artifacts', nargs='+', type=Path)
    args = parser.parse_args(argv)
    try:
        outcome = review(args.artifacts, reports=args.reports, lookup=args.lookup_hashes)
    except Refused as exc:
        outcome = dict(accepted=False, code=str(exc))
    except (OSError, ValueError, files.Refusal, http.client.HTTPException):
        outcome = dict(accepted=False, code='file_or_transport_error')
    print(json.dumps(outcome, sort_keys=True))
    return 0 if outcome['accepted'] else (1 if 'files' in outcome else 2)


if __name__ == '__main__':
    raise SystemExit(main())
