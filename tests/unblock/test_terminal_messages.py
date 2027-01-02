# SPDX-License-Identifier: GPL-3.0-only
"""The terminal explains a failure in words, names the next step and never sends to a command that does not exist."""
import contextlib
import io
import re
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.base import i18n
from proxy_workbench.cli import messages
from proxy_workbench.proxies.sources.catalog import USER_SOURCE_FORMATS
from proxy_workbench.unblock.service.jobs import ALIASES, CODES
from proxy_workbench.unblock.terminal import cli, commands, shared, texts


def said(code, reason=None, argv=('list',)):
    """What a person reads when the command ends with this failure."""
    def fails(args):
        raise shared.Failed(code, reason)
    out = io.StringIO()
    with mock.patch.dict(cli._COMMANDS, {argv[0]: fails}), contextlib.redirect_stderr(out):
        assert cli.main(list(argv)) == 1
    return out.getvalue()


class Messages(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(shared, 'tr', lambda ru, en: en))
        self.enterContext(mock.patch.object(commands, 'tr', lambda ru, en: en))

    def test_the_failures_people_meet_have_words_and_not_only_a_code(self):
        # These codes came out bare: `recovery_pending`, `file_exists`, `store_locked`.
        for code in '''file_exists file_unwritable invalid_operator invalid_option invalid_request job_missing recovery_pending unknown_client
                       download_failed invalid_config invalid_identity not_eligible storage_failed store_locked too_many_nodes transport_missing
                       core_crashed empty_file file_too_large no_bridges not_found public_network timeout too_many_domains too_many_ports
                       tor_not_running unsupported_amnezia unsupported_platform wg_not_conf vault_key_lost openssh_required
                       no_exit_in_country settings_changed administrator_required cloud_busy daily_limit_reached'''.split():
            with self.subTest(code=code):
                russian, english = texts.TEXT[code]
                self.assertRegex(russian, '[а-яё]')
                self.assertNotIn(code, english)
                self.assertGreater(len(english.split()), 3)
                self.assertTrue(code in CODES or code in ('unknown_client', 'invalid_operator', 'invalid_option', 'invalid_request'))

    def test_the_exact_cause_wins_over_the_wide_code(self):
        self.assertEqual(ALIASES['no_home_network'], 'port_map_failed')
        self.assertIn('not in a home network', said('port_map_failed', 'no_home_network'))
        self.assertNotIn('router', said('port_map_failed', 'no_home_network'))
        self.assertIn('router did not open', said('port_map_failed', 'router_refused'))
        self.assertIn('Update the application', said('storage_failed', 'store_newer'))
        self.assertNotIn('free space', said('storage_failed', 'store_newer'))
        sudo_text = said('ssh_auth_failed', 'sudo_without_password_required')
        self.assertIn('root', sudo_text)
        self.assertIn('sudo', sudo_text)
        self.assertNotIn('--identity', sudo_text)
        self.assertIn('unblock recover', said('system_proxy_failed', 'recovery_pending'))
        self.assertIn('proxy setup script', said('system_proxy_failed', 'pac_in_use'))

    def test_rotated_does_not_repeat_unknown_code(self):
        line = commands._rotated(dict(ok=False, code='unknown_reason', active='203.0.113.5', old='203.0.113.5'))
        self.assertNotIn('(unknown_reason)', line)
        self.assertIn('203.0.113.5', line)

    def test_a_rest_of_old_settings_leads_to_the_command_that_brings_them_back(self):
        out = io.StringIO()
        state = dict(session=dict(phase='stopped', current=None, running=False, port=None), tools={}, recovery=True, nodes=[])
        client = mock.MagicMock(json=False)
        client.__enter__.return_value = client
        client.act.return_value = state
        client.show.side_effect = lambda answer, *lines: print('\n'.join(lines), file=out)
        with mock.patch.object(cli, 'Client', return_value=client):
            cli._status(SimpleNamespace())
        self.assertIn('unblock recover', out.getvalue())
        self.assertNotIn('Set the address in your programs', out.getvalue())

    def test_two_questions_at_once_are_not_called_a_missing_address(self):
        for host, whitelist, words in (('example.org', True, 'one of the two'), (None, False, 'example.org')):
            with self.subTest(host=host), self.assertRaises(shared.Failed) as failed:
                cli._diagnose(SimpleNamespace(host=host, whitelist=whitelist))
            self.assertIn(words, texts.TEXT[failed.exception.code][1])

    def test_a_failed_change_of_the_address_says_why(self):
        line = commands._rotated(dict(ok=False, code='daily_limit_reached', active='203.0.113.5', old='203.0.113.5'))
        self.assertIn('Try tomorrow', line)
        self.assertIn('203.0.113.5', line)

    def test_every_option_and_command_in_the_words_exists(self):
        parser = cli._parser()
        commands_ = next(action for action in parser._actions if getattr(action, 'choices', None) and 'up' in action.choices).choices
        options = {option for item in commands_.values() for found in (item, *(sub for action in item._actions if isinstance(getattr(action, 'choices', None), dict)
                   for sub in action.choices.values())) for action in found._actions for option in action.option_strings}
        for code, (russian, english) in texts.TEXT.items():
            for text in (russian, english):
                with self.subTest(code=code):
                    for option in re.findall(r'(?<![\w-])--[a-z][a-z-]+', text):
                        self.assertIn(option, options)
                    for name in re.findall(r'(?:proxy-workbench )?unblock ([a-z]+)', text):
                        self.assertIn(name, commands_)

    def test_the_terms_are_accepted_with_an_option_that_the_command_has(self):
        for language in texts.TEXT['terms_required']:
            self.assertIn('--accept-terms', language)
            self.assertIn('up --auto', language)
            self.assertIn('--accept-warp-terms', language)

    def test_a_source_check_names_formats_that_the_command_takes(self):
        for language in ('ru', 'en'):
            i18n_language = mock.patch.object(messages, 'tr', lambda ru, en: ru if language == 'ru' else en)
            with i18n_language:
                text = messages.explain(ValueError('x'), stage='source check')
            for name in ('line', 'json-records'):
                self.assertIn(name, text)
                self.assertIn(name, USER_SOURCE_FORMATS)
            self.assertNotIn('txt', text)


if __name__ == '__main__':
    unittest.main()
