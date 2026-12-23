"""Offline inspection of guest gate inputs and receipts. No guest program runs here."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import NONCE, PREFIX, capture, console
from tests.vpn.test_vm_socks131 import prepare


SERVICE = (
    b'arch aarch64', b'kernel 7.3.9-PRIVATE-virt', b'offline 1', b'tun_dev 1',
    b'experiment tun_service', b'baseline_routes captured', b'baseline_dns captured',
    b'baseline_fds 4', b'baseline_listeners none', b'baseline_procs clean', b'baseline_direct unreachable',
    b'pinned_profiles 2', b'pid_start 43702', b'if_start 107', b'controller_start verified', b'auth 401',
    b'start active', b'status_first active', b'rx_start 48', b'tx_start 48', b'rx_a 322', b'tx_a 423',
    b'marker_first matched', b'if_after_apply 107', b'pid_after_apply 43702',
    b'controller_apply verified', b'apply active', b'status_second active',
    b'rx_provider 322', b'tx_provider 423', b'rx_b 596', b'tx_b 798', b'marker_second matched',
    b'if_after_final 107', b'pid_after_final 43702', b'controller_final verified',
    b'stop confirmed', b'status_final stopped', b'client_uid 1200', b'other_uid denied',
    b'invalid_opcode denied', b'stale_start denied', b'replay denied', b'stale_apply denied',
    b'direct_deliveries 0', b'core_exit clean', b'tun_removed 1', b'procs_after clean',
    b'listeners_after none', b'routes_restored 1', b'dns_restored 1',
    b'fds_after 4', b'direct_after unreachable', b'cleanup 1', b'done 1',
)


class ServiceTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def test_only_two_prepared_snapshots_and_revision_includes_credentials(self):
        files = prepare.service_files('a' * 32, 'b' * 32, b'guest-core')
        revisions = files['profile-revisions']
        self.assertEqual(len(revisions), 128)
        self.assertNotEqual(revisions[:64], revisions[64:])
        self.assertEqual({name for name in files if name.endswith('.json')}, {'config.json', 'switched.json'})
        for n, name in enumerate(('config.json', 'switched.json')):
            raw = files[name]
            self.assertEqual(revisions[n * 64:(n + 1) * 64], hashlib.sha256(raw).hexdigest().encode())
            doc = json.loads(raw)
            self.assertFalse(doc['allow-lan'] or doc['dns']['enable'])
            self.assertEqual(doc['external-controller'], '127.0.0.1:0')
            self.assertEqual(doc['rules'][-1], 'MATCH,REJECT')
            self.assertFalse(any('DIRECT' in rule for rule in doc['rules']))
            self.assertNotIn('proxy-providers', doc)
            row, = doc['proxies']
            self.assertEqual((row['server'], row['port']), ('127.0.0.1', 19881+n))
            self.assertEqual(doc['proxy-groups'][0]['proxies'], [row['name']])
        changed = prepare.service_files('a' * 32, 'c' * 32, b'guest-core')['profile-revisions']
        self.assertNotEqual(changed[:64], revisions[:64])
        self.assertNotEqual(changed[64:], revisions[64:])
        pinned = {name: digest for digest, name in (entry.split() for entry in files['service-pins'].decode().splitlines())}
        self.assertEqual(pinned['core'], hashlib.sha256(b'guest-core').hexdigest())
        for name in ('config.json', 'switched.json', 'profile-revisions'):
            self.assertEqual(hashlib.sha256(files[name]).hexdigest(), pinned[name])
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, service_check=True, process_check=True)

    def test_cli_requires_uninterrupted_apply_and_redacts_identifiers(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        raw = capture(SERVICE, b'\r\n')
        for status, data in ((0, raw), (1, raw.replace(b'if_after_apply 107', b'if_after_apply 108')),
                             (1, raw.replace(b'pid_after_final 43702', b'pid_after_final 2')),
                             (2, raw + PREFIX + b'fail PRIVATE\n')):
            path.write_bytes(data)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--service-check', '--nonce', NONCE, str(path)]), status)
            report = json.loads(output.getvalue())
            self.assertIs(report['service_check_verified'], status == 0)
            for marker in ('PRIVATE', NONCE, '43702', '127.0.0.1', 'PWBTEST', '/run/pwb', 'config.json'):
                self.assertNotIn(marker, output.getvalue())
            if status == 0:
                self.assertEqual(report['commands'], ['start', 'status', 'apply', 'status', 'stop', 'status'])
                self.assertEqual(report['guest_client_uid'], 1200)
                self.assertEqual(report['final_status'], 'stopped')
                self.assertEqual(report['markers_delivered'], 2)
                self.assertEqual((report['guest_tun_rx_bytes'], report['guest_tun_tx_bytes']), (548, 750))
                self.assertTrue(report['cleanup_confirmed'])

    def test_incomplete_admission_delivery_or_cleanup_fails(self):
        def reject(raw):
            self.assertFalse(console.verify_console(raw, NONCE, service_check=True)['experiment_complete'])

        raw = capture(SERVICE)
        reject(capture())
        reject(raw.replace(NONCE.encode(), b'0' * 32, 1))
        for i in range(len(SERVICE)):
            reject(capture(SERVICE[:i] + SERVICE[i + 1:]))
            reject(capture(SERVICE[:i + 1] + SERVICE[i:]))
            if i:
                swapped = list(SERVICE)
                swapped[i-1], swapped[i] = swapped[i], swapped[i-1]
                reject(capture(swapped))
        for old, new in ((b'client_uid 1200', b'client_uid 0'), (b'other_uid denied', b'other_uid accepted'),
                         (b'stale_start denied', b'stale_start applied'), (b'replay denied', b'replay accepted'),
                         (b'stale_apply denied', b'stale_apply accepted'), (b'invalid_opcode denied', b'invalid_opcode accepted'),
                         (b'tx_b 798', b'tx_b 424'), (b'marker_first matched', b'marker_first absent'),
                         (b'status_final stopped', b'status_final active'), (b'direct_deliveries 0', b'direct_deliveries 1'),
                         (b'fds_after 4', b'fds_after 7'), (b'dns_restored 1', b'dns_restored 0')):
            reject(raw.replace(old, new))
