"""One-hour Desktop remainders for the owner's pinned site and separate IPv6 echo."""
from __future__ import annotations

from collections import defaultdict
import hashlib
import re
import time

from . import local_network, personal_check_ipv6 as ipv6, personal_history_family as history
from . import personal_pair_recheck as retry, personal_recovery as recovery
from .personal import PersonalError


def _tag(run, *values):
    # Salt each comparison separately per run. Do not retain the URL, IPs or socket path.
    return hashlib.sha256(repr((run, values)).encode()).digest()


def _scope(desk, items, run, started, values):
    ids = [row['id'] for row in items]
    records = {storage: dict(recovery._bindings(desk._db[storage], bytes.fromhex(run), ids))
               for storage in {row['storage'] for row in items}}
    identities = [(retry._binding(row), records[row['storage']].get(row['id'])) for row in items]
    routes = local_network.route_addresses()
    # With no discoverable route, even an identical empty set cannot prove continuity
    # across a restart. In this case only the original process can match the queue.
    return _tag(run, started, values, identities, routes or ipv6.route_tag(run, ()))


def start(desk, queue, items):
    """Persist the entire ordered selection before even the first DNS lookup."""
    scope = _scope(desk, items, queue.run, queue.started, queue.targets)
    for storage in {row['storage'] for row in items}:
        conn = desk._db[storage]
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute("""CREATE TABLE IF NOT EXISTS private_family_resume(
                id TEXT NOT NULL REFERENCES personal(id) ON DELETE CASCADE,
                revision INTEGER NOT NULL, run TEXT NOT NULL, started REAL NOT NULL, code TEXT NOT NULL,
                position INTEGER NOT NULL, total INTEGER NOT NULL, scope BLOB NOT NULL,
                recorded INTEGER NOT NULL DEFAULT 0, snapshot BLOB, address BLOB, path BLOB,
                retry_at REAL, PRIMARY KEY(id,run))""")
            conn.execute('DELETE FROM private_family_resume WHERE started<?', (queue.started - history._MAX_GAP,))
            for position, row in enumerate(items, 1):
                if row['storage'] != storage:
                    continue
                conn.execute("""INSERT INTO private_family_resume(id,revision,run,started,code,position,total,scope)
                                VALUES(?,?,?,?,?,?,?,?)""",
                             (row['id'], row['revision'], queue.run, queue.started, queue.code, position,
                              len(items), scope))
                conn.execute("""DELETE FROM private_family_resume WHERE id=? AND run IN
                                (SELECT run FROM private_family_resume WHERE id=?
                                 ORDER BY started DESC,run LIMIT -1 OFFSET 8)""", (row['id'], row['id']))


def _snapshot(conn, key, address, path):
    sides = [tuple(row) for row in conn.execute(
        """SELECT c.version,c.revision,c.started,c.code,c.stamp,c.status,c.ms,c.size,e.family,e.route
           FROM private_family_checks c JOIN private_family_echo e USING(id,run,version)
           WHERE c.id=? AND c.run=? ORDER BY c.version""", key)]
    return len(sides), _tag(key[1], key[0], address, path, sides), sides


def record(conn, key, address, path, proof, resumed):
    """Called in the same transaction as the reservation or final observation."""
    if not recovery._has(conn, 'private_family_resume'):
        return
    row = conn.execute('SELECT address,path FROM private_family_resume WHERE id=? AND run=?', key).fetchone()
    if not row:
        return
    address_tag = row[0] or (_tag(key[1], 'address', address) if address else None)
    path_tag = row[1] or (_tag(key[1], 'path', path) if path else None)
    if resumed and proof and row[1] == _tag(key[1], 'path', path):
        # The retained echo had verified socket evidence, and this new socket just
        # matched it. Rebind only that proof, leaving all observation fields intact.
        conn.execute("""UPDATE private_family_echo SET route=? WHERE id=? AND run=?
                        AND version=0 AND length(route)=32""", (proof, *key))
    count, snapshot, _ = _snapshot(conn, key, address_tag, path_tag)
    conn.execute("""UPDATE private_family_resume SET recorded=?,snapshot=?,address=?,path=?
                    WHERE id=? AND run=?""", (count, snapshot, address_tag, path_tag, *key))


def pending(desk, items):
    """List complete selections in open stores. No vault reads, DNS or target lookups."""
    current = {(row['storage'], row['id'], row['revision']) for row in items}
    groups = defaultdict(list)
    now = time.time()
    for storage, conn in desk._db.items():
        if not recovery._has(conn, 'private_family_resume'):
            continue
        for row in conn.execute('SELECT * FROM private_family_resume WHERE started BETWEEN ? AND ?',
                                (now - history._MAX_GAP, now)):
            if (storage, row['id'], row['revision']) in current:
                groups[row['run']].append((storage, row))
    plans = []
    for run, rows in groups.items():
        rows.sort(key=lambda pair: pair[1]['position'])
        first = rows[0][1]
        if (not re.fullmatch('[a-f0-9]{32}', run) or not re.fullmatch('[a-f0-9]{12}', first['code'])
                or any(row['position'] != pos or row['total'] != len(rows) or row['recorded'] not in (0, 1, 2)
                       or any(row[k] != first[k] for k in ('started', 'code', 'scope'))
                       for pos, (_, row) in enumerate(rows, 1))):
            continue
        missing = [dict(position=row['position'], side=side)
                   for _, row in rows for _, _, side in retry.SIDES[row['recorded']:]]
        if not missing:
            continue
        selection = dict(ids=[row['id'] for _, row in rows],
                         expected_accesses=[[storage, row['revision']] for storage, row in rows])
        token = ipv6.route_tag(run, ('resume', [(storage, tuple(row)) for storage, row in rows])).hex()[:32]
        plan = dict(run=run, code=first['code'], started=first['started'], missing=missing,
                    token=token, selection=selection)
        delay = max(row['retry_at'] or 0 for _, row in rows)
        if delay > now:
            plan['retry_at'] = delay
        plans.append(plan)
    return sorted(plans, key=lambda plan: plan['started'], reverse=True)


def plan(desk, items, rules, body, values):
    """Verify all original rows, including completed rows and rows never reached."""
    saved = next((p for p in pending(desk, items) if p['token'] == body['resume'] and p['run'] == body['run']), None)
    if not saved or any(body[k] != value for k, value in saved['selection'].items()):
        raise PersonalError('family_recheck_changed')
    if 'retry_at' in saved:
        error = PersonalError('check_cooldown')
        error.retry_at = saved['retry_at']
        raise error
    run, started = saved['run'], saved['started']
    scope = _scope(desk, items, run, started, values)
    jobs = {}
    last = started
    for item in items:
        if not retry._eligible(item, rules):
            raise PersonalError('check_selection_changed')
        store = desk._store(item['storage'])
        recovery._require_ready(store, desk._access(store, item))
        key = item['id'], run
        row = store.conn.execute('SELECT * FROM private_family_resume WHERE id=? AND run=?', key).fetchone()
        if not row or scope != row['scope']:
            raise PersonalError('family_recheck_changed')
        if row['recorded']:
            n, snapshot, sides = _snapshot(store.conn, key, row['address'], row['path'])
            if (n != row['recorded'] or snapshot != row['snapshot']
                    or any(side[0] != expected[0] or not started <= side[4] <= time.time() or side[9] == b''
                           for side, expected in zip(sides, retry.SIDES))):
                raise PersonalError('family_recheck_changed')
            last = max(last, *(side[4] for side in sides))
        if row['recorded'] < 2:
            binding = retry.Binding.create(run, values, item, ipv6.route_tag(run))
            binding.saved_address = row['address']
            binding.saved_path = row['path']
            jobs[item['id']] = binding, {version for version, _, _ in retry.SIDES[row['recorded']:]}
    return jobs, started, last, saved['missing'], scope


def current(desk, queue, configs):
    # Revalidate the whole selection after DNS, credential lookup and pacing.
    if any(row['storage'] == 'file' for row in queue.original):
        desk._require_batch_vault(queue)
    if queue.resume_scope != _scope(desk, queue.original, queue.run, queue.started, queue.targets):
        desk.progress['error'] = 'family_recheck_changed'
        return False
    try:
        for config in configs:
            recovery.check_delay(desk, queue.original, config)
    except PersonalError as error:
        desk.progress['error'] = error.code
        if hasattr(error, 'retry_at'):
            desk.progress['retry_at'] = error.retry_at
        return False
    return True


class Network(ipv6.PairNetwork):
    """Check the resumed TCP path before any CONNECT, credentials or application write."""
    strict = True

    def __init__(self, run, binding):
        super().__init__(run)
        self.binding = binding

    def connected(self, stream):
        prior = self.observed
        super().connected(stream)
        if self.observed == prior or not self.binding.matches(self.run, None, self):
            self.changed = True
