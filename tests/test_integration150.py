"""Public entry points and shell completion for the integrated local tools."""
from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry, allowlist_from_usage, completion, i18n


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
                for word in ('asset-catalog', 'quick-find', '--cached-only', phrase):
                    self.assertIn(word, help_text)
        for action, option in (('create', '--key-stdin'), ('verify', '--directory'), ('fetch', '--mirror')):
            self.assertIn(option, self.help_text('asset-catalog', action))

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
        self.assertTrue({'--connect-nm', '--disconnect-nm'}.issubset(values))

    def test_completion_keeps_values_in_their_parser_scope(self):
        _, table = completion._grammar(dict(profiles=['Fast'], collections=['Public'], pools=['Europe']))
        self.assertEqual(table['after/asset-catalog'], ['create', 'fetch', 'verify'])
        self.assertEqual(table['value/asset-catalog/create/--asset'], ['filter', 'geodata', 'profile'])
        self.assertTrue({'--cached-only', '--min-valid-seconds', '--resume'}.issubset(table['flags/quick-find']))
        for command in ('quick-find', 'source-sample', 'proxy-pool'):
            self.assertEqual(table[f'value/{command}/--collection'], ['Public'])
            self.assertEqual(table[f'value/{command}/--profile'], ['Fast'])
        self.assertEqual(table['value/quick-find/--profile-id'], ['Fast'])
        for action in ('preview', 'issue'):
            self.assertEqual(table[f'value/team-access/{action}/--pool'], ['Europe'])
        self.assertNotIn('Fast', table['value/network-lab/--profile'])
        self.assertNotIn('value/family-kit/create/--profile', table)
