"""Compare anonymous retry slots and actual local test --json runs."""
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import unittest

from proxy_workbench.reports import check_explanation as ce
from tests.reports import test_tunnel_loopback132 as single, test_tunnel_retries133 as retries
from tests.reports.test_check_explanation import row, sample


def direct(samples, counts=(2, 1)):
    targets = [dict(index=i, ok=False, attempts=n) for i, n in enumerate(counts)]
    item = dict(ok=False, proxy='http://127.0.0.1:1', state='failed', targets=targets,
                attempt_details=samples)
    return dict(items=[item], unique=1, checked=1, pending=0)


class CompareRetries(unittest.TestCase):
    setUp = single.DirectTunnelCheck.setUp
    command = single.DirectTunnelCheck.command
    measure = retries.TunnelRetries.measure

    def compare_cli(self, first, second):
        a = self.folder / 'source-private.json'
        a.write_text(json.dumps(first), encoding='utf-8')
        page = self.folder / 'result-private.html'
        args = ['explain-check', str(a), '--compare', '-', '--evidence', '--lang', 'ru']
        result = self.command(*args, '--json', data=json.dumps(second))
        self.command(*args, '--html', str(page), data=json.dumps(second))
        html = page.read_text(encoding='utf-8')
        for secret in (single.SECRET, '127.0.0.1', 'source-private', 'result-private', 'X-Private', '://'):
            self.assertNotIn(secret, result + html)
        self.assertIn('нет идентификаторов целей и профиля', html)
        self.assertNotIn('Изменение времени попытки', html)
        self.assertNotIn('Первое различие статусов', html)
        return json.loads(result), html

    def test_interleaved_connect_and_socks5_with_missing_positions(self):
        _, first, _ = self.measure('http', ('https', 'http'))
        _, second, _ = self.measure('socks5', ('http',))
        result, html = self.compare_cli(first, second)
        self.assertFalse(result['comparable'])
        self.assertEqual(result['pairs_total'], 6)
        self.assertIn('CONNECT · HTTP 502', html)
        self.assertIn('SOCKS5 · REP 0x05', html)
        self.assertIn('SOCKS5 · REP 0x03', html)
        self.assertIn('Тайм-аут без статуса', html)
        self.assertIn('Нет записи об этой попытке', html)
        self.assertEqual([p['after_index'] for p in result['pairs']], [1, None, 2, None, 3, None])
        self.assertTrue(all(not p['comparable'] and p['total_delta_ms'] is None for p in result['pairs']))
        self.assertIsNone(result['first_divergence'])

    def test_single_connect_and_two_plain_http_responses_remain_distinct(self):
        class Fail(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(503)
                self.send_header('X-Private', single.SECRET)
                self.end_headers()

            def log_message(self, *args):
                pass

        def run(endpoint, scheme, count):
            return json.loads(self.command('test', endpoint, '--allow-private-endpoints',
                                           '--url', scheme + '://127.0.0.1:1/' + single.SECRET,
                                           '--data', str(self.folder), '--attempts', str(count),
                                           '--no-fail-fast', '--rate', '0', '--json', expected=1))

        with single.rejecting_proxy('http', 503) as (endpoint, events):
            first = run(endpoint, 'https', 1)
        self.assertEqual(events, [503])
        with ThreadingHTTPServer(('127.0.0.1', 0), Fail) as server:
            thread = threading.Thread(target=server.serve_forever, args=(.03,), daemon=True)
            thread.start()
            try:
                second = run(f'http://127.0.0.1:{server.server_port}', 'http', 2)
            finally:
                server.shutdown()
                thread.join(5)
        result, html = self.compare_cli(first, second)
        self.assertEqual(result['pairs_total'], 2)
        self.assertEqual([(p['attempt'], p['before_index']) for p in result['pairs']], [(1, 1), (2, None)])
        self.assertEqual(result['recorded_replies'], [
            dict(kind='connect', status=503, before=1, after=0),
            dict(kind='http', status=503, before=0, after=2)])
        self.assertIn('Ответ на запрос · HTTP 503', html)

    def test_positions_are_sorted_and_a_missing_retry_never_shifts_another_target(self):
        attempts = [dict(target=0, attempt=1, ok=False, proxy_status=502),
                    dict(target=1, attempt=1, ok=True, status=200),
                    dict(target=0, attempt=2, ok=False, proxy_status=407)]
        before = direct(attempts)
        after = direct([attempts[2], attempts[1]])
        after['items'][0]['targets'].reverse()
        result = ce.compare(before, after, include_evidence=True)
        self.assertEqual([p['after_index'] for p in result['pairs']], [None, 2, 1])
        self.assertEqual(result['pairs_changed'], 0)
        self.assertIn('missing_attempt_details', {m['where'] for m in result['mismatches']})
        self.assertEqual(result['pairs'][2]['proxy_status_after'], 407)
        trace = result['evidence_comparison']['stage_trace']['pairs'][2]
        self.assertEqual(trace['handshake_after']['proxy_status'], 407)

    def test_summary_is_global_when_selecting_a_late_round(self):
        data = direct([dict(ok=False, attempt=i, target=0, proxy_status=502) for i in range(1, 37)], (36,))
        result = ce.compare(data, data, attempt=35)
        self.assertEqual(result['recorded_replies'][0]['before'], 36)
        self.assertEqual(result['pairs'][0]['attempt'], 35)
        self.assertIn('round 35', ce.render_comparison_html(data, data, lang='en', attempt=35))

    def test_changed_profile_and_reordered_urls_never_leave_the_projection(self):
        before = row([sample(status=200, ok=True), sample(status=503, target=1)], profile_id='private-id-A',
                     urls=('https://private-url-A', 'https://private-url-B'))
        after = deepcopy(before)
        after['probe_targets'].reverse()
        for reason in ('target_changed', 'profile_changed'):
            if reason == 'profile_changed':
                after['profile_id'] = 'private-id-B'
            body = ce.compare(before, after)
            self.assertIn(reason, {m['where'] for m in body['mismatches']})
            self.assertTrue(all(p['total_delta_ms'] is None for p in body['pairs']))
            self.assertNotIn('private-', json.dumps(body) + ce.render_comparison_html(before, after))
