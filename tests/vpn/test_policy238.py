"""Desktop review of saved quarantine evidence. Synthetic captures, loopback only."""
import hashlib
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import admission as vpn_admission
from tests.vpn import test_policy210 as cli, test_trust232 as desktop


class Reference(unittest.TestCase):
    setUp = cli.AdmissionHistory.setUp
    batch = cli.AdmissionHistory.batch
    start = desktop.Compare.start

    def test_digest_is_optional_but_never_ignored(self):
        self.home = self.base / 'desktop'
        self.home.mkdir()
        client = self.start()
        reference = json.dumps(self.reference) + '\r\n'
        digest = hashlib.sha256(reference.encode()).hexdigest()
        payload = dict(app='ci-build', target=cli.TARGET, transport='tcp', policy=json.dumps(self.policy),
                       reference=reference, measurements=json.dumps(self.current), history=[], blocklist=None)
        self.enterContext(patch.object(vpn_admission.integrity, '_read_stable', side_effect=AssertionError))
        self.assertFalse(client.post(desktop.URL, json=payload).json()['reference_pinned'])
        payload['reference_sha256'] = digest
        response = client.post(desktop.URL, json=payload)
        self.assertTrue(response.json()['reference_pinned'])
        self.assertNotIn(digest, response.text)
        for change, code in [
            (dict(reference=reference.strip()), 'reference_digest_mismatch'),
            (dict(reference_sha256=None), 'invalid_request'),
            (dict(reference_sha256=''), 'invalid_arguments'),
            (dict(reference_sha256=digest.upper()), 'invalid_arguments'),
            (dict(unlock=True), 'invalid_request'),
        ]:
            response = client.post(desktop.URL, json=dict(payload, **change))
            self.assertIn(response.status_code, (400, 409))
            self.assertEqual(response.json()['code'], code)
            self.assertNotIn('exits', response.json())
            self.assertNotIn(digest, response.text)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    setUp = desktop.Browser.setUp

    def test_exit_selection_wait_recheck_and_investigation(self):
        from playwright.sync_api import expect

        self.enterContext(patch.object(vpn_admission, 'time')).time.return_value = cli.NOW
        area = self.page.locator('#vpn-trust')
        area.locator('summary').click()

        def upload(label, document):
            data = (json.dumps(document) + '\r\n').encode()
            area.get_by_label(label).set_input_files(dict(name='PRIVATE.json', mimeType='application/json', buffer=data))
            return hashlib.sha256(data).hexdigest()

        area.get_by_label('Application ID').fill('ci-build')
        area.get_by_label('Host, IP or URL').fill(cli.TARGET)
        ids = [letter * 64 for letter in 'abcd']
        upload('Destination policy', dict(schema=1, app='ci-build', exit_ids=ids,
                                          rules=[dict(match='*.example.test', action='allow')]))
        page, file = cli.capture(b'page'), cli.capture(b'file')
        common = dict(schema=1, network_id=cli.NETWORK)
        pin = upload('Independent reference', dict(**common, page=page, file=file, own_ips=[cli.OTHER],
                     screening=dict(at=cli.NOW, checked=[cli.IP], hosting=[cli.IP], xbl=[], sbl=[], firehol1=[])))
        batch = dict(**common, captures=[page, file])
        upload('Current measurements', dict(**batch, exits=[
            dict(exit_id=key, attempts=cli.attempts()[-2:]) for key in ids]))
        upload('Earlier measurements', dict(**batch, exits=[
            dict(exit_id=key, attempts=[dict(cli.attempts()[0], page=1, at=cli.NOW - age)])
            for key, age in zip(ids[2::-1], [100000, 86400, 86400 - 3661])]))
        digest = area.get_by_label('Approved reference SHA-256')
        run = area.get_by_role('button', name='Check saved measurements')
        digest.fill(pin + '0')
        expect(run).to_be_disabled()
        expect(area).to_contain_text('64 lowercase hexadecimal characters')
        digest.fill(pin)
        with self.page.expect_response(lambda r: r.url.endswith(desktop.URL)) as result:
            run.click()
        self.assertNotIn(pin, result.value.text())
        expect(area).to_contain_text('Reference matches the supplied SHA-256.')
        expect(area).to_contain_text('Excluded for mismatches 3')
        choose = area.get_by_label('Exit number in current file')
        box = area.locator('fieldset')
        expect(box).to_contain_text('Exit #1 excluded')
        expect(box).to_contain_text('Latest difference · Page body changed.')
        expect(box).to_contain_text('01:01:01')
        expect(box).to_contain_text('UTC')
        choose.select_option('2')
        expect(box).to_contain_text('1 (minimum 2)')
        expect(box).to_contain_text('under 15 minutes old')
        choose.select_option('3')
        expect(box).to_contain_text('2 (minimum 2)')
        expect(box).to_contain_text('Investigate the original discrepancy')
        expect(area.locator('h4')).to_have_text([name + ' · Ineligible' for name in (
            'Personal exit', 'Verified node', 'Untrusted proxy')])
        expect(area).not_to_contain_text('workspace.')
        choose.select_option('4')
        expect(box).to_have_count(0)
        digest.fill('')
        expect(choose).to_have_count(0)
        run.click()
        expect(area).to_contain_text('No SHA-256 supplied')
        area.get_by_role('button', name='Clear inputs and results').click()
        expect(digest).to_have_value('')
        expect(box).to_have_count(0)
