"""A burst of warnings needs only the last failure time."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import weakref

from proxy_workbench.unblock.connection import runtime_spare


class WarningLifetime(unittest.TestCase):
    def test_burst_needs_only_previous_failure_and_expires_at_five_seconds(self):
        class Stamp(float):
            pass

        live = weakref.WeakSet()
        stamps = iter([10 + i / 1024 for i in range(256)] + [10 + 255 / 1024 + 5])

        def monotonic():
            value = Stamp(next(stamps))
            live.add(value)
            return value

        counts, decisions = [], []

        def warnings(closer):
            for _ in range(257):
                yield '[TCP] dial Open test error: no answer'
                counts.append(len(live))

        spare = runtime_spare.Spare()
        spare._heard = 0.0
        spare._doubt = lambda core, sure: decisions.append(sure)
        core = SimpleNamespace(controller=SimpleNamespace(warnings=warnings))
        with patch.object(runtime_spare, 'time', SimpleNamespace(monotonic=monotonic)):
            spare._overhear(core, None)
        self.assertEqual(decisions, [False] + [True] * 255 + [False])
        self.assertLessEqual(max(counts), 2)
