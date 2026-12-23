"""Public entry points and shell completion for the integrated local tools."""
from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.gateway.allowlist import from_usage as allowlist_from_usage
from proxy_workbench.cli import completion
from proxy_workbench.base import i18n


class IntegratedCommands(unittest.TestCase):
    def help_text(self, *args):
        output = StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as stopped:
            entry.main([*args, '--help'])
        self.assertEqual(stopped.exception.code, 0)
        return output.getvalue()

    def test_root_help_and_asset_subcommands(self):
        for language, phrase in (('ru', 'без активации'), ('en', 'without activating')):
            with self.subTest(language=language), patch.object(i18n, 'LANG', language):
                help_text = self.help_text()
                for word in ('asset-catalog', 'quick-find', 'har-export', '--cached-only', phrase):
                    self.assertIn(word, help_text)
        for action, option in (('create', '--key-stdin'), ('verify', '--directory'), ('fetch', '--mirror')):
            self.assertIn(option, self.help_text('asset-catalog', action))

    def test_saved_data_commands_share_their_flags_with_shell_completion(self):
        _, table = completion._grammar({})
        for command, options in [
            ('mcp-status', ('--init-budget', '--budget-file', '--budget-status')),
            ('redirect-report', ('--domain', '--input', '--max-steps')),
            ('har-export', ('--input', '--output', '--after', '--after-output')),
            ('har-compare', ('--domain', '--before', '--after')),
            ('provider-allowlist', ('--watch-ip', '--watch-state')),
            ('source-sample', ('--resume', '--confirm')),
            ('update-preflight', ('--create-recovery', '--verify-recovery', '--restore-recovery')),
            ('export-events', ('--collect', '--inbox')),
            ('pac-review', ('--urls-file', '--previous-pac')),
            ('network-lab', ('--compare-check', '--profile')),
        ]:
            with self.subTest(command=command):
                help_text = self.help_text(command)
                self.assertIn(command, table['root'])
                for option in options:
                    self.assertIn(option, help_text)
                    self.assertIn(option, table['flags/' + command])

    def test_proof_arguments_are_local_to_their_release_action(self):
        _, table = completion._grammar({})
        self.assertEqual(table['after/verify-release'], ['check', 'inventory', 'save'])
        inventory = table['flags/verify-release/inventory']
        self.assertTrue({'--all', '--github', '--metadata', '--json'}.issubset(inventory))
        self.assertNotIn('--proof', inventory)
        self.assertIn('--github', self.help_text('verify-release', 'inventory'))
        for action in ('save', 'check'):
            flags = table['flags/verify-release/' + action]
            self.assertTrue({'--commit', '--proof', '--json'}.issubset(flags))
            self.assertEqual('--proof-sha256' in flags, action == 'check')
            self.assertEqual('--file' in flags, action == 'check')
            self.assertNotIn('--all', flags)
            self.assertIn('--proof', self.help_text('verify-release', action))
        self.assertNotIn('--proof', table['flags/verify-release'])

    def test_agent_budget_status_is_local_and_non_consuming(self):
        import json
        from pathlib import Path
        import tempfile
        from proxy_workbench.integrations.mcp import budget as mcp_budget

        with tempfile.TemporaryDirectory() as folder:
            f = Path(folder) / 'quota.sqlite3'
            root = ['mcp-status']
            self.assertEqual(entry.main([*root, '--init-budget', str(f), '--per-minute', '2', '--max-bytes', '50']), 0)
            budget = mcp_budget.Budget(f)
            self.assertTrue(budget.request())
            self.assertEqual(budget.reserve(20), 20)
            initial = f.read_bytes()
            for _ in range(2):
                out = StringIO()
                with redirect_stdout(out):
                    self.assertEqual(entry.main([*root, '--budget-status', str(f)]), 0)
                self.assertEqual(json.loads(out.getvalue()), dict(per_minute=2, requests_left=1,
                                                                  max_bytes=50, bytes_left=30, available=True))
            self.assertEqual(f.read_bytes(), initial)
            self.assertEqual(budget.reserve(30), 30)
            self.assertFalse(budget.status()['available'])

    def test_group_actions_have_distinct_flags_and_approved_ids_only(self):
        group = '0123456789abcdef'
        values, table = completion._grammar({'groups': ['Office', group]})
        actions = ['apply', 'plan', 'rollback', 'rollback-plan', 'run']
        self.assertEqual(table['after/allowlist-from-usage'], actions)
        for action in actions:
            path = 'allowlist-from-usage/' + action
            parser = allowlist_from_usage._parser(action)
            self.assertEqual(set(table['flags/' + path]), set(parser._option_string_actions))
            self.assertEqual(table[f'value/{path}/--group'], [group])
            self.assertNotIn('--output', table['flags/' + path])
        run_flags = set(table['flags/allowlist-from-usage/run'])
        self.assertTrue({'--allow', '--timeout', '--max-bytes'} <= run_flags)
        self.assertFalse({'--input', '--approve-policy', '--confirm'} & run_flags)
        self.assertIn('--output', table['flags/allowlist-from-usage'])
        for action in ('from-pac', 'restore'):
            self.assertIn(action, table['after/route-policy'])
            self.assertEqual(table[f'value/route-policy/{action}/--group'], [group])
        for option in ('--public-dns', '--strict-linux', '--connection-timeout', '--max-connection-bytes'):
            self.assertIn(option, table['flags/allowlist-from-usage/run'])
        self.assertIn('--budget-tool', table['flags/mcp-status'])
        self.assertIn('--revision', table['flags/proxybroker/serve'])
        self.assertIn('--confirm-mihomo-ca-sha256', table['flags/dns-lab/servers'])
        self.assertIn('--server-requirements', table['flags/device-bundle'])
        self.assertIn('--client-ca', table['flags/oci-cache/serve'])
        self.assertIn('--sync-ip', table['flags/provider-allowlist'])
        self.assertIn('--mirror', table['flags/region-presets/update'])
        self.assertIn('--enable-refresh', table['flags/router-profile'])
        self.assertIn('--fetch-version', table['flags/update-preflight'])
        self.assertIn('--server-data', table['flags/device-bundle'])
        self.assertIn('--record', table['flags/provider-replacement'])
        self.assertIn('--allow', table['flags/wireguard-port'])
        self.assertIn('--at', table['flags/wireguard-port'])
        self.assertNotIn('--wireguard-guard', table['root'])
        self.assertIn('--batch', table['flags/telegram-profile'])
        self.assertIn('--confirm', table['flags/route-policy/to-pac'])
        self.assertEqual(table['value/wireguard-port/--group'], [group])
        self.assertIn('--save-client-pair', table['flags/dns-lab/servers'])
        self.assertIn('--dns-profile', table['flags/proxybroker/serve'])
        self.assertIn('--docker-storage', table['flags/oci-cache/pull'])
        self.assertIn('--archive', table['flags/export-events'])
        self.assertIn('whatsapp-proxy', table['root'])
        self.assertEqual(table['after/whatsapp-proxy'], ['guide','plan','start','status','stop'])
        self.assertIn('--confirm', table['flags/whatsapp-proxy/start'])
        for action in ('pack', 'unpack'):
            self.assertIn('--allow', table[f'flags/oci-cache/{action}'])
        self.assertIn('--confirm-policy-sha256', self.help_text('route-policy', 'from-pac'))
        self.assertIn('--confirm-policy-sha256', table['flags/route-policy/import'])
        self.assertEqual(table['value/route-policy/dry-run/--group'], [group])
        self.assertTrue({'--connect-nm', '--disconnect-nm'}.issubset(values))

    def test_completion_keeps_values_in_their_parser_scope(self):
        _, table = completion._grammar(dict(profiles=['Fast'], collections=['Public'], pools=['Europe']))
        self.assertEqual(table['after/asset-catalog'], [
            'create', 'fetch', 'prepare', 'publishers', 'restore-geoip', 'restore-set', 'update-bundles',
            'update-core', 'update-set', 'verify'])
        self.assertNotIn('--public-key-file', table['flags/asset-catalog/publishers'])
        self.assertNotIn('--expect-desktop', table['flags/asset-catalog/verify'])
        self.assertIn('--desktop', table['flags/asset-catalog/prepare'])
        self.assertNotIn('--desktop', table['flags/asset-catalog/restore-set'])
        self.assertIn('--restore-sha256', table['flags/asset-catalog/restore-set'])
        for task, flags in {
            'watch-jobs': ('--match-checkpoint', '--resume-matches'),
            'telegram-profile': ('--mtproto-links', '--socks-links'),
            'owner-har': ('--remember-exit-ip', '--include-exit-ip', '--report-refused'),
            'ipv6-pair/site': ('--workers',),
            'device-bundle': ('--require-client-matrix',),
            'verify-release/check': ('--platform',),
            'ssh-port/check-saved': ('--exact', '--workers', '--quote'),
            'ssh-port/estimate': ('--quote',),
            'domain-blocklist/check': ('--signed-filter',),
            'domain-blocklist/policy': ('--signed-filter',),
            'domain-blocklist/dns-export': ('--signed-filter',),
            'asset-catalog/verify': ('--filter', '--select-filter'),
            'asset-catalog/publishers': ('--expect-assets', '--expect-desktop'),
            'ipv6-pair/export': ('--checkpoint',),
            'node-port': ('--from-check', '--add-conf'),
            'vpn-policy/linux-status': ('--wait-recovered',),
        }.items():
            with self.subTest(task=task):
                self.assertTrue(set(flags) <= set(table['flags/' + task]))
        self.assertEqual(table['value/ssh-port/check-saved/--workers'], ['1', '2'])
        self.assertIn('--check-mtproto', table['flags/telegram-profile'])
        self.assertIn('--max-latency-ms', table['flags/watch-jobs'])
        self.assertIn('--diagnostics', table['flags/owner-har'])
        self.assertEqual(table['value/asset-catalog/create/--asset'], [
            'check_bundle', 'filter', 'geodata', 'geoip', 'mihomo', 'profile', 'profile_bundle', 'source_bundle'])
        actions = {'update-bundles': '--select-bundles', 'update-core': '--install-core', 'update-set': '--apply-set'}
        for action, flag in actions.items():
            flags = table[f'flags/asset-catalog/{action}']
            self.assertEqual(set(actions.values()).intersection(flags), {flag})
            self.assertNotIn('--asset', flags)
        self.assertTrue({'--cached-only', '--min-valid-seconds', '--resume'}.issubset(table['flags/quick-find']))
        for command in ('quick-find', 'source-sample', 'proxy-pool'):
            self.assertEqual(table[f'value/{command}/--collection'], ['Public'])
            self.assertEqual(table[f'value/{command}/--profile'], ['Fast'])
        self.assertEqual(table['value/quick-find/--profile-id'], ['Fast'])
        for action in ('preview', 'issue'):
            self.assertEqual(table[f'value/team-access/{action}/--pool'], ['Europe'])
        self.assertNotIn('Fast', table['value/network-lab/--profile'])
        self.assertNotIn('value/family-kit/create/--profile', table)
