"""Real CLI, synthetic snapshots, managed clock and offline loopback receiver."""
import hashlib
import json
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import events, service as exportsvc
from tests.proxies.export import test_export_event_recovery as recovery
from tests.proxies.export.test_exportsvc_publish import NOW, rows, scope


def stop():
    raise KeyboardInterrupt


class DeliveryGapTests(unittest.TestCase):
    # Reuse the guarded HTTP fixture and its assertions against secret leakage.
    setUp = recovery.RecoveryTests.setUp
    publish = recovery.RecoveryTests.publish
    run_cli = recovery.RecoveryTests.run_cli
    status = recovery.RecoveryTests.status

    def watch(self, until):
        self.clock.at(until, stop)
        self.assertEqual(self.run_cli('--send')[0], 130)
        self.assertEqual(self.receiver.repeats, [])

    def write(self, *, kind='published', keep=3, run=None):
        return exportsvc.write_snapshot(
            self.root, rows(), scope=scope(), kind=kind, now=NOW, run_state=run,
            options=exportsvc.ExportOptions(published_at=NOW, readonly=False, keep_generations=keep))

    def test_two_publications_between_polls_at_identical_timestamps(self):
        keys = [self.publish()]
        self.clock.at(1, lambda: keys.append(self.publish(empty=True)))
        self.clock.at(2, lambda: keys.append(self.publish()))
        self.watch(7)
        self.assertEqual(list(self.receiver.charged), keys)
        self.assertEqual(list(self.receiver.charged.values()), [recovery.FULL, recovery.EMPTY, recovery.FULL])
        self.assertEqual(self.status()['confirmed']['event_id'], keys[-1])
        self.watch(12)
        self.assertEqual(len(self.receiver.posts), 3)

    def test_temporary_outage_and_restart_do_not_lose_the_failed_predecessor(self):
        self.receiver.mode = '503'
        keys = [self.publish()]
        self.clock.at(5, lambda: keys.append(self.publish(empty=True)))
        self.clock.at(6, lambda: keys.append(self.publish()))
        self.watch(10)
        retry_at = self.status()['backoff']['retry_at']
        self.assertEqual(len(self.receiver.posts), 3)
        self.receiver.mode = 'up'
        self.watch(80)
        self.assertGreaterEqual(self.receiver.posts[3][0], retry_at)
        self.assertEqual(list(self.receiver.charged), keys)
        self.assertIsNone(self.status()['backoff'])

    def test_new_publications_during_retry_do_not_restart_the_attempt_budget(self):
        self.receiver.mode = '503'
        keys = [self.publish()]
        self.clock.at(1, lambda: keys.append(self.publish(empty=True)))
        self.clock.at(2, lambda: keys.append(self.publish()))
        self.clock.at(4, lambda: setattr(self.receiver, 'mode', 'up'))
        self.watch(75)
        self.assertEqual([at - self.clock.start for at, *_ in self.receiver.posts[:4]], [0, 1, 3, 63])
        self.assertEqual(list(self.receiver.charged), keys)

    def test_modified_files_are_not_sent_after_backoff(self):
        self.receiver.mode = '503'
        failed = self.write()
        exportsvc.publish(failed, self.root, confirm=True)
        keys = []
        self.clock.at(4, lambda: keys.append(self.publish()))
        self.clock.at(8, lambda: (failed.directory / 'proxies.txt').write_bytes(b'tampered'))
        self.clock.at(10, lambda: setattr(self.receiver, 'mode', 'up'))
        self.watch(75)
        self.assertEqual(list(self.receiver.charged), keys)

    def test_removed_predecessor_cancels_a_short_retry_and_allows_the_current_release(self):
        self.receiver.mode = '503'
        failed = self.write()
        exportsvc.publish(failed, self.root, confirm=True)
        keys = []
        self.clock.at(1, lambda: keys.append(self.publish()))
        self.clock.at(1, lambda: (failed.directory / 'status.json').rename(self.root / 'removed.json'))
        self.clock.at(1, lambda: setattr(self.receiver, 'mode', 'up'))
        self.watch(8)
        self.assertEqual(len(self.receiver.posts), 2)
        self.assertEqual(list(self.receiver.charged), keys)

    def test_untrusted_or_unbounded_proofs_fail_closed(self):
        self.publish()
        path = self.root / exportsvc.POINTER_NAME
        data = json.loads(path.read_bytes())
        last = data['recent_publications'][-1]
        for entries in ([['../outside', '0' * 64], last], [last, last], [last] * 100,
                        [[last[0], '0' * 64]], [['.generation-aaaaaaaa', '0' * 64]]):
            with self.subTest(entries=entries[:2]):
                path.write_text(json.dumps(dict(data, recent_publications=entries)), encoding='utf-8')
                self.assertEqual(self.run_cli('--send', '--once'), (2, [dict(result='local_state_error')]))
        self.assertEqual(self.receiver.posts, [])

    def test_first_opt_in_and_once_do_not_replay_archives(self):
        self.publish()
        second = self.publish()
        self.watch(5)
        self.publish(empty=True)
        fourth = self.publish()
        self.assertEqual(self.run_cli('--send', '--once')[0], 0)
        self.assertEqual(list(self.receiver.charged), [second, fourth])

    def test_no_proof_for_staged_failed_or_diagnostic_publications(self):
        keys = [self.publish()]

        def changes():
            self.write()
            failed = self.write()
            with patch.object(exportsvc, '_atomic_write', side_effect=OSError), self.assertRaises(OSError):
                exportsvc.publish(failed, self.root, confirm=True)
            exportsvc.publish(self.write(kind='diagnostic'), self.root, confirm=True,
                              pointer_name=exportsvc.DIAGNOSTIC_POINTER_NAME)
            keys.append(self.publish(empty=True))

        self.clock.at(1, changes)
        self.watch(7)
        self.assertEqual(list(self.receiver.charged), keys)

    def test_changed_historical_counts_are_rejected_even_when_manifest_files_match(self):
        keys = [self.publish()]

        def changes():
            artifact = self.write()
            exportsvc.publish(artifact, self.root, confirm=True)
            keys.append(self.publish())
            path = artifact.directory / 'status.json'
            data = json.loads(path.read_bytes())
            path.write_text(json.dumps(dict(data, checked=42)), encoding='utf-8')

        self.clock.at(1, changes)
        self.watch(7)
        self.assertEqual(list(self.receiver.charged), keys)
        self.assertIn('superseded', [row['result'] for row in self.status()['outcomes']])

    def test_republish_previous_pointer_withdraws_intermediate_update(self):
        first = self.write()
        exportsvc.publish(first, self.root, confirm=True)
        self.clock.at(1, self.publish)
        self.clock.at(2, lambda: exportsvc.publish(first, self.root, confirm=True))
        self.watch(7)
        self.assertEqual(list(self.receiver.charged), [hashlib.sha256(first.generation.encode()).hexdigest()])

    def test_pointer_withdrawn_during_backoff_cancels_the_batch(self):
        self.receiver.mode = '503'
        self.publish()
        self.clock.at(4, self.publish)
        self.clock.at(7, lambda: (self.root / exportsvc.POINTER_NAME).rename(self.root / 'withdrawn.json'))
        self.clock.at(10, lambda: setattr(self.receiver, 'mode', 'up'))
        self.watch(80)
        self.assertEqual(len(self.receiver.posts), 3)
        self.assertEqual(self.receiver.charged, {})

    def test_pruned_and_incomplete_generations_are_skipped(self):
        keys = [self.publish()]

        def changes():
            self.publish()
            stopped = self.write(run=dict(state='partial', stop_reason='stopped', checked=3, scope_candidates=5))
            exportsvc.publish(stopped, self.root, confirm=True)
            latest = self.write(keep=2)
            exportsvc.publish(latest, self.root, confirm=True)
            keys.append(hashlib.sha256(latest.generation.encode()).hexdigest())

        self.clock.at(1, changes)
        self.watch(7)
        self.assertEqual(list(self.receiver.charged), keys)
        self.assertIn(dict(result='incomplete'), self.output)
