"""Numbered offline replay of a checked series. Synthetic HARs and loopback only."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.sites import owner_fetch_har_series as series
from tests.proxies.checks import test_personal_browser as browser
from tests.sites import test_replay242
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.sites.test_archive232 import URL
from tests.sites.test_har234 import FIRST, SECOND, digest
from tests.sites.test_har240 import PLAIN, selection


def replay(items, entry):
    binding = digest(''.join(item['har_sha256'] for item in items) + ':' + str(entry))
    return dict(mode='replay', series=items, entry=entry, selection_sha256=binding, confirm_replay=True)


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class SeriesCLI(unittest.TestCase):
    setUp = test_replay242.OfflineReplay.setUp
    save = test_replay242.OfflineReplay.save
    invoke = test_replay242.OfflineReplay.invoke

    def commands(self):
        second = selection(PLAIN, plain=True)
        self.other = self.home / 'second.har'
        self.other.write_bytes(second['har'].encode())
        self.other.chmod(0o600)
        return ['--replay-series', self.path, self.data['har_sha256'], 'json', digest(FIRST),
                '--replay-series', self.other, second['har_sha256'], 'text', digest(PLAIN),
                '--entry', '2', '--confirm-replay', '--output', self.output]

    def test_numbered_output_permissions_and_no_overwrite(self):
        args = self.commands()
        for index, body, media in [(1, FIRST, 'application/json'), (2, PLAIN, 'text/plain')]:
            result = self.home / ('response-' + str(index))
            args[11], args[-1] = str(index), result
            with patch.object(series, 'replay_once', wraps=series.replay_once) as run:
                self.assertEqual(self.invoke(0, *args), dict(kind='offline_replay', entry=index, entries=2,
                                 status=200, result='success', body_sha256=digest(body), bytes=len(body),
                                 content_type=media))
                run.assert_called_once()
                self.invoke(2, *args)
                run.assert_called_once()
            self.assertEqual(result.read_bytes(), body.encode())
            self.assertEqual(result.stat().st_mode & 0o777, 0o600)

    def test_reject_unverified_neighbour_invalid_options_and_changed_response(self):
        args = self.commands()
        bad = [args[5:], args[:5] * 33 + args[10:], args[:10] + args[12:], args[:12] + args[13:],
               args[:-2], args + ['--entry', '1'], args + ['--confirm-get'], args + ['--port', '8765'],
               args + ['--fixture-sha256', digest(FIRST)], args + ['--exchange'], args + self.args[:3]]
        for index, value in [(11, '0'), (11, '3'), (11, '-1'), (11, '1.5'), (3, 'text'), (8, 'plain'),
                             (4, digest(SECOND)), (2, '0' * 64), (9, digest(FIRST))]:
            bad.append(args[:index] + [value] + args[index + 1:])
        with patch.object(series, 'replay_once') as run:
            for command in bad:
                self.invoke(2, *command)
            self.path.chmod(0o644)
            self.invoke(2, *args)
            self.path.chmod(0o600)
            self.path.write_text(self.data['har'] + ' ')
            self.invoke(2, *args)
            run.assert_not_called()
        self.save(selection())
        wrong = httpx.Response(200, headers={'Content-Type': 'text/plain'}, content=PLAIN.replace('hit', 'bad'))
        with patch.object(series, 'replay_once', return_value=wrong):
            self.invoke(2, *args)
        self.assertFalse(self.output.exists())


class DesktopSeries(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(server.close)
        self.client = server.client
        self.assertIsNone(server.app.owner_fetch)

    def test_all_checked_one_replayed_in_order(self):
        items = [selection(), selection(PLAIN, plain=True), selection(SECOND.rstrip())]
        with patch.object(series, 'replay_once', wraps=series.replay_once) as run:
            view = self.client.post(URL, json=dict(mode='exchange', series=items))
            self.assertEqual(view.status_code, 200)
            self.assertEqual([r['received_bytes'] for r in view.json()['entries']],
                             list(map(len, (FIRST, PLAIN, SECOND.rstrip()))))
            for item in items:
                self.assertNotIn(item['har_sha256'], view.text)
            run.assert_not_called()
            response = self.client.post(URL, json=replay(items, 3))
            self.assertEqual(response.content, SECOND.rstrip().encode())
            self.assertEqual(response.headers['content-type'], 'application/json')
            run.assert_called_once()
            with self.assertRaises(ValueError):
                series.replay_once(run.call_args.args[0])
        maximum = [selection(wait=n) for n in range(1, 33)]
        self.assertEqual(self.client.post(URL, json=replay(maximum, 32)).content, FIRST.encode())

    def test_reordered_or_unchecked_entries_and_malformed_consent_fail_closed(self):
        first, last = selection(), selection(SECOND)
        items = [first, last]
        valid = replay(items, 2)
        self.assertEqual(self.client.post(URL, json=valid, headers={'X-Workbench-Token': ''}).status_code, 403)
        altered = first['har'].replace('owner.invalid', 'PRIVATE')
        reencoded = json.dumps(json.loads(first['har']), sort_keys=True)
        bad_series = [[first], [first] * 33, [first, first], [first, dict(first, har=reencoded, har_sha256=digest(reencoded))],
                      [dict(first, har=altered, har_sha256=digest(altered)), last],
                      [dict(first, har=first['har'] + ' '), last], [dict(first, fixture_sha256=digest(SECOND)), last],
                      [dict(first, path='PRIVATE'), last]]
        bad = [dict(valid, series=items[::-1]), dict(valid, entry=1), dict(valid, before=first),
               dict(valid, confirm_replay=1), dict(valid, confirm_get=True), dict(valid, selection_sha256=None)]
        bad += [replay(items, index) for index in [True, False, '2', 2.0, -1, 0, 3]]
        bad += [payload for rows in bad_series for payload in (replay(rows, 1), dict(mode='exchange', series=rows))]
        with patch.object(series, 'replay_once') as run:
            for payload in bad:
                reply = self.client.post(URL, json=payload)
                self.assertEqual(reply.status_code, 400)
                self.assertEqual(reply.json(), dict(code='invalid_archive'))
                self.assertNotIn('content-disposition', reply.headers)
            run.assert_not_called()


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SeriesBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_choose_cancel_download_change_while_pending_and_clear(self):
        from playwright.sync_api import expect
        page = self.page
        requests, downloads, prompts = [], [], []
        page.on('request', lambda r: requests.append(r) if r.url.endswith((URL, '/api/fetch')) else None)
        page.on('download', lambda item: downloads.append(item))
        page.locator('button.nav[data-tab=results]').click()
        panel = page.locator('#owner-exchange-panel')
        panel.locator('summary').click()
        panel.get_by_role('button', name='Add exchange to series').click()
        expect(panel.get_by_role('checkbox')).to_be_disabled()
        view = panel.get_by_role('button', name='Verify series')
        run = panel.get_by_role('button', name='Replay offline and download')
        status = panel.get_by_role('status')
        pins = panel.locator('input[type=password]')
        items = [selection(), selection(PLAIN, plain=True)]
        for i, item in enumerate(items):
            picker = panel.locator('input[type=file]').nth(i)
            picker.set_input_files(dict(name='PRIVATE.har', mimeType='application/json', buffer=item['har'].encode()))
            expect(picker).to_have_value('')
            pins.nth(2 * i).fill(item['har_sha256'])
            key = 'text_sha256' if i else 'fixture_sha256'
            panel.locator('select').nth(i).select_option(key)
            pins.nth(2 * i + 1).fill(item[key])
        pins.first.fill('0' * 64)
        view.click()
        expect(status).to_contain_text('Verification failed')
        self.assertFalse(requests)
        pins.first.fill(items[0]['har_sha256'])
        view.click()
        entry = panel.get_by_label('Entry to replay')
        expect(status).to_contain_text('Entry 1 of 2')
        expect(panel.locator('pre')).to_have_text(FIRST)
        entry.select_option('2')
        expect(panel.locator('pre')).to_have_text(PLAIN)
        expect(status).to_contain_text('Entry 2 of 2')
        page.once('dialog', lambda d: (prompts.append(d.message), d.dismiss()))
        run.click()
        self.assertIn('Entry 2 of 2', prompts[0])
        self.assertEqual(len(requests), 1)
        self.assertFalse(downloads)
        page.once('dialog', lambda d: d.accept())
        with page.expect_download() as result:
            run.click()
        self.assertEqual(result.value.suggested_filename, 'response-2.txt')
        self.assertEqual(result.value.path().read_bytes(), PLAIN.encode())
        expect(status).to_contain_text('Entry 2 of 2')
        expect(status).to_contain_text('SHA-256 verified')
        self.assertEqual(requests[-1].post_data_json, replay(items, 2))
        pending = []
        page.route('**' + URL, lambda route: pending.append(route))
        page.once('dialog', lambda d: d.accept())
        with page.expect_request('**' + URL):
            run.click()
        entry.select_option('1')
        with page.expect_response('**' + URL):
            pending[0].fulfill(status=200, content_type='text/plain', body=PLAIN)
        expect(status).to_contain_text('Entry 1 of 2')
        expect(panel.locator('pre')).to_have_text(FIRST)
        expect(run).to_be_enabled()
        pins.nth(3).fill('0' * 64)
        expect(run).to_have_count(0)
        panel.get_by_role('button', name='Remove last exchange').click()
        expect(panel.get_by_role('checkbox')).to_be_enabled()
        panel.get_by_role('button', name='Clear').click()
        expect(pins.first).to_have_value('')
        self.assertEqual(len(downloads), 1)
        for request in requests:
            self.assertTrue(request.url.endswith(URL))
            self.assertNotIn('PRIVATE', request.post_data)
