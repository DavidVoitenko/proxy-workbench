"""Release notifications with synthetic metadata and no real network."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.desktop.updates import version_notice as vn


def release(tag='v3.10.0', **fields):
    payload = dict(draft=False, prerelease=False, tag_name=tag, body='Release notes')
    payload.update(fields)
    return httpx.Response(200, json=payload)


class VersionNoticeTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cache = self.home / vn.STATE_NAME
        self.now = 1_800_000_000
        self.requests = []
        self.reply = release

    def request(self, request):
        self.requests.append(request)
        return self.reply()

    def service(self, current='3.9.0'):
        service = vn.VersionNotice(self.home, clock=lambda: self.now, current_version=current,
                                   transport=httpx.MockTransport(self.request))
        self.addCleanup(service.close)
        return service

    def wait_checked(self, service):
        with service._condition:
            self.assertTrue(service._condition.wait_for(
                lambda: service.status()['checked_at'] == self.now and not service.status()['checking'],
                timeout=3))
        return service.status()

    def test_no_consent_no_network_even_after_repeated_starts_and_corrupt_preferences(self):
        for raw in ('', 'bad', '[]', '{"schema":1,"enabled":true}', '{"schema":1,"enabled":"true"}'):
            if raw:
                self.cache.write_text(raw, encoding='utf-8')
            service = self.service()
            service.start()
            service.start()
            self.assertFalse(service.status()['enabled'])
            self.assertFalse(service.status()['available'])
            self.assertIsNone(service._worker)
            service.close()
        self.assertEqual(self.requests, [])

    def test_manual_check_sends_only_fixed_metadata_request_and_never_grants_consent(self):
        service = self.service()
        service.start()
        self.reply = lambda: release(html_url='javascript:invalid', assets=[{'url': 'https://other.invalid'}],
                                     body='\x00hello\r\nworld\u202e' + 'x' * 9000)
        data = service.action({'action': 'refresh'})
        self.assertTrue(data['available'])
        self.assertFalse(data['enabled'])
        self.assertEqual(data['url'], 'https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.10.0')
        self.assertTrue(data['notes'].startswith('hello\nworldx'))
        self.assertEqual(len(data['notes']), vn.MAX_NOTES)
        self.assertNotIn('invalid', self.cache.read_text(encoding='utf-8'))
        service.close()
        reopened = self.service()
        reopened.start()
        self.assertEqual(reopened.status(), data)
        self.now += vn.DAY
        self.assertFalse(reopened.status()['available'])
        (request,) = self.requests
        self.assertEqual(request.method, 'GET')
        self.assertEqual(str(request.url), 'https://api.github.com/repos/DavidVoitenko/proxy-workbench/releases/latest')
        self.assertEqual(request.content, b'')
        self.assertLessEqual(set(request.headers), {'host', 'accept', 'accept-encoding', 'connection', 'user-agent'})
        self.assertEqual(request.headers['user-agent'], 'ProxyWorkbench')

    def test_scheduler_uses_one_daily_slot_across_restarts_and_stops_on_disable(self):
        service = self.service()
        service.start()
        service.action({'action': 'configure', 'enabled': True})
        self.assertTrue(self.wait_checked(service)['available'])
        service.close()
        self.now += vn.DAY - 1
        service = self.service()
        service.start()
        self.assertEqual(service._remaining(), 1)
        self.now += 1
        service.start()  # wake the scheduler after advancing our clock
        self.wait_checked(service)
        service.action({'action': 'configure', 'enabled': False})
        self.assertFalse(service.status()['available'])
        service.close()
        self.now += vn.DAY
        reopened = self.service()
        reopened.start()
        self.assertFalse(reopened.status()['enabled'])
        self.assertIsNone(reopened._worker)
        self.assertEqual(len(self.requests), 2)

    def test_skip_is_version_specific_persistent_and_cannot_hide_a_later_release(self):
        service = self.service()
        service.action({'action': 'refresh'})
        skip = {'action': 'skip', 'version': '3.10.0'}
        self.assertFalse(service.action(skip)['available'])
        service.close()
        service = self.service()
        self.assertFalse(service.action({'action': 'refresh'})['available'])
        self.reply = lambda: release('v3.10.1')
        self.assertTrue(service.action({'action': 'refresh'})['available'])
        with self.assertRaises(ValueError):
            service.action(skip)
        self.assertFalse(self.service(current='3.10.1').status()['available'])
        self.assertFalse(self.service(current='4.0.0').status()['available'])

    def test_rejects_drafts_prereleases_redirects_oversize_and_invalid_metadata(self):
        service = self.service()
        replies = (
            release(draft=True), release(prerelease=True), release('v4.0.0-rc.1'),
            release('v4.0.0/../bad'), release('v04.0.0'), release(draft=0),
            httpx.Response(200, json={'tag_name': 'v4.0.0'}), httpx.Response(200, content=b'bad'),
            httpx.Response(302, headers={'location': 'https://other.invalid/'}),
            httpx.Response(200, headers={'content-length': str(vn.MAX_RESPONSE + 1)}, content=b'{}'),
            httpx.Response(200, stream=httpx.ByteStream(b'x' * (vn.MAX_RESPONSE + 1))),
            httpx.Response(403), httpx.Response(429), httpx.Response(500),
        )
        for reply in replies:
            self.reply = lambda: reply
            data = service.action({'action': 'refresh'})
            self.assertFalse(data['available'])
            self.assertFalse(data['url'])
            self.assertEqual(data['error'], 'unavailable')
        self.assertEqual(len(self.requests), len(replies))

    def test_offline_failures_are_quiet_and_do_not_create_a_retry_loop(self):
        def offline():
            raise httpx.ReadTimeout('untrusted-error-detail')
        service = self.service()
        service.action({'action': 'refresh'})
        self.reply = offline
        self.now += vn.DAY
        service.action({'action': 'configure', 'enabled': True})
        service.start()
        data = self.wait_checked(service)
        self.assertFalse(data['available'])
        self.assertNotIn('untrusted-error-detail', json.dumps(data) + self.cache.read_text())
        self.assertEqual(service._remaining(), vn.DAY)
        self.assertEqual(len(self.requests), 2)

    def test_disable_discards_in_flight_response_and_a_concurrent_refresh_is_coalesced(self):
        entered, finish = threading.Event(), threading.Event()

        def slow():
            entered.set()
            finish.wait(3)
            return release()

        self.reply = slow
        service = self.service()
        service.action({'action': 'configure', 'enabled': True})
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(service.action, {'action': 'refresh'})
            self.assertTrue(entered.wait(2))
            self.assertTrue(service.action({'action': 'refresh'})['checking'])
            service.action({'action': 'configure', 'enabled': False})
            finish.set()
            self.assertFalse(result.result(timeout=3)['available'])
        self.assertEqual(len(self.requests), 1)
        self.assertFalse(self.service().status()['enabled'])

    def test_unrecognized_actions_and_unwritable_opt_in_never_start_a_check(self):
        service = self.service()
        service.start()
        for payload in (None, {}, {'action': 'configure', 'enabled': 1}, {'action': 'skip', 'version': '4.0.0'},
                        {'action': 'refresh', 'url': 'https://other.invalid/'}):
            with self.assertRaises(ValueError):
                service.action(payload)
        with patch.object(vn.profile, '_write_json', side_effect=OSError('full')):
            with self.assertRaises(ValueError):
                service.action({'action': 'configure', 'enabled': True})
        self.assertFalse(service.status()['enabled'])
        self.assertEqual(self.requests, [])

    def test_unwritable_opt_out_still_stops_the_running_process(self):
        service = self.service()
        service.action({'action': 'configure', 'enabled': True})
        with patch.object(vn.profile, '_write_json', side_effect=OSError('full')):
            with self.assertRaises(ValueError):
                service.action({'action': 'configure', 'enabled': False})
        service.start()
        self.assertFalse(service.status()['enabled'])
        self.assertIsNone(service._worker)
        self.assertEqual(self.requests, [])

    def test_tray_reads_only_the_local_number_and_opens_local_settings(self):
        from types import SimpleNamespace
        from proxy_workbench.desktop import host as desktop
        layout = desktop.resolve_layout({desktop.DATA_ENV: str(self.home)})
        with patch.object(desktop, 'network_fingerprint', return_value=()):
            host = desktop.DesktopHost(layout, platform='darwin', tray=False)
        self.enterContext(patch.object(host, 'describe_vault', return_value={}))
        self.enterContext(patch.object(desktop, 'autostart_status')).return_value.as_dict.return_value = {}
        browser = self.enterContext(patch.object(host, 'open_interface'))
        self.assertNotIn('available_version', host.handle({'action': 'version'}))
        browser.assert_not_called()
        service = self.service()
        host.app = SimpleNamespace(state=lambda: {}, version_notice=service)
        host.url = 'http://127.0.0.1:12345/'
        self.assertNotIn('available_version', host.status())
        service.action({'action': 'refresh'})
        status = host.status()
        (entry,) = [item for item in status['menu'] if item.get('action') == 'version']
        self.assertTrue(entry['enabled'])
        self.assertIn('3.10.0', entry['label'])
        self.assertNotIn('Release notes', json.dumps(status))
        host.handle({'action': 'version', 'url': 'https://other.invalid/'})
        browser.assert_called_once_with('http://127.0.0.1:12345/?notice=version#help')
        service.action({'action': 'skip', 'version': '3.10.0'})
        self.assertNotIn('available_version', host.status())
        del host.app.version_notice
        self.assertNotIn('available_version', host.status())
        self.assertEqual(len(self.requests), 1)
        self.assertIn('case "version": return #selector(showVersion)', desktop.TRAY_HELPER_SOURCE)
        self.assertIn('func showVersion() { send("version") }', desktop.TRAY_HELPER_SOURCE)
        # On macOS 15 the helper crashed at every start when its item came before the application.
        source = desktop.TRAY_HELPER_SOURCE
        self.assertLess(source.index('NSApplication.shared\n'), source.index('let tray = Tray('))
        # One click installs a version that is ready. On a Mac that line did nothing.
        self.assertIn('case "update": return #selector(installUpdate)', desktop.TRAY_HELPER_SOURCE)
        self.assertIn('func installUpdate() { send("update") }', desktop.TRAY_HELPER_SOURCE)

    def test_local_ui_shows_plain_notes_and_skip_through_the_authenticated_gui_api(self):
        from tests.support.web_support import node_ok, panel_script
        js = panel_script(Path(vn.__file__).parents[2] / 'ui' / 'version-notice.js')
        node_ok(r"""
const assert = require('node:assert/strict');
const lang = 'ru', currentTab = 'help';
const location = {search: '?notice=version', pathname: '/', hash: '#help'};
const history = {replaceState(a, b, path) { assert.equal(path, '/#help'); }};
function createElement(tag) {
  return {tag, style:{}, children:[], setAttribute(){},
          append(...nodes){ this.children.push(...nodes); },
          replaceChildren(...nodes){ this.children=nodes; },
          addEventListener(name, fn){this[name] = fn;},
          showModal(){this.open=true;}, close(){this.open=false;},
          scrollIntoView(){this.visible=true;},
          set innerHTML(markup){throw Error('Release notes must only be text');}};
}
const settings=createElement('section'), header=createElement('span'), body=createElement('body');
const nodes={'version-settings':settings,'version-notice':header};
const document={getElementById(id){return nodes[id];}, createElement, body, addEventListener(){}};
const calls=[];
const response={version:'3.10.0', current_version:'3.9.0', available:true, enabled:false,
                notes:'<img src=x onerror=alert(1)>', checking:false,
                url:'https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.10.0'};
async function api(path, payload) {
  assert.equal(path, '/api/version-notice');
  calls.push(payload);
  return {...response, available: payload?.action !== 'skip'};
}
""" + js + r"""
setImmediate(async () => {
  const dialog=body.children[0];
  assert.deepEqual(calls, [undefined]);
  assert.equal(settings.visible, true);
  assert.equal(dialog.open,true);
  assert.equal(header.hidden,false);
  assert.equal(dialog.children[1].textContent,response.notes);
  const [link,skip]=dialog.children[2].children;
  assert.equal(link.href,response.url);
  assert.equal(link.rel,'noopener noreferrer');
  await skip.click();
  assert.equal(header.hidden,true);
  assert.equal(dialog.open,false);
  await settings.children[3].children[0].click();
  assert.deepEqual(calls.slice(1),[{action:'skip',version:'3.10.0'},{action:'refresh'}]);
  assert.equal(header.hidden,false);
  header.children[0].click();
  assert.equal(dialog.open,true);
});
""")
