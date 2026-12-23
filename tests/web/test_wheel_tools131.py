"""Wheel data must be complete and exclude local files, even in a stale build."""
from io import BytesIO
from pathlib import Path
import runpy
import tomllib
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[2]
SETUP = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['tool']['setuptools']
verify = runpy.run_path(str(ROOT / 'packaging/verify_wheel.py'))['verify']


def sample_wheel(*, extra=None, omit=None):
    stream = BytesIO()
    with ZipFile(stream, 'w') as archive:
        for module in (ROOT / 'proxy_workbench').rglob('*.py'):
            name = module.relative_to(ROOT).as_posix()
            if name != omit:
                archive.writestr(name, '# fixture')
        for package, files in SETUP['package-data'].items():
            for filename in files:
                name = f"{package.replace('.', '/')}/{filename}"
                if name != omit:
                    directory = SETUP['package-dir'].get(package, package.replace('.', '/'))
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

    def test_every_gui_asset_is_declared(self):
        from proxy_workbench.web import app as gui
        expected = {'ui/index.html', 'ui/app.js', 'ui/style.css'}
        expected.update('ui' + path for path, (file, _) in gui.UI_ASSETS.items() if file.is_relative_to(gui.ROOT / 'ui'))
        expected.update('ui/i18n/' + pack.name for pack in (ROOT / 'proxy_workbench/ui/i18n').glob('*.js'))
        self.assertEqual(expected, {name for name in SETUP['package-data']['proxy_workbench'] if name.startswith('ui/')})

    def test_rejects_stale_build_data(self):
        for name in ('private.json', 'data/session.json', 'gallery/personal.json',
                     'ui/client.key', 'ui/i18n/user.env', 'unblock/nodes.json', 'other/module.py',
                     'removed_module.py', 'unblock/removed_module.py'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'unexpected wheel resource'):
                verify(sample_wheel(extra=f'proxy_workbench/{name}'))

    def test_rejects_missing_modules_and_assets(self):
        for name in ('unblock/nodes/formats.py', 'unblock/public_sources.json', 'unblock/whitelist_data.json',
                     'unblock/seed_servers.json',
                     'data/dns-regions.json', 'gateway/rotation/automatic.py', 'gateway/rotation/mobile.py', 'gateway/rotation/modem.py', 'proxies/export/antidetect.py',
                     'proxies/export/antidetect_push.py', 'network/dns/system.py', 'network/dns/system_apply.py', 'integrations/dev/appsec_tools.py', 'network/ipv6_prefix.py',
                     'network/ipv6_prefix_server.py', 'integrations/proxybroker/directories.py', 'network/system_proxy_networksetup.py', 'ui/unblock.js',
                     '__main__.py', 'integrations/dev/clients.py', 'ui/client-examples.js', 'ui/i18n/uk.js', 'ui/wireguard-panel.js', 'ui/wireguard-port.js', 'ui/ssh-port.js', 'ui/dns-gateway.js', 'ui/corporate-pac.js', 'ui/asset-review.js',
                     'ui/provider-replacement.js', 'ui/collection-find.js', 'ui/allowlist-from-usage.js', 'ui/network-trust.js', 'ui/phone-control.js'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'is absent'):
                verify(sample_wheel(omit=f'proxy_workbench/{name}'))

    def test_rejects_missing_gui_and_deferred_modules(self):
        for module in ('web/app', 'sites/owner_fetch', 'integrations/gallery/profiles', 'integrations/gallery/bundle', 'reports/check_explanation',
                       'integrations/dev/profile', 'integrations/dev/docker', 'proxies/history/snapshots', 'delivery/portable_verify', 'delivery/offline_kit',
                       'vpn/clients/policy_review', 'vpn/clients/devices', 'vpn/sharing/grants', 'vpn/sharing/server',
                       'vpn/country_plan', 'vpn/country_routes', 'vpn/country_route_review', 'vpn/pool_update',
                       'vpn/controller', 'vpn/personal', 'delivery/portable_wheels',
                       'delivery/catalog/releases', 'delivery/pipx_mirror', 'gateway/allowlist_from_usage_group', 'proxies/results/quick_find', 'proxies/results/quick_find_plan',
                       'proxies/own/pair', 'proxies/own/search/plan', 'network/trusted_networks_windows', 'vpn/wireguard/service', 'vpn/devices/bundle_check',
                       'vpn/devices/phone_control_page', 'integrations/mcp/status',
                       'network/dns/lab', 'network/dns/lab_profile', 'sites/integrity_pair', 'delivery/update_preflight',
                       'delivery/update_preflight_recovery', 'delivery/update_preflight_rehearsal', 'proxies/own/pair_default',
                       'integrations/mcp/budget', 'integrations/mcp/robots', 'sites/regions/redirect_report', 'sites/regions/har_report_compare', 'sites/regions/har_report_export',
                       'gateway/allowlist_from_usage_run', 'gateway/allowlist_from_usage_linux', 'gateway/allowlist_from_usage_limits',
                       'base/browser_origin', 'desktop/updates/desktop_macos',
                       'web/views', 'vpn/host_vpn_panel', 'vpn/wireguard/panel',
                       'web/result_pages', 'proxies/sources/catalog_settings', 'web/api/sources', 'desktop/control',
                       'vpn/clients/android_pool', 'vpn/clients/app_routes_cli',
                       'vpn/windows/profile_status', 'network/dns/gateway_region', 'integrations/scrapoxy/inventory', 'sites/owner_fetch_receipts',
                       'vpn/linux/home_resume', 'network/dns/lab_windows', 'proxies/export/events_repo',
                       'proxies/export/events_bundle', 'proxies/export/events_github', 'vpn/linux/portal', 'integrations/mcp/playwright_windows',
                       'integrations/monitor/snapshot', 'gateway/exit_screen', 'sites/ipv6_pair_export', 'desktop/updates/portable_upgrade',
                       'desktop/updates/desktop_database', 'delivery/catalog/restore', 'sites/ipv6_pair_checkpoint',
                       'integrations/telegram/probe', 'vpn/linux/recovery', 'vpn/clients/node_yaml',
                       'delivery/catalog/filter', 'proxies/health/https', 'vpn/ssh/port_cost',
                       'vpn/ssh/host', 'vpn/ssh/host_worker', 'vpn/trust_panel', 'vpn/sharing/invite_guides',
                       'proxies/results/match_union', 'base/storage/backup_recovery',
                       'sites/owner_fetch_har_series', 'cli/sources', 'cli/direct', 'cli/backup', 'cli/pool', 'cli/schedule',
                       'cli/diagnose', 'proxies/jobs/run_inputs', 'vpn/policy_review', 'proxies/sources/provenance',
                       'desktop/updates/desktop_restart', 'vpn/devices/bundle_linux', 'base/private_dial', 'integrations/scrapoxy/port',
                       'gateway/group_network_lab', 'network/lab', 'network/recovery', 'proxies/sources/proposal_sample', 'proxies/sources/sample',
                       'proxies/own/search/matches', 'vpn/devices/phone_control_port', 'web/api/job_reads', 'web/api/collections', 'web/api/stability',
                       'proxies/health/plan', 'integrations/telegram/receive',
                       'web/api/page_rows', 'web/api/result_index', 'integrations/gallery/approved', 'delivery/catalog/mirrors',
                       'proxies/export/events_gitea', 'sites/ipv6_pair_site', 'network/trusted_modems', 'network/trusted_modems_port', 'vpn/devices/android_usb',
                       'vpn/devices/android_usb_forward', 'proxies/own/pair_recheck', 'vpn/sharing/compat',
                       'proxies/export/selection',
                       'delivery/catalog/prepare', 'delivery/catalog/core', 'desktop/updates/desktop_bundle', 'vpn/devices/bundle_running', 'vpn/ssh/port_batch',
                       'vpn/clients/node_port_resume', 'integrations/scrapoxy/saved', 'integrations/scrapoxy/profiles', 'vpn/macos/personal_app',
                       'sites/ipv6_pair_domain', 'vpn/sharing/dns',
                       'network/corporate/pac_policy',
                       'base/route_policy', 'vpn/leaks', 'vpn/wake', 'vpn/observe_pair',
                       'desktop/updates/desktop_download', 'proxies/export/files',
                       'network/corporate/pac_status', 'integrations/dev/user_check', 'integrations/dev/user_profile', 'integrations/oci_cache', 'integrations/oci_fleet',
                       'gateway/rotation/broker_limits', 'network/corporate/pac_gssapi', 'gateway/exit_ip2proxy',
                       'integrations/proxybroker/queue', 'integrations/proxybroker/history', 'integrations/proxybroker/serve', 'network/router_profile', 'network/router_profile_refresh',
                       'delivery/catalog/panel', 'network/dns/gateway', 'proxies/export/events_archive', 'proxies/export/events_local',
                       'integrations/monitor/crawl4ai', 'integrations/monitor/servers',
                       'network/router_profile_home', 'desktop/updates/desktop_catalog',
                       'network/trust_routes', 'vpn/macos/app_routes', 'vpn/clients/app_routes_probe',
                       'vpn/devices/bundle_loopback', 'vpn/devices/bundle_linux',
                       'integrations/telegram/profile', 'integrations/whatsapp_proxy', 'vpn/wireguard/port', 'vpn/wireguard/port_runtime',
                       'network/system_proxy_gnome', 'proxies/own/udp', 'sites/owner_fetch_pause', 'proxies/own/schedule_recovery', 'proxies/health/local_failures',
                       'proxies/providers/allowlist_desktop', 'proxies/own/udp_desktop', 'proxies/own/via', 'network/corporate/pac_fetch',
                       'network/route_listener', 'network/dns/lab_sing_box',
                       'vpn/ssh/port', 'vpn/ssh/port_panel', 'desktop/updates/desktop_receipt', 'network/dns/gateway_desktop', 'proxies/own/history_family',
                       'sites/owner_fetch_cli', 'network/corporate/pac_desktop', 'proxies/health/batch',
                       'vpn/windows/port', 'proxies/export/events_live', 'vpn/two_hop', 'vpn/trust',
                       'vpn/windows/host_vpn', 'vpn/windows/host_vpn_api', 'proxies/own/search/advance',
                       'network/corporate/pac_gateway', 'delivery/catalog/geoip', 'network/corporate/pac_port',
                       'proxies/own/check_ipv6', 'proxies/checks/observation_geo', 'vpn/clients/tun_dns',
                       'proxies/providers/replacement', 'proxies/providers/replacement_webshare', 'proxies/providers/sync_pages', 'proxies/providers/iproyal_residential',
                       'proxies/providers/oxylabs', 'network/route_pac', 'sites/owner_fetch_har',
                       'vpn/wireguard/port_guard', 'vpn/wireguard/port_panel', 'vpn/wireguard/schedule', 'desktop/linux_events', 'desktop/windows_events',
                       'desktop/updates/desktop_windows', 'desktop/updates/desktop_install', 'proxies/health/history', 'proxies/health/combined',
                       'proxies/health/transfer',
                       'delivery/update_preflight_mirrors',
                       'sites/regions/presets', 'sites/regions/mirrors', 'proxies/history/partition', 'vpn/sharing/grants_panel', 'proxies/export/events', 'sites/web_bot_auth', 'sites/signed_playwright', 'sites/signed_scrapy'):
            with self.subTest(module=module), self.assertRaisesRegex(ValueError, module + r'\.py is absent'):
                verify(sample_wheel(omit=f'proxy_workbench/{module}.py'))
