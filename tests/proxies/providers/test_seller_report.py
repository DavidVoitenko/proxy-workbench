# SPDX-License-Identifier: GPL-3.0-only
"""Offline tests for the self-contained HTML seller report (idea-36)."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest import mock

from proxy_workbench.proxies.checks import checker, engine
from proxy_workbench.proxies.providers import seller_report


def _sample_claim_facts() -> dict:
    return {
        'schema': 'purchase-claim/1',
        'conditions': {
            'purchased_from': 1766000000,
            'purchased_until': 1766003600,
            'checks_from': 1766003600,
            'checks_until': 1766090000,
            'refund_until': 1766200000,
            'country': 'DE',
            'acceptance_stale_hours': 24,
        },
        'quantity': 10,
        'percent': 90,
        'required': 9,
        'floor': 'below',
        'items': 10,
        'findings': [
            {
                'number': 2,
                'failures': [
                    {'at': 1766050000, 'reason': 'authentication'},
                    {'at': 1766060000, 'reason': 'proxy_timeout'},
                ],
                'country_mismatch': True,
                'mixed_country': False,
            },
        ],
        'recheck': 1,
        'availability': {
            'sufficient': 7,
            'order_mismatch': 2,
            'disputed': 1,
            'stale': 0,
            'missing': 0,
        },
        'country_mismatch': 1,
        'reasons': {
            'authentication': 1,
            'refused': 0,
            'proxy_timeout': 1,
            'proxy_error': 0,
            'multiple': 0,
        },
        'observations': {
            'passed': 12,
            'access': 4,
            'service': 2,
            'network': 1,
            'other': 0,
        },
        'refund': 'open',
        'traffic': {
            'state': 'within_limit',
            'limit_bytes': 1_000_000_000,
            'total_bytes': 250_000,
            'lower_bound': False,
        },
        'truncated': 0,
        'rotated': 0,
    }


def _sample_purchase_history() -> dict:
    return {
        'schema': 'purchase-history/1',
        'generated_at': 1766090000,
        'conditions': {
            'purchased_from': 1766000000,
            'purchased_until': 1766003600,
            'checks_from': 1766003600,
            'checks_until': 1766090000,
            'refund_until': 1766200000,
            'country': 'NL',
        },
        'summary': {
            'items': 2,
            'fault_confirmed': 1,
            'unconfirmed': 0,
            'intermittent': 0,
            'working': 1,
            'not_attributable': 0,
            'unchecked': 0,
            'country_mismatch': 0,
        },
        'coverage': {
            'checked_items': 2,
            'unchecked_items': 0,
            'truncated_items': 0,
            'rotated_items': 0,
        },
        'items': [
            {
                'item': 1,
                'verdict': 'working',
                'observations': 4,
                'passed': 4,
                'access_failures': 0,
                'site_failures': 0,
                'unknown': 0,
                'country': {'matched': 4, 'mismatched': 0, 'unrecorded': 0},
            },
            {
                'item': 2,
                'verdict': 'fault_confirmed',
                'observations': 3,
                'passed': 0,
                'access_failures': 3,
                'site_failures': 0,
                'unknown': 0,
                'country': None,
            },
        ],
    }


def _sample_checker_report() -> dict:
    return {
        'total': 3,
        'alive': 1,
        'forged': 1,
        'failed': 2,
        'invalid': 1,
        'duplicates': 2,
        'items': [
            {
                'proxy': 'http://alice:supersecret@45.10.20.30:8080/path?token=xyz',
                'alive': True,
                'forged': False,
                'country': 'DE',
                'latency_ms': 115.4,
                'mbps': 6.25,
                'errors': [],
                'provider': 'PrivateSellerInc',
                'target_url': 'https://internal.example/private',
            },
            {
                'proxy': 'socks5://bob:pw123@192.168.1.50:1080',
                'alive': False,
                'forged': True,
                'country': 'NL',
                'latency_ms': 70.0,
                'mbps': None,
                'errors': ['TLS_CERT_FORGED', 'traceback /Users/owner/secret.py'],
            },
            {
                'proxy': 'http://45.99.88.77:3128',
                'alive': False,
                'forged': False,
                'country': '<script>alert(1)</script>',
                'latency_ms': None,
                'mbps': None,
                'errors': ['TIMEOUT'],
            },
        ],
    }


class SellerReportTests(unittest.TestCase):
    def _assert_self_contained(self, doc: str) -> None:
        self.assertTrue(doc.startswith('<!doctype html>\n'))
        self.assertIn("default-src 'none'; style-src 'unsafe-inline';", doc)
        self.assertNotIn('<script', doc.lower())
        self.assertIsNone(re.search(r'(?:src|href)\s*=\s*["\']\s*(?:https?:)?//', doc, re.I))
        self.assertNotIn('@import', doc.lower())
        self.assertNotIn('—', doc)

    def test_checker_report_privacy_masking_and_public_mode(self):
        report = _sample_checker_report()
        masked_en = seller_report.render_check_report_html(report, lang='en', checked_at=1766090000)
        self._assert_self_contained(masked_en)
        self.assertIn('http://45.10.x.x:8080', masked_en)
        self.assertIn('socks5://[redacted]:1080', masked_en)
        self.assertIn('TLS_CERT_FORGED', masked_en)
        self.assertIn('OTHER_ERROR', masked_en)
        for forbidden in (
            'alice', 'supersecret', 'bob', 'pw123', 'token=xyz', '/path',
            '45.10.20.30', '192.168.1.50', 'PrivateSellerInc',
            'internal.example', '/Users/owner/secret.py', '<script>alert(1)</script>',
        ):
            self.assertNotIn(forbidden, masked_en)

        public_ru = seller_report.render_check_report_html(
            report, lang='ru', checked_at=1766090000, include_addresses=True,
            note='Проверьте замену, пожалуйста.',
        )
        self._assert_self_contained(public_ru)
        self.assertIn('Отчёт о проверке прокси', public_ru)
        self.assertIn('http://45.10.20.30:8080', public_ru)
        self.assertIn('socks5://[redacted]:1080', public_ru)
        self.assertIn('Проверьте замену, пожалуйста.', public_ru)
        for forbidden in ('alice', 'supersecret', 'bob', 'pw123', '192.168.1.50', 'PrivateSellerInc'):
            self.assertNotIn(forbidden, public_ru)

    def test_claim_and_purchase_history_render_in_en_and_ru(self):
        for lang, expected_claim, expected_hist in (
            ('en', 'Proxy order check report', 'Batch acceptance report'),
            ('ru', 'Отчёт по заказу прокси', 'Отчёт о приёмке партии'),
        ):
            claim_html = seller_report.render_html(
                _sample_claim_facts(), lang=lang, remedy='replacement', generated_at=1766090000,
            )
            self._assert_self_contained(claim_html)
            self.assertIn(expected_claim, claim_html)
            self.assertIn('#2', claim_html)
            self.assertIn('DE', claim_html)

            hist_html = seller_report.render_html(_sample_purchase_history(), lang=lang)
            self._assert_self_contained(hist_html)
            self.assertIn(expected_hist, hist_html)
            self.assertIn('#1', hist_html)
            self.assertIn('#2', hist_html)

    def test_rejects_invalid_documents_and_unsafe_notes(self):
        for bad_note in (
            'password is abc',
            'мой токен здесь',
            'contact me at user@example.com',
            'see https://example.com',
            'order 12345',
            'x' * 701,
            'a' * 35,
        ):
            with self.subTest(note=bad_note), self.assertRaises(seller_report.SellerReportError):
                seller_report.validate_note(bad_note)

        with self.assertRaises(seller_report.SellerReportError):
            seller_report.render_html({'schema': 'unknown/1'})
        bad_report = _sample_checker_report()
        bad_report['alive'] = True
        with self.assertRaises(seller_report.SellerReportError):
            seller_report.render_html(bad_report)
        with self.assertRaises(seller_report.SellerReportError):
            seller_report.render_html(_sample_checker_report(), lang='de')

    def test_cli_atomic_write_oversized_input_and_checker_html_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'check.json'
            dst = root / 'out.html'
            src.write_text(json.dumps(_sample_checker_report()), encoding='utf-8')
            rc = seller_report.main(['--input', str(src), '--output', str(dst), '--lang', 'ru'])
            self.assertEqual(rc, 0)
            html_out = dst.read_text(encoding='utf-8')
            self._assert_self_contained(html_out)
            self.assertIn('Отчёт о проверке прокси', html_out)

            # Oversized input rejected with exit code 2.
            big = root / 'big.json'
            big.write_bytes(b' ' * (seller_report.MAX_INPUT_BYTES + 1))
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(seller_report.main(['--input', str(big)]), 2)

            # Integration with checker.main --format html.
            list_file = root / 'list.txt'
            list_file.write_text('http://45.10.20.30:8080\n', encoding='utf-8')

            async def fake_run(proxies, config, args, *, denylist=None):
                return {'items': [{'proxy': 'http://45.10.20.30:8080', 'ok': True, 'latency_ms': 42.0, 'errors': []}]}

            stdout = io.StringIO()
            with (mock.patch.object(engine, '_direct_checks', side_effect=fake_run),
                  mock.patch('sys.stdout', stdout)):
                code = checker.main([
                    str(list_file), '--data', str(root), '--no-detect-protocols',
                    '--format', 'html', '--lang', 'ru',
                ])
            self.assertEqual(code, 0)
            rendered = stdout.getvalue()
            self._assert_self_contained(rendered)
            self.assertIn('http://45.10.x.x:8080', rendered)
            self.assertNotIn('45.10.20.30', rendered)


if __name__ == '__main__':
    unittest.main()
