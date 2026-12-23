"""A checked serve command may only select one matching, current file account."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import admission as core, file_vault
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.integrations.proxybroker import queue as proxybroker, preflight as proxybroker_preflight
from tests.integrations.proxybroker import test_broker_preflight166 as legacy
from tests.proxies.own import test_broker_serve168 as vault


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class CheckedFiles(unittest.TestCase):
    free_port = staticmethod(vault.Serve.free_port)
    options = legacy.Owner.options

    def setUp(self):
        vault.Serve.setUp(self)
        self.endpoint = f'private.invalid:{self.upstream.getsockname()[1]}'
        self.owned = self.data / 'PRIVATE addresses.txt'
        self.west = self.data / 'PRIVATE west.list'
        self.east = self.data / 'PRIVATE east.txt'
        self.owned.write_text(self.endpoint + '\n')
        self.west.write_text('other.invalid:1234\n')
        self.east.write_text('http://' + self.endpoint + '\n')
        self.filters = ['--provider', str(self.west), str(self.east), 'serve',
                        '--types', 'HTTP', '--strict', '--data', str(self.owned)]

    def review(self, *args, status=0):
        report = legacy.invoke(self, *self.options(), '--check-files', '--', *(args or self.filters),
                               status=status, stdin=vault.PASSWORD + '\n')
        if not status:
            self.assertEqual(report['result'], 'matched')
            self.assertRegex(report['preflight_sha256'], '^[a-f0-9]{64}$')
        else:
            self.assertNotIn('preflight_sha256', report)
        return report

    def launch(self, receipt, *args, error=None, output=None):
        output = io.StringIO() if output is None else output
        args = ['proxybroker', *(args or self.filters), *self.options(), '--json', '--seconds', '1',
                '--confirm-preflight', receipt]
        with (patch.object(sys, 'stdin', io.StringIO(vault.PASSWORD + '\n')),
              redirect_stdout(output), redirect_stderr(io.StringIO()) as errors):
            code = __main__.main(args)
        self.assertEqual(code, 2 if error else 0, errors.getvalue())
        if error:
            self.assertEqual(json.loads(errors.getvalue()), {'error': error})
        else:
            self.assertEqual(errors.getvalue(), '')
        return output.getvalue()

    def test_explicit_opt_in_and_stdin_conflicts(self):
        with patch.object(proxybroker_preflight._Filters, '_read', side_effect=AssertionError):
            for args in ([], self.options()):
                pending = legacy.invoke(self, *args, '--', *self.filters, stdin=vault.PASSWORD + '\n')
                self.assertEqual(pending['result'], 'pending')
                self.assertNotIn('preflight_sha256', pending)
            legacy.invoke(self, '--check-files', '--', *self.filters, status=2)
            legacy.invoke(self, '--check-files', '--line-stdin', status=2)
            legacy.invoke(self, '--line-stdin', stdin='serve --types HTTP --data -', status=1)
            self.review('serve', '--types', 'HTTP', status=2)
            self.review('serve', '--types', 'HTTP', '--data', '-', status=1)
            self.review('serve', '--types', 'HTTP', '--data', str(self.owned), '--data', str(self.owned), status=1)
            with self.assertRaisesRegex(proxybroker.BrokerError, 'invalid_arguments'):
                proxybroker.preflight(self.filters, check_files=1)
            bad = self.options()
            bad[bad.index('--revision') + 1] = '2'
            result = legacy.invoke(self, *bad, '--check-files', '--', *self.filters,
                                   stdin=vault.PASSWORD + '\n', status=2)
            self.assertEqual(result, {'error': 'check_selection_changed'})

    def test_cli_and_python_match_provider_union_intersect_data_then_start_and_close(self):
        args = ['--max-conn', '2', '--timeout', '3', '--log', 'CRITICAL', *self.filters,
                '--max-tries', '2', '--min-req-proxy', '5', '--max-error-rate', '.5', '--max-resp-time', '1',
                '--http-allowed-codes', '200', '204', '--prefer-connect', '--backlog', '4', '--limit', '10']
        expected = self.review(*args)
        with patch.object(sys, 'stdin', io.StringIO(vault.PASSWORD + '\n')):
            report = proxybroker.preflight(args, data=self.data, account=self.select[1], revision=1,
                                           confirm_owner=True, check_files=True, passphrase_stdin=True)
        self.assertEqual(report, expected)
        for key in ('--data', '--provider', '--account'):
            self.assertEqual(legacy.checks(report)[key], 'matched')
        result = json.loads(self.launch(report['preflight_sha256'], *args))
        self.assertTrue(result['address'].startswith('http://127.0.0.1:'))
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', int(result['address'].split(':')[-1])), timeout=1).close()

    def test_check_and_start_across_processes_with_only_provider(self):
        def run(*args):
            cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', *args]
            done = subprocess.run(cmd, input=vault.PASSWORD + '\n', capture_output=True, text=True,
                                  cwd=Path(__file__).resolve().parents[3], timeout=30)
            self.assertEqual((done.returncode, done.stderr), (0, ''))
            for value in (str(self.east), self.select[1], self.endpoint, vault.PASSWORD):
                self.assertNotIn(value, done.stdout)
            return json.loads(done.stdout)

        command = ['--provider', str(self.east), 'serve', '--types', 'HTTP']
        result = run('preflight', *self.options(), '--check-files', '--', *command)
        live = run(*command, *self.options(), '--seconds', '1', '--json',
                   '--confirm-preflight', result['preflight_sha256'])
        self.assertRegex(live['address'], r'^http://127\.0\.0\.1:[0-9]+$')

    def test_scheme_specific_lists_empty_lists_and_invalid_rows(self):
        self.owned.write_text('https://' + self.endpoint)
        result = legacy.checks(self.review(status=1))
        self.assertEqual((result['--provider'], result['--data']), ('matched', 'blocked'))
        self.owned.write_text('<Proxy DE 0.01s [HTTPS] ' + self.endpoint + '>')
        self.east.write_text('')
        result = legacy.checks(self.review(status=1))
        self.assertEqual((result['--provider'], result['--data']), ('blocked', 'matched'))
        self.owned.write_text('{"items": [], "next_cursor": null}')
        self.west.write_text(self.endpoint + '\nhttp://test:local-test-secret@' + self.endpoint)
        result = legacy.checks(self.review(status=1))
        self.assertEqual((result['--provider'], result['--data']), ('blocked', 'blocked'))

    def test_path_and_size_limits_for_both_roles(self):
        self.owned.write_bytes(b' ' * (personal.MAX_INPUT + 1))
        self.west.write_text((self.endpoint + '\n') * personal.MAX_ROWS)
        result = legacy.checks(self.review(status=1))
        self.assertEqual((result['--provider'], result['--data']), ('blocked', 'blocked'))
        self.review('--provider', *([str(self.east)] * 17), 'serve', '--types', 'HTTP', status=1)
        self.review('--provider', 'https://PRIVATE.invalid/a.txt', 'serve', '--types', 'HTTP',
                    '--data', '//PRIVATE/file', status=1)
        if os.name == 'posix':
            self.owned.unlink()
            self.owned.symlink_to(self.east)
            self.west.unlink()
            os.mkfifo(self.west)
            result = legacy.checks(self.review(status=1))
            self.assertEqual((result['--provider'], result['--data']), ('blocked', 'blocked'))

    def test_settings_and_identical_file_replacement_block_before_listen(self):
        digest = self.review()['preflight_sha256']
        with patch.object(personal.PersonalDesk, '_open_listener', side_effect=AssertionError):
            for args in ([*self.filters, '--limit', '1'], self.filters[3:], self.filters[:-2]):
                self.assertFalse(self.launch(digest, *args, error='preflight_mismatch'))
            another = self.data / 'copy'
            another.write_bytes(self.east.read_bytes())
            another.replace(self.east)
            self.assertFalse(self.launch(digest, error='preflight_mismatch'))
            self.assertFalse(self.launch(digest, *self.filters, '--confirm-preflight', digest, error='invalid_arguments'))
            self.assertFalse(self.launch(digest, 'serve', '--types', 'HTTP', error='invalid_arguments'))

    def test_edits_and_expiry_while_comparing_or_unlocking_fail_closed(self):
        digest = self.review()['preflight_sha256']
        original = proxybroker_preflight._Filters.require_current

        def edit(review):
            self.west.write_text(self.west.read_text() + self.endpoint + '\n')
            return original(review)

        with (patch.object(personal.PersonalDesk, '_open_listener', side_effect=AssertionError),
              patch.object(proxybroker_preflight._Filters, 'require_current', edit)):
            self.assertFalse(self.launch(digest, error='filter_changed'))
            self.assertEqual(self.review(status=2), {'error': 'filter_changed'})
        expired = time.time() + core.DEFAULT_MAX_AGE_SECONDS + 1
        with patch('proxy_workbench.integrations.proxybroker.serve.time.time', return_value=expired):
            self.assertEqual(legacy.checks(self.review(status=1))['--account'], 'blocked')
            self.assertFalse(self.launch(digest, error='check_first'))

    def test_same_revision_cannot_reuse_a_review_after_vault_edit_or_expiry(self):
        digest = self.review()['preflight_sha256']
        with patch.object(personal.PersonalDesk, '_open_listener', side_effect=AssertionError):
            for expiry, error in (('', 'preflight_mismatch'), ('2000-01-01', 'check_first')):
                with closing(personal.PersonalDesk(self.data, file_only=True)) as desk:
                    desk.handle('vault-unlock', dict(password=vault.PASSWORD))
                    desk.handle('update', dict(ids=[self.select[1]], provider='Local', note='changed', expires=expiry))
                self.assertFalse(self.launch(digest, error=error))
            self.assertEqual(legacy.checks(self.review(status=1))['--account'], 'blocked')

    def test_change_after_announcement_closes_the_listener(self):
        path = self.west

        class Output(io.StringIO):
            def flush(self):
                if self.getvalue():
                    path.write_text('other.invalid:4321\n')

        digest = self.review()['preflight_sha256']
        result = json.loads(self.launch(digest, error='filter_changed', output=Output()))
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', int(result['address'].split(':')[-1])), timeout=1).close()
