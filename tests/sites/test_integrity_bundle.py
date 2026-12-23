"""Offline multi-file integrity bundle tests: synthetic files and MockTransport only."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.cli import completion
from proxy_workbench.sites import integrity
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network


TEXT_BODY = b'private-text-marker status=ok\nline two\n'
JS_BODY = b'/* private-js-marker */\nfunction checkState() { return "ready"; }\n'
JS_INSERTED = b'/* private-js-marker */\n// injected-line-marker\nfunction checkState() { return "ready"; }\n'
JS_SAME_LEN_ALT = b'/* private-js-marker */\nfunction checkState() { return "ALT!!"; }\n'
URL_TEXT = 'https://own-service.invalid/health.txt'
URL_JS = 'https://own-service.invalid/assets/app.js'
PRIVATE_MARKERS = ('private-text-marker', 'private-js-marker', 'injected-line-marker', 'PRIVATE-file')


class IntegrityBundleTests(unittest.TestCase):
    def setUp(self):
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(integrity, 'tr', lambda ru, en: en))

    def file(self, name, data):
        path = self.dir / name
        path.write_bytes(data)
        return str(path)

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = integrity.main(['bundle', *(str(a) for a in argv)])
        for text in (out.getvalue(), err.getvalue()):
            for marker in PRIVATE_MARKERS:
                self.assertNotIn(marker, text)
            self.assertNotIn(str(self.dir), text)
            self.assertNotIn(os.path.realpath(self.dir), text)
        return code, out.getvalue(), err.getvalue()

    def test_bundle_text_and_js_protected_fields_and_engine_config_load(self):
        text_path = self.file('PRIVATE-file-health.txt', TEXT_BODY)
        js_path = self.file('PRIVATE-file-app.js', JS_BODY)
        out_path = self.dir / 'bundle.json'

        code, out, err = self.cli(
            '--pair', URL_TEXT, text_path,
            '--pair', URL_JS, js_path,
            '--out', out_path,
            '--json',
        )
        self.assertEqual((code, err), (integrity.EXIT_CONSISTENT, ''))
        payload = json.loads(out)
        config = json.loads(out_path.read_text(encoding='utf-8'))
        self.assertEqual(payload['config'], config)

        # Protected minimal fields only; no filenames, paths, raw contents, headers, or auth.
        self.assertEqual(set(config), {'targets'})
        self.assertEqual(len(config['targets']), 2)
        expected_keys = {'name', 'url', 'method', 'statuses', 'sha256', 'min_body_bytes', 'max_body_bytes'}
        for target, url, raw in zip(config['targets'], (URL_TEXT, URL_JS), (TEXT_BODY, JS_BODY)):
            self.assertEqual(set(target), expected_keys)
            self.assertEqual(target['url'], url)
            self.assertEqual(target['method'], 'GET')
            self.assertEqual(target['statuses'], [200])
            self.assertEqual(target['sha256'], hashlib.sha256(raw).hexdigest())
            self.assertEqual(target['min_body_bytes'], len(raw))
            self.assertEqual(target['max_body_bytes'], len(raw))

        saved_text = out_path.read_text(encoding='utf-8')
        for marker in PRIVATE_MARKERS:
            self.assertNotIn(marker, saved_text)
        self.assertNotIn(str(self.dir), saved_text)

        # Real engine config loader accepts the bundle untouched.
        loaded = proxytool.target_config(SimpleNamespace(
            config=str(out_path), url=None, attempts=1, timeout=5, max_bytes=integrity.DEFAULT_MAX_BYTES))
        self.assertEqual(loaded['version'], 3)
        self.assertEqual(len(loaded['targets']), 2)
        self.assertEqual(loaded['targets'][0]['sha256'], hashlib.sha256(TEXT_BODY).hexdigest())
        self.assertEqual(loaded['targets'][1]['sha256'], hashlib.sha256(JS_BODY).hexdigest())

    def test_bundle_drives_real_engine_and_mock_transport_end_to_end(self):
        self.assertEqual(len(JS_SAME_LEN_ALT), len(JS_BODY))
        text_path = self.file('PRIVATE-file-text.txt', TEXT_BODY)
        js_path = self.file('PRIVATE-file-app.js', JS_BODY)
        bundle_path = self.dir / 'bundle.json'

        code, _, err = self.cli('--pair', URL_TEXT, text_path, '--pair', URL_JS, js_path, '--out', bundle_path)
        self.assertEqual((code, err), (integrity.EXIT_CONSISTENT, ''))

        # 4 synthetic proxies on RFC 5737 TEST-NET-1:
        # .1: exact text + exact JS -> matched
        # .2: exact text + JS with 1 inserted line -> response_limit + longer
        # .3: exact text + JS with same length and different SHA256 -> hash_mismatch
        # .4: exact text + unavailable JS (HTTP 503) -> unverified without mismatch
        plans = {
            'http://192.0.2.1:8080': {
                URL_TEXT: httpx.Response(200, content=TEXT_BODY),
                URL_JS: httpx.Response(200, content=JS_BODY),
            },
            'http://192.0.2.2:8080': {
                URL_TEXT: httpx.Response(200, content=TEXT_BODY),
                URL_JS: httpx.Response(200, content=JS_INSERTED),
            },
            'http://192.0.2.3:8080': {
                URL_TEXT: httpx.Response(200, content=TEXT_BODY),
                URL_JS: httpx.Response(200, content=JS_SAME_LEN_ALT),
            },
            'http://192.0.2.4:8080': {
                URL_TEXT: httpx.Response(200, content=TEXT_BODY),
                URL_JS: httpx.Response(503, content=b'unavailable'),
            },
        }
        seen_requests = []

        def client_factory(proxy, config):
            def handler(request):
                url = str(request.url)
                seen_requests.append((proxy, url))
                return plans[proxy][url]
            return httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)

        out, err = io.StringIO(), io.StringIO()
        with patch.object(proxytool, 'proxy_client', client_factory), redirect_stdout(out), redirect_stderr(err):
            test_code = __main__.main([
                'test', *plans.keys(), '--config', str(bundle_path), '--workers', '1', '--rate', '0',
                '--attempts', '1', '--allow-private-endpoints', '--data', str(self.dir / 'unused'),
                '--format', 'json',
            ])
        self.assertEqual(test_code, 1, err.getvalue())
        self.assertEqual(len(seen_requests), 8)
        for marker in PRIVATE_MARKERS:
            self.assertNotIn(marker, out.getvalue())

        report_json = json.loads(out.getvalue())
        matched_row, inserted_row, same_len_row, unavailable_row = report_json['items']

        # Proxy 1: both exact
        self.assertTrue(matched_row['ok'])
        self.assertEqual(matched_row['reference_checks'], {'matched': 2})
        self.assertNotIn('reference_length_checks', matched_row)
        self.assertEqual(matched_row['targets'][0]['reference_checks'], {'matched': 1})
        self.assertEqual(matched_row['targets'][1]['reference_checks'], {'matched': 1})

        # Proxy 2: inserted line on JS target
        self.assertFalse(inserted_row['ok'])
        self.assertEqual(inserted_row['targets'][0]['reference_checks'], {'matched': 1})
        self.assertEqual(inserted_row['targets'][1]['reference_checks'], {'unverified': 1})
        self.assertEqual(inserted_row['targets'][1]['reference_length_checks'], {'longer': 1})
        self.assertEqual(inserted_row['targets'][1]['outcomes'], {'response_limit': 1})

        # Proxy 3: same byte length, different SHA256 on JS target
        self.assertFalse(same_len_row['ok'])
        self.assertEqual(same_len_row['targets'][0]['reference_checks'], {'matched': 1})
        self.assertEqual(same_len_row['targets'][1]['reference_checks'], {'mismatch': 1})
        self.assertEqual(same_len_row['targets'][1]['outcomes'], {'hash_mismatch': 1})
        self.assertNotIn('reference_length_checks', same_len_row['targets'][1])

        # Proxy 4: unavailable JS target stays unverified, never mismatch
        self.assertFalse(unavailable_row['ok'])
        self.assertEqual(unavailable_row['targets'][0]['reference_checks'], {'matched': 1})
        self.assertEqual(unavailable_row['targets'][1]['reference_checks'], {'unverified': 1})
        self.assertNotIn('reference_length_checks', unavailable_row['targets'][1])

        # Offline integrity report reads target 1 results cleanly.
        results_path = self.file('saved.json', out.getvalue().encode('utf-8'))
        rep_out, rep_err = io.StringIO(), io.StringIO()
        with redirect_stdout(rep_out), redirect_stderr(rep_err):
            rep_code = integrity.main([
                'report', '--reference', js_path, '--results', results_path,
                '--config', str(bundle_path), '--target-index', '1', '--json',
            ])
        self.assertEqual(rep_code, integrity.EXIT_DIFFERENCE, rep_err.getvalue())
        rep_data = json.loads(rep_out.getvalue())
        self.assertEqual(rep_data['results']['reference_checks'], dict(matched=1, mismatch=1, unverified=2))
        self.assertEqual(rep_data['results']['reference_length_checks'], dict(longer=1, shorter=0))

    def test_report_applies_the_target_index_to_the_config_and_the_results(self):
        files = [self.file('text.txt', TEXT_BODY), self.file('app.js', JS_BODY)]
        path = str(self.dir / 'config.json')
        self.assertEqual(self.cli('--pair', URL_TEXT, files[0], '--pair', URL_JS, files[1],
                                  '--out', path)[0], integrity.EXIT_CONSISTENT)
        for index in (0, 1, -1, 2):
            out, err = io.StringIO(), io.StringIO()
            reference = files[index % 2]
            with redirect_stdout(out), redirect_stderr(err):
                code = integrity.main(['report', '--reference', reference, '--sample', reference,
                                       '--config', path, '--target-index', str(index), '--json'])
            if index not in (0, 1):
                self.assertEqual((code, out.getvalue()), (integrity.EXIT_ERROR, ''))
                continue
            self.assertEqual(code, integrity.EXIT_CONSISTENT, err.getvalue())
            findings = json.loads(out.getvalue())['findings']
            self.assertEqual([x['target'] for x in findings if 'target' in x], [index])

    def test_ambiguous_indices_do_not_claim_the_selected_target_matched(self):
        passed = dict(reference_checks=dict(matched=1))
        for targets in ([dict(passed, index=2)], [dict(passed, index=False)],
                        [dict(passed, index=0)] * 2, 1):
            report = integrity.build_report(TEXT_BODY, results=[dict(probe_targets=targets)], target_index=0)
            self.assertEqual(report['status'], 'insufficient')
        report = integrity.build_report(TEXT_BODY, results=[dict(probe_targets=[passed])], target_index=0)
        self.assertEqual(report['results']['reference_checks']['matched'], 1)

    def test_max_eight_files_limit(self):
        args_eight = []
        for idx in range(integrity.MAX_BUNDLE_FILES):
            f = self.file(f'PRIVATE-file-{idx}.txt', f'item-{idx}\n'.encode())
            args_eight.extend(['--pair', f'https://own-service.invalid/item-{idx}', f])
        code, out, _ = self.cli(*args_eight)
        self.assertEqual(code, integrity.EXIT_CONSISTENT)
        cfg = json.loads(out)
        self.assertEqual(len(cfg['targets']), integrity.MAX_BUNDLE_FILES)

        cfg_path = self.file('eight.json', out.encode())
        loaded = proxytool.target_config(SimpleNamespace(
            config=cfg_path, url=None, attempts=1, timeout=5, max_bytes=integrity.DEFAULT_MAX_BYTES))
        self.assertEqual(len(loaded['targets']), integrity.MAX_BUNDLE_FILES)

        ninth = self.file('PRIVATE-file-9.txt', b'item-9\n')
        code, out, err = self.cli(*args_eight, '--pair', 'https://own-service.invalid/item-9', ninth)
        self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))
        self.assertIn('8', err)

    def test_per_file_and_total_volume_limits(self):
        f1 = self.file('PRIVATE-file-1.txt', b'a' * 6)
        f2 = self.file('PRIVATE-file-2.txt', b'b' * 6)
        # Per-file limit exceeded
        code, out, err = self.cli('--pair', URL_TEXT, f1, '--max-bytes', 5)
        self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))
        self.assertIn('limit', err)

        # Total volume limit exceeded even when each file fits --max-bytes
        code, out, err = self.cli(
            '--pair', URL_TEXT, f1, '--pair', URL_JS, f2,
            '--max-bytes', 6, '--max-total-bytes', 10,
        )
        self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))
        self.assertIn('--max-total-bytes', err)

        # Normalization expansion past --max-bytes or --max-total-bytes is refused
        lf_file = self.file('PRIVATE-file-lf.txt', b'a\nb\nc\n')  # 6 bytes -> 9 bytes with crlf
        code, out, _ = self.cli('--pair', URL_TEXT, lf_file, '--newlines', 'crlf', '--max-bytes', 8)
        self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))
        code, out, _ = self.cli(
            '--pair', URL_TEXT, lf_file, '--pair', URL_JS, self.file('PRIVATE-file-ok.js', b'ok'),
            '--newlines', 'crlf', '--max-bytes', 16, '--max-total-bytes', 10,
        )
        self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))

        # Out-of-range limits refused
        for flag, value in (
            ('--max-bytes', 0),
            ('--max-bytes', integrity.MAX_REFERENCE_BYTES + 1),
            ('--max-total-bytes', 0),
            ('--max-total-bytes', integrity.MAX_BUNDLE_TOTAL_BYTES + 1),
        ):
            code, out, _ = self.cli('--pair', URL_TEXT, f1, flag, value)
            self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))

        # Targets larger than 1 MiB emit --max-bytes hint on stderr
        large = self.file('PRIVATE-file-large.bin', b'x' * (integrity.DEFAULT_MAX_BYTES + 1))
        code, _, err = self.cli('--pair', URL_TEXT, large, '--max-bytes', integrity.DEFAULT_MAX_BYTES + 1)
        self.assertEqual(code, integrity.EXIT_CONSISTENT)
        self.assertIn(str(integrity.DEFAULT_MAX_BYTES + 1), err)

    def test_duplicate_and_equivalent_urls_refused_while_distinct_allowed(self):
        f1 = self.file('PRIVATE-file-1.txt', b'one')
        f2 = self.file('PRIVATE-file-2.js', b'two')

        equivalent_pairs = [
            ('https://own-service.invalid/a', 'https://own-service.invalid/a'),
            ('https://own-service.invalid/a', 'HTTPS://OWN-SERVICE.INVALID./a'),
            ('https://own-service.invalid/a', 'https://own-service.invalid:443/a'),
            ('https://own-service.invalid', 'https://own-service.invalid/'),
            ('https://own-service.invalid/a/b/../c', 'https://own-service.invalid/a/c'),
            ('https://own-service.invalid/./c', 'https://own-service.invalid/%2e/c'),
            ('https://own-service.invalid/app.js', 'https://own-service.invalid/%61pp.js'),
            ('https://own-service.invalid/a%2fb', 'https://own-service.invalid/a%2Fb'),
            ('https://[2001:db8::1]/a', 'https://[2001:0db8:0000:0000:0000:0000:0000:0001]/a'),
            ('https://own-service.invalid/a?', 'https://own-service.invalid/a'),
        ]
        for u1, u2 in equivalent_pairs:
            with self.subTest(u1=u1, u2=u2):
                code, out, err = self.cli('--pair', u1, f1, '--pair', u2, f2)
                self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))
                self.assertIn('duplicate or equivalent', err)

        # Distinct URLs (different port, path, or query) are allowed even for identical file content.
        for u1, u2 in (
            ('https://own-service.invalid/a', 'https://own-service.invalid:8443/a'),
            ('https://own-service.invalid/a', 'https://own-service.invalid/b'),
            ('https://own-service.invalid/a?v=1', 'https://own-service.invalid/a?v=2'),
        ):
            with self.subTest(u1=u1, u2=u2):
                code, out, _ = self.cli('--pair', u1, f1, '--pair', u2, f1)
                self.assertEqual(code, integrity.EXIT_CONSISTENT)
                self.assertEqual(len(json.loads(out)['targets']), 2)

    def test_unsafe_urls_refused_without_leaking_secrets(self):
        f1 = self.file('PRIVATE-file-1.txt', TEXT_BODY)
        bad_urls = [
            'http://own-service.invalid/x',
            'ftp://own-service.invalid/x',
            'https://user:secret-pass-val@own-service.invalid/x',
            'https://@own-service.invalid/x',
            'https://own-service.invalid/x#frag',
            'https://own-service.invalid/x#',
            'https://own-service.invalid/x?token=secret-token-val',
            'https://own-service.invalid/x?%74oken=secret-token-val',
            'https://own-service.invalid/x?api_key=secret-key-val',
            'https://own-service.invalid/x?bearer=secret-bearer-val',
            'https://own-service.invalid:/x',
            'https://own-service.invalid:99999/x',
            'https://own-service.invalid/%ZZ',
            'https://own-service.invalid/x y',
            'https://own-service.invalid\\x',
        ]
        for url in bad_urls:
            with self.subTest(url=url):
                code, out, err = self.cli('--pair', url, f1)
                self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))
                for leaked in ('secret-pass-val', 'secret-token-val', 'secret-key-val', 'secret-bearer-val'):
                    self.assertNotIn(leaked, err)

    def test_refuses_symlinks_special_files_unc_and_url_paths(self):
        real = self.file('PRIVATE-file-real.txt', TEXT_BODY)
        link = self.dir / 'PRIVATE-file-link.txt'
        os.symlink(real, link)
        empty = self.file('PRIVATE-file-empty.txt', b'')
        fifo = self.dir / 'PRIVATE-file-fifo'
        if hasattr(os, 'mkfifo'):
            os.mkfifo(fifo)
        else:
            fifo = r'\\.\NUL'  # Windows character device, never an ordinary file.

        bad_paths = [
            str(link),
            str(self.dir),
            str(fifo),
            str(self.dir / 'PRIVATE-file-missing.txt'),
            empty,
            'https://own-service.invalid/remote.js',
            'file:///etc/hosts',
            'file:/etc/hosts',
            r'\\server\share\ref.txt',
            '//server/share/ref.txt',
            r'\\?\UNC\server\share\ref.txt',
            r'\\.\pipe\service',
            'bad\x00name.txt',
        ]
        for bad in bad_paths:
            with self.subTest(bad=bad):
                code, out, _ = self.cli('--pair', URL_TEXT, bad)
                self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))

    def test_error_reading_second_file_leaves_no_partial_file_and_never_overwrites(self):
        first = self.file('PRIVATE-file-1.txt', TEXT_BODY)
        second = self.file('PRIVATE-file-2.js', JS_BODY)
        out_path = self.dir / 'out-bundle.json'

        # Case 1: second file missing/symlink -> no output file created.
        link = self.dir / 'PRIVATE-file-link2.js'
        os.symlink(second, link)
        for bad_second in (str(self.dir / 'missing.js'), str(link), r'\\server\share\app.js'):
            code, out, err = self.cli('--pair', URL_TEXT, first, '--pair', URL_JS, bad_second, '--out', out_path)
            self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))
            self.assertFalse(out_path.exists())
            self.assertIn('#2', err)

        # Case 2: OSError while reading the second file -> no partial file created.
        real_fdopen = os.fdopen

        def fail_second_read(fd, *args, **kwargs):
            handle = real_fdopen(fd, *args, **kwargs)
            if fail_second_read.calls == 1:
                handle.close()
                raise OSError(5, 'simulated I/O failure')
            fail_second_read.calls += 1
            return handle

        fail_second_read.calls = 0
        with patch.object(os, 'fdopen', side_effect=fail_second_read):
            code, out, _ = self.cli('--pair', URL_TEXT, first, '--pair', URL_JS, second, '--out', out_path)
        self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))
        self.assertFalse(out_path.exists())

        # Case 3: simulated file modification during read -> refused, no partial file created.
        stat_orig = os.lstat(second)
        modified = os.stat_result((
            stat_orig.st_mode, stat_orig.st_ino, stat_orig.st_dev, stat_orig.st_nlink,
            stat_orig.st_uid, stat_orig.st_gid, stat_orig.st_size,
            stat_orig.st_atime, stat_orig.st_mtime + 5, stat_orig.st_ctime,
        ))
        lstat_calls = [0]
        real_lstat = os.lstat

        def changing_lstat(path, *args, **kwargs):
            res = real_lstat(path, *args, **kwargs)
            if str(path) == second:
                lstat_calls[0] += 1
                if lstat_calls[0] == 2:
                    return modified
            return res

        with patch.object(os, 'lstat', side_effect=changing_lstat):
            code, out, _ = self.cli('--pair', URL_TEXT, first, '--pair', URL_JS, second, '--out', out_path)
        self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))
        self.assertFalse(out_path.exists())

        # Fail after the complete body has reached the temporary file.
        with patch.object(integrity.os, 'fsync', side_effect=OSError(28, 'no space')) as failed:
            code, out, _ = self.cli('--pair', URL_TEXT, first, '--pair', URL_JS, second, '--out', out_path)
        failed.assert_called_once()
        self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))
        self.assertFalse(out_path.exists())

        race = self.dir / 'racing.json'
        link_file = os.link

        def publish(source, destination):
            self.assertEqual(len(json.loads(Path(source).read_text())['targets']), 2)
            race.write_bytes(b'other writer')
            return link_file(source, destination)

        with patch.object(os, 'link', side_effect=publish):
            code, out, _ = self.cli('--pair', URL_TEXT, first, '--pair', URL_JS, second, '--out', str(race))
        self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))
        self.assertEqual(race.read_bytes(), b'other writer')

        # Case 5: existing file or symlink at --out is never overwritten; non-local --out refused.
        code, _, _ = self.cli('--pair', URL_TEXT, first, '--pair', URL_JS, second, '--out', out_path)
        self.assertEqual(code, integrity.EXIT_CONSISTENT)
        original_bytes = out_path.read_bytes()
        code, out, _ = self.cli('--pair', URL_TEXT, first, '--pair', URL_JS, second, '--out', out_path)
        self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))
        self.assertEqual(out_path.read_bytes(), original_bytes)

        dangling = self.dir / 'dangling-out.json'
        os.symlink(self.dir / 'target-does-not-exist.json', dangling)
        code, out, _ = self.cli('--pair', URL_TEXT, first, '--pair', URL_JS, second, '--out', dangling)
        self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))
        self.assertFalse((self.dir / 'target-does-not-exist.json').exists())

        code, out, _ = self.cli('--pair', URL_TEXT, first, '--out', r'\\server\share\bundle.json')
        self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))

    def test_normalization_statuses_main_dispatch_and_completion_grammar(self):
        bom_crlf = self.file('PRIVATE-file-win.txt', b'\xef\xbb\xbfalpha\r\nbeta\r\n')
        js_crlf = self.file('PRIVATE-file-app.js', b'const x = 1;\r\n')
        expected_text = b'alpha\nbeta\n'
        expected_js = b'const x = 1;\n'

        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main([
                'integrity', 'bundle',
                '--pair', URL_TEXT, bom_crlf,
                '--pair', URL_JS, js_crlf,
                '--bom', 'strip', '--newlines', 'lf',
                '--status', '200', '--status', '206', '--status', '200',
                '--json',
            ])
        self.assertEqual((code, err.getvalue()), (integrity.EXIT_CONSISTENT, ''))
        payload = json.loads(out.getvalue())
        t0, t1 = payload['config']['targets']
        self.assertEqual(t0['sha256'], hashlib.sha256(expected_text).hexdigest())
        self.assertEqual(t0['min_body_bytes'], len(expected_text))
        self.assertEqual(t0['statuses'], [200, 206])
        self.assertEqual(t1['sha256'], hashlib.sha256(expected_js).hexdigest())
        self.assertEqual(t1['min_body_bytes'], len(expected_js))

        # Invalid status refused
        code, _, _ = self.cli('--pair', URL_TEXT, bom_crlf, '--status', 999)
        self.assertEqual(code, integrity.EXIT_ERROR)

        # Verify static completion grammar parses the new bundle subcommand cleanly.
        values, table = completion._grammar({})
        self.assertIn('bundle', table['after/integrity'])
        self.assertIn('--pair', table['flags/integrity/bundle'])
        self.assertIn('--max-total-bytes', values)


if __name__ == '__main__':
    unittest.main()
