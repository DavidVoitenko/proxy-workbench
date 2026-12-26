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


class PostExportTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.export_dir = self.home / 'exports'
        self.gen = 'gen-test-1'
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
            f'Path({str(marker)!r}).write_text(json.dumps({{"argv": sys.argv, "env": dict(os.environ)}}))\n',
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
        cfg_path.symlink_to(real)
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


if __name__ == '__main__':
    unittest.main()
