"""Private destination handoff. The optional live test has no external network."""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.policy import policy as vpn_policy, profile as vpn_policy_profile
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.vpn import test_policy323 as desktop


def _approved():
    return parse_exit('https://user:PRIVATE@' + desktop.SERVER + ':8443', source=Source.OWNER_APPROVED)


def _context(policy, profile, approved_bytes):
    owner = _approved()
    now = time.time()
    check = vpn_policy.ExitCheck(owner, 1, policy.id, 'passed', now, now + 240,
                                profile_id=personal_history.profile_id(desktop.TARGET))
    return dict(policy=policy, path=profile, bindings=vpn_core.Bindings(19880, 19881),
                sha256=hashlib.sha256(approved_bytes).hexdigest(), app=desktop.APP, target=desktop.TARGET,
                exit=owner, revision=1, check=check, confirm=True, confirm_credentials=True)


class Handoff(unittest.TestCase):
    review = desktop.Policy.review
    submit = desktop.Policy.submit
    save = desktop.Policy.save

    def setUp(self):
        desktop.Policy.setUp(self)
        response = self.submit(self.save())
        self.path = self.home.resolve() / response['filename']
        self.path.touch(mode=0o600)
        self.data = response['content'].encode()
        self.path.write_bytes(self.data)
        self.context = _context(vpn_policy.Policy(self.body['batch']['policy']), self.path, self.data)

    def render(self, **changes):
        return vpn_policy_profile.render_lab_config(**dict(self.context, **changes))

    def test_only_the_expected_runtime_fields_and_short_deadline(self):
        handoff = self.render()
        exported = json.loads(self.data)
        proxy, = exported['proxies']
        self.assertNotIn('password', proxy)
        expected = dict(exported, port=19880, authentication=['workbench:' + self.context['bindings'].password],
                        proxies=[dict(proxy, username='user', password='PRIVATE')])
        expected['bind-address'] = '127.0.0.1'
        self.assertEqual(json.loads(handoff.to_bytes()), expected)
        self.assertNotIn('PRIVATE', repr(handoff))
        self.assertEqual(handoff.expires_at, self.context['check'].checked_at + vpn_policy.MAX_CHECK_AGE)
        with patch.object(time, 'monotonic', return_value=10**14), self.assertRaisesRegex(VpnError, 'stale_check'):
            handoff.to_bytes()
        with patch.object(time, 'time', return_value=handoff.expires_at), self.assertRaisesRegex(VpnError, 'stale_check'):
            handoff.to_bytes()

    def test_denies_forged_and_expired_authority(self):
        check = self.context['check']
        imported = replace(check.exit, source=Source.IMPORT)
        for changes in (dict(confirm=False), dict(confirm=1), dict(confirm_credentials=1),
                        dict(confirm_credentials=False), dict(app='unrelated'), dict(sha256=None),
                        dict(sha256='0' * 64), dict(target='https://other.example.test/ready'),
                        dict(target='https://' + desktop.HOST + ':444/ready'), dict(target=desktop.TARGET + '2'),
                        dict(target='http://' + desktop.HOST + ':443/ready'), dict(exit=_approved()),
                        dict(exit=imported, check=replace(check, exit=imported)), dict(revision=2),
                        dict(check=None), dict(check=replace(check, status='failed')),
                        dict(check=replace(check, policy_id='0' * 64)), dict(check=replace(check, profile_id=None)),
                        dict(check=replace(check, expires_at=time.time() - 1))):
            with self.assertRaises(VpnError):
                self.render(**changes)

    def test_fresh_check_cannot_restore_an_ineligible_policy(self):
        for restriction in ('sensitive', 'address', 'blocked'):
            document = json.loads(self.body['batch']['policy'])
            if restriction == 'sensitive':
                document['sensitive_domains'] = {'health': [desktop.HOST]}
            elif restriction == 'address':
                document['rules'].append(dict(match='93.184.216.34', action='block'))
            else:
                document['rules'].insert(0, dict(match=desktop.HOST, action='block'))
            policy = vpn_policy.Policy(document)
            current = replace(self.context['check'], policy_id=policy.id)
            with self.assertRaisesRegex(VpnError, 'profile_denied'):
                self.render(policy=policy, check=current)

    def test_edited_file_is_rejected_even_with_a_new_digest(self):
        for before, after in ((b'93.184.214.1', b'93.184.214.2'), (b'8443', b'9443'),
                              (b'api.example.test', b'other.example.test'), (b'ci-build', b'unrelated'),
                              (b'MATCH,REJECT', b'MATCH,DIRECT'), (b'"tls":true', b'"tls":false'),
                              (b'"mode":"rule"', b'"mode":"rule","port":19880'), (b'\n', b'\n\n')):
            edited = self.data.replace(before, after)
            self.assertNotEqual(edited, self.data)
            self.path.write_bytes(edited)
            with self.assertRaisesRegex(VpnError, 'profile_mismatch'):
                self.render(sha256=hashlib.sha256(edited).hexdigest())
        self.path.write_bytes(self.data)
        if os.name == 'posix':
            self.path.chmod(0o644)
            with self.assertRaisesRegex(VpnError, 'invalid_file'):
                self.render()
            self.path.chmod(0o600)
            link = self.path.with_suffix('.link')
            link.symlink_to(self.path)
            with self.assertRaisesRegex(VpnError, 'invalid_file'):
                self.render(path=link)


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1'
                     and os.environ.get('PWB_POLICY_ALPINE_ISO') and os.environ.get('PWB_POLICY_LINUX_ARCHIVE'),
                     'requires local Alpine Virt, pinned Linux Mihomo, Chrome and Apple Silicon')
class DesktopGuest(unittest.TestCase):
    setUp = desktop.browser.PersonalBrowser.setUp

    def test_browser_download_to_pinned_linux_core(self):
        with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging'), *sys.path]):
            from vm_lab import policy_https
        policy_https.run(Path(os.environ['PWB_POLICY_ALPINE_ISO']), Path(os.environ['PWB_POLICY_LINUX_ARCHIVE']),
                         self._download)

    def _download(self):
        desktop.access.add(self.server.app.personal, 'Own', desktop.SERVER, host=desktop.HOST, password='PRIVATE')
        data = desktop.examples()
        area = self.page.locator('#vpn-trust')
        area.locator('summary').click()
        area.get_by_label('Application ID').fill(desktop.APP)
        area.get_by_label('Host, IP or URL').fill(desktop.TARGET)
        for label, key in [('Destination policy', 'policy'), ('Independent reference', 'reference'),
                           ('Current measurements', 'measurements')]:
            area.get_by_label(label).set_input_files(
                dict(name='local.json', mimeType='application/json', buffer=data[key].encode()))
        area.get_by_label('Approved reference SHA-256').fill(data['reference_sha256'])
        area.get_by_role('button', name='Check saved measurements').click()
        area.get_by_label('Exit number in current file').select_option('2')
        area.get_by_role('button', name='Choose a personal exit for this result').click()
        area.get_by_label('Personal exit', exact=True).select_option(index=1)
        area.get_by_role('checkbox').check()
        self.page.once('dialog', lambda dialog: dialog.accept())
        with self.page.expect_download() as downloaded:
            area.get_by_role('button', name='Save device profile').click()
        self.assertEqual(downloaded.value.suggested_filename, 'personal-destination.yaml')
        approved_bytes = downloaded.value.path().read_bytes()
        path = self.home.resolve() / downloaded.value.suggested_filename
        downloaded.value.save_as(path)
        path.chmod(0o600)
        context = _context(vpn_policy.Policy(data['policy']), path, approved_bytes)
        config = vpn_policy_profile.render_lab_config(**context)
        return approved_bytes, config, context['bindings']
