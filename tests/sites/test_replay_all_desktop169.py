"""Full offline replay in Results. Only synthetic owner records and loopback."""
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.sites import owner_fetch_har_series as series
from tests.sites import test_owner244
from tests.proxies.checks import test_personal_browser as browser
from tests.sites.test_archive232 import URL, diagnostic
from tests.sites.test_har234 import FIRST, SECOND, digest
from tests.sites.test_har240 import PLAIN, selection


def event(doc):
    raw = json.dumps(doc)
    return dict(diagnostic=raw, har_sha256=digest(raw))


def replay(items):
    return dict(mode='replay_all', series=items, confirm_replay=True,
                selection_sha256=digest(''.join(i['har_sha256'] for i in items) + ':all'))


def examples():
    return [selection(), selection(SECOND), event(diagnostic(1, 503)),
            event(diagnostic(2, 407, proxy=True)), selection(PLAIN, plain=True)]


class DesktopAll(unittest.TestCase):
    setUp = test_owner244.DesktopSeries.setUp

    def test_one_mock_for_all_verified_rows_and_private_report(self):
        items = examples()
        requests = []
        handle = httpx.MockTransport.handle_request

        def capture(mock, request):
            requests.append((mock, request.method, str(request.url)))
            return handle(mock, request)

        with patch.object(httpx.MockTransport, 'handle_request', capture):
            response = self.client.post(URL, json=replay(items))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(requests, [(requests[0][0], 'GET', series.REPLAY_URL)] * len(items))
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertNotIn('content-disposition', response.headers)
        report = response.json()
        self.assertEqual(set(report), {'kind', 'schema', 'entries'})
        self.assertEqual(report['kind'], 'offline_series_replay')
        rows = report['entries']
        self.assertEqual([r['entry'] for r in rows], [1, 2, 3, 4, 5])
        self.assertEqual([r['change'] for r in rows], ['initial', 'changed', 'failed', 'missing', 'recovered'])
        self.assertEqual([r['delivered'] for r in rows], [True, True, True, False, True])
        self.assertEqual([r['bytes'] for r in rows], [len(FIRST), len(SECOND), None, None, len(PLAIN)])
        self.assertEqual(rows[1]['fields'], ['body'])
        for marker in ('cache', 'headers', 'owner.invalid', 'replay.invalid', '17654321', 'Retry-After',
                       'a' * 32, 'application/json', 'scope', digest(FIRST), *[i['har_sha256'] for i in items]):
            self.assertNotIn(marker, response.text)
        maximum = [selection(wait=i) for i in range(1, 33)]
        self.assertEqual(len(self.client.post(URL, json=replay(maximum)).json()['entries']), 32)

    def test_confirmation_and_whole_set_before_first_replay(self):
        items = examples()
        valid = replay(items)
        self.assertEqual(self.client.post(URL, json=valid, headers={'X-Workbench-Token': ''}).status_code, 403)
        invalid = [dict(valid, confirm_replay=flag) for flag in (1, 'true', False, None)]
        invalid += [dict(valid, entry=1), dict(valid, path='PRIVATE'), dict(valid, confirm_get=True),
                    dict(valid, series=items[::-1]), dict(valid, series=items[:-1]), dict(valid, mode='exchange'),
                    dict(valid, selection_sha256=test_owner244.replay(items, 1)['selection_sha256'])]
        invalid += [{k: v for k, v in valid.items() if k != key} for key in valid]
        first, _, failure, refused, last = items
        bad_diagnostic = diagnostic(3)
        bad_diagnostic['log']['entries'][0]['response']['content']['text'] = 'PRIVATE'
        invalid += [replay(rows) for rows in (
            [first], [first] * 33, [first, first], [refused, first, failure], [failure, first, failure],
            [failure, event(diagnostic(5, scope='d' * 64))], [first, event(bad_diagnostic)],
            [first, dict(failure, fixture_sha256=digest(FIRST))], [first, dict(failure, diagnostic='PRIVATE')],
            [first, dict(last, har_sha256='0' * 64)], [first, dict(last, text_sha256=digest(SECOND))],
            [first, dict(last, har=last['har'] + ' ')], [first, selection('{"secret":"PRIVATE"}')])]
        with patch.object(series, '_series_transport') as build:
            for payload in invalid:
                result = self.client.post(URL, json=payload)
                self.assertEqual((result.status_code, result.json()), (400, {'code': 'invalid_archive'}))
            build.assert_not_called()

    def test_last_delivery_mismatch_returns_no_partial_report(self):
        items = [selection(), selection(SECOND)]
        wrong = httpx.Response(200, headers={'Content-Type': 'application/json'}, content=FIRST.encode())
        with patch.object(httpx.MockTransport, 'handle_request', return_value=wrong) as send:
            result = self.client.post(URL, json=replay(items))
        self.assertEqual(send.call_count, 2)
        self.assertEqual((result.status_code, result.json()), (400, {'code': 'invalid_archive'}))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class BrowserAll(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_cancel_replay_compare_export_and_invalidate(self):
        from playwright.sync_api import expect
        page = self.page
        requests, downloads = [], []
        page.on('request', lambda r: requests.append(r) if r.url.endswith((URL, '/api/fetch')) else None)
        page.on('download', lambda item: downloads.append(item))
        page.locator('button.nav[data-tab=results]').click()
        panel = page.locator('#owner-exchange-panel')
        panel.locator('summary').click()
        run = panel.get_by_role('button', name='Replay entire series offline')
        status = panel.get_by_role('status')
        pins = panel.locator('input[type=password]')
        items = examples()
        expect(run).to_have_count(0)
        for index, item in enumerate(items):
            if index:
                panel.get_by_role('button', name='Add exchange to series').click()
                expect(run).to_be_disabled()
            raw = item.get('har') or item['diagnostic']
            picker = panel.locator('input[type=file]').nth(index)
            picker.set_input_files(dict(name='PRIVATE.har', mimeType='application/json', buffer=raw.encode()))
            expect(picker).to_have_value('')
            pins.nth(2 * index).fill(item['har_sha256'])
            key = next(k for k in ('diagnostic', 'fixture_sha256', 'text_sha256') if k in item)
            panel.locator('select').nth(index).select_option(key)
            if key == 'diagnostic':
                expect(pins.nth(2 * index + 1)).to_be_disabled()
            else:
                pins.nth(2 * index + 1).fill(item[key])

        page.once('dialog', lambda d: d.dismiss())
        run.click()
        self.assertFalse(requests)
        page.on('dialog', lambda d: d.accept())
        pins.nth(9).fill('0' * 64)
        run.click()
        expect(status).to_contain_text('Replay failed')
        self.assertFalse(requests)
        pins.nth(9).fill(items[-1]['text_sha256'])
        with page.expect_response('**' + URL) as received:
            run.click()
        response = received.value.json()
        expect(status).to_contain_text('Verified all 5 entries')
        self.assertEqual([r.post_data_json for r in requests], [replay(items)])
        self.assertNotIn('PRIVATE', requests[0].post_data)
        self.assertFalse(downloads)
        rows = panel.locator('tbody tr')
        expect(rows).to_have_count(5)
        for index, text in enumerate(['Initial', 'Changed', 'Failed', 'Response lost', 'Recovered']):
            expect(rows.nth(index)).to_contain_text(text)
        expect(rows.nth(1)).to_contain_text('Verified response body')
        expect(rows.nth(2)).to_contain_text('Delivered')
        expect(rows.nth(3)).to_contain_text('No response')
        expect(rows.get_by_role('button')).to_have_count(3)
        for marker in ('PRIVATE', 'cache', 'owner.invalid', '17654321', digest(FIRST), items[0]['har_sha256']):
            self.assertNotIn(marker, panel.inner_text())
        for entry, name, body in [(2, 'response-2.json', SECOND), (5, 'response-5.txt', PLAIN)]:
            with page.expect_download() as save:
                rows.nth(entry - 1).get_by_role('button').click()
            self.assertEqual(save.value.suggested_filename, name)
            self.assertEqual(save.value.path().read_bytes(), body.encode())
        self.assertEqual(len(requests), 1)
        forged = list(response['entries'])
        forged[-1] = dict(forged[-1], change='unchanged')
        for entries in (response['entries'][:-1], forged):
            page.route('**' + URL, lambda route: route.fulfill(json=dict(response, entries=entries)), times=1)
            with page.expect_response('**' + URL):
                run.click()
            expect(status).to_contain_text('Replay failed')
            expect(rows).to_have_count(0)
        pending = []
        page.route('**' + URL, lambda item: pending.append(item), times=1)
        with page.expect_request('**' + URL):
            run.click()
        panel.get_by_role('button', name='Clear').click()
        with page.expect_response('**' + URL):
            pending.pop().fulfill(json=response)
        expect(rows).to_have_count(0)
        expect(status).to_be_empty()
        expect(run).to_have_count(0)
        self.assertEqual(len(downloads), 2)
