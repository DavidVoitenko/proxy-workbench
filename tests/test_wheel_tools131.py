"""Wheel data must be complete and exclude local files, even in a stale build."""
from io import BytesIO
from pathlib import Path
import runpy
import tomllib
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
SETUP = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['tool']['setuptools']
verify = runpy.run_path(str(ROOT / 'packaging/verify_wheel.py'))['verify']


def sample_wheel(*, extra=None, omit=None):
    stream = BytesIO()
    with ZipFile(stream, 'w') as archive:
        for module in (ROOT / 'proxy_workbench').glob('*.py'):
            name = f'proxy_workbench/{module.name}'
            if name != omit:
                archive.writestr(name, '# fixture')
        for package, files in SETUP['package-data'].items():
            for filename in files:
                name = f"{package.replace('.', '/')}/{filename}"
                if name != omit:
                    directory = SETUP['package-dir'].get(package, package)
                    archive.write(ROOT / directory / filename, name)
        if extra:
            archive.writestr(extra, 'synthetic data')
    return stream


class WheelResources(unittest.TestCase):
    def test_explicit_manifest_matches_verifier(self):
        self.assertIs(SETUP['include-package-data'], False)
        for files in SETUP['package-data'].values():
            for name in files:
                self.assertNotRegex(name, r'[*?\[]')
        self.assertTrue(verify(sample_wheel()))

    def test_rejects_stale_build_data(self):
        for name in ('private.json', 'data/session.json', 'gallery/personal.json',
                     'ui/client.key', 'ui/i18n/user.env'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'unexpected wheel resource'):
                verify(sample_wheel(extra=f'proxy_workbench/{name}'))

    def test_rejects_missing_modules_and_assets(self):
        for name in ('__main__.py', 'dev_clients.py', 'ui/client-examples.js', 'ui/i18n/uk.js'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'is absent'):
                verify(sample_wheel(omit=f'proxy_workbench/{name}'))

    def test_rejects_missing_gui_and_deferred_modules(self):
        for module in ('gui', 'owner_fetch', 'profile_gallery', 'gallery_bundle', 'check_explanation',
                       'dev_profile', 'dev_docker', 'history_snapshots', 'portable_verify', 'offline_kit',
                       'device_policy_review', 'vpn_devices', 'vpn_grants', 'vpn_subscription',
                       'vpn_country_plan', 'vpn_country_routes', 'country_route_review', 'vpn_pool_update',
                       'vpn_controller', 'vpn_personal', 'portable_wheels',
                       'dns_lab', 'dns_lab_profile', 'integrity_pair', 'update_preflight',
                       'corporate_pac_status', 'dev_user_check', 'dev_user_profile', 'oci_cache',
                       'region_presets', 'history_partition', 'grants_panel', 'export_events', 'web_bot_auth', 'signed_playwright', 'signed_scrapy'):
            with self.subTest(module=module), self.assertRaisesRegex(ValueError, module + r'\.py is absent'):
                verify(sample_wheel(omit=f'proxy_workbench/{module}.py'))
