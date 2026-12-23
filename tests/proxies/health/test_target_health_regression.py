"""Saved evidence only, with synthetic controls and no publication or database."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base import diagnostics, http_outcomes
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import summary as health
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
URL = 'https://PRIVATE.invalid/one'
CONFIG = dict(targets=[dict(url=URL), dict(url='https://PRIVATE.invalid/two')], attempts=2)


def row(*results):
    return dict(proxy='PRIVATE-address', checked_at=NOW - 5, valid_until=NOW + 15,
                samples=[dict({'target': 0, 'attempt': index, 'ok': False}, **result)
                         for index, result in enumerate(results, 1)])


def control(status, *, url=URL):
    device = tuple(dict(kind=c.kind, target=c.target, ok=True) for c in diagnostics.CONTROL_CHECKS)
    probe = dict(kind='http', target=url, status=status, ok=status == 200,
                 code={429: 'RATE_LIMITED', 503: 'TARGET_OUTAGE'}.get(status))
    return diagnostics.ControlVerdict('ok' if probe['ok'] else 'target_outage', checked=3, limit=3,
                                      probes=(*device, probe), reason='PRIVATE-control')


class TargetHealthRegression(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        for method in ('socket.socket', 'socket.getaddrinfo', 'sqlite3.connect'):
            self.enterContext(patch(method, side_effect=AssertionError(method)))
        self.enterContext(patch.object(diagnostics, 'check_control', side_effect=AssertionError('live control')))
        self.enterContext(patch.object(proxytool, 'request_once', side_effect=AssertionError('live request')))

    def test_existing_results_api_and_detail_agree_on_response_origin(self):
        saved = row(dict(proxy_status=407), dict(proxy_status=503), dict(proxy_status=429),
                    dict(status=429, proxy_status=503), dict(status=503, error='HTTP_429'),
                    dict(error='HTTP_401', error_code='AUTH_FAILED'), dict(status=503, ok=True))
        expected = ['proxy_auth', 'connect', 'connect', 'other', 'other', 'http_4xx', 'passed']
        self.assertEqual(health.attempt_outcomes(saved, CONFIG), expected)
        self.assertTrue(http_outcomes.matches({'samples': saved['samples'][:1]}, 'proxy_auth'))
        self.assertFalse(http_outcomes.matches({'samples': saved['samples'][5:6]}, 'proxy_auth'))
        app = Mock(spec=gui.App)
        app._target_diagnostics.side_effect = lambda body: gui.App._target_diagnostics(app, body)
        app.read_connection.return_value = SimpleNamespace(close=lambda: None)
        app.result_plan.return_value = dict(profile='PRIVATE', available=True, digest='digest', hide_hosting=False)
        app._analysis_reader.return_value = CONFIG, lambda plan: iter([(saved, None, None)])
        result = gui.App.results_target_health(app, dict(query={}, mode='all', scope_digest='digest'))
        reasons = dict(proxy_auth=1, connect=2, other=2, http_4xx=1)
        self.assertEqual(result['targets'][0]['reasons'], reasons)
        self.assertEqual(health.issue(saved, 2, 0, 'mixed', 'connect')['reasons'], reasons)
        self.assertIsNone(health.issue(saved, 2, 0, 'issues', 'rate_limit'))
        self.assertNotIn('PRIVATE', json.dumps(result))

    def assess(self, saved, **changes):
        args = dict(now=NOW, control=control(503), control_at=NOW-1)
        result = health.assess_series(saved, CONFIG, 0, **dict(args, **changes))
        self.assertNotIn('PRIVATE', json.dumps(result))
        return result

    def test_matching_control_is_specific_to_the_status_and_target(self):
        for status, finding in ((429, 'rate_limit'), (503, 'http_503')):
            saved = row(dict(status=status), dict(error=f'HTTP_{status}'))
            for direct in (control(status), control(status).to_dict()):
                result = self.assess(saved, control=direct)
                self.assertEqual((result['finding'], result['attribution']), (finding, 'target'))
                self.assertEqual(result['counts'], {finding: 2})
            for direct in (None, control(200), control(503 if status == 429 else 429),
                           control(status, url=CONFIG['targets'][1]['url']), {'state': 'target_outage'}):
                self.assertEqual(self.assess(saved, control=direct)['attribution'], 'unknown')

    def test_expired_future_or_inconsistent_control_is_not_proof(self):
        saved = row(dict(status=503), dict(status=503))
        self.assertEqual(self.assess(saved, control_at=NOW-proxytool.TARGET_OUTAGE_WINDOW_S)['attribution'], 'target')
        for at in (NOW-proxytool.TARGET_OUTAGE_WINDOW_S-1, NOW+1, 0, None, True, float('nan'), float('inf')):
            self.assertEqual(self.assess(saved, control_at=at)['attribution'], 'unknown')
        for changes in (dict(checked_at=NOW+1), dict(checked_at=NOW-1000), dict(valid_until=NOW)):
            self.assertEqual(self.assess(dict(saved, **changes))['attribution'], 'unknown')
        direct = control(503).to_dict()
        for malformed in (dict(direct, checked=True), dict(direct, limit=2),
                          dict(direct, state='ok'), dict(direct, probes=direct['probes'][:2], checked=2),
                          dict(direct, probes=direct['probes']+[direct['probes'][-1]], checked=4, limit=4)):
            self.assertEqual(self.assess(saved, control=malformed)['attribution'], 'unknown')
        direct['probes'][0]['ok'] = False
        direct['state'] = 'device_network'
        result = self.assess(saved, control=direct)
        self.assertEqual((result['control'], result['attribution']), ('device_network', 'unknown'))

    def test_incomplete_or_contradictory_evidence_never_confirms_an_outage(self):
        fail = dict(status=503)
        for saved in (row(), row(fail), row(fail, dict(fail, attempt=1)), row(fail, dict(fail, attempt=3)),
                      row(fail, dict(fail, target=1)), row(fail, dict(fail, ok='yes')),
                      row(fail, dict(fail, kind='handshake')), row(fail, fail, dict(attempt=0, ok=True)),
                      dict(row(fail, fail), mode='tcp'), dict(row(fail, fail), last_observation_state='preserved')):
            result = self.assess(saved)
            self.assertEqual((result['complete'], result['finding'], result['attribution']),
                             (False, 'incomplete', 'unknown'))
        for other in (dict(status=429), dict(ok=True, status=503), dict(error='TCP_REFUSED'),
                      dict(status=503, error='HTTP_429'), dict(status=503, error_code='TIMEOUT'),
                      dict(status=503, error='CONTENT_MISMATCH'), dict(status=503, error_stage='handshake')):
            with self.subTest(other=other):
                result = self.assess(row(fail, other))
                self.assertEqual((result['finding'], result['attribution']), ('mixed', 'unknown'))

    def test_profile_bounds_and_legacy_samples_cannot_manufacture_repetition(self):
        saved = row(dict(status=503))
        single = health.assess_series(saved, dict(CONFIG, attempts=1), 0,
                                      now=NOW, control=control(503), control_at=NOW)
        self.assertEqual((single['complete'], single['attribution']), (True, 'unknown'))
        legacy = row(dict(status=503), dict(status=503))
        del legacy['samples'][0]['attempt']
        self.assertEqual(self.assess(legacy)['finding'], 'incomplete')
        self.assertEqual(health.attempt_outcomes(legacy, CONFIG), ['http_5xx', 'http_5xx'])
        for target in (-1, True, 2):
            with self.assertRaises(health.InvalidIssueQuery):
                health.assess_series(saved, CONFIG, target, now=NOW)

    def test_connection_failures_are_distinct_from_target_replies(self):
        for first in (dict(error='DNS_ERROR'), dict(error='TCP_REFUSED'), dict(proxy_status=503),
                      dict(proxy_status=429), dict(error='HTTP_407')):
            result = self.assess(row(first, dict(error='ReadTimeout')), control=control(200))
            self.assertEqual((result['finding'], result['attribution']), ('connection', 'connection'))
            self.assertNotIn('rate_limit', result['counts'])
            self.assertNotIn('http_503', result['counts'])
