"""One checked personal origin and the three traffic classes. Only synthetic loopback traffic."""
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import hashlib
import io
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.sources import domain_blocklist
from proxy_workbench.vpn.policy import policy as vpn_policy, profile as vpn_policy_profile
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.proxies.sources import test_admission201 as canaries
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as fixture, test_vpn_two_hop185 as access


TRUST = '/api/vpn-trust'
HOST = 'api.example.test'
TARGET = 'https://' + HOST + '/ready'
APP = 'ci-build'
SERVER = '93.184.214.1'
MISSING = dict(action='block', direct=False, downgrade=False)


def examples():
    # User and password correspond to access.add() but are never part of a policy.
    item = parse_exit('https://user:PRIVATE@' + SERVER + ':8443', source=Source.OWNER_APPROVED)
    rules = dict(schema=1, app=APP, exit_ids=[item.id],
                 rules=[dict(match='private.example.test', action='block'),
                        dict(match='*.example.test', action='allow')],
                 sensitive_domains={'health': ['care.example.test']})
    now = int(time.time())
    common = dict(schema=1, network_id=canaries.NETWORK)
    page, file = canaries.capture(b'PRIVATE'), canaries.capture(b'file')
    reference = json.dumps(dict(**common, page=page, file=file, own_ips=[canaries.OTHER],
                                screening=dict(at=now, checked=[], hosting=[], xbl=[], sbl=[], firehol1=[])))
    attempts = [dict(row, at=now-i*600) for i, row in enumerate(canaries.attempts()[-2:])]
    measurements = dict(**common, captures=[page, file], exits=[
        dict(exit_id='a' * 64, attempts=attempts), dict(exit_id=item.id, attempts=attempts)])
    return dict(target=TARGET, app=APP, transport='tcp', policy=json.dumps(rules), blocklist=None, review=None,
                reference=reference, reference_sha256=hashlib.sha256(reference.encode()).hexdigest(),
                measurements=json.dumps(measurements), history=[])


class Policy(unittest.TestCase):
    def setUp(self):
        fixture.DesktopPreview.setUp(self)
        self.client = fixture.DesktopPreview.start(self)
        self.row = access.add(self.desk, 'Own', SERVER, host=HOST, password='PRIVATE')
        self.body = dict(action='policy-export', step='review', selection=[self.row], confirm=True,
                         batch=self.review(examples()), number=2)

    def review(self, inputs):
        report = self.client.post(TRUST, json=inputs).json()
        self.assertEqual(report['when_unavailable'], MISSING)
        self.assertEqual(report['action'], 'block')
        return dict(inputs, review=json.dumps(report['review']))

    def submit(self, body, *, denied=False):
        reply = self.client.post(fixture.URL, json=body)
        self.assertIn(reply.status_code, (400, 409) if denied else (200,), reply.json().get('code'))
        self.assertIn('no-store', reply.headers['Cache-Control'])
        if denied or body['step'] != 'save':
            self.assertNotIn('content', reply.json())
            self.assertNotIn(SERVER, reply.text)
            self.assertNotIn(HOST, reply.text)
        self.assertNotIn('PRIVATE', reply.text)
        return reply.json()

    def save(self):
        review = self.submit(self.body)
        self.assertEqual(set(review), {'token', 'expires_in'})
        return dict(self.body, step='save', confirm_file=True, token=review['token'])

    def test_application_transport_selection_and_three_classes(self):
        scope = {k:self.body['batch'][k] for k in ('policy', 'target', 'app', 'transport', 'blocklist')}
        scope['action'] = 'explain'
        for change, matches in [
            ({}, (True, True, True)), (dict(target='http://' + HOST + ':443'), (True, True, False)),
            (dict(target=HOST + ':53'), (True, True, False)),
            (dict(target='CARE.example.test.'), (True, False, False)),
            (dict(target='private.example.test'), (False, False, False)),
            (dict(app='foreign'), (False, False, False)), (dict(transport='quic'), (False, False, False)),
            (dict(blocklist=json.dumps(domain_blocklist.Blocklist([HOST], []).document())), (False, False, False))
        ]:
            with self.subTest(change=change):
                reply = self.client.post(TRUST, json=dict(scope, **change))
                self.assertEqual(reply.status_code, 200)
                report = reply.json()
                self.assertEqual(report['when_unavailable'], MISSING)
                for name, candidate in zip(('own', 'verified', 'untrusted'), matches):
                    self.assertIs(report['classes'][name]['traffic_candidate'], candidate)
                    self.assertEqual(report['classes'][name]['action'], 'block')
                self.assertNotIn('example.test', reply.text)
        for key in ('direct', 'downgrade', 'allow', 'exit_class', 'tls'):
            self.assertEqual(self.client.post(TRUST, json=dict(scope, **{key:True})).status_code, 400)

    def test_bound_udp_proof_never_authorizes_tcp_or_third_party(self):
        approved = parse_exit('socks5://' + SERVER + ':443', source=Source.OWNER_APPROVED).confirmed(udp=True)
        policy = vpn_policy.Policy(dict(schema=1, app=APP, exit_ids=[approved.id],
                                        rules=[dict(action='allow', match=canaries.IP)]))
        proof = vpn_policy.ExitCheck(approved, 1, policy.id, 'passed', 20, 200,
                                     profile_id='7'*24, transport='udp')
        context = dict(exit=approved, app=APP, transport='udp', check=proof, revision=1, profile_id='7'*24, now=21)
        self.assertTrue(policy.decide(canaries.IP, **context))
        self.assertFalse(policy.decide(canaries.IP, **dict(context, transport='tcp')))
        self.assertFalse(policy.decide(canaries.IP, **dict(context, check=replace(proof, transport='tcp'))))
        self.assertFalse(policy.decide(canaries.IP, **dict(context, now=200)))
        for denied in (approved.confirmed(udp=False), approved.confirmed(),
                       replace(approved, source=Source.IMPORT).confirmed(udp=True)):
            self.assertFalse(policy.decide(canaries.IP, **dict(context, exit=denied, check=replace(proof, exit=denied))))

    def test_one_use_file_and_cli_outage(self):
        request = self.save()
        reply = self.submit(request)
        self.submit(request, denied=True)
        self.assertEqual(reply['filename'], 'personal-destination.yaml')
        doc = json.loads(reply['content'])
        proxy, = doc['proxies']
        self.assertEqual(proxy['server'], SERVER)
        self.assertNotIn('username', proxy)
        self.assertNotIn('password', proxy)
        self.assertFalse(doc['tun']['enable'] or doc['dns']['enable'] or doc['allow-lan'])
        self.assertEqual(doc['rules'], ['NETWORK,UDP,REJECT',
            f'AND,((NETWORK,TCP),(PROCESS-NAME,{APP}),(DOMAIN,{HOST}),(DST-PORT,443)),' + proxy['name'],
            'MATCH,REJECT'])
        policy, profile = self.home/'policy.json', self.home/'profile.yaml'
        policy.write_text(request['batch']['policy'])
        profile.write_text(reply['content'])

        def cli(app=APP, target=TARGET, transport='tcp', denied=False):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = __main__.main(['vpn-policy', 'explain', target, '--file', str(policy), '--app', app,
                                      '--transport', transport, '--profile', str(profile)])
            self.assertEqual(code, 2 if denied else 0, err.getvalue())
            for value in (SERVER, HOST, str(self.home), APP, proxy['name']):
                self.assertNotIn(value, out.getvalue() + err.getvalue())
            if denied:
                self.assertEqual(json.loads(err.getvalue())['error'], 'invalid_profile')
                return
            result = json.loads(out.getvalue())['profile']
            self.assertEqual(result['when_unavailable'], MISSING)
            self.assertFalse(result['ownership_verified'])
            return result['when_available']

        self.assertEqual(cli(), 'own')
        for change in (dict(app='other'), dict(target='https://sub.' + HOST),
                       dict(target='private.example.test:443'), dict(target=HOST + ':8443'),
                       dict(target=HOST), dict(transport='udp')):
            self.assertEqual(cli(**change), 'block')
        for changed in (dict(doc, rules=doc['rules'][:-1] + ['MATCH,DIRECT']),
                        dict(doc, rules=doc['rules'][:1] + ['MATCH,DIRECT'] + doc['rules'][1:]),
                        dict(doc, proxies=[dict(proxy, username='account', password='')]),
                        dict(doc, proxies=[dict(proxy, server='127.0.0.1')]),
                        dict(doc, proxies=[dict(proxy, **{'skip-cert-verify':True})]),
                        dict(doc, tun={'enable':True})):
            profile.write_text(json.dumps(changed))
            cli(denied=True)

    def test_no_pin_missing_owner_mismatch_changed_policy_or_denied_destination(self):
        batch = self.body['batch']
        for change in (dict(review=None), dict(reference_sha256=None), dict(app='different'),
                       dict(policy=batch['policy']+' '), dict(history=[batch['measurements']])):
            self.submit(dict(self.body, batch=dict(batch, **change)), denied=True)
        for target in ('http://' + HOST + ':443', 'https://private.example.test', 'https://care.example.test',
                       'https://another.example.test', 'https://' + HOST + '/another', 'https://' + HOST + ':8443'):
            self.submit(dict(self.body, batch=self.review(dict(batch, target=target, review=None))), denied=True)
        policy = json.loads(batch['policy'])
        policy['rules'].append(dict(match=canaries.IP, action='block'))
        altered = json.loads(batch['measurements'])
        altered['exits'][1]['attempts'][0]['page'] = 1
        for change in (dict(transport='udp'), dict(policy=json.dumps(policy)), dict(measurements=json.dumps(altered)),
                       dict(blocklist=json.dumps(domain_blocklist.Blocklist([HOST], []).document()))):
            self.submit(dict(self.body, batch=self.review(dict(batch, review=None, **change))), denied=True)
        other = access.add(self.desk, 'Other', '93.184.214.2', host=HOST)
        for change in (dict(selection=[]), dict(selection=[other]), dict(selection=[self.row, other]),
                       dict(confirm=1), dict(number=True), dict(number=1), dict(number=3), dict(direct=True)):
            self.submit(dict(self.body, **change), denied=True)

    def test_recheck_on_confirmation_and_before_returning_bytes(self):
        for change in (dict(confirm_file=1), dict(token='0'*64), dict(include_credentials=True)):
            request = self.save()
            self.submit(dict(request, **change), denied=True)
            self.submit(request, denied=True)
        request = self.save()
        with patch.object(vpn_policy_profile.time, 'monotonic', return_value=10**14):
            self.submit(request, denied=True)
        request = self.save()
        original = vpn_policy_profile._render
        with patch.object(vpn_policy_profile, '_render', side_effect=lambda *a:
                          original(*a).replace(b'MATCH,REJECT', b'MATCH,DIRECT')):
            self.submit(request, denied=True)
        request = self.save()

        def stopped(*args):
            data = original(*args)
            self.desk._db['session'].execute("UPDATE personal SET status='failed' WHERE id=?", (self.row['id'],))
            return data
        with patch.object(vpn_policy_profile, '_render', side_effect=stopped):
            self.submit(request, denied=True)
        self.assertFalse(self.client.post(fixture.URL, json=dict(action='status')).json()['devices']['listening'])

    def test_unapproved_source_and_interrupted_delivery(self):
        imported = parse_exit('https://user:PRIVATE@' + SERVER + ':8443', source=Source.IMPORT)
        with patch('proxy_workbench.vpn.personal.PersonalPool.resolve', return_value=[imported]):
            self.submit(self.body, denied=True)
        request = self.save()
        preview = self.server.app.vpn_preview
        preview.delivery.interrupt('network', preview.close)
        self.submit(request, denied=True)
        status = self.client.post(fixture.URL, json=dict(action='status')).json()
        self.body['delivery_revision'] = status['delivery']['revision']
        self.submit(dict(request, delivery_revision=self.body['delivery_revision']), denied=True)
        self.submit(self.save())

    def test_measurement_expires_while_rendering(self):
        batch = examples()
        data = json.loads(batch['measurements'])
        now = int(time.time())
        latest, earlier = data['exits'][1]['attempts']
        latest['at'], earlier['at'] = now - 890, now - 1000
        self.body['batch'] = self.review(dict(batch, measurements=json.dumps(data)))
        request = self.save()
        original = vpn_policy_profile._render
        with patch.object(time, 'time', return_value=now + 5) as clock:
            def delayed(*args):
                result = original(*args)
                clock.return_value = now + 10
                return result
            with patch.object(vpn_policy_profile, '_render', side_effect=delayed) as render:
                self.submit(request, denied=True)
                render.assert_called_once()


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_from_empty_selection_to_confirmed_restricted_file(self):
        from playwright.sync_api import expect

        access.add(self.server.app.personal, 'Own', SERVER, host=HOST, password='PRIVATE')
        data = examples()
        area = self.page.locator('#vpn-trust')
        area.locator('summary').click()
        area.get_by_label('Application ID').fill(APP)
        target = area.get_by_label('Host, IP or URL')
        target.fill('https://care.example.test')
        def click(name):
            browser.PersonalBrowser.button(area, name).click()

        def upload(label, key):
            area.get_by_label(label).set_input_files(
                dict(name='local.json', mimeType='application/json', buffer=data[key].encode()))

        upload('Destination policy', 'policy')
        digest = area.get_by_label('Approved reference SHA-256')
        digest.fill('incomplete')
        expect(browser.PersonalBrowser.button(area, 'Check saved measurements')).to_be_disabled()
        click('Test destination rules')
        expect(area).to_contain_text('No approved personal exit → Block')
        expect(area).to_contain_text('Protected services cannot use third-party exits.')
        expect(area).to_contain_text('Verified node · Ineligible')
        upload('Independent reference', 'reference')
        upload('Current measurements', 'measurements')
        target.fill(TARGET)
        click('Test destination rules')
        expect(area).to_contain_text('Verified node · Requires separate checks')
        expect(browser.PersonalBrowser.button(area, 'Check saved measurements')).to_be_disabled()
        digest.fill(data['reference_sha256'])
        click('Check saved measurements')
        position = area.get_by_label('Exit number in current file')
        expect(position).to_be_visible()
        choose = 'Choose a personal exit for this result'
        expect(browser.PersonalBrowser.button(area, choose)).to_have_count(0)
        position.select_option('2')
        click(choose)
        personal = area.get_by_label('Personal exit', exact=True)
        expect(personal).to_be_visible()
        personal.select_option(index=1)
        save = browser.PersonalBrowser.button(area, 'Save device profile')
        expect(save).to_be_disabled()
        area.get_by_role('checkbox').check()
        downloads = []
        self.page.on('download', lambda item: downloads.append(item.suggested_filename))
        self.page.once('dialog', lambda d: d.dismiss())
        save.click()
        expect(save).to_have_count(0)
        self.assertEqual(downloads, [])
        click(choose)
        personal.select_option(index=1)
        area.get_by_role('checkbox').check()
        messages = []

        def accept(dialog):
            messages.append(dialog.message)
            dialog.accept()

        self.page.once('dialog', accept)
        with self.page.expect_download() as downloaded:
            save.click()
        self.assertIn(APP, messages[0])
        self.assertIn(HOST, messages[0])
        self.assertEqual(downloaded.value.suggested_filename, 'personal-destination.yaml')
        self.assertEqual(downloads, ['personal-destination.yaml'])
        contents = downloaded.value.path().read_text()
        self.assertNotIn('PRIVATE', contents)
        self.assertNotIn('DIRECT', contents)
        tag = 'exit-' + json.loads(data['policy'])['exit_ids'][0]
        doc = json.loads(contents)
        self.assertEqual(doc['proxies'], [{'name': tag, 'type': 'http', 'server': SERVER,
            'port': 8443, 'tls': True, 'skip-cert-verify': False}])
        self.assertEqual(doc['rules'], ['NETWORK,UDP,REJECT',
            f'AND,((NETWORK,TCP),(PROCESS-NAME,{APP}),(DOMAIN,{HOST}),(DST-PORT,443)),{tag}',
            'MATCH,REJECT'])
        expect(area).not_to_contain_text('workspace.')
        target.fill('https://other.example.test')
        expect(position).to_have_count(0)
