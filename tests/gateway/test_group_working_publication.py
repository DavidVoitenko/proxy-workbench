"""Count fresh evidence from a synthetic local publication through the CLI."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.export import events as export_events, service as exportsvc
from proxy_workbench.gateway import group_metrics as gm, group_ports
from proxy_workbench.gateway.rotation import pools
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import scope
from tests.gateway.test_group_metrics import IDS, config, group
from tests.gateway.rotation.test_pool_alerts import rows


FLAG = '--working-from-publication'
SECRET = 'SYNTHETIC-GROUP-CANARY'


def saved(key='settled', port=8901, **fields):
    attrs = dict(selection=None, pool_id='', tag='', protocol='all', country='', max_latency=0)
    return group(key, port, **{**attrs, **fields})


class PublicationCounts(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'badges'
        self.root = self.home / 'exports'
        self.now = int(time.time())
        self.enterContext(patch.object(gm, 'time', SimpleNamespace(time=lambda: self.now)))
        self.enterContext(patch.object(group_ports.gateway, 'Background', side_effect=AssertionError('listener')))
        self.items = [dict(row, checked_at=self.now - 600 + i * 30, valid_until=self.now + 1800)
                      for i, row in enumerate(rows(*([3600] * 5)))]
        self.save(saved())

    def save(self, *groups):
        (self.home / group_ports.CONFIG).write_text(json.dumps(config(*groups)), encoding='utf-8')

    def publish(self, *, age=60, run=None, selection=None):
        data = self.items if selection is None else selection
        artifact = exportsvc.write_snapshot(self.root, data, scope=scope(), now=self.now - age,
                                            run_state=run, options=exportsvc.ExportOptions(readonly=False,
                                            set_ttl_seconds=9000), extra=dict(marker=SECRET))
        exportsvc.publish(artifact, self.root, confirm=True)
        return artifact

    def clean(self, text):
        for secret in (SECRET, *IDS.values(), 'private.example.test', 'Germany secret', '203.0.113.',
                       'http://', 'vip-tag', 'pool-private', '.generation-', str(self.home)):
            self.assertNotIn(secret, text)

    def cli(self, *args, code=0):
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            actual = gm.main(['--data', str(self.home), *args])
        self.assertEqual(actual, code, log.getvalue())
        self.clean(log.getvalue())
        return json.loads(log.getvalue())

    def board(self, *extra):
        return self.cli('--format', 'dashboard', FLAG, *extra)

    def test_user_command_filters_one_publication_and_uses_oldest_actual_check(self):
        self.items[2]['country'] = 'US'
        self.items[3]['latency_ms'] = 999
        self.items[4]['proxy'] = 'socks5://203.0.113.11:8080'
        self.save(saved(country='DE', protocol='http', max_latency=110),
                  saved('held', 8902, country='US'), saved('spent', 8903, country='FR'))
        self.publish()
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'group-metrics',
                                 '--data', str(self.home), '--format', 'dashboard', FLAG],
                                capture_output=True, timeout=30, text=True, cwd=Path(__file__).resolve().parents[2])
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        self.clean(result.stdout)
        board = json.loads(result.stdout)
        self.assertEqual(board['working_source'], 'publication')
        entries = board['groups']
        row = entries[gm.pseudonym(IDS['settled'])]
        self.assertEqual((row['working'], row['working_checked_at']), (2, self.now - 600))
        self.assertEqual(entries[gm.pseudonym(IDS['held'])]['working'], 1)
        self.assertIsNone(entries[gm.pseudonym(IDS['spent'])]['working'])

    def test_manual_tag_denylist_and_keyed_pseudonyms_share_a_single_read(self):
        addresses = [entry['proxy'] for entry in self.items]
        self.save(saved(tag='vip-tag', selection=[db.endpoint_id(p) for p in addresses[:3]]),
                  saved('held', 8902))
        (self.home / 'gui-annotations.json').write_text(json.dumps(
            dict(entries={p: dict(tags=['VIP-TAG']) for p in [*addresses[:2], addresses[3]]})))
        (self.home / 'denylist.txt').write_text(addresses[0])
        self.publish()
        key = self.home / 'test.key'
        with patch.object(gm, 'read_snapshot', wraps=gm.read_snapshot) as read, \
                patch.object(export_events, '_verify_files', wraps=export_events._verify_files) as verify, \
                patch('socket.socket', side_effect=AssertionError('network')):
            board = self.board('--key-file', str(key))
        read.assert_called_once()
        verify.assert_called_once()
        name = gm.pseudonym(IDS['settled'], key.read_bytes())
        self.assertNotIn(gm.pseudonym(IDS['settled']), board['groups'])
        self.assertEqual((board['groups'][name]['assigned'], board['groups'][name]['working']), (3, 1))
        self.assertEqual(board['groups'][name]['working_checked_at'], self.now - 570)

    def test_pools_require_active_members_and_the_same_publication_scope(self):
        self.save(saved(pool_id='pool-private'))
        self.publish()
        self.assertIsNone(next(iter(self.board()['groups'].values()))['working'])
        self.assertFalse((self.home / db.DB_FILENAME).exists())
        conn, _ = db.open_db(self.home / db.DB_FILENAME)
        with closing(conn):
            store = pools.PoolStore(conn)
            store.create('pool-private', collection_id=db.PUBLIC_COLLECTION_ID, profile_id='prof-1',
                         profile_revision=1, desired=1, minimum=0, reserve=1)
            for record, state in zip(self.items, ('active', 'reserve')):
                endpoint = db.upsert_endpoint(conn, record['proxy'])
                db.add_member(conn, db.PUBLIC_COLLECTION_ID, endpoint)
                store.add_member('pool-private', endpoint, state, now=self.now)
            self.assertIsNone(next(iter(self.board()['groups'].values()))['working'])
            artifact = exportsvc.write_snapshot(self.root, self.items, now=self.now,
                scope=exportsvc.ExportScope(core.Scope(db.PUBLIC_COLLECTION_ID, 'prof-1', 1)),
                options=exportsvc.ExportOptions(readonly=False))
            exportsvc.publish(artifact, self.root, confirm=True)
            self.assertEqual(next(iter(self.board()['groups'].values()))['working'], 1)

    def test_expired_future_failed_unmeasured_and_old_rows_never_count(self):
        self.items[0]['valid_until'] = self.now
        self.items[1]['checked_at'] = self.now + 1
        self.items[2]['is_working'] = False
        self.items[3]['valid_until'] = None
        self.items[4]['checked_at'] = self.now - 800
        self.publish()
        self.assertIsNone(next(iter(self.board('--working-max-age', '700')['groups'].values()))['working'])
        self.assertEqual(next(iter(self.board()['groups'].values()))['working'], 1)

    def test_normal_export_is_usable_and_republication_cannot_renew_old_checks(self):
        records = [web_support.measurement(f'http://192.0.2.{i}:8080', now=self.now, age=120)
                   for i in range(1, 4)]
        home = web_support.build_data(records, now=self.now, publish=False, case=self)
        (home / group_ports.CONFIG).write_text(json.dumps(config(saved())), encoding='utf-8')
        with closing(proxytool.open_db(home / db.DB_FILENAME)) as conn:
            web_support.support.add_candidates(conn, [record['proxy'] for record in records])
            proxytool.export(conn, web_support.profile_id(), home / 'exports',
                             collection_id=db.PUBLIC_COLLECTION_ID)
        self.home = home
        self.now = int(time.time()) + 1
        self.assertEqual(next(iter(self.board()['groups'].values()))['working'], 3)
        self.assertIsNone(next(iter(self.board('--working-max-age', '60')['groups'].values()))['working'])

    def test_inconsistent_rows_and_scope_mismatches_cannot_inflate_a_badge(self):
        self.items[0]['successes'] = 0
        self.items[1]['error'] = SECRET
        self.items[2]['profile_id'] = 'another'
        self.items[3]['admitted'] = False
        self.publish()
        self.assertEqual(next(iter(self.board()['groups'].values()))['working'], 1)

    def test_stale_corrupt_partial_or_withdrawn_snapshot_revokes_green_badge(self):
        def generate(expected):
            self.cli('--badges', str(self.out), FLAG)
            board = json.loads((self.out / gm.DASHBOARD_FILE).read_text())
            self.clean(json.dumps(board))
            item, = board['groups'].values()
            self.assertEqual(item['working'], expected)
            badge = json.loads(next((self.out / gm.SHIELDS_DIR).glob('*.json')).read_text())
            self.clean(json.dumps(badge))
            self.assertEqual(' working' in badge['message'], expected is not None)

        generate(None)
        artifact = self.publish()
        generate(5)
        (artifact.directory / 'proxies.txt').write_text('tampered')
        generate(None)
        self.publish(age=3601)
        generate(None)
        self.assertEqual(self.board()['working_dropped']['stale'], 1)
        self.publish(run=dict(expires_at=self.now))
        generate(None)
        self.publish(run=dict(state='partial'))
        generate(None)
        self.assertEqual(self.board()['working_dropped']['rejected'], 1)
        self.publish()
        original = export_events._pointer
        with patch.object(export_events, '_pointer', side_effect=[original(self.root), None]):
            generate(None)
        (self.root / exportsvc.POINTER_NAME).write_text('{')
        generate(None)

    def test_opt_in_and_explicit_file_are_mutually_exclusive(self):
        self.publish()
        with patch.object(export_events, '_pointer', side_effect=AssertionError('unexpected publication read')):
            self.assertEqual(self.cli('--format', 'dashboard')['working_source'], 'none')
            for args in ((FLAG,), ('--format', 'json', FLAG), ('--format', 'dashboard', FLAG, '--working', 'file')):
                self.assertEqual(self.cli(*args, code=2), {'error': 'invalid_arguments'})
