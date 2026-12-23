"""Verify the bounded inherited-pair protocol with the real Rust gate."""
import os
import shutil
import tempfile
import unittest

from tests.support.offline_guard import offline_network
from tests.native.test_vpn_helper import cargo


@unittest.skipUnless(os.name == 'posix' and shutil.which('cargo'), 'requires Unix and Cargo')
class HelperPairTests(unittest.TestCase):
    def test_paired_confirmation(self):
        with offline_network(), tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory(dir='/tmp') as target:
            result = cargo('test', 'paired_', home=home, target=target)
        self.assertEqual(result.returncode, 0, result.stdout)
        for case in (
            'real_uid_and_exact_command',
            'wrong_user_or_policy_never_gets_a_token',
            'client_checks_owner_command_and_revision',
            'client_rejects_malformed_challenges',
            'cancellation_disconnect_and_replay_are_final',
            'missing_eof_times_out_and_consumes_attempt',
        ):
            self.assertIn(f'test paired_{case} ... ok', result.stdout)
