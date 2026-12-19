"""Selective Desktop rechecks for the owner's separate site and IPv6 echo."""
from __future__ import annotations

from dataclasses import dataclass
import time

from . import personal_check_ipv6 as ipv6, personal_history_family as history, proxytool as engine
from .personal import PersonalError

SIDES = ((history.ECHO_SIDE, 'echo', 'echo'), (6, 'ipv6', 'site'))


def _binding(item):
    return item['id'], item['storage'], item['revision'], item['proxy'], item['auth']


def _eligible(item, rules):
    return (item['status'] not in ('expired', 'delete_pending', 'unavailable')
            and not item['over_limit'] and not rules.match(item['proxy']))


@dataclass
class Binding:
    """Run-scoped, process-keyed tags only. Never save the addresses or the actual socket path."""
    targets: bytes
    route: bytes
    address: bytes | None = None
    path: bytes | None = None
    saved_address: bytes | None = None
    saved_path: bytes | None = None

    @classmethod
    def create(cls, run, values, item, route):
        return cls(ipv6.route_tag(run, ('targets', values, _binding(item))), route)

    def matches(self, run, address, network):
        for field, value in (('address', address), ('path', network.path)):
            if value is None:
                continue
            saved = getattr(self, 'saved_' + field)
            if saved:
                from .personal_pair_resume import _tag
                if saved != _tag(run, field, value):
                    network.changed = True
                    return False
            tag = ipv6.route_tag(run, (field, value))
            if getattr(self, field) not in (None, tag):
                network.changed = True
                return False
            setattr(self, field, tag)
        return True

    def save(self, conn, key, version, stamp):
        conn.execute("""CREATE TABLE IF NOT EXISTS private_family_binding(
            id TEXT NOT NULL, run TEXT NOT NULL, first INTEGER NOT NULL CHECK(first=0),
            targets BLOB NOT NULL, route BLOB NOT NULL, address BLOB, path BLOB,
            last_side INTEGER NOT NULL, stamp REAL NOT NULL, PRIMARY KEY(id,run),
            FOREIGN KEY(id,run,first) REFERENCES private_family_checks(id,run,version)
            ON DELETE CASCADE)""")
        conn.execute('INSERT OR REPLACE INTO private_family_binding VALUES(?,?,0,?,?,?,?,?,?)',
                     (*key, self.targets, self.route, self.address, self.path, version, stamp))


def history_and_choices(desk, items, rules, *, changes=False):
    """Rebuild opaque choices from the selected revisions. No credential or DNS lookups."""
    evidence = {}
    result = history.paired_runs(desk._db, items, evidence=evidence)
    if changes and any(run.get('site_echo') for run in result['runs']):
        result['changes'] = history.site_changes(desk._db, items, result['runs'], rules, evidence)
    choices = {}
    if rules.error or rules.invalid:
        return result, choices
    bindings = list(map(_binding, items))
    for run in result['runs']:
        if not run.get('site_echo'):
            continue
        key = run['run']
        scope = ipv6.route_tag(key, ('recheck', bindings, rules.digest, run))
        for item, row in zip(items, run['rows'], strict=True):
            proof = evidence.get((key, item['id']))
            if not proof or not row['fresh'] or not _eligible(item, rules):
                continue
            binding, verified = proof
            for version, column, side in SIDES:
                probe = row[column]
                if probe['result'] == 'missing':
                    continue
                status = probe['status']
                if status == 'passed':
                    if column == 'echo' and probe['exit_family'] not in (4, 6):
                        status = 'exit_unknown'
                    elif column not in verified:
                        status = 'network_unverified'
                    else:
                        continue
                if status == 'interrupted':
                    status = 'unconfirmed'
                token = ipv6.route_tag(key, (scope, row['position'], side, status)).hex()[:32]
                row.setdefault('recheck', {})[side] = dict(status=status, token=token)
                choices[token] = (run, item, version, binding, status)
    return result, choices


def plan(desk, items, rules, body, values):
    tokens = body['select']
    if (type(tokens) is not list or not 1 <= len(tokens) <= 2 * len(items)
            or any(type(t) is not str for t in tokens) or len(set(tokens)) != len(tokens)):
        raise PersonalError('invalid_selection')
    _, choices = history_and_choices(desk, items, rules)
    jobs = {}
    duplicate = False
    for token in tokens:
        if token not in choices:
            raise PersonalError('family_recheck_changed')
        run, item, version, binding, status = choices[token]
        if run['run'] != body['run'] or binding.targets != Binding.create(run['run'], values, item, binding.route).targets:
            raise PersonalError('family_recheck_changed')
        duplicate |= status == 'unconfirmed'
        jobs.setdefault(item['id'], (binding, set()))[1].add(version)
    if body['action'] == 'start':
        if type(body.get('confirm_unconfirmed', False)) is not bool or duplicate and not body.get('confirm_unconfirmed'):
            raise PersonalError('confirmation_required')
    return jobs, run['started'], duplicate


def current(desk, queue, item, binding, rules):
    """Revalidate after waits (DNS, vault, pacing), before handing off a selected GET."""
    with desk.lock:
        if desk.closed or desk.stop.is_set():
            return False
        current_rules = engine.load_local_denylist(desk.path.parent)
        if current_rules.error or current_rules.invalid or current_rules.digest != rules.digest:
            desk.progress['error'] = 'blocklist_changed'
            return False
        if (not 0 <= time.time() - queue.started <= history._MAX_GAP
                or binding.route != ipv6.route_tag(queue.run)):
            desk.progress['error'] = 'network_uncertain'
            return False
        if item['storage'] == 'file':
            desk._require_batch_vault(queue)
        selected, = desk._selected(dict(ids=[item['id']], expected_accesses=[[item['storage'], item['revision']]]))
        if not _eligible(selected, rules) or _binding(item) != _binding(selected):
            desk.progress['error'] = 'check_selection_changed'
            return False
        return True
