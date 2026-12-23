"""Legacy command prefixes must never expand a checked local selection."""
import json
import subprocess
import sys
import unittest

from tests.integrations.proxybroker import test_broker178 as files, test_broker179 as collections


class QueuePrefix(unittest.TestCase):
    setUp = files.Migration.setUp

    def cli(self, *args, data='', error=None):
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', *args]
        run = subprocess.run(cmd, input=data, capture_output=True, cwd=files.ROOT, timeout=15, text=True)
        self.assertNotIn('PRIVATE', run.stdout + run.stderr)
        self.assertEqual(run.returncode, 2 if error else 0, run.stderr)
        if error:
            self.assertEqual(run.stdout, '')
            self.assertEqual(json.loads(run.stderr), dict(error=error))
        return run.stdout, run.stderr

    def test_find_prefix_and_grab_suffix_are_interchangeable(self):
        west = self.directory / 'west.txt'
        east = self.directory / 'east.list'
        west.write_text('one.invalid:8080\nexpired.invalid:8080\n')
        east.write_text('two.invalid:8443\nforeign.invalid:8080\n')
        data = 'two.invalid:8443\nfour.invalid:8080\nexpired.invalid:8080\n'
        shared = ['--timeout', '8', '--max-conn=200', '--max-tries', '3', '--show-stats']
        args = ['--file', self.file, '--data', '-', '-f', 'TXT']
        result = self.cli(*shared, '--provider', west, east, 'find', *args, data=data)
        self.assertEqual(result[0], 'two.invalid:8443\n')
        self.assertEqual(json.loads(result[1]), dict(selected=1, by_country={'NL': 1},
                                                    by_scheme={'https': 1}, with_latency=1))
        self.assertEqual(self.cli('grab', *shared, '--providers', west, east, *args, data=data), result)
        first, err = self.cli('--providers', west, east, '--timeout=8', 'grab', '--max-tries', '3',
                              '--file', self.file, '--page-size', '1')
        self.assertEqual(err, '')
        cursor = json.loads(first)['next_cursor']
        last, err = self.cli('find', '--file', self.file, '--provider', east, west, '--page-size', '1',
                             '--cursor', cursor)
        self.assertEqual(err, '')
        self.assertEqual([row['host'] for row in json.loads(last)['items']], ['two.invalid'])

    def test_reject_tuning_duplicate_defaults_and_bad_lists_before_writing(self):
        target = self.directory / 'PRIVATE-target'
        west = self.directory / 'west.txt'
        west.write_text('one.invalid:8080\n')
        args = ['--file', self.file, '-o', target]
        for extra in (['--max-tries', '1', 'find'], ['--timeout', '0', 'grab'],
                      ['--max-conn', '1', 'find'], ['grab', '--max-conn', '201'],
                      ['--timeout', '8', 'find', '--timeout', '8'], ['--max-tries', '3', 'grab', '--max-tries=3'],
                      ['--provider', 'find'], ['--providers', *([west] * 16), 'find', '--provider', west]):
            with self.subTest(extra=extra):
                self.cli(*extra, *args, error='invalid_arguments')
        self.cli('--provider', west, 'https://PRIVATE.invalid/list.txt', 'grab', *args, error='invalid_file')
        self.assertFalse(target.exists())

    def test_no_prefix_expansion_inside_script_and_no_defaults_for_other_commands(self):
        script = self.directory / 'args.py'
        script.write_text('import sys\nprint(*sys.argv[1:])\n')
        launch = ['run', '--file', self.file, '--confirm-owner', script]
        self.assertEqual(self.cli(*launch, '--provider', 'a', 'b', 'find'), ('--provider a b find\n', ''))
        self.cli('--max-conn', '200', *launch, error='invalid_arguments')
        self.cli('--show-stats', 'scopes', '--data', self.directory, error='invalid_arguments')
        self.cli('--max-tries', '3', 'serve', '--data', self.directory, '--list-accounts', error='invalid_arguments')


class PrivatePrefix(unittest.TestCase):
    setUp = collections.PrivateBroker.setUp
    cli = QueuePrefix.cli

    def test_no_private_scope_or_admission_bypass(self):
        first, second = self.home / 'first.txt', self.home / 'second.list'
        first.write_text('192.0.2.1:8080\n192.0.2.3:8080\n')
        second.write_text('192.0.2.2:8080\n192.0.2.4:8080\n')
        prefix = ['--provider', first, second, '--max-conn', '200', '--max-tries', '3', 'grab']
        self.cli(*prefix, *self.options[:-1], error='owner_confirmation_required')
        self.assertEqual(self.cli(*prefix, *self.options, '-f', 'txt'), ('192.0.2.2:8080\n192.0.2.1:8080\n', ''))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)
