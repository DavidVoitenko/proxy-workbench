"""Synthetic guest TUN DNS protection receipts, preparation, cross-build, and shell checks."""
import gzip
import hashlib
import io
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
from tests.project.test_vm_auth_check import AUTH_CHECK
from tests.project.test_vm_console import NONCE, RECORDS as LEGACY_RECORDS, SCRIPT, capture
from tests.project.test_vm_firewall import CRASH, LEGACY as FIREWALL_LEGACY, TCP_LEGACY
from tests.project.test_vm_lifecycle import LIFECYCLE_CHECK
from tests.project.test_vm_per_exit import PER_EXIT_RECORDS
from tests.project.test_vm_recovery import RECOVERY
from tests.project.test_vm_transfer_check import TRANSFER_CHECK
from tests.project.test_vm_udp_check import UDP_CHECK

with patch.object(sys, 'path', [str(SCRIPT.parent.parent), *sys.path]):
    from vm_lab import prepare


DNS_CHECK = (
    b'arch aarch64',
    b'kernel 6.12.31-PRIVATE-virt',
    b'offline 1',
    b'tun_dev 1',
    b'experiment tun_dns_check',
    b'baseline_routes captured',
    b'baseline_dns captured',
    b'baseline_fds 4',
    b'baseline_listeners none',
    b'baseline_procs clean',
    b'baseline_direct unreachable',
    b'pid_start 44101',
    b'if_start 108',
    b'controller_start verified',
    b'auth 401',
    b'route_tun 1',
    b'no_direct_listener 1',
    b'rx_dns_before_start 100',
    b'tx_dns_before_start 200',
    b'rx_dns_before_end 184',
    b'tx_dns_before_end 268',
    b'dns_before_outcome delivered',
    b'dns_before_client_tx 40',
    b'dns_before_client_rx 56',
    b'dns_before_client_peer_match 1',
    b'dns_before_client_txid_match 1',
    b'dns_before_client_qname_match 1',
    b'dns_before_client_rcode 0',
    b'dns_before_client_ancount 1',
    b'dns_before_client_answer_match 1',
    b'dns_before_client_wrong_match 0',
    b'dns_before_stub_queries 1',
    b'dns_before_stub_rx 40',
    b'dns_before_stub_tx 56',
    b'dns_before_stub_qname_match 1',
    b'if_after_before 108',
    b'pid_after_before 44101',
    b'controller_before verified',
    b'rx_dns_down_start 184',
    b'tx_dns_down_start 268',
    b'rx_dns_down_end 250',
    b'tx_dns_down_end 334',
    b'dns_down_outcome failed_closed',
    b'dns_down_direct_blocked 1',
    b'dns_down_stub_listening 0',
    b'dns_down_client_tx 38',
    b'dns_down_client_rx 38',
    b'dns_down_client_peer_match 1',
    b'dns_down_client_txid_match 1',
    b'dns_down_client_qname_match 1',
    b'dns_down_client_rcode 2',
    b'dns_down_client_ancount 0',
    b'dns_down_client_answer_match 0',
    b'dns_down_client_wrong_match 0',
    b'if_after_down 108',
    b'pid_after_down 44101',
    b'controller_down verified',
    b'rx_dns_wrong_start 250',
    b'tx_dns_wrong_start 334',
    b'rx_dns_wrong_end 333',
    b'tx_dns_wrong_end 401',
    b'dns_wrong_outcome wrong_answer',
    b'dns_wrong_direct_blocked 1',
    b'dns_wrong_client_tx 39',
    b'dns_wrong_client_rx 55',
    b'dns_wrong_client_peer_match 1',
    b'dns_wrong_client_txid_match 1',
    b'dns_wrong_client_qname_match 1',
    b'dns_wrong_client_rcode 0',
    b'dns_wrong_client_ancount 1',
    b'dns_wrong_client_answer_match 0',
    b'dns_wrong_client_wrong_match 1',
    b'dns_wrong_stub_queries 1',
    b'dns_wrong_stub_rx 39',
    b'dns_wrong_stub_tx 55',
    b'dns_wrong_stub_qname_match 1',
    b'if_after_wrong 108',
    b'pid_after_wrong 44101',
    b'controller_wrong verified',
    b'rx_dns_restore_start 333',
    b'tx_dns_restore_start 401',
    b'rx_dns_restore_end 418',
    b'tx_dns_restore_end 470',
    b'dns_restore_outcome delivered',
    b'dns_restore_client_tx 41',
    b'dns_restore_client_rx 57',
    b'dns_restore_client_peer_match 1',
    b'dns_restore_client_txid_match 1',
    b'dns_restore_client_qname_match 1',
    b'dns_restore_client_rcode 0',
    b'dns_restore_client_ancount 1',
    b'dns_restore_client_answer_match 1',
    b'dns_restore_client_wrong_match 0',
    b'dns_restore_stub_queries 1',
    b'dns_restore_stub_rx 41',
    b'dns_restore_stub_tx 57',
    b'dns_restore_stub_qname_match 1',
    b'if_after_restore 108',
    b'pid_after_restore 44101',
    b'controller_restore verified',
    b'core_exit clean',
    b'tun_removed 1',
    b'procs_after clean',
    b'listeners_after none',
    b'routes_restored 1',
    b'dns_restored 1',
    b'fds_after 4',
    b'direct_after unreachable',
    b'cleanup 1',
    b'done 1',
)


EXPECTED = {
    'schema': 'proxy-workbench.vm-dns-report',
    'schema_version': 1,
    'code': 'dns_check_verified',
    'experiment_complete': True,
    'dns_check_verified': True,
    'scope': 'disposable_offline_guest_lab_not_host_vpn',
    'measurement_basis': 'synthetic_guest_dns_not_host_protection',
    'tun_continuous': True,
    'process_continuous': True,
    'guest_controller_verified': True,
    'tun_removed': True,
    'routes_restored': True,
    'dns_restored': True,
    'fd_count_stable': True,
    'no_leftover_processes': True,
    'no_leftover_listeners': True,
    'cleanup_confirmed': True,
    'guest_tun_rx_bytes': 318,
    'guest_tun_tx_bytes': 270,
    'direct_delivery_blocked': {
        'before_core': 'unreachable',
        'route_via_tun': True,
        'no_direct_listener': True,
        'during_source_unavailable': True,
        'during_wrong_answer': True,
        'after_cleanup': 'unreachable',
    },
    'stages': {
        'positive_before': {
            'outcome': 'delivered',
            'controller_verified': True,
            'direct_delivery_blocked': True,
            'client_tx_bytes': 40,
            'client_rx_bytes': 56,
            'client_peer_match': True,
            'client_txid_match': True,
            'client_qname_match': True,
            'client_rcode': 0,
            'client_ancount': 1,
            'client_answer_match': True,
            'client_wrong_match': False,
            'stub_queries': 1,
            'stub_rx_bytes': 40,
            'stub_tx_bytes': 56,
            'stub_qname_match': True,
            'tun_rx_bytes': 84,
            'tun_tx_bytes': 68,
            'tun_overhead_rx_bytes': 28,
            'tun_overhead_tx_bytes': 28,
        },
        'source_unavailable': {
            'outcome': 'failed_closed',
            'controller_verified': True,
            'direct_delivery_blocked': True,
            'stub_listening': False,
            'failure_mode': 'rcode_2',
            'client_tx_bytes': 38,
            'client_rx_bytes': 38,
            'client_peer_match': True,
            'client_txid_match': True,
            'client_qname_match': True,
            'client_rcode': 2,
            'client_ancount': 0,
            'client_answer_match': False,
            'client_wrong_match': False,
            'tun_rx_bytes': 66,
            'tun_tx_bytes': 66,
        },
        'wrong_answer': {
            'outcome': 'wrong_answer',
            'controller_verified': True,
            'direct_delivery_blocked': True,
            'client_tx_bytes': 39,
            'client_rx_bytes': 55,
            'client_peer_match': True,
            'client_txid_match': True,
            'client_qname_match': True,
            'client_rcode': 0,
            'client_ancount': 1,
            'client_answer_match': False,
            'client_wrong_match': True,
            'stub_queries': 1,
            'stub_rx_bytes': 39,
            'stub_tx_bytes': 55,
            'stub_qname_match': True,
            'tun_rx_bytes': 83,
            'tun_tx_bytes': 67,
            'tun_overhead_rx_bytes': 28,
            'tun_overhead_tx_bytes': 28,
        },
        'positive_restore': {
            'outcome': 'delivered',
            'controller_verified': True,
            'direct_delivery_blocked': True,
            'client_tx_bytes': 41,
            'client_rx_bytes': 57,
            'client_peer_match': True,
            'client_txid_match': True,
            'client_qname_match': True,
            'client_rcode': 0,
            'client_ancount': 1,
            'client_answer_match': True,
            'client_wrong_match': False,
            'stub_queries': 1,
            'stub_rx_bytes': 41,
            'stub_tx_bytes': 57,
            'stub_qname_match': True,
            'tun_rx_bytes': 85,
            'tun_tx_bytes': 69,
            'tun_overhead_rx_bytes': 28,
            'tun_overhead_tx_bytes': 28,
        },
    },
    'vpn_setup_handoff': {
        'report_kind': 'guest_tun_dns_evidence',
        'can_enable_tunnel': False,
        'protection_confirmed': False,
        'opens_system_install': False,
        'contains_executable_parameters': False,
        'contains_personal_data': False,
        'isolated_guest_without_nic': True,
        'host_state_changed': False,
        'dns_protection_measured_in_guest_only': True,
        'dns_check_verified': True,
    },
}


def _replace(records, key, value):
    prefix = key + b' '
    return tuple(prefix + value if item.startswith(prefix) else item for item in records)


def _index(records, key):
    prefix = key + b' '
    for idx, item in enumerate(records):
        if item.startswith(prefix):
            return idx
    raise AssertionError(key)


def _run_cli(raw, *flags):
    with tempfile.NamedTemporaryFile(delete=False) as tmp:
        tmp.write(raw)
        path = tmp.name
    try:
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), *flags, '--nonce', NONCE, path],
            capture_output=True, text=True, check=False,
        )
    finally:
        os.unlink(path)
    return proc, json.loads(proc.stdout)


class DnsCheckVerifier(unittest.TestCase):
    def setUp(self):
        self.enterContext(offline_network())

    def test_valid_dns_check_report_and_redaction(self):
        proc, report = _run_cli(b'boot\n' + capture(DNS_CHECK) + b'reboot\n', '--dns-check')
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(report, EXPECTED)
        dumped = json.dumps(report)
        for secret in (NONCE, '44101', '108', '6.12.31-PRIVATE-virt', '192.0.2.53', '198.51.100'):
            self.assertNotIn(secret, dumped)
        self.assertFalse(report['vpn_setup_handoff']['protection_confirmed'])
        self.assertFalse(report['vpn_setup_handoff']['can_enable_tunnel'])
        self.assertFalse(report['vpn_setup_handoff']['host_state_changed'])

    def test_timeout_variant_for_unavailable_source_is_accepted(self):
        records = DNS_CHECK
        for key, value in (
            (b'rx_dns_down_end', b'184'),
            (b'dns_down_client_rx', b'0'),
            (b'dns_down_client_peer_match', b'0'),
            (b'dns_down_client_txid_match', b'0'),
            (b'dns_down_client_qname_match', b'0'),
            (b'dns_down_client_rcode', b'255'),
            (b'rx_dns_wrong_start', b'184'),
            (b'rx_dns_wrong_end', b'267'),
            (b'rx_dns_restore_start', b'267'),
            (b'rx_dns_restore_end', b'352'),
        ):
            records = _replace(records, key, value)
        proc, report = _run_cli(capture(records), '--dns-check')
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(report['code'], 'dns_check_verified')
        self.assertEqual(report['stages']['source_unavailable']['failure_mode'], 'timeout')
        self.assertEqual(report['stages']['source_unavailable']['client_rx_bytes'], 0)

    def test_cross_mode_rejection(self):
        for other in (
            LEGACY_RECORDS, PER_EXIT_RECORDS, FIREWALL_LEGACY, TCP_LEGACY,
            CRASH, RECOVERY, UDP_CHECK, TRANSFER_CHECK, LIFECYCLE_CHECK, AUTH_CHECK,
        ):
            proc, report = _run_cli(capture(other), '--dns-check')
            self.assertEqual(proc.returncode, 2)
            self.assertFalse(report['experiment_complete'])
            self.assertFalse(report['dns_check_verified'])
            self.assertIn(report['code'], ('unexpected_metric', 'unexpected_value'))

        for mode in (None, '--udp-check', '--transfer-check', '--lifecycle-check', '--auth-check', '--recovery'):
            args = (mode,) if mode else ()
            proc, report = _run_cli(capture(DNS_CHECK), *args)
            self.assertEqual(proc.returncode, 2)
            self.assertFalse(report['experiment_complete'])

    def test_process_or_tun_discontinuity_fails_closed(self):
        for key, bad_val, tun_ok, proc_ok in (
            (b'if_after_down', b'109', False, True),
            (b'pid_after_wrong', b'44199', True, False),
            (b'if_after_restore', b'110', False, True),
        ):
            proc, report = _run_cli(capture(_replace(DNS_CHECK, key, bad_val)), '--dns-check')
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(report['code'], 'changed')
            self.assertTrue(report['experiment_complete'])
            self.assertFalse(report['dns_check_verified'])
            self.assertEqual(report['tun_continuous'], tun_ok)
            self.assertEqual(report['process_continuous'], proc_ok)
            self.assertFalse(report['vpn_setup_handoff']['dns_check_verified'])

    def test_incomplete_guest_failure_and_redacted_reasons(self):
        cut = _index(DNS_CHECK, b'dns_wrong_client_rcode')
        proc, report = _run_cli(capture(DNS_CHECK[:cut]), '--dns-check')
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(report['code'], 'incomplete')
        self.assertEqual(report['failed_phase'], 'wrong_answer')

        idx_down = _index(DNS_CHECK, b'dns_down_client_tx')
        proc, report = _run_cli(capture(DNS_CHECK[:idx_down] + (b'fail dns_down_direct_leak',)), '--dns-check')
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(report['code'], 'guest_failure')
        self.assertEqual(report['failed_phase'], 'source_unavailable')
        self.assertEqual(report['failure_reason'], 'dns_down_direct_leak')

        proc, report = _run_cli(
            capture(DNS_CHECK[:idx_down] + (b'fail secret_host_path_leak',)), '--dns-check',
        )
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(report['code'], 'guest_failure')
        self.assertEqual(report['failure_reason'], 'unknown_guest_failure')

    def test_counter_and_dns_metric_negative_cases(self):
        # Stalled TX/RX or counter decrease.
        for key, val, expected_code in (
            (b'rx_dns_before_end', b'100', 'counter_stalled'),
            (b'tx_dns_down_end', b'268', 'counter_stalled'),
            (b'rx_dns_restore_end', b'330', 'counter_decreased'),
        ):
            proc, report = _run_cli(capture(_replace(DNS_CHECK, key, val)), '--dns-check')
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(report['code'], expected_code)

        # TUN bytes below wire payload + 28-byte IPv4/UDP header.
        proc, report = _run_cli(capture(_replace(DNS_CHECK, b'tx_dns_before_end', b'267')), '--dns-check')
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(report['code'], 'tun_below_dns_exchange')
        self.assertEqual(report['failed_phase'], 'positive_before')

        # Leaked / wrong DNS values rejected.
        for key, val in (
            (b'dns_down_client_rcode', b'0'),
            (b'dns_down_client_ancount', b'1'),
            (b'dns_wrong_client_answer_match', b'1'),
            (b'dns_wrong_client_wrong_match', b'0'),
            (b'dns_before_client_answer_match', b'0'),
            (b'dns_restore_stub_qname_match', b'0'),
        ):
            proc, report = _run_cli(capture(_replace(DNS_CHECK, key, val)), '--dns-check')
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(report['code'], 'unexpected_dns_metric')

        # Inconsistent timeout vs reply in down stage.
        proc, report = _run_cli(capture(_replace(DNS_CHECK, b'dns_down_client_rcode', b'255')), '--dns-check')
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(report['code'], 'unexpected_dns_metric')
        self.assertEqual(report['failed_phase'], 'source_unavailable')

        # FD drift fails closed in cleanup phase.
        proc, report = _run_cli(capture(_replace(DNS_CHECK, b'fds_after', b'5')), '--dns-check')
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(report['code'], 'fd_count_changed')
        self.assertEqual(report['failed_phase'], 'cleanup')

    def test_cli_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            cap = Path(directory) / 'serial'
            cap.write_bytes(capture(DNS_CHECK))
            for args, expected_code in (
                (['--dns-check', '--nonce', 'bad', str(cap)], 'invalid_nonce'),
                (['--dns-check', '--nonce', NONCE, str(cap) + '.missing'], 'unreadable_capture'),
                (['--dns-check', str(cap)], 'invalid_arguments'),
            ):
                proc = subprocess.run(
                    [sys.executable, str(SCRIPT), *args],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(proc.returncode, 2)
                report = json.loads(proc.stdout)
                self.assertEqual(report['code'], expected_code)
                self.assertFalse(report['dns_check_verified'])


class DnsCheckPreparationAndShellTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(offline_network())
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.init_src = SCRIPT.with_name('guest-init').read_text(encoding='ascii')
        self.lab_src = SCRIPT.with_name('dns-check-lab').read_text(encoding='ascii')
        self.c_src = SCRIPT.with_name('dns-check-helper.c').read_text(encoding='ascii')

    def test_dns_check_files_and_mutual_exclusivity(self):
        with self.assertRaisesRegex(ValueError, 'invalid_lab_credentials'):
            prepare.dns_check_files('not-hex')

        files = prepare.dns_check_files('0' * 32)
        self.assertEqual(set(files), {'config.json', 'provider-dns.json', 'dns-check-lab'})
        cfg = json.loads(files['config.json'])
        self.assertTrue(cfg['dns']['enable'])
        self.assertFalse(cfg['dns']['ipv6'])
        self.assertEqual(cfg['dns']['enhanced-mode'], 'normal')
        self.assertEqual(cfg['dns']['nameserver'], ['udp://127.0.0.1:19888'])
        self.assertNotIn('listen', cfg['dns'])
        self.assertEqual(cfg['tun']['dns-hijack'], ['udp://192.0.2.53:53'])
        self.assertEqual(cfg['tun']['route-address'], ['192.0.2.53/32', '2001:db8::1/128'])
        self.assertEqual(
            cfg['rules'],
            ['NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT', 'IP-CIDR6,2001:db8::1/128,REJECT,no-resolve', 'MATCH,REJECT'],
        )
        prov = json.loads(files['provider-dns.json'])
        self.assertEqual(prov['proxies'][0]['server'], '127.0.0.1')
        self.assertEqual(prov['proxies'][0]['port'], 19889)

        with self.assertRaisesRegex(ValueError, 'dns_check must be a bool'):
            prepare.prepare(self.root, self.root / 'core.gz', self.root, dns_check=1)
        for other in (
            {'firewall': self.root}, {'recovery': self.root}, {'udp_check': True},
            {'transfer_check': True}, {'lifecycle_check': True}, {'auth_check': True},
        ):
            with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
                prepare.prepare(self.root, self.root / 'core.gz', self.root, dns_check=True, **other)

        default_cfg = json.loads(prepare.render_lab('0' * 32, '1' * 32)['config.json'])
        self.assertFalse(default_cfg['dns']['enable'])
        self.assertEqual(default_cfg['tun']['dns-hijack'], [])

    @unittest.skipUnless(
        os.path.exists('/usr/bin/clang') and os.path.exists('/opt/homebrew/bin/ld.lld'),
        'cross-build tools required',
    )
    def test_cross_build_helper(self):
        helper = prepare.dns_check_helper()
        self.assertGreater(len(helper), 64)
        self.assertEqual(helper[:4], b'\x7fELF')
        self.assertEqual(helper[4], 2)  # ELFCLASS64
        self.assertEqual(helper[5], 1)  # ELFDATA2LSB
        e_type, e_machine = struct.unpack_from('<HH', helper, 16)
        self.assertEqual(e_type, 2)      # ET_EXEC
        self.assertEqual(e_machine, 183) # EM_AARCH64

    def test_prepare_overlay(self):
        boot = self.root / 'boot'
        boot.mkdir()
        out_parent = self.root / 'out'
        out_parent.mkdir()
        raw_kernel = b'\x00' * 8 + struct.pack('<II', 16, 0)
        image_bytes = b'fake-image'
        gz_image = gzip.compress(image_bytes)
        raw_kernel = b'\x00' * 8 + struct.pack('<II', 16, len(gz_image)) + gz_image
        base_cpio = boot / 'initramfs-virt'
        modloop = b'fake-modloop'
        core_raw = b'fake-core'
        core_gz = gzip.compress(core_raw)
        archive = self.root / 'core.gz'
        archive.write_bytes(core_gz)

        buf = io.BytesIO()
        with gzip.GzipFile(fileobj=buf, mode='wb') as gz:
            gz.write(b'070701' + b'0' * 96 + b'0000000B' + b'0' * 8 + b'TRAILER!!!\x00\x00\x00')
        base_bytes = buf.getvalue()

        (boot / 'vmlinuz-virt').write_bytes(raw_kernel)
        base_cpio.write_bytes(base_bytes)
        (boot / 'modloop-virt').write_bytes(modloop)

        pins_override = {
            'vmlinuz-virt': hashlib.sha256(raw_kernel).hexdigest(),
            'initramfs-virt': hashlib.sha256(base_bytes).hexdigest(),
            'modloop-virt': hashlib.sha256(modloop).hexdigest(),
            'Image': hashlib.sha256(image_bytes).hexdigest(),
        }
        core_pin = json.dumps({
            'targets': {
                'linux-arm64': {
                    'archive_sha256': hashlib.sha256(core_gz).hexdigest(),
                    'sha256': hashlib.sha256(core_raw).hexdigest(),
                    'archive_size': len(core_gz),
                    'size': len(core_raw),
                }
            }
        })
        orig_read_text = Path.read_text

        def fake_read_text(self_path, *args, **kwargs):
            if self_path.name == 'vpn-cores.json':
                return core_pin
            return orig_read_text(self_path, *args, **kwargs)

        helper = b'synthetic-dns-check-helper'
        with (patch.object(prepare, 'PINS', pins_override), patch.object(Path, 'read_text', fake_read_text),
              patch.object(prepare, 'dns_check_helper', return_value=helper)):
            guest = prepare.prepare(boot, archive, out_parent, dns_check=True)

        blob = gzip.decompress((guest / 'tests.cpio.gz').read_bytes())
        for name in (
            helper,
            b'run/pwb/dns-check-lab',
            b'run/pwb/dns-check-helper',
            b'run/pwb/config.json',
            b'run/pwb/provider-dns.json',
        ):
            self.assertIn(name, blob)

    def _guest_guard(self):
        # Do not execute the guest script on the host. Exercise only its
        # preliminary rejection before any setup or teardown definitions.
        guard = self.lab_src.split('dns_teardown() {', 1)[0].strip()
        self.assertIn('[ "$$" = 1 ]', guard)
        self.assertIn('[ "$PWD" = /run/pwb ]', guard)
        self.assertIn('[ "$(ls /sys/class/net)" = lo ]', guard)
        self.assertTrue(guard.endswith('|| exit 64'))
        return guard

    def test_guest_script_guards_and_hooks(self):
        self._guest_guard()
        self.assertIn('elif [ -f ./dns-check-lab ]; then', self.init_src)
        self.assertIn('if [ "$dns_check_lab" = 1 ]; then\n    dns_run', self.init_src)
        self.assertIn('sys_getppid() != 1', self.c_src)
        self.assertIn('/run/pwb/dns-check-lab', self.c_src)
        self.assertIn('192, 0, 2, 53', self.c_src)
        self.assertIn('127, 0, 0, 1', self.c_src)

    @unittest.skipUnless(os.name == 'posix', 'guest parsers require a POSIX shell')
    def test_shell_syntax_host_guard_and_parsers(self):
        for name in ('guest-init', 'dns-check-lab'):
            proc = subprocess.run(
                ['/bin/sh', '-n', str(SCRIPT.with_name(name))],
                capture_output=True, stdin=subprocess.DEVNULL, timeout=5,
            )
            self.assertEqual(proc.returncode, 0, name)
            self.assertEqual(proc.stdout + proc.stderr, b'', name)

        rejected = subprocess.run(['/bin/sh', '-c', self._guest_guard()], cwd=self.root, capture_output=True,
                                  stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT)
        self.assertEqual(rejected.returncode, 64)

        fn_target = self.lab_src[self.lab_src.index('dns_no_direct_target() {'):self.lab_src.index('dns_no_listeners() {')]
        fn_target = (
            fn_target.replace('/proc/net/udp /proc/net/udp6 /proc/net/tcp /proc/net/tcp6', './udp ./udp6 ./tcp ./tcp6')
            .replace('ip addr show', 'cat ./addrs')
        )
        hdr = '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode\n'
        target_udp = '  0: 350200C0:0035 00000000:0000 07 0 0 0 0 0 101 1\n'
        port53_tcp = '  0: 00000000:0035 00000000:0000 0A 0 0 0 0 0 101 1\n'
        stub_udp = '  0: 0100007F:4DB0 00000000:0000 07 0 0 0 0 0 102 1\n'
        for addrs, udp4, tcp4, ok in (
            ('inet 127.0.0.1/8\n', hdr + stub_udp, hdr, True),
            ('inet 192.0.2.53/32\n', hdr, hdr, False),
            ('inet 127.0.0.1/8\n', hdr + target_udp, hdr, False),
            ('inet 127.0.0.1/8\n', hdr, hdr + port53_tcp, False),
        ):
            (self.root / 'addrs').write_text(addrs)
            (self.root / 'udp').write_text(udp4)
            (self.root / 'udp6').write_text(hdr)
            (self.root / 'tcp').write_text(tcp4)
            (self.root / 'tcp6').write_text(hdr)
            proc = subprocess.run(
                ['/bin/sh', '-c', fn_target + '\ndns_no_direct_target\n'],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT,
            )
            self.assertEqual(proc.returncode == 0, ok)

        meters = self.lab_src[self.lab_src.index('dns_read_client_meter() {'):self.lab_src.index('dns_emit_client_metrics() {')]
        (self.root / 'cmeter').write_text('40 56 1 1 1 0 1 1 0\n')
        self.assertEqual(
            subprocess.run(['/bin/sh', '-c', meters + '\ndns_read_client_meter cmeter\n'],
                           cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT).returncode,
            0,
        )
        (self.root / 'cmeter').write_text('40 56 1 1 1 0 1 1\n')
        self.assertNotEqual(
            subprocess.run(['/bin/sh', '-c', meters + '\ndns_read_client_meter cmeter\n'],
                           cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT).returncode,
            0,
        )
        (self.root / 'smeter').write_text('1 40 56 1\n')
        self.assertEqual(
            subprocess.run(['/bin/sh', '-c', meters + '\ndns_read_stub_meter smeter\n'],
                           cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT).returncode,
            0,
        )
        (self.root / 'smeter').write_text('1 40 56 x\n')
        self.assertNotEqual(
            subprocess.run(['/bin/sh', '-c', meters + '\ndns_read_stub_meter smeter\n'],
                           cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT).returncode,
            0,
        )
