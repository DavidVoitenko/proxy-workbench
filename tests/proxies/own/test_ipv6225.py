"""Restart the real CLI with synthetic DNS, routes and loopback-only TLS tunnels."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import signal
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.sites import ipv6_pair
from proxy_workbench.base import local_network, maintenance
from proxy_workbench.proxies.own import check as personal_check, check_ipv6 as personal_check_ipv6
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.proxies.own import test_ipv6218 as site
from tests.sites import test_ipv6_pair197 as paired


class ResumeSite(unittest.TestCase):
    _serve = paired.FamilyPair._serve
    access = paired.FamilyPair.access

    def setUp(self):
        paired.FamilyPair.setUp(self)
        self.routes = self.enterContext(patch.object(local_network, 'route_addresses', return_value=('fixture',)))
        self.path = self.home / 'ipv6-site-morning.json'

    def args(self, mode='--resume', name='morning', targets=None):
        values = targets or [site.SITE, site.IP, paired.URL, paired.IP]
        return ['ipv6-pair', 'site', '--data', str(self.home), '--input', str(self.input), mode, name,
                '--target', values[0], '--ipv6', values[1], '--echo', values[2], '--echo-ipv6', values[3],
                '--confirm-owned', *values, '--trust-proxies']

    def cli(self, expected, *args, argv=None, **kwargs):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = __main__.main(argv or self.args(*args, **kwargs))
        output = out.getvalue() + err.getvalue()
        self.assertEqual(result, expected, output)
        self.private(output)
        return json.loads(output)

    def private(self, output):
        for marker in (str(self.home), 'hidden-', 'proxy.invalid', 'example.test', paired.IP, site.IP,
                       '127.0.0.1', 'fixture', 'private-body', '"_address"', '"_path"', '"_unverified"'):
            self.assertNotIn(marker, output)

    def test_ctrl_c_then_new_process_finishes_only_pending_sides(self):
        server = self._serve([(200, site.ECHO), (200, b'private-body'), (200, site.ECHO), (404, b'')])
        self.access(server, rows=2)
        single = personal_check._single

        async def interrupt(*args, **kwargs):
            if not args[3]['exit_lookup']:
                args[4].dispatched()
                signal.getsignal(signal.SIGINT)(signal.SIGINT, None)
                await asyncio.sleep(5)
            return await single(*args, **kwargs)

        previous = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, previous)
        with patch.object(personal_check, '_single', interrupt):
            paused = self.cli(130, '--checkpoint')
        self.assertEqual(paused['progress']['remaining'], 3)
        self.assertEqual(paused['rows'][0]['ipv6']['status'], 'interrupted')
        self.assertEqual(paused['matching_lines']['exit_ipv6'], [1])
        self.assertEqual(len(server.requests), 1)
        self.private(self.path.read_text())
        if os.name != 'nt':
            self.assertFalse(self.path.stat().st_mode & 0o077)
        script = """
import json, ssl, sys
from unittest.mock import patch
from proxy_workbench import __main__; from proxy_workbench.base import local_network; from proxy_workbench.proxies.own import check as personal_check
from tests.support.offline_guard import offline_network
with offline_network() as guard:
    personal_check.engine.TLS = ssl.create_default_context(cafile=sys.argv[1])
    with patch.object(local_network, 'route_addresses', return_value=('fixture',)), \\
         patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'):
        code = __main__.main(json.load(sys.stdin))
    assert not guard
    sys.exit(code)
"""
        result = subprocess.run([sys.executable, '-B', '-c', script, str(self.ca)],
                                input=json.dumps(self.args()), capture_output=True, text=True, timeout=25)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.private(result.stdout + result.stderr)
        resumed = json.loads(result.stdout)
        self.assertEqual(resumed['progress']['reused'], 1)
        self.assertEqual(resumed['progress']['remaining'], 0)
        self.assertEqual(resumed['limits']['requests'], 3)
        self.assertEqual(resumed['rows'][0]['echo'], paused['rows'][0]['echo'])
        self.assertEqual(resumed['matching_lines']['both_ipv6'], [1])
        self.assertEqual(resumed['matching_lines']['exit_ipv6'], [1, 2])
        self.lookup.reset_mock()
        again = self.cli(1)
        self.assertEqual(again['rows'], resumed['rows'])
        self.lookup.assert_not_called()
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health'] * 2)

    def test_deadline_at_maximum_size_keeps_each_completed_side(self):
        server = self._serve([(200, site.ECHO), (200, b'ok')] * 20)
        self.access(server, rows=21)
        self.assertEqual(self.cli(2, '--checkpoint')['error'], 'too_many_accesses')
        self.assertFalse(self.path.exists())
        self.access(server, rows=20)
        single = personal_check._single

        async def hold_second(*args, **kwargs):
            if not args[3]['exit_lookup']:
                await asyncio.sleep(20)
            return await single(*args, **kwargs)

        with patch.object(personal_check, '_single', hold_second), patch.object(ipv6_pair, 'DEADLINE', 1):
            first = self.cli(3, '--checkpoint')
        self.assertEqual(first['stop_reason'], 'deadline')
        self.assertEqual(first['progress']['remaining'], 39)
        self.assertEqual(first['rows'][0]['ipv6']['result'], 'missing')
        with patch.object(ipv6_pair, 'RATE', 100):
            final = self.cli(0)
        self.assertEqual(final['progress']['reused'], 1)
        self.assertEqual(final['progress']['remaining'], 0)
        self.assertEqual(final['matching_lines']['both_ipv6'], list(range(1, 21)))
        self.assertEqual(self.cli(0)['rows'], final['rows'])
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health'] * 20)

    def test_rebind_all_inputs_before_dns_and_preserve_partial(self):
        server = self._serve([(403, b''), (200, b'ok'), (200, site.ECHO), (200, b'ok')])
        self.access(server, rows=2)
        paused = self.cli(3, '--checkpoint')
        self.assertEqual(paused['rows'][0]['echo']['http_status'], 403)
        self.lookup.reset_mock()
        before = self.path.read_bytes()
        original = self.input.read_text()
        for changed in (original.replace('hidden-password', 'other', 1), original.replace('hidden-1', 'other'),
                        original.replace('proxy.invalid', 'other.invalid', 1),
                        '\n'.join(reversed(original.splitlines())), original.splitlines()[0]):
            self.input.write_text(changed)
            self.assertEqual(self.cli(2)['error'], 'checkpoint_changed')
        self.input.write_text(original)
        for idx, wrong in enumerate((site.SITE + '2', paired.IP, paired.URL + '2', site.IP)):
            values = [site.SITE, site.IP, paired.URL, paired.IP]
            values[idx] = wrong
            self.assertEqual(self.cli(2, targets=values)['error'], 'checkpoint_changed')
        self.cli(2, argv=self.args()[:-1])
        self.cli(2, argv=self.args()[:-2] + [site.IP, '--trust-proxies'])
        self.routes.return_value = ('other',)
        self.assertEqual(self.cli(2)['error'], 'checkpoint_changed')
        self.routes.return_value = ()
        self.assertEqual(self.cli(2)['error'], 'network_unverified')
        self.routes.return_value = ('fixture',)
        with patch.object(time, 'time', return_value=time.time() + 3601):
            self.assertEqual(self.cli(2)['error'], 'checkpoint_expired')
        deny = self.home / 'denylist.txt'
        deny.write_text(paired.IP)
        self.assertEqual(self.cli(2)['error'], 'target_denied')
        deny.write_text('')
        self.assertEqual(self.cli(2, '--checkpoint')['error'], 'checkpoint_exists')
        self.lookup.assert_not_called()
        self.assertEqual(before, self.path.read_bytes())
        self.lookup.return_value = '127.0.0.2'
        self.assertEqual(self.cli(3)['stop_reason'], 'network_changed')
        self.assertEqual(len(server.tunnels), 1)
        self.lookup.return_value = '127.0.0.1'
        resumed = self.cli(3)
        self.assertEqual(resumed['rows'][0]['echo'], paused['rows'][0]['echo'])
        self.assertEqual(resumed['matching_lines']['target_ipv6'], [1, 2])
        self.assertEqual(resumed['matching_lines']['both_ipv6'], [2])
        self.assertEqual(len(server.tunnels), 4)

    def test_retry_after_persists_across_commands(self):
        server = self._serve([(429, b''), (200, b'ok')])
        self.access(server)
        original = tls._EchoHandler.end_headers

        def retry(handler):
            handler.send_header('Retry-After', '120')
            original(handler)

        with patch.object(tls._EchoHandler, 'end_headers', retry):
            first = self.cli(3, '--checkpoint')
        self.assertEqual(first['stop_reason'], 'RATE_LIMITED')
        self.assertGreater(first['progress']['retry_at'], time.time())
        self.lookup.reset_mock()
        self.assertEqual(self.cli(3)['stop_reason'], 'retry_after')
        self.lookup.assert_not_called()
        with patch.object(time, 'time', return_value=time.time() + 125):
            self.assertEqual(self.cli(3)['progress']['remaining'], 0)
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health'])

    def test_socket_drift_excludes_mixed_row_and_retains_first_side(self):
        server = self._serve([(200, site.ECHO), (200, b'ok'), (200, b'ok')])
        self.access(server)
        original = personal_check_ipv6.PairNetwork.connected

        def changed(network, stream):
            original(network, stream)
            if len(server.requests) == 1:
                network.path = ('other', network.path[1])

        with patch.object(personal_check_ipv6.PairNetwork, 'connected', changed):
            paused = self.cli(3, '--checkpoint')
        self.assertEqual(paused['stop_reason'], 'network_changed')
        self.assertFalse(any(paused['matching_lines'].values()))
        self.assertEqual(paused['rows'][0]['ipv6']['result'], 'missing')
        resumed = self.cli(0)
        self.assertEqual(resumed['rows'][0]['echo'], paused['rows'][0]['echo'])
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health', '/health'])

    def test_private_storage_lock_missing_and_tampered_state(self):
        self.assertEqual(self.cli(2)['error'], 'checkpoint_missing')
        self.cli(2, '--checkpoint', '../escape')
        self.cli(2, argv=self.args() + ['--checkpoint', 'other'])
        with maintenance.exclusive_lock(self.path.with_suffix('.lock')):
            self.assertEqual(self.cli(2, '--checkpoint')['error'], 'checkpoint_busy')
        server = self._serve([(429, b'')])
        self.access(server)
        self.cli(3, '--checkpoint')
        self.lookup.reset_mock()
        saved = json.loads(self.path.read_text())
        saved['sealed'] = '00' + saved['sealed']
        self.path.write_text(json.dumps(saved))
        self.assertEqual(self.cli(2)['error'], 'checkpoint_changed')
        self.lookup.assert_not_called()
