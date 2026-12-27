"""Local dashboard widgets, revision-confirmed updates, privacy and limits tests."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import (
    dashboard_widgets as dw, server as gateway, group_metrics as gm, group_metrics_http as gm_http, group_ports,
)
from proxy_workbench.proxies.export import service as exportsvc
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import scope
from tests.gateway.test_group_badges import assorted, names
from tests.gateway.test_group_metrics import IDS, NOW, SECRETS
from tests.gateway.rotation.test_pool_alerts import SECRET as PUB_SECRET, rows


TEN_MIN = NOW - 600
IPV4_RE = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')


class _Clock:
    def __init__(self, wall=NOW, mono=100.0):
        self.wall = float(wall)
        self.mono = float(mono)

    def now(self):
        return self.wall

    def monotonic(self):
        return self.mono


class DashboardWidgetsTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(gateway, 'Background', side_effect=AssertionError('listener opened')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = self.root / 'widgets'
        self.working = self.root / 'working.json'
        self.key_file = self.root / 'group.key'
        self.name = names()
        self.clock = _Clock()
        self.enterContext(patch.object(dw, 'time', SimpleNamespace(time=self.clock.now)))
        self.save(assorted())

    def save(self, doc):
        (self.home / group_ports.CONFIG).write_text(json.dumps(doc), encoding='utf-8')

    def save_working(self, groups):
        doc = dict(
            schema=1,
            groups={name: dict(working=count, checked_at=checked)
                    for name, (count, checked) in groups.items()},
        )
        self.working.write_text(json.dumps(doc), encoding='utf-8')
        return self.working

    def publish(self, items=None, *, age=60):
        exports = self.home / 'exports'
        if items is None:
            items = [
                dict(row, checked_at=int(self.clock.wall) - 300 + i * 20,
                     valid_until=int(self.clock.wall) + 1800)
                for i, row in enumerate(rows(*([3600] * 5)))
            ]
        artifact = exportsvc.write_snapshot(
            exports,
            items,
            scope=scope(),
            now=int(self.clock.wall) - age,
            options=exportsvc.ExportOptions(readonly=False, set_ttl_seconds=9000),
            extra=dict(private=PUB_SECRET),
        )
        exportsvc.publish(artifact, exports, confirm=True)
        return items

    def start_server(self, **kwargs):
        kwargs.setdefault('clock', self.clock.now)
        kwargs.setdefault('monotonic', self.clock.monotonic)
        # A random metrics port such as 38903 would contain a private group port (8903).
        for _ in range(16):
            server = gm_http.GroupMetricsServer(self.home, **kwargs)
            self.addCleanup(server.close)
            if not any(marker.isdecimal() and marker in str(server.port) for marker in SECRETS):
                break
        else:
            self.fail('Could not allocate a distinct public metrics port')
        server.start(poll_interval=0.02)
        return server

    def http_get(self, port, path):
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5.0)
        try:
            conn.putrequest('GET', path, skip_host=True, skip_accept_encoding=True)
            conn.putheader('Host', f'127.0.0.1:{port}')
            conn.endheaders()
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()

    def write_private_key(self, raw_bytes, mode=0o600):
        self.key_file.write_bytes(raw_bytes)
        os.chmod(self.key_file, mode)
        return self.key_file

    def cli(self, *args, status=0):
        out_buf = io.StringIO()
        err_buf = io.StringIO()
        with redirect_stdout(out_buf), redirect_stderr(err_buf):
            code = dw.main(list(args))
        combined = out_buf.getvalue() + err_buf.getvalue()
        self.assertEqual(code, status, combined)
        self.assert_clean(combined)
        return out_buf.getvalue(), err_buf.getvalue()

    def assert_clean(self, text, *, allow_loopback=True):
        forbidden = (
            *SECRETS,
            PUB_SECRET,
            str(self.home),
            str(self.root),
            str(self.out),
            'aaaaaaaaaaaaaaa',
            '203.0.113.',
            'Germany',
            'DE"',
            'token=',
            'password',
        )
        # A four-digit port can occur by chance in a revision digest.
        # Mask only well-formed revision fields when looking for ports.
        ports = re.sub(r'"(?:current_|previous_)?revision"\s*:\s*"[0-9a-f]{32}"', '', text)
        for marker in forbidden:
            self.assertNotIn(marker, ports if marker.isdecimal() else text)
        for ip in IPV4_RE.findall(text):
            if allow_loopback:
                self.assertEqual(ip, '127.0.0.1', text)
            else:
                self.fail(f'Unexpected IPv4 address {ip} in {text!r}')

    def assert_outputs_clean(self, directory=None):
        target = self.out if directory is None else Path(directory)
        for path in sorted(target.iterdir()):
            if path.is_file():
                text = path.read_text(encoding='utf-8')
                if path.name == dw.MANIFEST_FILE:
                    # Validate the manifest and independently recompute every
                    # digest before excluding its hex digits from port checks.
                    manifest = dw.read_manifest(target)
                    expected = {name: hashlib.sha256((target / name).read_bytes()).hexdigest()
                                for name in manifest['files']}
                    self.assertEqual(manifest['files'], expected)
                    text = json.dumps(dict(manifest, files=list(expected)))
                allow_loopback = path.name != dw.OUTPUT_FILES['markdown']
                self.assert_clean(text, allow_loopback=allow_loopback)

    def test_port_digits_in_a_verified_digest_are_not_an_exported_port(self):
        name = dw.OUTPUT_FILES['markdown']
        dw.write_outputs(self.out, {name: 'status 358\n'})
        self.assertIn('8904', dw.read_manifest(self.out)['files'][name])
        self.assert_outputs_clean()
        with self.assertRaises(AssertionError):
            self.assert_clean('{"port": 8904}')
        with self.assertRaises(AssertionError):
            self.assert_clean('{"revision": "8904"}')
        (self.out / name).write_text('other data', encoding='utf-8')
        with self.assertRaises(AssertionError):
            self.assert_outputs_clean()

    def test_widget_links_resolve_to_live_json_and_badges(self):
        self.save_working({self.name['settled']: (2, TEN_MIN), self.name['unlimited']: (0, NOW)})
        server = self.start_server(working_path=self.working, label='team proxies')
        args = ['--metrics-port', str(server.port)]
        out, err = self.cli(*args, '--format', 'endpoints')
        self.assertEqual(err, '')
        links = json.loads(out)
        base = f'http://127.0.0.1:{server.port}'
        self.assertEqual(links['all_groups'],base+'/widgets.json')
        self.assertEqual(links['fields'],['state','working','assigned','age_seconds'])
        status, content = self.http_get(server.port, '/widgets.json')
        self.assertEqual(status,200)
        rows = json.loads(content)['groups']
        self.assertTrue(rows)
        self.assertEqual(set(links['groups']),set(rows))
        for name, pair in links['groups'].items():
            for kind, prefix in [('json','widgets'),('shields','shields')]:
                path = f'/{prefix}/{name}.json'
                self.assertEqual(pair[kind],base+path)
                status, raw = self.http_get(server.port,path)
                self.assertEqual(status,200)
                self.assert_clean(raw.decode(),allow_loopback=False)
                data = json.loads(raw)
                if kind == 'json':
                    self.assertEqual(set(data),set(links['fields']))
                    self.assertEqual(data,rows[name])
                else:
                    self.assertTrue(gm.valid_badge(data))
        self.assertEqual(rows[self.name['unlimited']]['working'],0)
        self.assertEqual(rows[self.name['settled']]['age_seconds'],600)
        self.cli(*args, '--write', str(self.out))
        self.assertEqual(json.loads((self.out/'widget-endpoints.json').read_text()),links)
        self.cli('--data',str(self.home),'--format','endpoints',status=2)
        for name in ('../secret','garbage','g'+'1'*16+'?token=x'):
            with self.assertRaises(ValueError):
                dw.widget_endpoints(dict(status='ok',groups=[dict(group=name)]),metrics_port=8910)

    def test_live_group_metrics_http_end_to_end_outputs_and_privacy(self):
        self.save_working({self.name['settled']: (2, TEN_MIN), self.name['unlimited']: (0, NOW)})
        self.publish()
        server = self.start_server(working_path=self.working, label='team proxies')

        stdout, stderr = self.cli(
            '--data', str(self.home),
            '--metrics-port', str(server.port),
            '--refresh-seconds', '30',
            '--label', 'team proxies',
            '--write', str(self.out),
        )
        self.assertEqual(stderr, '')
        log = json.loads(stdout)
        self.assertEqual(log['result'], 'written')
        self.assertEqual(log['status'], 'ok')
        self.assertIsNone(log['reason'])
        self.assertIsNone(log['previous_revision'])
        self.assertRegex(log['revision'], dw.REVISION_RE)
        self.assertEqual(sorted(log['files']), sorted(dw.OUTPUT_FILES.values()))
        self.assert_outputs_clean()

        summary = json.loads((self.out / dw.OUTPUT_FILES['json']).read_text(encoding='utf-8'))
        self.assertEqual(summary['schema'], 1)
        self.assertEqual(summary['status'], 'ok')
        self.assertEqual(summary['source'], 'live_server')
        self.assertEqual(summary['working_source'], 'file')
        self.assertEqual(summary['measured_at'], int(NOW))
        self.assertEqual(summary['age_seconds'], 0)
        self.assertEqual(summary['publication']['state'], 'healthy')
        self.assertEqual(summary['publication']['available'], 5)
        self.assertEqual(summary['totals']['configured'], 5)
        self.assertEqual(summary['totals']['shown'], 5)
        self.assertEqual(summary['totals']['truncated'], 0)
        self.assertEqual(summary['totals']['working_known'], 2)
        self.assertEqual(summary['totals']['working_sum'], 2)
        self.assertEqual(summary['totals']['exhausted'], 1)
        self.assertEqual(summary['totals']['down'], 1)

        by_group = {item['group']: item for item in summary['groups']}
        self.assertEqual(by_group[self.name['settled']]['working'], 2)
        self.assertEqual(by_group[self.name['settled']]['assigned'], 3)
        self.assertEqual(by_group[self.name['settled']]['budget_text'], '750 kB / 1 MB left (day)')
        # Reserved group never reports used_bytes or remaining_bytes as exact usage.
        self.assertIsNone(by_group[self.name['held']]['used_bytes'])
        self.assertIsNone(by_group[self.name['held']]['remaining_bytes'])
        self.assertEqual(by_group[self.name['held']]['used_bytes_lower_bound'], 100_000)
        self.assertEqual(by_group[self.name['held']]['budget_text'], '≥100 kB / 500 kB used (month)')

        # Verify Homepage YAML dot-paths against the real GroupMetricsServer JSON.
        st, raw_board = self.http_get(server.port, '/group-dashboard.json')
        self.assertEqual(st, 200)
        live_board = json.loads(raw_board)
        hp_cfg = dw.homepage_config(summary, metrics_port=server.port, refresh_seconds=30)
        self.assertTrue(dw.verify_homepage_config(hp_cfg, metrics_port=server.port, board=live_board))
        hp_yaml = (self.out / dw.OUTPUT_FILES['homepage']).read_text(encoding='utf-8')
        self.assertIn('type: "customapi"', hp_yaml)
        self.assertIn(f'http://127.0.0.1:{server.port}/group-dashboard.json', hp_yaml)
        self.assertIn('refreshInterval: 30000', hp_yaml)
        self.assertIn(f'groups.{self.name["settled"]}.working', hp_yaml)

        # Verify Dashy JSON URLs directly against the real GroupMetricsServer.
        dashy_doc = json.loads((self.out / dw.OUTPUT_FILES['dashy']).read_text(encoding='utf-8'))
        self.assertTrue(dw.verify_dashy_config(dashy_doc, metrics_port=server.port))
        dashy_items = dashy_doc['sections'][0]['items']
        self.assertEqual(len(dashy_items), 6)
        for item in dashy_items:
            path = '/' + item['url'].split(f'127.0.0.1:{server.port}/', 1)[1]
            code, payload = self.http_get(server.port, path)
            self.assertEqual(code, 200, item['url'])
            json.loads(payload)

        # Verify static-site Markdown table has exact numbers, timestamps and zero IPs/URLs.
        md = (self.out / dw.OUTPUT_FILES['markdown']).read_text(encoding='utf-8')
        self.assertIn('2023-11-14 22:13:20 UTC', md)
        self.assertIn(f'`{self.name["settled"]}` | `working` | 2 | 3 | 750 kB / 1 MB left (day)', md)
        self.assertIn('## Publication', md)
        self.assertNotIn('http://', md)
        self.assertNotIn('https://', md)
        self.assertEqual(IPV4_RE.findall(md), [])

        # Verify README shields.io placeholder & sample JSON snippets.
        readme = (self.out / dw.OUTPUT_FILES['readme']).read_text(encoding='utf-8')
        self.assertIn('https://img.shields.io/endpoint?url=<URL_ENCODED_PUBLIC_HTTPS_URL>', readme)
        self.assertIn('"label": "team proxies"', readme)
        self.assertIn('2 working of 3 assigned', readme)

    def test_revision_confirmation_foreign_file_protection_and_refusals(self):
        server = self.start_server()
        keep_note = self.out / 'custom-note.txt'
        self.out.mkdir(parents=True, exist_ok=True)
        keep_note.write_text('do not touch\n', encoding='utf-8')

        # Pre-existing unmanaged target file must be refused before any write.
        foreign = self.out / dw.OUTPUT_FILES['markdown']
        foreign.write_text('# manual table\n', encoding='utf-8')
        out_foreign, _ = self.cli('--metrics-port', str(server.port), '--write', str(self.out), status=2)
        self.assertEqual(json.loads(out_foreign)['result'], 'foreign_file')
        self.assertEqual(foreign.read_text(encoding='utf-8'), '# manual table\n')
        self.assertFalse((self.out / dw.MANIFEST_FILE).exists())
        foreign.unlink()

        # Initial write creates manifest with rev1.
        out1, _ = self.cli('--metrics-port', str(server.port), '--write', str(self.out))
        rev1 = json.loads(out1)['revision']

        # Missing --expected-revision on subsequent write is refused.
        out_req, _ = self.cli('--metrics-port', str(server.port), '--write', str(self.out), status=2)
        req_doc = json.loads(out_req)
        self.assertEqual(req_doc['result'], 'revision_required')
        self.assertEqual(req_doc['current_revision'], rev1)

        # Wrong --expected-revision is refused.
        wrong_rev = '0' * 32 if rev1 != '0' * 32 else '1' * 32
        out_bad, _ = self.cli(
            '--metrics-port', str(server.port),
            '--write', str(self.out),
            '--expected-revision', wrong_rev,
            status=2,
        )
        self.assertEqual(json.loads(out_bad)['result'], 'revision_mismatch')
        self.assertEqual(json.loads(out_bad)['current_revision'], rev1)

        # Update with valid rev1 succeeds and yields rev2 (after snapshot change).
        self.clock.wall += 60
        self.clock.mono += 60
        out2, _ = self.cli(
            '--metrics-port', str(server.port),
            '--write', str(self.out),
            '--expected-revision', rev1,
        )
        doc2 = json.loads(out2)
        rev2 = doc2['revision']
        self.assertEqual(doc2['previous_revision'], rev1)
        self.assertNotEqual(rev2, rev1)

        # Subsequent refusal when reusing old rev1.
        out_stale, _ = self.cli(
            '--metrics-port', str(server.port),
            '--write', str(self.out),
            '--expected-revision', rev1,
            status=2,
        )
        stale_doc = json.loads(out_stale)
        self.assertEqual(stale_doc['result'], 'revision_mismatch')
        self.assertEqual(stale_doc['current_revision'], rev2)

        # Hand-editing a managed file causes foreign_file refusal without overwriting.
        md_path = self.out / dw.OUTPUT_FILES['markdown']
        md_path.write_text('# hand edited\n', encoding='utf-8')
        out_tamper, _ = self.cli(
            '--metrics-port', str(server.port),
            '--write', str(self.out),
            '--expected-revision', rev2,
            status=2,
        )
        self.assertEqual(json.loads(out_tamper)['result'], 'foreign_file')
        self.assertEqual(md_path.read_text(encoding='utf-8'), '# hand edited\n')
        self.assertEqual(keep_note.read_text(encoding='utf-8'), 'do not touch\n')

        # Corrupt manifest is refused.
        manifest_path = self.out / dw.MANIFEST_FILE
        manifest_path.write_text('{bad json', encoding='utf-8')
        out_corrupt, _ = self.cli(
            '--metrics-port', str(server.port),
            '--write', str(self.out),
            '--expected-revision', rev2,
            status=2,
        )
        self.assertEqual(json.loads(out_corrupt)['result'], 'manifest_corrupt')

    def test_server_failure_and_corrupt_snapshot_overwrite_with_unavailable_and_remove_stale(self):
        server = self.start_server()
        rev1 = json.loads(
            self.cli('--data', str(self.home), '--metrics-port', str(server.port), '--write', str(self.out))[0]
        )['revision']
        self.assertIn(self.name['settled'], (self.out / dw.OUTPUT_FILES['markdown']).read_text(encoding='utf-8'))

        # Corrupt group-ports.json -> server returns 503 -> update overwrites stale group outputs.
        (self.home / group_ports.CONFIG).write_text('{broken', encoding='utf-8')
        self.clock.wall += 10
        self.clock.mono += 10
        out2, _ = self.cli(
            '--data', str(self.home),
            '--metrics-port', str(server.port),
            '--write', str(self.out),
            '--expected-revision', rev1,
        )
        doc2 = json.loads(out2)
        rev2 = doc2['revision']
        self.assertEqual(doc2['status'], 'unavailable')
        self.assertEqual(doc2['reason'], 'snapshot_corrupt')

        summary2 = json.loads((self.out / dw.OUTPUT_FILES['json']).read_text(encoding='utf-8'))
        self.assertEqual(summary2['status'], 'unavailable')
        self.assertEqual(summary2['groups'], [])
        self.assertIsNone(summary2['totals']['configured'])
        md2 = (self.out / dw.OUTPUT_FILES['markdown']).read_text(encoding='utf-8')
        self.assertIn('snapshot_corrupt', md2)
        self.assertNotIn(self.name['settled'], md2)
        readme2 = (self.out / dw.OUTPUT_FILES['readme']).read_text(encoding='utf-8')
        self.assertIn('"isError": true', readme2)
        self.assertIn('check failed', readme2)
        hp2 = (self.out / dw.OUTPUT_FILES['homepage']).read_text(encoding='utf-8')
        self.assertNotIn(self.name['settled'], hp2)
        self.assertIn('unavailable', hp2)

        # Stop server -> update with rev2 records server_unreachable (rev3).
        server.close()
        self.clock.wall += 10
        out3, _ = self.cli(
            '--metrics-port', str(server.port),
            '--write', str(self.out),
            '--expected-revision', rev2,
        )
        doc3 = json.loads(out3)
        rev3 = doc3['revision']
        self.assertEqual(doc3['status'], 'unavailable')
        self.assertEqual(doc3['reason'], 'server_unreachable')

        # Old revisions rev1 and rev2 are both rejected after rev3.
        for old_rev in (rev1, rev2):
            refused, _ = self.cli(
                '--metrics-port', str(server.port),
                '--write', str(self.out),
                '--expected-revision', old_rev,
                status=2,
            )
            self.assertEqual(json.loads(refused)['result'], 'revision_mismatch')
            self.assertEqual(json.loads(refused)['current_revision'], rev3)

    def test_private_key_matching_mismatch_and_permissions(self):
        key = b's' * 32
        self.write_private_key(key, mode=0o600)
        server = self.start_server(key=key)
        keyed_settled = gm.pseudonym(IDS['settled'], key)

        stdout, _ = self.cli(
            '--data', str(self.home),
            '--metrics-port', str(server.port),
            '--key-file', str(self.key_file),
            '--format', 'json',
        )
        summary = json.loads(stdout)
        self.assertEqual(summary['status'], 'ok')
        pseudonyms = {item['group'] for item in summary['groups']}
        self.assertIn(keyed_settled, pseudonyms)
        self.assertNotIn(self.name['settled'], pseudonyms)
        self.assertNotIn('ssssssss', stdout)

        # Different key on disk vs running server fails closed with key_mismatch.
        other_key = self.root / 'other.key'
        other_key.write_bytes(b'x' * 32)
        os.chmod(other_key, 0o600)
        mismatch_out, _ = self.cli(
            '--data', str(self.home),
            '--metrics-port', str(server.port),
            '--key-file', str(other_key),
            '--format', 'json',
        )
        mismatch = json.loads(mismatch_out)
        self.assertEqual(mismatch['status'], 'unavailable')
        self.assertEqual(mismatch['reason'], 'key_mismatch')
        self.assertEqual(mismatch['groups'], [])

        # Missing key file is never created and exits 2.
        missing_key = self.root / 'missing.key'
        out_missing, _ = self.cli(
            '--data', str(self.home),
            '--key-file', str(missing_key),
            '--format', 'json',
            status=2,
        )
        self.assertEqual(json.loads(out_missing)['result'], 'invalid_key')
        self.assertFalse(missing_key.exists())

        # Windows chmod cannot set group or other access bits.
        if os.name == 'posix':
            os.chmod(self.key_file, 0o644)
            self.assertEqual(
                json.loads(self.cli('--data', str(self.home), '--key-file', str(self.key_file), status=2)[0])['result'],
                'invalid_key',
            )
            os.chmod(self.key_file, 0o600)
        link_key = self.root / 'link.key'
        link_key.symlink_to(self.key_file)
        self.assertEqual(
            json.loads(self.cli('--data', str(self.home), '--key-file', str(link_key), status=2)[0])['result'],
            'invalid_key',
        )
        self.write_private_key(b'too-short', mode=0o600)
        self.assertEqual(
            json.loads(self.cli('--data', str(self.home), '--key-file', str(self.key_file), status=2)[0])['result'],
            'invalid_key',
        )

    def test_limits_truncation_stale_and_invalid_cli_arguments(self):
        server = self.start_server()
        stdout, _ = self.cli(
            '--metrics-port', str(server.port),
            '--max-groups', '2',
            '--format', 'json',
        )
        summary = json.loads(stdout)
        self.assertEqual(summary['totals']['configured'], 5)
        self.assertEqual(summary['totals']['shown'], 2)
        self.assertEqual(summary['totals']['truncated'], 3)
        self.assertEqual(len(summary['groups']), 2)
        self.assertEqual([g['group'] for g in summary['groups']], sorted(self.name.values())[:2])

        # Oversized server payload fails closed.
        summary_big, board_big = dw.build_summary(metrics_port=server.port, max_bytes=32, now=NOW)
        self.assertEqual(summary_big['status'], 'unavailable')
        self.assertEqual(summary_big['reason'], 'invalid_server_response')
        self.assertIsNone(board_big)

        # Stale server timestamp fails closed.
        summary_stale, _ = dw.build_summary(metrics_port=server.port, now=NOW + dw.SERVER_MAX_AGE + 1)
        self.assertEqual(summary_stale['status'], 'unavailable')
        self.assertEqual(summary_stale['reason'], 'server_stale')

        # Invalid arguments, out-of-range limits and external URLs are rejected without echoing.
        bad_invocations = [
            [],
            ['--metrics-port', '80'],
            ['--metrics-port', '0'],
            ['--metrics-port', 'https://example.invalid:8443'],
            ['--metrics-port', str(server.port), '--max-groups', '0'],
            ['--metrics-port', str(server.port), '--max-groups', '101'],
            ['--metrics-port', str(server.port), '--refresh-seconds', '9'],
            ['--metrics-port', str(server.port), '--refresh-seconds', '86401'],
            ['--metrics-port', str(server.port), '--label', 'bad/label'],
            ['--metrics-port', str(server.port), '--expected-revision', 'abcd'],
            ['--data', str(self.home), '--format', 'homepage'],
            ['--data', str(self.home), '--format', 'dashy'],
            ['--data', str(self.home), '--refresh-seconds', '30'],
            ['--metrics-port', str(server.port), '--key-file', str(self.key_file)],
            ['--data', str(self.home), '--metrics-port', str(server.port), '--working-from-publication'],
            ['--data', str(self.home), '--working-max-age', '300'],
        ]
        for argv in bad_invocations:
            with self.subTest(argv=argv):
                out, err = self.cli(*argv, status=2)
                self.assertEqual(out, '')
                self.assertEqual(json.loads(err), {'error': 'invalid_arguments'})

    def test_offline_data_mode_publication_and_protected_output_dirs(self):
        self.publish()
        stdout, _ = self.cli(
            '--data', str(self.home),
            '--working-from-publication',
            '--write', str(self.out),
        )
        log = json.loads(stdout)
        self.assertEqual(log['result'], 'written')
        self.assertEqual(log['status'], 'ok')
        self.assertEqual(sorted(log['files']), ['readme-badges.md', 'status-table.md', 'widget-summary.json'])
        summary = json.loads((self.out / dw.OUTPUT_FILES['json']).read_text(encoding='utf-8'))
        self.assertEqual(summary['source'], 'local_snapshot')
        self.assertEqual(summary['working_source'], 'publication')
        self.assertEqual(summary['publication']['state'], 'healthy')

        # Refuse writing inside data_dir, exports/, or parent of data_dir.
        for bad_out in (self.home, self.home / 'exports' / 'widgets', self.home.parent):
            out, _ = self.cli('--data', str(self.home), '--write', str(bad_out), status=2)
            self.assertEqual(json.loads(out)['result'], 'invalid_output')

        # Missing data directory overwrites existing outputs with unavailable and exits 2.
        missing_data = self.root / 'no-such-data'
        out_missing, _ = self.cli(
            '--data', str(missing_data),
            '--write', str(self.out),
            '--expected-revision', log['revision'],
            status=2,
        )
        lines = [json.loads(line) for line in out_missing.splitlines()]
        self.assertEqual(lines[0]['result'], 'written')
        self.assertEqual(lines[0]['status'], 'unavailable')
        self.assertEqual(lines[0]['reason'], 'snapshot_unavailable')
        self.assertEqual(lines[1]['result'], 'data_unavailable')

    def test_publication_failure_restores_all_managed_files_and_obsolete_outputs(self):
        names = list(dw.OUTPUT_FILES.values())
        report = dw.write_outputs(self.out, dict.fromkeys(names, 'first'))
        previous = {path.name: path.read_bytes() for path in self.out.iterdir()}
        original = os.link

        def fail_manifest(source, target, **kwargs):
            if Path(target).name == dw.MANIFEST_FILE and Path(source).suffix == '.tmp':
                raise OSError('synthetic failure')
            return original(source, target, **kwargs)

        with patch.object(dw.os, 'link', fail_manifest), self.assertRaises(OSError):
            dw.write_outputs(self.out, {names[0]: 'second'}, expected_revision=report['revision'])
        self.assertEqual({path.name: path.read_bytes() for path in self.out.iterdir()}, previous)
        again = dw.write_outputs(self.out, {names[0]: 'second'}, expected_revision=report['revision'])
        self.assertEqual(again['removed'], sorted(names[1:]))

    def test_concurrent_writer_never_overwrites_a_late_foreign_file(self):
        key = dw.OUTPUT_FILES['json']
        original = os.link
        report = dw.write_outputs(self.out, {key: 'original'})
        target = self.out / key

        def conflict(source, destination, **kwargs):
            if Path(destination) == target and Path(source).suffix == '.tmp':
                target.write_bytes(b'hand edit')
            return original(source, destination, **kwargs)

        with patch.object(dw.os, 'link', conflict), self.assertRaisesRegex(dw.RevisionError, 'recovery_required'):
            dw.write_outputs(self.out, {key: 'new'}, expected_revision=report['revision'])
        self.assertEqual(target.read_bytes(), b'hand edit')
        self.assertEqual((self.out / '.dashboard-widgets-writing' / key).read_bytes(), b'original')
        self.assertFalse((self.out / dw.MANIFEST_FILE).exists())

    def test_nested_publishers_and_invalid_working_file(self):
        reserved = self.out / '.dashboard-widgets-writing'
        reserved.mkdir(parents=True)
        with self.assertRaisesRegex(dw.RevisionError, 'output_busy'):
            dw.write_outputs(self.out, {dw.OUTPUT_FILES['json']: 'new'})
        reserved.rmdir()
        self.save_working({self.name['settled']: (2, NOW)})
        args = ['--data', str(self.home), '--working', str(self.working), '--write', str(self.out)]
        report = json.loads(self.cli(*args)[0])
        self.working.write_text('{')
        log = json.loads(self.cli(*args, '--expected-revision', report['revision'], status=2)[0])
        self.assertEqual((log['status'], log['reason']), ('unavailable', 'invalid_working'))
        self.assertEqual(json.loads((self.out / dw.OUTPUT_FILES['json']).read_bytes())['groups'], [])
        self.assertNotIn('brightgreen', (self.out / dw.OUTPUT_FILES['readme']).read_text())

    def test_stale_measurement_and_untrusted_fields_never_reach_examples(self):
        name = self.name['settled']
        _, board = dw.build_summary(data_dir=self.home, now=NOW, working={name:(1, NOW - 60)}, working_max_age=60)
        meta = dict(reachable=True, http_status=200, snapshot=gm.OK, reason=None)
        with patch.object(dw, 'fetch_live_dashboard', return_value=(board, meta)):
            result, _ = dw.build_summary(metrics_port=8123, now=NOW + 1)
            self.assertEqual(result['reason'], 'server_stale')
        for field, value in [('state', 'working\n- url: private'), ('working', 4),
                             ('working_age_seconds', 0), ('remaining_bytes', 4), ('period', '|bad|')]:
            broken = json.loads(json.dumps(board))
            broken['groups'][name][field] = value
            with self.assertRaises(ValueError):
                dw._validate_live_board(broken)
        for label in ('bad\nline', '192.0.2.3', 'pwk_fixture', '0123456789abcdef', 'x' * 33):
            self.cli('--data', str(self.home), '--format', 'readme', '--label', label, status=2)
        self.assertEqual(dw._yaml_scalar('a\n- field: bad'), '"a\\n- field: bad"')

    def test_parser_builds_without_side_effects(self):
        parser = dw._parser()
        options = {opt for action in parser._actions for opt in action.option_strings}
        self.assertIn('--metrics-port', options)
        self.assertIn('--expected-revision', options)
        self.assertIn('--max-groups', options)
        self.assertIn('--refresh-seconds', options)


if __name__ == '__main__':
    unittest.main()
