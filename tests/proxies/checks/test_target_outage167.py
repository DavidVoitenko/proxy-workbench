"""Cross-service comparisons use synthetic history through the offline CLI."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import summary as target_health
from tests.support.offline_guard import offline_network


START = 1_700_000_000
URLS = ('https://first.invalid/a', 'https://second.invalid/b')


def observation(i, kind, offset=None):
    at = START + (i if offset is None else offset)
    probes = [dict(kind=p.kind, target=p.target, ok=True) for p in diagnostics.CONTROL_CHECKS]
    state, code = 'ok', None
    if kind == 'device':
        state, code = 'device_network', 'DEVICE_NETWORK_DOWN'
        probes[1].update(ok=False, code=code)
    else:
        if type(kind) is int:
            state, code = 'target_outage', 'TARGET_OUTAGE'
        probes.append(dict(kind='http', target=URLS[0], ok=state == 'ok', code=code,
                           status=kind if type(kind) is int else 200))
    samples = []
    for target in range(2):
        for attempt in (1, 2):
            if kind in ('device', 'path'):
                fields = dict(ok=False, error='ConnectTimeout', error_stage='tcp')
            elif target == 0 and type(kind) is int:
                fields = dict(ok=False, status=kind)
            else:
                fields = dict(ok=True, status=200)
            samples.append(dict(target=target, attempt=attempt, **fields))
    return dict(row=dict(proxy=f'http://192.0.2.{i}:8080', checked_at=at, samples=samples),
                control_at=at, control=dict(state=state, checked=len(probes), limit=len(probes),
                                           code=code, reason='PRIVATE', probes=probes))


def history(*kinds):
    return dict(version=2, config=dict(attempts=2, targets=[dict(url=u) for u in URLS]),
                history=[observation(i, k) for i, k in enumerate(kinds, 1)])


class OutageComparisonTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'PRIVATE.json'
        self.enterContext(patch.object(target_health.time, 'time', return_value=START + 1000))
        for name in ('socket.socket', 'socket.getaddrinfo', 'sqlite3.connect', 'subprocess.Popen'):
            self.enterContext(patch(name, side_effect=AssertionError(name)))
        self.enterContext(patch.object(diagnostics, 'check_control', side_effect=AssertionError('live control')))
        self.enterContext(patch.object(proxytool, 'request_once', side_effect=AssertionError('live probe')))

    def cli(self, document):
        payload = json.dumps(document).encode()
        self.path.write_bytes(payload)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['service-evidence', '--file', str(self.path)])
        self.assertEqual((code, err.getvalue(), self.path.read_bytes()), (0, '', payload))
        for marker in ('PRIVATE', '.invalid', '192.0.2.', '://', 'ConnectTimeout', str(START)[:8]):
            self.assertNotIn(marker, out.getvalue())
        return json.loads(out.getvalue())['comparisons']

    def unknown(self, document, reason):
        result, = self.cli(document)
        self.assertEqual(result['finding'], 'unknown')
        self.assertIn(reason, result['reasons'])
        self.assertNotIn('failed_rows', result)
        self.assertNotIn('target', result)

    def test_chronological_periods_device_service_address_and_healthy(self):
        doc = history()
        for start, kinds in [(180, ('ok', 'path', 'ok')), (0, ('device',)*3),
                             (270, ('ok',)*3), (90, (503,)*3)]:
            doc['history'].extend(observation(i, k, start + 30*(i-1)) for i, k in enumerate(kinds, 1))
        device, target, address, passed = self.cli(doc)
        self.assertEqual((device['finding'], device['rows'], device['endpoint_hosts'], device['target_hosts']),
                         ('device_network', [4, 5, 6], 3, 2))
        self.assertEqual((target['finding'], target['target']), ('target', 0))
        self.assertIn('http_503', target['reasons'])
        self.assertEqual((address['finding'], address['failed_rows']), ('single_address', [2]))
        self.assertEqual(passed['finding'], 'passed')
        for index, item in enumerate((device, target, address, passed)):
            self.assertEqual((item['start_offset_s'], item['end_offset_s']), (index*90, index*90+60))

    def test_same_host_and_small_samples_cannot_establish_scope(self):
        self.unknown(history('device', 'device'), 'insufficient_endpoint_hosts')
        doc = history('path', 'ok', 'ok')
        doc['history'][2]['row']['proxy'] = 'socks5://192.0.2.2:9090'
        self.unknown(doc, 'insufficient_endpoint_hosts')
        doc['history'][2]['row']['proxy'] = ['PRIVATE']
        self.unknown(doc, 'unidentified_host')
        doc = history('device', 'device', 'device')
        doc['config']['targets'][1]['url'] = 'https://FIRST.invalid.:8443/b'
        self.unknown(doc, 'insufficient_target_hosts')
        doc = history(502, 502, 502)
        doc['config']['attempts'] = 1
        for entry in doc['history']:
            entry['row']['samples'] = entry['row']['samples'][::2]
        self.unknown(doc, 'insufficient_attempts')

    def test_incomplete_stale_missing_shared_and_extended_control(self):
        doc = history(504, 504, 504)
        entry = doc['history'][1]
        entry['control_at'] -= 61
        self.unknown(doc, 'control_stale')
        entry['control_at'] = START + 62
        self.unknown(doc, 'extended_window')
        for item in doc['history']:
            item['control_at'] = START
        self.unknown(doc, 'insufficient_control_times')
        del entry['control'], entry['control_at']
        self.unknown(doc, 'control_missing')
        entry['row']['samples'].pop()
        self.unknown(doc, 'incomplete')

    def test_never_select_a_winner_from_conflicting_observations(self):
        self.unknown(history(502, 503, 502), 'inconsistent_observations')
        self.unknown(history('device', 'path', 'device'), 'inconsistent_observations')
        self.unknown(history('path', 'path', 'ok'), 'multiple_or_inconsistent_paths')
        doc = history('path', 'ok', 'ok', 'ok')
        doc['history'][-1]['row']['proxy'] = '192.0.2.1:8081'
        self.unknown(doc, 'multiple_or_inconsistent_paths')
        doc = history('path', 'ok', 'ok')
        doc['history'][0]['control']['probes'][2]['target'] = URLS[1]
        self.unknown(doc, 'no_common_control')
        doc = history('device', 'device', 'device')
        direct = doc['history'][0]['control']
        direct.update(checked=3, limit=3)
        direct['probes'].append(dict(kind='http', target=URLS[0], status=200, ok=True))
        self.unknown(doc, 'control_conflict')

    def test_conflicting_peers_or_control_cannot_isolate_a_service(self):
        doc = history(503, 503, 503)
        entry = doc['history'][0]
        direct = entry['control']
        direct.update(checked=4, limit=4)
        direct['probes'].append(dict(kind='http', target=URLS[1], status=200, ok=True))
        self.assertEqual(self.cli(doc)[0]['finding'], 'target')
        direct['probes'][-1].update(status=503, ok=False)
        self.unknown(doc, 'control_conflict')
        entry['row']['samples'][2].update(status=503)
        self.unknown(doc, 'mixed_or_unconfirmed')

    def test_engine_shaped_summaries_and_default_device_controls(self):
        doc = history('device', 'device', 'device')
        for entry in doc['history']:
            direct = entry['control']
            direct.update(checked=3, limit=3)
            direct['probes'].append(dict(kind='http', target=URLS[0], ok=False, code='TCP_TIMEOUT'))
            entry['row']['probe_targets'] = [
                dict(url=u, ok=False, successes=0, reliability=0, stage='tcp', code='TCP_TIMEOUT',
                     attempts=2, outcomes={'transport_error': 2}, http_responses=0) for u in URLS]
        self.assertEqual(self.cli(doc)[0]['finding'], 'device_network')
        direct['probes'][0]['budget_limited'] = True
        self.unknown(doc, 'control_conflict')

    def test_distinct_ipv6_spellings_and_a_repeated_failure_are_one_host(self):
        doc = history('path', 'path', 'ok', 'ok')
        doc['history'][0]['row']['proxy'] = 'http://[2001:db8::1]:8080'
        doc['history'][1]['row']['proxy'] = 'http://[2001:db8:0:0:0:0:0:1]:9090'
        result, = self.cli(doc)
        self.assertEqual((result['finding'], result['failed_rows'], result['endpoint_hosts']),
                         ('single_address', [1, 2], 3))

    def test_auth_budget_or_late_read_failure_cannot_implicate_the_network(self):
        for fields in (dict(error='HTTP_407', proxy_status=407, error_stage='handshake'),
                       dict(error='ReadTimeout', error_stage='target'),
                       dict(error='ReadTimeout', status=200), dict(budget_limited=True)):
            with self.subTest(fields=fields):
                doc = history('device', 'device', 'device')
                doc['history'][0]['row']['samples'][0].update(fields)
                self.unknown(doc, 'ambiguous_connection')
        doc = history('path', 'ok', 'ok')
        doc['history'][0]['row']['probe_targets'] = [dict(url=u, ok=True) for u in URLS]
        self.unknown(doc, 'summary_conflict')
