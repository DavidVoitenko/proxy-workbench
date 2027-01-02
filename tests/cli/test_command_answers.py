"""Commands keep what they say: a preview writes nothing, every option counts, a refusal names the cause."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import AsyncMock, patch

from proxy_workbench.base import diagnostics
from proxy_workbench.cli import antidetect, diagnose, page_countries, rotation
from proxy_workbench.proxies.checks import engine
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.sources import importer
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.web.api import server as api


class Commands(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'data'

    def run_command(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = engine.main(['--data', str(self.data), *map(str, argv)])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def good(self, *argv):
        code, out, err = self.run_command(*argv)
        self.assertEqual(code, 0, err)
        return json.loads(out) if '--json' in argv else out

    def refused(self, text, *argv):
        code, out, err = self.run_command(*argv)
        self.assertEqual(code, 2, out + err)
        self.assertIn(text, err)
        self.assertNotIn('Traceback', err)
        return err

    def file(self, name, content):
        path = self.home / name
        path.write_bytes(content if isinstance(content, bytes) else content.encode('utf-8'))
        return path

    def count(self, table, where='1', *values):
        with engine.Workbench(self.data) as bench:
            return bench.conn.execute(f'SELECT count(*) FROM {table} WHERE {where}', values).fetchone()[0]


class Imports(Commands):
    def test_a_preview_writes_nothing(self):
        clash = self.file('sub.yaml', 'proxies:\n  - name: p1\n    type: http\n    server: 8.8.8.8\n    port: 8080\n')
        body = self.good('import', 'preview', '--import-format', 'clash', '--input', clash, '--json')
        self.assertEqual(body['valid'], 1)
        self.assertEqual(self.count('membership'), 0)
        rows = self.file('list.txt', '192.0.2.2:8080\n')
        body = self.good('import', 'preview', '--collection', 'New', '--allow-private-endpoints', '--input', rows, '--json')
        self.assertIsNone(body['collection_id'])
        self.assertEqual(self.count('collections', 'name=?', 'New'), 0)
        self.good('import', 'commit', '--collection', 'New', '--allow-private-endpoints', '--input', rows, '--json')
        self.assertEqual([self.count('collections', 'name=?', 'New'), self.count('membership')], [1, 1])

    def test_a_mistyped_action_imports_nothing(self):
        self.refused('previw', 'import', 'previw', '--input', self.file('list.txt', '8.8.8.8:8080\n'))
        self.assertEqual(self.count('membership'), 0)


class Backups(Commands):
    def test_a_backup_is_taken_by_the_name_that_the_list_shows(self):
        with engine.Workbench(self.data) as bench:
            bench.conn
            name = Path(bench.backup_create(reason='manual').path).name
        target = self.home / 'back'
        self.assertIn('rollback', self.good('backup', 'rollback', name, '--to-data', target))
        self.refused('E_STATE_NOT_FOUND', 'backup', 'rollback', 'none.bak', '--to-data', target)
        self.refused('E_DATA_BACKUP_FAILED', 'backup', 'rollback', self.file('x.bak', 'no backup'), '--to-data', target)
        self.assertNotIn('rollback', self.good('backup', 'restore', '--to-data', target))

    def test_a_bad_file_of_references_is_named(self):
        for number, content in enumerate((None, '{no', b'\xff\xfe\x00\x01', '[1, 2]')):
            path = self.home / 'none.json' if content is None else self.file(f'{number}.json', content)
            with self.subTest(content=content):
                self.refused('--mapping', 'backup', 'rebind', '--mapping', path)


class Results(Commands):
    def test_get_keeps_every_option(self):
        now = time.time()
        rows = [{'proxy': f'http://198.51.100.{number}:8080', 'protocol': 'http', 'country': country,
                 'exit_country': exit_country, 'anonymity': 'elite', 'latency_ms': 50, 'mbps': 10, 'hosting': False,
                 'checked_at': now, 'valid_until': now + 3600}
                for number, country, exit_country in ((1, 'DE', 'NL'), (2, 'NL', 'DE'), (3, 'FR', 'FR'), (4, None, None))]
        with patch.object(api.Exports, 'load', return_value=(rows, {})):
            for options, numbers in (((), '1234'), (('--country', 'DE'), '1'), (('--country-exclude', 'DE'), '3'),
                                     (('--country', 'DE', '--country-basis', 'exit'), '2'),
                                     (('--country', 'DE', '--country-unknown', 'include_unverified'), '14')):
                with self.subTest(options=options):
                    lines = self.good('get', *options).split()
                    self.assertEqual(''.join(line.split(':')[1][-1] for line in lines), numbers)
            self.assertEqual(len(self.good('get', '--json')), 4)

    def test_wrong_limits_are_refused_before_a_check(self):
        for option, value in (('--deadline', '-5'), ('--deadline', 'nan'), ('--max-requests', '-1'), ('--run-max-bytes', '-1')):
            with self.subTest(option=option):
                self.refused(option, 'test', '--allow-private-endpoints', option, value, 'http://127.0.0.1:9')


class Diagnosis(Commands):
    def test_health_reads_the_database_and_names_each_problem(self):
        with engine.Workbench(self.data) as bench:
            version = bench.conn.execute('PRAGMA user_version').fetchone()[0]
        out = self.good('diagnose', 'health')
        self.assertIn('1 problems', out)
        self.assertEqual(len(out.splitlines()), 2)
        with patch.object(diagnose, '_diagnose_status', return_value={'profile': 'p1', 'collection_id': 'public-base'}):
            body = self.good('diagnose', 'health', '--json')
            self.assertTrue(all(item['ok'] for item in body['checks']), body)
            self.assertIn(f'user_version={version}', [item['detail'] for item in body['checks']])
            self.assertEqual(len(self.good('diagnose', 'health').splitlines()), 1)

    def test_control_checks_a_named_service_and_refuses_a_wrong_page(self):
        self.refused('E_VALIDATION_FIELD', 'diagnose', 'control', '--url', 'not-a-url')
        self.refused('E_VALIDATION_FIELD', 'diagnose', 'control', '--config', self.home / 'none.json')
        seen = []

        def check(*, targets, limits):
            seen.extend(targets)
            return diagnostics.ControlVerdict(state='ok', checked=len(targets), limit=10, code='OK', reason='x')
        with patch.object(diagnostics, 'check_control', check):
            self.good('diagnose', 'control', '--service', 'chatgpt', '--json')
        self.assertTrue(seen)


class Sources(Commands):
    def test_a_redacted_answer_does_not_repeat_the_secret(self):
        argv = ['source', 'redact', '--json', '--text', 'https://example.com/tok123', '--text', 'tok123']
        leaks = self.good(*argv)['leaks']
        self.assertEqual([secret for _, secret in leaks], ['***'] * 2)
        self.assertIn('tok123', json.dumps(self.good(*argv, '--include-secret')['leaks']))

    def test_every_kind_of_comparison_keeps_its_options(self):
        with engine.Workbench(self.data) as bench:
            mine = importer.create_collection(bench.conn, 'My list', kind='private')
            bench.conn.commit()
        calls = []

        def cohort(bench, sources, **options):
            calls.append((tuple(sources), options))
            raise ValueError('enough')
        with patch.object(engine.Workbench, 'source_cohort', cohort):
            for extra in (['--suppliers', 'a,b'], ['--cohorts', '100:200,200:300', 'a', 'b'], ['a', 'b']):
                self.refused('enough', 'source', 'compare', '--collection', 'My list', '--profile-revision', '2',
                             '--min-success', '0.9', *extra)
        self.assertEqual([call[0] for call in calls], [('a', 'b')] * 3)
        for _, options in calls:
            self.assertEqual([options[name] for name in ('collection_id', 'profile_revision', 'min_success')], [mine, 2, .9])
        for option in ('--since', '--family-jaccard'):
            self.refused('nan', 'source', 'compare', option, 'nan', 'a', 'b')
        self.refused('nan', 'source', 'compare', '--cohorts', 'nan:1,1:2', 'a', 'b')


class Others(Commands):
    def test_pool_alone_lists_the_pools(self):
        self.good('pool')

    def test_a_schedule_that_is_not_there_is_not_removed(self):
        self.refused('E_STATE_NOT_FOUND', 'schedule', 'remove', 'none', '--json')

    def test_csv_is_refused_before_the_page_is_opened(self):
        for option in ('--speed', '--ads', '--owner-vpn'):
            with self.subTest(option=option), patch('proxy_workbench.sites.regions.page_watch.action') as action, \
                    redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                page_countries.main(['--url', 'https://example.com/', option, '--format', 'csv'])
            action.assert_not_called()

    def test_a_list_of_exits_is_never_cut_silently(self):
        line = 'http://192.0.2.1:8080\n'
        with self.assertRaises(UnblockError) as caught:
            rotation._lines(str(self.file('big.txt', line * (4 * 1024 * 1024 // len(line) + 5))))
        self.assertEqual(caught.exception.code, 'rotation_file')


class Antidetect(Commands):
    def refuse(self, *argv):
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(antidetect.main([str(item) for item in argv]), 2)
        return err.getvalue()

    def test_what_cannot_be_written_or_sent_is_refused(self):
        out, good = self.home / 'out.txt', self.file('good.txt', 'http://192.0.2.1:8080\n')
        with patch('proxy_workbench.gateway.group_metrics.read_snapshot',
                   return_value=('ok', [{'port': 8901, 'name': 'g1', 'country': 'DE'}], None)):
            self.refuse('file', '--browser', 'adspower', '--groups', '--data', self.data, '--type', 'ssh', '--output', out)
        with patch.object(personal, 'MAX_INPUT', 10):
            self.refuse('file', '--browser', 'adspower', '--input', good, '--output', out)
        self.assertFalse(out.exists())
        with patch('proxy_workbench.proxies.export.antidetect_push.preview', new_callable=AsyncMock) as preview:
            self.refuse('send', '--browser', 'adspower', '--input', good, '--type', 'socks5')
        preview.assert_not_called()

        class BrokenInput:
            isatty = staticmethod(lambda: False)

            def readline(self):
                raise UnicodeDecodeError('utf-8', b'\xff', 0, 1, 'x')
        with patch('sys.stdin', BrokenInput()):
            self.refuse('send', '--browser', 'dolphin', '--input', good, '--key-stdin')


if __name__ == '__main__':
    unittest.main()
