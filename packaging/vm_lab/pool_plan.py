"""Prepare synthetic pool transitions offline. No controller or network on the host."""
import base64
from contextlib import closing
import hashlib
import json
from pathlib import Path
import tempfile
import time

from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.controller import UpdateStatus
from proxy_workbench.vpn.personal import MAX_AGE, PersonalPool
from proxy_workbench.vpn.pool_update import PoolStopRequired, refresh
from tests.support.offline_guard import offline_network


def _live_members(exits, password):
    """Only the currently approved set, without a clock advance or future decision."""
    initial = vpn_core.render_provider(exits).to_bytes()
    members = json.loads(initial)['proxies']
    if (len(members) != 2 or [row['port'] for row in members] != [19881, 19882] or
            any(row['server'] != '127.0.0.1' or row['type'] != 'http' for row in members)):
        raise ValueError('unexpected_pool_members')
    # One immutable line per member lets the guest remove an observed failed
    # endpoint without interpreting or editing a credential.
    records = ''.join(f"{row['port']} {row['name']} {json.dumps(row, separators=(',', ':'))}\n"
                      for row in members).encode()
    pins = ''.join(f'{hashlib.sha256(raw).hexdigest()}  {name}\n'
                   for name, raw in (('approved.json', initial), ('approved-members', records)))
    return {'pool-before.json': initial, 'approved-members': records, 'initial-pins': pins.encode(),
            'pool-before.names': '\n'.join(row['name'] for row in members).encode(),
            'basic': base64.b64encode(('fixture:' + password).encode())}


def plan(password, *, live=False):
    """Stage the approved set alone for live observation, or replay expiry offline."""
    snapshots = []

    class Recorder:
        def replace(self, exits):
            snapshots.append(vpn_core.render_provider(exits).to_bytes())
            return UpdateStatus.APPLIED

    with (offline_network() as problems, tempfile.TemporaryDirectory() as home,
          closing(personal.PersonalDesk(Path(home), system_vault_factory=lambda: None)) as desk):
        ports = (19881, 19882, 19883)
        text = '\n'.join(f'http://fixture:{password}@127.0.0.1:{port}' for port in ports)
        ticket = desk.handle('preview', dict(text=text))['ticket']
        rows = desk.handle('import', dict(ticket=ticket, storage='session'))['items']
        entries = sorted(rows, key=lambda row: row['proxy'])
        now = time.time()
        pool = PersonalPool(desk, clock=lambda: now)
        db = desk._db['session']
        with desk.lock, db:
            for row, age in zip(entries, (120, 60, 0), strict=True):
                at = now - age
                if not personal_history.record(db, row['id'], row['revision'], 'https://service.invalid/ready',
                                               'passed', 10, at):
                    raise ValueError('pool_fixture_failed')
                db.execute("UPDATE personal SET checked_at=?,status='passed' WHERE id=?", (at, row['id']))
        pool.approve([{k: row[k] for k in ('id', 'revision', 'storage')} for row in entries[:2]], confirm=True)
        if live:
            files = _live_members(pool.resolve(), password)
            pool.revoke()
            if problems:
                raise ValueError('unexpected_network')
            return files
        recorder = Recorder()
        refresh(pool, recorder)
        now += MAX_AGE - 90
        refresh(pool, recorder)
        now += 60
        try:
            refresh(pool, recorder)
        except PoolStopRequired:
            if pool._approved or problems or len(snapshots) != 2:
                raise ValueError('pool_not_revoked') from None
        else:
            raise ValueError('pool_stop_missing')

    files = {'pool-decision': b'pool_stop_required', 'basic': base64.b64encode(('fixture:' + password).encode())}
    for stage, raw, expected in zip(('before', 'after'), snapshots, (ports[:2], ports[1:2]), strict=True):
        proxies = json.loads(raw)['proxies']
        if (tuple(row['port'] for row in proxies) != expected or
                any(row['server'] != '127.0.0.1' or row['type'] != 'http' for row in proxies)):
            raise ValueError('unexpected_pool_members')
        files[f'pool-{stage}.json'] = raw
        files[f'pool-{stage}.names'] = '\n'.join(row['name'] for row in proxies).encode()
    return files
