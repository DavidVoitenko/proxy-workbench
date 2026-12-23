"""Saved checks through Desktop, with offline synthetic captures only."""
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import domain_blocklist
from proxy_workbench.vpn import admission as vpn_admission
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_policy210 as cli, test_vpn_preview as desktop

URL = '/api/vpn-trust'


class Review(unittest.TestCase):
    setUp = desktop.DesktopPreview.setUp
    start = desktop.DesktopPreview.start

    def test_disabled_and_session_required(self):
        client = self.start(False)
        self.assertNotIn('vpn-trust.js', client.get('/').text)
        self.assertEqual(client.post(URL, json={}).status_code, 404)
        self.assertEqual(client.post(URL, json={}, headers={'X-Workbench-Token': ''}).status_code, 403)


class Compare(unittest.TestCase):
    setUp = cli.AdmissionHistory.setUp
    batch = cli.AdmissionHistory.batch
    run_cli = cli.AdmissionHistory.run_cli
    start = desktop.DesktopPreview.start

    def test_same_result_as_cli_no_file_access_or_route_controls(self):
        history = [self.batch(cli.attempts()[:10]), self.batch(cli.attempts()[10:-1])]
        expected = self.run_cli(*history)
        self.home = self.base / 'desktop'
        self.home.mkdir()
        client = self.start()
        payload = dict(target=cli.TARGET, app='ci-build', transport='tcp', policy=json.dumps(self.policy),
                       blocklist=None, reference=json.dumps(self.reference), measurements=json.dumps(self.current),
                       history=list(map(json.dumps, history)))
        read = self.enterContext(patch.object(vpn_admission.integrity, '_read_stable', side_effect=AssertionError))
        reply = client.post(URL, json=payload)
        self.assertEqual(reply.json(), expected)
        self.assertIn('no-store', reply.headers['cache-control'])
        denied = domain_blocklist.Blocklist(['api.example.test'], []).document()
        report = client.post(URL, json=dict(payload, blocklist=json.dumps(denied))).json()
        for entry in report['exits'][0]['classes'].values():
            self.assertEqual(entry['action'], 'block')
            self.assertIn('domain_blocked', entry['reasons'])
        for change, code in [
            (dict(trust='own'), 'invalid_request'), (dict(action='connect'), 'invalid_request'),
            (dict(history=['{}'] * 9), 'invalid_request'), (dict(policy=self.policy), 'invalid_request'),
            (dict(transport='auto'), 'invalid_request'), (dict(blocklist='{}'), 'invalid_blocklist'),
            (dict(reference='/PRIVATE/path'), 'invalid_reference'),
            (dict(measurements='{"schema":1,' + payload['measurements'][1:]), 'invalid_measurements'),
            (dict(history=[payload['measurements']]), 'invalid_measurements'),
            (dict(history=[json.dumps(dict(history[0], network_id='f' * 64))]), 'network_mismatch'),
        ]:
            reply = client.post(URL, json=dict(payload, **change))
            self.assertIn(reply.status_code, (400, 409))
            self.assertEqual(reply.json()['code'], code)
            self.assertNotIn('PRIVATE', reply.text)
        read.assert_not_called()


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_batch_history_protection_and_clear(self):
        from playwright.sync_api import expect

        clock = self.enterContext(patch.object(vpn_admission, 'time'))
        clock.time.return_value = cli.NOW
        page = self.page
        area = page.locator('#vpn-trust')
        area.locator('summary').click()
        run = area.get_by_role('button', name='Check saved measurements')
        expect(run).to_be_disabled()
        area.get_by_label('Application ID').fill('ci-build')
        target = area.get_by_label('Host, IP or URL')
        target.fill(cli.TARGET)

        def upload(name, *documents):
            area.get_by_label(name).set_input_files([
                dict(name=f'PRIVATE-{i}.json', mimeType='application/json', buffer=json.dumps(doc).encode())
                for i, doc in enumerate(documents)])

        page_body, file_body = cli.capture(b'PRIVATE page'), cli.capture(b'file')
        common = dict(schema=1, network_id=cli.NETWORK)
        second = 'b' * 64
        upload('Destination policy', dict(schema=1, app='ci-build', exit_ids=[cli.ID, second],
                                          rules=[dict(match='*.example.test', action='allow')],
                                          sensitive_domains=dict(finance=['bank.example.test'])))
        upload('Independent reference', dict(**common, page=page_body, file=file_body, own_ips=[cli.OTHER],
               screening=dict(at=cli.NOW, checked=[cli.IP], hosting=[cli.IP], xbl=[], sbl=[], firehol1=[])))

        def batch(rows):
            return dict(**common, captures=[page_body, file_body], exits=rows)

        upload('Current measurements', batch([dict(exit_id=key, attempts=cli.attempts()[-1:])
                                              for key in (cli.ID, second)]))
        older = cli.attempts()[:-1]
        bad = dict(older[0], page=1, at=cli.NOW - 90000)
        upload('Earlier measurements',
               batch([dict(exit_id=second, attempts=[bad]), dict(exit_id=cli.ID, attempts=older[:1])]),
               batch([dict(exit_id=key, attempts=older[1:]) for key in (cli.ID, second)]))
        with page.expect_response(lambda reply: reply.url.endswith(URL)) as received:
            run.click()
        reply = received.value
        self.assertNotIn('PRIVATE-', reply.request.post_data)
        for marker in (cli.IP, cli.NETWORK, cli.ID, 'PRIVATE', 'example.test', 'ci-build', page_body['body']):
            self.assertNotIn(marker, reply.text())
        expect(area).to_contain_text('Exits 2 · Excluded for mismatches 1')
        expect(area).to_contain_text('From history 20')
        expect(area.locator('h4')).to_have_text([name + ' · Needs separate review'
                                                  for name in ('Personal exit', 'Verified node', 'Untrusted proxy')])
        expect(area).to_contain_text('The policy excludes third-party exits.')
        area.get_by_label('Exit number in current file').select_option('2')
        expect(area).to_contain_text('History differs from the reference')
        expect(area.locator('li')).to_have_text(['Page body changed.'] * 3)
        target.fill('https://bank.example.test')
        expect(area.locator('h4')).to_have_count(0)
        run.click()
        expect(area).to_contain_text('Protected destination')
        expect(area.locator('li')).to_have_text(['Protected services cannot use third-party exits.'] * 2)
        area.get_by_label('Transport').select_option('quic')
        run.click()
        expect(area).to_contain_text('This policy permits TCP only.')
        expect(area).not_to_contain_text('workspace.')
        area.get_by_role('button', name='Clear inputs and results').click()
        expect(target).to_have_value('')
        expect(run).to_be_disabled()
        expect(area.locator('h4')).to_have_count(0)
        page.locator('#lang-toggle').click()
        page.locator('#lang-menu [data-code=ru]').click()
        expect(area.locator('summary')).to_have_text('Проверить доверие к выходам')
        area.locator('summary').click()
        expect(area).to_contain_text('Не передавайте через чужие узлы')
        expect(area).not_to_contain_text('workspace.')
