"""Offline tests for read-only antivirus detection, safe guidance and CLI output."""
import base64
import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.base import i18n, project_sign
from proxy_workbench.network.dns.system import Done
from proxy_workbench.repair import antivirus, plan
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.repair.host import Host
from .test_plan import Fixture, Windows


class ProductsAndGuidanceTests(unittest.TestCase):
    def test_guidance_does_not_create_persistent_exceptions(self):
        for lang in ('ru', 'en'):
            with patch.object(i18n, 'LANG', lang):
                result = antivirus.guidance('win32', [*antivirus._NAMES, 'ClamAV'])
                steps = ' '.join(row['steps'] for row in result['products']).lower()
                for phrase in ('add exception', 'добавить исключение', 'allow on device', 'разрешить на устройстве',
                               '.fp', '→ restore', '→ восстановить'):
                    self.assertNotIn(phrase, steps)

    def test_products_matches_brands_and_rejects_hostile_inputs(self):
        self.assertEqual(
            antivirus.products(['Windows Defender', 'Защитник Windows', 'ESET NOD32 Antivirus', 'Dr.Web Security Space']),
            ['Microsoft Defender', 'ESET', 'Dr.Web'],
        )
        self.assertEqual(antivirus.products(['Kaspersky Free', 'Sophos Endpoint']), ['Kaspersky', 'Sophos'])
        for bad in (None, 'Defender', {}, [123], ['x' * 161], ['Defender'] * 33):
            self.assertEqual(antivirus.products(bad), [])

    def test_every_brand_has_safe_guidance_on_every_platform(self):
        all_brands = sorted(set(antivirus._NAMES) | set(antivirus._PATHS['darwin']) | set(antivirus._PATHS['linux']))
        for platform in ('win32', 'darwin', 'linux'):
            for lang in ('ru', 'en'):
                with patch.object(i18n, 'LANG', lang):
                    info = antivirus.guidance(platform, all_brands)
                    self.assertEqual([item['name'] for item in info['products']], all_brands)
                    self.assertIn('SHA-256', info['advice'])
                    self.assertNotIn('\u2014', info['advice'])
                    if lang == 'ru':
                        self.assertIn('включённой', info['advice'])
                    else:
                        self.assertIn('Keep protection on', info['advice'])
                    for item in info['products']:
                        self.assertTrue(item['steps'])
                        self.assertNotIn('\u2014', item['steps'])
                    empty = antivirus.guidance(platform, [])
                    self.assertEqual(empty['products'], [])
                    self.assertIn('SHA-256', empty['advice'])


class DetectTests(Fixture):
    platform = 'win32'

    def fake(self, executable, *args):
        return ''

    def test_windows_script_has_registry_fallback_and_never_uses_win32_product(self):
        self.assertIn('SecurityCenter2', antivirus.WINDOWS)
        self.assertIn('Uninstall\\*', antivirus.WINDOWS)
        self.assertNotIn('Win32_Product', antivirus.WINDOWS)

    def test_both_windows_queries_bound_names_before_serializing_the_shared_scan(self):
        self.assertEqual(antivirus.WINDOWS.count('.Length -le 160'), 2)

    def test_windows_detect_parses_output_and_handles_errors_and_cancel(self):
        def ok(argv, timeout):
            script = base64.b64decode(argv[-1]).decode('utf-16-le')
            self.assertIn('SecurityCenter2', script)
            return Done(0, json.dumps(['Microsoft Defender', 'Bitdefender Antivirus']), '')

        self.assertEqual(antivirus.detect(Host('win32', ok, home=self.home, environ=self.env)), ['Microsoft Defender', 'Bitdefender'])
        self.assertEqual(antivirus.detect(Host('win32', lambda *_, **__: Done(1, '', 'err'), home=self.home, environ=self.env)), [])
        self.assertEqual(antivirus.detect(Host('win32', lambda *_, **__: Done(0, '{not-json', ''), home=self.home, environ=self.env)), [])
        with self.assertRaises(UnblockError) as caught:
            antivirus.detect(self.host(stopped=lambda: True))
        self.assertEqual(caught.exception.code, 'cancelled')

    def test_macos_and_linux_detect_with_mocked_exists(self):
        mac = self.host()
        mac.platform = 'darwin'
        self.assertEqual(
            antivirus.detect(mac, exists=lambda p: p in {'/Applications/Malwarebytes.app', '/Applications/Norton 360.app'}),
            ['Malwarebytes', 'Norton'],
        )
        linux = self.host()
        linux.platform = 'linux'
        self.assertEqual(
            antivirus.detect(linux, exists=lambda p: p in {'/usr/bin/clamscan', '/opt/drweb.com/bin/drweb-ctl'}),
            ['ClamAV', 'Dr.Web'],
        )
        self.assertEqual(antivirus.detect(linux, exists=lambda _: False), [])


class PlanAndCliTests(Windows):
    def test_review_attaches_antivirus_only_when_detected(self):
        self.data['antivirus'] = ['Windows Defender', 'ESET Security']
        result, _ = self.review()
        self.assertEqual([item['name'] for item in result['antivirus']['products']], ['Microsoft Defender', 'ESET'])
        self.data['antivirus'] = []
        result, _ = self.review()
        self.assertNotIn('antivirus', result)

    def test_review_attaches_antivirus_on_linux(self):
        self.platform = 'linux'
        with patch.object(antivirus, '_exists', side_effect=lambda p: p == '/usr/bin/clamscan'):
            with patch('proxy_workbench.repair.unix.inspect'):
                result, _ = plan.review(self.host())
        self.assertEqual([item['name'] for item in result['antivirus']['products']], ['ClamAV'])

    def test_cli_diagnose_antivirus_json_and_text(self):
        out, err = io.StringIO(), io.StringIO()
        with (patch('proxy_workbench.repair.host.Host', side_effect=lambda **kw: self.host(**kw)),
              patch.object(antivirus, 'detect', return_value=['Kaspersky']),
              patch.object(project_sign, 'use'),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)):
            status = entry.main(['diagnose', 'antivirus', '--json', '--data', str(self.home)])
        self.assertEqual(status, 0, err.getvalue())
        body = json.loads(out.getvalue())
        self.assertEqual(body['platform'], 'win32')
        self.assertEqual([item['name'] for item in body['products']], ['Kaspersky'])
        self.assertIn('SHA-256', body['advice'])

        out, err = io.StringIO(), io.StringIO()
        with (patch('proxy_workbench.repair.host.Host', side_effect=lambda **kw: self.host(**kw)),
              patch.object(antivirus, 'detect', return_value=['Kaspersky']),
              patch.object(project_sign, 'use'),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)):
            status = entry.main(['diagnose', 'antivirus', '--data', str(self.home)])
        self.assertEqual(status, 0, err.getvalue())
        self.assertIn('Kaspersky:', out.getvalue())
        self.assertLess(out.getvalue().index('SHA-256'), out.getvalue().index('Kaspersky:'))

        out, err = io.StringIO(), io.StringIO()
        with (patch.object(project_sign, 'use'),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)):
            status = entry.main(['diagnose', 'antivirus', 'extra', '--data', str(self.home)])
        self.assertEqual(status, 2)
