"""Offline internet connection evidence through both service-evidence CLI inputs."""

import json
import unittest

from proxy_workbench.proxies.health import history
from tests.base.storage import test_target_health_peers as peers
from tests.proxies.checks import test_target_outage167 as files
from tests.proxies.health.test_target_health_regression import control


def offline(value):
    value.update(state='device_network', code='DEVICE_DNS_FAILURE', checked=3, limit=3)
    probes = value['probes']
    probes[0].update(ok=False, code='DEVICE_DNS_FAILURE')
    probes[1].update(ok=False, code='DEVICE_NETWORK_DOWN')
    probes[2:] = [dict(kind='http', target=probes[2]['target'] if len(probes) > 2 else files.URLS[0],
                       ok=False, code='DNS_ERROR')]
    return value


class SavedJobs(unittest.TestCase):
    setUp = peers.Peers.setUp
    journal = peers.Peers.journal
    seed = peers.Peers.seed
    fill = peers.Peers.fill
    insert = peers.Peers.insert
    cli = peers.Peers.cli
    series = peers.Peers.series
    add = peers.Peers.add
    report = peers.Peers.report

    def direct(self, status, delay):
        if status != 'offline':
            return peers.Peers.direct(self, status, delay)
        scope, _ = history._profile(self.conn, self.key)
        facts = history._facts(self.config, offline(control(None).to_dict()))
        at = peers.batch._START + delay
        history._write_control(self.conn, scope, self.config, at, dict(facts, started=at))
        self.conn.commit()

    def test_device_signal_needs_a_repeat_and_both_device_probes(self):
        self.series()
        first = self.add(0, peers._NETWORK, 'offline')
        self.add(120, peers._NETWORK, 'offline', reverse=True)
        self.add(240, peers._NETWORK, None)  # DNS worked
        self.add(360, peers._SERVICE, 503)
        self.add(480, peers._PATH, 200)
        self.add(600, peers._OK, 200, delay=None)
        self.add(720, peers._OK, 200)
        self.add(840, peers._NETWORK, 'offline')
        self.add(860, peers._NETWORK, 'offline')
        single, = self.report('--job-id', first)['connectivity']['windows']
        self.assertEqual((single['control_times'], single['finding'], single['reasons']),
                         (1, 'unknown', ['insufficient_control_times']))
        result = self.report()['connectivity']
        self.assertEqual([(w['finding'], w['event']) for w in result['windows']], [
            ('internet_connection', 'incident'), ('internet_connection', 'repeated'),
            ('unknown', None), ('target', None), ('path', None), ('unknown', None),
            ('passed', 'recovery'), ('internet_connection', 'recurrence')])
        self.assertIn('partial_device_failure', result['windows'][2]['reasons'])
        self.assertEqual(result['windows'][-1]['control_times'], 2)
        self.assertEqual(result['episodes'], [
            dict(first_failure_s=0, failure_span_s=120, time_to_recovery_s=720),
            dict(first_failure_s=840, failure_span_s=20, time_to_recovery_s=None)])

    def test_one_control_time_across_jobs_or_missing_rows_cannot_confirm_a_failure(self):
        self.series()
        self.add(0, peers._NETWORK, 'offline', delay=30)
        self.add(10, peers._NETWORK, 'offline', delay=20)
        self.add(180, peers._NETWORK, 'offline')
        self.add(270, peers._NETWORK, 'offline')
        self.conn.execute('UPDATE job_item SET observation_id=NULL WHERE observation_id=?', (self.ids[1],))
        self.conn.commit()
        result = self.report()['connectivity']
        first, second, third = result['windows']
        self.assertEqual((first['control_times'], first['reasons']), (1, ['insufficient_control_times']))
        self.assertEqual(second['reasons'], ['insufficient_control_times'])
        self.assertIn('untimed_items', third['reasons'])
        self.assertEqual(result['incidents'], 0)

    def test_do_not_bridge_long_gaps_or_use_ambiguous_evidence(self):
        self.series()
        self.add(0, peers._NETWORK, 'offline')
        self.add(121, peers._NETWORK, 'offline')
        self.add(230, peers._NETWORK, 'offline', change=lambda i, r: r['samples'][0].update(
            error='ConnectionResetError', error_code='TCP_RESET') if i == 2 else None)
        self.add(340, peers._NETWORK, 'offline')
        self.add(350, peers._OK, 200)
        self.add(470, peers._NETWORK, 'offline', delay=61)
        result = self.report()['connectivity']
        self.assertEqual(result['incidents'], 0)
        self.assertTrue(all(w['finding'] == 'unknown' for w in result['windows']))
        self.assertIn('ambiguous_connection', result['windows'][2]['reasons'])


def document(*groups):
    doc = files.history()
    for offset, kinds in enumerate(groups):
        for i, kind in enumerate(kinds, 1):
            entry = files.observation(i, kind, 100 * offset + i)
            if kind == 'device':
                offline(entry['control'])
            doc['history'].append(entry)
    return doc


_DOWN = ['device'] * 3
_OK = ['ok'] * 3


class SavedFile(unittest.TestCase):
    cli = peers.Peers.cli

    def setUp(self):
        files.OutageComparisonTests.setUp(self)
        self.home = self.path.parent

    def read(self, doc):
        self.path.write_text(json.dumps(doc))
        before = self.path.read_bytes()
        result = self.cli('--file', self.path)
        self.assertEqual(before, self.path.read_bytes())
        self.assertNotIn(str(files.START)[:8], json.dumps(result))
        return result['connectivity']

    def test_chronological_scope_and_recovery(self):
        doc = document(_DOWN, [503]*3, ['ok', 'path', 'ok'], _OK, _DOWN)
        doc['history'][0]['row']['samples'][0].update(error='ConnectError', error_code='DNS_ERROR',
                                                     error_stage='dns')
        doc['history'].reverse()
        result = self.read(doc)
        self.assertEqual([(w['finding'], w['event']) for w in result['windows']], [
            ('internet_connection', 'incident'), ('target', None), ('path', None),
            ('passed', 'recovery'), ('internet_connection', 'recurrence')])
        self.assertEqual(result['windows'][0]['rows'], [15, 14, 13])
        self.assertEqual(result['episodes'][0]['time_to_recovery_s'], 300)
        self.assertEqual(result['recurrences'], 1)

    def test_insufficient_or_conflicting_evidence_does_not_open_an_incident(self):
        for change in (lambda row, probes: probes.pop(),
                       lambda row, probes: probes[1].update(ok=True, code=None),
                       lambda row, probes: probes[-1].update(status=200, ok=True, code=None),
                       lambda row, probes: probes[-1].update(code='TCP_REFUSED'),
                       lambda row, probes: probes[-1].update(target=files.URLS[1]),
                       lambda row, probes: probes[-1].update(wire={'status': 200}),
                       lambda row, probes: probes[-1].update(code=None),
                       lambda row, probes: row.update(network_id='PRIVATE'),
                       lambda row, probes: row.update(check_passed=True),
                       lambda row, probes: row.update(http_responses=1),
                       lambda row, probes: row.update(proxy='192.0.2.2:9090'),
                       lambda row, probes: row['samples'][0].update(bytes=12),
                       lambda row, probes: row['samples'][0].update(wire={'status': 200}),
                       lambda row, probes: row['samples'][0].update(headers_sent=True)):
            with self.subTest(change=change):
                doc = document(_DOWN)
                entry = doc['history'][0]
                control = entry['control']
                change(entry['row'], control['probes'])
                control['checked'] = len(control['probes'])
                result = self.read(doc)
                window, = result['windows']
                self.assertEqual((window['finding'], result['incidents']), ('unknown', 0))
                self.assertTrue(window['reasons'])

    def test_incomplete_or_contradictory_success_never_means_recovery(self):
        doc = document(_DOWN, _OK, _OK, _OK[:2], _OK, _OK)
        doc['history'][3]['row']['samples'][0].update(tls_verified=False)
        doc['history'][6]['row'].update(is_working=False)
        doc['history'][11]['control_at'] -= 61
        result = self.read(doc)
        self.assertEqual([w['finding'] for w in result['windows']],
                         ['internet_connection', 'unknown', 'unknown', 'unknown', 'unknown', 'passed'])
        self.assertEqual(result['episodes'][0]['time_to_recovery_s'], 500)
