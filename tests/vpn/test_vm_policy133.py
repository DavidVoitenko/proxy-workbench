"""Device policy export and guest evidence. No guest program is executed here."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import NONCE, PREFIX, capture, console
from tests.vpn.test_vm_socks131 import SOCKS, prepare


POLICY = (
    b'arch aarch64', b'kernel 7.3.9-PRIVATE-virt', b'offline 1', b'tun_dev 1',
    b'experiment tun_device_policy', b'baseline_routes captured', b'baseline_dns captured',
    b'baseline_fds 4', b'baseline_listeners none', b'baseline_procs clean', b'baseline_direct unreachable',
    b'upstream_watch ready', b'pid_start 43702', b'if_start 107', b'controller_start verified', b'auth 401',
    b'rx_start 48', b'tx_start 48', b'rx_aliases 304', b'tx_aliases 256', b'policy_aliases 3',
    b'rx_before_start 304', b'tx_before_start 256', b'rx_a 578', b'tx_a 644', b'marker_before matched',
    b'atyp_before domain', b'if_after_before 107', b'pid_after_before 43702', b'controller_before verified',
    b'rx_explicit_start 578', b'tx_explicit_start 644', b'rx_explicit_end 742', b'tx_explicit_end 983',
    b'policy_explicit rejected', b'payload_explicit 0',
    b'rx_default_start 742', b'tx_default_start 983', b'rx_default_end 906', b'tx_default_end 1330',
    b'policy_default rejected', b'payload_default 0',
    b'rx_provider 906', b'tx_provider 1330', b'rx_b 1180', b'tx_b 1718', b'marker_restore matched',
    b'atyp_restore domain', b'if_after_restore 107', b'pid_after_restore 43702', b'controller_restore verified',
    b'upstream_queries 0', b'direct_deliveries 0', b'core_exit clean', b'tun_removed 1',
    b'procs_after clean', b'listeners_after none', b'routes_restored 1', b'dns_restored 1',
    b'fds_after 4', b'direct_after unreachable', b'cleanup 1', b'done 1',
)


def reload_records():
    for line in POLICY:
        if line.startswith(b'experiment '):
            line = b'experiment tun_device_policy_reload'
        if line == b'rx_explicit_start 578':
            yield b'unauthorized_reload rejected'
        if line == b'upstream_queries 0':
            yield from (
                b'authorized_reload applied', b'if_after_switched 107', b'pid_after_switched 43702',
                b'controller_switched verified', b'rx_renew_start 1180', b'tx_renew_start 1718',
                b'rx_renew_end 1436', b'tx_renew_end 1926', b'renewed_aliases 3',
                b'rx_former_start 1436', b'tx_former_start 1926', b'rx_former_end 1600', b'tx_former_end 2267',
                b'policy_former rejected', b'payload_former 0',
                b'rx_unlisted_start 1600', b'tx_unlisted_start 2267', b'rx_unlisted_end 1764', b'tx_unlisted_end 2614',
                b'policy_unlisted rejected', b'payload_unlisted 0',
                b'rx_reverse_start 1764', b'tx_reverse_start 2614', b'rx_c 2038', b'tx_c 3000',
                b'marker_reversed matched', b'atyp_reversed domain', b'if_after_reversed 107',
                b'pid_after_reversed 43702', b'controller_reversed verified', b'selected_exit unchanged',
            )
        yield line


RELOAD = tuple(reload_records())


class PolicyCheckTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def test_entire_export_is_preserved_in_guest(self):
        password = 'b' * 32
        files = prepare.policy_check_files('a' * 32, password)
        guest = json.loads(files['config.json'])
        owner = parse_exit(f'socks5h://fixture:{password}@exit.pwb.invalid:19887', source=Source.OWNER_APPROVED)
        policy = dict(schema=1, rules=[dict(match='before.dns.pwb.invalid', action='allow'),
                                       dict(match='down.dns.pwb.invalid', action='block')])
        exported = json.loads(vpn_devices.render_clash(
            [owner], include_credentials=True, confirm=True, destination_policy=policy).to_bytes())
        self.assertEqual(exported, {k: guest[k] for k in exported})
        self.assertEqual(guest['rules'], ['NETWORK,UDP,REJECT', 'DOMAIN,before.dns.pwb.invalid,Personal',
                                          'DOMAIN,down.dns.pwb.invalid,REJECT', 'MATCH,REJECT'])
        self.assertNotIn('proxy-providers', guest)
        self.assertNotIn('provider-socks.json', files)
        self.assertFalse(guest['sniffer']['enable'] or guest['allow-lan'])
        self.assertEqual(guest['hosts'], {'exit.pwb.invalid': '127.0.0.1'})
        self.assertEqual(guest['dns']['nameserver'], ['udp://127.0.0.1:19888'])

    def test_modes_are_exclusive(self):
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, socks_check=True, policy_check=True)
        with self.assertRaisesRegex(ValueError, 'bool'):
            prepare.prepare(None, None, None, policy_check=1)
        self.assertFalse(console.verify_console(capture(POLICY), NONCE, socks_check=True)['experiment_complete'])
        self.assertFalse(console.verify_console(capture(SOCKS), NONCE, policy_check=True)['experiment_complete'])

    def test_redacted_cli_requires_matching_identity_and_cleanup(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        raw = capture(POLICY, b'\r\n')
        for status, contents in ((0, raw), (1, raw.replace(b'if_after_before 107', b'if_after_before 108')),
                                 (1, raw.replace(b'pid_after_restore 43702', b'pid_after_restore 10')),
                                 (2, raw + PREFIX + b'fail PRIVATE\n')):
            path.write_bytes(contents)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--policy-check', '--nonce', NONCE, str(path)]), status)
            report = json.loads(output.getvalue())
            self.assertIs(report['policy_check_verified'], status == 0)
            for marker in ('PRIVATE', '43702', NONCE, 'PWBTEST', '127.0.0.1', '.invalid', 'exit-'):
                self.assertNotIn(marker, output.getvalue())
            if status == 0:
                self.assertTrue(report['exact_domain_allowed'] and report['explicit_domain_rejected'])
                self.assertTrue(report['unlisted_subdomain_rejected'] and report['cleanup_confirmed'])
                self.assertEqual((report['markers_delivered'], report['domain_connects']), (2, 2))
                self.assertEqual((report['upstream_queries'], report['direct_deliveries']), (0, 0))

    def test_missing_traffic_timeout_or_wrong_verdict_cannot_pass(self):
        def reject(raw):
            self.assertFalse(console.verify_console(raw, NONCE, policy_check=True)['experiment_complete'])

        raw = capture(POLICY)
        reject(raw.replace(NONCE.encode(), b'0' * 32, 1))
        for index in range(len(POLICY)):
            reject(capture(POLICY[:index] + POLICY[index + 1:]))
            reject(capture(POLICY[:index + 1] + POLICY[index:]))
        for old, new in ((b'policy_explicit rejected', b'policy_explicit timeout'),
                         (b'policy_default rejected', b'policy_default allowed'),
                         (b'policy_aliases 3', b'policy_aliases 2'),
                         (b'payload_default 0', b'payload_default 1'),
                         (b'tx_explicit_end 983', b'tx_explicit_end 644'),
                         (b'tx_default_end 1330', b'tx_default_end 984'),
                         (b'rx_aliases 304', b'rx_aliases 303'),
                         (b'direct_deliveries 0', b'direct_deliveries 1'),
                         (b'upstream_queries 0', b'upstream_queries 1'),
                         (b'marker_restore matched', b'marker_restore absent')):
            reject(raw.replace(old, new))

    def test_reload_uses_two_confirmed_exports_without_changing_the_account(self):
        with patch.object(vpn_devices, 'render_clash', wraps=vpn_devices.render_clash) as render:
            files = prepare.policy_check_files('a' * 32, 'b' * 32, reload=True)
        self.assertEqual(render.call_count, 2)
        original, reverse = [json.loads(files[name]) for name in ('config.json', 'reverse.json')]
        self.assertEqual(original, dict(reverse, rules=original['rules']))
        self.assertEqual(reverse['rules'], ['NETWORK,UDP,REJECT', 'DOMAIN,down.dns.pwb.invalid,Personal',
                                            'DOMAIN,before.dns.pwb.invalid,REJECT', 'MATCH,REJECT'])
        for call, actual in zip(render.call_args_list, (original, reverse), strict=True):
            owner, = call.args[0]
            self.assertIs(owner.source, Source.OWNER_APPROVED)
            self.assertIs(call.kwargs['confirm'], True)
            self.assertIs(call.kwargs['include_credentials'], True)
            exported = json.loads(vpn_devices.render_clash(*call.args, **call.kwargs).to_bytes())
            self.assertEqual(exported, {name: actual[name] for name in exported})
            with self.assertRaisesRegex(VpnError, 'confirmation_required'):
                vpn_devices.render_clash(*call.args, **dict(call.kwargs, confirm=False))
        self.assertEqual(bytes.fromhex(files['socks-connect-reverse'].decode()),
                         b'\x05\x01\x00\x03\x14down.dns.pwb.invalid\x00\x50')
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, policy_check=True, policy_reload=True)

    def test_verified_reload_requires_new_denials_delivery_and_continuity(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        raw = capture(RELOAD)
        for status, contents in ((0, raw), (1, raw.replace(b'if_after_switched 107', b'if_after_switched 108')),
                                 (1, raw.replace(b'pid_after_reversed 43702', b'pid_after_reversed 11')),
                                 (2, capture(POLICY))):
            path.write_bytes(contents)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--policy-reload', '--nonce', NONCE, str(path)]), status)
            report = json.loads(output.getvalue())
            self.assertIs(report['policy_reload_verified'], status == 0)
            for marker in ('PRIVATE', '43702', NONCE, 'PWBTEST', '127.0.0.1', '.invalid', 'exit-'):
                self.assertNotIn(marker, output.getvalue())
            if status == 0:
                self.assertTrue(report['new_connections_only'])
                self.assertTrue(report['former_allow_rejected'] and report['former_block_allowed'])
                self.assertTrue(report['selected_exit_unchanged'] and report['unauthorized_reload_rejected'])
                self.assertEqual((report['markers_delivered'], report['domain_connects']), (3, 3))
                self.assertEqual((report['explicit_rejections'], report['default_rejections']), (2, 2))
                self.assertEqual((report['guest_tun_rx_bytes'], report['guest_tun_tx_bytes']), (1990, 2952))
        self.assertFalse(console.verify_console(raw, NONCE, policy_check=True)['experiment_complete'])
        for old, new in ((b'authorized_reload applied', b'authorized_reload failed'),
                         (b'unauthorized_reload rejected', b'unauthorized_reload applied'),
                         (b'selected_exit unchanged', b'selected_exit changed'),
                         (b'renewed_aliases 3', b'renewed_aliases 2'),
                         (b'policy_former rejected', b'policy_former allowed'),
                         (b'policy_unlisted rejected', b'policy_unlisted timeout'),
                         (b'payload_former 0', b'payload_former 1'),
                         (b'tx_former_end 2267', b'tx_former_end 1927'),
                         (b'rx_unlisted_end 1764', b'rx_unlisted_end 1600'),
                         (b'rx_c 2038', b'rx_c 1765'),
                         (b'marker_reversed matched', b'marker_reversed absent')):
            changed = raw.replace(PREFIX + old, PREFIX + new)
            self.assertFalse(console.verify_console(changed, NONCE, policy_reload=True)['experiment_complete'])
