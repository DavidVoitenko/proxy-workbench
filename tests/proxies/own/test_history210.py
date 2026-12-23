"""Select exit histories on the ordinary private list and retry the chosen rows."""
import json
import shutil
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import check as personal_check, history
from tests.proxies.own import test_ipv6_target169 as fixture
from tests.web import test_personal_ui as ui


NOW = 1_800_000_000


class ExitHistorySelection(unittest.TestCase):
    def setUp(self):
        fixture.PrivateTargetFamily.setUp(self)
        self.enterContext(patch.object(history.time, 'time', return_value=NOW))

    def observe(self, offset, family, target=fixture.ECHO, status='passed', key=None):
        return history.record(self.conn, key or self.key, 1, target, status, 1, NOW + offset, family=family)

    def test_exact_profile_and_revision_ambiguous_and_missing_echo(self):
        self.observe(-history.WEEK - 1, 4)
        self.observe(-history.WEEK, 6)
        self.observe(-20, 6)
        self.observe(-19, 4, fixture.TARGET)
        self.observe(-18, 6, status='timeout')
        self.observe(-17, 4)
        self.assertFalse(self.observe(-17, 6))
        self.observe(1, 4)
        row, = self.desk.handle('list', {})['items']
        site, other = row['history']['sites']
        self.assertEqual(site['exit_history'], dict(last_ipv4_at=None, last_ipv6_at=NOW-20,
                         penultimate_ipv6_at=NOW-history.WEEK, last_unknown_at=NOW-17))
        self.assertIsNone(site['target_family'])
        self.assertEqual(other['target_family'], 6)
        self.assertNotIn('exit_history', other)
        self.conn.execute('UPDATE accesses SET access_revision=2')
        self.conn.execute('UPDATE personal SET revision=2')
        self.assertFalse(self.desk.handle('list', {})['items'][0]['history']['sites'])

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_list_to_desktop_selection_to_check(self):
        ticket = self.desk.handle('preview', dict(text='\n'.join(
            f'http://proxy.invalid:{port}' for port in range(8124, 8129))))
        rows = self.desk.handle('import', dict(ticket=ticket['ticket'], storage='session'))['items']
        mixed, pure, gaps, trimmed, single, active = [row['id'] for row in rows]
        for key in (mixed, pure, gaps, trimmed, active):
            self.observe(-20, 6, key=key)
            self.observe(-10, 6, key=key)
        self.observe(-10, 6, key=single)
        self.observe(-history.DAY, 4, key=mixed)
        self.observe(-15, None, key=gaps)
        self.observe(-5, 4, key=active)
        self.observe(-2, 4, fixture.TARGET, key=pure)
        self.conn.execute('UPDATE personal_history SET trimmed_at=? WHERE id=?', (NOW-40, trimmed))
        listing = self.desk.handle('list', {})
        listing['listener'] = dict(id=active)
        inputs = dict(listing=listing, mixed=mixed, pure=pure, profile=history.profile_id(fixture.ECHO),
                      url=fixture.ECHO, now=NOW)
        script = ui.HARNESS + ui.panel_script(ui.SCRIPT) + '\nconst inputs = ' + json.dumps(inputs) + ';'
        output = ui.node_ok(script + r"""
(async () => {
  const {listing, mixed, pure, profile, url} = inputs;
  globalThis.t = key => key;
  Date.now = () => inputs.now * 1000;
  answer(listing);
  await click('My proxies');
  const choose = value => {
    const field = byTag('select').find(s => s.children.some(option => option.value === value));
    field.value = value;
    field.events.change();
  };
  const marked = () => listing.items.filter((_, i) => accountBox(i).checked).map(item => item.id);
  const mark = (kind, count) => click(uiLabel('personal.' + kind, {count}));
  choose(profile);
  await mark('selectV6Only', 1);
  assert.deepEqual(marked(), [pure]);
  await mark('selectMixed', 1);
  assert.deepEqual(marked(), [mixed]);
  choose('24h');
  inputs.now++;
  // Re-evaluate the exact day boundary on click, even in an idle tab.
  await mark('selectV6Only', 1);
  assert.deepEqual(marked(), []);
  assert.ok(root.textContent.includes(uiLabel('batchDesk.changed')));
  await mark('selectV6Only', 2);
  assert.deepEqual(marked().sort(), [mixed,pure].sort());
  assert.ok(button(uiLabel('personal.selectMixed',{count:0})).disabled);
  choose('7d');
  await mark('selectMixed', 1);
  assert.deepEqual(marked(), [mixed]);
  assert.equal(calls.length, 1);
  byType('url')[0].value = url;
  select(byTag('label').find(el => el.textContent === uiLabel('personal.useThisHttpsTargetAsAn')).children[0]);
  answer({started:true});
  await click('Check selected');
  assert.equal(calls.length, 2);
  process.stdout.write(JSON.stringify(calls.at(-1)));
})().catch(err => {console.error(err); process.exitCode = 1;});
""")
        path, body = json.loads(output)
        self.assertEqual(path, '/api/personal/check')
        self.assertEqual(body, dict(ids=[mixed], target=fixture.ECHO, exit_lookup=True))
        requests = []

        def respond(request):
            requests.append(str(request.url))
            return httpx.Response(200, content=b'11.22.33.44')

        client = httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)
        with patch.object(personal_check, 'private_client', return_value=client):
            self.assertTrue(self.desk.handle('check', body)['started'])
            self.desk.worker.join(5)
        self.assertEqual(requests, [fixture.ECHO])
        view = self.desk.handle('list', {})
        self.assertFalse(view['running'])
        self.assertNotIn('11.22.33.44', json.dumps(view))
        result = next(item for item in view['items'] if item['id'] == mixed)
        site, = result['history']['sites']
        self.assertEqual(site['exit_history']['last_ipv4_at'], NOW)
        self.assertIsNone(site['target_family'])
