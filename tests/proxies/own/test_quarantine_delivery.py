"""Private stability through the desktop routes, UI and pool, without a proxy socket."""
import asyncio
from contextlib import closing
import json
from pathlib import Path
import shutil
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import server as gateway
from proxy_workbench.proxies.own import check as personal_check, history as personal_history
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.web.test_personal_ui import HARNESS, SCRIPT
from tests.support.web_support import ServerFixture, node_ok, panel_script


NOW = 1_800_000_000
TARGET = 'https://qa.invalid/health'
ADDRESS = 'http://owned.invalid:8412'


def without_listener(listener, data, host, port, lan, token=None, **options):
    """Run the private pool setup, omitting Background's event thread and TCP server."""
    assert (host, port, lan, token) == ('127.0.0.1', 0, False, None)
    # Mirror Background's bind resolution. Bind() alone means the public
    # gateway's fixed default, even though the personal desk requested 0.
    binding = gateway.resolve_bind(host, port, lan)
    listener.server = asyncio.run(listener._listen(data, bind=binding, token=token, **options))
    listener.port = 0
    listener.thread = SimpleNamespace(is_alive=lambda: False)
    listener._closed = True


class Delivery(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.clock = self.enterContext(patch.object(time, 'time', return_value=NOW))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.tcp = self.enterContext(patch.object(asyncio.BaseEventLoop, 'create_server',
                                                 side_effect=lambda *a, **k: SimpleNamespace()))
        self.enterContext(patch.object(gateway.Background, '__init__', without_listener))
        for module, name in [(personal_check, 'resolve_address'), (personal_check, 'private_client'),
                             (gateway, 'open_tunnel')]:
            blocked = self.enterContext(patch.object(module, name, side_effect=AssertionError('unexpected transport')))
            self.addCleanup(blocked.assert_not_called)
        self.check = self.enterContext(patch.object(personal_check, 'check_one', side_effect=AssertionError('check')))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = self.enterContext(closing(ServerFixture(home)))
        self.desk = self.server.app.personal
        self.desk._factory = lambda: None
        self.desk.schedule.background = False
        self.desk.schedule.clock = self.desk.schedule.monotonic = self.clock

    def api(self, operation, status=200, **body):
        response = self.server.client.post('/api/personal/' + operation, json=body)
        self.assertEqual(response.status_code, status, response.text[:128])
        self.assertNotIn('private-marker', response.text)
        return response.json()

    def add(self, name, observations, *, last=NOW):
        self.clock.return_value = NOW - 2*86400
        ticket = self.api('preview', text=f'owned.invalid:8412:{name}:private-marker')['ticket']
        data = self.api('import', ticket=ticket, storage='session', provider='Mine', note=name)
        self.clock.return_value = NOW
        key = next(x['id'] for x in data['items'] if x['note'] == name)
        conn = self.desk._db['session']
        with self.desk.lock, conn:
            for n, outcome in enumerate(observations):
                at = last - len(observations) + n + 1
                self.assertTrue(personal_history.record(conn, key, 1, TARGET, outcome, 20, at))
            if observations:
                status = 'passed' if observations[-1] == 'passed' else 'failed'
                conn.execute('UPDATE personal SET checked_at=?,status=?,latency_ms=20 WHERE id=?', (last, status, key))
        return key

    def test_partial_week_must_still_prove_the_last_ten(self):
        # Before retention, the latest ten definite results are five failures
        # and five passes. Losing the failures must not promote the access.
        prefix = ['proxy_error'] * 5 + ['unknown'] * personal_history.MAX_HISTORY
        partial = self.add('partial', prefix + ['passed'] * 5)
        complete = self.add('complete', prefix + ['passed'] * 10)
        ordinary = self.add('ordinary', ['passed'] * 5)
        data = {x['id']: x['history'] for x in self.api('list')['items']}
        self.assertTrue(data[partial]['truncated'])
        self.assertEqual(data[partial]['recent_checks'], 5)
        self.assertFalse(data[partial]['stable'])
        self.assertTrue(data[complete]['truncated'])
        self.assertTrue(data[complete]['stable'])
        self.assertTrue(data[ordinary]['stable'])
        self.assertEqual(self.api('export', ids=[partial], stable_only=True)['content'], '')
        self.assertEqual(self.api('export', ids=[complete, ordinary], stable_only=True)['skipped'], 0)
        self.check.assert_not_called()

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_browser_filter_and_export_use_saved_history_without_checking(self):
        good = self.add('qualifies', ['proxy_error'] + ['passed'] * 9)
        short = self.add('too-few', ['passed'] * 4 + ['unknown'] * 8)
        bad = self.add('quarantine', ['proxy_error'] * 3)
        old = self.add('stale', ['passed'] * 10, last=NOW - 86401)
        listing = self.api('list')
        checks = r"""
answer(listing);
await click('My proxies');
const rows = () => byTag('tbody')[0].children;
assert.equal(rows().length, 4);
const quarantined = rows().find(r => r.textContent.includes('quarantine'));
select(quarantined.tree.find(el => el.type === 'checkbox'));
assert.equal(button('Start private gateway').disabled, true);
await click('Stable only');
assert.equal(rows().length, 1);
assert.ok(rows()[0].textContent.includes('qualifies'));
assert.ok(rows()[0].textContent.includes('Passed 9 of 10 recent checks'));
assert.equal(button('Export').disabled, true);
select(byTag('thead')[0].tree.find(el => el.type === 'checkbox'));
assert.equal(button('Start private gateway').disabled, false);
await click('Export');
answer({content:'',filename:'result.txt',skipped:0});
await click('Download file');
assert.deepEqual(calls.map(c=>c[0]), ['/api/personal/list','/api/personal/export']);
console.log(JSON.stringify(calls[1][1]));
"""
        # The panel helper exposes uiLabel. The shared schedule labels also need t.
        script = HARNESS + 'const t = key => key;\n' + panel_script(SCRIPT)
        script += '\nconst listing = ' + json.dumps(listing) + ';\n'
        request = json.loads(node_ok(script + '(async()=>{\n' + checks +
                                     '\n})().catch(err=>{console.error(err);process.exitCode=1;});'))
        self.assertEqual(request, dict(ids=[good], format='txt', include_credentials=False,
                                       confirm=False, stable_only=True))
        self.assertEqual(self.api('export', **request)['content'], ADDRESS + '\n')
        # A stale UI selection cannot force an ineligible record into the file.
        request['ids'] = [good, short, bad, old]
        result = self.api('export', **request)
        self.assertEqual((result['content'], result['skipped']), (ADDRESS + '\n', 3))
        self.check.assert_not_called()
        self.tcp.assert_not_awaited()

    def test_quarantine_denies_admission_until_success_and_new_confirmation(self):
        key = self.add('recover', ['proxy_error'] * 3)
        other = self.add('independent', ['passed'] * 5)
        profile = self.api('profile-save', storage='session', name='health', target=TARGET)['profiles'][0]
        plan = self.api('schedule', action='create', ids=[key], storage='session', confirm=True,
                        profile_id=profile['id'], interval_min=15)['created']
        self.assertEqual(self.api('connect', 400, ids=[key], confirm=True)['code'], 'check_first')
        # Even a stale success flag cannot override this revision's quarantine.
        conn = self.desk._db['session']
        with self.desk.lock, conn:
            conn.execute("UPDATE personal SET status='passed' WHERE id=?", (key,))
        self.assertEqual(self.api('connect', 400, ids=[key], confirm=True)['code'], 'check_first')
        with self.desk.lock, conn:
            conn.execute("UPDATE personal SET status='failed' WHERE id=?", (key,))
        self.tcp.assert_not_awaited()
        self.clock.return_value = NOW + 900
        self.assertIsNone(self.desk.schedule.action({'action':'run-due'})['started'])
        self.check.assert_not_called()
        self.clock.return_value = NOW + 3600
        self.check.side_effect = None
        self.check.return_value = ('passed', 20, None, 'passed', 2, None)
        self.assertEqual(self.desk.schedule.action({'action':'run-due'})['started'], plan)
        self.desk.worker.join(3)
        self.assertEqual(self.desk.schedule.action({'action':'run-due'})['finished'], plan)
        items = {x['id']: x for x in self.api('list')['items']}
        self.assertFalse(items[key]['history']['quarantined'])
        self.assertFalse(items[key]['history']['stable'])
        self.assertTrue(items[other]['history']['stable'])
        self.assertEqual(self.api('connect', 400, ids=[key])['code'], 'confirmation_required')
        self.tcp.assert_not_awaited()
        connected = self.api('connect', ids=[key], confirm=True)
        self.assertEqual(connected['listener']['id'], key)
        actual = self.desk.listener.gateway
        self.assertEqual((actual.access.id, actual.access.access_revision), (key, 1))
        with actual.pool.reserve() as lease:
            self.assertEqual(lease.proxy, ADDRESS)
        self.assertEqual(self.api('check', 400, ids=[key], target=TARGET)['code'], 'disconnect_first')
        self.assertIsNone(self.api('disconnect')['listener'])
        self.tcp.assert_awaited_once()
        self.assertEqual(self.tcp.await_args.args[1:], ('127.0.0.1', 0))
        self.check.assert_awaited_once()

    def test_private_pool_never_offers_its_only_resting_access(self):
        key = self.add('current', ['passed'] * 5)
        self.api('connect', ids=[key], confirm=True)
        pool = self.desk.listener.gateway.pool
        with patch.object(time, 'monotonic', return_value=500) as clock:
            for _ in range(3):
                pool.outcome(ADDRESS, 'upstream_unavailable')
            self.assertEqual(pool.pick(), ADDRESS)
            for _ in range(2):
                pool.failed(ADDRESS)
                self.assertEqual(pool.pick(), ADDRESS)
            pool.failed(ADDRESS)
            self.assertEqual(pool.available(), [])
            self.assertIsNone(pool.pick())
            self.assertIsNone(pool.reserve())
            clock.return_value += pool.cooldown - 1
            self.assertIsNone(pool.reserve())
            clock.return_value += 1
            with pool.reserve() as lease:
                self.assertEqual(lease.proxy, ADDRESS)
        self.api('disconnect')
        self.check.assert_not_called()
