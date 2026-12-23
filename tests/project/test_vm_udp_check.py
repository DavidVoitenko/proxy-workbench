"""Synthetic guest TUN UDP capability receipts, preparation, cross-build, and shell parser checks."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import SHELL_FIXTURE_TIMEOUT
from tests.project.test_vm_console import NONCE, PREFIX, RECORDS as LEGACY_RECORDS, SCRIPT, capture, console
from tests.project.test_vm_firewall import CRASH, LEGACY as FIREWALL_LEGACY, TCP_LEGACY
from tests.project.test_vm_per_exit import PER_EXIT_RECORDS
from tests.project.test_vm_recovery import RECOVERY

with patch.object(sys, 'path', [str(SCRIPT.parent.parent), *sys.path]):
    from vm_lab import prepare


UDP_CHECK = (
    b'arch aarch64',
    b'kernel 6.12.31-PRIVATE-virt',
    b'offline 1',
    b'tun_dev 1',
    b'experiment tun_udp_check',
    b'direct_before unreachable',
    b'pid_start 43702',
    b'if_start 107',
    b'controller_start verified',
    b'auth 401',
    b'route_tun 1',
    b'no_direct_listener 1',
    b'rx_udp_disabled_start 100',
    b'tx_udp_disabled_start 200',
    b'rx_udp_disabled_end 100',
    b'tx_udp_disabled_end 248',
    b'udp_disabled_outcome blocked',
    b'udp_disabled_client_tx 20',
    b'udp_disabled_client_rx 0',
    b'udp_disabled_client_peer_match 0',
    b'udp_disabled_client_tag_match 0',
    b'udp_disabled_stub_tcp_conns 0',
    b'udp_disabled_stub_udp_rx 0',
    b'udp_disabled_stub_udp_tx 0',
    b'if_after_disabled 107',
    b'pid_after_disabled 43702',
    b'controller_disabled verified',
    b'rx_udp_refuse_start 100',
    b'tx_udp_refuse_start 248',
    b'rx_udp_refuse_end 100',
    b'tx_udp_refuse_end 296',
    b'udp_refuse_outcome refused',
    b'udp_refuse_client_tx 20',
    b'udp_refuse_client_rx 0',
    b'udp_refuse_client_peer_match 0',
    b'udp_refuse_client_tag_match 0',
    b'udp_refuse_stub_tcp_conns 1',
    b'udp_refuse_stub_tcp_rx 55',
    b'udp_refuse_stub_tcp_tx 14',
    b'udp_refuse_stub_rep 7',
    b'udp_refuse_stub_udp_rx 0',
    b'udp_refuse_stub_udp_tx 0',
    b'if_after_refuse 107',
    b'pid_after_refuse 43702',
    b'controller_refuse verified',
    b'rx_udp_ok_start 100',
    b'tx_udp_ok_start 296',
    b'rx_udp_ok_end 148',
    b'tx_udp_ok_end 344',
    b'udp_ok_outcome delivered',
    b'udp_ok_client_tx 20',
    b'udp_ok_client_rx 20',
    b'udp_ok_client_peer_match 1',
    b'udp_ok_client_tag_match 1',
    b'udp_ok_stub_tcp_conns 1',
    b'udp_ok_stub_tcp_rx 55',
    b'udp_ok_stub_tcp_tx 14',
    b'udp_ok_stub_rep 0',
    b'udp_ok_stub_udp_rx 20',
    b'udp_ok_stub_udp_tx 20',
    b'udp_ok_stub_wire_rx 30',
    b'udp_ok_stub_wire_tx 30',
    b'udp_ok_stub_target_match 1',
    b'udp_ok_stub_tag_match 1',
    b'if_after_ok 107',
    b'pid_after_ok 43702',
    b'controller_ok verified',
    b'core_exit clean',
    b'cleanup_listeners none',
    b'direct_after unreachable',
    b'cleanup 1',
    b'done 1',
)

EXPECTED = {
    'code': 'udp_check_verified',
    'experiment_complete': True,
    'udp_check_verified': True,
    'scope': 'disposable_offline_guest_lab_not_host_vpn',
    'tun_continuous': True,
    'process_continuous': True,
    'guest_controller_verified': True,
    'cleanup_confirmed': True,
    'guest_tun_rx_bytes': 48,
    'guest_tun_tx_bytes': 144,
    'direct_delivery_blocked': {
        'before_core': 'unreachable',
        'route_via_tun': True,
        'no_direct_listener': True,
        'after_cleanup': 'unreachable',
    },
    'controls': {
        'provider_udp_disabled': {
            'outcome': 'blocked',
            'client_tx_bytes': 20,
            'client_rx_bytes': 0,
            'client_peer_match': False,
            'client_tag_match': False,
            'stub_tcp_conns': 0,
            'stub_udp_rx_bytes': 0,
            'stub_udp_tx_bytes': 0,
            'tun_rx_bytes': 0,
            'tun_tx_bytes': 48,
        },
        'socks_udp_refused': {
            'outcome': 'refused',
            'client_tx_bytes': 20,
            'client_rx_bytes': 0,
            'client_peer_match': False,
            'client_tag_match': False,
            'stub_tcp_conns': 1,
            'stub_tcp_rx_bytes': 55,
            'stub_tcp_tx_bytes': 14,
            'stub_rep': 7,
            'stub_udp_rx_bytes': 0,
            'stub_udp_tx_bytes': 0,
            'tun_rx_bytes': 0,
            'tun_tx_bytes': 48,
        },
        'delivered': {
            'outcome': 'delivered',
            'client_tx_bytes': 20,
            'client_rx_bytes': 20,
            'client_peer_match': True,
            'client_tag_match': True,
            'stub_tcp_conns': 1,
            'stub_tcp_rx_bytes': 55,
            'stub_tcp_tx_bytes': 14,
            'stub_rep': 0,
            'stub_udp_rx_bytes': 20,
            'stub_udp_tx_bytes': 20,
            'stub_wire_rx_bytes': 30,
            'stub_wire_tx_bytes': 30,
            'stub_target_match': True,
            'stub_tag_match': True,
            'tun_rx_bytes': 48,
            'tun_tx_bytes': 48,
        },
    },
}


class UdpCheckConsoleTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def assert_private(self, output):
        for marker in (
            'PRIVATE', NONCE, '43702', '107', '6.12.31',
            'PWBTEST', 'aarch64', '127.0.0.1', '192.0.2.1', '19443', '19884',
        ):
            self.assertNotIn(marker, output)

    def refused(self, raw, nonce=NONCE, *, code=None):
        report = console.verify_console(raw, nonce, udp_check=True)
        self.assertIs(report['experiment_complete'], False)
        self.assertIs(report['udp_check_verified'], False)
        self.assertIsNone(report['tun_continuous'])
        self.assertIsNone(report['process_continuous'])
        self.assertEqual(
            set(report),
            {'code', 'experiment_complete', 'udp_check_verified', 'tun_continuous', 'process_continuous'},
        )
        self.assert_private(json.dumps(report))
        if code is not None:
            self.assertEqual(report['code'], code)
        return report

    def test_valid_receipt_noise_crlf_greeting_variants_and_64bit_boundary(self):
        noise = b'\xff\x00 PRIVATE login:\r\n'
        raw = noise + capture(UDP_CHECK[:10]) + noise + capture(UDP_CHECK[10:], b'\r\n') + noise
        report = console.verify_console(raw, NONCE, udp_check=True)
        self.assertEqual(report, EXPECTED)
        self.assert_private(json.dumps(report))

        for tcp_rx in (55, 56, 67, 68):
            modified = capture(UDP_CHECK).replace(
                b'udp_refuse_stub_tcp_rx 55', f'udp_refuse_stub_tcp_rx {tcp_rx}'.encode(),
            ).replace(
                b'udp_ok_stub_tcp_rx 55', f'udp_ok_stub_tcp_rx {tcp_rx}'.encode(),
            )
            verified = console.verify_console(modified, NONCE, udp_check=True)
            self.assertTrue(verified['udp_check_verified'])
            self.assertEqual(verified['controls']['socks_udp_refused']['stub_tcp_rx_bytes'], tcp_rx)
            self.assertEqual(verified['controls']['delivered']['stub_tcp_rx_bytes'], tcp_rx)

        # Unsigned 64-bit arithmetic near 2^64-1 without overflow.
        maximum = (1 << 64) - 1
        shifted = []
        for row in UDP_CHECK:
            if row.startswith((b'rx_udp_', b'tx_udp_')):
                name, value = row.split()
                base = 100 if name.startswith(b'rx_') else 200
                final = 148 if name.startswith(b'rx_') else 344
                row = name + b' ' + str(maximum - (final - base) + (int(value) - base)).encode()
            shifted.append(row)
        self.assertEqual(console.verify_console(capture(shifted), NONCE, udp_check=True), EXPECTED)

    def test_continuity_loss_marks_changed_without_verifying_udp_check(self):
        for target, replacement, expected_tun, expected_proc in (
            (b'if_after_disabled 107', b'if_after_disabled 108', False, True),
            (b'if_after_refuse 107', b'if_after_refuse 108', False, True),
            (b'if_after_ok 107', b'if_after_ok 108', False, True),
            (b'pid_after_disabled 43702', b'pid_after_disabled 43709', True, False),
            (b'pid_after_refuse 43702', b'pid_after_refuse 43709', True, False),
            (b'pid_after_ok 43702', b'pid_after_ok 43709', True, False),
        ):
            report = console.verify_console(
                capture(UDP_CHECK).replace(target, replacement), NONCE, udp_check=True,
            )
            self.assertEqual(
                report,
                {
                    'code': 'changed',
                    'experiment_complete': True,
                    'udp_check_verified': False,
                    'tun_continuous': expected_tun,
                    'process_continuous': expected_proc,
                },
            )

    def test_rejects_dropped_duplicated_reordered_forged_and_mismatched_records(self):
        self.refused(capture(()), code='incomplete')
        self.refused(capture(UDP_CHECK[:-1]), code='incomplete')
        self.refused(capture(UDP_CHECK) + capture(UDP_CHECK[:1]), code='unexpected_metric')
        self.refused(capture(UDP_CHECK).replace(NONCE.encode(), b'0' * 32), code='wrong_run')
        self.refused(capture(UDP_CHECK) + PREFIX + b'fail PRIVATE\n', code='guest_failure')

        for index in range(len(UDP_CHECK)):
            with self.subTest(index=index):
                self.refused(capture(UDP_CHECK[:index] + UDP_CHECK[index + 1:]))
                self.refused(capture(UDP_CHECK[:index + 1] + UDP_CHECK[index:]))
                if index:
                    swapped = list(UDP_CHECK)
                    swapped[index - 1], swapped[index] = swapped[index], swapped[index - 1]
                    self.refused(capture(swapped))

        # Forged TUN deltas smaller than IPv4(20) + UDP(8) + payload(20) = 48 must fail.
        for bad_line in (
            b'tx_udp_disabled_end 247',
            b'tx_udp_refuse_end 295',
            b'rx_udp_ok_end 147',
            b'tx_udp_ok_end 343',
        ):
            name, _ = bad_line.split()
            original = [row for row in UDP_CHECK if row.startswith(name + b' ')][0]
            adjusted = capture(UDP_CHECK).replace(original, bad_line)
            if name == b'tx_udp_disabled_end':
                adjusted = adjusted.replace(b'tx_udp_refuse_start 248', b'tx_udp_refuse_start 247')
            elif name == b'tx_udp_refuse_end':
                adjusted = adjusted.replace(b'tx_udp_ok_start 296', b'tx_udp_ok_start 295')
            self.refused(adjusted, code='tun_below_udp_exchange')

        # Stalled / decreased counters and bad metrics must be refused.
        self.refused(capture(UDP_CHECK).replace(b'tx_udp_disabled_end 248', b'tx_udp_disabled_end 200'),
                     code='counter_stalled')
        self.refused(capture(UDP_CHECK).replace(b'rx_udp_ok_end 148', b'rx_udp_ok_end 100'),
                     code='counter_stalled')
        self.refused(capture(UDP_CHECK).replace(b'rx_udp_ok_end 148', b'rx_udp_ok_end 99'),
                     code='counter_decreased')

        for target, replacement, code in (
            (b'udp_disabled_outcome blocked', b'udp_disabled_outcome delivered', 'unexpected_value'),
            (b'udp_refuse_outcome refused', b'udp_refuse_outcome delivered', 'unexpected_value'),
            (b'udp_ok_outcome delivered', b'udp_ok_outcome blocked', 'unexpected_value'),
            (b'udp_disabled_stub_tcp_conns 0', b'udp_disabled_stub_tcp_conns 1', 'unexpected_udp_metric'),
            (b'udp_refuse_stub_rep 7', b'udp_refuse_stub_rep 0', 'unexpected_udp_metric'),
            (b'udp_refuse_stub_tcp_rx 55', b'udp_refuse_stub_tcp_rx 54', 'unexpected_udp_metric'),
            (b'udp_ok_stub_rep 0', b'udp_ok_stub_rep 7', 'unexpected_udp_metric'),
            (b'udp_ok_stub_wire_rx 30', b'udp_ok_stub_wire_rx 29', 'unexpected_udp_metric'),
            (b'udp_ok_stub_target_match 1', b'udp_ok_stub_target_match 0', 'unexpected_udp_metric'),
            (b'udp_ok_stub_tag_match 1', b'udp_ok_stub_tag_match 0', 'unexpected_udp_metric'),
            (b'udp_ok_client_tag_match 1', b'udp_ok_client_tag_match 0', 'unexpected_udp_metric'),
            (b'udp_ok_client_peer_match 1', b'udp_ok_client_peer_match 0', 'unexpected_udp_metric'),
            (b'direct_before unreachable', b'direct_before reachable', 'unexpected_value'),
            (b'direct_after unreachable', b'direct_after reachable', 'unexpected_value'),
            (b'cleanup_listeners none', b'cleanup_listeners active', 'unexpected_value'),
            (b'route_tun 1', b'route_tun 0', 'unexpected_value'),
            (b'no_direct_listener 1', b'no_direct_listener 0', 'unexpected_value'),
        ):
            self.refused(capture(UDP_CHECK).replace(target, replacement), code=code)

    def test_mode_isolation_and_cli_exit_codes(self):
        raw = capture(UDP_CHECK)
        for kwargs in (
            {},
            {'firewall': True},
            {'firewall_ipv4_legacy': True},
            {'firewall_tcp_legacy': True},
            {'tun_legacy': True},
            {'recovery': True},
            {'udp_check': True, 'firewall': True},
            {'udp_check': True, 'recovery': True},
            {'udp_check': 'true'},
        ):
            self.assertFalse(console.verify_console(raw, NONCE, **kwargs)['experiment_complete'])

        for foreign in (LEGACY_RECORDS, PER_EXIT_RECORDS, CRASH, FIREWALL_LEGACY, TCP_LEGACY, RECOVERY):
            self.refused(capture(foreign))

        path = self.root / 'PRIVATE.bin'

        def run_cli(argv, expected_rc):
            proc = subprocess.run(
                [sys.executable, '-B', str(SCRIPT), *argv],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=5,
            )
            self.assertEqual(proc.returncode, expected_rc)
            self.assertFalse(proc.stderr)
            self.assert_private(proc.stdout.decode('utf-8'))
            return json.loads(proc.stdout)

        path.write_bytes(raw)
        self.assertEqual(run_cli(['--udp-check', '--nonce', NONCE, str(path)], 0), EXPECTED)
        self.assertFalse(run_cli(['--nonce', NONCE, str(path)], 2)['experiment_complete'])
        self.assertFalse(run_cli(['--recovery', '--nonce', NONCE, str(path)], 2)['experiment_complete'])
        self.assertFalse(run_cli(['--firewall', '--nonce', NONCE, str(path)], 2)['experiment_complete'])
        self.assertFalse(run_cli(['--udp-check', '--recovery', '--nonce', NONCE, str(path)], 2)['experiment_complete'])
        self.assertFalse(run_cli(['--udp-check', '--nonce', 'PRIVATE', str(path)], 2)['experiment_complete'])
        self.assertFalse(run_cli(['--udp-check', '--nonce', NONCE, str(self.root / 'missing')], 2)['experiment_complete'])

        path.write_bytes(raw.replace(b'if_after_ok 107', b'if_after_ok 108'))
        changed = run_cli(['--udp-check', '--nonce', NONCE, str(path)], 1)
        self.assertEqual(changed['code'], 'changed')
        self.assertIs(changed['experiment_complete'], True)
        self.assertIs(changed['udp_check_verified'], False)
        self.assertIs(changed['tun_continuous'], False)


class UdpCheckPrepareAndBuildTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_udp_check_files_and_mutually_exclusive_modes(self):
        token = 'a' * 32
        password = 'b' * 32
        files = prepare.udp_check_files(token, password)
        self.assertEqual(
            set(files),
            {
                'config.json', 'provider-udp-disabled.json', 'provider-udp-refuse.json',
                'provider-udp-ok.json', 'auth-good-bin',
                'udp-tag-disabled', 'udp-tag-refuse', 'udp-tag-req', 'udp-tag-rsp',
                'udp-check-lab',
            },
        )
        cfg = json.loads(files['config.json'])
        self.assertEqual(cfg['external-controller'], '127.0.0.1:0')
        self.assertEqual(cfg['secret'], token)
        self.assertEqual(cfg['tun']['device'], 'pwbtest0')
        self.assertEqual(cfg['tun']['route-address'], ['192.0.2.1/32', '2001:db8::1/128'])
        self.assertNotIn('NETWORK,UDP,REJECT', cfg['rules'])
        self.assertIn('IP-CIDR,192.0.2.1/32,Personal,no-resolve', cfg['rules'])

        for fname, name, udp_flag in (
            ('provider-udp-disabled.json', 'lab-udp-disabled', False),
            ('provider-udp-refuse.json', 'lab-udp-refuse', True),
            ('provider-udp-ok.json', 'lab-udp-ok', True),
        ):
            entry, = json.loads(files[fname])['proxies']
            self.assertEqual(entry['name'], name)
            self.assertEqual(entry['type'], 'socks5')
            self.assertEqual(entry['server'], '127.0.0.1')
            self.assertEqual(entry['port'], 19884)
            self.assertIs(entry['udp'], udp_flag)

        self.assertEqual(files['auth-good-bin'], b'\x01\x07fixture\x20' + password.encode('ascii'))
        self.assertEqual(len(files['auth-good-bin']), 42)
        tags = [files[k] for k in ('udp-tag-disabled', 'udp-tag-refuse', 'udp-tag-req', 'udp-tag-rsp')]
        self.assertEqual(len(set(tags)), 4)
        for tag in tags:
            self.assertEqual(len(tag), 20)

        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(self.root, self.root / 'core.gz', self.root, firewall=self.root, udp_check=True)
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(self.root, self.root / 'core.gz', self.root, recovery=self.root, udp_check=True)
        with self.assertRaisesRegex(ValueError, 'bool'):
            prepare.prepare(self.root, self.root / 'core.gz', self.root, udp_check='yes')

        cli_err = subprocess.run(
            [
                sys.executable, '-B', str(SCRIPT.with_name('prepare.py')),
                '--boot', str(self.root), '--archive', str(self.root / 'core.gz'),
                '--parent', str(self.root), '--recovery', str(self.root), '--udp-check',
            ],
            capture_output=True, stdin=subprocess.DEVNULL, timeout=5,
        )
        self.assertNotEqual(cli_err.returncode, 0)
        self.assertIn(b'not allowed with argument', cli_err.stderr)

    @unittest.skipUnless(
        os.path.exists('/usr/bin/clang') and os.path.exists('/opt/homebrew/bin/ld.lld'),
        'cross-build tools required',
    )
    def test_cross_compiles_static_aarch64_elf_without_executing(self):
        binary = prepare.udp_check_helper()
        # ELF64 little-endian static ET_EXEC for EM_AARCH64 (183).
        self.assertGreater(len(binary), 64)
        self.assertEqual(binary[:4], b'\x7fELF')
        self.assertEqual(binary[4], 2)
        self.assertEqual(binary[5], 1)
        e_type, e_machine = struct.unpack_from('<HH', binary, 16)
        self.assertEqual(e_type, 2)
        self.assertEqual(e_machine, 183)
        self.assertNotIn(b'ld-musl', binary)

    @unittest.skipUnless(os.name == 'posix', 'guest packaging needs POSIX paths')
    def test_prepare_udp_check_packages_overlay_with_executable_helper(self):
        boot = self.root / 'boot'
        boot.mkdir()
        image = b'synthetic-arm64-image'
        gz_image = gzip.compress(image, mtime=0)
        kernel = struct.pack('<II', 0, 0) + struct.pack('<II', 16, len(gz_image)) + gz_image
        base_cpio = b'070701' + b'0' * 104 + b'TRAILER!!!\0'
        base_cpio += bytes(-len(base_cpio) % 4)
        base_gz = gzip.compress(base_cpio, mtime=0)
        modloop = b'synthetic-modloop'
        (boot / 'vmlinuz-virt').write_bytes(kernel)
        (boot / 'initramfs-virt').write_bytes(base_gz)
        (boot / 'modloop-virt').write_bytes(modloop)

        pin = json.loads((SCRIPT.parents[2] / 'proxy_workbench/vpn-cores.json').read_text())['targets']['linux-arm64']
        core_raw = b'synthetic-core'
        core_gz = gzip.compress(core_raw, mtime=0)
        archive = self.root / 'core.gz'
        archive.write_bytes(core_gz)

        pins = {
            'vmlinuz-virt': hashlib.sha256(kernel).hexdigest(),
            'initramfs-virt': hashlib.sha256(base_gz).hexdigest(),
            'modloop-virt': hashlib.sha256(modloop).hexdigest(),
            'Image': hashlib.sha256(image).hexdigest(),
        }
        patched_pin = dict(
            pin,
            archive_sha256=hashlib.sha256(core_gz).hexdigest(),
            sha256=hashlib.sha256(core_raw).hexdigest(),
            archive_size=len(core_gz),
            size=len(core_raw),
        )
        orig_read_text = Path.read_text

        def fake_read_text(path_obj, *args, **kwargs):
            if path_obj.name == 'vpn-cores.json':
                return json.dumps({'targets': {'linux-arm64': patched_pin}})
            return orig_read_text(path_obj, *args, **kwargs)

        captured = {}
        real_build = prepare.build

        def spy_build(base, files, executable=()):
            captured['files'] = dict(files)
            captured['executable'] = tuple(executable)
            return real_build(base, files, executable=executable)

        with (
            patch.object(prepare, 'PINS', pins),
            patch.object(prepare, 'udp_check_helper', return_value=b'synthetic-udp-check-helper'),
            patch.object(prepare, 'build', side_effect=spy_build),
            patch.object(Path, 'read_text', fake_read_text),
        ):
            folder = prepare.prepare(boot, archive, self.root, udp_check=True)

        self.assertTrue((folder / 'Image').is_file())
        self.assertTrue((folder / 'tests.cpio.gz').is_file())
        self.assertEqual(len((folder / 'nonce').read_text()), 32)
        self.assertIn('run/pwb/udp-check-lab', captured['files'])
        self.assertIn('run/pwb/udp-check-helper', captured['files'])
        self.assertIn('run/pwb/provider-udp-disabled.json', captured['files'])
        self.assertIn('run/pwb/provider-udp-refuse.json', captured['files'])
        self.assertIn('run/pwb/provider-udp-ok.json', captured['files'])
        self.assertNotIn('run/pwb/firewall-lab', captured['files'])
        self.assertNotIn('run/pwb/recovery-lab', captured['files'])
        self.assertEqual(set(captured['executable']), {'init', 'run/pwb/core', 'run/pwb/udp-check-helper'})

        blob = (folder / 'tests.cpio.gz').read_bytes()
        padded_len = len(base_gz) + (-len(base_gz) % 4)
        overlay = gzip.decompress(blob[padded_len:])
        self.assertIn(b'run/pwb/udp-check-helper', overlay)
        self.assertIn(b'run/pwb/udp-check-lab', overlay)


@unittest.skipUnless(os.name == 'posix', 'guest shell helpers require a POSIX shell')
class UdpCheckGuestScriptTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.init_src = SCRIPT.with_name('guest-init').read_text(encoding='ascii')
        self.lab_src = SCRIPT.with_name('udp-check-lab').read_text(encoding='ascii')
        self.c_src = SCRIPT.with_name('udp-check-helper.c').read_text(encoding='ascii')

    def test_shell_syntax_hooks_and_helper_source_invariants(self):
        for name in ('guest-init', 'udp-check-lab'):
            proc = subprocess.run(
                ['/bin/sh', '-n', str(SCRIPT.with_name(name))],
                capture_output=True, stdin=subprocess.DEVNULL, timeout=5,
            )
            self.assertEqual(proc.returncode, 0, name)
            self.assertEqual(proc.stdout + proc.stderr, b'', name)

        # Existing modes must keep their exact precedence and non-udp paths.
        rec_prep = self.init_src.index('if [ -f ./recovery-lab ]; then')
        fw_prep = self.init_src.index('elif [ -f ./firewall-lab ]; then')
        udp_prep = self.init_src.index('elif [ -f ./udp-check-lab ]; then')
        udp_exec = self.init_src.index('if [ "$udp_check_lab" = 1 ]; then\n    udp_run')
        first_member = self.init_src.index('check_member a b || fail first')
        self.assertLess(rec_prep, fw_prep)
        self.assertLess(fw_prep, udp_prep)
        self.assertLess(udp_exec, first_member)

        # C helper enforces PID-1 guest guard and fixed loopback/RFC5737 endpoints only.
        self.assertIn('sys_getppid() != 1', self.c_src)
        self.assertIn('/run/pwb/udp-check-lab', self.c_src)
        self.assertIn('127, 0, 0, 1', self.c_src)
        self.assertIn('192, 0, 2, 1', self.c_src)
        self.assertIn('SO_REUSEADDR', self.c_src)

    def test_udp_no_direct_target_and_udp_no_listeners_parsers(self):
        fn_target = self.lab_src[
            self.lab_src.index('udp_no_direct_target() {'):self.lab_src.index('udp_no_listeners() {')
        ]
        fn_none = self.lab_src[
            self.lab_src.index('udp_no_listeners() {'):self.lab_src.index('udp_stub_listening() {')
        ]
        fn_target = fn_target.replace('/proc/net/udp /proc/net/udp6', './udp ./udp6')
        fn_target = fn_target.replace('ip addr show', 'cat ./addrs')
        fn_none = fn_none.replace('/proc/net/tcp /proc/net/tcp6', './tcp ./tcp6')
        fn_none = fn_none.replace('/proc/net/udp /proc/net/udp6', './udp ./udp6')
        self.assertNotIn('/proc/', fn_target + fn_none)

        hdr = '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode\n'
        lo_tcp_listen = '  0: 0100007F:4DAC 00000000:0000 0A 0 0 0 0 0 100 1\n'
        lo_tcp_est = '  0: 0100007F:4DAC 0100007F:9999 01 0 0 0 0 0 100 1\n'
        udp_target = '  0: 010200C0:4BF3 00000000:0000 07 0 0 0 0 0 101 1\n'
        udp_any_port = '  0: 00000000:4BF3 00000000:0000 07 0 0 0 0 0 101 1\n'
        udp_other = '  0: 0100007F:1234 00000000:0000 07 0 0 0 0 0 102 1\n'

        for addrs, udp4, udp6, accepted in (
            ('inet 127.0.0.1/8\n', hdr, hdr, True),
            ('inet 127.0.0.1/8\n', hdr + udp_other, hdr, True),
            ('inet 192.0.2.1/32\n', hdr, hdr, False),
            ('inet 127.0.0.1/8\n', hdr + udp_target, hdr, False),
            ('inet 127.0.0.1/8\n', hdr + udp_any_port, hdr, False),
            ('inet 127.0.0.1/8\n', hdr, hdr + udp_target, False),
            ('inet 127.0.0.1/8\n', 'corrupt\n', hdr, False),
        ):
            (self.root / 'addrs').write_text(addrs)
            (self.root / 'udp').write_text(udp4)
            (self.root / 'udp6').write_text(udp6)
            proc = subprocess.run(
                ['/bin/sh', '-c', fn_target + '\nudp_no_direct_target\n'],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL,
                timeout=SHELL_FIXTURE_TIMEOUT, env={'PATH': '/usr/bin:/bin'},
            )
            self.assertEqual(proc.returncode == 0, accepted)
            self.assertEqual(proc.stdout + proc.stderr, b'')

        for tcp4, tcp6, udp4, udp6, accepted in (
            (hdr, hdr, hdr, hdr, True),
            (hdr + lo_tcp_est, hdr, hdr, hdr, True),
            (hdr + lo_tcp_listen, hdr, hdr, hdr, False),
            (hdr, hdr + lo_tcp_listen, hdr, hdr, False),
            (hdr, hdr, hdr + udp_other, hdr, False),
            (hdr, hdr, hdr, hdr + udp_other, False),
        ):
            (self.root / 'tcp').write_text(tcp4)
            (self.root / 'tcp6').write_text(tcp6)
            (self.root / 'udp').write_text(udp4)
            (self.root / 'udp6').write_text(udp6)
            proc = subprocess.run(
                ['/bin/sh', '-c', fn_none + '\nudp_no_listeners\n'],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL,
                timeout=SHELL_FIXTURE_TIMEOUT, env={'PATH': '/usr/bin:/bin'},
            )
            self.assertEqual(proc.returncode == 0, accepted)
            self.assertEqual(proc.stdout + proc.stderr, b'')

    def test_meter_parsers_reject_missing_non_numeric_and_multiline_files(self):
        meters = self.lab_src[
            self.lab_src.index('udp_read_client_meter() {'):self.lab_src.index('udp_prepare() {')
        ]
        for fn, valid, bad_list in (
            (
                'udp_read_client_meter',
                '20 20 1 1\n',
                ['', '20 20 1\n', '20 20 1 1 0\n', '20 20 1 x\n', '20 20 1 1\n20 20 1 1\n'],
            ),
            (
                'udp_read_stub_meter',
                '1 55 14 0 20 20 30 30 1 1\n',
                ['', '1 55 14 0 20 20 30 30 1\n', '1 55 14 0 20 20 30 30 1 1 0\n', '1 55 x 0 20 20 30 30 1 1\n'],
            ),
        ):
            (self.root / 'meter').write_text(valid)
            ok = subprocess.run(
                ['/bin/sh', '-c', f'{meters}\n{fn} meter\n'],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL,
                timeout=SHELL_FIXTURE_TIMEOUT, env={'PATH': '/usr/bin:/bin'},
            )
            self.assertEqual(ok.returncode, 0)
            for bad in bad_list:
                (self.root / 'meter').write_text(bad)
                fail_proc = subprocess.run(
                    ['/bin/sh', '-c', f'{meters}\n{fn} meter\n'],
                    cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL,
                    timeout=SHELL_FIXTURE_TIMEOUT, env={'PATH': '/usr/bin:/bin'},
                )
                self.assertNotEqual(fail_proc.returncode, 0)
