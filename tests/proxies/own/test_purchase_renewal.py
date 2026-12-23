"""Renewal review on synthetic private history and a disposable desktop endpoint."""
from contextlib import closing
import json
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, check as personal_check, history
from proxy_workbench.proxies.providers import purchase_history
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.web.test_provider_comparison_ui import HARNESS, SCRIPT
from tests.support.web_support import ServerFixture, node_ok


NOW = 1_800_000_000  # 2027-01-15 08:00 UTC
ADDED = NOW - 2*history.DAY
TARGET = 'https://service.invalid/fixture'
REQUEST = dict(provider='Private supplier', purchased_from=ADDED, purchased_until=ADDED+60,
               checks_from=ADDED, checks_until=NOW, renewal_days=7)


class Renewal(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.conn = self.enterContext(closing(personal._connect(':memory:')))
        self.conn.execute("INSERT INTO endpoints VALUES('test','http://owned.invalid:8123')")

    def add(self, key, expires='2027-01-15', *, revision=1, rotated=None, provider=REQUEST['provider']):
        self.conn.execute("INSERT INTO accesses VALUES(?,'test','none',NULL,?,?,?)",
                          (key, revision, ADDED, rotated))
        self.conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) "
                          "VALUES(?,?,?,'private-note',?,0)", (key, revision, provider, expires))

    def observe(self, key, status, age, *, target=TARGET, revision=1):
        self.assertTrue(history.record(self.conn, key, revision, target, status, 5, NOW-age))

    def report(self, **fields):
        return purchase_history.build([self.conn], dict(REQUEST, **fields), now=NOW)

    def test_calendar_boundaries_unknown_expiry_and_exact_count_of_twenty(self):
        for n in range(20):
            key = f'access-{n}'
            self.add(key, '2027-01-21' if n % 2 else '2027-01-15')
            if n < 6:
                self.observe(key, 'connect_refused', history.DAY)
                self.observe(key, 'proxy_timeout', 10)
            elif n < 16:
                self.observe(key, 'passed', 15)
            elif n < 18:
                self.observe(key, 'proxy_error', history.DAY + 2)
                self.observe(key, 'proxy_timeout', history.DAY + 1)
        for key, expiry in [('before','2027-01-14'), ('after','2027-01-22'),
                            ('invalid','bad-date'), ('empty','')]:
            self.add(key, expiry)
        self.add('foreign', provider='Other')
        self.conn.execute('PRAGMA query_only=ON')
        data = self.report()
        self.assertIsNone(data['refund'])
        self.assertNotIn('refund_until', data['conditions'])
        self.assertEqual(data['renewal'], dict(from_date='2027-01-15', through_date='2027-01-21',
                         checks_from=NOW-history.DAY, due=20, fault_confirmed=6, working=10,
                         stale=2, unchecked=2, inconclusive=0, incomplete=0, unknown_expiry=2, expired=1, later=1))
        self.assertEqual(data['summary']['fault_confirmed'], 8)
        self.assertEqual(self.report(renewal_days=1)['renewal']['due'], 10)
        self.assertEqual(self.report(renewal_days=366)['renewal']['due'], 21)
        for marker in ('access-', 'Private supplier', 'private-note', 'owned.invalid', 'service.invalid', 'bad-date'):
            self.assertNotIn(marker, json.dumps(data))

    def test_old_refund_window_does_not_hide_recovery_or_later_failures(self):
        self.add('a')
        self.add('b')
        for age in (100000, 99000):
            self.observe('a', 'proxy_error', age)
            self.observe('b', 'passed', age)
        self.observe('a', 'passed', 1)
        self.observe('b', 'proxy_error', 20)
        self.observe('b', 'proxy_error', 10)
        self.observe('b', 'passed', -1)
        result = self.report(checks_until=NOW-history.DAY, refund_until=NOW-80000)
        self.assertTrue(result['refund']['passed'])
        self.assertEqual([(i['verdict'], i['renewal_status']) for i in result['items']],
                         [('fault_confirmed', 'working'), ('working', 'fault_confirmed')])

    def test_inconclusive_results_never_supply_fresh_confirmation(self):
        for key in ('one', 'same', 'conflict', 'blocked', 'late', 'interrupted', 'old'):
            self.add(key)
        self.observe('one', 'proxy_error', history.DAY+1)
        self.observe('one', 'proxy_timeout', 10)
        for key in ('same', 'conflict'):
            self.observe(key, 'proxy_error', 20)
            self.observe(key, 'passed' if key == 'conflict' else 'proxy_error', 20, target=TARGET+'/other')
        self.observe('blocked', 'blocked', 20)
        self.observe('late', 'passed', history.DAY+1)
        self.observe('late', 'network_down', 1)
        self.observe('interrupted', 'proxy_timeout', 30)
        self.observe('interrupted', 'proxy_error', 20)
        self.observe('interrupted', 'timeout', 10)
        self.observe('old', 'passed', history.DAY)
        result = self.report()['renewal']
        self.assertEqual((result['fault_confirmed'], result['inconclusive'], result['stale'], result['working']),
                         (0, 5, 1, 1))

    def test_incomplete_history_and_credential_revisions(self):
        self.add('trim')
        for age in range(history.MAX_HISTORY+1, 0, -1):
            self.observe('trim', 'proxy_error', age)
        self.add('rotated', revision=2, rotated=NOW-50)
        self.observe('rotated', 'proxy_error', 70, revision=2)
        self.observe('rotated', 'proxy_error', 30, revision=2)
        self.add('undated', revision=2)
        self.observe('undated', 'passed', 1, revision=2)
        self.add('future', revision=2, rotated=NOW + 1)
        self.add('old-cut')
        for age in range(history.MAX_HISTORY + 1, 0, -1):
            self.observe('old-cut', 'proxy_error', history.DAY + age)
        self.observe('old-cut', 'passed', 1)
        result = self.report()
        self.assertEqual(result['renewal']['incomplete'], 3)
        self.assertEqual(result['renewal']['working'], 1)
        self.assertEqual(result['renewal']['inconclusive'], 1)
        self.assertEqual(result['renewal']['fault_confirmed'], 0)
        self.assertTrue(result['traffic']['lower_bound'])

    def test_opt_in_and_invalid_periods(self):
        self.add('one')
        legacy = dict(REQUEST, refund_until=NOW)
        del legacy['renewal_days']
        result = purchase_history.build([self.conn], legacy, now=NOW)
        self.assertNotIn('renewal', result)
        self.assertNotIn('renewal_status', result['items'][0])
        for bad in (False, None, 0, 1.5, '2', 367):
            with self.subTest(days=bad), self.assertRaisesRegex(purchase_history.PurchaseError, 'invalid_interval'):
                self.report(renewal_days=bad)
        with self.assertRaisesRegex(purchase_history.PurchaseError, 'invalid_time'):
            self.report(refund_until=None)

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_desktop_form_endpoint_and_download(self):
        self.enterContext(patch.object(time, 'time', return_value=NOW))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        checker = self.enterContext(patch.object(personal_check, 'check_one', side_effect=AssertionError))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        server = self.enterContext(closing(ServerFixture(home)))
        desk = server.app.personal
        desk._factory = lambda: None
        self.add('due')
        self.observe('due', 'proxy_error', 20)
        self.observe('due', 'proxy_error', 10)
        desk._db['session'] = self.conn
        self.addCleanup(desk._db.pop, 'session')
        picker = server.client.post('/api/personal/purchase-providers', json={}).json()
        response = server.client.post('/api/personal/purchase-history', json=REQUEST)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        report = response.json()
        self.assertEqual(report['renewal']['fault_confirmed'], 1)
        self.assertNotIn('Private supplier', response.text)
        self.assertEqual(server.client.post('/api/personal/purchase-history',
                         json=dict(REQUEST, renewal_days=0)).status_code, 400)
        script = HARNESS + '\nconst uiLabel = key => key;\n' + SCRIPT.read_text(encoding='utf-8')
        script += '\nconst payload = ' + json.dumps(dict(picker=picker, report=report)) + ';\n'
        request = json.loads(node_ok(script + r"""
(async () => {
  responses.push(async () => payload.picker);
  await button('purchase.title').click();
  const dates = byType('datetime-local');
  assert.equal(dates.length, 5);
  assert.equal(dates[4].required, false);
  assert.equal(dates[4].value, '');
  const conditions = payload.report.conditions;
  for (const [i, key] of ['purchased_from','purchased_until','checks_from','checks_until'].entries()) {
    dates[i].value = new Date(conditions[key]*1000).toISOString().slice(0,19);
  }
  const days = byType('number').find(input => input.max === '366');
  assert.equal(days.valueAsNumber, 7);
  const form = byTag('form')[0];
  form.reportValidity = () => true;
  responses.push(async () => payload.report);
  await form.onsubmit({preventDefault(){}});
  assert.deepEqual(cells('purchase.due'), ['1']);
  assert.deepEqual(cells('purchase.dueFailed'), ['1']);
  assert.equal(cells('purchase.deadline'), undefined);
  assert.ok(root.textContent.includes('2027-01-15'));
  await button('comparison.saveJson').click();
  assert.deepEqual(JSON.parse(await downloads[0].blob.text()), payload.report);
  days.value = '2'; form.events.input();
  assert.equal(button('comparison.saveJson'), undefined);
  assert.deepEqual(calls.map(c=>c[0]), ['/api/personal/purchase-providers','/api/personal/purchase-history']);
  responses.push(async () => payload.report); // seven days returned for a two-day request
  await form.onsubmit({preventDefault(){}});
  assert.equal(cells('purchase.due'), undefined);
  assert.equal(button('comparison.saveJson'), undefined);
  days.value = '7'; form.events.input();
  responses.push(async () => ({...payload.report, renewal: null}));
  await form.onsubmit({preventDefault(){}});
  assert.equal(button('comparison.saveJson'), undefined);
  console.log(JSON.stringify(calls[1][1]));
})().catch(err=>{console.error(err);process.exitCode=1;});
"""))
        self.assertEqual(server.client.post('/api/personal/purchase-history', json=request).json(), report)
        checker.assert_not_called()
