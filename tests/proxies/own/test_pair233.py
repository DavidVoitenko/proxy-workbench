"""Select individual private IPv6 measurements from authenticated CLI progress."""
import asyncio
import time
import unittest
from unittest.mock import patch

from proxy_workbench.sites import ipv6_pair
from proxy_workbench.proxies.own import check as personal_check, check_ipv6 as personal_check_ipv6
from proxy_workbench.vpn.ssh import port_saved as ssh_port_saved
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.proxies.own import test_family226 as saved, test_ipv6218 as site


class Recheck(unittest.TestCase):
    setUp = saved.SiteExport.setUp
    args = saved.SiteExport.args
    cli = saved.SiteExport.cli
    private = saved.SiteExport.private
    access = saved.SiteExport.access
    _serve = saved.SiteExport._serve
    export = saved.SiteExport.export
    write = saved.SiteExport.write

    def preview(self, code=0):
        self.lookup.reset_mock()
        sealed = self.path.read_bytes()
        with (patch.object(ipv6_pair, '_execute', side_effect=AssertionError('measurement')),
              patch.object(ssh_port_saved, 'write_private', side_effect=AssertionError('write')),
              patch('socket.getaddrinfo', side_effect=AssertionError('DNS')),
              patch('socket.socket.connect', side_effect=AssertionError('connection'))):
            report = self.cli(code, argv=self.args() + ['--preview-recheck'])
        self.lookup.assert_not_called()
        self.assertEqual(self.path.read_bytes(), sealed)
        return report['rows']

    def repeat(self, code, *tokens):
        return self.cli(code, argv=self.args() + ['--recheck', *tokens])

    def test_select_sides_and_export_retained_site_after_new_echo(self):
        server = self._serve(saved.PASS + [(200, site.ECHO), (404, b''),
                                           (200, b'bad'), (200, b'private-body'),
                                           (200, personal_check_ipv6.PEER_FAMILY[4]), (200, b'ok'),
                                           (200, site.ECHO), (200, b'ok')])
        self.access(server, rows=4)
        start = self.cli(3, '--checkpoint')
        self.assertEqual(self.cli(3)['rows'], start['rows'])
        page, echo = self.preview()
        self.assertEqual((page['line'], page['side']), (2, 'site'))
        self.assertEqual((echo['line'], echo['side'], echo['status']), (3, 'echo', 'exit_unknown'))
        old_export = self.export(0)['rows'][0]['token']
        self.assertEqual(self.repeat(2, old_export)['error'], 'selection_changed')
        self.lookup.assert_not_called()
        after = self.repeat(1, echo['token'])
        self.assertEqual(self.lookup.await_count, 1)
        self.assertEqual(after['limits']['requests'], 1)
        self.assertEqual(after['progress']['reused'], 7)
        self.assertEqual(after['progress']['started'], start['progress']['started'])
        self.assertEqual(after['rows'][2]['ipv6'], start['rows'][2]['ipv6'])
        self.assertEqual(after['matching_lines']['both_ipv6'], [1, 3])
        self.assertEqual(self.write(2, old_export)['error'], 'selection_changed')
        self.assertEqual([r['line'] for r in self.export(0)['rows']], [1, 3])
        self.assertEqual(self.repeat(2, page['token'])['error'], 'selection_changed')
        current, = self.preview()
        final = self.repeat(1, current['token'])
        self.assertEqual(final['rows'][1]['echo'], start['rows'][1]['echo'])
        self.assertEqual(final['matching_lines']['both_ipv6'], [1, 2, 3])
        self.assertEqual(final['matching_lines']['exit_ipv4'], [4])
        self.assertEqual(self.cli(1)['rows'], final['rows'])
        self.assertEqual(self.preview(3), [])
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health'] * 5)
        self.private(self.path.read_text())
        self.assertNotIn('_echo_after_site', str(final))

    def test_no_implicit_resume_and_no_new_starts_after_pause(self):
        server = self._serve([(404, b''), (404, b''), (429, b''), (429, b'')])
        self.access(server, rows=3)
        first = self.cli(3, '--checkpoint')
        echo, page, later = self.preview()
        self.assertEqual(first['progress']['remaining'], 3)
        if first['progress']['retry_at']:
            self.assertEqual(self.repeat(3, later['token'])['stop_reason'], 'retry_after')
            self.lookup.assert_not_called()
        original = tls._EchoHandler.end_headers

        def retry(handler):
            handler.send_header('Retry-After', '120')
            original(handler)

        with patch.object(tls._EchoHandler, 'end_headers', retry), patch.object(
                time, 'time', return_value=(first['progress']['retry_at'] or time.time()) + 1):
            stopped = self.repeat(3, later['token'], page['token'], echo['token'])
            self.assertEqual(stopped['stop_reason'], 'RATE_LIMITED')
            self.assertEqual(stopped['progress']['remaining'], 3)
            self.assertEqual(stopped['progress']['reused'], 0)
            self.assertEqual(stopped['rows'][0]['ipv6'], first['rows'][0]['ipv6'])
            self.assertEqual(stopped['rows'][1:], first['rows'][1:])
            token = self.preview()[0]['token']
            self.assertEqual(self.repeat(3, token)['stop_reason'], 'retry_after')
            self.lookup.assert_not_called()
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health', '/ip', '/ip'])

    def test_interrupted_recheck_requires_explicit_duplicate_consent(self):
        server = self._serve([(200, site.ECHO), (404, b''), (200, b'ok'), (200, b'ok')])
        self.access(server)
        self.cli(1, '--checkpoint')
        page, = self.preview()
        single = personal_check._single

        async def delay(*args, **kwargs):
            await single(*args, **kwargs)
            await asyncio.Event().wait()

        with patch.object(personal_check, '_single', delay), patch.object(ipv6_pair, 'DEADLINE', 1):
            report = self.repeat(3, page['token'])
        self.assertEqual(report['stop_reason'], 'deadline')
        self.assertEqual(report['progress']['unconfirmed'], 1)
        self.assertEqual(self.cli(3)['limits']['requests'], 0)
        pending, = self.preview()
        self.assertEqual(pending['status'], 'unconfirmed')
        self.assertEqual(self.repeat(2, page['token'])['error'], 'selection_changed')
        self.assertEqual(self.repeat(2, pending['token'])['error'], 'confirmation_required')
        self.lookup.assert_not_called()
        deny = self.home / 'denylist.txt'
        deny.write_text('127.0.0.1')
        denied = self.repeat(3, pending['token'], '--confirm-unconfirmed')
        self.assertEqual(denied['stop_reason'], 'local_denied')
        self.assertEqual(denied['progress']['unconfirmed'], 1)
        deny.write_text('')
        result = self.repeat(0, pending['token'], '--confirm-unconfirmed')
        self.assertEqual(result['matching_lines']['both_ipv6'], [1])
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health', '/health', '/health'])

    def test_parallel_recheck_keeps_each_lines_own_success(self):
        first = self._serve([(404, b''), (200, b'ok'), (200, site.ECHO)])
        second = self._serve([(200, site.ECHO), (404, b''), (200, b'ok')])
        self.input.write_text(''.join(f'http://hidden-{i}:hidden-password@proxy.invalid:{s.server_port}\n'
                                      for i, s in enumerate((first, second))))
        start = self.cli(3, argv=self.args('--checkpoint') + ['--workers', '2'])
        echo, page = self.preview()
        report = self.repeat(0, page['token'], echo['token'])
        self.assertEqual(report['limits']['workers'], 2)
        self.assertEqual(report['limits']['requests'], 2)
        self.assertEqual(report['rows'][0]['ipv6'], start['rows'][0]['ipv6'])
        self.assertEqual(report['rows'][1]['echo'], start['rows'][1]['echo'])
        self.assertEqual([p for p, _ in first.requests], ['/ip', '/health', '/ip'])
        self.assertEqual([p for p, _ in second.requests], ['/ip', '/health', '/health'])
        self.assertEqual([r['line'] for r in self.export(0)['rows']], [1, 2])

    def test_validate_whole_selection_before_lookup(self):
        server = self._serve([(404, b''), (404, b'')])
        self.access(server)
        self.cli(3, argv=self.args('--checkpoint') + ['--workers', '2'])
        token = self.preview()[0]['token']
        before = self.path.read_bytes()
        for extra in (['--preview-recheck', '--recheck', token], ['--confirm-unconfirmed'],
                      ['--recheck', token, token], ['--recheck', token, 'bad-token'],
                      ['--recheck', token, '--workers', '1']):
            self.cli(2, argv=self.args() + extra)
        self.cli(2, argv=self.args()[:-1] + ['--recheck', token])
        self.cli(2, argv=self.args('--checkpoint', 'other') + ['--recheck', token])
        with patch.object(time, 'time', return_value=time.time() + 3601):
            self.assertEqual(self.repeat(2, token)['error'], 'checkpoint_expired')
        self.routes.return_value = ('changed',)
        self.assertEqual(self.repeat(2, token)['error'], 'checkpoint_changed')
        self.routes.return_value = ('fixture',)
        original = self.input.read_text()
        self.input.write_text(original.replace('hidden-password', 'other'))
        self.assertEqual(self.repeat(2, token)['error'], 'checkpoint_changed')
        self.input.write_text(original)
        deny = self.home / 'denylist.txt'
        deny.write_text(site.IP)
        self.assertEqual(self.repeat(2, token)['error'], 'target_denied')
        deny.write_text(f'http://proxy.invalid:{server.server_port}')
        self.assertEqual(self.repeat(2, token)['error'], 'selection_changed')
        self.lookup.assert_not_called()
        deny.write_text('')
        self.lookup.return_value = '127.0.0.2'
        self.assertEqual(self.repeat(3, token)['stop_reason'], 'network_changed')
        self.assertEqual(len(server.tunnels), 2)
        self.assertEqual(before, self.path.read_bytes())

    def test_restore_only_missing_socket_evidence(self):
        server = self._serve(saved.PASS + [(200, site.ECHO)])
        self.access(server)
        connected = personal_check_ipv6.PairNetwork.connected

        def partial(network, stream):
            if server.requests:
                connected(network, stream)

        with patch.object(personal_check_ipv6.PairNetwork, 'connected', partial):
            first = self.cli(3, '--checkpoint')
        echo, = self.preview()
        self.assertEqual((echo['side'], echo['status']), ('echo', 'network_unverified'))
        restored = self.repeat(0, echo['token'])
        self.assertEqual(restored['rows'][0]['ipv6'], first['rows'][0]['ipv6'])
        self.assertEqual([p for p, _ in server.requests], ['/ip', '/health', '/ip'])
