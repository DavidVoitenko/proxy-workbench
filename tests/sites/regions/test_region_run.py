"""Deterministic offline end-to-end tests for proxy_workbench.sites.regions.run."""
import gzip
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest

from proxy_workbench.sites import browser_check
from proxy_workbench.sites.regions import report as region_report, run as region_run
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
ECHO_URL = 'https://echo.site-owner.example/ip'
TARGET_URL = 'https://app.site-owner.example/checkout'
TARGET_DOMAIN = 'app.site-owner.example'
READY_SELECTOR = '#checkout-ready-token'
READY_TEXT = 'Checkout Loaded'
OWNER_META = 'site-owner-check-42'

COUNTRIES_20 = (
    'DE', 'FR', 'US', 'GB', 'JP', 'CA', 'AU', 'NL', 'SE', 'CH',
    'ES', 'IT', 'PL', 'BR', 'KR', 'SG', 'IN', 'MX', 'NO', 'FI',
)


def _ok_slot(latency_ms=420, http_latency_ms=140, dom_latency_ms=280):
    return {
        'status': 'ok',
        'code': 'ok',
        'http': {'reached': True, 'ok': True, 'status': 200, 'latency_ms': http_latency_ms},
        'dom': {'checked': True, 'ready': True, 'latency_ms': dom_latency_ms},
        'latency_ms': latency_ms,
        'network_error': False,
        'timed_out': False,
    }


def _make_plan_doc(entries, *, limits=None, url=TARGET_URL, domain=TARGET_DOMAIN,
                   echo_url=ECHO_URL, ready_selector=READY_SELECTOR,
                   ready_text=READY_TEXT, ready_state='visible', owner_meta=OWNER_META):
    doc = {
        'schema': region_run.PLAN_SCHEMA,
        'url': url,
        'domain': domain,
        'echo_url': echo_url,
        'ready_selector': ready_selector,
        'ready_text': ready_text,
        'ready_state': ready_state,
        'owner_meta': owner_meta,
        'profile': {
            'schema': 1,
            'host': '127.0.0.1',
            'ports': [
                {'name': name, 'port': port, 'country': country}
                for name, port, country in entries
            ],
        },
    }
    if limits is not None:
        doc['limits'] = limits
    return doc


class BaseCase(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(self.guard, []))
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def write_json(self, name, doc):
        path = self.tmp / name
        path.write_text(json.dumps(doc), encoding='utf-8')
        return path

    def write_country_db(self, name, rows, *, compressed=True):
        lines = ''.join(f'{ip},{ip},{country}\n' for country, ip in rows)
        path = self.tmp / name
        if compressed:
            path.write_bytes(gzip.compress(lines.encode('utf-8')))
        else:
            path.write_text(lines, encoding='utf-8')
        return path

    def write_group_ports(self, folder_name, entries):
        data_dir = self.tmp / folder_name
        data_dir.mkdir(parents=True, exist_ok=True)
        doc = {
            'schema': 1,
            'groups': [{'port': port, 'country': country} for _name, port, country in entries],
        }
        (data_dir / 'group-ports.json').write_text(json.dumps(doc), encoding='utf-8')
        return data_dir


class PreviewTests(BaseCase):
    def test_preview_without_confirm_owner_and_without_db_makes_zero_calls(self):
        entries = (
            ('edge-de-1', 8901, 'DE'),
            ('edge-de-2', 8902, 'DE'),
            ('edge-us-1', 8903, 'US'),
        )
        plan_path = self.write_json(
            'plan.json',
            _make_plan_doc(entries, limits={'samples': 2, 'echo_timeout_s': 8.0, 'batch_size': 2, 'max_requests': 25}),
        )

        called = []

        def fail_fetch(*_args):
            called.append('fetch')
            raise AssertionError('fetch must not run during preview')

        def fail_connect(*_args):
            called.append('connect')
            raise AssertionError('connect must not run during preview')

        def fail_runner(*_args):
            called.append('runner')
            raise AssertionError('runner must not run during preview')

        stdout = io.StringIO()
        stderr = io.StringIO()
        rc = region_run.main(
            ['--plan', str(plan_path)],
            fetch=fail_fetch,
            connect=fail_connect,
            runner=fail_runner,
            stdout=stdout,
            stderr=stderr,
        )
        self.assertEqual(rc, region_run.EXIT_OK)
        self.assertEqual(stderr.getvalue(), '')
        self.assertEqual(called, [])

        doc = json.loads(stdout.getvalue())
        self.assertEqual(doc['schema'], region_run.PREVIEW_SCHEMA)
        self.assertEqual(doc['mode'], 'preview')
        self.assertEqual(doc['network_requests_made'], 0)
        self.assertFalse(doc['ready'])
        self.assertEqual(doc['missing'], ['confirm_owner', 'country_db'])
        self.assertEqual(doc['checks'], {
            'plan_valid': True,
            'owner_confirmed': False,
            'country_db_loaded': False,
            'group_ports_checked': False,
            'cafile_provided': False,
        })
        self.assertTrue(doc['profile']['fixed'])
        self.assertFalse(doc['profile']['auto_substitution'])
        self.assertEqual(doc['profile']['countries'], ['DE', 'US'])
        self.assertEqual(doc['profile']['ports_per_country'], {'DE': 2, 'US': 1})
        self.assertEqual(doc['profile']['slots'], [
            {'slot': 1, 'label': 'de-main', 'country': 'DE'},
            {'slot': 2, 'label': 'de-2', 'country': 'DE'},
            {'slot': 3, 'label': 'us-main', 'country': 'US'},
        ])
        self.assertEqual(doc['limits']['concurrency'], 1)
        self.assertEqual(doc['limits']['planned_batches'], 2)
        self.assertEqual(doc['estimated_cost'], {
            'max_echo_requests': 6,
            'max_browser_ports': 3,
            'max_browser_requests': 75,
            'max_total_requests': 81,
            'worst_case_seconds': 228,
        })
        self.assertTrue(doc['readiness']['tls_verified'])
        self.assertTrue(doc['readiness']['isolated_context_per_port'])
        self.assertTrue(doc['readiness']['only_verified_countries_opened'])

    def test_preview_with_db_data_cafile_text_and_output_file(self):
        entries = (('de-op', 8901, 'DE'), ('us-op', 8902, 'US'))
        plan_path = self.write_json('plan.json', _make_plan_doc(entries))
        db_path = self.write_country_db('dbip.csv.gz', [('DE', '5.9.10.1'), ('US', '5.9.10.2')], compressed=True)
        data_dir = self.write_group_ports('data', entries)
        cafile = self.tmp / 'ca.pem'
        cafile.write_text('-----BEGIN CERTIFICATE-----\nFAKE\n-----END CERTIFICATE-----\n', encoding='utf-8')
        out_path = self.tmp / 'preview.txt'

        stdout = io.StringIO()
        stderr = io.StringIO()
        rc = region_run.main(
            [
                '--plan', str(plan_path),
                '--country-db', str(db_path),
                '--data', str(data_dir),
                '--cafile', str(cafile),
                '--format', 'text',
                '--output', str(out_path),
            ],
            stdout=stdout,
            stderr=stderr,
        )
        self.assertEqual(rc, region_run.EXIT_OK)
        self.assertEqual(stdout.getvalue(), '')
        self.assertEqual(stderr.getvalue(), '')
        self.assertEqual(stat.S_IMODE(out_path.stat().st_mode), 0o666 if os.name == 'nt' else 0o600)
        text = out_path.read_text(encoding='utf-8')
        self.assertIn('region-run preview: 2 countries (2 ports) | ready=no', text)
        self.assertIn('missing: confirm_owner', text)
        self.assertIn('countries: DE,US', text)


class EndToEndExecutionTests(BaseCase):
    def test_clean_two_and_twenty_countries_with_csv_and_gz_db(self):
        # 2 countries with uncompressed CSV DB
        entries_2 = (('de-a', 8901, 'DE'), ('us-a', 8902, 'US'))
        plan_2 = self.write_json('plan2.json', _make_plan_doc(entries_2, limits={'delay_ms': 0}))
        db_2 = self.write_country_db('db2.csv', [('DE', '5.9.10.1'), ('US', '5.9.10.2')], compressed=False)
        data_2 = self.write_group_ports('data2', entries_2)
        echo_2 = {8901: (200, b'5.9.10.1'), 8902: (200, b'{"ip": "5.9.10.2"}')}
        runner_calls_2 = []

        def fake_runner_2(port, slot, config, timeout_s):
            runner_calls_2.append((port, slot))
            return _ok_slot(latency_ms=250 if port == 8901 else 510)

        out_2 = io.StringIO()
        err_2 = io.StringIO()
        rc_2 = region_run.main(
            [
                '--plan', str(plan_2),
                '--country-db', str(db_2),
                '--confirm-owner', TARGET_DOMAIN,
                '--data', str(data_2),
            ],
            now=NOW,
            connect=lambda port, timeout: True,
            fetch=lambda port, url, timeout: echo_2[port],
            runner=fake_runner_2,
            stdout=out_2,
            stderr=err_2,
        )
        self.assertEqual(rc_2, region_run.EXIT_OK)
        self.assertEqual(err_2.getvalue(), '')
        self.assertEqual(runner_calls_2, [(8901, 1), (8902, 2)])
        rep_2 = json.loads(out_2.getvalue())
        self.assertEqual(rep_2['schema'], 'region-report/1')
        self.assertTrue(rep_2['sources']['linked'])
        self.assertEqual(rep_2['totals']['countries'], 2)
        self.assertEqual(rep_2['totals']['open'], 2)
        self.assertEqual(rep_2['comparison']['fastest_ok_country'], 'DE')
        self.assertEqual(rep_2['comparison']['slowest_ok_country'], 'US')

        # 20 countries with gzipped DB
        entries_20 = tuple((f'node-{i}', 9001 + i, code) for i, code in enumerate(COUNTRIES_20))
        plan_20 = self.write_json('plan20.json', _make_plan_doc(entries_20, limits={'delay_ms': 0}))
        db_20 = self.write_country_db(
            'db20.csv.gz',
            [(code, f'5.9.20.{10 + i}') for i, code in enumerate(COUNTRIES_20)],
            compressed=True,
        )
        echo_20 = {9001 + i: (200, f'5.9.20.{10 + i}'.encode()) for i in range(20)}

        out_20 = io.StringIO()
        rc_20 = region_run.main(
            ['--plan', str(plan_20), '--country-db', str(db_20), '--confirm-owner', TARGET_DOMAIN],
            now=NOW,
            connect=lambda port, timeout: True,
            fetch=lambda port, url, timeout: echo_20[port],
            runner=lambda port, slot, config, timeout_s: _ok_slot(latency_ms=100 + slot * 10),
            stdout=out_20,
            stderr=io.StringIO(),
        )
        self.assertEqual(rc_20, region_run.EXIT_OK)
        rep_20 = json.loads(out_20.getvalue())
        self.assertEqual(rep_20['totals']['countries'], 20)
        self.assertEqual(rep_20['totals']['open'], 20)

    def test_unverified_port_never_opened_and_mixed_verdicts_report_cleanly(self):
        entries = (
            ('de-op', 8901, 'DE'),
            ('fr-op', 8902, 'FR'),
            ('us-op', 8903, 'US'),
            ('gb-op', 8904, 'GB'),
            ('jp-op', 8905, 'JP'),
        )
        plan_path = self.write_json('plan.json', _make_plan_doc(entries, limits={'delay_ms': 0, 'slow_ms': 3000}))
        db_path = self.write_country_db('db.csv.gz', [
            ('DE', '5.9.10.1'),
            ('FR', '5.9.10.2'),
            ('US', '5.9.10.3'),
            ('GB', '5.9.10.4'),
        ])
        echo_map = {
            8901: (200, b'5.9.10.1'),
            8902: (200, b'5.9.10.2'),
            8903: (200, b'5.9.10.3'),
            8904: (200, b'5.9.10.4'),
            8905: (200, b'5.9.10.1'),  # returns DE IP for JP port -> country_mismatch
        }
        opened_ports = []

        def fake_runner(port, slot, config, timeout_s):
            opened_ports.append(port)
            if port == 8901:
                return _ok_slot(latency_ms=320)
            if port == 8902:
                return _ok_slot(latency_ms=3400)
            if port == 8903:
                return {
                    'status': 'failed',
                    'code': 'dom_timeout',
                    'http': {'reached': True, 'ok': True, 'status': 200, 'latency_ms': 180},
                    'dom': {'checked': True, 'ready': False, 'latency_ms': 15000},
                    'latency_ms': 15180,
                    'network_error': False,
                    'timed_out': True,
                }
            return {
                'status': 'failed',
                'code': 'connection_reset',
                'http': {'reached': False, 'ok': False, 'status': None, 'latency_ms': None},
                'dom': {'checked': False, 'ready': False, 'latency_ms': None},
                'latency_ms': 95,
                'network_error': True,
                'timed_out': False,
            }

        out_dir = self.tmp / 'out'
        out_dir.mkdir()
        out_file = out_dir / 'report.txt'

        rc = region_run.main(
            [
                '--plan', str(plan_path),
                '--country-db', str(db_path),
                '--confirm-owner', TARGET_DOMAIN,
                '--format', 'text',
                '--output', str(out_file),
            ],
            now=NOW,
            connect=lambda port, timeout: True,
            fetch=lambda port, url, timeout: echo_map[port],
            runner=fake_runner,
            stdout=io.StringIO(),
            stderr=io.StringIO(),
        )
        self.assertEqual(rc, region_run.EXIT_PROBLEMS)
        # Port 8905 (JP) was unverified and must NEVER be passed to the browser runner.
        self.assertEqual(opened_ports, [8901, 8902, 8903, 8904])
        # Only the explicitly requested output file is written to disk.
        self.assertEqual([p.name for p in out_dir.iterdir()], ['report.txt'])
        self.assertEqual(stat.S_IMODE(out_file.stat().st_mode), 0o666 if os.name == 'nt' else 0o600)

        text = out_file.read_text(encoding='utf-8')
        self.assertIn('region-report: 5 countries (5 ports)', text)
        self.assertIn('open 1 slow 1 marker_failed 1 unavailable 1 country_unverified 1 indeterminate 0', text)
        self.assertIn('country_mismatch', text)

    def test_multi_port_same_country_aggregation(self):
        entries = (('de-1', 8901, 'DE'), ('de-2', 8902, 'DE'), ('us-1', 8903, 'US'))
        plan_path = self.write_json('plan.json', _make_plan_doc(entries, limits={'delay_ms': 0, 'slow_ms': 3000}))
        db_path = self.write_country_db('db.csv.gz', [('DE', '5.9.10.1'), ('DE', '5.9.10.2'), ('US', '5.9.10.3')])
        echo_map = {8901: (200, b'5.9.10.1'), 8902: (200, b'5.9.10.2'), 8903: (200, b'5.9.10.3')}

        def fake_runner(port, slot, config, timeout_s):
            return _ok_slot(latency_ms={8901: 200, 8902: 3300, 8903: 450}[port])

        stdout = io.StringIO()
        rc = region_run.main(
            ['--plan', str(plan_path), '--country-db', str(db_path), '--confirm-owner', TARGET_DOMAIN],
            now=NOW,
            connect=lambda port, timeout: True,
            fetch=lambda port, url, timeout: echo_map[port],
            runner=fake_runner,
            stdout=stdout,
            stderr=io.StringIO(),
        )
        self.assertEqual(rc, region_run.EXIT_PROBLEMS)
        rep = json.loads(stdout.getvalue())
        by_country = {row['country']: row for row in rep['countries']}
        self.assertEqual(by_country['DE']['verdict'], 'slow')
        self.assertEqual(by_country['DE']['ports'], 2)
        self.assertEqual(by_country['DE']['open_ports'], 1)
        self.assertEqual(by_country['DE']['slow_ports'], 1)
        self.assertEqual(by_country['US']['verdict'], 'open')


class BatchAndEarlyStopTests(BaseCase):
    def test_multi_batch_binding_preserves_slots_and_inter_batch_delay(self):
        entries = (
            ('c1', 8901, 'DE'),
            ('c2', 8902, 'FR'),
            ('c3', 8903, 'US'),
            ('c4', 8904, 'GB'),
            ('c5', 8905, 'NL'),
        )
        plan_path = self.write_json(
            'plan.json',
            _make_plan_doc(entries, limits={'batch_size': 2, 'delay_ms': 100, 'slow_ms': 3000}),
        )
        db_path = self.write_country_db('db.csv.gz', [
            ('DE', '5.9.10.1'), ('FR', '5.9.10.2'), ('US', '5.9.10.3'), ('GB', '5.9.10.4'), ('NL', '5.9.10.5'),
        ])
        echo_map = {8901 + i: (200, f'5.9.10.{1 + i}'.encode()) for i in range(5)}
        seen = []
        sleeps = []

        def fake_runner(port, slot, config, timeout_s):
            seen.append((tuple(config.ports), port, slot))
            return _ok_slot(latency_ms=100 * (port - 8900))

        stdout = io.StringIO()
        rc = region_run.main(
            ['--plan', str(plan_path), '--country-db', str(db_path), '--confirm-owner', TARGET_DOMAIN],
            now=NOW,
            connect=lambda port, timeout: True,
            fetch=lambda port, url, timeout: echo_map[port],
            runner=fake_runner,
            sleep=lambda s: sleeps.append(round(s, 3)),
            monotonic=lambda: 1000.0,
            stdout=stdout,
            stderr=io.StringIO(),
        )
        self.assertEqual(rc, region_run.EXIT_OK)
        self.assertEqual(seen, [
            ((8901, 8902), 8901, 1),
            ((8901, 8902), 8902, 2),
            ((8903, 8904), 8903, 1),
            ((8903, 8904), 8904, 2),
            ((8905,), 8905, 1),
        ])
        # 2 intra-batch pauses + 2 inter-batch pauses
        self.assertEqual(sleeps, [0.1, 0.1, 0.1, 0.1])
        rep = json.loads(stdout.getvalue())
        self.assertEqual(rep['sources']['browser_checks'], 3)
        self.assertTrue(rep['sources']['linked'])
        by_country = {row['country']: row['latency_ms'] for row in rep['countries']}
        self.assertEqual(by_country, {'DE': 100, 'FR': 200, 'US': 300, 'GB': 400, 'NL': 500})

    def test_early_stop_refusal_and_total_timeout_prevent_subsequent_batches(self):
        entries = (('c1', 8901, 'DE'), ('c2', 8902, 'FR'), ('c3', 8903, 'US'), ('c4', 8904, 'GB'))
        plan_path = self.write_json(
            'plan.json',
            _make_plan_doc(entries, limits={'batch_size': 2, 'delay_ms': 0, 'total_timeout_s': 20.0}),
        )
        db_path = self.write_country_db('db.csv.gz', [
            ('DE', '5.9.10.1'), ('FR', '5.9.10.2'), ('US', '5.9.10.3'), ('GB', '5.9.10.4'),
        ])
        echo_map = {8901 + i: (200, f'5.9.10.{1 + i}'.encode()) for i in range(4)}

        # Case A: 403 refusal on batch 1 slot 1 -> batch 2 never runs
        called_refusal = []

        def refusal_runner(port, slot, config, timeout_s):
            called_refusal.append(port)
            return {
                'status': 'refused',
                'code': 'service_refused',
                'http': {'reached': True, 'ok': False, 'status': 403, 'latency_ms': 90},
                'dom': {'checked': False, 'ready': False, 'latency_ms': None},
                'latency_ms': 90,
                'network_error': False,
                'timed_out': False,
            }

        out_refusal = io.StringIO()
        rc_refusal = region_run.main(
            ['--plan', str(plan_path), '--country-db', str(db_path), '--confirm-owner', TARGET_DOMAIN],
            now=NOW,
            connect=lambda port, timeout: True,
            fetch=lambda port, url, timeout: echo_map[port],
            runner=refusal_runner,
            stdout=out_refusal,
            stderr=io.StringIO(),
        )
        self.assertEqual(rc_refusal, region_run.EXIT_PROBLEMS)
        self.assertEqual(called_refusal, [8901])
        rep_refusal = json.loads(out_refusal.getvalue())
        self.assertTrue(rep_refusal['sources']['stopped_early'])
        self.assertEqual(rep_refusal['sources']['stop_codes'], ['service_refused'])
        by_country = {row['country']: row for row in rep_refusal['countries']}
        self.assertEqual(by_country['DE']['verdict'], 'unavailable')
        self.assertEqual(by_country['FR']['verdict'], 'indeterminate')
        self.assertEqual(by_country['US']['verdict'], 'indeterminate')
        self.assertEqual(by_country['US']['reasons'], ['browser_result_missing'])

        # Case B: total_timeout_s budget drops below 5s before batch 2 -> batch 2 skipped
        clock = {'t': 100.0}
        called_timeout = []

        def fake_monotonic():
            return clock['t']

        def timeout_runner(port, slot, config, timeout_s):
            called_timeout.append(port)
            clock['t'] += 9.0  # after 2 ports: +18s => 2s remaining (< 5s min)
            return _ok_slot(latency_ms=200)

        out_timeout = io.StringIO()
        rc_timeout = region_run.main(
            ['--plan', str(plan_path), '--country-db', str(db_path), '--confirm-owner', TARGET_DOMAIN],
            now=NOW,
            connect=lambda port, timeout: True,
            fetch=lambda port, url, timeout: echo_map[port],
            runner=timeout_runner,
            monotonic=fake_monotonic,
            stdout=out_timeout,
            stderr=io.StringIO(),
        )
        self.assertEqual(rc_timeout, region_run.EXIT_PROBLEMS)
        self.assertEqual(called_timeout, [8901, 8902])
        rep_timeout = json.loads(out_timeout.getvalue())
        self.assertEqual(rep_timeout['totals']['open'], 2)
        self.assertEqual(rep_timeout['totals']['indeterminate'], 2)


class FailureAndSecurityTests(BaseCase):
    def test_zero_verified_countries_returns_problem_and_never_succeeds(self):
        entries = (('de', 8901, 'DE'), ('us', 8902, 'US'))
        plan_path = self.write_json('plan.json', _make_plan_doc(entries))
        db_path = self.write_country_db('db.csv.gz', [('DE', '5.9.10.1')])
        runner_calls = []

        stdout = io.StringIO()
        rc = region_run.main(
            ['--plan', str(plan_path), '--country-db', str(db_path), '--confirm-owner', TARGET_DOMAIN],
            now=NOW,
            connect=lambda port, timeout: port == 8902,
            fetch=lambda port, url, timeout: (403, b''),
            runner=lambda *_args: runner_calls.append(1),
            stdout=stdout,
            stderr=io.StringIO(),
        )
        self.assertEqual(rc, region_run.EXIT_PROBLEMS)
        self.assertEqual(runner_calls, [])
        rep = json.loads(stdout.getvalue())
        self.assertEqual(rep['totals']['open'], 0)
        self.assertEqual(rep['totals']['country_unverified'], 2)
        self.assertEqual(rep['sources']['browser_checks'], 0)

    def test_playwright_missing_and_time_gap_failures(self):
        entries = (('de', 8901, 'DE'), ('us', 8902, 'US'))
        plan_path = self.write_json(
            'plan.json',
            _make_plan_doc(entries, limits={'delay_ms': 0, 'max_gap_seconds': 60, 'max_age_seconds': 120}),
        )
        db_path = self.write_country_db('db.csv.gz', [('DE', '5.9.10.1'), ('US', '5.9.10.2')])
        echo_map = {8901: (200, b'5.9.10.1'), 8902: (200, b'5.9.10.2')}
        out_missing = self.tmp / 'should-not-exist.json'

        def raise_missing(*_args):
            raise browser_check.BrowserCheckError('playwright_missing', instruction=browser_check.PLAYWRIGHT_INSTRUCTIONS)

        err = io.StringIO()
        rc_pw = region_run.main(
            [
                '--plan', str(plan_path),
                '--country-db', str(db_path),
                '--confirm-owner', TARGET_DOMAIN,
                '--output', str(out_missing),
            ],
            now=NOW,
            connect=lambda port, timeout: True,
            fetch=lambda port, url, timeout: echo_map[port],
            runner=raise_missing,
            stdout=io.StringIO(),
            stderr=err,
        )
        self.assertEqual(rc_pw, region_run.EXIT_INPUT)
        self.assertFalse(out_missing.exists())
        err_doc = json.loads(err.getvalue())
        self.assertEqual(err_doc['error'], 'playwright_missing')
        self.assertIn('Playwright', err_doc['instruction'])

        # Time gap exceeded between geo check and browser check -> indeterminate, exit 1
        ticks = iter([NOW, NOW + 120, NOW + 125])
        out_gap = io.StringIO()
        rc_gap = region_run.main(
            ['--plan', str(plan_path), '--country-db', str(db_path), '--confirm-owner', TARGET_DOMAIN],
            now=lambda: next(ticks),
            connect=lambda port, timeout: True,
            fetch=lambda port, url, timeout: echo_map[port],
            runner=lambda port, slot, config, timeout_s: _ok_slot(latency_ms=200),
            stdout=out_gap,
            stderr=io.StringIO(),
        )
        self.assertEqual(rc_gap, region_run.EXIT_PROBLEMS)
        rep_gap = json.loads(out_gap.getvalue())
        self.assertFalse(rep_gap['freshness']['fresh'])
        self.assertIn('run_time_gap_exceeded', rep_gap['freshness']['issues'])
        self.assertEqual(rep_gap['totals']['indeterminate'], 2)

    def test_validation_and_security_rejections(self):
        entries = (('de', 8901, 'DE'), ('us', 8902, 'US'))
        plan_path = self.write_json('plan.json', _make_plan_doc(entries))
        db_path = self.write_country_db('db.csv.gz', [('DE', '5.9.10.1'), ('US', '5.9.10.2')])

        def run_err(argv):
            err = io.StringIO()
            rc = region_run.main(argv, stdout=io.StringIO(), stderr=err)
            self.assertEqual(rc, region_run.EXIT_INPUT)
            return json.loads(err.getvalue())['error']

        # Wrong confirm_owner / missing country_db
        self.assertEqual(
            run_err(['--plan', str(plan_path), '--country-db', str(db_path), '--confirm-owner', 'wrong.example']),
            'ownership_confirmation_mismatch',
        )
        self.assertEqual(
            run_err(['--plan', str(plan_path), '--confirm-owner', TARGET_DOMAIN]),
            'country_db_required',
        )

        # confirm_owner inside plan
        bad_confirm = self.write_json('bad-confirm.json', dict(_make_plan_doc(entries), confirm_owner=TARGET_DOMAIN))
        self.assertEqual(run_err(['--plan', str(bad_confirm)]), 'confirm_owner_cli_only')

        # Secrets inside plan
        for idx, mutator in enumerate((
            lambda d: dict(d, url='https://app.site-owner.example/checkout?token=secret123'),
            lambda d: dict(d, echo_url='https://user:pass@echo.site-owner.example/ip'),
            lambda d: dict(d, owner_meta='Bearer abcdef1234567890'),
            lambda d: dict(d, api_key='sk_test_123456'),
        )):
            p = self.write_json(f'secret-{idx}.json', mutator(_make_plan_doc(entries)))
            self.assertEqual(run_err(['--plan', str(p)]), 'plan_contains_secret')

        # Symlinks refused
        sym_plan = self.tmp / 'sym-plan.json'
        sym_plan.symlink_to(plan_path)
        self.assertEqual(run_err(['--plan', str(sym_plan)]), 'plan_symlink')

        sym_db = self.tmp / 'sym-db.csv.gz'
        sym_db.symlink_to(db_path)
        self.assertEqual(run_err(['--plan', str(plan_path), '--country-db', str(sym_db)]), 'country_db_symlink')

        # Existing output refused
        existing = self.tmp / 'existing.json'
        existing.write_text('keep', encoding='utf-8')
        self.assertEqual(run_err(['--plan', str(plan_path), '--output', str(existing)]), 'output_exists')
        self.assertEqual(existing.read_text(encoding='utf-8'), 'keep')

        # Duplicate JSON key & NaN
        dup_plan = self.tmp / 'dup.json'
        dup_plan.write_text('{"schema":"region-run-plan/1","schema":"region-run-plan/1"}', encoding='utf-8')
        self.assertEqual(run_err(['--plan', str(dup_plan)]), 'plan_invalid_json')

        nan_plan = self.tmp / 'nan.json'
        nan_plan.write_text('{"schema":"region-run-plan/1","limits":{"samples":NaN}}', encoding='utf-8')
        self.assertEqual(run_err(['--plan', str(nan_plan)]), 'plan_invalid_json')

        # Bad country counts, host, selector, bool limit, group-ports mismatch
        one_country = self.write_json('one-cc.json', _make_plan_doc((('de1', 8901, 'DE'), ('de2', 8902, 'DE'))))
        self.assertEqual(run_err(['--plan', str(one_country)]), 'too_few_countries')

        too_many_cc = tuple((f'n{i}', 9001 + i, c) for i, c in enumerate(COUNTRIES_20 + ('DK',)))
        self.assertEqual(run_err(['--plan', str(self.write_json('21cc.json', _make_plan_doc(too_many_cc)))]), 'too_many_countries')

        bad_host = _make_plan_doc(entries)
        bad_host['profile']['host'] = '192.0.2.1'
        self.assertEqual(run_err(['--plan', str(self.write_json('bad-host.json', bad_host))]), 'host_not_loopback')

        bad_sel = self.write_json('bad-sel.json', _make_plan_doc(entries, ready_selector='title'))
        self.assertEqual(run_err(['--plan', str(bad_sel)]), 'header_only_selector_forbidden')

        bad_bool = self.write_json('bad-bool.json', _make_plan_doc(entries, limits={'echo_timeout_s': True}))
        self.assertEqual(run_err(['--plan', str(bad_bool)]), 'invalid_echo_timeout')

        bad_data = self.write_group_ports('bad-data', (('de', 8901, 'NL'), ('us', 8902, 'US')))
        self.assertEqual(run_err(['--plan', str(plan_path), '--data', str(bad_data)]), 'group_country_differs')

    def test_zero_leakage_and_completion_compatibility(self):
        entries = (('secret-node-de', 8901, 'DE'), ('secret-node-us', 8902, 'US'))
        plan_path = self.write_json('secret-plan-name.json', _make_plan_doc(entries))
        db_path = self.write_country_db('secret-db.csv.gz', [('DE', '5.9.77.1'), ('US', '5.9.88.2')])
        echo_map = {8901: (200, b'5.9.77.1'), 8902: (200, b'5.9.88.2')}

        preview_json = io.StringIO()
        self.assertEqual(region_run.main(['--plan', str(plan_path), '--country-db', str(db_path)], stdout=preview_json, stderr=io.StringIO()), 0)
        preview_text = io.StringIO()
        self.assertEqual(region_run.main(['--plan', str(plan_path), '--format', 'text'], stdout=preview_text, stderr=io.StringIO()), 0)

        live_json = io.StringIO()
        self.assertEqual(
            region_run.main(
                ['--plan', str(plan_path), '--country-db', str(db_path), '--confirm-owner', TARGET_DOMAIN],
                now=NOW,
                connect=lambda port, timeout: True,
                fetch=lambda port, url, timeout: echo_map[port],
                runner=lambda port, slot, config, timeout_s: _ok_slot(latency_ms=210),
                stdout=live_json,
                stderr=io.StringIO(),
            ),
            0,
        )
        live_text = io.StringIO()
        self.assertEqual(
            region_run.main(
                ['--plan', str(plan_path), '--country-db', str(db_path), '--confirm-owner', TARGET_DOMAIN, '--format', 'text'],
                now=NOW,
                connect=lambda port, timeout: True,
                fetch=lambda port, url, timeout: echo_map[port],
                runner=lambda port, slot, config, timeout_s: _ok_slot(latency_ms=210),
                stdout=live_text,
                stderr=io.StringIO(),
            ),
            0,
        )
        err_out = io.StringIO()
        self.assertEqual(region_run.main(['--plan', str(plan_path), '--confirm-owner', 'other.example'], stderr=err_out, stdout=io.StringIO()), 2)

        all_outputs = '\n'.join([
            preview_json.getvalue(),
            preview_text.getvalue(),
            live_json.getvalue(),
            live_text.getvalue(),
            err_out.getvalue(),
        ])
        for forbidden in (
            '5.9.77.1',
            '5.9.88.2',
            '127.0.0.1',
            '8901',
            '8902',
            'secret-node-de',
            'secret-node-us',
            'secret-plan-name',
            'secret-db',
            ECHO_URL,
            TARGET_URL,
            TARGET_DOMAIN,
            'other.example',
            READY_SELECTOR,
            READY_TEXT,
            OWNER_META,
            'db-ip.com',
            str(self.tmp),
        ):
            self.assertNotIn(forbidden, all_outputs)

        parser = region_run._parser()
        for action in parser._actions:
            for flag in action.option_strings:
                self.assertRegex(flag, r'^[\w-]+$')
                self.assertNotIn(flag, ('--status', '--confirm', '--archive', '--local'))
            if action.choices:
                for choice in action.choices:
                    self.assertRegex(str(choice), r'^[\w-]+$')


class NonDisclosingErrors(BaseCase):
    def test_bad_echo_and_unknown_account_paths_cannot_raise_or_leak_details(self):
        plan = _make_plan_doc([('one', 8901, 'DE'), ('two', 8902, 'FR')])
        for url in ('https://[PRIVATE', 'https://owner.invalid:0/PRIVATE', 'https://owner.invalid/PRIVATE#x'):
            plan['echo_url'] = url
            path = self.write_json('PRIVATE.json', plan)
            out, err = io.StringIO(), io.StringIO()
            self.assertEqual(region_run.main(['--plan', str(path)], stdout=out, stderr=err), 2)
            self.assertEqual(out.getvalue(), '')
            self.assertNotIn('PRIVATE', err.getvalue())
            self.assertTrue(json.loads(err.getvalue())['error'])

    def test_compressed_country_database_has_a_bounded_decoded_size(self):
        from unittest.mock import patch
        db = self.write_country_db('PRIVATE.csv.gz', [('DE', '192.0.2.1')]*200)
        with patch.object(region_run, 'MAX_DECODED_BYTES', 300):
            with self.assertRaisesRegex(region_run.RegionRunError, 'country_db_too_large'):
                region_run.load_country_db(db)
        with patch.object(region_run, 'MAX_COUNTRY_RANGES', 32):
            with self.assertRaisesRegex(region_run.RegionRunError, 'country_db_too_large'):
                region_run.load_country_db(db)

    def test_malformed_linked_result_has_only_a_fixed_error(self):
        from unittest.mock import patch
        path = self.write_json('PRIVATE.json', _make_plan_doc([('one', 8901, 'DE'), ('two', 8902, 'FR')]))
        with patch.object(region_run, 'execute', side_effect=ValueError('PRIVATE')):
            out, err = io.StringIO(), io.StringIO()
            self.assertEqual(region_run.main(['--plan',str(path),'--confirm-owner',TARGET_DOMAIN],
                                             stdout=out, stderr=err), 2)
            self.assertEqual(out.getvalue(), '')
            self.assertNotIn('PRIVATE', err.getvalue())
            self.assertEqual(json.loads(err.getvalue())['error'], 'run_invalid')


if __name__ == '__main__':
    unittest.main()
