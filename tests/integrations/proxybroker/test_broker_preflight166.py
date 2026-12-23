"""No execution, network, automatic access to paths or port admission during migration review."""
import argparse
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import admission as core, file_vault
from proxy_workbench.gateway import group_plan
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.integrations.proxybroker import queue as proxybroker, preflight as proxybroker_preflight
from proxy_workbench.base.maintenance import exclusive_lock
from tests.integrations.proxybroker import test_broker231 as release
from tests.proxies.own import test_broker_serve168 as vault
from tests.support.offline_guard import offline_network


def checks(report):
    return {entry['option']: entry['status'] for entry in report['checks']}


def invoke(case, *args, status=0, stdin=''):
    with (patch.object(sys, 'stdin', io.StringIO(stdin)), redirect_stdout(io.StringIO()) as out,
          redirect_stderr(io.StringIO()) as err, patch.object(socket, 'socket', side_effect=AssertionError),
          patch.object(socket, 'getaddrinfo', side_effect=AssertionError),
          patch.object(personal.PersonalDesk, '_open_listener', side_effect=AssertionError),
          patch.object(proxybroker, '_read_bytes', side_effect=AssertionError)):
        result = __main__.main(['proxybroker', 'preflight', *args])
    case.assertEqual(result, status, err.getvalue())
    raw = out.getvalue() + err.getvalue()
    for secret in ('PRIVATE', vault.PASSWORD, 'local-test-secret', 'private.invalid', 'acc_', 'test:'):
        case.assertNotIn(secret, raw)
    if status == 2:
        case.assertEqual(out.getvalue(), '')
    else:
        case.assertEqual(err.getvalue(), '')
        case.assertFalse(json.loads(raw)['applied'])
    return json.loads(raw)


class Migration(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def test_release_option_names_are_accounted_for_separately_from_live_serve(self):
        def names(parser):
            command = next(a.choices['serve'] for a in parser._actions if isinstance(a, argparse._SubParsersAction))
            return {flag for group in (parser, command) for action in group._actions for flag in action.option_strings}

        original, _ = release.release_reader()
        self.assertEqual(names(proxybroker_preflight._parser()), names(original))
        self.assertEqual(names(original) - names(proxybroker._parser()), {'--lvl', '--dnsbl'})

    def test_original_options_and_details_for_all_missing_evidence(self):
        args = ['--max-conn', '2', '-t', '3', '--judge', 'https://PRIVATE.invalid',
                '--provider', 'PRIVATE.list', '--log', 'INFO', '-ssl', 'serve', '--port', '8181',
                '--host', '127.0.0.1', '--max-tries', '2', '--min-req-proxy', '12', '--max-error-rate', '.5',
                '--max-resp-time', '1', '--http-allowed-codes', '200', '204', '--backlog', '3', '--prefer-connect',
                '--types', 'HTTP', '--lvl', 'High', '--data', '-', '--dnsbl', 'PRIVATE.invalid', '--post',
                '-s', '-c', 'DE', '-l', '1']
        original, _ = release.release_reader()
        self.assertEqual(original.parse_args(args).command, 'serve')
        with patch.object(personal.PersonalDesk, '__init__', side_effect=AssertionError):
            report = invoke(self, '--', 'proxybroker', *args, status=1)
            self.assertEqual(report, proxybroker.preflight(args))
            self.assertEqual(report, proxybroker.preflight('python3 -m proxybroker ' + ' '.join(args)))
        self.assertEqual(report['result'], 'blocked')
        status = checks(report)
        self.assertEqual({name for name, result in status.items() if result == 'blocked'},
                         {'--lvl', '--judge', '--verify-ssl', '--dnsbl', '--post'})
        self.assertEqual({name for name, result in status.items() if result == 'pending'},
                         {'--account', '--data', '--provider', '--types', '--prefer-connect', '--countries',
                          '--max-resp-time'})
        self.assertEqual({name for name, result in status.items() if result == 'supported'},
                         {'--host', '--port', '--strict', '--limit', '--max-conn', '--max-tries', '--timeout',
                          '--min-req-proxy', '--max-error-rate', '--http-allowed-codes', '--backlog', '--log'})
        details = {row['option']: row['detail'] for row in report['checks']}
        self.assertIn('verified judge baseline', details['--lvl'])
        self.assertIn('clear DNSBL answers', details['--dnsbl'])
        self.assertIn('HTTP POST result', details['--post'])

    def test_pending_files_are_never_opened_and_quoted_text_is_never_run(self):
        line = "proxybroker --provider 'PRIVATE folder/$(touch PRIVATE).txt' serve --types HTTP --data 'PRIVATE file'"
        with (patch.object(subprocess, 'Popen', side_effect=AssertionError),
              patch.object(proxybroker, '_run_script', side_effect=AssertionError),
              patch.object(proxybroker, '_input_data', side_effect=AssertionError)):
            report = invoke(self, '--line-stdin', stdin=line + '\n')
        self.assertEqual(report['result'], 'pending')
        self.assertEqual(set(checks(report).values()), {'pending'})
        report = invoke(self, '--', '--provider', 'https://PRIVATE.invalid/list.txt', 'serve', '--types', 'HTTP',
                        '--data', '//PRIVATE/file', status=1)
        self.assertEqual(checks(report)['--provider'], 'blocked')
        self.assertEqual(checks(report)['--data'], 'blocked')

    def test_no_candidate_can_supply_the_workbench_identity_or_launch_another_command(self):
        with patch.object(personal.PersonalDesk, '__init__', side_effect=AssertionError):
            for args in (['run', 'PRIVATE.py'], ['update-geo'], ['find', '--types', 'HTTP'],
                         ['serve', '--types', 'HTTP', '--account', 'PRIVATE', '--confirm-owner'],
                         ['serve', '--workbench-data', 'PRIVATE'], ['serve', '--port', 'PRIVATE'],
                         ['--version', 'PRIVATE'], ['serve', '--zzz=PRIVATE'], ['serve', '--lvl']):
                with self.subTest(args=args):
                    self.assertEqual(invoke(self, '--', *args, status=2), {'error': 'invalid_arguments'})
            for line in ("serve --types 'PRIVATE", 'serve --types HTTP\nserve --types HTTPS',
                         'serve --types ' + 'x'*65536):
                invoke(self, '--line-stdin', stdin=line, status=2)
            invoke(self, '--line-stdin', '--passphrase-stdin', status=2)
            invoke(self, 'serve', '--types', 'HTTP', status=2)
            invoke(self, '--line-stdin', '--', 'serve', status=2)
            invoke(self, '--account', 'PRIVATE', '--', 'serve', '--types', 'HTTP', status=2)
            invoke(self, '--', 'serve', '--types', 'HTTP', '--help', status=1)

    def test_module_invocation_keeps_argparse_errors_private(self):
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench.proxybroker', 'preflight',
               '--', 'serve', '--types', 'HTTP', '--port', 'PRIVATE']
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=30, cwd=Path(__file__).resolve().parents[3])
        self.assertEqual((done.returncode, done.stdout), (2, ''))
        self.assertEqual(json.loads(done.stderr), {'error': 'invalid_arguments'})

    def test_report_all_conflicts_and_reject_duplicate_caps(self):
        report = invoke(self, '--', '--max-tries', '2', '--max-conn', '200', '--timeout', '9', 'serve',
                        '--max-tries', '3', '--limit', '0', '--host', '0.0.0.0', '--port', '22', '--backlog', '101',
                        '--min-req-proxy', '0', '--max-error-rate', 'nan', '--max-resp-time', 'inf',
                        '--http-allowed-codes', '200', '200', '--types', 'HTTP', 'HTTPS', '-s', '-c', 'XXX', status=1)
        status = checks(report)
        self.assertEqual(len(status), 15)
        self.assertEqual({k for k, v in status.items() if v != 'blocked'}, {'--account'})
        for types in ('SOCKS4', 'CONNECT:25', 'CONNECT:80', 'SOCKS5 --prefer-connect', 'HTTP --max-tries 01',
                      'HTTP --max-resp-time 86401 --max-tries 2'):
            self.assertEqual(proxybroker.preflight('serve --types ' + types)['result'], 'blocked')
        self.assertEqual(proxybroker.preflight('serve --types CONNECT:80 --prefer-connect')['result'], 'pending')


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class Owner(unittest.TestCase):
    setUp = vault.Serve.setUp
    free_port = staticmethod(vault.Serve.free_port)

    def options(self):
        return ['--workbench-data', str(self.data), '--passphrase-stdin', *self.select]

    def test_exact_fresh_match_cli_and_python_without_changing_the_vault_or_starting(self):
        path = self.data / file_vault.FILENAME
        original = path.read_bytes()
        args = ['-t', '3', '--max-conn', '2', 'serve', '--port', str(self.upstream.getsockname()[1]),
                '--types', 'HTTP', '-s', '--prefer-connect', '--max-resp-time', '0.004']
        report = invoke(self, *self.options(), '--', *args, stdin=vault.PASSWORD + '\n')
        self.assertEqual(report['result'], 'matched')
        with patch.object(sys, 'stdin', io.StringIO(vault.PASSWORD + '\n')):
            self.assertEqual(report, proxybroker.preflight(args, data=self.data, account=self.select[1],
                                                         revision=1, confirm_owner=True, passphrase_stdin=True))
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', 'preflight',
               *self.options(), '--', 'proxybroker', *args]
        done = subprocess.run(cmd, input=vault.PASSWORD + '\n', capture_output=True, text=True, timeout=30,
                              cwd=Path(__file__).resolve().parents[3])
        self.assertEqual((done.returncode, done.stderr), (0, ''))
        self.assertEqual(json.loads(done.stdout), report)
        self.assertEqual(path.read_bytes(), original)
        self.assertFalse((self.data / personal.PRIVATE_DB).exists())

    def test_unsupported_evidence_and_unmet_filters_are_independent(self):
        report = invoke(self, *self.options(), '--', 'serve', '--types', 'HTTPS', '-c', 'DE', '--max-resp-time',
                        '0.003', '--post', '--lvl', 'High', '--dnsbl', 'PRIVATE.invalid', '--data', '-',
                        stdin=vault.PASSWORD + '\n', status=1)
        statuses = checks(report)
        self.assertEqual(statuses.pop('--account'), 'matched')
        self.assertEqual(set(statuses.values()), {'blocked'})
        self.assertEqual(len(statuses), 7)
        with patch('proxy_workbench.integrations.proxybroker.serve.time.time', return_value=time.time()+core.DEFAULT_MAX_AGE_SECONDS+1):
            report = invoke(self, *self.options(), '--', 'serve', '--types', 'HTTP',
                            stdin=vault.PASSWORD + '\n', status=1)
        self.assertEqual(checks(report)['--account'], 'blocked')
        self.assertIn('freshness window', report['checks'][0]['detail'])

    def test_no_authority_from_another_login_or_previous_revision(self):
        with closing(personal.PersonalDesk(self.data, file_only=True)) as desk:
            desk.handle('vault-unlock', dict(password=vault.PASSWORD))
            uri = f'http://different:local-test-secret@private.invalid:{self.upstream.getsockname()[1]}'
            ticket = desk.handle('preview', dict(text=uri))['ticket']
            rows = desk.handle('import', dict(ticket=ticket, storage='file', provider='Local'))['items']
            second, = [row['id'] for row in rows if row['id'] != self.select[1]]
            desk.handle('rotate', dict(ids=[self.select[1]], password='updated'))
        args = ['--', 'serve', '--types', 'HTTP']
        result = invoke(self, *self.options(), *args, stdin=vault.PASSWORD + '\n', status=2)
        self.assertEqual(result, {'error': 'check_selection_changed'})
        for account, revision in ((second, '1'), (self.select[1], '2')):
            current = self.options()[:-5] + ['--account', account, '--revision', revision, '--confirm-owner']
            report = invoke(self, *current, *args, stdin=vault.PASSWORD + '\n', status=1)
            self.assertEqual(checks(report)['--account'], 'blocked')

    def test_require_explicit_permission_folder_lock_and_current_vault(self):
        args = ['--', 'serve', '--types', 'HTTP']
        for values in (self.options()[:-1], self.options() + self.select, self.options()[2:]):
            invoke(self, *values, *args, status=2)
        with exclusive_lock(self.data / group_plan.LOCK):
            self.assertEqual(invoke(self, *self.options(), *args, status=2), {'error': 'gui_or_manager_busy'})
        with patch.object(file_vault.FileVault, 'require_current', side_effect=file_vault.VaultError('PRIVATE')):
            self.assertEqual(invoke(self, *self.options(), *args, status=2, stdin=vault.PASSWORD + '\n'),
                             {'error': 'vault_changed'})
