"""Prepare synthetic pool transitions offline. No controller or network on the host."""
import base64
from contextlib import closing
import json
from pathlib import Path
import tempfile
import time

from proxy_workbench import personal, personal_history, vpn_core
from proxy_workbench.vpn_controller import UpdateStatus
from proxy_workbench.vpn_personal import MAX_AGE, PersonalPool
from proxy_workbench.vpn_pool_update import PoolStopRequired, refresh
from tests.offline_guard import offline_network


def plan(password):
    """Record the exact two provider files and require a stop on final expiry."""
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
