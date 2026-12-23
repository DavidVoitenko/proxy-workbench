"""One owner's paired HTTPS responses over real loopback TLS tunnels."""
import json
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_network
from proxy_workbench.proxies.own import desk as personal
from tests.sites import test_ipv6_pair197 as cli
from tests.proxies.own import test_pairdesk198 as desktop


ECHO = ('--target-echo',)
V4 = cli.V4.encode()
V6 = cli.IP.encode()


class EchoCLI(unittest.TestCase):
    setUp = cli.FamilyPair.setUp
    _serve = cli.FamilyPair._serve
    access = cli.FamilyPair.access
    cli = cli.FamilyPair.cli

    def test_same_exit_both_exits_and_crossed_exits(self):
        server = self._serve([(200, V4), (200, V6),
                              (200, b'{"origin":"' + V6 + b'"}'), (200, b'::ffff:' + V4),
                              (200, V4), (200, V4)])
        self.access(server)
        report = self.cli(0, extra=ECHO)
        row, = report['rows']
        self.assertEqual(row['comparison'], dict(
            matrix=dict(target_ipv4=dict(exit_ipv4=True, exit_ipv6=False),
                        target_ipv6=dict(exit_ipv4=False, exit_ipv6=True)),
            mismatches=[], targets='both', exits='both', network='same', fresh=True))
        self.assertEqual(report['limits']['requests'], 2)
        self.access(server, rows=2)
        report = self.cli(1, extra=ECHO)
        crossed, same = report['rows']
        self.assertEqual(report['matching_lines'], dict(
            target_ipv4=dict(exit_ipv4=[2], exit_ipv6=[1]),
            target_ipv6=dict(exit_ipv4=[1, 2], exit_ipv6=[])))
        self.assertEqual(crossed['comparison']['mismatches'], [4, 6])
        self.assertEqual(crossed['comparison']['exits'], 'both')
        self.assertTrue(crossed['comparison']['matrix']['target_ipv4']['exit_ipv6'])
        self.assertTrue(crossed['comparison']['matrix']['target_ipv6']['exit_ipv4'])
        self.assertEqual(same['comparison']['exits'], 'ipv4_only')
        self.assertEqual(same['comparison']['mismatches'], [6])
        self.assertEqual(len(server.tunnels), 6)
        self.assertEqual(self.lookup.await_count, 3)

    def test_one_side_and_ambiguous_evidence(self):
        server = self._serve([(200, V4), (302, b''), (404, V4), (200, V6),
                              (200, b'{"ip":"5.9.1.10","origin":"5.9.1.10"}'), (200, V6),
                              (200, b'127.0.0.1'), (200, V6 + b' ' * 4096)])
        self.access(server, 2)
        for row, only in zip(self.cli(1, extra=ECHO)['rows'], ('ipv4_only', 'ipv6_only'), strict=True):
            self.assertEqual(row['comparison']['targets'], only)
            self.assertEqual(row['comparison']['exits'], only)
            self.assertFalse(row['comparison']['mismatches'])
        for row in self.cli(3, extra=ECHO)['rows']:
            self.assertEqual(row['verdict'], 'both_passed')
            self.assertEqual(row['comparison']['targets'], 'both')
            self.assertEqual(row['comparison']['exits'], 'unknown')
            self.assertEqual(row['comparison']['matrix']['target_ipv4'], dict(exit_ipv4=None, exit_ipv6=None))
            self.assertFalse(row['comparison']['mismatches'])

    def test_explicit_mode_and_network_change(self):
        self.cli(2, url='https://echo.example.test/.well-known/proxy-workbench/v1/check.txt', extra=ECHO)
        self.lookup.assert_not_called()
        server = self._serve([(200, V4), (200, V6)] * 2)
        self.access(server)
        row, = self.cli(0)['rows']
        self.assertIsNone(row['ipv4']['exit_family'])
        self.assertNotIn('comparison', row)
        self.access(server, 2)
        with patch.object(local_network, 'route_addresses',
                          side_effect=[('local-a',), ('local-a',), ('local-b',), ('local-b',), ('local-b',)]):
            report = self.cli(3, extra=ECHO)
        self.assertEqual(report['stop_reason'], 'network_changed')
        first, second = report['rows']
        self.assertEqual(first['comparison']['network'], 'changed')
        self.assertEqual(first['comparison']['targets'], 'unknown')
        self.assertEqual(second['verdict'], 'no_checks')
        self.assertEqual(len(server.tunnels), 4)


class EchoHistory(unittest.TestCase):
    setUp = desktop.DesktopPair.setUp
    _serve = desktop.DesktopPair._serve
    access = desktop.DesktopPair.access
    history = desktop.DesktopPair.history
    approved = desktop.DesktopPair.approved
    preview = desktop.DesktopPair.preview
    run_pair = desktop.DesktopPair.run_pair

    def test_preview_binding_current_network_age_revision_and_no_reuse(self):
        server = self._serve([(200, V6), (200, V6), (200, V4), (429, b'')])
        self.access(server.server_port)
        with self.assertRaisesRegex(personal.PersonalError, 'family_stale'):
            self.desk.handle('family-check', dict(self.approved(), target_echo=True))
        with self.assertRaises(personal.PersonalError):
            self.preview(target_echo=1)
        self.assertFalse(server.tunnels)
        self.spec['target_echo'] = True
        report = self.run_pair()
        self.assertEqual(report['matching_positions']['target_ipv6']['exit_ipv6'], [1])
        self.assertEqual(report['rows'][0]['comparison']['exits'], 'ipv6_only')
        self.assertEqual(report['rows'][0]['comparison']['mismatches'], [4])
        for token in ('proxy.invalid', cli.IP, cli.V4, 'hidden', '127.0.0.1', 'echo.example.test', 'route'):
            self.assertNotIn(token, json.dumps(report))
        with patch.object(local_network, 'route_addresses', return_value=('other',)):
            comparison = self.history()[0]['rows'][0]['comparison']
            self.assertEqual(comparison['network'], 'unverified')
            self.assertEqual(comparison['exits'], 'unknown')
        with patch.object(time, 'time', return_value=time.time() + 3601):
            comparison = self.history()[0]['rows'][0]['comparison']
            self.assertFalse(comparison['fresh'])
            self.assertEqual(comparison['targets'], 'unknown')
        latest = self.run_pair()['rows'][0]
        self.assertEqual(latest['comparison']['targets'], 'unknown')
        self.assertEqual(latest['comparison']['exits'], 'unknown')
        self.assertIsNone(latest['ipv6']['exit_family'])
        self.assertEqual(latest['ipv4']['exit_family'], 4)
        self.desk.handle('rotate', dict(ids=self.selection['ids'], password='new-test-secret'))
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.history()
        self.assertEqual(self.history(expected_accesses=[['session', 2]]), [])
