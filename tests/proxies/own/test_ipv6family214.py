"""One system DNS snapshot, interactive choice and real TLS over local CONNECT."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import socket
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.own import desk as personal, check_ipv6 as personal_check_ipv6
from proxy_workbench.base import secrets
from tests.sites import test_ipv6_pair197 as paired


URL, FIRST, V4 = paired.URL, paired.IP, paired.V4
OTHER = '2606:4700:ffff::1235'


def record(ip, scope=0):
    v6 = ':' in ip
    return (socket.AF_INET6 if v6 else socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, '',
            (ip, 8443, 0, scope) if v6 else (ip, 8443))


class Terminal(io.StringIO):
    def isatty(self):
        return True


class Domain(unittest.TestCase):
    setUp = paired.FamilyPair.setUp
    _serve = paired.FamilyPair._serve
    access = paired.FamilyPair.access

    def cli(self, expected, *, answers=None, reply='1\n', url=URL, confirm=None, echo=False, trust=True, tty=True):
        args = ['ipv6-pair', 'domain', '--input', str(self.input), '--data', str(self.home),
                '--target', url, '--confirm-owned', url if confirm is None else confirm]
        if trust:
            args.append('--trust-proxies')
        if echo:
            args.append('--target-echo')
        if answers is None:
            answers = [record(FIRST)]
        out, err = io.StringIO(), Terminal()
        source = (Terminal if tty else io.StringIO)(reply)
        # A second lookup would return loopback. Nothing should consume it.
        with (redirect_stderr(err), redirect_stdout(out), patch.object(sys, 'stdin', source),
              patch.object(socket, 'getaddrinfo', side_effect=[answers, [record('::1')]]) as dns):
            code = __main__.main(args)
        self.assertEqual(code, expected, out.getvalue() + err.getvalue())
        self.dns, self.preview = dns, err.getvalue()
        self.assertLessEqual(dns.call_count, 1)
        self.assertEqual(set(secrets._SESSIONS), self.sessions)
        self.assertFalse((self.home / personal.PRIVATE_DB).exists())
        for marker in ('hidden-', 'proxy.invalid', str(self.home), 'private-body'):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        for marker in ('echo.example.test', V4, FIRST, OTHER):
            self.assertNotIn(marker, out.getvalue())
        if code == 2:
            self.assertFalse(out.getvalue())
            return json.loads(err.getvalue().splitlines()[-1].split('cancel: ')[-1])['error']
        return json.loads(out.getvalue())

    def test_select_second_aaaa_once_for_all_accesses_and_separate_exits(self):
        server = self._serve([(200, V4.encode()), (200, personal_check_ipv6.PEER_FAMILY[6])])
        self.access(server, rows=2)
        report = self.cli(1, answers=[record(V4), record(FIRST), record(FIRST.upper()), record(OTHER)],
                          echo=True, reply='2\n')
        self.dns.assert_called_once_with('echo.example.test.', 8443, socket.AF_UNSPEC,
                                         socket.SOCK_STREAM, socket.IPPROTO_TCP)
        self.assertEqual(self.preview.count(FIRST), 1)
        self.assertIn(OTHER, self.preview)
        self.assertNotIn(V4, self.preview)
        self.assertEqual([path for path, _ in server.tunnels], [f'[{OTHER}]:8443'] * 2)
        self.assertEqual(self.sni, ['echo.example.test'] * 2)
        for path, headers in server.requests:
            self.assertEqual((path, headers['Host']), ('/ip', 'echo.example.test:8443'))
            self.assertNotIn('Proxy-Authorization', headers)
            self.assertNotIn('Authorization', headers)
        self.assertEqual(report['limits']['requests'], 2)
        self.assertEqual(report['counts'], dict(passed=2))
        self.assertEqual(report['matching_lines'], dict(target_ipv6=[1, 2], exit_ipv4=[1], exit_ipv6=[2]))
        self.assertEqual([(r['ipv6']['target_family'], r['ipv6']['exit_family']) for r in report['rows']],
                         [(6, 4), (6, 6)])

    def test_windows_terminal_accepts_exact_crlf_selection_only(self):
        server = self._serve([(200, b'private-body')])
        self.access(server)
        for reply in ('1', '1\r', '1 \r\n', '1\r\r\n', '01\r\n'):
            self.assertEqual(self.cli(2, reply=reply), 'selection_cancelled')
        self.lookup.assert_not_called()
        self.assertEqual(self.cli(0, reply='1\r\n')['matching_lines']['target_ipv6'], [1])
        self.assertEqual([path for path, _ in server.tunnels], [f'[{FIRST}]:8443'])

    def test_aaaa_only_no_implicit_echo_or_retry(self):
        server = self._serve([(200, V4.encode()), (200, b'private-body'), (302, b'')])
        self.access(server)
        for code, echo, target in ((0, False, 6), (3, True, 6), (1, False, None)):
            row, = self.cli(code, echo=echo)['rows']
            self.assertEqual(row['ipv6']['target_family'], target)
            self.assertIsNone(row['ipv6']['exit_family'])
        self.assertEqual(len(server.tunnels), 3)
        self.assertEqual(len(server.requests), 3)

    def test_tls_wrong_name_and_stop_on_service_pause(self):
        server = self._serve([(429, b'')])
        self.access(server)
        row, = self.cli(3, url=URL.replace('echo.', 'wrong.'))['rows']
        self.assertIsNone(row['ipv6']['target_family'])
        self.assertEqual(self.sni, ['wrong.example.test'])
        self.assertFalse(server.requests)
        self.access(server, rows=2)
        report = self.cli(3)
        self.assertEqual(report['stop_reason'], 'RATE_LIMITED')
        self.assertIsNone(report['rows'][1]['ipv6']['target_family'])
        self.assertEqual(report['rows'][1]['ipv6']['result'], 'missing')
        self.assertEqual(len(server.requests), 1)

    def test_any_bad_record_aborts_before_preview_even_after_valid_choice(self):
        for bad in (record('10.0.0.1'), record('::1'), record('::ffff:' + V4), record('2002:abcd::1'),
                    record('fd00::1'), record('2001:db8::1'), record(OTHER, 2), record(OTHER + '%3'),
                    (socket.AF_INET, 1, 6, '', (OTHER, 8443)), (), record('127.0.0.1')):
            with self.subTest(bad=bad):
                self.assertEqual(self.cli(2, answers=[record(FIRST), bad]), 'unsafe_dns_answer')
                self.assertNotIn(FIRST, self.preview)
        self.assertEqual(self.cli(2, answers=[record(V4)]), 'no_aaaa')
        self.assertEqual(self.cli(2, answers=[]), 'target_dns_error')
        self.assertEqual(self.cli(2, answers=socket.gaierror('hidden-dns')), 'target_dns_error')
        self.lookup.assert_not_called()

    def test_denylist_includes_unselected_and_ipv4_records_and_review_changes(self):
        deny = self.home / 'denylist.txt'
        for value in (V4, '2606:4700:ffff::/64', f'https://[{OTHER}]:8443', f'https://{V4}:8443'):
            deny.write_text(value)
            self.assertEqual(self.cli(2, answers=[record(FIRST), record(OTHER), record(V4)]), 'unsafe_dns_answer')
        deny.write_text('https://echo.example.test:8443')
        self.assertEqual(self.cli(2), 'target_denied')
        self.dns.assert_not_called()
        deny.write_text('bad rule')
        self.assertEqual(self.cli(2), 'invalid_denylist')
        self.dns.assert_not_called()
        deny.write_text('')

        def change(*_):
            deny.write_text(FIRST)
            return '1\n'

        with patch.object(Terminal, 'readline', change):
            self.assertEqual(self.cli(2), 'denylist_changed')
        self.lookup.assert_not_called()

    def test_no_lookup_without_valid_url_consent_and_terminal_and_no_implicit_choice(self):
        for kwargs in (dict(confirm='different'), dict(trust=False), dict(tty=False),
                       dict(url=URL.replace('https:', 'http:')), dict(url='https://localhost/'),
                       dict(url='https://proxy.invalid/'), dict(url=f'https://[{FIRST}]/'),
                       dict(url=URL + '?secret'), dict(url=URL + '/../other')):
            with self.subTest(kwargs=kwargs):
                self.cli(2, **kwargs)
                self.dns.assert_not_called()
        for reply in ('', '\n', '0\n', '2\n', '1 2\n', FIRST + '\n'):
            self.assertEqual(self.cli(2, reply=reply), 'selection_cancelled')
        with patch.object(personal, 'PREVIEW_SECONDS', 0):
            self.assertEqual(self.cli(2), 'selection_expired')
        self.lookup.assert_not_called()
