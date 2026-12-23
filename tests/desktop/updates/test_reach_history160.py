"""Offline comparison of untrusted Workbench check histories. No live check or TLS keys."""
import json
import os
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench.desktop.updates import version_notice
from tests.project import test_reach_panel140 as panel
from tests.vpn import test_vpn_preview as fixture


SETUP = r"""
const comparison = window.pwbReachHistory();
comparison.open = true;
const [, , field, actions, feedback, output] = comparison.nodes;
const [picker] = field.nodes, [save, clear] = actions.nodes;
const ok = 'confirmed', absent = 'no_request', lost = 'no_return';
function history(values, state='partial', family=4, ports=[8443, 8445, 8444]) {
  const attempts = values.map(results => ({results, rtt_ms:results ? 123 : null}));
  const reports = values.filter(Boolean).length;
  return {state, family, started:values.length, reports, missing:values.length - reports,
    ports:ports.map((port, i) => {
      const row = {port, confirmed:0, no_return:0, no_request:0};
      for (const result of values) if (result) row[result[i]]++;
      return row;
    }), attempts};
}
const base = history([[ok, ok, absent]]);
async function add(value) {
  picker.files = [value instanceof Blob || value?.arrayBuffer ? value :
    new Blob([typeof value === 'string' ? value : JSON.stringify(value)])];
  picker.dispatchEvent(new Event('change'));
  await flush();
  assert.equal(picker.value, '');
  assert.deepEqual(requests, []);
}
async function reject(value, reason='badFile') {
  await add(value);
  assert.equal(feedback.textContent, 'reach.' + reason);
  assert.equal(output.nodes.length, 0);
  assert.equal(save.disabled, true);
}
"""


@unittest.skipUnless(shutil.which('node'), 'node required')
class Histories(unittest.TestCase):
    run_js = panel.ReachPanel.run_js

    def test_strict_external_schema_counts_order_and_limits(self):
        self.run_js(SETUP + r"""
        const text = JSON.stringify(base);
        let oversizeRead = false;
        for (const value of [
          null, [], {}, '', 'not json', new Blob([Uint8Array.of(0xff)]),
          text.replace('"family":4', '"family":6,"family":4'),
          text.replace('"port":8443', '"port":8443.00000000000000000001'),
          text.replace('"rtt_ms":123', '"rtt_ms":123,"rtt_ms":123'),
          text.replace('"no_request":1', '"no_request":0'),
          {...base, family:'4'}, {...base, state:'confirmed'}, {...base, state:'pending'},
          {...base, state:'expired'}, {...base, started:2}, {...base, reports:false}, {...base, missing:1},
          {...base, extra:'private-marker'}, {...base, ports:[...base.ports, base.ports[0]]},
          history([], 'expired', 6), history([null, [ok, ok, absent]], 'revoked'),
          history([null], 'partial'), history([[ok, ok, ok]]), history([[absent, absent, absent]]),
          history(Array(4).fill([ok, ok, absent])), history([[ok, ok]]),
          history([[ok, ok, absent]], 'partial', 4, [8443,8444,8444]),
          history([[ok, ok, absent]], 'partial', 4, [1023,8444,65535]),
          history([[ok, ok, absent]], 'partial', 4, [1024,8444,65536]),
          text.replace('"no_request"]','"__proto__"]'), text.replace('"no_request"]','"constructor"]'),
          text.replace('"rtt_ms":123', '"rtt_ms":123,"device":"private-marker"'),
          text.replace('"port":8443', '"port":8443,"__proto__":{}'),
          text.replace('"rtt_ms":123','"rtt_ms":-1'),
          text.replace('"rtt_ms":123','"rtt_ms":20001'),
          JSON.stringify(history([[ok, ok, absent],[ok, ok, absent]])).replaceAll(':123', ':15000'),
          {size:8193, arrayBuffer() { oversizeRead = true; }}
        ]) await reject(value);
        assert.equal(oversizeRead, false);
        for (const portSet of [[8443,8444,8445],[8443,8445,8446]]) {
          await add(base);
          await reject(history([[ok, ok, absent]], 'partial', 4, portSet), 'scopeMismatch');
        }
        await add(base);
        await reject(history([[ok, ok]], 'confirmed', 4, [8443,8445]), 'scopeMismatch');
        for (const family of [6, null]) {
          await add(base);
          await reject({...base, family}, 'scopeMismatch');
        }
        """)

    def test_adjacent_attempts_only_and_missing_or_unused_break_the_sequence(self):
        self.run_js(SETUP + r"""
        let download;
        URL.createObjectURL = blob => { download = blob; return 'blob:local'; };
        await add(base);
        await add(history([[ok, lost, absent], [ok, ok, ok]], 'confirmed'));
        await add(history([], 'revoked', null));
        await add(history([[ok, absent, ok], null], 'expired'));
        await add(history([[ok, ok, ok]], 'confirmed'));
        save.click();
        const result = JSON.parse(await download.text());
        assert.deepEqual(result.ports[1],
          {port:8445, confirmed:3, no_request:1, no_return:1, lost:1, restored:1});
        assert.deepEqual(result.sessions[1].attempts[0].changes, ['unchanged','lost','unchanged']);
        assert.deepEqual(result.sessions[1].attempts[1].changes, ['unchanged','restored','restored']);
        assert.deepEqual(result.sessions[3].attempts[0].changes, [null,null,null]);
        assert.equal(result.sessions[3].attempts[1].changes, null);
        assert.deepEqual(result.sessions[4].attempts[0].changes, [null,null,null]);
        assert.deepEqual([result.started, result.reports, result.missing], [6,5,1]);
        assert.deepEqual(requests, []);
        """)

    def test_reset_during_read_duplicate_and_file_cap(self):
        self.run_js(SETUP + r"""
        let resolve;
        await add({size:512, arrayBuffer:() => new Promise(r => resolve = r)});
        clear.click();
        resolve(await new Blob([JSON.stringify(base)]).arrayBuffer());
        await flush();
        assert.equal(output.nodes.length, 0);
        assert.equal(save.disabled, true);
        await add(base);
        await add(JSON.stringify(base, null, 2));
        assert.match(feedback.textContent, /^1\/12.*personal.duplicate/);
        for (let i=1; i<12; ++i) await add(JSON.stringify(base).replace(':123', ':' + i));
        assert.match(feedback.textContent, /^12\/12/);
        assert.equal(picker.disabled, true);
        comparison.open = false;
        comparison.dispatchEvent(new Event('toggle'));
        assert.equal(output.nodes.length, 0);
        assert.equal(picker.disabled, false);
        assert.equal(save.disabled, true);
        """)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
class Browser(unittest.TestCase):
    setUp = fixture.DesktopPreview.setUp
    start = fixture.DesktopPreview.start

    def test_export_reload_then_compare_locally_without_sharing(self):
        from playwright.sync_api import expect, sync_playwright

        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        client = self.start()
        base = str(client.base_url).rstrip('/') + '/'
        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block', accept_downloads=True)
        self.addCleanup(context.close)
        context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
        page = context.new_page()
        page.set_default_timeout(9000)
        page.goto(base + '#sources')
        setup = page.locator('#vpn-preview').get_by_role('button', name='VPN setup', exact=True)
        path = '/api/personal/vpn-preview'
        status = client.post(path, json={'action': 'status'}).json()
        ports = [8443, 8445, 8444]
        ok = 'confirmed'
        snapshots = [
            ('partial', [[ok, ok, 'no_request']]),
            ('confirmed', [[ok, 'no_return', 'no_return'], [ok, ok, ok]]),
            ('expired', [None]), ('partial', [[ok, 'no_request', ok]]), ('revoked', [])]

        def fixture_reply(route):
            if route.request.post_data_json['action'] == 'status':
                return route.fulfill(json=status | {'share': 'ready'})
            if route.request.post_data_json['action'] != 'reach-status':
                return route.continue_()
            state, checks = snapshots[index]
            last = (checks and checks[-1]) or [state] * 3
            entries = [dict(port=p, state='failed', request_received=v == 'no_return')
                       if v.startswith('no_') else dict(port=p, state=v) for p, v in zip(ports, last)]
            attempts = [dict(rtt_ms=42 if results else None, results=results) for results in checks]
            route.fulfill(json=dict(id='a' * 32, seconds=0, state=state, rtt_ms=42 if state in (ok, 'partial') else None,
                                    configured_ports=ports, entries=entries,
                                    session=dict(family=4 if checks else None, attempts=attempts)))

        page.route(base.rstrip('/') + path, fixture_reply)
        index = 0
        setup.click()
        saved = []
        for index in range(len(snapshots)):
            if index:
                with page.expect_response(lambda r: r.url.endswith(path) and
                                           r.request.post_data_json['action'] == 'reach-status'):
                    page.locator('#reach-refresh').click()
            with page.expect_download() as downloaded:
                page.locator('#reach-export').click()
            target = self.home / f'private-marker-{index}.json'
            downloaded.value.save_as(target)
            saved.append(target)
        page.unroute(base.rstrip('/') + path)
        page.reload()
        setup.click()
        panel = page.locator('#reach-compare')
        panel.get_by_text('Compare saved HTTPS checks', exact=True).click()
        expect(page.locator('#reach-issue')).to_have_count(0)
        requests = []

        def record(req):
            # The parent VPN panel keeps polling while open, independently of this section.
            if req.method == 'POST' and not (req.url == base.rstrip('/') + path and
                                             req.post_data_json == {'action': 'wake-status'}):
                requests.append(req.url)

        page.on('request', record)
        picker = panel.locator('input')
        for i, target in enumerate(saved, 1):
            picker.set_input_files(target)
            expect(panel.get_by_role('status')).to_contain_text(f'{i}/12')
        expect(panel).to_contain_text('Started · 5 · Reports · 4 · Without report · 1')
        expect(panel).to_contain_text('Confirmation lost since the previous check')
        expect(panel).to_contain_text('Confirmation restored')
        expect(panel).to_contain_text('No report received')
        self.assertNotIn('private-marker', panel.inner_html())
        save = panel.get_by_role('button', name='Save comparison (JSON)')
        with page.expect_download() as downloaded:
            save.click()
        self.assertEqual(downloaded.value.suggested_filename, 'https-comparison.json')
        raw = downloaded.value.path().read_text()
        result = json.loads(raw)
        self.assertEqual(result['ports'][1], dict(port=8445, confirmed=2, no_return=1, no_request=1, lost=1, restored=1))
        self.assertEqual(result['sessions'][1]['attempts'][0]['changes'], ['unchanged', 'lost', 'changed'])
        self.assertEqual(result['sessions'][3]['attempts'][0]['changes'], [None] * 3)
        self.assertFalse(result['same_device_verified'])
        self.assertEqual(result['order'], 'user_supplied')
        for marker in ('private-marker', 'a' * 32, '127.0.0.1', '://'):
            self.assertNotIn(marker, raw)
        picker.set_input_files(downloaded.value.path())
        expect(panel).to_contain_text('Invalid check history')
        expect(save).to_be_disabled()
        expect(panel.locator('li')).to_have_count(0)
        self.assertEqual(requests, [])
