"""Country rules must survive local export, snapshot reload and transient commands."""
from contextlib import closing
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws


class CountryExportTests(unittest.TestCase):
    def setUp(self):
        now = time.time()
        self.rows = [
            dict(ws.measurement('http://192.0.2.1:8000', country='DE', now=now), exit_ip='198.51.100.1'),
            dict(ws.measurement('http://192.0.2.2:8000', country='NL', now=now), anonymity={'exit_ip':'2001:db8::2'}),
            dict(ws.measurement('http://192.0.2.3:8000', country='FR', now=now), exit_country='NL'),
            ws.measurement('http://192.0.2.4:8000', country='DE', now=now),
        ]
        self.home = ws.build_data(self.rows, now=now, publish=False, case=self)
        self.app = gui.App(self.home)
        self.addCleanup(self.app.close)

    @staticmethod
    def resolve(address):
        return {'198.51.100.1':'NL','2001:db8::2':'DE'}.get(address)

    def test_country_match_never_skips_maximum_latency(self):
        criterion = proxytool.country_criterion(['NL'], basis='exit')
        row = dict(self.rows[0],latency_ms=150)
        for limit, allowed in ((149, False), (150, True), (None, True)):
            self.assertEqual(proxytool.matches_selection(row, max_latency=limit, criterion=criterion,
                                                         exit_country_of=self.resolve), allowed)

    def publish(self, basis, unknown):
        with closing(proxytool.open_db(self.home/'proxies.sqlite3')) as db:
            report = proxytool.export(db, ws.profile_id(), self.home/'exports', countries=('NL',),
                                      country_basis=basis, country_unknown=unknown,
                                      country_of=self.resolve, client_target='1.10.0', max_age_seconds=900)
        return report, self.app.snapshot()

    def test_offline_export_and_reopen_use_recorded_exit_even_without_geoip(self):
        for basis, policy, selected in (
            ('exit', 'exclude', [0,2]),
            ('either', 'exclude', [0,1,2]),
            ('exit', 'include_unverified', [0,2,3]),
            ('exit', 'require_measurement', [0,2,3]),
            ('endpoint', 'exclude', [1]),
        ):
            with self.subTest(basis=basis, unknown=policy):
                report, snapshot = self.publish(basis, policy)
                self.assertEqual(snapshot.state, gui.SNAPSHOT_OK)
                self.assertEqual(report['exported'], len(selected))
                results = {r['proxy']:r for r in snapshot.rows}
                self.assertEqual(set(results), {self.rows[i]['proxy'] for i in selected})
                if 0 in selected:
                    self.assertEqual(results[self.rows[0]['proxy']]['exit_country'], 'NL')
                    self.assertEqual(results[self.rows[0]['proxy']]['country'], 'DE')
                status = self.app.export_status(snapshot)
                self.assertEqual(status['freshness']['current'], len(selected))
                self.assertEqual(bool(status.get('country_filter')), basis != 'endpoint')

    def test_malformed_rule_never_falls_back_to_unrestricted_database(self):
        ws.publish_generation(self.home, self.rows, ws.profile_id(),
                              extra={'country_filter':dict(basis='mismatched', unknown='exclude', exclude=[])})
        self.assertEqual(self.app.snapshot().state,gui.SNAPSHOT_BROKEN)
        self.assertFalse(self.app.export_downloads())
        self.assertEqual(self.app.results({'view':['all']})['total'],0)

    def test_export_controls_reach_worker_and_do_not_change_next_scan(self):
        body = dict(action='export',settings=dict(gui.defaults(),countries='NL'),
                    country_basis='exit', country_unknown='require_measurement')
        before = self.app.settings()
        finished = threading.Event()
        with patch.object(gui.subprocess,'Popen') as popen:
            popen.return_value.poll.side_effect = lambda: 0 if finished.is_set() else None
            popen.return_value.wait.side_effect = lambda timeout=None: finished.wait(5) and 0
            for field in ('country_basis','country_unknown'):
                with self.assertRaises(ValueError):
                    self.app.start(dict(body, **{field:'unknown-rule'}))
            popen.assert_not_called()
            try:
                self.app.start(body)
                cmd = popen.call_args.args[0]
                for key,value in (('--country','NL'),('--country-basis','exit'),
                                  ('--country-unknown','require_measurement')):
                    self.assertEqual(cmd[cmd.index(key)+1],value)
                self.assertEqual(self.app.settings(),before)
            finally:
                finished.set()
