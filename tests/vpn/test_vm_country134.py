"""NIC-less guest route evidence. Guest files are data only in these tests."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.exits import Source, VpnError
from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import NONCE, PREFIX, capture, console
from tests.vpn.test_vm_socks131 import SOCKS, prepare


COUNTRY = (
    b'arch aarch64', b'kernel 7.3.9-PRIVATE-virt', b'offline 1', b'tun_dev 1',
    b'experiment tun_country_routes', b'baseline_routes captured', b'baseline_dns captured',
    b'baseline_fds 4', b'baseline_listeners none', b'baseline_procs clean', b'baseline_direct unreachable',
    b'upstream_watch ready', b'pid_start 43702', b'if_start 107', b'controller_start verified', b'auth 401',
    b'rx_start 48', b'tx_start 48', b'rx_aliases 304', b'tx_aliases 256', b'country_aliases 3',
    b'distinct_responders ready', b'rx_default_start 304', b'tx_default_start 256',
    b'rx_default_end 468', b'tx_default_end 603', b'policy_default rejected', b'payload_default 0',
    b'rx_de_start 468', b'tx_de_start 603', b'rx_de_partial 697', b'tx_de_partial 887', b'de_first_bytes 7',
    b'rx_fr_start 697', b'tx_fr_start 887', b'rx_fr_end 985', b'tx_fr_end 1273', b'fr_body_bytes 14',
    b'fr_listener closed', b'rx_lost_start 985', b'tx_lost_start 1273', b'rx_lost_end 1197', b'tx_lost_end 1655',
    b'fr_retry refused', b'fr_retry_bytes 0', b'de_connection same', b'rx_de_resume 1197', b'tx_de_resume 1655',
    b'rx_de_end 1400', b'tx_de_end 1800', b'de_final_bytes 7',
    b'if_after_final 107', b'pid_after_final 43702', b'controller_final verified',
    b'upstream_queries 0', b'direct_deliveries 0', b'core_exit clean', b'tun_removed 1',
    b'procs_after clean', b'listeners_after none', b'routes_restored 1', b'dns_restored 1',
    b'fds_after 4', b'direct_after unreachable', b'cleanup 1', b'done 1',
)


class CountryRenderTests(unittest.TestCase):
    def test_exact_confirmed_device_export_and_independent_credentials(self):
        from proxy_workbench.vpn import country_routes as vpn_country_routes
        with offline_network() as problems, patch.object(vpn_country_routes, 'render',
                                                          wraps=vpn_country_routes.render) as render:
            files = prepare.country_check_files('a' * 32, 'b' * 32)
        self.assertFalse(problems)
        render.assert_called_once()
        (kind, exits, pairs), flags = render.call_args
        self.assertEqual(flags, {'include_credentials': True, 'confirm': True})
        self.assertTrue(all(e.source is Source.OWNER_APPROVED for e in exits))
        self.assertEqual(kind, 'clash')
        self.assertEqual(len(exits), 2)
        fr, de = exits
        self.assertEqual(pairs, [('before.dns.pwb.invalid', de.id), ('down.dns.pwb.invalid', fr.id)])
        self.assertNotEqual(de.id, fr.id)
        self.assertNotEqual(files['auth-good'], files['auth-fr'])
        guest = json.loads(files['config.json'])
        profile = json.loads(vpn_country_routes.render(kind, exits, pairs, **flags).to_bytes())
        self.assertEqual(profile, {key: guest[key] for key in profile})
        self.assertEqual(guest['rules'], ['NETWORK,UDP,REJECT', f'DOMAIN,before.dns.pwb.invalid,exit-{de.id}',
                                          f'DOMAIN,down.dns.pwb.invalid,exit-{fr.id}', 'MATCH,REJECT'])
        self.assertEqual(set(guest['hosts'].values()), {'127.0.0.1'})
        self.assertNotIn('proxy-groups', guest)
        with self.assertRaisesRegex(VpnError, 'confirmation_required'):
            vpn_country_routes.render(kind, exits, pairs, include_credentials=True)


class CountryReceiptTests(unittest.TestCase):
    def test_cli_and_synthetic_balance(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        raw = capture(COUNTRY)
        for status, data in ((0, raw), (1, raw.replace(b'if_after_final 107', b'if_after_final 108')),
                             (2, raw + PREFIX + b'fail PRIVATE\n')):
            path.write_bytes(data)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--country-check', '--nonce', NONCE, str(path)]), status)
            report = json.loads(output.getvalue())
            self.assertIs(report['country_check_verified'], status == 0)
            for marker in ('PRIVATE', '43702', NONCE, 'PWBTEST', '127.0.0.1', '.invalid', 'exit-'):
                self.assertNotIn(marker, output.getvalue())
            if status == 0:
                self.assertFalse(report['geolocation_verified'])
                self.assertEqual(report['exit_body_bytes'], {'DE': 14, 'FR': 14})
                self.assertTrue(report['first_stream_survived'] and report['unmapped_rejected'])
                self.assertEqual(report['second_exit_retry'], 'connection_refused')
                self.assertEqual(report['direct_deliveries'], 0)

    def test_missing_or_inconsistent_outcomes_are_refused(self):
        def reject(raw):
            self.assertFalse(console.verify_console(raw, NONCE, country_check=True)['experiment_complete'])

        raw = capture(COUNTRY)
        reject(capture(SOCKS))
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, policy_check=True, country_check=True)
        for index in range(len(COUNTRY)):
            reject(capture(COUNTRY[:index] + COUNTRY[index + 1:]))
            reject(capture(COUNTRY[:index + 1] + COUNTRY[index:]))
        for old, new in ((b'policy_default rejected', b'policy_default timeout'),
                         (b'fr_retry refused', b'fr_retry timeout'), (b'de_connection same', b'de_connection new'),
                         (b'fr_retry_bytes 0', b'fr_retry_bytes 1'), (b'fr_body_bytes 14', b'fr_body_bytes 7'),
                         (b'rx_de_end 1400', b'rx_de_end 1198'), (b'tx_fr_end 1273', b'tx_fr_end 888'),
                         (b'upstream_queries 0', b'upstream_queries 1'), (b'direct_deliveries 0', b'direct_deliveries 1')):
            reject(raw.replace(old, new))
