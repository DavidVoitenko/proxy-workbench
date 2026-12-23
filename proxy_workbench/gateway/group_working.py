"""Count recently verified addresses using the same membership rules as group ports."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path

from proxy_workbench.web.api import server as api
from proxy_workbench.base import admission as core, route_policy
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.export import events as export_events, service as exportsvc
from proxy_workbench.proxies.checks.geography import geoip
from . import group_ports
from proxy_workbench.proxies.checks import engine as proxytool


class _Publication:
    """One verified set shared by all groups, including the country index."""

    def __init__(self, status, rows, now):
        self.key = status['generation']
        self.revision = 1
        # read() verified the pointer, manifest and exact ranked bytes before
        # constructing this view. Keep the full scope and target descriptors.
        self.view = api._ExportView(rows, rows, dict(status, reader_state='ok'), now, status['expires_at'])
        self.now = now

    def _timed_view(self):
        return self.view, self.now


def _fresh_rows(folder, status, now, max_age):
    raw = (folder / 'ranked.json').read_bytes()
    # Check the precise bytes being parsed even if the file changed during verification.
    if hashlib.sha256(raw).hexdigest() != status['manifest']['ranked.json']['sha256']:
        raise ValueError
    rows = exportsvc._summary_records(raw)
    if rows is None:
        rows = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
    if not isinstance(rows, list) or len(rows) != status['exported']:
        raise ValueError
    parsed = exportsvc.status_from_dict(status)
    policy = replace(parsed.policy, allow_missing_identity=True, backfill_legacy_ttl=False)
    scope = core.Scope(*group_ports._scope(status), network_id=status.get('network_id', 'default'))
    access = core.Access(proxytool.PUBLIC_ACCESS_ID, 1)
    result = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError
        checked = core._number(row.get('checked_at'))
        if (checked is None or not 0 <= now - checked <= max_age or checked > status['published_at']
                or row.get('is_working', True) is not True or row.get('admitted', True) is not True
                or row.get('admission_reason') not in (None, 'OK')
                or row.get('successes') == 0
                or row.get('ttl_backfilled') or not core.admit(row, scope, access, policy, now).admitted):
            continue
        if not isinstance(row.get('proxy'), str) or proxytool.normalize_custom(row['proxy']) != row['proxy']:
            raise ValueError
        result.append(api.public_row(row, now))
    return result


def read(data, groups, now, max_age, *, deadlines=None):
    """Return pseudonymous readings and a drop reason for a rejected publication."""
    if not groups:
        return {}, None
    data = Path(data)
    root = data / 'exports'
    try:
        pointer = export_events._pointer(root)
        if pointer is None:
            return {}, 'rejected'
        folder, status = export_events._status(root, pointer)
        if (status['state'] != 'complete' or status['complete'] is not True or status.get('stale')
                or status.get('selection_requested') != 0
                or any(status[key] != pointer[key] for key in
                       ('collection_id', 'profile_id', 'profile_revision', 'scope_digest'))
                or status['profile'] != status['profile_id']):
            return {}, 'rejected'
        if (not 0 <= now - status['published_at'] <= max_age
                or not core._number(status.get('expires_at')) or now >= status['expires_at']):
            return {}, 'stale'
        export_events._verify_files(folder, status)
        if (data / 'denylist.txt').is_symlink():
            return {}, 'rejected'
        rows = _fresh_rows(folder, status, now, max_age)
        if deadlines is not None and rows:
            deadlines.append(min(row['valid_until'] for row in rows))
        publication = _Publication(status, rows, now)
        scope = group_ports._scope(status)
        ports = frozenset(group['port'] for group in groups.values())
        target_index = None
        if any(group.get('target_id') for group in groups.values()):
            from . import group_targets
            target_index = group_targets.TargetIndex(data)
        readings = {}
        for name, group in groups.items():
            if ((group['tag'] and (data / 'gui-annotations.json').is_symlink())
                    or (group['pool_id'] and (data / db.DB_FILENAME).is_symlink())):
                continue
            filters = dict(protocol=group['protocol'], countries=geoip.parse_countries(group['country']),
                           max_latency=group['max_latency'])
            pool = group_ports._GroupPool(data, group=group, exports=publication, scope=scope,
                                          filters=filters, reserved_ports=lambda: ports,
                                          target_index=target_index)
            pool.refresh()
            # A missing match is not evidence that a proxy failed its check.
            if pool.rows:
                readings[name] = (len(pool.index), int(min(row['checked_at'] for row in pool.rows)))
        if export_events._pointer(root) != pointer:
            return {}, 'rejected'
        return readings, None
    except (*group_ports._READ_ERRORS, exportsvc.ExportError):
        return {}, 'rejected'
