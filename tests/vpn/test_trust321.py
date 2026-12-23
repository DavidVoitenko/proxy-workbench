"""Explain a reproduced batch without changing admissions or exporting evidence."""
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import admission as vpn_admission, trust_panel as vpn_trust_panel
from tests.vpn import test_policy247 as replay


NOW = replay.cli.NOW


class Changes(unittest.TestCase):
    setUp = replay.Replay.setUp
    batch = replay.Replay.batch
    call = replay.Replay.call
    private = replay.Replay.private

    def save(self, data):
        path = self.base / 'decision.json'
        report = self.call(data, '--save-review', str(path))
        self.assertNotIn('comparison', report)
        data['review'] = path.read_text()
        self.assertEqual(json.loads(data['review']), report['review'])

    def compare(self, data, seconds):
        path = self.base / 'decision.json'
        with patch.object(vpn_admission, 'time') as clock:
            clock.time.return_value = NOW + seconds
            report = self.call(data, '--check-review', str(path))
            self.assertEqual(report, vpn_trust_panel.handler(None, data))
        self.assertEqual(path.read_text(), data['review'])
        self.assertEqual(report['action'], 'block')
        for row in report['exits']:
            for entry in row['classes'].values():
                self.assertEqual(entry['action'], 'block')
        return report['comparison']

    def test_expiry_per_class_and_per_row(self):
        data = replay.samples()
        self.save(data)
        data['history'].reverse()
        same = self.compare(data, 99.999)
        self.assertFalse(same['expired'])
        self.assertEqual(same['changes'], [])
        self.assertEqual(same['expiry_reasons'], [])
        expired = self.compare(data, 100)
        self.assertEqual(expired['expiry_reasons'], ['screening_expired', 'exit_changed'])
        self.assertEqual(expired['changed_exits'], [1, 2, 3])
        for number, row in enumerate(expired['changes'], 1):
            self.assertEqual(row['number'], number)
            self.assertEqual(row['evidence'], {})
            self.assertEqual(set(row['classes']), {'verified', 'untrusted'})
            for entry in row['classes'].values():
                self.assertEqual(entry, dict(before='review' if number == 1 else 'blocked', after='blocked',
                                             added_reasons=['fresh_screening_required'], removed_reasons=[]))
        stale = self.compare(data, 900)
        self.assertEqual(stale['expiry_reasons'], ['review_age', 'screening_expired', 'exit_changed'])
        for row in stale['changes']:
            self.assertEqual(row['evidence']['canary_fresh'], dict(before=True, after=False))
            self.assertEqual(row['classes']['own']['added_reasons'], ['stale_canary'])

    def test_expired_screen_no_longer_reports_a_listing(self):
        data = replay.samples()
        reference = json.loads(data['reference'])
        reference['screening']['xbl'] = [replay.cli.IP]
        data['reference'] = json.dumps(reference)
        data['reference_sha256'] = replay.digest(data['reference'])
        self.save(data)
        change = self.compare(data, 100)['changes'][0]
        self.assertEqual(change['classes']['verified'], dict(
            before='blocked', after='blocked', added_reasons=['fresh_screening_required'],
            removed_reasons=['xbl_listed']))

    def test_failed_attempt_leaving_window_can_only_prompt_review(self):
        data = replay.samples()
        archive = json.loads(data['history'][0])
        checks = archive['exits'][0]['attempts']
        checks[0]['at'] = NOW - 86400
        for check in checks[:3]:
            check['file'] = None
        data['history'][0] = json.dumps(archive)
        self.save(data)
        # 18 of 21 matches become 18 of 20, with no new successful check.
        change, = self.compare(data, 1)['changes']
        self.assertEqual(change['evidence'], dict(checks_24h=dict(before=21, after=20)))
        for name in ('verified', 'untrusted'):
            self.assertEqual(change['classes'][name], dict(
                before='blocked', after='review', added_reasons=[], removed_reasons=['success_90_required']))

    def test_window_and_quarantine_can_change_without_class_changes(self):
        data = replay.samples()
        archive = json.loads(data['history'][0])
        archive['exits'][0]['attempts'][0]['at'] = NOW - 86400
        archive['exits'][2]['attempts'][0]['at'] = NOW - 86399
        data['history'][0] = json.dumps(archive)
        self.save(data)
        self.assertFalse(self.compare(data, 0)['expired'])
        delta = self.compare(data, 1)
        self.assertEqual(delta['expiry_reasons'], ['exit_changed'])
        self.assertEqual(delta['changed_exits'], [1, 3])
        self.assertEqual(delta['changes'], [
            dict(number=1, classes={}, evidence=dict(checks_24h=dict(before=21, after=20),
                                                    matches_24h=dict(before=21, after=20))),
            dict(number=3, classes={}, evidence=dict(next_step=dict(before='wait', after='repeat_page_and_file'))),
        ])
        self.assertEqual(self.compare(data, 1.001)['changes'][1]['evidence']['checks_24h'],
                         dict(before=3, after=2))

    def test_decision_clock_and_screening_can_expire_without_a_row_change(self):
        data = replay.samples()
        data.update(history=[], measurements=json.dumps(self.batch([])))
        self.save(data)
        screen = self.compare(data, 100)
        self.assertEqual(screen['changes'], [])
        self.assertEqual(screen['expiry_reasons'], ['screening_expired'])
        self.assertEqual(self.compare(data, 900)['expiry_reasons'], ['review_age', 'screening_expired'])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    setUp = replay.Browser.setUp

    def test_verify_select_and_clear_changes(self):
        from playwright.sync_api import expect

        data = replay.samples()
        archive = json.loads(data['history'][0])
        archive['exits'][2]['attempts'][0]['at'] = NOW - 86350
        data['history'][0] = json.dumps(archive)
        clock = self.enterContext(patch.object(vpn_admission, 'time'))
        clock.time.return_value = NOW
        data['review'] = json.dumps(vpn_trust_panel.handler(None, data)['review'])
        area = self.page.locator('#vpn-trust')
        area.locator('summary').click()
        area.get_by_label('Application ID').fill(data['app'])
        area.get_by_label('Host, IP or URL').fill(data['target'])
        area.get_by_label('Approved reference SHA-256').fill(data['reference_sha256'])
        for label, key in [('Destination policy', 'policy'), ('Independent reference', 'reference'),
                           ('Current measurements', 'measurements'), ('Earlier measurements', 'history'),
                           ('Saved batch decision', 'review')]:
            files = data[key] if key == 'history' else [data[key]]
            area.get_by_label(label).set_input_files([
                dict(name=f'PRIVATE-{i}.json', mimeType='application/json', buffer=raw.encode())
                for i, raw in enumerate(files)])
        clock.time.return_value = NOW + 100
        run = area.get_by_role('button', name='Check saved measurements')
        run.click()
        expect(area).to_contain_text('The reputation snapshot expired since the saved review.')
        expect(area).to_contain_text('Verified node · Needs separate review → Ineligible')
        expect(area).to_contain_text('New reason · Missing a complete reputation check')
        area.get_by_label('Exit number in current file').select_option('3')
        expect(area).not_to_contain_text('Needs separate review → Ineligible')
        expect(area).to_contain_text('Exit #3 excluded')
        expect(area).to_contain_text('Waiting period → Repeat checks')
        expect(area).to_contain_text('Full matches in 24 h 2 of 3 →')
        expect(area).to_contain_text('Full matches in 24 h 2 of 2')
        clock.time.return_value = NOW + 900
        run.click()
        expect(area).to_contain_text('The saved decision reached its 15-minute limit.')
        expect(area).to_contain_text('Personal exit · Needs separate review → Ineligible')
        expect(area).to_contain_text('New reason · The latest check is at least 15 minutes old.')
        expect(area).not_to_contain_text('workspace.')
        area.get_by_role('button', name='Remove saved decision').click()
        expect(area).not_to_contain_text('Saved review → Current review')
