"""Wheel data must be complete and exclude local files, even in a stale build."""
from io import BytesIO
from pathlib import Path
import runpy
import tomllib
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
SETUP = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['tool']['setuptools']
verifier = runpy.run_path(str(ROOT / 'packaging/verify_wheel.py'))
verify = verifier['verify']


def sample_wheel(*, extra=None, omit=None, modules=None):
    stream = BytesIO()
    with ZipFile(stream, 'w') as archive:
        for module in (ROOT / 'proxy_workbench').glob('*.py'):
            name = f'proxy_workbench/{module.name}'
            if name != omit:
                archive.writestr(name, (modules or {}).get(name, '# fixture'))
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

    def test_shared_json_module_required_only_for_refactored_wheels(self):
        helper = 'proxy_workbench/json_fields.py'
        self.assertTrue(verify(sample_wheel(omit=helper)))  # Original flat 3.3.3.
        for consumer in ('route_policy', 'vpn_conflicts'):
            with self.subTest(consumer=consumer):
                name = f'proxy_workbench/{consumer}.py'
                modules = {name: (ROOT / name).read_bytes()}
                self.assertTrue(verify(sample_wheel(modules=modules)))
                with self.assertRaisesRegex(ValueError, 'json_fields.py is absent'):
                    verify(sample_wheel(modules=modules, omit=helper))

    def test_unlisted_consumer_missing_or_empty_shared_helper(self):
        helper = 'proxy_workbench/json_fields.py'
        consumer = 'proxy_workbench/desktop.py'  # Not an original consumer.
        for statement in ('from .json_fields import unique_fields',
                          'from . import json_fields as helper',
                          'from proxy_workbench import json_fields',
                          'import os, proxy_workbench.json_fields as helper',
                          'from proxy_workbench.json_fields import unique_fields'):
            with self.subTest(statement=statement):
                modules = {consumer: statement}
                with self.assertRaisesRegex(ValueError, 'json_fields.py is absent'):
                    verify(sample_wheel(modules=modules, omit=helper))
                with self.assertRaisesRegex(ValueError, 'json_fields.py is empty'):
                    verify(sample_wheel(modules={**modules, helper: '  '}))

    def test_shared_helper_import_is_resolved_relative_to_consumer(self):
        imports = verifier['_imports_json_fields']
        nested = 'proxy_workbench/nested/consumer.py'
        self.assertTrue(imports(b'from ..json_fields import unique_fields', nested))
        self.assertTrue(imports(b'from .. import json_fields', nested))
        self.assertFalse(imports(b'from .json_fields import unique_fields', nested))
        self.assertFalse(imports(b'from another_package import json_fields', nested))
        text = b'# from .json_fields import unique_fields\ns = "import proxy_workbench.json_fields"'
        self.assertTrue(verify(sample_wheel(omit='proxy_workbench/json_fields.py',
                                           modules={'proxy_workbench/desktop.py': text})))

    def test_every_gui_asset_is_declared(self):
        from proxy_workbench import gui
        expected = {'ui/index.html', 'ui/app.js', 'ui/style.css'}
        expected.update('ui' + path for path, (file, _) in gui.UI_ASSETS.items() if file.parent == gui.ROOT / 'ui')
        expected.update('ui/i18n/' + pack.name for pack in (ROOT / 'proxy_workbench/ui/i18n').glob('*.js'))
        self.assertEqual(expected, {name for name in SETUP['package-data']['proxy_workbench'] if name.startswith('ui/')})

    def test_rejects_stale_build_data(self):
        for name in ('private.json', 'data/session.json', 'gallery/personal.json',
                     'ui/client.key', 'ui/i18n/user.env'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'unexpected wheel resource'):
                verify(sample_wheel(extra=f'proxy_workbench/{name}'))

    def test_rejects_missing_modules_and_assets(self):
        for name in ('__main__.py', 'dev_clients.py', 'ui/client-examples.js', 'ui/i18n/uk.js', 'ui/wireguard-panel.js', 'ui/wireguard-port.js', 'ui/ssh-port.js', 'ui/dns-gateway.js', 'ui/corporate-pac.js', 'ui/asset-review.js',
                     'ui/provider-replacement.js', 'ui/collection-find.js', 'ui/allowlist-from-usage.js', 'ui/network-trust.js', 'ui/phone-control.js'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'is absent'):
                verify(sample_wheel(omit=f'proxy_workbench/{name}'))

    def test_rejects_missing_gui_and_deferred_modules(self):
        for module in ('gui', 'owner_fetch', 'profile_gallery', 'gallery_bundle', 'check_explanation',
                       'dev_profile', 'dev_docker', 'history_snapshots', 'portable_verify', 'offline_kit',
                       'device_policy_review', 'vpn_devices', 'vpn_grants', 'vpn_subscription',
                       'vpn_country_plan', 'vpn_country_routes', 'country_route_review', 'vpn_pool_update',
                       'vpn_controller', 'vpn_personal', 'portable_wheels',
                       'asset_catalog', 'pipx_mirror', 'allowlist_from_usage_group', 'quick_find', 'quick_find_plan',
                       'personal_pair', 'private_find_plan', 'trusted_networks_windows', 'wireguard_service', 'device_bundle_check',
                       'phone_control_page', 'mcp_status',
                       'dns_lab', 'dns_lab_profile', 'integrity_pair', 'update_preflight',
                       'update_preflight_recovery', 'update_preflight_rehearsal', 'personal_pair_default',
                       'mcp_budget', 'mcp_robots', 'redirect_report', 'har_report_compare', 'har_report_export',
                       'allowlist_from_usage_run', 'allowlist_from_usage_linux', 'allowlist_from_usage_limits',
                       'browser_origin', 'desktop_updates_macos',
                       'gui_views', 'host_vpn_panel', 'wireguard_panel',
                       'gui_result_pages', 'source_catalog_settings', 'api_sources', 'desktop_control',
                       'android_pool', 'app_routes_cli',
                       'vpn_windows_profile_status', 'dns_gateway_region', 'scrapoxy_inventory', 'owner_fetch_receipts',
                       'vpn_linux_home_resume', 'dns_lab_windows', 'export_events_repo',
                       'export_events_bundle', 'export_events_github', 'vpn_linux_portal', 'mcp_playwright_windows',
                       'change_monitor_snapshot', 'exit_screen', 'ipv6_pair_export', 'portable_upgrade',
                       'desktop_updates_database', 'asset_catalog_restore', 'ipv6_pair_checkpoint',
                       'telegram_probe', 'vpn_linux_recovery', '_node_yaml',
                       'asset_catalog_filter', 'target_health_https', 'ssh_port_cost',
                       'ssh_host', 'ssh_host_worker', 'vpn_trust_panel', 'vpn_invite_guides',
                       'match_union', 'backup_recovery',
                       'owner_fetch_har_series', 'cli_sources', 'cli_direct', 'cli_backup', 'cli_pool', 'cli_schedule',
                       'cli_diagnose', 'run_inputs', 'vpn_policy_review', 'source_provenance',
                       'desktop_updates_restart', 'device_bundle_linux', 'personal_dial', 'scrapoxy_port',
                       'group_network_lab', 'network_lab', 'network_recovery', 'proposal_sample', 'source_sample',
                       'private_matches', 'phone_control_port', 'api_job_reads', 'api_collections', 'api_stability',
                       'target_health_plan', 'telegram_receive',
                       'api_page_rows', 'api_result_index', 'community_gallery', 'asset_catalog_mirrors',
                       'export_events_gitea', 'ipv6_pair_site', 'trusted_modems', 'trusted_modems_port', 'android_usb',
                       'android_usb_forward', 'personal_pair_recheck', 'vpn_subscription_compat',
                       'export_selection',
                       'asset_catalog_prepare', 'asset_catalog_core', 'desktop_updates_bundle', 'device_bundle_running', 'ssh_port_batch',
                       'node_port_resume', 'scrapoxy_saved', 'scrapoxy_profiles', 'personal_vpn_macos',
                       'ipv6_pair_domain', 'vpn_subscription_dns',
                       'corporate_pac_policy',
                       'route_policy', 'vpn_leaks', 'vpn_wake', 'vpn_observe_pair',
                       'desktop_updates_download', 'export_files',
                       'corporate_pac_status', 'dev_user_check', 'dev_user_profile', 'oci_cache', 'oci_fleet',
                       'broker_limits', 'corporate_pac_gssapi', 'exit_ip2proxy',
                       'proxybroker', 'proxybroker_history', 'proxybroker_serve', 'router_profile', 'router_profile_refresh',
                       'asset_catalog_panel', 'dns_gateway', 'export_events_archive', 'export_events_local',
                       'change_monitor_crawl4ai', 'change_monitor_servers',
                       'router_profile_home', 'desktop_updates_catalog',
                       'network_trust_routes', 'vpn_app_routes_macos', 'vpn_app_routes_probe',
                       'device_bundle_loopback', 'device_bundle_linux',
                       'telegram_profile', 'whatsapp_proxy', 'wireguard_port', 'wireguard_port_runtime',
                       'system_proxy_gnome', 'personal_udp', 'owner_fetch_pause', 'personal_schedule_recovery', 'local_failures',
                       'provider_allowlist_desktop', 'personal_udp_desktop', 'personal_via', 'corporate_pac_fetch',
                       'route_listener', 'dns_lab_sing_box',
                       'ssh_port', 'ssh_port_panel', 'desktop_updates_receipt', 'dns_gateway_desktop', 'personal_history_family',
                       'owner_fetch_cli', 'corporate_pac_desktop', 'target_health_batch',
                       'vpn_port_windows', 'export_events_live', 'vpn_two_hop', 'vpn_trust',
                       'host_vpn_windows', 'host_vpn_windows_api', 'private_find_advance',
                       'corporate_pac_gateway', 'asset_catalog_geoip', 'corporate_pac_port',
                       'personal_check_ipv6', 'observation_geo', 'vpn_tun_dns',
                       'provider_replacement', 'provider_replacement_webshare', 'provider_sync_pages', 'provider_iproyal_residential',
                       'provider_oxylabs', 'route_pac', 'owner_fetch_har',
                       'wireguard_port_guard', 'wireguard_port_panel', 'wireguard_schedule', 'desktop_linux_events', 'desktop_windows_events',
                       'desktop_updates_windows', 'desktop_updates_install', 'target_health_history', 'target_health_combined',
                       'target_health_transfer',
                       'update_preflight_mirrors',
                       'region_presets', 'region_mirrors', 'history_partition', 'grants_panel', 'export_events', 'web_bot_auth', 'signed_playwright', 'signed_scrapy'):
            with self.subTest(module=module), self.assertRaisesRegex(ValueError, module + r'\.py is absent'):
                verify(sample_wheel(omit=f'proxy_workbench/{module}.py'))
