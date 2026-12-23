"""Offline integrity rule and report: no network, no body or secret in the output."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.sites import integrity
from proxy_workbench.proxies.checks import engine as p
from tests.support.offline_guard import offline_network


URL = 'https://own-service.invalid/integrity/health.txt'
PROXY = 'http://user:fixture-proxy-secret@192.0.2.7:8080'
BODY = 'private-body-marker line one\nline two\n'.encode()
MARKER = 'private-body-marker'


class IntegrityTests(unittest.TestCase):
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
            code = integrity.main(list(argv))
        for text in (out.getvalue(), err.getvalue()):
            self.assertNotIn(MARKER, text)
            self.assertNotIn('fixture-proxy-secret', text)
            self.assertNotIn(str(self.dir), text)
        return code, out.getvalue(), err.getvalue()

    # ------------------------------------------------------------------ rule

    def test_rule_is_a_valid_target_config_with_exact_length(self):
        reference = self.file('ref.txt', BODY)
        code, out, _ = self.cli('rule', '--reference', reference, '--url', URL)
        self.assertEqual(code, integrity.EXIT_CONSISTENT)
        config = json.loads(out)
        target, = config['targets']
        self.assertEqual(target['sha256'], hashlib.sha256(BODY).hexdigest())
        self.assertEqual((target['min_body_bytes'], target['max_body_bytes']), (len(BODY), len(BODY)))
        self.assertEqual((target['url'], target['method'], target['statuses']), (URL, 'GET', [200]))
        # The application's own loader accepts the file unchanged.
        cfg_path = self.file('cfg.json', out.encode())
        args = SimpleNamespace(config=cfg_path, url=None, attempts=1, timeout=5, max_bytes=1048576)
        loaded = p.target_config(args)
        self.assertEqual(loaded['targets'][0]['sha256'], target['sha256'])
        self.assertEqual(loaded['version'], 3)

    def test_rule_normalizes_bom_and_newlines_explicitly(self):
        reference = self.file('ref.txt', b'\xef\xbb\xbfa\r\nb\r\n')
        code, out, _ = self.cli('rule', '--reference', reference, '--url', URL, '--bom', 'strip',
                                '--newlines', 'lf', '--json')
        self.assertEqual(code, 0)
        result = json.loads(out)
        self.assertEqual(result['config']['targets'][0]['sha256'], hashlib.sha256(b'a\nb\n').hexdigest())
        self.assertEqual(result['facts']['source']['bom'], 'utf-8')
        self.assertEqual(result['facts']['source']['newlines'], 'crlf')
        self.assertEqual((result['facts']['rule']['bom'], result['facts']['rule']['newlines']), (None, 'lf'))
        code, out, _ = self.cli('rule', '--reference', reference, '--url', URL, '--no-exact-length')
        self.assertNotIn('max_body_bytes', json.loads(out)['targets'][0])
        self.assertEqual(json.loads(out)['targets'][0]['sha256'], hashlib.sha256(b'\xef\xbb\xbfa\r\nb\r\n').hexdigest())

    def test_rule_refuses_unsafe_or_ambiguous_input(self):
        reference = self.file('ref.txt', BODY)
        for url in ('http://own.invalid/x', 'https://u:p@own.invalid/x', 'https://own.invalid/x#frag',
                    'https://own.invalid/x?token=abc', 'https://own.invalid/x?api_key=1', 'ftp://own.invalid/',
                    'https://own.invalid:99999/'):
            with self.subTest(url=url):
                code, out, err = self.cli('rule', '--reference', reference, '--url', url)
                self.assertEqual((code, out), (integrity.EXIT_ERROR, ''))
                self.assertNotIn('abc', err)
        self.assertEqual(self.cli('rule', '--reference', self.file('e', b''), '--url', URL)[0], integrity.EXIT_ERROR)
        code, _, err = self.cli('rule', '--reference', self.file('big', b'x' * 11), '--url', URL, '--max-bytes', '10')
        self.assertEqual(code, integrity.EXIT_ERROR)
        self.assertIn('limit', err)
        self.assertEqual(self.cli('rule', '--reference', str(self.dir), '--url', URL)[0], integrity.EXIT_ERROR)
        self.assertEqual(self.cli('rule', '--reference', str(self.dir / 'missing'), '--url', URL)[0],
                         integrity.EXIT_ERROR)
        # A UTF-16 file cannot be newline-normalized byte by byte.
        utf16 = self.file('u16', '﻿a\r\n'.encode('utf-16-le'))
        self.assertEqual(self.cli('rule', '--reference', utf16, '--url', URL, '--newlines', 'lf')[0],
                         integrity.EXIT_ERROR)

    def test_rule_out_never_overwrites(self):
        reference = self.file('ref.txt', BODY)
        out_path = self.dir / 'cfg.json'
        self.assertEqual(self.cli('rule', '--reference', reference, '--url', URL, '--out', str(out_path))[0], 0)
        first = out_path.read_bytes()
        self.assertEqual(self.cli('rule', '--reference', reference, '--url', URL, '--out', str(out_path))[0],
                         integrity.EXIT_ERROR)
        self.assertEqual(out_path.read_bytes(), first)

    # ------------------------------------------------------------------ compare

    def test_compare_explains_kind_of_change_without_content(self):
        ref = b'\xef\xbb\xbfalpha\r\nbeta\r\n'
        cases = {
            ref: 'identical',
            b'': 'empty_sample',
            ref[3:]: 'bom_only',
            b'\xef\xbb\xbfalpha\nbeta\n': 'newlines_only',
            b'alpha\nbeta\n': 'bom_and_newlines',
            ref[:8]: 'truncated',
            ref + b'tail': 'extended',
            b'head' + ref: 'prefixed',
            ref[:5] + b'X' + ref[6:]: 'same_length_changed',
            ref[:5] + b'XYZ': 'changed',
        }
        for sample, kind in cases.items():
            with self.subTest(kind=kind):
                result = integrity.compare(ref, sample)
                self.assertEqual(result['kind'], kind)
                self.assertEqual(result['sample_bytes'], len(sample))
        result = integrity.compare(ref, ref[:5] + b'X' + ref[6:])
        self.assertEqual((result['first_difference'], result['changed_reference_bytes']), (5, 1))
        self.assertEqual(integrity.compare(ref, ref + b'+', sample_complete=False)['kind'], 'extended')
        self.assertEqual(integrity.compare(ref, b'Z' + ref, sample_complete=False)['first_difference'], 0)

    def test_newline_and_bom_facts(self):
        self.assertEqual(integrity.newline_style(b'a\r\nb\nc\r')[0], 'mixed')
        self.assertEqual(integrity.newline_style(b'abc')[0], 'none')
        self.assertEqual(integrity.bom_of(b'\xff\xfe\x00\x00x'), 'utf-32-le')
        self.assertEqual(integrity.bom_of(b'\xff\xfex'), 'utf-16-le')
        self.assertEqual(integrity.normalize(b'a\rb\r\nc\n', newlines='crlf'), b'a\r\nb\r\nc\r\n')

    # ------------------------------------------------------------------ report

    def report(self, *extra, reference=BODY):
        code, out, _ = self.cli('report', '--reference', self.file('ref', reference), '--json', *extra)
        return code, json.loads(out)

    def codes(self, report):
        return [finding['code'] for finding in report['findings']]

    def test_report_without_observations_is_insufficient(self):
        code, report = self.report()
        self.assertEqual((code, report['status']), (integrity.EXIT_INSUFFICIENT, 'insufficient'))
        self.assertIn('no_observations', self.codes(report))

    def test_report_known_length_and_sample(self):
        code, report = self.report('--sample', self.file('s', BODY), '--expected-bytes', str(len(BODY)))
        self.assertEqual((code, report['status']), (0, 'consistent'))
        self.assertEqual(self.codes(report), ['length_ok', 'sample_identical'])
        code, report = self.report('--sample', self.file('s2', BODY[:-1]), '--expected-bytes', str(len(BODY) + 4))
        self.assertEqual(code, integrity.EXIT_DIFFERENCE)
        self.assertEqual(self.codes(report), ['length_differs', 'sample_truncated', 'sample_length_differs'])
        code, report = self.report('--sample', self.file('s3', BODY + b'x'), '--max-bytes', str(len(BODY)))
        self.assertEqual(report['sample']['kind'], 'extended')
        self.assertFalse(report['sample']['sample_complete'])

    def test_report_saved_results_do_not_blame_proxies_without_evidence(self):
        def rows(*counts):
            return [dict(proxy=PROXY, reference_checks=dict(zip(integrity.REFERENCE_STATES, c))) for c in counts]

        cases = [
            (rows((2, 0, 1)), 'consistent', 'results_matched'),
            (rows((0, 0, 3)), 'insufficient', 'results_unverified_only'),
            ([dict(proxy=PROXY, ok=True)], 'insufficient', 'results_without_facts'),
            (rows((0, 2, 0), (0, 1, 0)), 'difference', 'results_mismatch_everywhere'),
            (rows((3, 0, 0), (0, 1, 0), (1, 1, 0)), 'difference', 'results_mixed'),
        ]
        for document, status, code in cases:
            with self.subTest(code=code):
                results = self.file(code + '.json', json.dumps(dict(items=document)).encode())
                _, report = self.report('--results', results)
                self.assertEqual(report['status'], status)
                self.assertIn(code, self.codes(report))
                self.assertNotIn('192.0.2.7', json.dumps(report))
        _, report = self.report('--results', self.file('mixed.json', json.dumps(rows((3, 0, 0), (0, 1, 0), (1, 1, 0))).encode()))
        self.assertEqual(report['results']['rows_by_state'],
                         dict(matched_only=1, mismatch_only=1, mixed=1, unverified_only=0, without_facts=0))
        message = next(f['message'] for f in report['findings'] if f['code'] == 'results_mixed')
        self.assertIn('no proof of tampering', message)
        # A single address cannot separate a service change from a path change.
        _, report = self.report('--results', self.file('one.json', json.dumps(rows((0, 2, 0))).encode()))
        message = next(f['message'] for f in report['findings'] if f['code'] == 'results_mismatch_everywhere')
        self.assertIn('cannot tell a service change', message)
        # A changed local sample shifts the explanation to the service.
        _, report = self.report('--results', self.file('one2.json', json.dumps(rows((0, 2, 0))).encode()),
                                '--sample', self.file('changed', b'other'))
        message = next(f['message'] for f in report['findings'] if f['code'] == 'results_mismatch_everywhere')
        self.assertIn('service changed or the reference is stale', message)
        _, report = self.report('--results', self.file('one3.json', json.dumps(rows((0, 2, 0))).encode()),
                                '--sample', self.file('same', BODY))
        message = next(f['message'] for f in report['findings'] if f['code'] == 'results_mismatch_everywhere')
        self.assertIn('no evidence of proxy tampering', message)

    def test_report_reads_samples_per_target_and_jsonl(self):
        row = dict(proxy=PROXY, probe_targets=[
            dict(samples=[dict(ok=True)]),
            dict(samples=[dict(reference='mismatch'), dict(reference='unverified')],
                 outcomes={'hash_mismatch': 1, 'response_limit': 1})])
        jsonl = (json.dumps(row) + '\n\n' + json.dumps(row) + '\n').encode()
        _, report = self.report('--results', self.file('r.jsonl', jsonl), '--target-index', '1')
        self.assertEqual(report['results']['reference_checks'], dict(matched=0, mismatch=2, unverified=2))
        self.assertEqual(report['results']['outcomes'], dict(hash_mismatch=2, response_limit=2))
        _, report = self.report('--results', self.file('r2.jsonl', jsonl), '--target-index', '0')
        self.assertIn('results_without_facts', self.codes(report))
        code, _, err = self.cli('report', '--reference', self.file('ref', BODY), '--results',
                                self.file('bad', b'{"items": [}\nnot json'))
        self.assertEqual(code, integrity.EXIT_ERROR)
        self.assertIn('line 1', err)

    def test_report_compares_config_rule(self):
        crlf = b'a\r\nb\r\n'
        _, out, _ = self.cli('rule', '--reference', self.file('lf', b'a\nb\n'), '--url', URL)
        cfg = self.file('cfg.json', out.encode())
        code, report = self.report('--config', cfg, reference=crlf)
        self.assertIn('config_rule_normalized', self.codes(report))
        _, report = self.report('--config', cfg, reference=b'a\nb\n')
        self.assertIn('config_rule_matches', self.codes(report))
        _, report = self.report('--config', cfg, reference=b'different')
        self.assertIn('config_rule_differs', self.codes(report))
        code, _, _ = self.cli('report', '--reference', self.file('r', BODY), '--config',
                              self.file('badcfg', b'{"targets": [{"url": "https://x.invalid/", "sha256": "zz"}]}'))
        self.assertEqual(code, integrity.EXIT_ERROR)

    # ------------------------------------------------------------------ end to end

    def test_rule_drives_the_standard_checker_and_its_saved_results(self):
        """Config from ``rule`` -> real check_proxy on mock replies -> report."""
        _, out, _ = self.cli('rule', '--reference', self.file('ref', BODY), '--url', URL)
        replies = iter([httpx.Response(200, content=BODY), httpx.Response(200, content=BODY.replace(b'two', b'TWO')),
                        httpx.Response(200, content=BODY + b'x'), httpx.Response(502)])

        def client(proxy, config):
            return httpx.AsyncClient(transport=httpx.MockTransport(lambda request: next(replies)), trust_env=False)

        args = SimpleNamespace(attempts=4, timeout=1, max_bytes=1048576)
        cfg = p.validate_targets(json.loads(out)['targets'], args)
        with patch.object(p, 'proxy_client', client):
            row = asyncio.run(p.check_proxy(PROXY, cfg, p.Rate(0)))
        self.assertEqual(row['reference_checks'], dict(matched=1, mismatch=1, unverified=2))
        self.assertEqual(row['outcomes'].get('response_limit'), 1)
        saved = self.file('saved.json', json.dumps(dict(items=[p._direct_result(
            PROXY, row, SimpleNamespace(min_success=1, max_latency=0))])).encode())
        code, report = self.report('--results', saved, '--target-index', '0')
        self.assertEqual(code, integrity.EXIT_DIFFERENCE)
        self.assertIn('results_mixed', self.codes(report))
        self.assertIn('results_unverified', self.codes(report))
        self.assertNotIn(MARKER, json.dumps(report))

    def test_module_entry_point(self):
        proc = subprocess.run([sys.executable, '-m', 'proxy_workbench.integrity', 'rule', '--reference',
                               self.file('ref', BODY), '--url', URL], capture_output=True, timeout=60,
                              cwd=Path(__file__).resolve().parents[2])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)['targets'][0]['sha256'], hashlib.sha256(BODY).hexdigest())


if __name__ == '__main__':
    unittest.main()
