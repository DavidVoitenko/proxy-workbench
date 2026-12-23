"""Portable offline batch decisions. All captures synthetic, only Desktop loopback is reachable."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.sources import domain_blocklist
from proxy_workbench.vpn import admission as vpn_admission
from tests.vpn import test_policy210 as cli, test_trust232 as desktop


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def samples():
    common = dict(schema=1, network_id=cli.NETWORK)
    page, file = cli.capture(b'PRIVATE page'), cli.capture(b'file')
    ids = [cli.ID, 'b' * 64, 'c' * 64]
    policy = dict(schema=1, app='ci-build', exit_ids=ids, rules=[dict(match='*.example.test', action='allow')],
                  sensitive_domains=dict(finance=['bank.example.test']))
    reference = dict(**common, page=page, file=file, own_ips=[cli.OTHER],
                     screening=dict(at=cli.NOW - 86300, checked=[cli.IP], hosting=[cli.IP], xbl=[], sbl=[], firehol1=[]))

    def batch(*rows):
        return json.dumps(dict(**common, captures=[page, file], exits=[
            dict(exit_id=k, attempts=v) for k, v in zip(ids, rows)])) + '\r\n'
    checks = cli.attempts()
    checks[0]['at'] -= 100
    raw = json.dumps(reference) + '\r\n'
    return dict(policy=json.dumps(policy), reference=raw, reference_sha256=digest(raw),
                measurements=batch(checks[-1:], checks[-2:], checks[-2:]),
                history=[batch(checks[:10], [], [dict(checks[0], page=1)]), batch(checks[10:-1])],
                target=cli.TARGET, app='ci-build', transport='tcp', blocklist=None, review=None)


class Replay(unittest.TestCase):
    setUp = cli.AdmissionHistory.setUp
    batch = cli.AdmissionHistory.batch
    start = desktop.Compare.start

    def call(self, data, *flags, error=None):
        def save(key, raw):
            path = self.base / f'PRIVATE-{key}.json'
            path.write_bytes(raw.encode())
            return str(path)
        argv = ['vpn-policy', 'admission', data['target'], '--app', data['app'], '--transport', data['transport']]
        for key in ('policy', 'reference', 'measurements', 'blocklist'):
            if data[key] is not None:
                argv += ['--file' if key == 'policy' else '--' + key, save(key, data[key])]
        for index, raw in enumerate(data['history']):
            argv += ['--history', save(index, raw)]
        if data['reference_sha256']:
            argv += ['--reference-sha256', data['reference_sha256']]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(argv + list(flags))
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        if error:
            self.assertEqual(json.loads(err.getvalue()), dict(error=error))
            self.assertEqual(out.getvalue(), '')
            return
        self.assertFalse(err.getvalue())
        self.private(out.getvalue(), data)
        return json.loads(out.getvalue())

    def private(self, text, data):
        for marker in ('PRIVATE', cli.NETWORK, cli.IP, cli.OTHER, cli.ID, 'example.test', 'ci-build',
                       cli.capture(b'PRIVATE page')['body'], data['reference_sha256']):
            self.assertNotIn(marker, text)

    def test_cli_batch_to_desktop_replay_expiry_and_no_overwrite(self):
        data = samples()
        path = self.base / 'decision.json'
        save, verify = ('--save-review', str(path)), ('--check-review', str(path))
        self.call(dict(data, reference_sha256=None), *save, error='review_pin_required')
        self.call(data, *save, *verify, error='invalid_arguments')
        self.call(data, *save, *save, error='invalid_arguments')
        self.assertFalse(path.exists())
        report = self.call(data, *save)
        raw = path.read_text()
        self.private(raw, data)
        if os.name == 'posix':
            self.assertEqual(path.stat().st_mode & 0o077, 0)
        record = json.loads(raw)
        self.assertEqual(report['review'], record)
        self.assertEqual(record['excluded'], [3])
        self.assertEqual(record['classes']['own']['review'], [1, 2])
        for name in ('verified', 'untrusted'):
            self.assertEqual(record['classes'][name], dict(action='block', review=[1], blocked=2))
        self.call(data, *save, error='review_write_failed')
        self.assertEqual(path.read_text(), raw)
        self.call(dict(data, reference_sha256=None), *verify, error='review_pin_required')
        if os.name == 'posix':
            link = self.base / 'symlink'
            link.symlink_to(path)
            self.call(data, '--check-review', str(link), error='invalid_file')

        data.update(review=raw, history=list(reversed(data['history'])))
        clock = self.enterContext(patch.object(vpn_admission, 'time'))
        clock.time.return_value = cli.NOW + 99
        latest = self.call(data, *verify)
        self.assertFalse(latest['comparison']['expired'])
        self.home = self.base / 'desktop'
        self.home.mkdir()
        client = self.start()
        self.assertEqual(client.post(desktop.URL, json=data).json(), latest)
        clock.time.return_value += 1
        latest = self.call(data, *verify)
        self.assertTrue(latest['comparison']['expired'])
        # Screening expiry adds a reason even to exits that were already ineligible.
        self.assertEqual(latest['comparison']['changed_exits'], [1, 2, 3])
        self.assertEqual(latest['review']['classes']['verified']['review'], [])
        self.assertEqual(latest['review']['classes']['own']['review'], [1, 2])
        clock.time.return_value = cli.NOW + 900
        expired = self.call(data, *verify)
        self.assertEqual(expired['comparison']['changed_exits'], [1, 2, 3])
        self.assertEqual(expired['review']['excluded'], [3])
        self.assertTrue(all(not info['review'] for info in expired['review']['classes'].values()))
        self.assertEqual(path.read_text(), raw)

    def test_inputs_scope_and_saved_outcomes_cannot_be_substituted(self):
        self.home = self.base / 'desktop'
        self.home.mkdir()
        client = self.start()
        read = self.enterContext(patch.object(vpn_admission.integrity, '_read_stable', side_effect=AssertionError))
        data = samples()
        data['blocklist'] = json.dumps(domain_blocklist.Blocklist(['ads.example.test'], []).document())
        record = client.post(desktop.URL, json=data).json()['review']
        raw = json.dumps(record)
        data['review'] = raw
        self.assertEqual(client.post(desktop.URL, json=data).json()['review'], record)
        for changes, error in [
            (dict(review=record), 'invalid_request'),
            (dict(review='PRIVATE/path'), 'invalid_review'),
            (dict(review='{"schema":1,' + raw[1:]), 'invalid_review'),
            (dict(review=raw + ' ' * 65536), 'invalid_review'),
            (dict(review=json.dumps(dict(record, action='allow'))), 'invalid_review'),
            (dict(review=json.dumps(dict(record, schema=True))), 'invalid_review'),
            (dict(review=json.dumps(dict(record, checked_at_ms=cli.NOW * 1000 + 1))), 'invalid_review'),
            (dict(review=json.dumps(dict(record, excluded=[]))), 'invalid_review'),
            (dict(review=json.dumps(dict(record, classes={}))), 'invalid_review'),
            (dict(review=json.dumps(dict(record, simulation_sha256='0' * 64))), 'invalid_review'),
            (dict(target=cli.TARGET + '/v2'), 'review_scope_changed'),
            (dict(transport='udp'), 'review_scope_changed'),
            (dict(app='other'), 'review_scope_changed'),
            (dict(policy=data['policy'] + ' '), 'review_policy_changed'),
            (dict(blocklist=None), 'review_blocklist_changed'),
            (dict(blocklist=data['blocklist'] + ' '), 'review_blocklist_changed'),
            (dict(reference=data['reference'].strip()), 'reference_digest_mismatch'),
            (dict(reference=data['reference'].strip(), reference_sha256=digest(data['reference'].strip())),
             'review_reference_changed'),
            (dict(measurements=data['measurements'].strip()), 'review_measurements_changed'),
            (dict(history=data['history'][1:]), 'review_history_changed'),
            (dict(history=[item + ' ' for item in data['history']]), 'review_history_changed'),
        ]:
            with self.subTest(error=error):
                response = client.post(desktop.URL, json=dict(data, **changes))
                self.assertIn(response.status_code, (400, 409))
                self.assertEqual(response.json()['code'], error)
                self.assertNotIn('exits', response.json())
                self.private(response.text, data)
        read.assert_not_called()

    def test_review_clock_expires_even_without_eligibility_changes(self):
        data = samples()
        raw = json.loads(data['measurements'])
        for row in raw['exits']:
            row['attempts'] = []
        data.update(measurements=json.dumps(raw), history=[])
        reference = json.loads(data['reference'])
        reference['screening']['at'] = cli.NOW
        data['reference'] = json.dumps(reference)
        data['reference_sha256'] = digest(data['reference'])
        path = self.base / 'decision.json'
        record = self.call(data, '--save-review', str(path))['review']
        clock = self.enterContext(patch.object(vpn_admission, 'time'))
        clock.time.return_value = cli.NOW + 900
        comparison = self.call(data, '--check-review', str(path))['comparison']
        self.assertEqual(comparison['changed_exits'], [])
        self.assertTrue(comparison['expired'])
        path.write_text(json.dumps(dict(record, checked_at_ms=record['checked_at_ms'] + 1)))
        self.call(data, '--check-review', str(path), error='invalid_review')

    def test_protected_destination_remains_owner_only(self):
        data = dict(samples(), target='https://bank.example.test')
        report = self.call(data, '--save-review', str(self.base / 'bank.json'))
        for name in ('verified', 'untrusted'):
            self.assertFalse(report['review']['classes'][name]['review'])
            for row in report['exits']:
                self.assertEqual(row['classes'][name]['action'], 'block')
                self.assertIn('sensitive_owner_only', row['classes'][name]['reasons'])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    setUp = desktop.Browser.setUp
    call = Replay.call
    private = Replay.private

    def test_save_reload_expire_and_restore_original_history(self):
        from playwright.sync_api import expect

        clock = self.enterContext(patch.object(vpn_admission, 'time'))
        clock.time.return_value = cli.NOW
        data = samples()
        # This tab expects HTTP 409 for the missing archive and a changed reference.
        page = self.page.context.new_page()
        failures = []
        page.on('pageerror', lambda error: failures.append(str(error)))
        page.on('response', lambda response: failures.append(response.status) if response.status >= 400 else None)
        page.goto(self.page.url)
        area = page.locator('#vpn-trust')
        area.locator('summary').click()

        def upload(label, *files):
            area.get_by_label(label).set_input_files([
                dict(name=f'PRIVATE-{i}.json', mimeType='application/json', buffer=raw.encode())
                for i, raw in enumerate(files)])

        upload('Destination policy', data['policy'])
        upload('Independent reference', data['reference'])
        upload('Current measurements', data['measurements'])
        upload('Earlier measurements', *data['history'])
        area.get_by_label('Application ID').fill(data['app'])
        area.get_by_label('Host, IP or URL').fill(data['target'])
        pin = area.get_by_label('Approved reference SHA-256')
        pin.fill(data['reference_sha256'])
        run = area.get_by_role('button', name='Check saved measurements')
        save = area.get_by_role('button', name='Save current batch decision')
        run.click()
        expect(area).to_contain_text('Personal exit · Needs separate review 2 · Ineligible 1')
        with page.expect_download() as downloaded:
            save.click()
        decision = downloaded.value.path().read_text()
        self.assertEqual(json.loads(decision)['excluded'], [3])
        self.assertNotIn(data['reference_sha256'], decision)
        self.base = self.home / 'cli'
        self.base.mkdir()
        verified = self.call(data, '--check-review', str(downloaded.value.path()))
        self.assertFalse(verified['comparison']['expired'])
        upload('Saved batch decision', decision)
        expect(save).to_have_count(0)
        pin.fill('')
        expect(run).to_be_disabled()
        pin.fill(data['reference_sha256'])
        run.click()
        expect(area).to_contain_text('Saved decision reproduced')
        clock.time.return_value = cli.NOW + 900
        run.click()
        expect(area).to_contain_text('Saved decision expired · age 900 s')
        expect(area).to_contain_text('Missing, stale or failed checks for exits #1, #2, #3')
        expect(area).to_contain_text('Refresh the independent reputation snapshot')
        expect(area.get_by_label('Exit number in current file').locator('option').last).to_contain_text(
            'Result changed · Repeat checks')
        upload('Earlier measurements', data['history'][1])
        run.click()
        expect(area).to_contain_text('History changed. Select every original history file')
        expect(save).to_have_count(0)
        expect(area.locator('h4')).to_have_count(0)
        upload('Earlier measurements', *data['history'])
        upload('Independent reference', data['reference'].strip())
        run.click()
        expect(area).to_contain_text('The reference file differs from the approved SHA-256')
        expect(save).to_have_count(0)
        upload('Independent reference', data['reference'])
        run.click()
        expect(save).to_be_visible()
        area.get_by_role('button', name='Remove saved decision').click()
        expect(save).to_have_count(0)
        expect(area.get_by_label('Saved batch decision')).to_have_value('')
        expect(area).not_to_contain_text('workspace.')
        self.assertEqual(failures, [409, 409])
