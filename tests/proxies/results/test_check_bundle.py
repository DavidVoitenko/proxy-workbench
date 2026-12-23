"""Offline tests for declarative check bundles and MockTransport engine execution."""
from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import httpx

from proxy_workbench import __main__
from proxy_workbench.proxies.results import check_bundle as cb
from proxy_workbench.proxies.checks import probes, engine as p
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate


ROOT = Path(__file__).resolve().parents[3]
EXAMPLE_PATH = ROOT / 'examples' / 'check-bundle.json'
PROXY = 'http://192.0.2.10:8080'
MARKER = 'private-canary-value-9f3a'

RELEASE_BODY = b'release=1.0.0\n'
RELEASE_SHA256 = hashlib.sha256(RELEASE_BODY).hexdigest()


def _base_bundle() -> dict:
    return {
        'version': 1,
        'name': 'Service Checks',
        'sites': {
            'app': {
                'origin': 'https://api.service.invalid',
                'path_prefix': '/api',
            },
        },
        'templates': {
            'health': {
                'method': 'GET',
                'rules': [
                    {'type': 'status', 'codes': [200]},
                    {'type': 'content_type', 'value': 'application/json'},
                    {'type': 'json', 'path': 'ok', 'op': 'equals', 'value': True},
                ],
            },
        },
        'checks': [
            {
                'id': 'api_health',
                'template': 'health',
                'site': 'app',
                'path': '/api/health',
            },
        ],
    }


def _dump(doc: dict) -> bytes:
    return json.dumps(doc, ensure_ascii=False).encode('utf-8')


def _fake_http(handler):
    def client(*args):
        return httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)
    return mock.patch.object(p, 'proxy_client', client)


class CheckBundleCliAndExampleTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])
        self.addCleanup(self.attempts.collect_children)

    def _subproc(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        existing_pp = env.get('PYTHONPATH', '')
        env['PYTHONPATH'] = os.pathsep.join(filter(None, (existing_pp, str(ROOT))))
        return subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench.check_bundle', *args],
            cwd=self.home,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def _run_main(self, *args: str) -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cb.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_example_bundle_check_preview_convert_cli_and_subprocess(self):
        before_bytes = EXAMPLE_PATH.read_bytes()

        # check via main and subprocess
        code, stdout, stderr = self._run_main('check', str(EXAMPLE_PATH))
        self.assertEqual(code, 0, stderr)
        summary = json.loads(stdout)
        self.assertTrue(summary['ok'])
        self.assertEqual(summary['version'], 1)
        self.assertEqual(summary['sites'], 2)
        self.assertEqual(summary['templates'], 3)
        self.assertEqual(summary['checks'], 4)
        self.assertEqual(
            summary['hosts'],
            ['status.service.invalid', 'assets.service.invalid', 'edge.service.invalid'],
        )
        self.assertEqual(list(self.home.iterdir()), [])

        sub_check = self._subproc('check', str(EXAMPLE_PATH))
        self.assertEqual(sub_check.returncode, 0, sub_check.stderr)
        self.assertEqual(json.loads(sub_check.stdout), summary)

        # preview via main and subprocess
        code, stdout, stderr = self._run_main('preview', str(EXAMPLE_PATH))
        self.assertEqual(code, 0, stderr)
        preview = json.loads(stdout)
        self.assertEqual(len(preview['items']), 4)
        self.assertEqual(preview['items'][2]['id'], 'release_manifest')
        self.assertTrue(preview['items'][2]['has_sha256'])
        self.assertEqual(preview['items'][3]['method'], 'HEAD')
        self.assertEqual(list(self.home.iterdir()), [])

        sub_preview = self._subproc('preview', str(EXAMPLE_PATH))
        self.assertEqual(sub_preview.returncode, 0, sub_preview.stderr)
        self.assertEqual(json.loads(sub_preview.stdout), preview)

        # convert via subprocess to new file
        out_path = self.home / 'compiled-config.json'
        sub_convert = self._subproc('convert', str(EXAMPLE_PATH), '--output', str(out_path))
        self.assertEqual(sub_convert.returncode, 0, sub_convert.stderr)
        conv_summary = json.loads(sub_convert.stdout)
        self.assertTrue(conv_summary['ok'])
        self.assertEqual(conv_summary['targets'], 4)
        self.assertTrue(out_path.is_file())
        self.assertEqual(EXAMPLE_PATH.read_bytes(), before_bytes)

        loaded = json.loads(out_path.read_text(encoding='utf-8'))
        self.assertEqual(set(loaded), {'targets'})
        self.assertEqual(len(loaded['targets']), 4)
        self.assertEqual(loaded['targets'][2]['sha256'], RELEASE_SHA256)
        self.assertEqual(loaded['targets'][2]['min_body_bytes'], 14)
        self.assertEqual(loaded['targets'][2]['max_body_bytes'], 14)

    def test_convert_refuses_overwrite_symlink_and_partial_output(self):
        bundle_path = self.home / 'bundle.json'
        bundle_path.write_bytes(_dump(_base_bundle()))

        existing = self.home / 'existing.json'
        existing.write_text('{"keep":true}\n', encoding='utf-8')
        code, stdout, stderr = self._run_main('convert', str(bundle_path), '--output', str(existing))
        self.assertEqual(code, 2)
        self.assertEqual(stdout, '')
        self.assertIn(cb.E_CHECK_BUNDLE_IO, stderr)
        self.assertEqual(existing.read_text(encoding='utf-8'), '{"keep":true}\n')

        sym_out = self.home / 'sym.json'
        sym_out.symlink_to(existing)
        code, stdout, stderr = self._run_main('convert', str(bundle_path), '--output', str(sym_out))
        self.assertEqual(code, 2)
        self.assertEqual(stdout, '')
        self.assertIn(cb.E_CHECK_BUNDLE_IO, stderr)

        bad_bundle = self.home / 'bad.json'
        bad_doc = _base_bundle()
        bad_doc['checks'][0]['path'] = f'/api/login/{MARKER}'
        bad_bundle.write_bytes(_dump(bad_doc))
        never_created = self.home / 'never.json'
        code, stdout, stderr = self._run_main('convert', str(bad_bundle), '--output', str(never_created))
        self.assertEqual(code, 2)
        self.assertEqual(stdout, '')
        self.assertNotIn(MARKER, stderr)
        self.assertFalse(never_created.exists())

        with mock.patch.object(cb.os, 'link', side_effect=OSError('link blocked')):
            code, stdout, stderr = self._run_main('convert', str(bundle_path), '--output', str(never_created))
        self.assertEqual(code, 2)
        self.assertFalse(never_created.exists())
        self.assertEqual(set(self.home.iterdir()), {bundle_path, existing, sym_out, bad_bundle})

    def test_unavailable_validator_and_concurrent_file_creation(self):
        target = self.home / 'config.json'
        with mock.patch.object(p, 'validate_targets', side_effect=RuntimeError(MARKER)):
            code, out, err = self._run_main('convert', str(EXAMPLE_PATH), '--output', str(target))
        self.assertEqual((code, out, target.exists()), (2, '', False))
        self.assertIn(cb.E_CHECK_BUNDLE_ENGINE, err)
        self.assertNotIn(MARKER, err)
        link = os.link

        def concurrent_writer(source, destination):
            target.write_bytes(b'keep')
            return link(source, destination)

        with mock.patch.object(cb.os, 'link', side_effect=concurrent_writer):
            code, out, err = self._run_main('convert', str(EXAMPLE_PATH), '--output', str(target))
        self.assertEqual((code, out, target.read_bytes()), (2, '', b'keep'))
        self.assertEqual(list(self.home.iterdir()), [target])

    def test_explicit_empty_allowlist_is_not_unrestricted(self):
        with self.assertRaises(cb.CheckBundleError):
            cb.load_bundle(EXAMPLE_PATH, allow_hosts=[])

    def test_allow_host_filter(self):
        code, _, stderr = self._run_main(
            'check', str(EXAMPLE_PATH),
            '--allow-host', 'STATUS.SERVICE.INVALID',
            '--allow-host', 'assets.service.invalid',
            '--allow-host', 'edge.service.invalid',
        )
        self.assertEqual(code, 0, stderr)

        code, stdout, stderr = self._run_main(
            'check', str(EXAMPLE_PATH),
            '--allow-host', 'status.service.invalid',
        )
        self.assertEqual(code, 2)
        self.assertEqual(stdout, '')
        self.assertIn(cb.E_CHECK_BUNDLE_REFERENCE, stderr)

    def test_parser_supports_all_subcommands(self):
        parser = cb._parser()
        for argv in (
            ['check', 'b.json'],
            ['preview', 'b.json', '--allow-host', 'a.example'],
            ['convert', 'b.json', '--output', 'out.json'],
        ):
            ns = parser.parse_args(argv)
            self.assertEqual(ns.command, argv[0])


class CheckBundleEngineMockTransportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])
        self.addCleanup(self.attempts.collect_children)

        self.cfg_path = self.home / 'config.json'
        res = cb.convert_bundle(EXAMPLE_PATH, self.cfg_path)
        self.assertTrue(res['ok'])
        args = SimpleNamespace(
            config=str(self.cfg_path),
            url=None,
            attempts=1,
            timeout=2.0,
            max_bytes=cb.DEFAULT_MAX_BYTES,
        )
        self.config = p.target_config(args)

    def _passing_handler(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if request.method == 'GET' and url == 'https://status.service.invalid/api/health':
            return httpx.Response(
                200,
                json={'status': 'ok', 'checks': {'db': {'ok': True}}},
                headers={'Content-Type': 'application/json; charset=utf-8'},
            )
        if request.method == 'GET' and url == 'https://status.service.invalid/api/ready':
            return httpx.Response(
                200,
                json={'status': 'ok', 'uptime_s': 42},
                headers={'Content-Type': 'application/json'},
            )
        if request.method == 'GET' and url == 'https://assets.service.invalid:8443/static/release.txt':
            return httpx.Response(
                200,
                content=RELEASE_BODY,
                headers={'Content-Type': 'text/plain'},
            )
        if request.method == 'HEAD' and url == 'https://edge.service.invalid/ping':
            return httpx.Response(204)
        raise AssertionError(f'Unexpected request: {request.method} {url}')

    async def test_target_config_and_check_proxy_pass_all_targets(self):
        self.assertEqual(self.config['version'], 3)
        self.assertEqual(len(self.config['targets']), 4)

        handler = mock.Mock(side_effect=self._passing_handler)
        with _fake_http(handler):
            row = await p.check_proxy(PROXY, copy.deepcopy(self.config), p.Rate(0))

        self.assertTrue(row['is_working'], row)
        self.assertEqual(row['successes'], 4)
        self.assertEqual(handler.call_count, 4)
        self.assertEqual(
            [item['target_id'] for item in row['probe_targets']],
            ['api_health', 'api_ready', 'release_manifest', 'edge_head'],
        )
        self.assertTrue(all(item['ok'] for item in row['probe_targets']))

    async def test_each_rule_type_failure_detected_by_engine(self):
        cases = [
            (
                'HTTP_503',
                'https://status.service.invalid/api/health',
                httpx.Response(503, json={'status': 'ok', 'checks': {'db': {'ok': True}}}),
            ),
            (
                'CONTENT_TYPE',
                'https://status.service.invalid/api/health',
                httpx.Response(
                    200,
                    json={'status': 'ok', 'checks': {'db': {'ok': True}}},
                    headers={'Content-Type': 'text/plain'},
                ),
            ),
            (
                'CONTENT_MISMATCH',
                'https://status.service.invalid/api/health',
                httpx.Response(
                    200,
                    content=b'{"status":"ok","note":"maintenance","checks":{"db":{"ok":true}}}',
                    headers={'Content-Type': 'application/json'},
                ),
            ),
            (
                'JSON_ASSERT',
                'https://status.service.invalid/api/health',
                httpx.Response(
                    200,
                    json={'status': 'ok', 'checks': {'db': {'ok': False}}},
                    headers={'Content-Type': 'application/json'},
                ),
            ),
            (
                'CONTENT_MISMATCH',
                'https://assets.service.invalid:8443/static/release.txt',
                httpx.Response(
                    200,
                    content=b'version=1.0.0\n',
                    headers={'Content-Type': 'text/plain'},
                ),
            ),
            (
                'HASH_MISMATCH',
                'https://assets.service.invalid:8443/static/release.txt',
                httpx.Response(
                    200,
                    content=b'release=2.0.0\n',
                    headers={'Content-Type': 'text/plain'},
                ),
            ),
            (
                'BODY_TOO_SMALL',
                'https://assets.service.invalid:8443/static/release.txt',
                httpx.Response(
                    200,
                    content=b'release=1',
                    headers={'Content-Type': 'text/plain'},
                ),
            ),
            (
                'BODY_TOO_LARGE',
                'https://assets.service.invalid:8443/static/release.txt',
                httpx.Response(
                    200,
                    content=b'release=1.0.0\n-extra',
                    headers={'Content-Type': 'text/plain'},
                ),
            ),
        ]

        for expected_code, fail_url, fail_response in cases:
            with self.subTest(expected_code=expected_code, fail_url=fail_url):
                def handler(request: httpx.Request, *, target=fail_url, resp=fail_response) -> httpx.Response:
                    if str(request.url) == target:
                        return resp
                    return self._passing_handler(request)

                with _fake_http(handler):
                    row = await p.check_proxy(PROXY, copy.deepcopy(self.config), p.Rate(0))
                self.assertFalse(row['is_working'])
                self.assertEqual(row['code'], expected_code)

    def test_cli_scan_persists_pass_and_fail_results_with_mock_transport(self):
        for should_pass in (True, False):
            with self.subTest(should_pass=should_pass):
                data_dir = self.home / f'data-{int(should_pass)}'
                data_dir.mkdir()
                db_path = data_dir / 'proxies.sqlite3'
                with contextlib.closing(p.open_db(db_path)) as conn:
                    add_candidate(conn, PROXY)
                    conn.commit()

                def handler(request: httpx.Request, *, ok=should_pass) -> httpx.Response:
                    if not ok and str(request.url) == 'https://status.service.invalid/api/ready':
                        return httpx.Response(
                            200,
                            json={'status': 'ok', 'uptime_s': 0},
                            headers={'Content-Type': 'application/json'},
                        )
                    return self._passing_handler(request)

                output = io.StringIO()
                with _fake_http(handler), \
                        contextlib.redirect_stdout(output), \
                        contextlib.redirect_stderr(output), \
                        mock.patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected socket connect')), \
                        mock.patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')):
                    code = __main__.main([
                        'scan', '--data', str(data_dir), '--config', str(self.cfg_path),
                        '--attempts', '1', '--workers', '1', '--rate', '0', '--prefilter', '0',
                    ])
                self.assertEqual(code, 0, output.getvalue())
                with contextlib.closing(sqlite3.connect(db_path)) as conn:
                    payload = conn.execute('SELECT payload FROM results').fetchone()[0]
                row = json.loads(payload)
                self.assertEqual(row['is_working'], should_pass)
                if should_pass:
                    self.assertEqual(row['successes'], 4)
                else:
                    self.assertEqual(row['code'], 'JSON_ASSERT')


class CheckBundleValidationAndSecurityTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])
        self.addCleanup(self.attempts.collect_children)

    def _assert_rejected(self, raw: bytes, expected_code: str | None = None):
        with self.assertRaises(cb.CheckBundleError) as ctx:
            cb.parse_bundle(raw)
        self.assertNotIn(MARKER, str(ctx.exception))
        if expected_code is not None:
            self.assertEqual(ctx.exception.code, expected_code)

    def test_io_json_and_binary_guards(self):
        for bad_path in ('', 'a\x00b', 'https://example.invalid/b.json', '//host/share/b.json',
                         'bundle.zip', 'bundle.tar.gz', 'bundle.py', 'bundle.js', 'bundle.sh'):
            with self.subTest(bad_path=bad_path), self.assertRaises(cb.CheckBundleError):
                cb.load_bundle(bad_path)

        sym = self.home / 'sym.json'
        target = self.home / 'real.json'
        target.write_bytes(_dump(_base_bundle()))
        sym.symlink_to(target)
        with self.assertRaises(cb.CheckBundleError) as ctx:
            cb.load_bundle(sym)
        self.assertEqual(ctx.exception.code, cb.E_CHECK_BUNDLE_IO)

        for prefix in (b'PK\x03\x04', b'\x1f\x8b', b'BZh', b'#!/bin/sh\n', b'\x7fELF', b'MZ'):
            bin_file = self.home / 'payload.json'
            bin_file.write_bytes(prefix + b'{}')
            with self.subTest(prefix=prefix), self.assertRaises(cb.CheckBundleError) as ctx:
                cb.load_bundle(bin_file)
            self.assertEqual(ctx.exception.code, cb.E_CHECK_BUNDLE_FORBIDDEN)

        invalid_json = [
            b'\xff',
            b'\xef\xbb\xbf' + _dump(_base_bundle()),
            b'{"version":1,"version":1}',
            b'{"version":1,"name":"x","templates":{"t":{"rules":[{"type":"status","codes":[200]}]}},"checks":[{"id":"c","id":"c2","template":"t","origin":"https://a.invalid","path":"/"}]}',
            b'{"version":1,"name":"x","templates":{"t":{"rules":[{"type":"json","path":"v","op":"equals","value":NaN}]}},"checks":[{"id":"c","template":"t","origin":"https://a.invalid","path":"/"}]}',
            b'{"version":1,"name":"x","templates":{"t":{"rules":[{"type":"json","path":"v","op":"equals","value":Infinity}]}},"checks":[{"id":"c","template":"t","origin":"https://a.invalid","path":"/"}]}',
            b'{"version":1,"name":"x","templates":{"t":{"rules":[{"type":"json","path":"v","op":"equals","value":1e999}]}},"checks":[{"id":"c","template":"t","origin":"https://a.invalid","path":"/"}]}',
            b'[' * 20 + b']' * 20,
        ]
        for raw in invalid_json:
            with self.subTest(raw=raw[:40]):
                self._assert_rejected(raw, cb.E_CHECK_BUNDLE_JSON)

    def test_limits_enforced(self):
        oversize = _dump(_base_bundle()) + b' ' * cb.MAX_BUNDLE_BYTES
        self._assert_rejected(oversize, cb.E_CHECK_BUNDLE_IO)

        too_many_sites = _base_bundle()
        too_many_sites['sites'] = {
            f's{i}': {'origin': f'https://s{i}.service.invalid'}
            for i in range(cb.MAX_SITES + 1)
        }
        self._assert_rejected(_dump(too_many_sites), cb.E_CHECK_BUNDLE_SCHEMA)

        too_many_templates = _base_bundle()
        too_many_templates['templates'] = {
            f't{i}': {'rules': [{'type': 'status', 'codes': [200]}]}
            for i in range(cb.MAX_TEMPLATES + 1)
        }
        self._assert_rejected(_dump(too_many_templates), cb.E_CHECK_BUNDLE_SCHEMA)

        too_many_checks = _base_bundle()
        too_many_checks['checks'] = [
            {'id': f'c{i}', 'template': 'health', 'site': 'app', 'path': f'/api/h{i}'}
            for i in range(cb.MAX_CHECKS + 1)
        ]
        self._assert_rejected(_dump(too_many_checks), cb.E_CHECK_BUNDLE_SCHEMA)

        too_many_tmpl_rules = _base_bundle()
        too_many_tmpl_rules['templates']['health']['rules'] = [
            {'type': 'json', 'path': f'k{i}', 'op': 'exists'}
            for i in range(cb.MAX_RULES_PER_TEMPLATE + 1)
        ]
        self._assert_rejected(_dump(too_many_tmpl_rules), cb.E_CHECK_BUNDLE_SCHEMA)

        too_many_json = _base_bundle()
        too_many_json['templates']['health']['rules'] = [
            {'type': 'json', 'path': f'a{i}', 'op': 'exists'} for i in range(20)
        ]
        too_many_json['checks'][0]['rules'] = [
            {'type': 'json', 'path': f'b{i}', 'op': 'exists'} for i in range(13)
        ]
        self._assert_rejected(_dump(too_many_json), cb.E_CHECK_BUNDLE_SCHEMA)

        long_text = _base_bundle()
        long_text['templates']['health']['rules'] = [
            {'type': 'text', 'contains': 'a' * (cb.MAX_TEXT_LEN + 1)}
        ]
        self._assert_rejected(_dump(long_text), cb.E_CHECK_BUNDLE_SCHEMA)

        bad_min_bytes = _base_bundle()
        bad_min_bytes['templates']['health']['rules'] = [
            {'type': 'size', 'min_bytes': cb.DEFAULT_MAX_BYTES + 1}
        ]
        self._assert_rejected(_dump(bad_min_bytes), cb.E_CHECK_BUNDLE_SCHEMA)

        bad_max_bytes = _base_bundle()
        bad_max_bytes['templates']['health']['rules'] = [
            {'type': 'size', 'max_bytes': cb.MAX_BODY_BYTES + 1}
        ]
        self._assert_rejected(_dump(bad_max_bytes), cb.E_CHECK_BUNDLE_SCHEMA)

    def test_unknown_fields_and_references_rejected(self):
        forbidden_extra_keys = (
            'headers', 'regex', 'pattern', 'script', 'code', 'exec', 'command',
            'auth', 'login', 'token', 'cookie', 'body', 'captcha', 'bypass',
            'proxy', 'allow_private', 'verify', 'follow_redirects', 'params',
            'vars', '$ref', 'url',
        )
        for key in forbidden_extra_keys:
            doc = _base_bundle()
            doc['checks'][0][key] = MARKER
            with self.subTest(where='check', key=key):
                self._assert_rejected(_dump(doc), cb.E_CHECK_BUNDLE_SCHEMA)

            doc2 = _base_bundle()
            doc2['templates']['health'][key] = MARKER
            with self.subTest(where='template', key=key):
                self._assert_rejected(_dump(doc2), cb.E_CHECK_BUNDLE_SCHEMA)

        for bad_method in ('POST', 'PUT', 'DELETE', 'PATCH'):
            doc = _base_bundle()
            doc['templates']['health']['method'] = bad_method
            self._assert_rejected(_dump(doc), cb.E_CHECK_BUNDLE_SCHEMA)

        unknown_tmpl = _base_bundle()
        unknown_tmpl['checks'][0]['template'] = f'missing_{MARKER}'
        self._assert_rejected(_dump(unknown_tmpl), cb.E_CHECK_BUNDLE_REFERENCE)

        unknown_site = _base_bundle()
        unknown_site['checks'][0]['site'] = f'missing_{MARKER}'
        self._assert_rejected(_dump(unknown_site), cb.E_CHECK_BUNDLE_REFERENCE)

        unknown_rule = _base_bundle()
        unknown_rule['templates']['health']['rules'] = [{'type': 'regex', 'value': '.*'}]
        self._assert_rejected(_dump(unknown_rule), cb.E_CHECK_BUNDLE_REFERENCE)

        unknown_op = _base_bundle()
        unknown_op['templates']['health']['rules'] = [{'type': 'json', 'path': 'ok', 'op': 'matches', 'value': '.*'}]
        self._assert_rejected(_dump(unknown_op), cb.E_CHECK_BUNDLE_REFERENCE)

        unknown_jtype = _base_bundle()
        unknown_jtype['templates']['health']['rules'] = [{'type': 'json', 'path': 'ok', 'op': 'type', 'value': 'int'}]
        self._assert_rejected(_dump(unknown_jtype), cb.E_CHECK_BUNDLE_REFERENCE)

    def test_collisions_prefix_boundaries_and_head_rules(self):
        # Case-insensitive site/template/check ID collision
        dup_site = _base_bundle()
        dup_site['sites']['APP'] = {'origin': 'https://other.service.invalid'}
        self._assert_rejected(_dump(dup_site), cb.E_CHECK_BUNDLE_COLLISION)

        dup_tmpl = _base_bundle()
        dup_tmpl['templates']['HEALTH'] = {'rules': [{'type': 'status', 'codes': [200]}]}
        self._assert_rejected(_dump(dup_tmpl), cb.E_CHECK_BUNDLE_COLLISION)

        dup_check_id = _base_bundle()
        dup_check_id['checks'].append({'id': 'API_HEALTH', 'template': 'health', 'site': 'app', 'path': '/api/ready'})
        self._assert_rejected(_dump(dup_check_id), cb.E_CHECK_BUNDLE_COLLISION)

        # Duplicate (method, canonical_url) including :443 and uppercase origin
        dup_url = _base_bundle()
        dup_url['checks'].append({
            'id': 'api_health_dup',
            'template': 'health',
            'origin': 'https://API.SERVICE.INVALID:443',
            'path': '/api/health',
        })
        self._assert_rejected(_dump(dup_url), cb.E_CHECK_BUNDLE_COLLISION)

        # Duplicate singleton rule across template and check
        dup_rule = _base_bundle()
        dup_rule['checks'][0]['rules'] = [{'type': 'status', 'codes': [200]}]
        self._assert_rejected(_dump(dup_rule), cb.E_CHECK_BUNDLE_COLLISION)

        # Duplicate json assertion across template and check
        dup_json = _base_bundle()
        dup_json['checks'][0]['rules'] = [{'type': 'json', 'path': 'ok', 'op': 'equals', 'value': True}]
        self._assert_rejected(_dump(dup_json), cb.E_CHECK_BUNDLE_COLLISION)

        # Contradictory text rules across template and check
        contradict = _base_bundle()
        contradict['templates']['health']['rules'].append({'type': 'text', 'contains': 'status_ok'})
        contradict['checks'][0]['rules'] = [{'type': 'text', 'not_contains': 'ok'}]
        self._assert_rejected(_dump(contradict), cb.E_CHECK_BUNDLE_SCHEMA)

        # HEAD with body rules or min_bytes > 0
        for bad_head_rule in (
            {'type': 'text', 'contains': 'ok'},
            {'type': 'json', 'path': 'ok', 'op': 'exists'},
            {'type': 'sha256', 'value': 'a' * 64},
            {'type': 'size', 'min_bytes': 1},
        ):
            head_doc = _base_bundle()
            head_doc['templates']['health'] = {'method': 'HEAD', 'rules': [{'type': 'status', 'codes': [200]}, bad_head_rule]}
            with self.subTest(bad_head_rule=bad_head_rule):
                self._assert_rejected(_dump(head_doc), cb.E_CHECK_BUNDLE_SCHEMA)

        # Path outside site.path_prefix (/apiv2 must not match /api)
        for bad_path in ('/apiv2/health', '/other', '/'):
            outside = _base_bundle()
            outside['checks'][0]['path'] = bad_path
            with self.subTest(bad_path=bad_path):
                self._assert_rejected(_dump(outside), cb.E_CHECK_BUNDLE_REFERENCE)

    def test_combined_assertions_must_have_a_possible_result(self):
        def rule(op, value, path='n'):
            return dict(type='json', path=path, op=op, value=value)

        for first, second in (
            (rule('min', 10), rule('max', 9)),
            (rule('type', 'boolean'), rule('min', 0)),
            (rule('type', 'object'), rule('contains', 'message')),
            (rule('equals', True), rule('equals', 1)),
            (rule('equals', 1), rule('not_equals', 1.0)),
            (rule('equals', {'value': 2}), rule('min', 3, 'n.value')),
            (rule('equals', 'abc'), rule('contains', 'def')),
            (rule('type', 'string'), rule('equals', 'yes', 'n.child')),
            (dict(type='text', contains='итог'), dict(type='size', max_bytes=4)),
            (dict(type='status', codes=[204, 304]), dict(type='size', min_bytes=1)),
        ):
            doc = _base_bundle()
            doc['templates']['health']['rules'] = [first]
            doc['checks'][0]['rules'] = [second]
            with self.subTest(first=first, second=second):
                self._assert_rejected(_dump(doc), cb.E_CHECK_BUNDLE_SCHEMA)
        doc['templates']['health']['rules'] = [rule('min', 1)]
        doc['checks'][0]['rules'] = [rule('max', 1), rule('not_equals', True)]
        cb.parse_bundle(_dump(doc))

    def test_missing_field_cannot_pass_negative_assertion(self):
        doc = _base_bundle()
        doc['checks'][0]['rules'] = [dict(type='json', path='state', op='not_equals', value='failed')]
        rules = cb.parse_bundle(_dump(doc)).config['targets'][0]['json_assertions']
        self.assertFalse(probes.check_json_assertions(b'{"ok":true}', rules)[0])
        self.assertTrue(probes.check_json_assertions(b'{"ok":true,"state":"ready"}', rules)[0])

    def test_refuses_unsafe_literals_and_malformed_unicode_before_publish(self):
        for rule in (
            dict(type='json', path='nested.api_key', op='equals', value=MARKER),
            dict(type='json', path='state', op='equals', value=[{'token': MARKER}]),
            dict(type='json', path='state', op='equals', value='${value}'),
            dict(type='text', contains='${value}'),
            dict(type='text', contains='import os'),
            dict(type='text', contains='captcha'),
        ):
            doc = _base_bundle()
            doc['checks'][0]['rules'] = [rule]
            with self.subTest(rule=rule['type']):
                self._assert_rejected(_dump(doc), cb.E_CHECK_BUNDLE_FORBIDDEN)
        doc = _base_bundle()
        doc['checks'][0]['name'] = chr(0xd800)
        self._assert_rejected(json.dumps(doc).encode(), cb.E_CHECK_BUNDLE_JSON)

    def test_ssrf_url_host_path_and_content_security_blocks(self):
        bad_origins = (
            'http://service.invalid',
            'file:///etc/passwd',
            'javascript:alert(1)',
            f'https://user:{MARKER}@service.invalid',
            f'https://service.invalid/?k={MARKER}',
            'https://service.invalid/#frag',
            'https://service.invalid/path',
            'https://service.invalid/',
            'https://{env}.service.invalid',
            'https://127.0.0.1',
            'https://10.0.0.1',
            'https://169.254.169.254',
            'https://192.0.2.10',
            'https://8.8.8.8',
            'https://127.1',
            'https://0177.0.0.1',
            'https://0x7f000001',
            'https://2130706433',
            'https://[::1]',
            'https://[::ffff:127.0.0.1]',
            'https://localhost',
            'https://a.localhost',
            'https://a.local',
            'https://a.internal',
            'https://a.lan',
            'https://router.home.arpa',
            'https://a.localdomain',
            'https://a.corp',
            'https://a.home',
            'https://a.private',
            'https://metadata.google.internal',
            'https://metadata.azure.com',
            'https://singlelabel',
        )
        for origin in bad_origins:
            doc = _base_bundle()
            doc['sites']['app']['origin'] = origin
            with self.subTest(origin=origin):
                self._assert_rejected(_dump(doc))

        bad_paths = (
            '/api/../secret',
            '/api//health',
            '/api/%2e%2e/secret',
            f'/api?token={MARKER}',
            '/api#frag',
            '/api/{service}',
            '/api/${service}',
            '/api/login',
            '/api/auth/callback',
            '/api/captcha/verify',
            '/api/bypass',
        )
        for path in bad_paths:
            doc = _base_bundle()
            doc['checks'][0]['path'] = path
            with self.subTest(path=path):
                self._assert_rejected(_dump(doc))

        dangerous_texts = (
            f'Bearer {MARKER}',
            f'Basic dXNlcjpwYXNz',
            f'pwk_0123456789ab_{MARKER}',
            f'-----BEGIN PRIVATE KEY-----\n{MARKER}',
            f'<script>alert("{MARKER}")</script>',
            f'eval("{MARKER}")',
            f'g-recaptcha-{MARKER}',
        )
        for payload in dangerous_texts:
            doc = _base_bundle()
            doc['templates']['health']['rules'].append({'type': 'text', 'contains': payload})
            with self.subTest(payload=payload[:24]):
                self._assert_rejected(_dump(doc), cb.E_CHECK_BUNDLE_FORBIDDEN)

        # Metadata fields also reject canary-bearing URLs and template syntax
        for meta in (f'https://evil.invalid/{MARKER}', f'Check {{{MARKER}}}'):
            doc = _base_bundle()
            doc['name'] = meta
            with self.subTest(meta=meta[:24]):
                self._assert_rejected(_dump(doc), cb.E_CHECK_BUNDLE_FORBIDDEN)


if __name__ == '__main__':
    unittest.main()
