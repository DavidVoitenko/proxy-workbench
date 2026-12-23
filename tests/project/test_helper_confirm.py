"""Exercise Gate::issue and its failure paths in the offline Rust harness."""
import os
import shutil
import tempfile
import unittest

from tests.support.offline_guard import offline_network
from tests.native.test_vpn_helper import cargo


@unittest.skipUnless(os.name == 'posix' and shutil.which('cargo'), 'requires Unix and Cargo')
class HelperConfirmationTests(unittest.TestCase):
    def test_gate_issues_single_use_confirmations(self):
        with offline_network(), tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory(dir='/tmp') as target:
            result = cargo('test', 'confirmation_', home=home, target=target)
        self.assertEqual(result.returncode, 0, result.stdout)
        for case in (
            'confirmation_binds_the_revision_and_is_usable_only_once',
            'confirmation_rejects_old_tokens_even_when_the_id_restarts',
            'confirmation_wrong_uid_does_not_consume_the_attempt',
            'confirmation_source_failure_cannot_downgrade_or_spend_an_id',
            'expired_confirmation_refuses_even_a_complete_frame',
        ):
            self.assertRegex(result.stdout, rf'test (tests::)?{case} \.\.\. ok')
