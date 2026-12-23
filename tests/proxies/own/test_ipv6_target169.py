"""One private HTTPS response can describe distinct target and exit families."""
import json
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal, check as personal_check, history
from tests.web import test_personal_ui as ui
from tests.support.offline_guard import offline_network


HOST = '2606:4700:ffff::1234'
TARGET = f'https://[{HOST}]:8443/private-path'
ECHO = 'https://owner.invalid/echo'
EXIT = '2606:4700:ffff::6789'


class PrivateTargetFamily(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        ticket = self.desk.handle('preview', dict(text='http://proxy.invalid:8123'))['ticket']
        row, = self.desk.handle('import', dict(ticket=ticket, storage='session'))['items']
        self.key = row['id']
        self.conn = self.desk._db['session']
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))

    def check(self, target, status=200, echo=None):
        calls = []

        def respond(request):
            calls.append(str(request.url))
            return httpx.Response(status, content=(echo or 'ready').encode())

        client = httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)
        with patch.object(personal_check, 'private_client', return_value=client):
            self.desk.handle('check', dict(ids=[self.key], target=target, exit_lookup=echo is not None))
            self.desk.worker.join(5)
        view = self.desk.handle('list', {})
        self.assertFalse(view['running'])
        self.assertEqual(calls, [target])
        raw = json.dumps(view) + '\n'.join(self.conn.iterdump())
        for marker in (HOST, EXIT, 'private-path', '11.22.33.44'):
            self.assertNotIn(marker, raw)
        return view['items'][0]['history']

    def test_only_the_selected_https_target_qualifies_for_export(self):
        first, = self.check(TARGET, echo='11.22.33.44')['sites']
        self.assertEqual((first['target_family'], first['exit_family']), (6, 4))
        current = self.check(ECHO, echo=EXIT)
        other, original = current['sites']
        self.assertEqual((other['target_family'], current['exit_family']), (None, 6))
        self.assertEqual(original, first)

        def export(**fields):
            return self.desk.handle('export', dict(ids=[self.key], **fields))['skipped']

        chosen = dict(profile_id=first['profile_id'], target_family=6)
        self.assertEqual(export(**chosen), 0)
        self.assertEqual(export(profile_id=other['profile_id'], target_family=6), 1)
        self.assertEqual(export(exit_family=6), 0)
        self.assertEqual(export(**chosen, exit_family=4), 1)
        for invalid in (dict(target_family=6), dict(chosen, target_family='6'), dict(chosen, target_family=True)):
            with self.assertRaisesRegex(personal.PersonalError, 'invalid_selection'):
                export(**invalid)
        failed = self.check(TARGET, status=403)['sites'][0]
        self.assertIsNone(failed['target_family'])
        self.assertEqual(export(**chosen), 1)
        self.assertEqual(self.check(TARGET)['sites'][0]['target_family'], 6)

    def test_age_legacy_records_conflicts_and_mapped_ipv4(self):
        now = time.time()
        task = history.profile_id(TARGET)
        self.conn.execute(history._HISTORY)
        old = [now - history.WEEK, f'https://[{HOST}]:8443', task, 'passed', 1, None, 3]
        self.conn.execute('INSERT INTO personal_history VALUES(?,1,?,NULL,0,NULL,?)',
                          (self.key, now - history.WEEK, json.dumps([old])))

        def sites(at):
            return {s['profile_id']:s['target_family'] for s in history.summary(self.conn, at)[self.key]['sites']}

        self.assertEqual(sites(now), {task:6})
        self.assertNotIn(HOST, json.dumps(history.compare(self.conn, now)))
        self.assertEqual(sites(now + 1), {})
        blocked = 'https://203.0.113.77:8443/health'
        self.assertTrue(history.record(self.conn, self.key, 1, blocked, 'passed', 1, now - history.WEEK))
        self.assertIn('https://203.0.x.x:8443', [s['origin'] for s in history.compare(self.conn, now)])
        mapped = 'https://[::ffff:11.22.33.44]/'
        plain = TARGET.replace('https:', 'http:')
        for target in (TARGET, plain, mapped):
            self.assertTrue(history.record(self.conn, self.key, 1, target, 'passed', 1, now + 2))
        self.assertNotIn(HOST, '\n'.join(self.conn.iterdump()))
        self.assertEqual(sites(now + 1), {})
        self.assertEqual(sites(now + 2), {task:6, history.profile_id(plain):None, history.profile_id(mapped):4})
        self.assertFalse(history.record(self.conn, self.key, 1, TARGET, 'unknown', 1, now + 2))
        self.assertIsNone(sites(now + 2)[task])

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_personal_list_combines_profile_and_exit_and_exports_only_visible_rows(self):
        ui.PersonalBrowserTest.run_js(self, r"""
const target = 'a'.repeat(24), other = 'b'.repeat(24), now = Date.now() / 1000;
const site = (profile_id, target_family) => ({profile_id, origin:'https://owner.invalid',
  status:'passed', checked_at:now, target_family});
const row = (id, exit_family, sites) => ({...item,id,status:'passed',checked_at:now,history:{exit_family,sites}});
answer({...data,items:[
  row('a',4,[{...site(target,6),exit_family:4}]),
  row('b',6,[site(target,null),site(other,6)]),
  row('c',6,[{...site(target,6),checked_at:now-8*86400}]),
]});
await click('My proxies');
const filter = uiLabel('personal.profileIPv6');
assert.ok(button(filter).disabled);
const profiles = () => byTag('select').find(s => s.children.some(option => option.value === target));
profiles().value = target;
profiles().events.change();
assert.match(byTag('tbody')[0].textContent,/Target IP family unknown/);
select(accountBox(1));
await click(filter);
assert.match(byTag('tbody')[0].textContent,/Target reached over IPv6/);
assert.match(byTag('tbody')[0].textContent,/Exit for this check · IPv4/);
assert.ok(!accountBox(1) && !accountBox(0).checked);
await click('Last exit · IPv6');
assert.equal(byTag('tbody').length,0);
await click('Last exit · IPv6');
select(accountBox(0));
await click('Export');
answer({content:'example',filename:'test.txt',skipped:0});
await click('Download file');
assert.equal(calls.length,2);
assert.deepEqual(calls.at(-1),['/api/personal/export',{ids:['a'],format:'txt',include_credentials:false,
  confirm:false,profile_id:target,target_family:6}]);
""")
