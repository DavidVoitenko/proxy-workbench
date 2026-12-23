"""Publication summaries must agree with the complete admission verdicts."""
import dataclasses
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base import admission as core
from proxy_workbench.web import app as gui
from tests.support import web_support as ws


class ColdPublicationTests(unittest.TestCase):
    now = 1_800_000_000

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.rows = [ws.measurement(f'http://192.0.2.{i}:8080', now=self.now, age=i,
                                    valid_for=300+i*90, reliability=.8, country='DE')
                     for i in range(1, 21)]
        for row in self.rows:
            row.update(reputation={'status':'clean'}, anonymity={'level':'elite'}, protocol='http')
            row['samples'][0]['body'] = 'SENSITIVE-SAMPLE'
        ws.publish_generation(self.home, self.rows, ws.profile_id(), now=self.now)
        self.app = gui.App(self.home)
        self.addCleanup(self.app.close)
        self.snapshot = self.app.snapshot()
        self.policy = self.app.snapshot_policy(self.snapshot.status)

    def verify(self, rows, policy=None, *, compact):
        snapshot = gui.Snapshot(self.snapshot.state, generation=self.snapshot.generation,
                                rows=rows, status=self.snapshot.status)
        with patch.object(self.app, 'snapshot_policy', return_value=policy or self.policy):
            with patch.object(core, 'current_publication', return_value=None):
                ordinary = self.app._summarize_publication(snapshot, self.now)
            with patch.object(core, 'select', wraps=core.select) as select:
                actual = self.app._summarize_publication(snapshot, self.now)
            self.assertEqual(select.call_count, int(not compact))
        self.assertEqual(actual, ordinary)
        for offset in (0, 60, 300, 900):
            self.assertEqual(actual.report(self.now+offset), ordinary.report(self.now+offset))
        self.assertNotIn('SENSITIVE-SAMPLE', repr(actual))
        return actual

    def test_protocol_filter_reads_the_protocol_from_the_address(self):
        # A published row names its protocol in the address only.
        rows = [{key: value for key, value in row.items() if key != 'protocol'} for row in self.rows]
        for protocol, state in (('http', 'complete'), ('socks5', 'empty')):
            with self.subTest(protocol=protocol):
                scope = dict(protocol=protocol, countries=[], exclude_hosting=False)
                ws.publish_generation(self.home, rows, ws.profile_id(), now=self.now, extra=dict(scope=scope),
                                      name='.generation-' + protocol)
                status = self.app.export_status(now=self.now)
                self.assertEqual((status['state'], status['available']), (state, 20 if state == 'complete' else 0))

    def test_complete_selection_keeps_scope_deadlines_and_all_policy_checks(self):
        strict = dataclasses.replace(self.policy, strict=True, min_anonymity='elite',
                                     max_latency_ms=120, required_capabilities=frozenset({'http'}),
                                     countries=frozenset({'DE'}), protocol='http', min_success=.8)
        summary = self.verify(self.rows, strict, compact=True)
        self.assertEqual(summary.next_change, min(row['valid_until'] for row in self.rows))
        self.assertEqual(summary.status['expires_at'], max(row['valid_until'] for row in self.rows))
        for change in (dict(reputation={'status':'unknown'}), dict(latency_ms=121), dict(country='PL'),
                       dict(protocol='https'), dict(min_target_reliability=.79), dict(anonymity={'level':'unknown'})):
            with self.subTest(change=change):
                self.verify([*self.rows[:-1], dict(self.rows[-1], **change)], strict, compact=False)
        self.verify(self.rows, dataclasses.replace(strict, required_capabilities=frozenset({'speed'})), compact=False)

    def test_mixed_and_legacy_rows_preserve_reasons_time_boundaries_and_membership(self):
        for field in ('collection_id', 'profile_id', 'profile_revision', 'network_id',
                      'access_id', 'access_revision'):
            with self.subTest(field=field):
                self.verify([*self.rows, dict(self.rows[0], **{field:'other'})], compact=False)
                legacy = self.rows[0].copy()
                del legacy[field]
                self.verify([legacy], compact=False)
        self.verify([], compact=False)
        for changes in (dict(error='timeout'), dict(error_code='failed'), dict(checked_at=self.now+5),
                        dict(checked_at=True), dict(checked_at=None), dict(valid_until=self.now),
                        dict(valid_until=None), dict(valid_until=float('nan')), dict(min_target_reliability=0),
                        dict(min_target_reliability=None)):
            with self.subTest(changes=changes):
                self.verify([*self.rows, dict(self.rows[0], **changes)], compact=False)

    def test_cache_never_holds_samples_and_reevaluates_on_expiry_and_clock_rollback(self):
        with patch.object(gui, 'read_snapshot', wraps=gui.read_snapshot) as read:
            first, status = self.app._publication(self.now)
            self.assertEqual(status['available'], len(self.rows))
            self.assertNotIn('SENSITIVE-SAMPLE', repr(self.app._publication_cache))
            self.assertEqual(self.app.export_status(now=first.next_change)['expired_count'], 1)
            self.assertEqual(self.app.export_status(now=self.now)['expired_count'], 0)
            self.assertEqual(read.call_count, 3)

    def test_dynamic_policy_is_evaluated_once_per_row(self):
        deny = Mock(return_value=False)
        policy = dataclasses.replace(self.policy, deny_match=deny)
        with patch.object(self.app, 'snapshot_policy', return_value=policy):
            self.app._summarize_publication(self.snapshot, self.now)
        self.assertEqual(deny.call_count, len(self.rows))
