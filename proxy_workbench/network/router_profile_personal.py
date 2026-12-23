"""Read the current checks of an exact, password-free personal selection."""
from __future__ import annotations

from contextlib import closing
import os
import sqlite3

from proxy_workbench.base import local_files as corporate_bundle, secrets
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.vpn import distribution as vpn_distribution
from .router_profile import MAX_SELECTION, _clash_entry, _prepare, _review
from .router_profile_home import _scores, check_row
from proxy_workbench.vpn.exits import Exit, Source, VpnError
from proxy_workbench.vpn.personal import _selection


def clash_candidates(raw):
    rows = _review(raw)['proxies']
    if len(rows) > MAX_SELECTION:
        raise VpnError('invalid_limit')
    entries = []
    for row in rows:
        entry = _clash_entry(row)
        # Workbench tags bind both the original login and protocol. A profile
        # can omit credentials or encode SOCKS5h as SOCKS5. Reject both cases
        # even if a different anonymous access matches the visible address.
        if entry.username is not None or row['name'] != 'exit-' + Exit(entry, Source.IMPORT).id:
            raise VpnError('personal_selection_unavailable')
        entries.append(entry)
    return entries, [row['name'] for row in rows]


def prepare_clash(args, raw, tags, results):
    ranking, profile, deadline = _scores(results)
    priority = [tags[i] for i in ranking]
    output, report = _prepare(raw, args.max_exits, args.max_bytes, False, priority=priority)
    count = report['exits']
    # As in the original profile, the selector is in canonical tag order.
    omitted = sorted(ranking[count:])
    report.update(target='openclash', nodes_only=False, rules_exported=True, policy_omissions=[],
                  included_positions=sorted(ranking[:count]), omitted_positions=omitted, omitted=len(omitted),
                  limit_reason=('count' if count == args.max_exits else 'bytes') if omitted else None)
    return output, report, profile, deadline


def _selected(desk, db, endpoints):
    # A URI without a login cannot identify a particular account on a
    # shared endpoint. Never guess, even when only one account passed.
    keys = []
    for endpoint in endpoints:
        matches = db.execute("""SELECT a.id FROM endpoints e JOIN accesses a ON a.endpoint_id=e.id
                                WHERE e.canonical=? LIMIT 2""", (endpoint,)).fetchall()
        if len(matches) != 1:
            raise VpnError('personal_selection_unavailable')
        keys.append(matches[0][0])
    items = {item['id']: item for item in desk._items(access_ids=keys)}
    rules = proxytool.load_local_denylist(desk.path.parent)
    if rules.error:
        raise VpnError('personal_checks_unavailable')
    store = secrets.AccessStore(db, None)  # Metadata only. No vault or password resolution.
    identities, results = [], []
    for key, endpoint in zip(keys, endpoints, strict=True):
        item = items.get(key)
        if (not item or item['proxy'] != endpoint or item['auth'] or item['status'] != 'passed'
                or item['over_limit'] or rules.match(endpoint)):
            raise VpnError('personal_selection_unavailable')
        access = desk._access(store, item)
        history = item['history'] or {}
        if (history.get('revision') != item['revision'] or history.get('quarantined') is not False
                or (access.rotated_at is not None and item['checked_at'] < access.rotated_at)):
            raise VpnError('personal_selection_unavailable')
        identities.append(dict(id=key, revision=item['revision'], storage='system'))
        results.append(check_row(item, strict=True))
    return _selection(identities), results


def snapshot(path, endpoints):
    """Use one short read transaction per snapshot. Never create or migrate a database."""
    try:
        path = corporate_bundle.local_path(path)
        if path.name != personal.PRIVATE_DB:
            raise VpnError('personal_checks_unavailable')
        vpn_distribution._safe(path.parent.lstat(), directory=True)
        for suffix in ('-wal', '-shm', '-journal'):
            adjacent = path.with_name(path.name + suffix)
            if os.path.lexists(adjacent):
                vpn_distribution._safe(adjacent.lstat())
        denylist = path.with_name('denylist.txt')
        if os.path.lexists(denylist):
            vpn_distribution._safe(denylist.lstat(), private=False)
        with vpn_distribution._read(path) as (_, info), closing(
                personal.PersonalDesk(path.parent, system_vault_factory=lambda: None)) as desk:
            db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=1)
            desk._db['system'] = db  # _items uses this connection. The desk closes it.
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('PRAGMA query_only=ON')
            db.execute('BEGIN')
            if (db.execute('PRAGMA application_id').fetchone()[0] != personal.APP_ID
                    or db.execute('PRAGMA user_version').fetchone()[0] != 1):
                raise VpnError('personal_checks_unavailable')
            identities, results = _selected(desk, db, endpoints)
            return (info.st_dev, info.st_ino, identities), results
    except VpnError:
        raise
    except (sqlite3.Error, OSError, personal.PersonalError, secrets.SecretError, ValueError,
            TypeError, KeyError, IndexError, AttributeError, RecursionError, OverflowError):
        raise VpnError('personal_checks_unavailable') from None
