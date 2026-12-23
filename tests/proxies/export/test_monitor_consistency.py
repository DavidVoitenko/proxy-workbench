"""One real published generation, four local readers and one synthetic clock."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import events as export_events, service as exportsvc
from proxy_workbench.gateway import home_metrics
from proxy_workbench.gateway.rotation import pool_alerts
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import FakeKeys, get
from tests.proxies.export.test_exportsvc_publish import NOW, scope
from tests.gateway.rotation.test_pool_alerts import rows


class MonitorConsistencyTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.home / 'exports'
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([]))
        self.watcher = pool_alerts.Publication(self.root)
        self.dashboard = home_metrics._Reader(self.root)

    def publish(self, records, **run):
        artifact = exportsvc.write_snapshot(
            self.root, records, scope=scope(), now=NOW, run_state=run,
            options=exportsvc.ExportOptions(published_at=NOW, readonly=False, set_ttl_seconds=10**6))
        exportsvc.publish(artifact, self.root, confirm=True)
        return artifact.directory / 'status.json'

    def read(self, offset, *, maximum=86400, event_code=0):
        now = NOW + offset
        with patch.object(api.time, 'time', return_value=now):
            response = get(self.api, '/v1/health')
            self.assertEqual(response.status_code, 200)
            health = response.json()
            pool = pool_alerts.health(self.watcher.check(now), 1)
            metrics = home_metrics.summary(self.home, now=now, max_age=maximum, publication=self.dashboard)
            output = io.StringIO()
            with redirect_stdout(output):
                code = export_events.main(['--data', str(self.home), '--once'])
            self.assertEqual(code, event_code, output.getvalue())
            event = json.loads(output.getvalue())
        self.assertNotIn('203.0.113.', json.dumps([health, pool, metrics, event]))
        if 'event' in event:
            event = event['event']['exported']
        else:
            event = event['result']
        return ((health['state'], health['available']), pool, (metrics['state'], metrics['available']), event)

    def test_exact_row_expiry_and_clock_rollback_keep_publication_counts_fixed(self):
        self.publish(rows(1.25, 2, 2))
        for offset, available in ((0, 3), (1.24, 3), (1.25, 2), (2, 0), (-1, 0), (0, 3)):
            with self.subTest(offset=offset):
                self.assertEqual(self.read(offset), (
                    ('ok', available), ('healthy' if available else 'below', available),
                    ('healthy' if available else 'stale', available), 3))

    def test_dashboard_uses_exact_age_but_set_expiry_only_caps_disk_monitors(self):
        self.publish(rows(300, 400), expires_at=NOW + 100)
        self.assertEqual(self.read(60, maximum=60), (('ok', 2), ('healthy', 2), ('healthy', 2), 2))
        self.assertEqual(self.read(60.25, maximum=60), (('ok', 2), ('healthy', 2), ('stale', 2), 2))
        self.assertEqual(self.read(100), (('ok', 2), ('below', 0), ('stale', 0), 2))

    def test_missing_and_future_measurements_do_not_inflate_either_monitor(self):
        records = rows(100, 100, 100, 100)
        records[0]['checked_at'] = None
        records[1]['checked_at'] = True
        records[2]['checked_at'] = NOW + 100  # Never valid.
        records[3]['checked_at'] = NOW + 50
        self.publish(records)
        self.assertEqual(self.read(49), (('ok', 0), ('below', 0), ('stale', 0), 4))
        self.assertEqual(self.read(50), (('ok', 1), ('healthy', 1), ('healthy', 1), 4))
        self.assertEqual(self.read(100), (('ok', 0), ('below', 0), ('stale', 0), 4))

    def test_only_the_api_backfills_a_legacy_row_without_a_deadline(self):
        self.publish(rows(None))
        self.assertEqual(self.read(10), (('ok', 1), ('below', 0), ('stale', 0), 1))
        self.assertEqual(self.read(core.LEGACY_TTL_SECONDS), (('ok', 0), ('below', 0), ('stale', 0), 1))

    def test_broken_pointer_clears_previously_healthy_readings(self):
        self.publish(rows(200))
        self.assertEqual(self.read(1), (('ok', 1), ('healthy', 1), ('healthy', 1), 1))
        pointer = self.root / exportsvc.POINTER_NAME
        pointer.write_text('{broken', encoding='utf-8')
        self.assertEqual(self.read(2, event_code=2),
                         (('error', 0), ('corrupt', None), ('corrupt', None), 'local_state_error'))
        pointer.rename(self.root / 'saved-pointer')
        self.assertEqual(self.read(3),
                         (('error', 0), ('unavailable', None), ('unpublished', None), 'no_publication'))

    def test_status_outside_manifest_cannot_change_count_or_deadline_on_a_cache_hit(self):
        path = self.publish(rows(50, 100, 120))
        original = json.loads(path.read_bytes())
        for change in (dict(exported=12), dict(exported=True), dict(expires_at=NOW + 1)):
            with self.subTest(change=change):
                path.write_text(json.dumps(original), encoding='utf-8')
                self.assertEqual(self.read(2), (('ok', 3), ('healthy', 3), ('healthy', 3), 3))
                path.write_text(json.dumps(dict(original, **change)), encoding='utf-8')
                # API health counts actual fresh rows. A declaration disagreeing
                # with the pointer or membership must never become an event.
                self.assertEqual(self.read(2, event_code=2),
                                 (('ok', 3), ('corrupt', None), ('corrupt', None), 'local_state_error'))
                self.assertEqual(home_metrics.summary(self.home, now=NOW + 2)['state'], 'corrupt')

    def test_early_stop_and_goal_only_affect_the_completion_event(self):
        for reason, expected in (('stopped', 'incomplete'), ('want_reached', 2)):
            with self.subTest(reason=reason):
                self.publish(rows(20, 40), state='partial', stop_reason=reason, checked=2, scope_candidates=10)
                self.assertEqual(self.read(20), (('ok', 1), ('healthy', 1), ('healthy', 1), expected))
        self.publish([])
        self.assertEqual(self.read(20), (('ok', 0), ('below', 0), ('stale', 0), 0))

    def test_inconsistent_sweep_counts_cannot_be_announced_as_a_completed_check(self):
        self.publish(rows(90), checked=1, passed=3, scope_candidates=1)
        self.assertEqual(self.read(20, event_code=2),
                         (('ok', 1), ('healthy', 1), ('healthy', 1), 'local_state_error'))
