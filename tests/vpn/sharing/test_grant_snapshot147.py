"""A background status read can overlap a vault or subscription change."""
from types import SimpleNamespace
import threading
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.vpn.sharing import grant_hours, grants_panel


class MeterSnapshotTests(unittest.TestCase):
    def test_locked_desk_reports_no_live_snapshot_without_failing_the_panel(self):
        desk = SimpleNamespace(lock=threading.Lock(), closed=False, path=Mock())
        preview = SimpleNamespace(desk=desk, closed=False, subscriptions=SimpleNamespace(_closed=False),
                                  delivery=Mock(), _now=Mock())
        preview.delivery.state.return_value = {'revision': 'current'}
        with desk.lock, patch.object(grant_hours, 'overview', return_value=[]) as overview:
            response = grants_panel.handler(SimpleNamespace(vpn_preview=preview), {'action': 'hours-status'})
            self.assertEqual(response, {'ok': True, 'rows': []})
            overview.assert_called_once_with(desk.path.parent, clock=preview._now, live=None)
            self.assertTrue(desk.lock.locked())
        preview.delivery.matches_revision.assert_called_with('current')
