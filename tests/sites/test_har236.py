"""One fresh, signed comparison of a saved journal row on two loopback routes."""
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.sites import owner_fetch, web_bot_auth
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.sites import test_history201 as fixture, test_signed226 as pair
from tests.sites import test_web_bot_https as wire
from tests.sites.test_archive232 import URL


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class JournalRecheck(unittest.TestCase):
    configure = pair.SignedFailover.configure
    cli = fixture.TestVerifiedHistory.cli

    def setUp(self):
        self.enterContext(patch.dict(os.environ, {fixture.SETTING: fixture.DIGEST}))
        pair.SignedFailover.setUp(self)
        self.enterContext(patch.object(tls, '_EchoHandler', fixture._Origin))
        self.server.answers = [(200, fixture.BODY, [fixture.CONSENT])] * 4
        self.client = self.desktop.client
        self.cli(0, self.before, *fixture.FLAGS, '--fixture-log')
        self.cli(0, self.after, *fixture.FLAGS, '--append-fixture', str(self.before))
        self.raw = self.after.read_text()
        self.rows = json.loads(self.raw)['log']['entries']

    def prepare(self, raw=None, entry=1):
        return self.client.post(URL, json=dict(mode='journal_reference', entry=entry, har=self.raw if raw is None else raw))

    def selection(self, entry=1, raw=None):
        reply = self.prepare(raw, entry)
        self.assertEqual(reply.status_code, 200, reply.text)
        return dict(recheck_journal=reply.json()['journal'], entry=entry, confirm_get=True)

    def submit(self, request):
        return self.client.post('/api/fetch', json=request)

    def test_get_only_via_second_with_fresh_signature_and_selected_timing(self):
        for entry in (2, 1):
            request = self.selection(entry)
            with patch.object(owner_fetch, 'fetch', wraps=owner_fetch.fetch) as send:
                reply = self.submit(request)
            self.assertEqual(reply.status_code, 200, reply.text)
            send.assert_called_once()
            self.assertEqual(send.call_args.kwargs['port'], self.secondary.port)
            report = reply.json()
            self.assertEqual(report['entry'], entry)
            self.assertEqual(report['before']['time_ms'], self.rows[entry - 1]['time'])
            self.assertEqual(report['after']['received_bytes'], len(fixture.BODY))
            for key, delta in [('time_ms', 'delta_ms'), ('wait_ms', 'wait_delta_ms')]:
                self.assertEqual(report[delta], round(report['after'][key] - report['before'][key], 3))
            for secret in ('signature', 'probe-a', 'headers', self.capability, self.target, fixture.DIGEST,
                           request['recheck_journal'], 'database', 'owner.invalid', self.other, 'scope'):
                self.assertNotIn(secret, reply.text)
            self.assertEqual(self.submit(request).status_code, 403)
        self.assertEqual(self.after.read_text(), self.raw)
        self.assertEqual((len(self.server.tunnels), len(self.server.requests)), (4, 4))
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        signatures = set()
        for path, headers in self.server.requests:
            self.assertEqual(path, '/ready')
            self.assertTrue(verifier.verify('GET', self.target, list(headers.items())))
            fields = httpx.Headers(headers)
            self.assertEqual(fields['x-workbench-marker'], 'probe-a')
            self.assertEqual(fields['accept-language'], 'en')
            signatures.add(fields['signature'])
            for name in ('cookie', 'authorization', 'proxy-authorization', 'x-workbench-fetch-token'):
                self.assertNotIn(name, fields)
        self.assertEqual(len(signatures), 4)

    def test_invalid_documents_unconfirmed_or_modified_rows_and_scope(self):
        for change in (dict(url=self.target), dict(headers=[dict(name='Cookie', value='PRIVATE')]),
                       dict(method='POST'), dict(cookies=[dict(name='password', value='PRIVATE')])):
            bad = json.loads(self.raw)
            bad['log']['entries'][0]['request'].update(change)
            self.assertEqual(self.prepare(json.dumps(bad)).json(), dict(code='invalid_archive'))
        self.assertEqual(self.prepare(self.raw.replace('"log":', '"log":0,"log":')).status_code, 400)
        bad = json.loads(self.raw)
        bad['log']['entries'][1]['time'] += 1
        self.assertEqual(self.submit(self.selection(1, json.dumps(bad))).status_code, 403)
        valid = self.selection()
        for change in (dict(confirm_get=False), dict(confirm_get=1), dict(entry=True), dict(entry=0),
                       dict(url=self.target), dict(headers={}), dict(retries=1), dict(compare_group=self.other)):
            self.assertEqual(self.submit(dict(valid, **change)).status_code, 400)
        self.assertEqual(self.submit({k: v for k, v in valid.items() if k != 'confirm_get'}).status_code, 400)
        for changes in (dict(_allow_har=False), dict(_compare_group=None), dict(_url=self.target + '/other'),
                        dict(_fixture_sha256='0' * 64), dict(_presets={})):
            with patch.multiple(self.service, **changes):
                self.assertEqual(self.submit(valid).status_code, 403)
        self.assertEqual(self.submit(dict(valid, entry=3)).status_code, 403)
        self.assertEqual(self.submit(dict(valid, entry=2)).status_code, 403)
        with httpx.Client(base_url=self.client.base_url, trust_env=False) as script:
            reply = script.post(URL, json=dict(mode='journal_reference', entry=1, har=self.raw),
                                headers={'X-Workbench-Fetch-Token': self.capability})
            self.assertEqual(reply.status_code, 403)
        self.assertEqual(len(self.server.tunnels), 2)

    def test_pause_stale_and_replaced_binding(self):
        request = self.selection()
        saved = next(iter(self.service._journal_entries.values()))
        with patch.object(self.service, '_retry_at', saved.expires):
            response = self.submit(request)
            self.assertEqual(response.status_code, 429)
            self.assertIn('retry-after', response.headers)
        saved.expires = 0
        self.assertEqual(self.submit(request).status_code, 403)
        request = self.selection(2)
        self.manager.action(dict(action='stop', id=self.other))
        self.assertEqual(self.submit(request).status_code, 409)
        self.manager.action(dict(action='start', id=self.other))
        self.assertEqual(self.submit(request).status_code, 403)
        self.assertEqual(len(self.server.tunnels), 2)

    def test_monitor_export_and_clear_revokes_the_saved_row(self):
        with patch.multiple(self.service, _allow_monitor=True, _allow_fixture_monitor=True):
            self.server.answers *= 2
            control = dict(group=self.body['group'], record_har=True, fixture_sha256=fixture.DIGEST)
            for _ in range(2):
                reply = self.submit(dict(self.body, **control, preset='health', har_monitor='append'))
                self.assertEqual(reply.status_code, 200)
            exported = self.submit(dict(control, har_monitor='export'))
            self.assertEqual(exported.status_code, 200)
            self.assertEqual(self.submit(self.selection(1, exported.text)).status_code, 200)
            second = self.selection(2, exported.text)
            self.assertEqual(self.submit(dict(control, har_monitor='clear')).json(), dict(cleared=2))
            self.assertEqual(self.submit(second).status_code, 403)
            self.assertEqual(len(self.server.tunnels), 5)

    def test_changed_body_and_service_wait_never_retry(self):
        self.server.answers = [(200, b'{"ok":false}', [fixture.CONSENT]), (429, b'', [('Retry-After', '120')])]
        request = self.selection()
        self.assertEqual(self.submit(request).json(), dict(code='fetch_failed'))
        self.assertEqual(self.submit(request).status_code, 403)
        reply = self.submit(self.selection(2))
        self.assertEqual(reply.status_code, 502)
        self.assertIn('retry-after', reply.headers)
        self.assertEqual(self.client.post('/api/fetch', json=self.body).status_code, 429)
        self.assertEqual(len(self.server.tunnels), 4)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_confirmation_clear_and_result(self):
        from playwright.sync_api import expect, sync_playwright
        url = f'http://127.0.0.1:{self.desktop.server.server_port}/'
        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        requests, dialogs, errors = [], [], []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('request', lambda r: requests.append(r) if r.url.endswith((URL, '/api/fetch')) else None)
        page.goto(url + '#sources')
        page.locator('button.nav[data-tab=results]').click()
        panel = page.locator('#owner-recheck-panel')
        panel.locator('summary').click()
        submit = panel.get_by_role('button', name='Recheck selected GET')
        expect(submit).to_be_disabled()
        panel.locator('input[type=file]').set_input_files(self.after)
        expect(submit).to_be_enabled()
        panel.locator('select').select_option('2')
        page.once('dialog', lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
        submit.click()
        self.assertIn('entry 2', dialogs[0])
        self.assertEqual(requests, [])
        page.once('dialog', lambda dialog: dialog.accept())
        submit.click()
        expect(panel.get_by_role('status')).to_contain_text('Entry 2 · Both responses match')
        expect(panel.get_by_role('table')).to_contain_text('Wait for headers')
        self.assertEqual(len(requests), 2)
        self.assertEqual(set(requests[1].post_data_json), {'entry', 'recheck_journal', 'confirm_get'})
        self.assertEqual(len(self.server.requests), 3)
        for secret in (self.after.name, self.capability, self.target, 'owner.invalid', fixture.DIGEST,
                       'database', requests[1].post_data_json['recheck_journal']):
            self.assertNotIn(secret, panel.inner_html())
            self.assertNotIn(secret, page.evaluate('() => JSON.stringify([localStorage,sessionStorage])'))
        panel.locator('select').select_option('1')
        expect(panel.get_by_role('table')).to_have_count(0)
        deferred = []
        page.route('**' + URL, lambda route: deferred.append(route))
        page.once('dialog', lambda dialog: dialog.accept())
        with page.expect_request('**' + URL):
            submit.click()
        panel.get_by_role('button', name='Clear').click()
        with page.expect_response('**' + URL):
            deferred[0].continue_()
        expect(submit).to_be_disabled()
        expect(panel.get_by_role('status')).to_be_empty()
        panel.locator('input[type=file]').set_input_files(self.after)
        expect(submit).to_be_enabled()
        page.locator('button.nav[data-tab=sources]').click()
        page.locator('button.nav[data-tab=results]').click()
        expect(submit).to_be_disabled()
        self.assertEqual(len(requests), 3)
        self.assertEqual(len(self.server.requests), 3)
        self.assertEqual(errors, [])
