"""Public result stability, bound to one publication and one local read snapshot."""
from contextlib import closing
import hashlib
from itertools import compress
import json
import sqlite3
from types import SimpleNamespace

from . import apiv1, db, proxytool, result_stability
from .api_page_rows import _MaskedRows


def candidates(records, status):
    """Keep one byte per position before the public projection drops identity."""
    if (status.get('reader_state') != 'ok' or status.get('kind') != 'published'
            or not status.get('generation') or status.get('legacy')):
        return b''
    network = status.get('request_profile_digest') or status.get('network_id') or 'default'
    generation = status['generation']
    collection, profile, revision = status.get('collection_id'), status.get('profile'), status.get('profile_revision')
    # The normal export strips both public access fields. References and
    # partial identities must never inherit the credential-free rating.
    return bytes(
        row.get('network_id') == network and row.get('collection_id') == collection
        and row.get('profile_id') == profile and row.get('profile_revision') == revision
        and type(row.get('profile_revision')) is int
        and row.get('generation', generation) == generation
        and row.get('last_observation_state', 'measured') == 'measured'
        and not row.get('access_ref') and row.get('credentials_state') != 'reference'
        and (('access_id' not in row and 'access_revision' not in row)
             or (row.get('access_id') == db.PUBLIC_ACCESS_ID and type(row.get('access_revision')) is int
                 and row['access_revision'] == 1))
        and type(row.get('checked_at')) in (int, float)
        and ('endpoint_id' not in row or row['endpoint_id'] == db.endpoint_id(row['proxy']))
        for row in records)


def _read(service, view, now, collections, pools):
    status = dict(view.status, published=True)
    scope = result_stability._identity(status, proxytool.PUBLIC_ACCESS)
    if scope is None:
        return set(), now
    profile, revision = scope['profile_id'], scope['profile_revision']
    conn = service.connection()
    if conn is None:
        return set(), now
    with closing(conn):
        conn.execute('BEGIN')
        if db.read_header(conn) != (db.SCHEMA_VERSION, db.APPLICATION_ID):
            return set(), now
        saved = conn.execute(
            'SELECT config, id FROM profiles WHERE id IN (?,?) AND revision=? ORDER BY id DESC LIMIT 1',
            (profile, f'{profile}@{revision}', revision)).fetchone()
        if not saved:
            return set(), now
        config = json.loads(saved[0])
        if saved[1] != profile:
            from . import jobrunner
            config, _, _ = jobrunner._scan_config(SimpleNamespace(data=service.data), config)
        if not result_stability._transfer(config) or proxytool.snapshot_network(config) != scope['network_id']:
            return set(), now
        if status.get('targets') and (
                [t['url'] for t in status['targets']] != [proxytool.public_url(t['url']) for t in config['targets']]):
            return set(), now
        status['visible'] = {row['proxy'] for row in compress(view.rows, view.stability_candidates)}
        members = result_stability.stable_addresses(
            conn, config, status, proxytool.PUBLIC_ACCESS, now, collections=collections, pools=pools)
        until = result_stability.next_boundary(conn, profile, members, now)
    # Keep the exact measurement, including its position in a mixed publication.
    return {id(row) for row in compress(view.rows, view.stability_candidates)
            if row['proxy'] in members
            and row['checked_at'] == members[row['proxy']][0]}, until


def _members(service, view, now, collections, pools):
    """One bounded entry per view. The observer compares versions on the same connection."""
    if (not view.stability_candidates or collections is not None
            and view.status.get('collection_id') not in collections):
        return set()
    version = service._progress_version.sample(service.db_path)
    key = version, apiv1.digest_of((sorted(collections or ()), sorted(pools or ())))
    with view._lock:
        cached = view.stability_cache
    if cached is not None and cached[0] == key and cached[1] <= now < cached[2]:
        return cached[3]
    try:
        members, until = _read(service, view, now, collections, pools)
    except (sqlite3.Error, ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
        return set()
    if version is not None and now < until and len(members) <= 131_072:
        with view._lock:
            view.stability_cache = key, now, until, members
    return members


def select(service, view, rows, now, collections, pools):
    """Bind the cursor and validator to every selected address, even on later pages."""
    selected = []
    order = hashlib.sha256()
    if rows:
        members = _members(service, view, now, collections, pools)
        if members:
            # A mask supports slicing by block. Sequence iteration would
            # locate every matching position afresh from the start.
            if isinstance(rows, _MaskedRows):
                rows = rows[:]
            for row in rows:
                if id(row) in members:
                    selected.append(row)
                    order.update(row['proxy'].encode('ascii') + b'\0')
    return selected, order.hexdigest()[:32]
