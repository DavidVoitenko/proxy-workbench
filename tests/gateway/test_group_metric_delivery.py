"""Live group metrics over loopback, with a non-forwarding echo fixture."""
import base64
import json
import socket
import threading
from types import SimpleNamespace
import unittest

from proxy_workbench.gateway import stats as gateway_stats, group_metrics, group_ports
from tests.gateway import test_gateway_live_connections as live
from tests.support.gateway_support import write_export
from tests.gateway.test_gateway_metrics_window import Clock
from tests.gateway.test_group_metrics import DASHBOARD, Evaluator, parse_prometheus
from tests.gateway.test_group_ports import free_port


PREFIX = 'proxy_workbench_gateway_'
OPEN = b'Accept: application/openmetrics-text; version=1.0.0; q=0.9, text/plain; q=0.6\r\n'


def values(samples, field):
    return [value for _, value in samples.get(PREFIX + field, [])]


class GroupDelivery(unittest.TestCase):
    setUp = live.LiveConnections.setUp
    request = live.LiveConnections.request
    tunnel = live.LiveConnections.tunnel

    def group(self, name):
        if not hasattr(self, 'manager'):
            self.manager = group_ports.GroupPorts(self.home)
            self.addCleanup(self.manager.close)
        saved = self.manager.action(dict(action='save', name=name, port=free_port()))['groups'][-1]
        identifier = saved['id']
        self.manager.action(dict(action='start', id=identifier))
        return identifier, self.manager._listeners[identifier]

    def scrape(self, listener, headers=b'', code=200):
        _, reader = self.request(listener, b'GET /metrics HTTP/1.1\r\n' + headers + b'\r\n')
        head, body = reader.read().split(b'\r\n\r\n', 1)
        self.assertIn(f' {code} '.encode(), head)
        if code == 200:
            self.assertIn(b'Cache-Control: no-store', head)
            self.assertIn(b'Content-Length: ' + str(len(body)).encode(), head)
        return head, body.decode('ascii')

    def test_two_real_group_ports_keep_success_pending_and_failures_separate(self):
        identifier, first = self.group('Private Lab')
        other_id, other = self.group('Other Lab')
        head, initial = self.scrape(first)
        self.assertIn(b'text/plain; version=0.0.4', head)
        self.assertNotIn('# EOF', initial)
        _, empty = parse_prometheus(initial)
        self.assertEqual(values(empty, 'judged'), [0])
        self.assertFalse(values(empty, 'success_ratio'))
        self.assertFalse(values(empty, 'setup_mean_seconds'))
        self.assertEqual(values(empty, 'requests_total'), [0])
        self.assertEqual(values(empty, 'window_complete'), [0])

        sock, reader = self.tunnel(first, 'secret-destination.invalid:443')
        _, current = self.scrape(first)
        _, running = parse_prometheus(current)
        self.assertEqual(values(running, 'inflight'), [1])
        self.assertEqual(values(running, 'setup_observations'), [1])
        self.assertFalse(values(running, 'success_ratio'))
        self.assertEqual(values(running, 'judged'), [0])
        self.assertGreater(values(running, 'setup_mean_seconds')[0], 0)
        sock.shutdown(socket.SHUT_WR)
        self.assertEqual(reader.read(), b'')
        _, success = self.scrape(first)
        _, sample = parse_prometheus(success)
        self.assertEqual(values(sample, 'success_ratio'), [1])
        self.assertEqual(values(sample, 'inflight'), [0])
        self.assertEqual(values(sample, 'judged'), [1])
        self.assertEqual(values(sample, 'requests_total'), [1])

        _, refused = self.request(other, b'CONNECT refused.invalid:443 HTTP/1.1\r\n\r\n')
        self.assertIn(b' 502 ', refused.read())
        _, failure = self.scrape(other)
        _, sample = parse_prometheus(failure)
        self.assertEqual(values(sample, 'success_ratio'), [0])
        self.assertEqual(values(sample, 'errors_total'), [1])
        self.assertEqual(values(sample, 'judged'), [1])

        for raw, text in ((identifier, success), (other_id, failure)):
            _, samples = parse_prometheus(text)
            self.assertEqual({labels['group'] for rows in samples.values() for labels, _ in rows},
                             {group_metrics.pseudonym(raw)})
            for secret in (identifier, other_id, 'Private Lab', 'Other Lab', live.HOST, '.invalid'):
                self.assertNotIn(secret, text)

        # A scrape observes new membership even before the periodic refresh.
        write_export(self.home, [], generation='.generation-bbbbbbbb')
        _, reduced = self.scrape(first)
        for text, expected in ((success, 1), (reduced, 0)):
            types, samples = parse_prometheus(text)
            for state in ('matching', 'available'):
                self.assertEqual(Evaluator(types, samples).select(PREFIX + 'pool_addresses',
                                                               f'state="{state}"')[0][1], expected)
        self.assertEqual(values(samples, 'success_ratio'), [1])  # the previous request really completed

    def test_authenticated_openmetrics_and_prometheus_metadata(self):
        token = 'synthetic-only-password'
        listener = live.LiveConnections.start(self, token=token)
        _, denied = self.scrape(listener, OPEN, 407)
        self.assertNotIn(PREFIX, denied)
        credentials = base64.b64encode(('metrics:' + token).encode())
        auth = b'Authorization: Basic ' + credentials + b'\r\n'
        head, text = self.scrape(listener, auth + OPEN)
        self.assertIn(b'application/openmetrics-text; version=1.0.0; charset=utf-8', head)
        self.assertTrue(text.endswith('# EOF\n'))
        self.assertEqual(text.count('# EOF'), 1)
        self.assertNotIn(token, text)
        self.assertNotIn(self.proxy, text)
        self.assertIn('# TYPE ' + PREFIX + 'requests counter\n', text)
        self.assertIn(PREFIX + 'requests_total 0\n', text)
        self.assertNotIn('# TYPE ' + PREFIX + 'requests_total', text)
        for accept in (b'application/openmetrics-text;q=0', b'application/openmetrics-text; version=0.0.1',
                       b'text/plain;q=1, application/openmetrics-text;q=0.2'):
            head, text = self.scrape(listener, auth + b'Accept: ' + accept + b'\r\n')
            self.assertIn(b'text/plain; version=0.0.4', head)
            self.assertNotIn('# EOF', text)
            types, samples = parse_prometheus(text)
            self.assertEqual(types[PREFIX + 'requests_total'], 'counter')
            self.assertEqual(values(samples, 'requests_total'), [0])

    def test_openmetrics_time_unit_and_group_label_do_not_disclose_a_destination(self):
        identifier, listener = self.group('Private Lab')
        self.tunnel(listener, 'hidden.invalid:443')
        _, text = self.scrape(listener, OPEN)
        name = PREFIX + 'setup_mean_seconds'
        self.assertIn(f'# TYPE {name} gauge\n# UNIT {name} seconds\n', text)
        self.assertIn('group="' + group_metrics.pseudonym(identifier) + '"', text)
        for secret in ('Private Lab', identifier, live.HOST, 'hidden.invalid'):
            self.assertNotIn(secret, text)


class DeliveryWindow(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.stats = self.clock.stats()
        self.pool = SimpleNamespace(lock=threading.Lock(), active={},
                                    stats=dict(connections=0, retries=0, rejected=0))

    def sample(self):
        return parse_prometheus(self.stats.prometheus(self.pool).decode('ascii'))

    def test_observation_times_retries_unknowns_and_dashboard_units(self):
        exchange = self.stats.begin('tunnel')
        self.clock.advance(.25)
        self.stats.failed_attempt('http://first.invalid:8080')
        self.clock.advance(.25)
        exchange.select('http://second.invalid:8080')
        self.clock.advance(30)
        exchange.finish('ok')
        failed = self.stats.begin('forward')
        self.clock.advance(1.5)
        failed.finish('error')
        for neutral in ('empty', 'stopped'):
            self.stats.begin('tunnel').finish(neutral)
        types, sample = self.sample()
        self.assertEqual(values(sample, 'success_ratio'), [.5])
        self.assertEqual(values(sample, 'judged'), [2])
        self.assertEqual(values(sample, 'setup_observations'), [2])
        self.assertEqual(values(sample, 'setup_mean_seconds'), [1])
        dashboard = json.loads(DASHBOARD.read_text(encoding='utf-8'))
        targets = {target['expr']: panel for panel in dashboard['panels'] for target in panel.get('targets', [])}
        for field, unit in (('success_ratio', 'percentunit'), ('setup_mean_seconds', 's'),
                            ('judged', 'short'), ('inflight', 'short'), ('pool_addresses', 'short')):
            defaults = targets[PREFIX + field]['fieldConfig']['defaults']
            self.assertEqual((defaults['unit'], defaults['noValue']), (unit, 'unknown'))
            self.assertEqual(types[PREFIX + field], 'gauge')
        self.clock.advance(301)
        _, stale = self.sample()
        self.assertFalse(values(stale, 'success_ratio'))
        self.assertFalse(values(stale, 'setup_mean_seconds'))
        self.assertEqual(values(stale, 'window_complete'), [1])
        self.assertEqual(values(stale, 'requests_total'), [4])

    def test_long_tunnel_and_clock_jump_cannot_republish_an_old_setup_time(self):
        exchange = self.stats.begin('tunnel')
        self.clock.advance(.125)
        exchange.select('http://relay.invalid:8080')
        self.clock.advance(310)
        exchange.finish('ok')
        _, sample = self.sample()
        self.assertFalse(values(sample, 'setup_mean_seconds'))
        self.assertEqual(values(sample, 'success_ratio'), [1])
        interrupted = self.stats.begin('forward')
        self.clock.wall += 3600
        interrupted.select('http://relay.invalid:8080')
        _, sample = self.sample()
        self.assertFalse(values(sample, 'success_ratio'))
        self.assertFalse(values(sample, 'setup_mean_seconds'))
        self.assertEqual(values(sample, 'window_complete'), [0])
        self.assertEqual(values(sample, 'inflight'), [1])
