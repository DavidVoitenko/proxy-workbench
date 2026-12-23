"""Only saved measurements, an isolated SQLite store and inert loopback upstreams."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.gateway import quarantine as gateway_quarantine, group_ports, group_targets
from proxy_workbench.proxies.checks import engine as proxytool
from tests.gateway import test_group_ports as ports
from tests.support import web_support as ws, workbench_support as support
from tests.support.offline_guard import offline_network


PRIVATE = 'PRIVATE-canary'
CONFIG = dict(ws.PROFILE_CONFIG, attempts=1, targets=[
    dict(url=f'https://first.invalid/{PRIVATE}?key={PRIVATE}', name=PRIVATE, statuses=[200]),
    dict(url='https://second.invalid/health', name='Second', statuses=[200])])
PROFILE = ws.profile_id(CONFIG)
PASS = dict(target=0, attempt=1, ok=True, status=200)
MISS = dict(target=0, attempt=1, ok=False, status=503, error='HTTP_503')


def measured(address, target=0):
    samples = [dict(PASS if i == target else MISS, target=i) for i in (0, 1)]
    return dict(ws.measurement(address, country='DE', samples=samples), endpoint_id=db.endpoint_id(address),
                profile_id=PROFILE, is_working=True, evidence='transfer_ok')


def publish(home, rows, **changes):
    root = home / 'exports'
    targets = [dict(name=t['name'], url=proxytool.public_url(t['url'])) for t in CONFIG['targets']]
    scope = exportsvc.ExportScope(core.Scope(db.PUBLIC_COLLECTION_ID, PROFILE, 1))
    artifact = exportsvc.write_snapshot(root, rows, scope=scope, options=exportsvc.ExportOptions(readonly=False),
                                        extra=dict(dict(targets=targets, network_id='default'), **changes))
    exportsvc.publish(artifact, root, confirm=True)
    return artifact


class GroupTargetFilter(unittest.TestCase):
    upstream = ports.GroupPortTests.upstream
    request = ports.GroupPortTests.request
    save = ports.GroupPortTests.save
    action = ports.GroupPortTests.action

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(proxytool.open_db(self.home / db.DB_FILENAME)))
        self.conn.execute('INSERT INTO profiles(id, config) VALUES(?, ?)', (PROFILE, json.dumps(CONFIG)))
        self.manager = self.enterContext(closing(group_ports.GroupPorts(self.home)))
        self.a = self.upstream(b'first reply')
        self.b = self.upstream(b'second reply')
        self.artifact = publish(self.home, [measured(self.a), measured(self.b, 1)])

    def targets(self):
        result = self.manager.status()
        self.assertNotIn(PRIVATE, json.dumps(result))
        self.assertNotIn('https://', json.dumps(result))
        first, second = result['targets']
        self.assertEqual([first['label'], second['label']], ['first.invalid · #1', 'second.invalid · #2'])
        self.assertRegex(first['id'], '^[a-f0-9]{64}$')
        self.assertNotEqual(first['id'], second['id'])
        return first['id'], second['id']

    def test_real_group_ports_select_only_the_matching_target_across_publications(self):
        first, second = self.targets()
        a = self.save(name='A', target_id=first)
        self.action(a, 'start')
        b = self.save(name='B', target_id=second)
        self.action(b, 'start')
        for _ in range(2):
            self.assertTrue(self.request(a['port']).endswith(b'first reply'))
            self.assertTrue(self.request(b['port']).endswith(b'second reply'))
        publish(self.home, [measured(self.a, 1), measured(self.b)])
        self.assertEqual(self.targets(), (first, second))
        self.assertTrue(self.request(a['port']).endswith(b'second reply'))
        self.assertTrue(self.request(b['port']).endswith(b'first reply'))
        (self.home / 'denylist.txt').write_text(self.b)
        self.assertEqual(self.manager.status()['groups'][0]['available'], 0)
        self.assertIn(b' 502 ', self.request(a['port']))
        self.assertTrue(self.request(b['port']).endswith(b'first reply'))
        saved = self.manager.path.read_text()
        for value in (PRIVATE, 'https://', 'first.invalid', 'second.invalid'):
            self.assertNotIn(value, saved)

    def test_foreign_target_and_raw_text_cannot_be_saved_or_replayed_after_a_profile_edit(self):
        first, _ = self.targets()
        group = self.save(target_id=first, limit_bytes=4000)
        for value in ('0' * 64, first.upper(), CONFIG['targets'][0]['url'], PRIVATE, 0, None, [], {}):
            with self.assertRaisesRegex(group_ports.GroupPortError, '^invalid_target$'):
                self.save(target_id=value)
        changed = dict(CONFIG, targets=[dict(CONFIG['targets'][0], url='https://first.invalid/other'),
                                        CONFIG['targets'][1]])
        self.conn.execute('UPDATE profiles SET config=? WHERE id=?', (json.dumps(changed), PROFILE))
        status = self.manager.status()
        self.assertNotIn(first, [item['id'] for item in status['targets']])
        self.assertEqual(status['groups'][0]['available'], 0)
        with self.assertRaisesRegex(group_ports.GroupPortError, '^invalid_target$'):
            self.save(target_id=first)
        self.manager.action(dict(action='save', id=group['id'], name='Renamed'))
        with closing(group_ports.GroupPorts(self.home)) as reopened:
            item, = reopened.status()['groups']
            self.assertEqual((item['target_id'], item['limit_bytes'], item['available']), (first, 4000, 0))
            response = reopened.action(dict(action='save', id=item['id'], target_id=''))
            self.assertEqual(response['groups'][0]['available'], 2)

    def test_no_inference_from_stale_ambiguous_mismatched_or_failed_evidence(self):
        first, _ = self.targets()
        self.save(target_id=first)
        row = measured(self.a)
        for bad in (dict(checked_at=time.time() + 60), dict(valid_until=time.time() - 3),
                    dict(samples=[PASS, PASS]), dict(samples=[dict(PASS, attempt=2)]),
                    dict(samples=[dict(PASS, status=403)]), dict(samples=[dict(PASS, proxy_status=407)]),
                    dict(samples=[dict(PASS, error='TIMEOUT')]), dict(confirmed=False), dict(aborted=True),
                    dict(last_observation_state='preserved'), dict(evidence='tcp_open'),
                    dict(collection_id='other'), dict(profile_id='other'), dict(profile_revision=True),
                    dict(network_id='other'), dict(access_id='private'), dict(endpoint_id=db.endpoint_id(self.b)),
                    dict(probe_targets=[dict(url='https://other.invalid/', ok=True, attempts=1), {}])):
            with self.subTest(field=next(iter(bad))):
                publish(self.home, [dict(row, **bad)])
                self.assertEqual(self.manager.status()['groups'][0]['available'], 0)

    def test_one_evidence_index_for_multiple_groups_and_no_stale_fallback_after_damage(self):
        first, second = self.targets()
        with patch.object(group_targets, '_evidence', wraps=group_targets._evidence) as read:
            self.save(target_id=first)
            self.save(target_id=second)
            for _ in range(3):
                self.assertEqual([g['available'] for g in self.manager.status()['groups']], [1, 1])
            self.assertEqual(read.call_count, 1)
        (self.artifact.directory / 'ranked.json').write_text('[]')
        self.assertEqual([g['available'] for g in self.manager.status()['groups']], [0, 0])

    def test_target_does_not_override_a_public_quarantine(self):
        first, _ = self.targets()
        self.assertEqual(self.save(target_id=first)['available'], 1)
        endpoint = db.upsert_endpoint(self.conn, self.a)
        for age in (8, 6, 4):
            refusal = dict(target=0, attempt=1, ok=False, error_code='TCP_REFUSED')
            row = dict(measured(self.a), samples=[refusal], checked_at=time.time()-age,
                       history=dict(last_ok=None), is_working=False, evidence='none')
            proxytool.record_observation(self.conn, row, job_id=None, endpoint_id=endpoint,
                                         access=proxytool.PUBLIC_ACCESS, profile=PROFILE, profile_revision=1)
        with patch.object(gateway_quarantine, 'REFRESH_SECONDS', 0):
            item, = self.manager.status()['groups']
        self.assertEqual((item['quarantined'], item['available']), (1, 0))

    def test_normal_export_and_multiple_attempts(self):
        changes = [dict(target=target, attempt=i, ok=True, status=200) for target in (0, 1) for i in (1, 2, 3)]
        config = dict(CONFIG, attempts=3)
        profile = ws.profile_id(config)
        self.conn.execute('INSERT INTO profiles(id, config) VALUES(?, ?)', (profile, json.dumps(config)))
        for address, samples in ((self.a, changes), (self.b, changes[:-1])):
            support.add_candidate(self.conn, address)
            support.store_result(self.conn, (profile, address, ws.measurement(address, samples=samples)))
        proxytool.export(self.conn, profile, self.home / 'exports', collection_id=db.PUBLIC_COLLECTION_ID)
        first, second = self.targets()
        self.assertEqual(self.save(target_id=first)['available'], 2)
        self.assertEqual(self.save(target_id=second)['available'], 1)

    def test_confirmed_check_needs_a_distinct_successful_final_round(self):
        config = dict(CONFIG, confirm_passed=True)
        confirmation = dict(PASS, attempt=2, confirmation=True)
        row = dict(measured(self.a), confirmed=True, samples=[PASS, confirmation])
        self.assertEqual(group_targets._passes(row, config), 1)
        for update in (dict(confirmed=False), dict(samples=[PASS]),
                       dict(samples=[PASS, dict(confirmation, confirmation=False)]),
                       dict(samples=[PASS, dict(confirmation, url='https://first.invalid/other')]),
                       dict(samples=[PASS, dict(confirmation, ok=False)])):
            self.assertEqual(group_targets._passes(dict(row, **update), config), 0)

    def test_same_address_with_different_measurement_time_cannot_borrow_the_result(self):
        first, _ = self.targets()
        group = self.save(target_id=first)
        pool = self.manager._pool(self.manager._groups[group['id']])
        view, now = self.manager._exports._timed_view()
        newer = tuple(dict(r, checked_at=r['checked_at'] + 1) for r in view.fresh)
        changed = group_ports.api._ExportView(newer, newer, view.status, now, view.until)
        with patch.object(pool.exports, '_timed_view', return_value=(changed, now)):
            self.assertEqual(pool.refresh(), [])
        self.assertEqual(pool.refresh(), [self.a])
