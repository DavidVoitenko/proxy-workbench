"""Tests for scheduled CSV/TSV table writes and allowlisted post-export commands."""
from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from proxy_workbench.proxies.export import events as export_events, post_export


def _try_symlink(link: Path, target: Path) -> bool:
    try:
        link.symlink_to(target)
        return True
    except OSError as exc:
        if os.name == 'nt' and getattr(exc, 'winerror', None) == 1314:
            return False
        raise


class PostExportTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.export_dir = self.home / 'exports'
        self.gen = '.generation-test0001'
        self.gen_dir = self.export_dir / 'generations' / self.gen
        self.gen_dir.mkdir(parents=True)
        self.rows = [
            {'proxy': 'http://alice:pw@198.51.100.1:8080', 'country': 'DE', 'latency_ms': 42,
             'min_target_reliability': 1.0, 'provider': '=cmd|calc'},
        ]
        (self.gen_dir / 'proxies.json').write_text(json.dumps(self.rows), encoding='utf-8')
        (self.gen_dir / 'proxies.csv').write_text('proxy\nhttp://198.51.100.1:8080\n', encoding='utf-8')

    def _write_cfg(self, name: str, data: dict, mode: int = 0o600) -> Path:
        path = self.home / name
        path.write_text(json.dumps(data), encoding='utf-8')
        if os.name == 'posix':
            os.chmod(path, mode)
        return path

    def test_noop_when_unconfigured(self):
        summary = post_export.after_scheduled_export(
            self.home, schedule_id='daily', export_dir=self.export_dir,
            result={'generation': self.gen, 'exported': 1},
        )
        self.assertEqual(summary, {})

    def test_writes_formula_safe_csv_and_tsv_tables(self):
        csv_out = self.home / 'out.csv'
        tsv_out = self.home / 'out.tsv'
        self._write_cfg(post_export.TABLE_CONFIG_FILE, {
            'daily-csv': {'path': str(csv_out), 'format': 'csv', 'fields': ['proxy', 'country', 'provider']},
            'daily-tsv': {'path': str(tsv_out), 'format': 'tsv', 'fields': ['proxy', 'country', 'provider']},
        })
        res_csv = post_export.after_scheduled_export(
            self.home, schedule_id='daily-csv', export_dir=self.export_dir,
            result={'generation': self.gen, 'exported': 1},
        )
        self.assertEqual(res_csv, {'table_status': 'written'})
        parsed_csv = list(csv.DictReader(io.StringIO(csv_out.read_text(encoding='utf-8'))))
        self.assertEqual(parsed_csv[0]['proxy'], 'http://198.51.100.1:8080')
        self.assertTrue(parsed_csv[0]['provider'].startswith("'="))
        self.assertNotIn('pw', csv_out.read_text(encoding='utf-8'))
        self.assertNotIn(b'\r\r\n', csv_out.read_bytes())

        res_tsv = post_export.after_scheduled_export(
            self.home, schedule_id='daily-tsv', export_dir=self.export_dir,
            result={'generation': self.gen, 'exported': 1},
        )
        self.assertEqual(res_tsv, {'table_status': 'written'})
        parsed_tsv = list(csv.DictReader(io.StringIO(tsv_out.read_text(encoding='utf-8')), delimiter='\t'))
        self.assertEqual(parsed_tsv[0]['country'], 'DE')
        self.assertTrue(parsed_tsv[0]['provider'].startswith("'="))

    def test_allowlisted_command_runs_without_shell_or_network_data(self):
        marker = self.home / 'marker.json'
        script = self.home / 'hook.py'
        script.write_text(
            'import json, os, sys\n'
            'from pathlib import Path\n'
            f'Path({str(marker)!r}).write_text(json.dumps({{"argv": sys.argv, "env": dict(os.environ)}}), encoding="utf-8")\n',
            encoding='utf-8',
        )
        self._write_cfg(post_export.COMMANDS_CONFIG_FILE, {
            'commands': {
                'record': {'argv': [sys.executable, str(script)], 'timeout_s': 10},
                'slow': {'argv': [sys.executable, '-c', 'import time; time.sleep(5)'], 'timeout_s': 1},
            },
            'schedules': {'daily': 'record'},
        })
        summary = post_export.after_scheduled_export(
            self.home, schedule_id='daily', export_dir=self.export_dir,
            result={'generation': self.gen, 'exported': 1},
        )
        self.assertEqual(summary, {'command_status': 'ok', 'command_returncode': 0})
        recorded = json.loads(marker.read_text(encoding='utf-8'))
        self.assertEqual(recorded['env']['PROXY_WORKBENCH_EXPORT_GENERATION'], self.gen)
        self.assertEqual(recorded['env']['PROXY_WORKBENCH_EXPORT_COUNT'], '1')
        serialized = json.dumps(recorded)
        self.assertNotIn('198.51.100.1', serialized)
        self.assertNotIn('alice', serialized)
        self.assertNotIn('=cmd|calc', serialized)

        timed_out = post_export.run_allowed_command(
            self.home, 'slow', export_dir=self.export_dir, generation=self.gen, exported=1,
        )
        self.assertEqual(timed_out['status'], 'timeout')

    def test_security_rejections(self):
        # Unknown command.
        self._write_cfg(post_export.COMMANDS_CONFIG_FILE, {
            'commands': {'ok': {'argv': [sys.executable, '-c', 'pass']}},
        })
        with self.assertRaises(post_export.PostExportError) as ctx:
            post_export.run_allowed_command(self.home, 'missing', export_dir=self.export_dir)
        self.assertEqual(ctx.exception.code, 'command_not_allowed')

        # Relative executable.
        self._write_cfg(post_export.COMMANDS_CONFIG_FILE, {
            'commands': {'rel': {'argv': ['python3', '-c', 'pass']}},
        })
        with self.assertRaises(post_export.PostExportError) as ctx:
            post_export.run_allowed_command(self.home, 'rel', export_dir=self.export_dir)
        self.assertEqual(ctx.exception.code, 'command_relative_executable')

        # Duplicate JSON keys rejected.
        cfg_path = self.home / post_export.COMMANDS_CONFIG_FILE
        cfg_path.write_text('{"commands": {}, "commands": {}}', encoding='utf-8')
        if os.name == 'posix':
            os.chmod(cfg_path, 0o600)
        with self.assertRaises(post_export.PostExportError) as ctx:
            post_export.run_allowed_command(self.home, 'ok', export_dir=self.export_dir)
        self.assertEqual(ctx.exception.code, 'config_invalid_json')

        # World-writable config rejected on POSIX.
        if os.name == 'posix':
            self._write_cfg(post_export.COMMANDS_CONFIG_FILE, {
                'commands': {'ok': {'argv': [sys.executable, '-c', 'pass']}},
            }, mode=0o666)
            with self.assertRaises(post_export.PostExportError) as ctx:
                post_export.run_allowed_command(self.home, 'ok', export_dir=self.export_dir)
            self.assertEqual(ctx.exception.code, 'config_world_writable')

        # Symlinked config rejected.
        real = self.home / 'real.json'
        real.write_text('{"commands": {}}', encoding='utf-8')
        cfg_path.unlink()
        if _try_symlink(cfg_path, real):
            with self.assertRaises(post_export.PostExportError) as ctx:
                post_export.run_allowed_command(self.home, 'ok', export_dir=self.export_dir)
            self.assertEqual(ctx.exception.code, 'config_not_regular')

    def test_events_cli_run_command_flag(self):
        self._write_cfg(post_export.COMMANDS_CONFIG_FILE, {
            'commands': {'ping': {'argv': [sys.executable, '-c', 'pass']}},
        })
        pointer = {'generation': self.gen, 'kind': 'published'}
        event = {'published_at': 1, 'checked': 1, 'passed': 1, 'exported': 1, 'scope_candidates': 1}
        out = io.StringIO()
        with (mock.patch.object(export_events, '_pointer', return_value=pointer),
              mock.patch.object(export_events, '_event', return_value=event),
              mock.patch('sys.stdout', out)):
            code = export_events.main(['--data', str(self.home), '--once', '--run-command', 'ping'])
        self.assertEqual(code, 0)
        parsed = json.loads(out.getvalue().strip())
        self.assertEqual(parsed['result'], 'command')
        self.assertEqual(parsed['status'], 'ok')

    def test_read_export_rows_rejects_traversal_symlink_and_oversized(self):
        outside = self.home / 'proxies.json'
        outside.write_text(json.dumps([{'proxy': 'http://198.51.100.99:8080'}]), encoding='utf-8')
        self.assertEqual(post_export._read_export_rows(self.export_dir, '../..'), [])

        sym_dir = self.export_dir / 'generations' / '.generation-symtest1'
        sym_dir.mkdir(parents=True)
        if _try_symlink(sym_dir / 'proxies.json', outside):
            self.assertEqual(post_export._read_export_rows(self.export_dir, '.generation-symtest1'), [])
            real_open = os.open
            nofollow = getattr(os, 'O_NOFOLLOW', 0)
            with mock.patch.object(post_export.os, 'open', lambda path, flags, *args: real_open(path, flags & ~nofollow, *args)):
                self.assertEqual(post_export._read_export_rows(self.export_dir, '.generation-symtest1'), [])

        big_dir = self.export_dir / 'generations' / '.generation-bigtest1'
        big_dir.mkdir(parents=True)
        (big_dir / 'proxies.json').write_text(
            json.dumps([{'proxy': 'http://198.51.100.1:8080'}] * 5), encoding='utf-8',
        )
        with mock.patch.object(post_export, 'MAX_EXPORT_JSON_BYTES', 64, create=True):
            self.assertEqual(post_export._read_export_rows(self.export_dir, '.generation-bigtest1'), [])

    def test_unreadable_or_partial_generation_preserves_previous_table(self):
        target = self.home / 'daily.csv'
        self._write_cfg(post_export.TABLE_CONFIG_FILE, {'daily': {'path': str(target)}})
        source = self.gen_dir / 'ranked.json'
        for raw in ('{bad', '[null]', '[]', '[{},{}]'):
            with self.subTest(raw=raw):
                target.write_text('previous', encoding='utf-8')
                source.write_text(raw, encoding='utf-8')
                result = post_export.after_scheduled_export(
                    self.home, schedule_id='daily', export_dir=self.export_dir,
                    result={'generation': self.gen, 'exported': 1},
                )
                self.assertEqual(target.read_text(encoding='utf-8'), 'previous')
                self.assertNotEqual(result.get('table_status'), 'written')

    def test_unsafe_table_headers_and_duplicate_columns_are_refused(self):
        for fields in (['=1+2'], ['proxy', 'proxy']):
            with self.subTest(fields=fields):
                self._write_cfg(post_export.TABLE_CONFIG_FILE, {
                    'daily': {'path': str(self.home / 'table.tsv'), 'format': 'tsv', 'fields': fields},
                })
                with self.assertRaises(post_export.PostExportError):
                    post_export.write_table_for_schedule(
                        self.home, schedule_id='daily', export_dir=self.export_dir, generation=self.gen)

    def test_group_writable_commands_file_is_not_an_owner_allowlist(self):
        if os.name == 'posix':
            self._write_cfg(post_export.COMMANDS_CONFIG_FILE, {
                'commands': {'notify': {'argv': [sys.executable, '-c', 'pass']}},
            }, mode=0o660)
            with self.assertRaises(post_export.PostExportError):
                post_export.run_allowed_command(self.home, 'notify', export_dir=self.export_dir)

    def test_event_command_receives_the_verified_csv(self):
        ranked = self.gen_dir / 'ranked.csv'
        ranked.write_text('proxy\n', encoding='utf-8')
        pointer = {'generation': self.gen, 'kind': 'published'}
        with (mock.patch.object(export_events, '_pointer', return_value=pointer),
              mock.patch.object(export_events, '_event', return_value={'exported': 0}),
              mock.patch.object(post_export, 'run_allowed_command', return_value={'status': 'ok'}) as run,
              mock.patch('sys.stdout', io.StringIO())):
            self.assertEqual(export_events.main([
                '--data', str(self.home), '--once', '--run-command', 'notify']), 0)
        self.assertEqual(run.call_args.kwargs['csv_path'], ranked)

    def test_table_config_rejects_empty_or_non_string_format(self):
        csv_out = self.home / 'out.csv'
        for bad_format in ('', 123, None):
            with self.subTest(bad_format=bad_format):
                self._write_cfg(post_export.TABLE_CONFIG_FILE, {
                    'daily': {'path': str(csv_out), 'format': bad_format},
                })
                with self.assertRaises(post_export.PostExportError) as ctx:
                    post_export.write_table_for_schedule(
                        self.home, schedule_id='daily', export_dir=self.export_dir, generation=self.gen,
                    )
                self.assertEqual(ctx.exception.code, 'table_invalid_format')

    def test_non_string_schedule_command_id_is_rejected(self):
        marker = self.home / 'ran'
        self._write_cfg(post_export.COMMANDS_CONFIG_FILE, {
            'commands': {
                '123': {'argv': [sys.executable, '-c', f'from pathlib import Path; Path({str(marker)!r}).write_text("x", encoding="utf-8")']},
            },
            'schedules': {'daily': 123},
        })
        summary = post_export.after_scheduled_export(
            self.home, schedule_id='daily', export_dir=self.export_dir,
            result={'generation': self.gen, 'exported': 1},
        )
        self.assertFalse(marker.exists())
        self.assertEqual(summary['command_status'], 'command_invalid_id')

    def test_write_table_does_not_clobber_predictable_pid_temp(self):
        csv_out = self.home / 'out.csv'
        sentinel = self.home / f'.out.csv.{os.getpid()}.tmp'
        sentinel.write_text('keep-me', encoding='utf-8')
        self._write_cfg(post_export.TABLE_CONFIG_FILE, {
            'daily': {'path': str(csv_out), 'format': 'csv'},
        })
        post_export.write_table_for_schedule(
            self.home, schedule_id='daily', export_dir=self.export_dir, generation=self.gen,
        )
        self.assertTrue(sentinel.exists())
        self.assertEqual(sentinel.read_text(encoding='utf-8'), 'keep-me')

    def test_write_table_uses_binary_flag_on_open(self):
        csv_out = self.home / 'binary.csv'
        self._write_cfg(post_export.TABLE_CONFIG_FILE, {
            'daily': {'path': str(csv_out), 'format': 'csv'},
        })
        seen_flags = []
        real_open = os.open

        def spy_open(path, flags, *args):
            seen_flags.append(flags)
            return real_open(path, flags & ~0x8000 if not hasattr(os, 'O_BINARY') else flags, *args)

        with mock.patch.object(post_export.os, 'O_BINARY', 0x8000, create=True), \
                mock.patch.object(post_export.os, 'open', spy_open):
            post_export.write_table_for_schedule(
                self.home, schedule_id='daily', export_dir=self.export_dir, generation=self.gen,
            )
        write_flags = [f for f in seen_flags if f & os.O_CREAT]
        self.assertTrue(write_flags)
        self.assertTrue(all(f & 0x8000 for f in write_flags))
        self.assertNotIn(b'\r\r\n', csv_out.read_bytes())

    def test_run_allowed_command_bounds_captured_output(self):
        self._write_cfg(post_export.COMMANDS_CONFIG_FILE, {
            'commands': {
                'noisy': {
                    'argv': [sys.executable, '-c', 'import sys; sys.stdout.buffer.write(b"x" * 200000); sys.stderr.buffer.write(b"e" * 200000)'],
                    'timeout_s': 10,
                },
            },
        })
        with mock.patch.object(post_export.subprocess, 'run', side_effect=AssertionError('unbounded capture_output')):
            outcome = post_export.run_allowed_command(self.home, 'noisy', export_dir=self.export_dir)
        self.assertEqual(outcome['status'], 'ok')
        self.assertEqual(outcome['stdout_bytes'], post_export.MAX_OUTPUT_BYTES)
        self.assertEqual(outcome['stderr_bytes'], post_export.MAX_OUTPUT_BYTES)

    def test_inherited_output_handles_do_not_leave_reader_threads(self):
        import threading

        self._write_cfg(post_export.COMMANDS_CONFIG_FILE, {
            'commands': {'notify': {'argv': [sys.executable, '-c', 'pass']}},
        })
        proc = mock.Mock(returncode=0)
        proc.wait.return_value = proc.poll.return_value = 0
        # A helper still holds the write ends after the direct child has exited.
        writers = []
        for name in ('stdout', 'stderr'):
            reader, writer = os.pipe()
            setattr(proc, name, os.fdopen(reader, 'rb'))
            writers.append(writer)
            os.write(writer, b'abc')
        prior = set(threading.enumerate())
        try:
            with mock.patch.object(post_export.subprocess, 'Popen', return_value=proc):
                result = post_export.run_allowed_command(self.home, 'notify', export_dir=self.export_dir)
            self.assertTrue(proc.stdout.closed and proc.stderr.closed)
            self.assertEqual((result['stdout_bytes'], result['stderr_bytes']), (3, 3))
        finally:
            for fd in writers:
                os.close(fd)
            for worker in set(threading.enumerate()) - prior:
                if worker.name.endswith('(_drain_pipe)'):
                    worker.join(timeout=2)
            proc.stdout.close()
            proc.stderr.close()

    def test_events_cli_run_command_handles_post_export_error(self):
        pointer = {'generation': self.gen, 'kind': 'published'}
        event = {'published_at': 1, 'checked': 1, 'passed': 1, 'exported': 1, 'scope_candidates': 1}
        out = io.StringIO()
        with (mock.patch.object(export_events, '_pointer', return_value=pointer),
              mock.patch.object(export_events, '_event', return_value=event),
              mock.patch('sys.stdout', out)):
            code = export_events.main(['--data', str(self.home), '--once', '--run-command', 'missing'])
        self.assertEqual(code, 2)
        parsed = json.loads(out.getvalue().strip())
        self.assertEqual(parsed['result'], 'command')
        self.assertEqual(parsed['status'], 'command_not_allowed')


if __name__ == '__main__':
    unittest.main()
