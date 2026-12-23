"""Desktop owner HTTP, private pipes and the real CLI with a synthetic local selector."""
import json
import shutil
import sys
import time
import unittest

from tests.desktop import test_wireguard_desktop175 as owner
from tests.vpn.wireguard.test_wireguard_profile import Case, FULL, PRIVATE, keypair


# Extend the existing socket-free worker fixture. Advance UTC only after
# Desktop reports listening, independent of how fast the host runs.
SCHEDULED = owner.FAKE.replace('raise SystemExit', """
from pathlib import Path
import time
runtime.verified_core = lambda *args, scheduled: nullcontext('fake') if scheduled else None
def resolve(home):
    global directory
    directory = home
    return (home/'core', '1'*64, 'v1.19.35')
port.vpn_distribution.resolve_pinned = resolve
port.time = SimpleNamespace(monotonic=time.monotonic, sleep=time.sleep,
    time=lambda: 20000 * 86400 + (2 if (directory/'advance').exists() else 0))
selected = 0
def selector(member, selection=None):
    global selected
    if selection is not None:
        selected = selection
    names = ['own-wg-1', 'own-wg-2']
    return dict(type='Selector', all=names, now='other' if (directory/'changed').exists() else names[selected])
port.schedule._request = selector
raise SystemExit""")


@unittest.skipUnless(sys.platform in ('linux', 'darwin'), 'private POSIX pipes')
class Scheduled(Case):
    request = owner.Desktop.request
    review = owner.Desktop.review

    def setUp(self):
        owner.Desktop.setUp(self)
        self.command.side_effect = lambda *args: [sys.executable, '-c', SCHEDULED, *args]
        self.second = self.profile(2)
        first = self.preview.pop('path')
        self.preview['schedule'] = [dict(path=first, at='00:00'), dict(path=str(self.second), at='00:00:02')]

    def profile(self, number):
        source = self.app.data / f'личный {number}.conf'
        source.write_text(FULL.replace(PRIVATE, keypair()[0]))
        source.chmod(0o600)
        return source

    def test_strict_request_and_utc_before_worker(self):
        first, second = self.preview['schedule']
        for schedule in ([], [first], [first] * 9, [first, None], [first, dict(second, key=PRIVATE)],
                         [second, first], [first, dict(second, at='00:00:00')], [first, dict(second, at=True)],
                         [first, dict(second, at='0:01')], [first, dict(second, at='24:00')],
                         [first, dict(second, at='01:00Z')], [first, dict(second, path='relative.conf')]):
            self.assertFalse(self.request(dict(self.preview, schedule=schedule))['ok'])
        for extra in (dict(path=str(self.source)), dict(port=9000), dict(target=[self.preview['target']])):
            self.assertFalse(self.request(dict(self.preview, **extra))['ok'])
        self.command.assert_not_called()

    def test_all_eight_bound_to_review(self):
        for i in range(3, 9):
            self.preview['schedule'].append(dict(path=str(self.profile(i)), at=f'{i:02}:00'))
        apply = self.review()
        self.assertEqual(self.transcript[-1][1]['current'], 1)
        self.assertNotIn(str(self.second), json.dumps(self.transcript[-1][1], ensure_ascii=False))
        self.second.write_text(self.second.read_text() + '# revised\n')
        self.assertEqual(self.request(apply)['code'], 'review_changed')
        self.assertEqual(self.request(apply)['code'], 'stale_review')
        self.second.write_text(FULL)
        self.assertEqual(self.request(self.preview)['code'], 'duplicate_profile')

    def test_switch_and_desktop_controls(self):
        self.request(dict(action='status'))
        opened = self.request(self.review())
        self.assertEqual((opened['current'], opened['profiles']), (1, 2))
        child = self.panel.child
        for secret in (opened['password'], str(self.second), self.preview['target'], '00:00:02'):
            self.assertNotIn(secret, repr(child.process.args))
        (self.app.data / 'advance').touch()
        until = time.monotonic() + 5
        while child.current != 2 and time.monotonic() < until:
            time.sleep(.025)
        status = self.request(dict(action='status'))
        self.assertEqual(status, dict({k: v for k, v in opened.items() if k != 'password'}, current=2))
        self.assertEqual(self.request(dict(action='stop', session=status['session']))['state'], 'closed')
        self.assertEqual(child.process.poll(), 0)
        if shutil.which('node'):
            self.controls()

    def test_stop_without_polling_on_owner_loss_or_tampering(self):
        for reason in ('selector', 'file', 'owner', 'generation'):
            with self.subTest(reason=reason):
                self.assertTrue(self.request(self.review())['ok'])
                child = self.panel.child
                marker = self.app.data / 'changed'
                if reason == 'selector':
                    marker.touch()
                if reason == 'file':
                    self.second.write_text(self.second.read_text() + '# changed\n')
                if reason == 'owner':
                    child.owner.close()
                if reason == 'generation':
                    self.app._host_vpn_generation = 1
                child.process.wait(6)
                row = self.request(dict(action='status'))
                self.assertNotIn('password', row)
                self.assertNotEqual(row.get('state'), 'listening')
                self.assertIsNone(self.panel.child)
                if marker.exists():
                    marker.unlink()

    def controls(self):
        from tests.web.test_vpn_observe_ui import DOM
        from tests.support.web_support import node_ok
        setup = DOM.split('const api =', 1)[0].replace('const uiLabel = key => key,',
            "const uiLabel = (key, values) => key + (key.endsWith('.current') ? values.number : ''),")
        setup += 'const transcript = ' + json.dumps(self.transcript) + ';'
        node_ok(setup + """
const password = transcript[2][1].password;
const api = async (path, body) => {
  assert.equal(path, '/api/wireguard-port');
  const [expected, result] = transcript.shift();
  assert.deepEqual(body, expected);
  return result;
};
""" + self.request(url='/wireguard-port.js') + """
(async () => {
  const panel = $('wireguard-port'), dialog = panel.querySelector('dialog');
  const flush = () => new Promise(resolve => setImmediate(resolve));
  const btn = key => panel.tree.find(el => el.tag === 'button' && el.textContent === 'wireguardPort.' + key);
  async function click(key) {
    assert.ok(!btn(key).disabled && !btn(key).hidden, key);
    btn(key).dispatchEvent({type:'click'});
    await flush();
  }
  function fill(key, value) {
    const field = $('wireguard-port-' + key);
    assert.ok(!field.disabled, key);
    field.value = value;
    field.dispatchEvent({type: key === 'count' ? 'change' : 'input'});
  }
  await flush();
  const data = transcript[0][0], [first, second] = data.schedule;
  fill('count', '8');
  assert.ok(!$('wireguard-port-at-8').disabled);
  fill('count', '2');
  assert.ok($('wireguard-port-at-8').disabled);
  fill('target', data.target);
  fill('seconds', data.seconds);
  fill('path', first.path);
  fill('path-2', second.path);
  fill('at-1', first.at);
  fill('at-2', '00:00:00');
  assert.ok(btn('preview').disabled);
  fill('at-2', second.at);
  await click('preview');
  assert.ok(dialog.open);
  for (const {path, at} of data.schedule) assert.ok(dialog.textContent.includes(at + ' UTC · ' + path));
  const boxes = dialog.tree.filter(el => el.type === 'checkbox');
  assert.equal(boxes.length, 2);
  for (const box of boxes) {
    assert.ok(btn('start').disabled);
    box.checked = true;
    box.dispatchEvent({type:'change'});
  }
  await click('start');
  assert.ok(!dialog.open && !panel.textContent.includes(password));
  assert.equal($('wireguard-port-path-2').value, '');
  assert.ok(panel.textContent.includes('wireguardPort.current1'));
  await click('show');
  await click('refresh');
  assert.ok(panel.textContent.includes('wireguardPort.current2'));
  assert.ok(panel.textContent.includes(password));
  await click('stop');
  assert.ok(!panel.textContent.includes(password));
  assert.equal(transcript.length, 0);
})().catch(err => { console.error(err); process.exitCode = 1; });
""")
