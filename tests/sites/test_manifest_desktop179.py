"""Private owner test manifests. Synthetic recordings and loopback Desktop only."""
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.sites import owner_fetch_har_series as series
from tests.sites import test_owner244, test_replay_series167 as cli
from tests.proxies.checks import test_personal_browser as browser
from tests.sites.test_archive232 import URL, diagnostic
from tests.sites.test_har234 import digest
from tests.sites.test_har240 import PLAIN, selection
from tests.sites.test_replay_all_desktop169 import event, replay


def manifest_request(items):
    names = [digest(f'PRIVATE-{i}.har') for i in range(len(items))]
    entries = []
    for name, item in zip(names, items):
        fmt = 'diagnostic' if 'diagnostic' in item else 'text' if 'text_sha256' in item else 'json'
        entries.append(dict(name_sha256=name, har_sha256=item['har_sha256'], format=fmt,
                            body_sha256=item.get('fixture_sha256') or item.get('text_sha256') or '-'))
    text = json.dumps(dict(schema=1, kind='owner_replay_manifest', entries=entries), separators=(',', ':')) + '\n'
    return dict(mode='verify_manifest', manifest=text, manifest_sha256=digest(text), names=names, series=items)


class DesktopManifest(unittest.TestCase):
    setUp = test_owner244.DesktopSeries.setUp

    def test_exact_document_and_order_before_accepting_any_entry(self):
        items = [selection(), event(diagnostic(2, 503)), selection(PLAIN, plain=True)]
        valid = manifest_request(items)
        raw, names = valid['manifest'], valid['names']
        invalid = [dict(valid, manifest_sha256=pin) for pin in ('', '0' * 64, valid['manifest_sha256'].upper())]
        invalid += [dict(valid, manifest=raw + '\n'), dict(valid, confirm_replay=True), dict(valid, path='PRIVATE'),
                    dict(valid, names=names[::-1]), dict(valid, series=items[::-1]), dict(valid, series=items[:-1]),
                    dict(valid, names=names[:-1]), dict(valid, names=names + [names[0]]),
                    dict(valid, series=[*items[:-1], dict(items[-1], text_sha256='0' * 64)])]
        doc = json.loads(raw)
        for text in (raw.replace('"schema":1', '"schema":true'), raw.replace('"schema":1', '"schema":1.0'),
                     raw.replace('"schema":1', '"schema":2,"schema":1'),
                     raw.replace('"format":', '"format":"bad","format":'), raw + ' ' * 12288,
                     raw.replace('"diagnostic"', '"text"'), raw.replace('"-"', '"' + digest('') + '"'),
                     json.dumps(dict(doc, entries=doc['entries'][::-1])), json.dumps(dict(doc, path='PRIVATE'))):
            invalid.append(dict(valid, manifest=text, manifest_sha256=digest(text)))
        for replacement in (names[1], 'PRIVATE/first.har', '../x', names[0].upper()):
            text = raw.replace(names[0], replacement)
            invalid.append(dict(valid, names=[replacement, *names[1:]], manifest=text, manifest_sha256=digest(text)))
        duplicate = items[0]['har'].replace('"log":', '"log":{},"log":')
        self.assertNotEqual(duplicate, items[0]['har'])
        for bad in ([items[0]], [selection(wait=i) for i in range(1, 34)], [items[0], items[0]],
                    [items[1], event(diagnostic(1, 404))], [items[1], event(diagnostic(3, scope='d' * 64))],
                    [dict(items[0], har=duplicate, har_sha256=digest(duplicate)), items[1]],
                    [items[0], dict(items[2], har=items[2]['har'] + ' ')],
                    [items[0], dict(items[2], text_sha256='0' * 64)]):
            invalid.append(manifest_request(bad))
        with patch.object(series, '_series_transport') as transport:
            self.assertEqual(self.client.post(URL, json=valid, headers={'X-Workbench-Token': ''}).status_code, 403)
            for request in invalid:
                result = self.client.post(URL, json=request)
                self.assertEqual((result.status_code, result.json()), (400, {'code': 'invalid_archive'}))
            for request in (valid, manifest_request([selection(wait=i) for i in range(1, 33)])):
                response = self.client.post(URL, json=request)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers['cache-control'], 'no-store')
                self.assertEqual(response.json(), dict(kind='owner_replay_manifest', entries=len(request['series']),
                                                       manifest_sha256=request['manifest_sha256']))
            transport.assert_not_called()


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class BrowserManifest(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    store = cli.ReplaySeries.store
    invoke = cli.ReplaySeries.invoke

    def test_save_reopen_shuffled_and_confirm_separately(self):
        from playwright.sync_api import expect
        page = self.page
        requests, downloads = [], []
        page.on('request', lambda r: requests.append(r) if r.url.endswith((URL, '/api/fetch')) else None)
        page.on('download', lambda item: downloads.append(item))
        page.locator('button.nav[data-tab=results]').click()
        panel = page.locator('#owner-exchange-panel')
        panel.locator('summary').click()

        def button(name):
            return panel.get_by_role('button', name=name, exact=True)

        status = panel.get_by_role('status')
        pins = panel.locator('input[type=password]')
        expected = panel.get_by_label('Expected manifest SHA-256')
        picker = panel.locator('input[type=file][multiple]')
        run = button('Replay entire series offline')
        save = button('Verify and save manifest')
        self.data = selection()
        rows = [self.store(name, data) for name, data in (
            ('z.har', self.data), ('outage.har', diagnostic(2, 503)), ('a.har', selection(PLAIN, plain=True)))]
        modes = {'json': 'fixture_sha256', 'text': 'text_sha256', 'diagnostic': 'diagnostic'}
        for i, (path, sha, fmt, pin) in enumerate(rows):
            if i:
                button('Add exchange to series').click()
                expect(save).to_be_disabled()
            panel.locator('input[type=file]').nth(i).set_input_files(path)
            pins.nth(2 * i).fill(sha)
            panel.locator('select').nth(i).select_option(modes[fmt])
            if fmt != 'diagnostic':
                pins.nth(2 * i + 1).fill(pin)
        files = [r[0] for r in rows]
        last = panel.locator('input[type=file]').nth(2)
        for name in (files[0].name, 'bad name.har', 'bad.HAR', 'z' * 121 + '.har'):
            last.set_input_files(dict(name=name, mimeType='application/json', buffer=files[-1].read_bytes()))
            save.click()
            expect(status).to_contain_text('Manifest check failed')
        self.assertFalse(requests or downloads)
        last.set_input_files(files[-1])
        with page.expect_download() as downloaded:
            save.click()
        self.assertEqual(downloaded.value.suggested_filename, 'scenario.json')
        manifest = self.home / 'scenario.json'
        downloaded.value.save_as(manifest)
        raw = manifest.read_bytes()
        approved = digest(raw.decode())
        expect(panel.locator('pre')).to_have_text(approved)
        self.assertNotIn(b'PRIVATE', raw)
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].post_data_json['mode'], 'verify_manifest')
        if os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'):
            manifest.chmod(0o600)
            report = self.invoke(0, '--replay-manifest', manifest, approved, '--replay-all', '--confirm-replay')
            self.assertEqual([x['status'] for x in report['entries']], [200, 503, 200])
            manifest = self.home / 'from-cli.json'
            checks = self.invoke(0, *cli.ReplaySeries.command(rows)[:-2], '--save-manifest', manifest)
            self.assertEqual(checks['manifest_sha256'], approved)
            self.assertEqual(manifest.read_bytes(), raw)

        button('Clear').click()
        expect(panel.locator('pre')).to_have_count(0)
        expect(expected).to_have_value('')
        expect(button('Open manifest and HARs')).to_be_disabled()
        shuffled = [files[2], manifest, files[1], files[0]]
        changed = self.home / 'changed.har'
        changed.write_bytes(files[2].read_bytes())
        for sha, paths in [('0' * 64, shuffled), (approved, shuffled[:-1]), (approved, shuffled + [changed]),
                           (approved, [changed, *shuffled[1:]]), (approved, [files[0], *shuffled[1:]])]:
            expected.fill(sha)
            picker.set_input_files(paths)
            expect(status).to_contain_text('Manifest check failed')
            expect(run).to_have_count(0)
        self.assertEqual(len(requests), 1)
        with page.expect_file_chooser() as dialog:
            button('Open manifest and HARs').click()
        dialog.value.set_files(shuffled)
        expect(status).to_contain_text('Restored 3 verified entries')
        expect(expected).to_have_value('')
        for i, (_, sha, fmt, pin) in enumerate(rows):
            expect(pins.nth(2 * i)).to_have_value(sha)
            expect(pins.nth(2 * i + 1)).to_have_value('' if fmt == 'diagnostic' else pin)
            expect(panel.locator('select').nth(i)).to_have_value(modes[fmt])
        self.assertEqual(requests[0].post_data_json, requests[1].post_data_json)
        self.assertEqual(len(downloads), 1)
        page.once('dialog', lambda d: d.dismiss())
        run.click()
        self.assertEqual(len(requests), 2)
        page.once('dialog', lambda d: d.accept())
        run.click()
        expect(status).to_contain_text('Verified all 3 entries')
        self.assertEqual(requests[-1].post_data_json, replay(requests[0].post_data_json['series']))
        self.assertTrue(all('PRIVATE' not in r.post_data and r.url.endswith(URL) for r in requests))
        pending = []
        page.route('**' + URL, lambda item: pending.append(item), times=1)
        with page.expect_request('**' + URL):
            save.click()
        button('Clear').click()
        with page.expect_response('**' + URL):
            pending.pop().fulfill(json=dict(kind='owner_replay_manifest', entries=3, manifest_sha256=approved))
        expect(status).to_be_empty()
        expect(run).to_have_count(0)
        self.assertEqual(len(downloads), 1)
        expected.fill(approved)
        page.route('**' + URL, lambda item: pending.append(item), times=1)
        with page.expect_request('**' + URL):
            picker.set_input_files(shuffled)
        expected.fill('0' * 64)
        with page.expect_response('**' + URL):
            pending.pop().fulfill(json=dict(kind='owner_replay_manifest', entries=3, manifest_sha256=approved))
        expect(status).to_be_empty()
        expect(run).to_have_count(0)
        expect(pins.first).to_have_value('')
