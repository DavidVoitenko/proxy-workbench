# SPDX-License-Identifier: GPL-3.0-only
"""Offline tests for packaging/fresh_opens.py, publishing fallback, signing and workflow step."""
from __future__ import annotations

import base64
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from textwrap import dedent
import types
import unittest
from tests.support.unix_text import setUpModule  # noqa: F401  unittest calls it

ROOT = Path(__file__).resolve().parents[3]


def _load(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


fresh_opens = _load('fresh_opens', 'packaging/fresh_opens.py')
fresh_readme = _load('fresh_readme', 'packaging/fresh_readme.py')
fresh_sign = _load('fresh_sign', 'packaging/fresh_sign.py')

WORKFLOW = (ROOT / '.github/workflows/fresh-servers.yml').read_text(encoding='utf-8')
UUID = '11111111-1111-4111-8111-111111111111'
COUNTRIES = ('DE', 'NL', 'FR', 'GB', 'JP', 'US', 'CA', 'PL', 'SE', 'NO', 'FI', 'ES')


def _link(ip: str, code: str, name: str, ms: int = 80, kind: str = 'trojan') -> str:
    flag = ''.join(chr(0x1F1E6 + ord(ch) - ord('A')) for ch in code)
    title = f'{flag} {name} {ms} ms'
    if kind == 'vmess':
        body = json.dumps({'v': '2', 'ps': title, 'add': ip, 'port': '443', 'id': UUID}).encode('utf-8')
        return 'vmess://' + base64.b64encode(body).decode('ascii')
    if kind == 'vless':
        return f'vless://{UUID}@{ip}:443?security=tls&sni=sni.example#{title.replace(" ", "%20")}'
    return f'trojan://secretpass@{ip}:443?sni=sni.example#{title.replace(" ", "%20")}'


def _sample_opens_doc(checked_at: str) -> dict:
    return {
        'schema': 1,
        'checked_at': checked_at,
        'services': [{'id': 'chatgpt', 'name': 'ChatGPT'}, {'id': 'claude', 'name': 'Claude'}],
        'countries': {
            'DE': {
                'chatgpt': {'asked': 3, 'opened': 3, 'refused': 0},
                'claude': {'asked': 3, 'opened': 2, 'refused': 1},
            }
        },
    }


def _write_minimal_fresh(folder: Path, checked_at: str = '2026-12-25T12:00:00Z') -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'fresh.txt').write_text(_link('198.51.100.1', 'DE', 'Germany', 80) + '\n', encoding='utf-8')
    (folder / 'fresh.json').write_text(json.dumps({
        'schema': 1,
        'checked_at': checked_at,
        'asked': 10,
        'opened': 2,
        'answered': 1,
        'published': 1,
        'countries': {'DE': 1},
    }), encoding='utf-8')


class RulesAndSelection(unittest.TestCase):
    def test_load_service_rules_uses_desktop_catalog(self):
        meta, needs, trace = fresh_opens.load_service_rules()
        self.assertEqual([item['id'] for item in meta], ['chatgpt', 'claude', 'gemini', 'copilot'])
        self.assertEqual([item['ID'] for item in needs], ['chatgpt', 'claude', 'gemini', 'copilot'])
        self.assertTrue(trace.startswith('https://'))
        for rule in needs:
            self.assertIsInstance(rule['Decides'], bool)
            self.assertIsInstance(rule['Outside'], list)
            self.assertIsInstance(rule['Refusals'], list)
            self.assertTrue(rule['Probes'])
            for probe in rule['Probes']:
                self.assertTrue(probe['URL'].startswith('https://'))
                self.assertIn(probe['Method'], ('GET', 'HEAD'))
                self.assertTrue(probe['Statuses'])

    def test_load_list_servers_and_pick_servers_subnet_diversity(self):
        text = '\n'.join([
            '# signed 1 fresh.txt',
            '#profile-update-interval: 6',
            _link('198.51.100.1', 'DE', 'Germany', 40, 'trojan'),
            _link('198.51.100.2', 'DE', 'Germany', 50, 'vless'),
            _link('203.0.113.1', 'DE', 'Germany', 60, 'vmess'),
            _link('45.10.20.1', 'DE', 'Germany', 70, 'trojan'),
            # Duplicate of first DE server must be ignored.
            _link('198.51.100.1', 'DE', 'Germany', 99, 'trojan'),
            # Only one subnet for AL: keeps up to 3 anyway.
            _link('45.20.1.1', 'AL', 'Albania', 110),
            _link('45.20.1.2', 'AL', 'Albania', 120),
            _link('45.20.1.3', 'AL', 'Albania', 130),
            _link('45.20.1.4', 'AL', 'Albania', 140),
            # Bad or non-country entries skipped.
            'broken://not-a-link',
            _link('45.30.1.1', 'XX', 'Unknown', 10),
            '',
        ])
        by_country = fresh_opens.load_list_servers(text)
        self.assertEqual(list(by_country), ['AL', 'DE'])
        self.assertEqual(len(by_country['DE']), 4)
        self.assertEqual(len(by_country['AL']), 4)

        picked = fresh_opens.pick_servers(by_country, per_country=3)
        self.assertEqual(len(picked), 6)
        # Round-robin interleaving across sorted countries (AL, DE).
        self.assertEqual([n.server for n in picked], [
            '45.20.1.1', '198.51.100.1',
            '45.20.1.2', '203.0.113.1',
            '45.20.1.3', '45.10.20.1',
        ])


class CountingAndSanitizing(unittest.TestCase):
    def test_summarize_distinguishes_opened_refused_and_other_codes(self):
        meta = [
            {'id': 'chatgpt', 'name': 'ChatGPT'},
            {'id': 'claude', 'name': 'Claude'},
            {'id': 'gemini', 'name': 'Gemini'},
            {'id': 'copilot', 'name': 'Copilot'},
        ]
        other_codes = (
            'site_unreachable', 'throttled', 'site_captcha', 'site_refused',
            'site_rate_limited', 'site_error', 'site_unclear', 'block_page', 'tls_intercepted',
        )
        observations = [
            fresh_opens.OpensObservation('NL', {'chatgpt': '', 'claude': 'site_country', 'gemini': 'site_captcha', 'copilot': ''}),
            fresh_opens.OpensObservation('DE', {'chatgpt': '', 'claude': 'site_country', 'gemini': 'throttled', 'copilot': 'site_unreachable'}),
        ]
        for code in other_codes:
            observations.append(fresh_opens.OpensObservation('DE', {'chatgpt': code}))

        doc = fresh_opens.summarize_opens(observations, meta, checked_at='2026-12-25T12:00:00Z')
        self.assertEqual(doc['schema'], 1)
        self.assertEqual(doc['checked_at'], '2026-12-25T12:00:00Z')
        self.assertEqual(list(doc['countries']), ['DE', 'NL'])
        self.assertEqual(doc['countries']['DE'], {
            'chatgpt': {'asked': 1 + len(other_codes), 'opened': 1, 'refused': 0},
            'claude': {'asked': 1, 'opened': 0, 'refused': 1},
            'gemini': {'asked': 1, 'opened': 0, 'refused': 0},
            'copilot': {'asked': 1, 'opened': 0, 'refused': 0},
        })
        self.assertEqual(doc['countries']['NL'], {
            'chatgpt': {'asked': 1, 'opened': 1, 'refused': 0},
            'claude': {'asked': 1, 'opened': 0, 'refused': 1},
            'gemini': {'asked': 1, 'opened': 0, 'refused': 0},
            'copilot': {'asked': 1, 'opened': 1, 'refused': 0},
        })

    def test_parse_rows_and_sanitize_reject_invalid_and_hostile_data(self):
        raw = json.dumps([
            'junk',
            {'at': True, 'country': 'DE', 'answers': {'chatgpt': ''}},
            {'at': 99, 'country': 'DE', 'answers': {'chatgpt': ''}},
            {'at': 0, 'country': 'XX', 'answers': {'chatgpt': ''}},
            {'at': 0, 'country': 'de', 'answers': {'chatgpt': '', 'unknown': '', 'claude': 123}},
        ])
        rows = fresh_opens._parse_opens_rows(raw, 2, ('chatgpt', 'claude'))
        self.assertEqual(rows, [fresh_opens.OpensObservation('DE', {'chatgpt': ''})])

        self.assertIsNone(fresh_opens.sanitize_opens(None))
        self.assertIsNone(fresh_opens.sanitize_opens({'schema': True, 'checked_at': '2026-12-25T12:00:00Z'}))
        self.assertIsNone(fresh_opens.sanitize_opens({
            'schema': 1,
            'checked_at': 'not-a-date',
            'services': [{'id': 'chatgpt', 'name': 'ChatGPT'}],
            'countries': {'DE': {'chatgpt': {'asked': 1, 'opened': 1, 'refused': 0}}},
        }))
        clean = fresh_opens.sanitize_opens({
            'schema': 1,
            'checked_at': '2026-12-25T12:00:00Z',
            'extra': '198.51.100.1',
            'services': [{'id': 'chatgpt', 'name': 'ChatGPT'}],
            'countries': {
                'DE': {'chatgpt': {'asked': 3, 'opened': 2, 'refused': 1}, 'evil': {'asked': 1, 'opened': 1, 'refused': 0}},
                'XX': {'chatgpt': {'asked': 3, 'opened': 3, 'refused': 0}},
                'NL': {'chatgpt': {'asked': 2, 'opened': 2, 'refused': 1}},  # opened + refused > asked
                'FR': {'chatgpt': {'asked': True, 'opened': 1, 'refused': 0}},
            },
        })
        self.assertEqual(clean, {
            'schema': 1,
            'checked_at': '2026-12-25T12:00:00Z',
            'services': [{'id': 'chatgpt', 'name': 'ChatGPT'}],
            'countries': {'DE': {'chatgpt': {'asked': 3, 'opened': 2, 'refused': 1}}},
        })


class EngineAndCli(unittest.TestCase):
    def test_run_opens_engine_batches_budget_and_partial_failure(self):
        by_country = fresh_opens.load_list_servers('\n'.join(
            _link(f'45.10.{i}.1', code, code) for i, code in enumerate(COUNTRIES[:4])
        ))
        nodes = fresh_opens.pick_servers(by_country)
        calls = []
        clock_val = [0.0]

        def runner(cmd, *, input, capture_output, text, timeout, check):
            payload = json.loads(input)
            calls.append((cmd, len(payload['nodes']), payload['trace'].startswith('https://')))
            clock_val[0] += 40.0
            return types.SimpleNamespace(stdout=json.dumps([
                {'at': 0, 'country': 'CA', 'answers': {'chatgpt': ''}},
            ]))

        obs, asked = fresh_opens.run_opens_engine(
            Path('/fake/engine'), nodes, [{'ID': 'chatgpt'}], 'https://example.com/trace', ('chatgpt',),
            batch_size=2, budget=60, runner=runner, clock=lambda: clock_val[0],
        )
        self.assertEqual(calls, [([str(Path('/fake/engine')), '--opens'], 2, True)])
        self.assertEqual((asked, len(obs)), (2, 1))

        answers = [
            types.SimpleNamespace(stdout=json.dumps([{'at': 0, 'country': 'CA', 'answers': {'chatgpt': ''}}])),
            subprocess.TimeoutExpired('engine', 1),
        ]

        def partial_runner(*args, **kwargs):
            item = answers.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        obs, asked = fresh_opens.run_opens_engine(
            Path('/fake/engine'), nodes, [{'ID': 'chatgpt'}], 'https://example.com/trace', ('chatgpt',),
            batch_size=2, budget=600, runner=partial_runner, clock=lambda: 0.0,
        )
        self.assertEqual((asked, len(obs)), (2, 1))

    def test_main_exit_codes_and_no_addresses_in_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / 'out'
            list_path = root / 'fresh.txt'

            # Missing list -> exit 2.
            with contextlib.redirect_stderr(io.StringIO()):
                rc = fresh_opens.main(['--engine', '/fake/engine', '--list', str(list_path), '--out-dir', str(out_dir)])
            self.assertEqual(rc, 2)
            self.assertFalse((out_dir / 'opens.json').exists())

            # Write 12 countries into fresh.txt.
            secret_ips = [f'45.55.{i}.7' for i in range(len(COUNTRIES))]
            list_path.write_text('\n'.join(
                _link(ip, code, code, 60 + i) for i, (ip, code) in enumerate(zip(secret_ips, COUNTRIES))
            ) + '\n', encoding='utf-8')

            # Too few countries (< 10) -> exit 2, nothing written.
            def few_runner(cmd, *, input, **kwargs):
                return types.SimpleNamespace(stdout=json.dumps([
                    {'at': i, 'country': COUNTRIES[i], 'answers': {'chatgpt': ''}}
                    for i in range(9)
                ]))

            with contextlib.redirect_stderr(io.StringIO()):
                rc = fresh_opens.main(
                    ['--engine', '/fake/engine', '--list', str(list_path), '--out-dir', str(out_dir)],
                    runner=few_runner,
                )
            self.assertEqual(rc, 2)
            self.assertFalse((out_dir / 'opens.json').exists())

            # Hard engine failure -> exit 1, nothing written.
            def boom(*args, **kwargs):
                raise subprocess.CalledProcessError(1, args[0])

            with contextlib.redirect_stderr(io.StringIO()):
                rc = fresh_opens.main(
                    ['--engine', '/fake/engine', '--list', str(list_path), '--out-dir', str(out_dir)],
                    runner=boom,
                )
            self.assertEqual(rc, 1)
            self.assertFalse((out_dir / 'opens.json').exists())

            # 12 countries -> exit 0, valid opens.json with no addresses, IPs or links.
            def ok_runner(cmd, *, input, **kwargs):
                payload = json.loads(input)
                return types.SimpleNamespace(stdout=json.dumps([
                    {
                        'at': i,
                        'country': sorted(COUNTRIES)[i],
                        'answers': {
                            'chatgpt': '',
                            'claude': 'site_country' if i == 0 else '',
                            'gemini': 'throttled' if i == 1 else '',
                            'copilot': 'site_captcha' if i == 2 else '',
                        },
                    }
                    for i in range(len(payload['nodes']))
                ]))

            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                rc = fresh_opens.main(
                    ['--engine', '/fake/engine', '--list', str(list_path), '--out-dir', str(out_dir)],
                    runner=ok_runner,
                    now='2026-12-25T12:00:00Z',
                )
            self.assertEqual(rc, 0)
            raw_json = (out_dir / 'opens.json').read_text(encoding='utf-8')
            for ip in secret_ips:
                self.assertNotIn(ip, raw_json)
            for forbidden in ('trojan://', 'secretpass', UUID, 'sni.example'):
                self.assertNotIn(forbidden, raw_json)
            doc = json.loads(raw_json)
            self.assertEqual(doc['schema'], 1)
            self.assertEqual(doc['checked_at'], '2026-12-25T12:00:00Z')
            self.assertEqual(list(doc['countries']), sorted(COUNTRIES))
            self.assertEqual([s['id'] for s in doc['services']], ['chatgpt', 'claude', 'gemini', 'copilot'])


class PublishSignAndWorkflow(unittest.TestCase):
    def test_fresh_readme_opens_fallback_and_not_in_readme(self):
        now = '2026-12-25T12:00:00Z'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. Neither new nor prev has opens.json -> omitted.
            new_d, out_d = root / 'new1', root / 'out1'
            _write_minimal_fresh(new_d, now)
            info = fresh_readme.build_branch_files(new_d, None, out_d, now=now)
            self.assertFalse(info['has_opens'])
            self.assertFalse((out_d / 'opens.json').exists())
            self.assertNotIn('opens.json', (out_d / 'README.md').read_text(encoding='utf-8'))

            # 2. Fresh opens.json in new_dir is copied and not mentioned in README.
            new_doc = _sample_opens_doc('2026-12-25T11:50:00Z')
            (new_d / 'opens.json').write_text(json.dumps(new_doc), encoding='utf-8')
            out_new = root / 'out_new'
            info = fresh_readme.build_branch_files(new_d, None, out_new, now=now)
            self.assertTrue(info['has_opens'])
            self.assertEqual(json.loads((out_new / 'opens.json').read_text(encoding='utf-8')), new_doc)
            self.assertNotIn('opens.json', (out_new / 'README.md').read_text(encoding='utf-8'))

            # 3. Missing/corrupt new opens.json falls back to prev when younger than 24 hours.
            new_bad, prev_young, out_young = root / 'new_bad', root / 'prev_young', root / 'out_young'
            _write_minimal_fresh(new_bad, now)
            (new_bad / 'opens.json').write_text('{corrupt', encoding='utf-8')
            prev_young.mkdir()
            young_doc = _sample_opens_doc('2026-12-24T12:01:00Z')  # 23h59m old
            (prev_young / 'opens.json').write_text(json.dumps(young_doc), encoding='utf-8')
            info = fresh_readme.build_branch_files(new_bad, prev_young, out_young, now=now)
            self.assertTrue(info['has_opens'])
            self.assertEqual(json.loads((out_young / 'opens.json').read_text(encoding='utf-8')), young_doc)

            # 4. Previous opens.json that is 24 hours old or older is dropped.
            prev_old, out_old = root / 'prev_old', root / 'out_old'
            prev_old.mkdir()
            old_doc = _sample_opens_doc('2026-12-24T12:00:00Z')  # exactly 24h00m old
            (prev_old / 'opens.json').write_text(json.dumps(old_doc), encoding='utf-8')
            info = fresh_readme.build_branch_files(new_bad, prev_old, out_old, now=now)
            self.assertFalse(info['has_opens'])
            self.assertFalse((out_old / 'opens.json').exists())

    def test_fresh_sign_includes_opens_json_without_comment_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            branch = root / 'branch'
            branch.mkdir()
            (branch / 'fresh.txt').write_text('vless://u@198.51.100.1:443#DE\n', encoding='utf-8')
            opens_bytes = json.dumps(_sample_opens_doc('2026-12-25T12:00:00Z'), indent=2).encode('utf-8') + b'\n'
            (branch / 'opens.json').write_bytes(opens_bytes)

            key_path = root / 'key.priv'
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                self.assertEqual(fresh_sign.main(['new-key', str(key_path)]), 0)
            pub = stdout.getvalue().strip()
            old = os.environ.get(fresh_sign.ENV_KEY)
            os.environ[fresh_sign.ENV_KEY] = key_path.read_text(encoding='ascii')
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(fresh_sign.main(['sign', '--dir', str(branch), '--time', '2026-12-25T12:00:00Z']), 0)
            finally:
                if old is None:
                    os.environ.pop(fresh_sign.ENV_KEY, None)
                else:
                    os.environ[fresh_sign.ENV_KEY] = old

            manifest_text = (branch / 'manifest.txt').read_text(encoding='utf-8')
            paths = [line.split(' ')[2] for line in manifest_text.strip().splitlines()[2:]]
            self.assertEqual(paths, ['fresh.txt', 'opens.json'])
            self.assertEqual((branch / 'opens.json').read_bytes(), opens_bytes)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(fresh_sign.main(['verify', '--dir', str(branch), '--public-key', pub]), 0)

            (branch / 'opens.json').write_bytes(opens_bytes + b' ')
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(fresh_sign.main(['verify', '--dir', str(branch), '--public-key', pub]), 1)

    @unittest.skipIf(os.name == 'nt', 'runs the workflow shell step')
    def test_workflow_step_order_condition_and_non_failing_behavior(self):
        self.assertIn('packaging/fresh_opens.py', WORKFLOW)
        self.assertIn('opens.json', WORKFLOW.split('\n  publish:\n', 1)[1])
        self.assertLess(WORKFLOW.index('Collect and check public servers'), WORKFLOW.index('Check where services open'))
        self.assertLess(WORKFLOW.index('Check where services open'), WORKFLOW.index('Collect and check free proxies'))
        step = WORKFLOW.split('- name: Check where services open\n', 1)[1].split('      - name:', 1)[0]
        self.assertIn("if: steps.servers.outputs.ok == 'true'", step)
        script = dedent(step.split('run: |\n', 1)[1])

        for rc, expect_notice in (('0', False), ('2', True), ('1', True)):
            with self.subTest(rc=rc), tempfile.TemporaryDirectory() as tmp:
                fake_bin = Path(tmp) / 'bin'
                fake_bin.mkdir()
                fake_py = fake_bin / 'python'
                fake_py.write_text(f'#!/bin/sh\nexit {rc}\n', encoding='utf-8')
                fake_py.chmod(0o755)
                env = {
                    **os.environ,
                    'PATH': f'{fake_bin}:{os.environ.get("PATH", "")}',
                    'RUNNER_TEMP': str(tmp),
                }
                proc = subprocess.run(['bash', '-c', script], env=env, capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
                self.assertEqual('::notice::' in proc.stdout, expect_notice)


if __name__ == '__main__':
    unittest.main()
