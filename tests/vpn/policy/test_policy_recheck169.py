"""Existing private profile checked through the loopback Desktop. Synthetic evidence only."""
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import domain_blocklist
from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.vpn.policy import profile as profiles
from tests.vpn import test_policy323 as fixture, test_vpn_preview


class Recheck(unittest.TestCase):
    review = fixture.Policy.review
    submit = fixture.Policy.submit
    save = fixture.Policy.save

    def setUp(self):
        fixture.Policy.setUp(self)
        self.preview = self.server.app.vpn_preview
        self.content = self.submit(self.save())['content']
        self.request = dict(action='check-profile', batch=self.body['batch'], selection=[self.row],
                            profile=self.content, number=2, delivery_revision=None)

    def verify(self, verdict, reason=None, **changes):
        response = self.client.post(fixture.TRUST, json=dict(self.request, **changes))
        self.assertEqual(response.status_code, 200, response.text[:120])
        self.assertIn('no-store', response.headers['cache-control'])
        for value in (fixture.APP, fixture.HOST, fixture.SERVER, 'PRIVATE', self.row['id'], 'exit-'):
            self.assertNotIn(value, response.text)
        result = response.json()
        self.assertEqual(result['action'], 'block')
        self.assertTrue(result['simulation'])
        self.assertEqual(result['when_unavailable'], fixture.MISSING)
        self.assertEqual(result['verdict'], verdict, result)
        if reason:
            self.assertEqual(result['reason'], reason)
        if verdict == 'keep':
            self.assertTrue(time.time() * 1000 < result.pop('expires_at_ms') <= (time.time() + 180) * 1000)
        self.assertEqual(set(result), {'verdict', 'action', 'simulation', 'reason', 'when_unavailable'})

    def test_exact_bytes_without_opening_secrets_granting_or_exporting(self):
        pending = self.save()
        with patch.object(profiles.PersonalPool, 'approve', side_effect=AssertionError), \
             patch.object(profiles.PersonalPool, 'resolve', side_effect=AssertionError), \
             patch.object(self.desk._session, 'get', side_effect=AssertionError), \
             patch.object(profiles, 'export', side_effect=AssertionError):
            self.verify('keep', 'exact_match')
            self.verify('keep')
        self.submit(pending)
        status = self.client.post(test_vpn_preview.URL, json={'action':'status'}).json()
        self.assertFalse(status['running'] or status['tunnel'] or status['devices']['listening'])

    def test_tampering_and_unexpected_inputs(self):
        for before, after in [('8443','8444'), (fixture.SERVER, '93.184.214.2'),
                ('DST-PORT,443','DST-PORT,444'), (fixture.APP,'ci-test'), (fixture.HOST, 'other.example.test'),
                ('MATCH,REJECT','MATCH,DIRECT'), ('NETWORK,UDP,REJECT','NETWORK,UDP,DIRECT'),
                ('"rules":[','"rules":["MATCH,DIRECT",'), ('"tls":true','"tls":true,"tls":true'),
                ('"tls":true','"tls":true,"password":"PRIVATE"'), ('"mode":"rule"','"mode":"rule","port":8765'),
                ('"allow-lan":false', '"allow-lan":0'), ('\n','\n\n')]:
            edited = self.content.replace(before, after)
            self.assertNotEqual(self.content, edited)
            self.verify('reject', 'invalid_profile', profile=edited)
        for data in ('/PRIVATE/not-read', 'a' * 16385, '', '{}', '\ufeff' + self.content):
            self.verify('reject', 'invalid_profile', profile=data)
        for key in ('confirm', 'direct', 'downgrade', 'trust', 'allow', 'token', 'include_credentials', 'path'):
            reply = self.client.post(fixture.TRUST, json=dict(self.request, **{key:True}))
            self.assertEqual(reply.status_code, 400)
        for changes in (dict(number=True), dict(profile={}), dict(batch=self.request)):
            reply = self.client.post(fixture.TRUST, json=dict(self.request, **changes))
            self.assertEqual(reply.status_code, 400)

    def test_replay_current_policy_measurements_and_scope(self):
        data = self.body['batch']
        self.verify('reject', 'exit_not_listed', number=1)
        self.verify('reject', 'review_policy_changed', batch=dict(data, policy=data['policy']+' '))
        self.verify('reject', 'reference_digest_mismatch', batch=dict(data, reference_sha256='0'*64))
        self.verify('reject', 'review_pin_required', batch=dict(data, reference_sha256=''))
        self.verify('reject', 'invalid_review', batch=dict(data, review='{}'))
        changed = json.loads(data['measurements'])
        changed['exits'][1]['attempts'][0]['page'] = 1
        for changes in (dict(target=fixture.TARGET + '2'), dict(target='https://' + fixture.HOST + ':444'),
                        dict(app='another'), dict(transport='udp'), dict(transport='quic'),
                        dict(measurements=json.dumps(changed)),
                        dict(blocklist=json.dumps(domain_blocklist.Blocklist([fixture.HOST], []).document()))):
            self.verify('reject', batch=self.review(dict(data, review=None, **changes)))
        policy = json.loads(data['policy'])
        policy['rules'].insert(0, dict(match='new.example.test', action='block'))
        new = self.review(dict(data, review=None, policy=json.dumps(policy)))
        self.verify('replace', 'binding_changed', batch=new)
        self.preview._policy_files.clear()
        self.verify('replace', 'binding_changed')

    def test_access_revocation_rotation_and_expiry(self):
        now = time.time()
        with patch.object(time, 'time', return_value=now + 181):
            self.verify('reject', 'profile_check')
        conn = self.desk._db['session']
        conn.execute("UPDATE personal SET expires='2000-01-01'")
        self.verify('reject', 'approval_expired')
        conn.execute("UPDATE personal SET expires=''")
        self.verify('keep')
        self.desk.handle('rotate', dict(ids=[self.row['id']], password='replacement'))
        self.verify('reject', 'approval_expired')
        stamp = time.time()
        revision = self.row['revision'] + 1
        self.assertTrue(personal_history.record(conn, self.row['id'], revision, fixture.TARGET, 'passed', 10., stamp))
        conn.execute("UPDATE personal SET checked_at=?,status='passed'", (stamp,))
        self.verify('replace', selection=[dict(self.row, revision=revision)])

    def test_local_denial_and_interruption(self):
        denylist = self.home/'denylist.txt'
        for name in (fixture.SERVER, 'https://' + fixture.HOST + ':443'):
            denylist.write_text(name)
            self.verify('reject')
        denylist.write_text('')
        self.verify('keep')
        self.preview.delivery.interrupt('network', self.preview.close)
        self.verify('reject', 'preview_expired')
        self.verify('replace', delivery_revision=self.preview.delivery.state()['revision'])

    def test_different_personal_account_and_network_hold(self):
        other = fixture.access.add(self.desk, 'Other', '93.184.214.2', host=fixture.HOST)
        self.verify('reject', 'invalid_profile', selection=[other])
        # Two logins can share the endpoint. Its IP and port do not bind the account.
        same_server = fixture.access.add(self.desk, 'No login', fixture.SERVER, host=fixture.HOST)
        self.verify('replace', 'binding_changed', selection=[same_server])
        self.preview.delivery.set_network_state(network_state='captive_portal')
        self.verify('reject', 'preview_expired')

    def test_evidence_expiring_while_comparing(self):
        batch = fixture.examples()
        measurements = json.loads(batch['measurements'])
        at = int(time.time())
        latest, earlier = measurements['exits'][1]['attempts']
        latest['at'], earlier['at'] = at - 890, at - 1000
        data = self.review(dict(batch, measurements=json.dumps(measurements)))
        current = profiles._current
        with patch.object(time, 'time', return_value=at + 5) as clock:
            def delayed(*args):
                snapshot = current(*args)
                clock.return_value = at + 10
                return snapshot
            with patch.object(profiles, '_current', side_effect=delayed):
                self.verify('reject', 'review_expired', batch=data)
            self.verify('reject', 'review_expired', batch=data)
            self.verify('reject', 'stale_canary', batch=self.review(dict(data, review=None)))

    def test_change_during_comparison(self):
        current = profiles._current
        def change(*args):
            snapshot = current(*args)
            self.desk._db['session'].execute("UPDATE personal SET status='failed'")
            return snapshot
        with patch.object(profiles, '_current', side_effect=change):
            self.verify('reject', 'approval_expired')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    setUp = fixture.browser.PersonalBrowser.setUp

    def test_compare_without_reissuing_and_clear_on_edits(self):
        from playwright.sync_api import expect

        fixture.access.add(self.server.app.personal, 'Own', fixture.SERVER, host=fixture.HOST, password='PRIVATE')
        data = fixture.examples()
        area = self.page.locator('#vpn-trust')
        area.locator('summary').click()
        area.get_by_label('Application ID').fill(fixture.APP)
        target = area.get_by_label('Host, IP or URL')
        target.fill(fixture.TARGET)

        def upload(label, content):
            area.get_by_label(label).set_input_files(
                dict(name='private.yaml', mimeType='application/json', buffer=content))

        def button(name):
            return area.get_by_role('button', name=name, exact=True)

        def choose():
            button('Check saved measurements').click()
            area.get_by_label('Exit number in current file').select_option('2')
            button('Choose a personal exit for this result').click()
            area.get_by_label('Personal exit', exact=True).select_option(index=1)

        for label, key in [('Destination policy','policy'), ('Independent reference','reference'),
                           ('Current measurements','measurements')]:
            upload(label, data[key].encode())
        digest = area.get_by_label('Approved reference SHA-256')
        digest.fill(data['reference_sha256'])
        choose()
        area.get_by_role('checkbox').check()
        self.page.once('dialog', lambda d: d.accept())
        with self.page.expect_download() as downloaded:
            button('Save device profile').click()
        content = downloaded.value.path().read_bytes()
        downloads = []
        self.page.on('download', lambda item: downloads.append(item.suggested_filename))
        label = 'Existing personal-destination.yaml'
        upload(label, content)
        digest.fill('')
        expect(button('Check saved measurements')).to_be_disabled()
        digest.fill(data['reference_sha256'])
        choose()
        compare = button('Check existing profile')
        expect(area.get_by_role('checkbox')).to_have_count(0)
        expect(button('Save device profile')).to_have_count(0)
        expect(button('Save current batch decision')).to_have_count(0)
        with self.page.expect_response(lambda r: r.url.endswith(fixture.TRUST)) as received:
            compare.click()
        self.assertNotIn('private.yaml', received.value.request.post_data)
        self.assertEqual(received.value.json()['verdict'], 'keep')
        expect(area).to_contain_text('Keep the file')
        area.get_by_label('Personal exit', exact=True).select_option(index=0)
        expect(area).not_to_contain_text('Keep the file')
        expect(compare).to_be_disabled()
        upload(label, content.replace(b'8443', b'9443'))
        choose()
        compare.click()
        expect(area).to_contain_text('Reject the file')
        expect(area).to_contain_text('Check the exit, application, domain, ports and rules.')
        self.server.app.vpn_preview._policy_files.clear()
        upload(label, content)
        choose()
        compare.click()
        expect(area).to_contain_text('Replace the file')
        expect(area).not_to_contain_text('workspace.')
        target.fill('https://private.example.test')
        expect(area).not_to_contain_text('Replace the file')
        button('Check saved measurements').click()
        area.get_by_label('Exit number in current file').select_option('2')
        expect(area).to_contain_text('Reject the file')
        expect(area).to_contain_text('The matching rule blocks this destination.')
        expect(compare).to_have_count(0)
        self.assertEqual(downloads, [])
