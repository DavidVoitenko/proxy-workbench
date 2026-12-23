"""Only synthetic local service histories, with no network or database access."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.health import summary as target_health
from tests.support.offline_guard import offline_network
from tests.proxies.health.test_target_health_regression import NOW, URL, control, row


CONFIG = dict(attempts=2, targets=[dict(url=URL, statuses=[200])])


def observation(offset, status=503, *, direct=None):
    at = NOW - 3600 + offset
    sample = dict(ok=status == 200, status=status) if status else dict(error='ReadTimeout')
    saved = dict(row(sample, sample), checked_at=at, valid_until=at + 90)
    return dict(row=saved, control=control(direct or status or 200).to_dict(), control_at=at)


def history(*entries):
    return dict(version=2, config=CONFIG, history=list(entries))


def target(*entries):
    return target_health.service_evidence(history(*entries), now=NOW)['targets'][0]


class HistoryTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        for method in ('socket.socket', 'socket.getaddrinfo', 'sqlite3.connect', 'subprocess.Popen'):
            self.enterContext(patch(method, side_effect=AssertionError(method)))
        self.enterContext(patch.object(diagnostics, 'check_control', side_effect=AssertionError('live control')))

    def test_cli_mixed_failures_recovery_and_recurrence(self):
        device = observation(300, None)
        direct = device['control']
        direct.update(state='device_network', code='DEVICE_NETWORK_DOWN', checked=2, limit=2)
        direct['probes'].pop()
        direct['probes'][1].update(ok=False, code='DEVICE_NETWORK_DOWN')
        doc = history(observation(800, 504), observation(0), observation(60), observation(100, None),
                      observation(200), device, observation(400, 200), observation(410),
                      observation(500, 429), observation(600, 200), observation(900, 200))
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'PRIVATE.json'
        payload = json.dumps(doc).encode()
        path.write_bytes(payload)
        out, err = io.StringIO(), io.StringIO()
        with (patch.object(target_health.time, 'time', return_value=NOW),
              redirect_stdout(out), redirect_stderr(err)):
            result = __main__.main(['service-evidence', '--file', str(path)])
        self.assertEqual((result, err.getvalue(), path.read_bytes()), (0, '', payload))
        for marker in ('PRIVATE', '.invalid', 'ReadTimeout', str(NOW-3600), '://'):
            self.assertNotIn(marker, out.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual((report['version'], report['total'], report['window_seconds']), (2, 11, 60))
        self.assertEqual(report['measurements'][0][0]['finding'], 'http_504')
        item = report['targets'][0]
        self.assertEqual((item['incidents'], item['recoveries']), (2, 2))
        self.assertEqual(item['windows'][0]['rows'], [2, 3])
        self.assertEqual([(w['finding'], w['event']) for w in item['windows']], [
            ('http_503', 'incident'), ('connection', None), ('http_503', 'repeated'),
            ('device_network', None), ('unstable', None), ('rate_limit', None),
            ('passed', 'recovery'), ('http_504', 'recurrence'), ('passed', 'recovery')])

    def test_missing_stale_conflicting_or_incomplete_cannot_create_an_incident(self):
        empty = dict(row=observation(0)['row'])
        stale = observation(0)
        stale['control_at'] -= 61
        expired = observation(0)
        expired['row']['valid_until'] = expired['control_at']
        partial = observation(0)
        partial['row']['samples'].pop()
        conflict = observation(0)
        conflict['row']['samples'][0]['socks5_rep'] = 1
        for entry, reason in ((empty, 'control_missing'), (stale, 'control_stale'), (expired, 'control_stale'),
                              (partial, 'incomplete'), (observation(0, direct=200), 'conflict'),
                              (conflict, 'conflict')):
            summary = target(entry, observation(1))
            self.assertEqual(summary['incidents'], 0)
            window, = summary['windows']
            self.assertEqual((window['finding'], window['reasons']), ('unknown', [reason]))

    def test_unreliable_success_cannot_split_a_single_incident(self):
        for changed in (dict(status=503), dict(proxy_status=502), dict(error='ReadTimeout'),
                        dict(stage='handshake'), dict(budget_limited=True)):
            entry = observation(100, 200)
            entry['row']['samples'][0].update(changed)
            item = target(observation(0), entry, observation(200))
            self.assertEqual((item['incidents'], item['recoveries']), (1, 0))
        entry = observation(100, 200)
        entry['row']['probe_targets'] = [dict(url=URL, ok=False, status=200)]
        self.assertEqual(target(observation(0), entry)['recoveries'], 0)
        entry = observation(100, 200)
        entry['control']['probes'][-1]['code'] = 'TIMEOUT'
        self.assertEqual(target(observation(0), entry)['recoveries'], 0)

    def test_different_targets_and_overlapping_pairs_never_supply_each_other_evidence(self):
        entry = observation(0)
        entry['row']['samples'] += [dict(s, target=1) for s in entry['row']['samples']]
        doc = history(entry)
        doc['config'] = dict(CONFIG, targets=CONFIG['targets'] + [dict(url=URL + '/different')])
        first, second = target_health.service_evidence(doc, now=NOW)['targets']
        self.assertEqual((first['incidents'], second['incidents']), (1, 0))
        self.assertEqual(second['windows'][0]['reasons'], ['control_incomplete'])
        overlapping = observation(90, 200)
        overlapping['control_at'] -= 40
        windows = target(observation(0), overlapping, observation(90))['windows']
        self.assertEqual([w['finding'] for w in windows], ['unstable'])

    def test_history_is_bounded_and_cannot_supply_a_review_clock(self):
        obs = observation(0)
        for doc in (history(), history(*[obs]*26), history(dict(obs, control_at=True)),
                    history(dict(obs, now=NOW)), history(dict(obs, control_at=NOW+1)),
                    history(observation(3601)), history(dict(row=obs['row'], control=obs['control'])),
                    dict(history(obs), now=NOW), dict(history(obs), version=2.0)):
            with self.assertRaises(ValueError):
                target_health.service_evidence(doc, now=NOW)
