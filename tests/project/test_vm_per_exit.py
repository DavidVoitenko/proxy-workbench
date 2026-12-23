"""Synthetic per-exit TUN accounting tests and POSIX stream meter checks only."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import (
    NONCE, PREFIX, RECORDS as LEGACY_RECORDS, SCRIPT, SHELL_FIXTURE_TIMEOUT, capture, console,
)
from tests.project.test_vm_firewall import CRASH, EXPECTED as FIREWALL_EXPECTED


def _insert_after(records, anchor, extra):
    index = records.index(anchor) + 1
    return records[:index] + tuple(extra) + records[index:]


def _exit_lines(exit_id, proxy_rx, proxy_tx, http_rx, http_tx, http_body_tx, client_rx):
    return (
        f'exit_{exit_id}_proxy_rx {proxy_rx}'.encode('ascii'),
        f'exit_{exit_id}_proxy_tx {proxy_tx}'.encode('ascii'),
        f'exit_{exit_id}_http_rx {http_rx}'.encode('ascii'),
        f'exit_{exit_id}_http_tx {http_tx}'.encode('ascii'),
        f'exit_{exit_id}_http_body_tx {http_body_tx}'.encode('ascii'),
        f'exit_{exit_id}_client_rx {client_rx}'.encode('ascii'),
    )


def build_per_exit_records():
    records = LEGACY_RECORDS
    records = _insert_after(records, b'provider_before 1', _exit_lines('a', 127, 39, 55, 58, 1, 58))
    records = _insert_after(records, b'tx_b 950', _exit_lines('b1', 127, 39, 55, 58, 1, 58))
    records = _insert_after(records, b'tx_c 3200', _exit_lines('b2', 127, 39, 55, 58, 1, 58))
    records = _insert_after(records, b'tx_socks_bad_end 3400', _exit_lines('socks_bad', 45, 4, 0, 0, 0, 0))
    records = _insert_after(records, b'tx_socks_good_end 3889', _exit_lines('socks_good', 55, 14, 55, 58, 1, 58))
    return records


PER_EXIT_RECORDS = build_per_exit_records()


class PerExitConsoleTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def assert_private(self, output):
        for marker in ('PRIVATE', NONCE, '43702', '107', '6.12.31', 'PWBTEST', 'aarch64',
                       '127.0.0.1', '192.0.2.1', '2001:db8', '19881', '19882', '19883'):
            self.assertNotIn(marker, output)

    def refused(self, raw, nonce=NONCE, **kwargs):
        report = console.verify_console(raw, nonce, **kwargs)
        self.assertIs(report['experiment_complete'], False)
        self.assertIsNone(report['tun_continuous'])
        self.assertIsNone(report['process_continuous'])
        self.assertEqual(set(report), {'code', 'experiment_complete', 'tun_continuous', 'process_continuous'})
        self.assert_private(json.dumps(report))
        return report['code']

    def test_valid_per_exit_accounting_conservation_and_redaction(self):
        noise = b'\xff\x00 PRIVATE login:\r\n'
        raw = noise + capture(PER_EXIT_RECORDS[:10]) + noise + capture(PER_EXIT_RECORDS[10:], b'\r\n') + noise
        report = console.verify_console(raw, NONCE)
        self.assert_private(json.dumps(report))
        self.assertEqual(report['code'], 'stable')
        self.assertTrue(report['experiment_complete'])
        self.assertTrue(report['tun_continuous'])
        self.assertTrue(report['process_continuous'])
        self.assertTrue(report['guest_controller_verified'])
        self.assertEqual(report['guest_tun_rx_bytes'], 1467)
        self.assertEqual(report['guest_tun_tx_bytes'], 3689)

        traffic = report['guest_exit_traffic']
        self.assertEqual(traffic['measurement_basis'], 'synthetic_guest_exits_not_vpn_billing')
        exits = traffic['exits']
        self.assertEqual(set(exits), {'a', 'b', 'socks_bad', 'socks_good'})
        self.assertEqual(exits['a'], {
            'protocol': 'http', 'deliveries': 1,
            'http_request_bytes': 55, 'http_request_header_bytes': 55, 'http_request_body_bytes': 0,
            'http_response_bytes': 58, 'http_response_header_bytes': 57, 'http_response_body_bytes': 1,
            'proxy_overhead_rx_bytes': 127, 'proxy_overhead_tx_bytes': 39,
            'responder_rx_bytes': 182, 'responder_tx_bytes': 97,
            'tun_rx_bytes': 300, 'tun_tx_bytes': 400,
            'tun_overhead_rx_bytes': 242, 'tun_overhead_tx_bytes': 345,
        })
        self.assertEqual(exits['b'], {
            'protocol': 'http', 'deliveries': 2,
            'http_request_bytes': 110, 'http_request_header_bytes': 110, 'http_request_body_bytes': 0,
            'http_response_bytes': 116, 'http_response_header_bytes': 114, 'http_response_body_bytes': 2,
            'proxy_overhead_rx_bytes': 254, 'proxy_overhead_tx_bytes': 78,
            'responder_rx_bytes': 364, 'responder_tx_bytes': 194,
            'tun_rx_bytes': 800, 'tun_tx_bytes': 750,
            'tun_overhead_rx_bytes': 684, 'tun_overhead_tx_bytes': 640,
        })
        self.assertEqual(exits['socks_bad'], {
            'protocol': 'socks5', 'deliveries': 0,
            'http_request_bytes': 0, 'http_request_header_bytes': 0, 'http_request_body_bytes': 0,
            'http_response_bytes': 0, 'http_response_header_bytes': 0, 'http_response_body_bytes': 0,
            'proxy_overhead_rx_bytes': 45, 'proxy_overhead_tx_bytes': 4,
            'responder_rx_bytes': 45, 'responder_tx_bytes': 4,
            'tun_rx_bytes': 0, 'tun_tx_bytes': 200,
            'tun_overhead_rx_bytes': 0, 'tun_overhead_tx_bytes': 200,
        })
        self.assertEqual(exits['socks_good'], {
            'protocol': 'socks5', 'deliveries': 1,
            'http_request_bytes': 55, 'http_request_header_bytes': 55, 'http_request_body_bytes': 0,
            'http_response_bytes': 58, 'http_response_header_bytes': 57, 'http_response_body_bytes': 1,
            'proxy_overhead_rx_bytes': 55, 'proxy_overhead_tx_bytes': 14,
            'responder_rx_bytes': 110, 'responder_tx_bytes': 72,
            'tun_rx_bytes': 367, 'tun_tx_bytes': 489,
            'tun_overhead_rx_bytes': 309, 'tun_overhead_tx_bytes': 434,
        })
        self.assertEqual(traffic['non_exit_tun_rx_bytes'], 0)
        self.assertEqual(traffic['non_exit_tun_tx_bytes'], 1850)
        self.assertEqual(
            sum(item['tun_rx_bytes'] for item in exits.values()) + traffic['non_exit_tun_rx_bytes'],
            report['guest_tun_rx_bytes'],
        )
        self.assertEqual(
            sum(item['tun_tx_bytes'] for item in exits.values()) + traffic['non_exit_tun_tx_bytes'],
            report['guest_tun_tx_bytes'],
        )

    def test_proxy_rx_bounds_socks_four_byte_greeting_and_64bit_deltas(self):
        bounded = capture(PER_EXIT_RECORDS)
        bounded = bounded.replace(b'exit_a_proxy_rx 127', b'exit_a_proxy_rx 118')
        bounded = bounded.replace(b'exit_b1_proxy_rx 127', b'exit_b1_proxy_rx 4096')
        bounded = bounded.replace(b'exit_socks_bad_proxy_rx 45', b'exit_socks_bad_proxy_rx 46')
        bounded = bounded.replace(b'exit_socks_good_proxy_rx 55', b'exit_socks_good_proxy_rx 56')
        report = console.verify_console(bounded, NONCE)
        self.assertEqual(report['code'], 'stable')
        self.assertEqual(report['guest_exit_traffic']['exits']['a']['proxy_overhead_rx_bytes'], 118)
        self.assertEqual(report['guest_exit_traffic']['exits']['b']['proxy_overhead_rx_bytes'], 4096 + 127)
        self.assertEqual(report['guest_exit_traffic']['exits']['socks_bad']['proxy_overhead_rx_bytes'], 46)
        self.assertEqual(report['guest_exit_traffic']['exits']['socks_good']['proxy_overhead_rx_bytes'], 56)

        maximum = (1 << 64) - 1
        shifted = []
        for record in PER_EXIT_RECORDS:
            if record.startswith((b'rx_', b'tx_')):
                name, value = record.split()
                final = 1567 if name.startswith(b'rx_') else 3889
                record = name + b' ' + str(maximum - final + int(value)).encode()
            shifted.append(record)
        self.assertEqual(console.verify_console(capture(shifted), NONCE),
                         console.verify_console(capture(PER_EXIT_RECORDS), NONCE))

    def test_changed_continuity_omits_exit_traffic(self):
        changed = capture(PER_EXIT_RECORDS).replace(b'if_after_reload 107', b'if_after_reload 9')
        report = console.verify_console(changed, NONCE)
        self.assertEqual(report, dict(code='changed', experiment_complete=True,
                                      tun_continuous=False, process_continuous=True))

    def test_missing_reordered_duplicated_foreign_and_malformed_evidence_fail(self):
        self.assertEqual(self.refused(capture(LEGACY_RECORDS)), 'unexpected_metric')
        for index, row in enumerate(PER_EXIT_RECORDS):
            if row.startswith(b'exit_'):
                with self.subTest(index=index, row=row):
                    self.refused(capture(PER_EXIT_RECORDS[:index] + PER_EXIT_RECORDS[index + 1:]))
                    self.refused(capture(PER_EXIT_RECORDS[:index + 1] + PER_EXIT_RECORDS[index:]))
                    swapped = list(PER_EXIT_RECORDS)
                    swapped[index - 1], swapped[index] = swapped[index], swapped[index - 1]
                    self.refused(capture(swapped))
                    name, _ = row.split()
                    for bad in (b'', b'-1', b'+1', b'00', b'01', b'1.0', b'PRIVATE', b'18446744073709551616'):
                        self.assertEqual(
                            self.refused(capture(PER_EXIT_RECORDS).replace(row, name + b' ' + bad)),
                            'invalid_exit_bytes',
                        )
        raw = capture(PER_EXIT_RECORDS)
        other = raw.replace(NONCE.encode(), b'f' * 32)
        for malformed in (raw + other, other + raw, raw + raw, raw + PREFIX + b'fail PRIVATE\n'):
            self.refused(malformed)

    def test_mismatched_expected_numbers_rejected_for_every_exit(self):
        cases = (
            (b'exit_a_proxy_rx 127', (b'117', b'4097')),
            (b'exit_a_proxy_tx 39', (b'38', b'40')),
            (b'exit_a_http_rx 55', (b'54', b'56')),
            (b'exit_a_http_tx 58', (b'57', b'59')),
            (b'exit_a_http_body_tx 1', (b'0', b'2')),
            (b'exit_a_client_rx 58', (b'57', b'59')),
            (b'exit_b1_proxy_rx 127', (b'117', b'4097')),
            (b'exit_b1_proxy_tx 39', (b'0', b'40')),
            (b'exit_b2_http_rx 55', (b'0', b'56')),
            (b'exit_b2_client_rx 58', (b'0', b'59')),
            (b'exit_socks_bad_proxy_rx 45', (b'44', b'47')),
            (b'exit_socks_bad_proxy_tx 4', (b'3', b'5')),
            (b'exit_socks_bad_http_rx 0', (b'1', b'55')),
            (b'exit_socks_bad_http_tx 0', (b'1', b'58')),
            (b'exit_socks_bad_http_body_tx 0', (b'1',)),
            (b'exit_socks_bad_client_rx 0', (b'1', b'58')),
            (b'exit_socks_good_proxy_rx 55', (b'54', b'57')),
            (b'exit_socks_good_proxy_tx 14', (b'13', b'15')),
            (b'exit_socks_good_http_rx 55', (b'54', b'56')),
            (b'exit_socks_good_http_tx 58', (b'57', b'59')),
            (b'exit_socks_good_http_body_tx 1', (b'0', b'2')),
            (b'exit_socks_good_client_rx 58', (b'57', b'59')),
        )
        raw = capture(PER_EXIT_RECORDS)
        for target, bad_values in cases:
            name, _ = target.split()
            for bad in bad_values:
                with self.subTest(metric=name, value=bad):
                    self.assertEqual(self.refused(raw.replace(target, name + b' ' + bad)), 'unexpected_exit_bytes')

    def test_cross_layer_tun_deltas_must_exceed_http_bytes(self):
        # Construct minimal valid TUN stage counters with exact delta 59 RX and 56 TX per delivery.
        def build_with_deltas(a=(59, 56), b1=(59, 56), b2=(59, 56), sg=(59, 56)):
            rx, tx = 0, 0
            vals = {'rx_start': rx, 'tx_start': tx}
            rx += a[0]; tx += a[1]
            vals.update(rx_a=rx, tx_a=tx, rx_provider=rx, tx_provider=tx)
            rx += b1[0]; tx += b1[1]
            vals.update(rx_b=rx, tx_b=tx, rx_reload=rx, tx_reload=tx)
            tx += 500
            vals.update(rx_probes=rx, tx_probes=tx)
            rx += b2[0]; tx += b2[1]
            vals.update(rx_c=rx, tx_c=tx, rx_socks_bad_start=rx, tx_socks_bad_start=tx)
            tx += 100
            vals.update(rx_socks_bad_end=rx, tx_socks_bad_end=tx, rx_socks_good_start=rx, tx_socks_good_start=tx)
            rx += sg[0]; tx += sg[1]
            vals.update(rx_socks_good_end=rx, tx_socks_good_end=tx)
            rows = []
            for row in PER_EXIT_RECORDS:
                key = row.split()[0].decode('ascii')
                rows.append(f'{key} {vals[key]}'.encode('ascii') if key in vals else row)
            return capture(rows)

        ok = console.verify_console(build_with_deltas(), NONCE)
        self.assertEqual(ok['code'], 'stable')
        self.assertEqual(ok['guest_exit_traffic']['exits']['a']['tun_overhead_rx_bytes'], 1)
        self.assertEqual(ok['guest_exit_traffic']['exits']['a']['tun_overhead_tx_bytes'], 1)

        for key in ('a', 'b1', 'b2', 'socks_good'):
            kw_rx = {'sg' if key == 'socks_good' else key: (58, 56)}
            kw_tx = {'sg' if key == 'socks_good' else key: (59, 55)}
            with self.subTest(window=key, direction='rx'):
                self.assertEqual(self.refused(build_with_deltas(**kw_rx)), 'tun_below_http_exchange')
            with self.subTest(window=key, direction='tx'):
                self.assertEqual(self.refused(build_with_deltas(**kw_tx)), 'tun_below_http_exchange')

    def test_tun_legacy_and_firewall_modes_remain_strictly_separated(self):
        legacy_report = console.verify_console(capture(LEGACY_RECORDS), NONCE, tun_legacy=True)
        self.assertEqual(legacy_report, dict(
            code='stable', experiment_complete=True, tun_continuous=True, process_continuous=True,
            guest_controller_verified=True, guest_tun_rx_bytes=1467, guest_tun_tx_bytes=3689,
        ))
        self.assertNotIn('guest_exit_traffic', legacy_report)
        self.refused(capture(PER_EXIT_RECORDS), tun_legacy=True)
        self.refused(capture(CRASH), tun_legacy=True)
        self.refused(capture(PER_EXIT_RECORDS), firewall=True)
        self.refused(capture(LEGACY_RECORDS), tun_legacy='true')
        self.refused(capture(LEGACY_RECORDS), tun_legacy=True, firewall=True)
        self.assertEqual(console.verify_console(capture(CRASH), NONCE, firewall=True), FIREWALL_EXPECTED)

        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = directory / 'PRIVATE.bin'

        def run_cli(args, expected_rc):
            proc = subprocess.run([sys.executable, '-B', str(SCRIPT), *args], capture_output=True,
                                  stdin=subprocess.DEVNULL, timeout=10)
            self.assertEqual(proc.stderr, b'')
            self.assertEqual(proc.returncode, expected_rc)
            self.assert_private(proc.stdout.decode())
            return json.loads(proc.stdout)

        path.write_bytes(capture(PER_EXIT_RECORDS))
        self.assertEqual(run_cli(['--nonce', NONCE, path], 0), console.verify_console(capture(PER_EXIT_RECORDS), NONCE))
        self.assertEqual(run_cli(['--tun-legacy', '--nonce', NONCE, path], 2)['code'], 'unexpected_metric')
        self.assertEqual(run_cli(['--firewall', '--tun-legacy', '--nonce', NONCE, path], 2)['code'],
                         'invalid_arguments')

        path.write_bytes(capture(LEGACY_RECORDS))
        self.assertEqual(run_cli(['--tun-legacy', '--nonce', NONCE, path], 0), legacy_report)
        self.assertEqual(run_cli(['--nonce', NONCE, path], 2)['code'], 'unexpected_metric')

        path.write_bytes(capture(CRASH))
        self.assertEqual(run_cli(['--firewall', '--nonce', NONCE, path], 0), FIREWALL_EXPECTED)


@unittest.skipUnless(os.name == 'posix', 'guest stream metering requires a POSIX shell')
class GuestPerExitStreamTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = SCRIPT.with_name('guest-init').read_text(encoding='ascii')
        self.helpers = self.source[self.source.index('file_bytes() {'):self.source.index('respond() {')]
        self.socks_fragment = self.source[self.source.index('read_hex() {'):self.source.index('socks_serve() {')]
        for snippet in (self.helpers, self.socks_fragment):
            self.assertNotIn('nc ', snippet)
            self.assertNotIn('/run/', snippet)
        self.password = '0123456789abcdef' * 2
        self.basic = base64.b64encode(('fixture:' + self.password).encode('ascii'))
        (self.home / 'basic').write_bytes(self.basic)
        prefix = b'\x01\x07fixture\x20'
        (self.home / 'auth-good').write_bytes((prefix + self.password.encode('ascii')).hex().encode('ascii'))
        bad_pw = ('1' + self.password[1:]).encode('ascii')
        (self.home / 'auth-bad').write_bytes((prefix + bad_pw).hex().encode('ascii'))

    def run_sh(self, script, *, stdin_data=b''):
        return subprocess.run(
            ['/bin/sh', '-c', script], cwd=self.home, input=stdin_data,
            capture_output=True, timeout=SHELL_FIXTURE_TIMEOUT, env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'},
        )

    def test_guest_init_shell_syntax_and_firewall_isolation(self):
        proc = subprocess.run(['/bin/sh', '-n', str(SCRIPT.with_name('guest-init'))],
                              capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout + proc.stderr, b'')
        fw_idx = self.source.index('if [ "$firewall_lab" = 1 ]; then')
        emit_idx = self.source.index('emit_exit_meter a meter-A client-rx-A')
        self.assertLess(fw_idx, emit_idx)
        deliver_body = self.source.split('deliver() {', 1)[1].split('\n}', 1)[0]
        self.assertNotIn('emit_exit_meter', deliver_body)

    def test_respond_exchange_counts_actual_wire_bytes_and_rejects_bad_streams(self):
        connect = (
            b'CONNECT 192.0.2.1:80 HTTP/1.1\r\n'
            b'Host: 192.0.2.1:80\r\n'
            b'Proxy-Authorization: Basic ' + self.basic + b'\r\n\r\n'
        )
        req = b'GET /A HTTP/1.1\r\nHost: 192.0.2.1\r\nConnection: close\r\n\r\n'
        expected_out = (
            b'HTTP/1.1 200 Connection established\r\n\r\n'
            b'HTTP/1.1 200 OK\r\nContent-Length: 1\r\nConnection: close\r\n\r\nA'
        )
        proc = self.run_sh(self.helpers + '\nrespond_exchange A meter-A\n', stdin_data=connect + req)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, expected_out)
        self.assertEqual((self.home / 'meter-A').read_text(), f'{len(connect)} 39 {len(req)} 58 1\n')

        extra_connect = connect[:-2] + b'User-Agent: test-probe\r\n\r\n'
        extra_req = req[:-2] + b'X-Probe: 1\r\n\r\n'
        proc2 = self.run_sh(self.helpers + '\nrespond_exchange A meter-A2\n', stdin_data=extra_connect + extra_req)
        self.assertEqual(proc2.returncode, 0)
        self.assertEqual((self.home / 'meter-A2').read_text(),
                         f'{len(extra_connect)} 39 {len(extra_req)} 58 1\n')

        bad_basic = base64.b64encode(('fixture:' + '1' + self.password[1:]).encode('ascii'))
        for i, bad_in in enumerate((
            connect.replace(self.basic, bad_basic) + req,
            connect + req.replace(b'GET /A', b'GET /B'),
            connect[:-1],
            connect + req.replace(b'\r\n', b'\n'),
            connect + req[:-2],
        )):
            mpath = self.home / f'meter-bad-{i}'
            fail_proc = self.run_sh(self.helpers + f'\nrespond_exchange A {mpath.name}\n', stdin_data=bad_in)
            self.assertNotEqual(fail_proc.returncode, 0)
            self.assertFalse(mpath.exists())

    def test_socks_exchange_records_actual_bytes_with_meter_file(self):
        connect = bytes.fromhex('05 01 00 01 c0 00 02 01 00 50')
        req = b'GET /D HTTP/1.1\r\nHost: 192.0.2.1\r\nConnection: close\r\n\r\n'
        good_auth = bytes.fromhex((self.home / 'auth-good').read_text())
        bad_auth = bytes.fromhex((self.home / 'auth-bad').read_text())

        for hello, hello_len in (('050102', 3), ('05020002', 4)):
            m_good = self.home / f'm-good-{hello_len}'
            proc = self.run_sh(
                self.socks_fragment + f'\nsocks_exchange {m_good.name}\n',
                stdin_data=bytes.fromhex(hello) + good_auth + connect + req,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(m_good.read_text(), f'{hello_len + 52} 14 {len(req)} 58 1\n')

            m_bad = self.home / f'm-bad-{hello_len}'
            proc_bad = self.run_sh(
                self.socks_fragment + f'\nsocks_exchange {m_bad.name}\n',
                stdin_data=bytes.fromhex(hello) + bad_auth,
            )
            self.assertEqual(proc_bad.returncode, 13)
            self.assertEqual(m_bad.read_text(), f'{hello_len + 42} 4 0 0 0\n')

        m_extra = self.home / 'm-extra'
        extra_req = req[:-2] + b'X-Extra: 12\r\n\r\n'
        proc_extra = self.run_sh(
            self.socks_fragment + f'\nsocks_exchange {m_extra.name}\n',
            stdin_data=bytes.fromhex('050102') + good_auth + connect + extra_req,
        )
        self.assertEqual(proc_extra.returncode, 0)
        self.assertEqual(m_extra.read_text(), f'55 14 {len(extra_req)} 58 1\n')

        m_err = self.home / 'm-err'
        proc_err = self.run_sh(
            self.socks_fragment + f'\nsocks_exchange {m_err.name}\n',
            stdin_data=bytes.fromhex('050102') + good_auth + connect + req.replace(b'/D', b'/X'),
        )
        self.assertEqual(proc_err.returncode, 16)
        self.assertFalse(m_err.exists())

    def test_verify_and_emit_exit_meter_reject_mismatches_and_malformed_files(self):
        preamble = 'note() { echo "$1 $2"; }\nfail() { echo "fail $1"; exit 7; }\n' + self.helpers + '\n'
        req = b'GET /A HTTP/1.1\r\nHost: 192.0.2.1\r\nConnection: close\r\n\r\n'
        resp = b'HTTP/1.1 200 OK\r\nContent-Length: 1\r\nConnection: close\r\n\r\nA'
        (self.home / 'req-A').write_bytes(req)
        (self.home / 'receipt').write_bytes(resp)
        (self.home / 'empty').write_bytes(b'')
        (self.home / 'meter-A').write_text(f'127 39 {len(req)} {len(resp)} 1\n')

        ok = self.run_sh(preamble + 'verify_exit_meter A meter-A receipt req-A client-rx-A && emit_exit_meter a meter-A client-rx-A\n')
        self.assertEqual(ok.returncode, 0)
        self.assertEqual(
            ok.stdout.decode().splitlines(),
            ['exit_a_proxy_rx 127', 'exit_a_proxy_tx 39', 'exit_a_http_rx 55',
             'exit_a_http_tx 58', 'exit_a_http_body_tx 1', 'exit_a_client_rx 58'],
        )

        (self.home / 'meter-socks-bad').write_text('45 4 0 0 0\n')
        ok_bad = self.run_sh(preamble + 'verify_exit_meter socks_bad meter-socks-bad empty "" client-rx-bad && emit_exit_meter socks_bad meter-socks-bad client-rx-bad\n')
        self.assertEqual(ok_bad.returncode, 0)
        self.assertEqual(
            ok_bad.stdout.decode().splitlines(),
            ['exit_socks_bad_proxy_rx 45', 'exit_socks_bad_proxy_tx 4', 'exit_socks_bad_http_rx 0',
             'exit_socks_bad_http_tx 0', 'exit_socks_bad_http_body_tx 0', 'exit_socks_bad_client_rx 0'],
        )

        for bad_meter in ('', '127 39 55 58\n', '127 39 55 58 1 2\n', '127 39 54 58 1\n',
                          '127 39 55 57 1\n', '127 39 55 58 1\n0 0 0 0 0\n', 'abc 39 55 58 1\n'):
            (self.home / 'meter-A').write_text(bad_meter)
            res = self.run_sh(preamble + 'verify_exit_meter A meter-A receipt req-A client-rx-A\n')
            self.assertEqual(res.returncode, 7)
            self.assertEqual(res.stdout, b'fail meter_A\n')

        (self.home / 'meter-socks-bad').write_text('45 4 1 0 0\n')
        res_bad = self.run_sh(preamble + 'verify_exit_meter socks_bad meter-socks-bad empty "" client-rx-bad\n')
        self.assertEqual(res_bad.returncode, 7)
        self.assertEqual(res_bad.stdout, b'fail meter_socks_bad\n')
