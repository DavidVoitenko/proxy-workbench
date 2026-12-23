"""Select completed lines from a sealed site + echo run, without replaying it."""
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.sites import ipv6_pair
from proxy_workbench.base import maintenance
from proxy_workbench.proxies.own import check_ipv6 as personal_check_ipv6
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.proxies.own import test_ipv6225 as resume, test_ipv6218 as site
from tests.sites import test_ipv6_pair197 as pair


PASS = [(200, site.ECHO), (200, b'private-body')]


class SiteExport(unittest.TestCase):
    _serve = resume.ResumeSite._serve
    access = resume.ResumeSite.access
    args = resume.ResumeSite.args
    cli = resume.ResumeSite.cli
    private = resume.ResumeSite.private

    def setUp(self):
        resume.ResumeSite.setUp(self)
        self.output = self.home.resolve() / 'selected.txt'
        self.input = self.input.resolve()
        self.home = self.home.resolve() / 'data'
        self.home.mkdir(mode=0o700)
        self.path = self.home / 'ipv6-site-morning.json'
        self.enterContext(patch.object(ipv6_pair, 'RATE', 100))

    def export(self, code, *extra, name='morning'):
        argv = self.args('--checkpoint', name)
        argv[1] = 'export'
        argv = argv[:argv.index('--confirm-owned')] + list(extra)
        self.lookup.reset_mock()
        with (patch.object(ipv6_pair, '_execute', side_effect=AssertionError('measurement')),
              patch('socket.getaddrinfo', side_effect=AssertionError('DNS')),
              patch('socket.socket.connect', side_effect=AssertionError('connection'))):
            result = self.cli(code, argv=argv)
        self.lookup.assert_not_called()
        return result

    def write(self, code, *tokens, confirmed=True):
        return self.export(code, '--select', *tokens, '--output', str(self.output),
                           *(['--confirm-credentials'] if confirmed else []))

    def test_export_intersection_in_selected_order_and_preserve_secrets(self):
        server = self._serve(PASS + [(200, personal_check_ipv6.PEER_FAMILY[4]), (200, site.ECHO),
                                    (200, site.ECHO), (404, b''), (200, b'bad'), (200, site.ECHO)] + PASS)
        self.access(server, rows=5)
        original = self.input.read_text().replace('hidden-password', 'hidden-%40pw%3A', 1)
        self.input.write_text(original)
        self.assertEqual(self.cli(3, '--checkpoint')['matching_lines']['both_ipv6'], [1, 5])
        sealed = self.path.read_bytes()
        report = self.export(0)
        self.assertEqual([row['line'] for row in report['rows']], [1, 5])
        self.assertEqual(report['excluded'], [dict(line=2, reasons=['exit_ipv4']),
                                              dict(line=3, reasons=['site_failed']),
                                              dict(line=4, reasons=['exit_unknown'])])
        tokens = [row['token'] for row in reversed(report['rows'])]
        self.assertEqual(self.write(2, *tokens, confirmed=False)['error'], 'confirmation_required')
        self.assertEqual(self.write(2, *tokens, tokens[0])['error'], 'invalid_selection')
        self.assertFalse(self.output.exists())
        self.assertEqual(self.write(0, *tokens)['exported'], 2)
        self.assertEqual(self.output.read_text().splitlines(), original.splitlines()[::-4])
        if os.name == 'posix':
            self.assertFalse(self.output.stat().st_mode & 0o077)
        self.assertEqual(self.write(2, *tokens)['error'], 'output_exists')
        self.assertEqual(self.path.read_bytes(), sealed)
        self.assertEqual(len(server.requests), 10)

    def test_partial_checkpoint_leaves_missing_sides_pending_and_invalidates_after_resume(self):
        server = self._serve(PASS + [(403, b''), (200, b'ok')] + PASS)
        self.access(server, rows=3)
        self.input.write_text(self.input.read_text().replace('hidden-0:hidden-password@', ''))
        self.assertEqual(self.cli(3, '--checkpoint')['progress']['remaining'], 3)
        report = self.export(0)
        self.assertEqual(report['excluded'], [dict(line=2, reasons=['echo_failed', 'site_incomplete']),
                                              dict(line=3, reasons=['echo_incomplete', 'site_incomplete'])])
        row, = report['rows']
        self.assertFalse(row['auth'])
        self.assertEqual(len(server.requests), 3)
        self.assertEqual(self.cli(3)['progress']['remaining'], 0)
        self.assertEqual(self.write(2, row['token'])['error'], 'selection_changed')
        new = self.export(0)['rows']
        self.assertEqual([r['line'] for r in new], [1, 3])
        self.write(0, new[0]['token'], confirmed=False)
        self.assertEqual(self.output.read_text(), self.input.read_text().splitlines()[0] + '\n')
        self.assertEqual(len(server.requests), 6)

    def test_changed_inputs_route_clock_and_cross_run_tokens(self):
        server = self._serve(PASS * 2)
        self.access(server)
        started = self.cli(0, '--checkpoint')['progress']['started']
        token = self.export(0)['rows'][0]['token']
        self.cli(0, '--checkpoint', 'other')
        other = self.export(0, name='other')['rows'][0]['token']
        self.assertEqual(self.write(2, token, other)['error'], 'selection_changed')
        original = self.input.read_text()
        self.input.write_text(original.replace('hidden-password', 'hidden-other'))
        self.assertEqual(self.write(2, token)['error'], 'checkpoint_changed')
        self.input.write_text(original)
        for flag, value in (('--target', site.SITE + '2'), ('--echo', pair.URL + '2'),
                            ('--ipv6', pair.IP), ('--echo-ipv6', site.IP)):
            self.assertEqual(self.export(2, flag, value)['error'], 'checkpoint_changed')
        for stamp in (started - 1, started + 3601):
            with patch.object(time, 'time', return_value=stamp):
                self.assertEqual(self.write(2, token)['error'], 'checkpoint_expired')
        self.routes.return_value = ('new',)
        self.assertEqual(self.write(2, token)['error'], 'checkpoint_changed')
        self.routes.return_value = ()
        self.assertEqual(self.write(2, token)['error'], 'network_unverified')
        self.assertFalse(self.output.exists())

    def test_unverified_tunnel_and_policy_exclusions(self):
        server = self._serve(PASS * 2)
        self.access(server)
        with patch.object(personal_check_ipv6.PairNetwork, 'proof', return_value=None):
            self.cli(3, '--checkpoint')
        self.assertEqual(self.export(3)['excluded'], [dict(line=1, reasons=['network_unverified'])])
        self.cli(0, '--checkpoint', 'other')
        deny = self.home / 'denylist.txt'
        deny.write_text(f'http://proxy.invalid:{server.server_port}')
        self.assertEqual(self.export(3, name='other')['excluded'], [dict(line=1, reasons=['local_denied'])])
        deny.write_text(site.IP)
        self.assertEqual(self.export(2)['error'], 'target_denied')

    def test_recheck_after_private_write_before_publication(self):
        self.access(self._serve(PASS))
        self.cli(0, '--checkpoint')
        token = self.export(0)['rows'][0]['token']
        original = workspace_transfer._write_exclusive
        before = set(self.output.parent.iterdir())

        def change(*args):
            original(*args)
            self.input.write_text(self.input.read_text().replace('hidden-0', 'hidden-9'))

        with patch.object(workspace_transfer, '_write_exclusive', change):
            self.assertEqual(self.write(2, token)['error'], 'checkpoint_changed')
        self.assertEqual(set(self.output.parent.iterdir()), before)

    def test_reject_invalid_modes_busy_or_missing_state_and_unsafe_output(self):
        self.assertEqual(self.export(2)['error'], 'checkpoint_missing')
        self.assertFalse(self.path.exists())
        for args in (('--window', 'last_24h'), ('--passphrase-stdin',), ('--echo', '')):
            self.assertEqual(self.export(2, *args)['error'], 'invalid_arguments')
        with maintenance.exclusive_lock(self.path.with_suffix('.lock')):
            self.assertEqual(self.export(2)['error'], 'checkpoint_busy')
        self.output = self.home / 'denylist.txt'
        self.assertEqual(self.write(2, 'a' * 32)['error'], 'invalid_output')
        self.assertFalse(self.output.exists())
