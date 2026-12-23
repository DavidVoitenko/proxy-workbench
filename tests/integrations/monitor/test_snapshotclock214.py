"""Only distinct history blobs need a new changedetection.io timestamp."""
import unittest
from unittest.mock import Mock
from proxy_workbench.integrations.monitor.snapshot import _timestamp


class SnapshotClock(unittest.TestCase):
    def test_identical_payload_does_not_wait(self):
        clock = Mock()
        clock.time.return_value = 110.25
        self.assertEqual(_timestamp(110, False, clock), 110)
        self.assertEqual(_timestamp(None, True, clock), 110)
        clock.sleep.assert_not_called()

    def test_changed_once_in_same_second_must_advance(self):
        for later in (111, 110.75, 109):
            clock = Mock()
            clock.time.side_effect = (110.25, later)
            if later > 110.99:
                self.assertEqual(_timestamp(110, True, clock), 111)
            else:
                with self.assertRaises(ValueError):
                    _timestamp(110, True, clock)
            clock.sleep.assert_called_once_with(.75)
        clock = Mock()
        clock.time.return_value = 109.9
        with self.assertRaises(ValueError):
            _timestamp(110, False, clock)
        clock.sleep.assert_not_called()
