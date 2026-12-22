"""Verify runtime resources in the wheel, without importing the source checkout."""
import ast
from importlib.util import resolve_name
import json
from pathlib import Path
import sys
import zipfile


def _imports_json_fields(source, name):
    """Recognize static imports of the root helper without importing the wheel."""
    if source.isascii() and b'json_fields' not in source:
        return False
    package = name.rsplit('/', 1)[0].replace('/', '.')
    target = 'proxy_workbench.json_fields'
    for node in ast.walk(ast.parse(source, filename=name)):
        if isinstance(node, ast.Import):
            if any(alias.name == target for alias in node.names):
                return True
        elif isinstance(node, ast.ImportFrom):
            module = '.' * node.level + (node.module or '')
            try:
                resolved = resolve_name(module, package)
            except ImportError:  # Relative import outside this package is not the helper.
                continue
            if resolved == target or (resolved == 'proxy_workbench' and
                                      any(alias.name == 'json_fields' for alias in node.names)):
                return True
    return False


def verify(path):
    with zipfile.ZipFile(path) as wheel:
        resources = set()

        def resource(name):
            resources.add(name)
            try:
                return wheel.read(name)
            except KeyError as error:
                raise ValueError(f'{name} is absent') from error

        # Also cover modules imported only when a GUI session or a subcommand starts.
        for module in ('__init__', '__main__', 'proxytool', 'desktop', 'gui', 'owner_fetch',
                       'jobs_contract', 'jobs_reads', 'jobs_recovery',
                       'schedule_budgets', 'schedule_messages', 'schedule_notifications',
                       'schedule_power', 'schedule_windows',
                       'export_clients', 'export_contract', 'export_reports',
                       'gateway_clients', 'gateway_pool', 'gateway_relay',
                       'db_backup', 'db_collections', 'db_connection',
                       'db_retention', 'db_secrets',
                       'proxybroker_cli', 'proxybroker_selection', 'proxybroker_sources',
                       'region_report_inputs', 'region_report_verdicts',
                       'vpn_conflict_guidance',
                       'check_attempts',
                       'personal_check_run', 'personal_listener',
                       'personal_tls',
                       'android_usb_approval',
                       'android_usb_windows',
                       'private_find_resume',
                       'private_service_control',
                       'trusted_modems_journal',
                       'signed_find',
                       'local_arguments',
                       'personal_post',
                       'api_outage_retry',
                       'release_inventory',
                       'desktop_artifacts', 'desktop_autostart', 'desktop_commands', 'desktop_tun_session', 'desktop_profile',
                       'desktop_tray', 'desktop_wake', 'proxybroker_post', 'target_health_digest', 'target_health_private',
                       'device_bundle_panel', 'provider_budget_combined', 'node_port_pipeline', 'sing_box_pins',
                       'source_http', 'collection_inputs', 'collection_store', 'collection_run',
                       'workbench', 'candidate_selection', 'probe_config', 'probe_runtime',
                       'probe_transport', 'probe_http', 'probe_results', 'scan_plan', 'scan_run', 'scan_jobs',
                       'api_artifacts', 'api_checks', 'api_export_view', 'api_ranked_chunks', 'api_gateway', 'api_jobs', 'api_legacy',
                       'api_profiles', 'api_query', 'api_reservations', 'api_results', 'api_service',
                       'api_v1_contract', 'api_v1_errors', 'api_v1_events', 'api_v1_http', 'api_v1_identity',
                       'api_v1_limits', 'api_v1_responses', 'api_v1_routes', 'api_v1_validation', 'gui_actions',
                       'gui_annotations', 'gui_assets', 'gui_desktop', 'gui_diagnostics', 'gui_documents',
                       'gui_events', 'gui_gateway', 'gui_http', 'gui_jobs', 'gui_keys', 'gui_measurements',
                       'gui_panels', 'gui_pools', 'gui_post', 'gui_publication', 'gui_result_scope', 'gui_schedules',
                       'gui_service_sets', 'gui_settings', 'gui_source_scope', 'gui_sources', 'gui_strict_post',
                       'gui_worker',
                       'pipeline_benchmark', 'pipeline_config', 'pipeline_contract', 'pipeline_items',
                       'pipeline_limits', 'probe_capabilities', 'probe_contract', 'probe_dnsbl', 'probe_judge',
                       'probe_reference', 'probe_speed', 'probe_targets', 'proxybroker_preflight',
                       'source_desk_feeds', 'source_desk_imports', 'source_desk_sources', 'source_desk_store',
                       'clients', 'dev_clients', 'web_bot_auth', 'signed_playwright', 'signed_scrapy',
                       'i18n', 'vpn_preview', 'profile_gallery', 'gallery_bundle',
                       'dev_profile', 'dev_docker', 'history_snapshots', 'portable_verify', 'offline_kit',
                       'device_policy_review', 'vpn_devices', 'vpn_grants', 'vpn_subscription',
                       'vpn_country_plan', 'vpn_country_routes', 'country_route_review', 'vpn_pool_update',
                       'vpn_controller', 'vpn_personal', 'portable_wheels', 'vpn_app_routes',
                       'vpn_invites', 'vpn_invite_page', 'vpn_share_tls', 'vpn_share', 'device_attention', 'run_eta',
                       'dns_lab', 'dns_lab_profile', 'integrity_pair', 'update_preflight',
                       'update_preflight_recovery', 'update_preflight_rehearsal', 'desktop_updates', 'personal_pair_default',
                       'mcp_budget', 'mcp_robots', 'redirect_report', 'har_report_compare', 'har_report_export',
                       'allowlist_from_usage_run', 'allowlist_from_usage_linux', 'allowlist_from_usage_limits',
                       'browser_origin', 'desktop_updates_macos',
                       'gui_views', 'gui_collections', 'gui_maintenance', 'workspace_move', 'host_vpn_panel', 'wireguard_panel',
                       'gui_result_pages', 'source_catalog_settings', 'api_sources', 'api_schedules', 'desktop_control',
                       'android_pool', 'app_routes_cli', 'vpn_app_routes_transport', 'vpn_app_routes_windows',
                       'vpn_windows_profile_status', 'dns_gateway_region', 'scrapoxy_inventory', 'owner_fetch_receipts',
                       'vpn_linux_home_resume', 'dns_lab_windows', 'export_events_repo',
                       'export_events_bundle', 'export_events_github', 'vpn_linux_portal', 'mcp_playwright_windows',
                       'change_monitor_snapshot', 'exit_screen', 'ipv6_pair_export', 'portable_upgrade', 'portable_appimage',
                       'desktop_updates_database', 'asset_catalog_restore', 'ipv6_pair_checkpoint',
                       'telegram_probe', 'vpn_linux_recovery', '_node_yaml',
                       'asset_catalog_filter', 'target_health_https', 'ssh_port_cost',
                       'ssh_host', 'ssh_host_journal', 'ssh_host_journal_windows',
                       'ssh_host_worker', 'vpn_trust_panel', 'vpn_invite_guides',
                       'match_union', 'backup_recovery', 'workspace_guard', 'migration_plan', 'db_startup',
                       'owner_fetch_har_series', 'cli_sources', 'cli_direct', 'cli_backup', 'cli_pool', 'cli_schedule',
                       'cli_management', 'cli_diagnose', 'cli_export', 'run_inputs', 'stage_inputs',
                       'vpn_policy_review', 'source_provenance',
                       'saved_measurements', 'private_match_batch', 'api_pools', 'selection_personal', 'trusted_modems_watch', 'trusted_modems_desktop',
                       'vpn_preview_schedule', 'vpn_policy_profile', 'vpn_policy_profile_store', 'private_storage_windows', 'desktop_updates_startup',
                       'desktop_updates_restart', 'device_bundle_linux', 'personal_dial', 'scrapoxy_port',
                       'group_metrics_stability', 'group_network_lab', 'network_lab', 'network_recovery', 'proposal_sample', 'source_sample',
                       'private_matches', 'phone_control_port', 'api_job_reads', 'api_job_digest', 'watch_jobs_digest', 'api_collections', 'api_stability',
                       'target_health_plan', 'target_health_pause', 'telegram_receive', 'telegram_files',
                       'api_page_rows', 'api_result_index', 'community_gallery', 'asset_catalog_mirrors',
                       'asset_tunnel',
                       'export_events_gitea', 'ipv6_pair_site', 'trusted_modems', 'trusted_modems_port', 'android_usb',
                       'android_usb_forward', 'personal_pair_recheck', 'personal_pair_resume', 'vpn_subscription_compat',
                       'export_selection',
                       'asset_catalog_prepare', 'asset_catalog_resume', 'asset_catalog_core',
                       'desktop_updates_bundle', 'device_bundle_running', 'ssh_port_batch',
                       'node_port_resume', 'scrapoxy_saved', 'scrapoxy_profiles', 'personal_vpn_macos',
                       'ipv6_pair_domain', 'vpn_subscription_dns', 'vpn_subscription_region',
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
                       'vpn_nodes', 'node_port', 'node_port_panel', 'ssh_port_saved', 'vpn_admission',
                       'vpn_windows_service', 'ipv6_pair_echo', 'mcp_browser_use', 'mcp_browser_use_client',
                       'vpn_linux_resume', 'mcp_playwright_stdio', 'scrapoxy_group', 'target_health_dns',
                       'corporate_pac_kerberos', 'corporate_pac_sspi', 'portable_transfer', 'vpn_macos_control', 'vpn_macos_status_panel', 'vpn_reach_receipts',
                       'telegram_profile', 'whatsapp_proxy', 'wireguard_port', 'wireguard_port_runtime',
                       'system_proxy_gnome', 'personal_udp', 'owner_fetch_pause', 'personal_schedule_recovery',
                       'personal_schedule_saved', 'local_failures',
                       'provider_allowlist_desktop', 'personal_udp_desktop', 'personal_via', 'corporate_pac_fetch',
                       'route_listener', 'dns_lab_sing_box',
                       'ssh_port', 'ssh_port_panel', 'desktop_updates_receipt', 'dns_gateway_desktop', 'personal_history_family',
                       'owner_fetch_cli', 'owner_manifest_windows', 'corporate_pac_desktop', 'target_health_batch',
                       'vpn_port_windows', 'export_events_live', 'vpn_two_hop', 'vpn_trust',
                       'host_vpn_windows', 'host_vpn_windows_api', 'private_find_advance',
                       'corporate_pac_gateway', 'asset_catalog_geoip', 'corporate_pac_port',
                       'personal_check_ipv6', 'observation_geo', 'vpn_tun_dns',
                       'provider_webshare_dedicated', 'provider_replacement', 'provider_replacement_webshare', 'provider_replacement_schedule',
                       'provider_sync_pages', 'provider_iproyal_residential',
                       'provider_oxylabs', 'route_pac', 'owner_fetch_har',
                       'wireguard_port_guard', 'wireguard_port_panel', 'wireguard_schedule', 'desktop_linux_events', 'desktop_windows_events',
                       'desktop_updates_windows', 'desktop_updates_install', 'target_health_history', 'target_health_combined',
                       'target_health_transfer',
                       'update_preflight_mirrors',
                       'region_presets', 'region_mirrors', 'history_partition', 'grants_panel', 'export_events', 'check_explanation',
                       'completion', 'asset_catalog', 'delivery_signature', 'offline_delivery', 'pipx_update',
                       'pipx_mirror', 'domain_blocklist', 'filter_presets', 'gallery_repository',
                       'allowlist_from_usage', 'allowlist_from_usage_group', 'group_plan',
                       'quick_find', 'quick_find_plan', 'quick_find_region', 'personal_pair', 'private_find_plan', 'private_find_api', 'collection_find',
                       'device_bundle', 'device_bundle_check', 'phone_control', 'phone_control_page',
                       'mcp_status', 'network_trust_panel', 'trusted_networks', 'trusted_networks_windows',
                       'trusted_networks_linux', 'trusted_networks_macos', 'host_vpn', 'host_vpn_linux',
                       'host_vpn_macos', 'wireguard_profile', 'wireguard_nm', 'wireguard_register', 'wireguard_service'):
            if not resource(f'proxy_workbench/{module}.py'):
                raise ValueError(f'{module}.py is empty')
        # Older 3.3.3 wheels used local hooks and do not ship json_fields.py.
        for entry in wheel.infolist():
            name = entry.filename
            if (name.startswith('proxy_workbench/') and name.endswith('.py')
                    and _imports_json_fields(wheel.read(entry), name)):
                if not resource('proxy_workbench/json_fields.py').strip():
                    raise ValueError('json_fields.py is empty')
                break
        for filename in ('sources.json', 'source-catalog.json', 'openapi.json', 'vpn-cores.json'):
            value = json.loads(resource(f'proxy_workbench/{filename}'))
            if not value:
                raise ValueError(f'{filename} is empty')
        catalog = json.loads(resource('proxy_workbench/source-catalog.json'))
        if not catalog.get('sources'):
            raise ValueError('the wheel has no built-in source catalog')
        for profile in ('demo-public-api', 'demo-status-page', 'service-basic', 'service-search'):
            if not json.loads(resource(f'proxy_workbench/gallery/{profile}.json')):
                raise ValueError('missing profile gallery entry')
        regions = json.loads(resource('proxy_workbench/data/exit-regions.json'))
        if regions.get('regions', {}).get('DE', [])[:2] != ['de-DE', 'Europe/Berlin']:
            raise ValueError('the wheel has no valid exit-region reference')
        services = json.loads(resource('proxy_workbench/data/service_sets.json'))
        if not services.get('presets') or not services.get('service_sets'):
            raise ValueError('the wheel has no service presets or service sets')
        for name in ('demo.html', 'demo.js', 'demo.css', 'checksums-v3.2.0.txt', 'checksums-v3.1.0.txt',
                     'privacy.md', 'privacy.ru.md', 'assets/social-preview.png'):
            if not resource(f'proxy_workbench/demo/{name}'):
                raise ValueError(f'demo/{name} is empty')
        for filename in ('index.html', 'app.js', 'style.css', 'start-guide.js', 'quality-report.js', 'quality.js',
                         'api-keys.js',
                         'country-combobox.js',
                         'desktop-status.js',
                         'export-comparison.js',
                         'language-menu.js',
                         'local-maintenance.js',
                         'pools.js',
                         'result-rows.js',
                         'scan-monitor.js',
                         'scan-presets.js',
                         'service-catalog.js',
                         'source-catalog.js',
                         'compare.js', 'selection.js', 'quality-changes.js', 'check-plan.js', 'thresholds.js',
                         'share-report.js', 'alerts.js', 'bootstrap.js', 'source-compare.js', 'personal.js',
                         'providers.js', 'gateway-traffic.js', 'gateway-connections.js', 'local-failures.js', 'gateway-lan.js', 'client-examples.js', 'developer-export.js', 'region-options.js', 'issue-report.js',
                         'group-ports.js', 'profile-gallery.js', 'provider-comparison.js', 'encrypted-views.js', 'provider-trial.js', 'region-report.js', 'redirect-review.js', 'owner-archive.js', 'eco.js', 'vpn-preview.js', 'vpn-trust.js', 'device-invite.js', 'rtc-review.js', 'reachability.js', 'system-proxy.js', 'vpn-lab.js',
                         'allowlist-from-usage.js', 'attempt-report.js', 'network-trust.js',
                         'asset-review.js', 'provider-replacement.js', 'collection-find.js', 'desktop-batch.js', 'scrapoxy-import.js', 'archive-panel.js',
                         'workspace-panel.js', 'outage-retry.js', 'renewal-panel.js',
                         'device-bundle.js', 'phone-control.js', 'grants-panel.js', 'host-vpn.js', 'wireguard-panel.js', 'wireguard-port.js', 'node-port.js', 'ssh-port.js', 'dns-gateway.js', 'corporate-pac.js', 'purchase-claim.js',
                         'personal-ca-panel.js', 'observe-panel.js', 'device-replacement.js', 'tray-settings.js', 'blocklist-panel.js', 'error-help.js',
                         'connection-review.js', 'tailnet-panel.js',
                         'version-notice.js', 'desktop-updates.js', 'quick-start.js', 'glossary.js'):
            if not resource(f'proxy_workbench/ui/{filename}'):
                raise ValueError(f'ui/{filename} is empty')
        for language in ('de', 'es', 'fr', 'it', 'ja', 'pl', 'pt', 'tr', 'uk', 'zh'):
            name = f'proxy_workbench/ui/i18n/{language}.js'
            if not resource(name):
                raise ValueError(f'{name} is empty')

        # A stale build directory can still reintroduce files excluded by setuptools.
        for entry in wheel.infolist():
            name = entry.filename
            if entry.is_dir() or not name.startswith('proxy_workbench/'):
                continue
            if name.count('/') == 1 and name.endswith('.py'):
                continue
            if name not in resources:
                raise ValueError(f'unexpected wheel resource: {name}')
    return True


if __name__ == '__main__':
    for argument in sys.argv[1:]:
        verify(argument)
        print(f'wheel resources verified: {Path(argument).name}')
