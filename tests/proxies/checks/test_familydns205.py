"""Offline DNS failure evidence through the normal service-evidence CLI."""
import json
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import summary as target_health
from tests.proxies.health import test_control_outages196 as controls


START = controls.files.START


def history(*groups):
    doc = controls.document(*(controls._DOWN if group == 'dns' else group for group in groups))
    for i, group in enumerate(groups):
        if group != 'dns':
            continue
        for entry in doc['history'][3*i:3*i+3]:
            entry['control']['probes'][1].update(ok=True, code=None)
            for sample in entry['row']['samples']:
                sample.update(error='ConnectError', error_code='DNS_ERROR', error_stage='dns')
    return doc


class SavedDNS(unittest.TestCase):
    # The shared fixture forbids sockets, resolution, live controls and database writes.
    setUp = controls.SavedFile.setUp
    cli = controls.SavedFile.cli

    def review(self, doc, age=1000):
        data = json.dumps(doc)
        self.path.write_text(data)
        with patch.object(target_health.time, 'time', return_value=START + age):
            report = self.cli('--file', self.path)
        self.assertEqual(self.path.read_text(), data)
        self.assertNotIn(str(START)[:8], json.dumps(report))
        return report

    def test_dns_with_reachable_ip_is_not_a_connection_loss(self):
        doc = history('dns')
        entry = doc['history'][0]
        entry['row']['samples'][0].update(error='DNS_TIMEOUT', error_code='DNS_TIMEOUT')
        entry['control']['probes'][-1].update(code='DNS_TIMEOUT')
        entry['control_at'] = doc['history'][1]['control_at']
        row, config = entry['row'], doc['config']
        mode, _ = proxytool.probe_plan(config)
        outcome = proxytool.plan_outcome_of(row['proxy'], config, mode, row['samples'])
        proxytool._stamp_evidence(row, outcome)
        report = self.review(doc)
        self.assertEqual(report['comparisons'][0]['finding'], 'device_network')
        window, = report['connectivity']['windows']
        self.assertEqual((window['finding'], window['control_times'], window['event']),
                         ('dns_failure', 2, None))
        self.assertEqual(report['connectivity']['incidents'], 0)
        d = report['diagnosis']
        self.assertEqual((d['finding'], d['reason']), ('dns_failure', 'dns_failed_tcp_passed'))
        self.assertIn('DNS', d['recommendation'])
        self.assertFalse(d['latest_window_fresh'])

    def test_distinguishes_service_path_and_connection_in_unsorted_history(self):
        doc = history('dns', [503]*3, ['ok', 'path', 'ok'], controls._DOWN, 'dns', controls._OK)
        doc['history'].reverse()
        report = self.review(doc, age=510)
        d = report['diagnosis']
        self.assertEqual((d['finding'], d['latest_finding'], d['latest_window_fresh']),
                         ('unstable', 'passed', True))
        connectivity = report['connectivity']
        self.assertEqual([(w['finding'], w['event']) for w in connectivity['windows']], [
            ('dns_failure', None), ('target', None), ('path', None), ('internet_connection', 'incident'),
            ('dns_failure', None), ('passed', 'recovery')])
        self.assertEqual(connectivity['episodes'][0]['time_to_recovery_s'], 200)

    def test_latest_window_ages_without_rewriting_history(self):
        doc = history('dns')
        self.assertTrue(self.review(doc, age=61)['diagnosis']['latest_window_fresh'])
        self.assertFalse(self.review(doc, age=62)['diagnosis']['latest_window_fresh'])
        first = doc['history'][0]
        first['control_at'] -= 1
        self.assertFalse(self.review(doc, age=61)['diagnosis']['latest_window_fresh'])
        first['row']['valid_until'] = START + 10
        d = self.review(doc, age=10)['diagnosis']
        self.assertEqual((d['finding'], d['latest_window_fresh']), ('dns_failure', False))
        first['row']['valid_until'] = first['row']['checked_at']
        self.assertEqual(self.review(doc)['diagnosis']['reason'], 'control_stale')

    def test_do_not_attribute_gaps_mixed_failures_or_unrelated_controls(self):
        for change in (
                lambda e, p: p[0].update(code=None),
                lambda e, p: p[1].update(ok=False, code='DEVICE_NETWORK_DOWN'),
                lambda e, p: p.pop(),
                lambda e, p: p[-1].update(code='TCP_TIMEOUT'),
                lambda e, p: p[-1].update(code=None),
                lambda e, p: p[-1].update(code='PRIVATE name resolution message'),
                lambda e, p: p[-1].update(headers_sent=True),
                lambda e, p: p[-1].update(method='POST'),
                lambda e, p: e['row']['samples'].pop(),
                lambda e, p: e['row']['samples'][0].update(error='ConnectTimeout', error_code='TCP_TIMEOUT',
                                                           error_stage='tcp'),
                lambda e, p: e['row'].update(stage='tcp'),
                lambda e, p: e['row'].update(network_id='PRIVATE'),
                lambda e, p: e.update(control_at=e['control_at'] - 61)):
            with self.subTest(change=change):
                doc = history('dns')
                entry = doc['history'][0]
                probes = entry['control']['probes']
                change(entry, probes)
                entry['control']['checked'] = len(probes)
                report = self.review(doc)
                self.assertEqual(report['diagnosis']['finding'], 'unknown')
                self.assertEqual(report['connectivity']['windows'][0]['finding'], 'unknown')

    def test_requires_named_targets_and_independent_control_times(self):
        doc = history('dns')
        doc['config']['targets'][1]['url'] = 'https://[2001:db8::1]/'
        self.assertEqual(self.review(doc)['diagnosis']['reason'], 'numeric_target')
        doc = history('dns')
        for entry in doc['history']:
            entry['control_at'] = START + 3
        self.assertEqual(self.review(doc)['diagnosis']['reason'], 'insufficient_control_times')
        entry.pop('control')
        entry.pop('control_at')
        self.assertFalse(self.review(doc, age=4)['diagnosis']['latest_window_fresh'])
