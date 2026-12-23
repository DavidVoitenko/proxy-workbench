"""Verify the approved destination and the selected endpoint on the same bytes."""
import json
from unittest import TestCase
from unittest.mock import patch

from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.clients import devices as vpn_devices
from tests.vpn.clients import test_device_policy_recovery133 as fixture


class RestrictedFormats(TestCase):
    setUp = fixture.PolicyRecovery.setUp
    post = fixture.PolicyRecovery.post

    def test_format_review_matches_actual_delivery_capabilities(self):
        for passwords in (False, True):
            report = self.post('formats', selection=self.selected, confirm=True,
                               include_credentials=passwords, confirm_credentials=passwords,
                               destination_policy=fixture.POLICY)
            for kind in ('links', 'base64'):
                row = report['formats'][kind]
                self.assertEqual((row['export'], row['included'], row['skipped']), ('refused', 0, 1))
                self.assertEqual(row['refusal'], 'unsupported_policy')
            for kind in ('clash', 'sing-box'):
                self.assertEqual(report['formats'][kind]['export'], 'ready')
            self.assertNotIn('.invalid', json.dumps(report))

    def test_different_server_with_the_original_selection_tag_is_refused(self):
        for kind in ('clash', 'sing-box'):
            original = vpn_devices.RENDERERS[kind]

            def swap(*args, **kwargs):
                doc = json.loads(original(*args, **kwargs).to_bytes())
                member = doc['proxies'][0] if kind == 'clash' else doc['outbounds'][1]
                member['server'] = 'mismatched.invalid'
                return vpn_core._encode(doc)

            options = dict(selection=self.selected, confirm=True, include_credentials=True, confirm_credentials=True,
                           destination_policy=fixture.POLICY)
            with self.subTest(kind=kind), patch.dict(vpn_devices.RENDERERS, {kind: swap}):
                self.assertEqual(self.post('formats', **options)['formats'][kind]['export'], 'refused')
                for action, extra in [('export', {}), ('issue', dict(minutes=5))]:
                    result = self.post(action, format=kind, expected=400, **extra, **options)
                    self.assertEqual(result['code'], 'invalid_policy')
        self.assertFalse(self.post('status')['devices']['served'])
