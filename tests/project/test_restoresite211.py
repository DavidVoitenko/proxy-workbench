"""Loss of the guest reply after confirmation, through deploy.main and a simulated pct."""
import json
import os
import subprocess
import unittest
from unittest.mock import patch

from tests.delivery import test_deploy200


@unittest.skipUnless(os.name == 'posix', 'guest needs flock')
class RecoveryReceipt(unittest.TestCase):
    def setUp(self):
        self.ct = test_deploy200.Deployment()
        self.addCleanup(self.ct.doCleanups)
        self.ct.setUp()

    def status(self):
        return self.ct.cli('status', '--ctid', '105', '--apply')

    def recover(self, state, code=0):
        return self.ct.apply('recover', state['candidate'], '--recovery-id', state['recovery_id'], code=code)

    def test_lost_reply_after_interrupted_rollback_confirms_without_restart(self):
        ct = self.ct
        ct.install(ct.first, '--create-user')
        ct.install(ct.second)
        ct.apply('disable', ct.second)
        publication = ct.base / 'data/ranked.json'
        publication.write_bytes(b'[]')
        ct.interrupt(ct.first, ct.apply, 'rollback', ct.first, '--from-sha256', ct.second)
        state = self.status()
        self.assertRegex(state['recovery_id'], '^[a-f0-9]{32}$')
        self.assertEqual(self.status(), state)
        (ct.root / ct.first).unlink()
        (ct.root / ct.second).unlink()
        pct = ct.pct

        def disconnect(*args):
            result = pct(*args)
            if args[0] == 'exec' and args[-3] == 'recover-bound':
                self.assertFalse(json.loads(result)['replayed'])
                raise subprocess.TimeoutExpired('pct', 600)
            return result

        with patch.object(ct, 'pct', disconnect):
            self.assertEqual(self.recover(state, code=1)['status'], 'refused')
        self.assertFalse((ct.base / '.deploy.pending').exists())
        self.assertEqual(ct.running, ct.second)
        self.assertFalse(ct.enabled)
        self.assertEqual(self.status()['previous'], ct.first)
        ct.events.clear()
        for _ in range(2):
            report = self.recover(state)
            self.assertTrue(report['replayed'] and report['recovered'] and report['ready'])
            self.assertEqual(report['current'], ct.second)
            self.assertEqual(report['recovery_id'], state['recovery_id'])
            self.assertFalse(report['enabled'])
        self.assertEqual(self.recover(state | dict(candidate=ct.second), code=1)['status'], 'refused')
        ct.broken = ct.second
        self.assertEqual(self.recover(state, code=1)['status'], 'refused')
        ct.broken = None
        ct.enabled = True
        self.assertEqual(self.recover(state, code=1)['status'], 'refused')
        self.assertEqual(ct.events, [])
        self.assertEqual(ct.calls.count('push'), 2)
        self.assertEqual(publication.read_bytes(), b'[]')

    def test_same_candidate_new_attempt_cannot_be_cancelled_by_stale_retry(self):
        ct = self.ct
        ct.interrupt(ct.first, ct.install, ct.first, '--create-user')
        original = self.status()
        self.assertFalse(self.recover(original)['replayed'])
        confirmation = self.recover(original)
        self.assertTrue(confirmation['recovered'] and confirmation['replayed'])
        self.assertIsNone(confirmation['current'])
        self.assertFalse(confirmation['enabled'] or confirmation['ready'])
        ct.interrupt(ct.first, ct.install, ct.first)
        pending = self.status()
        self.assertNotEqual(original['recovery_id'], pending['recovery_id'])
        ct.events.clear()
        self.assertEqual(self.recover(original, code=1)['status'], 'refused')
        self.assertEqual(self.status(), pending)
        self.assertEqual(ct.events, [])
        self.assertTrue(self.recover(pending)['recovered'])

    def test_failed_recovery_retry_then_receipt_expiry(self):
        ct = self.ct
        ct.install(ct.first, '--create-user')
        ct.interrupt(ct.second, ct.install, ct.second)
        state = self.status()
        ct.broken = ct.first
        failure = self.recover(state, code=1)
        self.assertTrue(failure['recovery_pending'])
        self.assertFalse(failure['recovered'])
        self.assertEqual(self.status()['recovery_id'], state['recovery_id'])
        ct.broken = None
        self.assertTrue(self.recover(state)['recovered'])
        ct.apply('stop', ct.first)
        ct.apply('start', ct.first)
        self.assertEqual(self.recover(state, code=1)['status'], 'refused')

    def test_stopped_service_and_tampered_receipt(self):
        ct = self.ct
        ct.install(ct.first, '--create-user')
        ct.apply('stop', ct.first)
        ct.interrupt(ct.second, ct.install, ct.second)
        state = self.status()
        self.assertTrue(self.recover(state)['recovered'])
        ct.events.clear()
        report = self.recover(state)
        self.assertTrue(report['replayed'] and report['enabled'])
        self.assertFalse(report['ready'])
        ct.candidate.write_text(f'PWB_RELEASE=releases/{ct.second}\n')
        self.assertEqual(self.recover(state, code=1)['status'], 'refused')
        self.assertTrue(ct.candidate.is_file())
        ct.candidate.unlink()
        receipt = ct.base / '.deploy.recovered'
        receipt.write_bytes(b'truncated')
        self.assertEqual(self.recover(state, code=1)['status'], 'refused')
        self.assertEqual(ct.events, [])
        self.assertIsNone(ct.running)

    def test_preview_and_legacy_pending_record(self):
        ct = self.ct
        state = dict(candidate=ct.first, recovery_id='1' * 32)
        plan = ct.cli('recover', '--ctid', '105', '--sha256', ct.first, '--recovery-id', state['recovery_id'])
        self.assertEqual(plan['recovery_id'], state['recovery_id'])
        self.assertEqual(self.recover(state | dict(recovery_id='invalid'), code=1)['status'], 'refused')
        self.assertFalse(ct.calls)
        ct.install(ct.first, '--create-user')
        journal = ct.base / '.deploy.pending'
        journal.write_text(f'{ct.first} {ct.second} 1 1\n')
        self.assertNotIn('recovery_id', self.status())
        self.assertEqual(self.recover(state | dict(candidate=ct.second), code=1)['status'], 'refused')
        self.assertTrue(ct.apply('recover', ct.second)['recovered'])
        self.assertEqual(ct.apply('recover', ct.second, code=1)['status'], 'refused')
