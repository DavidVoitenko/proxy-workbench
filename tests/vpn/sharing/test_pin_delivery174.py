"""Exercise a short delivery handoff on the normal Desktop pin action."""
from concurrent.futures import ThreadPoolExecutor
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import grants_panel
from tests.vpn import test_clientapp203 as clients


@unittest.skipUnless(grants_panel._pin_supported(), 'requires unprivileged Desktop')
class DeliveryHandoff(clients.InstalledCore):
    def test_short_handoff_rechecks_the_file_without_retaining_earlier_locks(self):
        key, _ = self.activate(format='sing-box')
        binary = self.home / 'vpn-core' / 'sing-box'
        binary.parent.mkdir(mode=0o700)
        binary.write_bytes(b'wrong binary')
        binary.chmod(0o500)
        owner = self.preview.subscriptions
        held = owner._lock
        waiting = threading.Event()

        class Observed:
            def acquire(self, **options):
                if 'timeout' in options:
                    waiting.set()
                return held.acquire(**options)

            def release(self):
                held.release()

            def __enter__(self):
                return held.__enter__()

            def __exit__(self, *args):
                return held.__exit__(*args)

        with patch.object(grants_panel, '_sing_target', return_value='linux-arm64'), \
                patch.object(owner, '_lock', Observed()), ThreadPoolExecutor(1) as pool:
            with held:
                reply = pool.submit(self.request, key, expected=409)
                self.assertTrue(waiting.wait(3))
                self.assertTrue(self.preview.lock.acquire(blocking=False))
                self.preview.lock.release()
            self.assertEqual(reply.result()['code'], 'binary_mismatch')

    def test_busy_does_not_authorize_another_operation(self):
        key, _ = self.activate(format='sing-box')
        with self.preview.desk.lock, patch.object(grants_panel, '_pin_installation') as read:
            self.assertEqual(self.request(key, expected=409)['code'], 'busy')
            read.assert_not_called()
        self.assertIsNone(self.preview.subscriptions._pin_review)
