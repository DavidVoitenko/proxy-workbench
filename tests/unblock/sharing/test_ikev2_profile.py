"""Tests for Apple `.mobileconfig` IKEv2 profiles, schema validation, plutil lint and SharePage."""
from __future__ import annotations

import os
from pathlib import Path
import plistlib
import shutil
import stat
import subprocess
import tempfile
import unittest

from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.servers import ikev2
from proxy_workbench.unblock.sharing import ikev2_profile, ios_profile, share_page


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.ca_plan = ikev2.create_plan('203.0.113.10', devices=(('iPhone', 'iphone'), ('Mac', 'mac')), now=1_797_000_000)
        self.le_plan = ikev2.create_plan('203.0.113.10', domain='vpn.example.org', cert_mode='letsencrypt',
                                         devices=(('iPad', 'ipad'), ('Living Room', 'appletv')), now=1_797_000_000)

    def test_build_and_validate_ca_and_letsencrypt(self):
        body_ca = ikev2_profile.build_profile(self.ca_plan, 'iPhone', except_wifi=['Home'])
        info_ca = ikev2_profile.validate_profile(body_ca)
        self.assertEqual(info_ca['remote_address'], '203.0.113.10')
        self.assertEqual(info_ca['auth_method'], 'None')
        self.assertTrue(info_ca['all_traffic'])
        self.assertTrue(info_ca['exclude_local'])
        self.assertTrue(info_ca['on_demand'])
        self.assertTrue(info_ca['has_root_ca'])
        self.assertNotIn(self.ca_plan.devices[0].password, repr(info_ca))

        body_le = ikev2_profile.build_profile(self.le_plan, 'iPad', always=False)
        info_le = ikev2_profile.validate_profile(body_le)
        self.assertEqual(info_le['remote_address'], 'vpn.example.org')
        self.assertFalse(info_le['on_demand'])
        self.assertFalse(info_le['has_root_ca'])

        # `plutil -lint` verifies real Apple plist grammar on macOS.
        plutil = shutil.which('plutil')
        if plutil:
            with tempfile.TemporaryDirectory() as temp:
                for name, body in (('ca.mobileconfig', body_ca), ('le.mobileconfig', body_le)):
                    path = Path(temp, name)
                    path.write_bytes(body)
                    done = subprocess.run([plutil, '-lint', str(path)], capture_output=True, text=True, timeout=10)
                    self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_apple_sa_parameters_match_server(self):
        for plan in (self.ca_plan, self.le_plan):
            doc = plistlib.loads(ikev2_profile.build_profile(plan, plan.devices[0]))
            ike = doc['PayloadContent'][-1]['IKEv2']
            self.assertEqual(ike['EnablePFS'], 1)
            for name in ('IKESecurityAssociationParameters', 'ChildSecurityAssociationParameters'):
                self.assertEqual(ike[name], dict(EncryptionAlgorithm='AES-256-GCM', IntegrityAlgorithm='SHA2-384',
                                                 DiffieHellmanGroup=20, LifeTimeInMinutes=1440))
        stored = self.ca_plan.to_dict()
        stored.pop('modern', None)
        old = ikev2.Ikev2Plan.from_dict(stored)
        body = ikev2_profile.build_profile(old, 'iPhone')
        self.assertTrue(ikev2_profile.validate_profile(body)['has_root_ca'])
        self.assertEqual(plistlib.loads(body)['PayloadContent'][-1]['IKEv2'][
            'IKESecurityAssociationParameters']['DiffieHellmanGroup'], 19)

    def test_apple_schema_and_pfs_are_enforced(self):
        body = ikev2_profile.build_profile(self.ca_plan, 'iPhone')
        for key, value in (('LocalIdentifier', None), ('EnablePFS', 0), ('EnablePFS', True),
                           ('ExtendedAuthEnabled', True), ('IncludeAllNetworks', '1'),
                           ('LifeTimeInMinutes', 9), ('DiffieHellmanGroup', 99),
                           ('IntegrityAlgorithm', 'SHA2-256'), ('EncryptionAlgorithm', 'AES-256'),
                           ('EncryptionAlgorithm', []), ('OnDemandRules', [{'Action': {}}])):
            doc = plistlib.loads(body)
            ike = doc['PayloadContent'][-1]['IKEv2']
            target = ike if key in ike else ike['ChildSecurityAssociationParameters']
            if value is None:
                del target[key]
            else:
                target[key] = value
            with self.subTest(key=key, value=value), self.assertRaisesRegex(UnblockError, 'invalid_profile'):
                ikev2_profile.validate_profile(plistlib.dumps(doc))

    def test_validate_rejects_broken_profiles(self):
        good = plistlib.loads(ikev2_profile.build_profile(self.ca_plan, 'iPhone'))

        def check(mutator, detail):
            doc = plistlib.loads(plistlib.dumps(good))
            mutator(doc)
            with self.assertRaises(UnblockError) as caught:
                ikev2_profile.validate_profile(plistlib.dumps(doc))
            self.assertEqual(caught.exception.code, 'invalid_profile')
            self.assertEqual(caught.exception.detail, detail)

        with self.assertRaisesRegex(UnblockError, 'invalid_profile'):
            ikev2_profile.validate_profile(b'<not-a-plist>')
        check(lambda d: d.update(PayloadType='Wrong'), 'root_payload_type')
        check(lambda d: d['PayloadContent'][0].update(PayloadUUID=d['PayloadUUID']), 'payload_uuid')
        check(lambda d: d['PayloadContent'][1].update(VPNType='L2TP'), 'vpn_type')
        check(lambda d: d['PayloadContent'][1]['IKEv2']['IKESecurityAssociationParameters'].update(
            EncryptionAlgorithm='3DES'), 'ike_sa_encryption')
        check(lambda d: d['PayloadContent'][1]['IKEv2']['IKESecurityAssociationParameters'].update(
            IntegrityAlgorithm='SHA1'), 'ike_sa_integrity')
        check(lambda d: d['PayloadContent'][1]['IKEv2']['ChildSecurityAssociationParameters'].update(
            DiffieHellmanGroup=2), 'child_sa_dh_group')
        check(lambda d: d['PayloadContent'][1]['IKEv2'].update(OnDemandRules=[{'Action': 'Invalid'}]),
              'on_demand_action')
        check(lambda d: d['PayloadContent'][1]['IKEv2'].update(AuthPassword=''), 'auth_password')
        check(lambda d: d['PayloadContent'][1]['IKEv2'].update(ExtendedAuthEnabled=0), 'eap_disabled')
        # Non-CA cert inside com.apple.security.root must be rejected.
        from cryptography import x509
        from cryptography.hazmat.primitives.serialization import Encoding
        leaf_der = x509.load_pem_x509_certificate(self.ca_plan.server_certificate.encode()).public_bytes(Encoding.DER)
        check(lambda d: d['PayloadContent'][0].update(PayloadContent=leaf_der), 'root_cert_not_ca')
        check(lambda d: d['PayloadContent'][0].update(PayloadContent=b'garbage'), 'root_cert_invalid')

    def test_save_profile_is_private(self):
        body = ikev2_profile.build_profile(self.ca_plan, 'iPhone')
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp, 'nested', 'phone.mobileconfig')
            ikev2_profile.save_profile(target, body)
            self.assertEqual(target.read_bytes(), body)
            if os.name == 'posix':
                self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)

    def test_install_steps_for_all_platforms(self):
        for platform in ikev2.PLATFORMS:
            steps = ikev2_profile.install_steps(platform, has_ca=True)
            self.assertTrue(steps)
            self.assertIn('turn_on_vpn', [step['do'] for step in steps])
        self.assertIn('install_via_configurator', [step['do'] for step in ikev2_profile.install_steps('appletv')])
        with self.assertRaisesRegex(UnblockError, 'invalid_platform'):
            ikev2_profile.install_steps('linux')

    def test_share_page_marks_ikev2_profile(self):
        vpn_page = ikev2_profile.share_page(self.ca_plan, 'iPhone', host='127.0.0.1', network='127.0.0.0/24')
        payload = vpn_page._payload()
        self.assertEqual(payload['profile_kind'], 'ikev2')
        self.assertTrue(payload['files'][0]['name'].endswith('.mobileconfig'))

        dns_page = share_page.SharePage(
            files=[ios_profile.as_file(ios_profile.dns_profile('cloudflare'), 'dns')],
            host='127.0.0.1',
            network='127.0.0.0/24',
        )
        self.assertIsNone(dns_page._payload()['profile_kind'])


if __name__ == '__main__':
    unittest.main()
