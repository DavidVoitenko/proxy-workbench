"""`proxy-workbench` / `python -m proxy_workbench`: one product, three layers.

The rule is short and every packaged entry point uses it:

* **no arguments** - the desktop host.  The application a user launches by
  double-clicking is the process that owns the menu bar, the single instance,
  the opt-in login item and the sleep/wake hooks (``proxy_workbench.desktop.host``).
  Going straight to the interface instead would produce a page that dies with
  its tab, which is exactly what F22 forbids;
* **`gui`, or ``--no-desktop``** - the interface alone, with no menu bar and no
  instance lock.  The escape hatch for a second window, a remote session and for
  debugging the host;
* **anything else** - the command line (``proxy_workbench.proxies.checks.engine``), which is
  the interface the wheel has always exposed and the one a frozen build re-runs
  in a worker process.

F23 asks for a shipped product, and the shipped entry point is this one: before
this routing, a normal launch never reached the background layer at all.
"""
from __future__ import annotations

import sys

#: Arguments the desktop host owns: its own commands, its own flags, and the
#: flags of the interface it hands over to.  An empty command line is the host
#: too - that is the double-click.
DESKTOP_ARGS = frozenset({
    # host commands, answered without ever opening the interface
    '--print-paths', '--portable', '--status', '--quit', '--update-notice',
    '--autostart', '--autostart-status', '--migrate-preview', '--new-gateway-password',
    # host flags
    '--background', '--no-tray', '--platform-tray', '--tray-icon',
    # interface flags, forwarded to proxy_workbench.web.app
    '--data', '--port', '--api-port', '--no-api', '--no-browser',
    '--gateway-port', '--gateway-host', '--gateway-interface', '--gateway-token', '--no-gateway', '--lan',
})

#: Before a link that somebody clicked, see `desktop.link_handler`. It comes from a web page, so it chooses no command.
OPEN_LINK = '--open-link'

#: The word that asks for the interface and nothing else.
INTERFACE_ONLY = 'gui'

#: Asks for the interface instead of the desktop host, with the host still
#: available to whoever wants it.
NO_DESKTOP = '--no-desktop'

_CLI_COMMANDS = None
_CLI_VALUE_OPTIONS = frozenset()
_HOST_VALUE_OPTIONS = frozenset({'--api-port', '--gateway-port', '--gateway-host', '--gateway-interface', '--tray-icon'})


def cli_commands():
    """The command words the CLI accepts, read from the parser that defines them.

    Read from the parser rather than copied here on purpose: a verb added to
    ``proxytool`` must reach the CLI on its own, and a frozen build runs the
    same entry point - its worker is this program with ``scan`` in front of it.
    """
    global _CLI_COMMANDS, _CLI_VALUE_OPTIONS
    if _CLI_COMMANDS is None:
        from .proxies.checks.engine import parser
        actions = parser()._actions
        _CLI_VALUE_OPTIONS = frozenset(option for action in actions if action.nargs != 0
                                       for option in action.option_strings)
        for action in actions:
            if getattr(action, 'dest', '') == 'command' and action.choices:
                _CLI_COMMANDS = frozenset(action.choices) | {'sources'}
                break
        else:
            _CLI_COMMANDS = frozenset()
    return _CLI_COMMANDS


def _only_options(argv, values):
    """Whether nothing stands here except options and the values of these ones."""
    tokens = iter(argv)
    for token in tokens:
        if token in values:
            next(tokens, None)
        elif not token.startswith('-'):
            return False
    return True


def _has_cli_command(argv):
    """Find the verb without mistaking an option's value for a command."""
    # Double-clicks and flag-only launches cannot contain a CLI verb. Neither can a start at login or after an update,
    # which only names its folder. The parser of the command line loads half of the program, so it is not asked then.
    if _only_options(argv, _HOST_VALUE_OPTIONS | {'--data'}):
        return False
    commands = cli_commands()
    values = _CLI_VALUE_OPTIONS | _HOST_VALUE_OPTIONS
    index = 0
    while index < len(argv):
        token = argv[index]
        if token in values:
            index += 2
            continue
        if not token.startswith('-'):
            return token in commands
        index += 1
    return False


def resolve(argv):
    """Decide which layer this invocation is for: ``('desktop'|'interface'|'cli', argv)``.

    The decision is made on the whole command line, not on its first word: the
    CLI accepts options before the verb (``proxy-workbench --workers 8 run``),
    and routing on the first token would send that to the interface.
    """
    argv = list(argv)
    if OPEN_LINK in argv:
        return 'desktop', argv
    if argv and argv[0] == INTERFACE_ONLY:
        return 'interface', argv[1:]
    if _has_cli_command(argv):
        return 'cli', argv
    if not argv:
        return 'desktop', argv
    if NO_DESKTOP in argv:
        return 'interface', [token for token in argv if token != NO_DESKTOP]
    if argv[0].split('=', 1)[0] in DESKTOP_ARGS:
        return 'desktop', argv
    return 'cli', argv


def _launches_app(argv):
    """True for the double-click, ``gui``, ``--no-desktop`` and the host flags.

    Used only when routing itself failed, so it cannot ask the CLI parser.  A
    command line that may be a CLI verb (and so a frozen build's worker) is left
    alone: its failure keeps the old behaviour.
    """
    if not argv:
        return True
    return (argv[0] == INTERFACE_ONLY or NO_DESKTOP in argv or OPEN_LINK in argv
            or argv[0].split('=', 1)[0] in DESKTOP_ARGS)


def _start(module, argv):
    """Run the desktop host or the interface; explain expected launch failures.

    ``SystemExit`` (help, version, GUI exit codes), ``KeyboardInterrupt`` and
    programming errors pass through untouched; see ``startup_help``.
    """
    try:
        if module == 'interface':
            from .web import app as gui
            return gui.main(argv)
        # Diagnose a missing dependency before the host claims the profile.
        from importlib.util import find_spec
        if find_spec('httpx') is None:
            raise ModuleNotFoundError("No module named 'httpx'", name='httpx')
        from .desktop import host as desktop
        return desktop.main(argv)
    except Exception as exc:
        from .base import startup_help
        code = startup_help.report(exc, argv)
        if code is None:
            raise
        return code


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # Internal bootloader callback, outside the user's command grammar.
    if argv and argv[0] == '--ssh-desktop':
        from .vpn.ssh.port_panel import worker
        return worker(argv[1:])
    if argv and argv[0] == '--wireguard-desktop':
        from .vpn.wireguard.port_panel import worker
        return worker(argv[1:])
    if argv and argv[0] == '--android-usb-guard':
        if not getattr(sys, 'frozen', False):
            return 2
        from .vpn.devices.android_usb_forward import worker
        return worker(argv[1:])
    if argv and argv[0] == '--wireguard-guard':
        if not getattr(sys, 'frozen', False):
            return 2
        from .vpn.wireguard import port_guard as wireguard_port_guard
        return wireguard_port_guard.main(argv[1:])
    if argv == ['--windows-update-watch']:
        if sys.platform != 'win32' or not getattr(sys, 'frozen', False):
            return 2
        from .desktop.updates.desktop_windows import watch_setup
        return watch_setup()
    if argv == ['--system-proxy-watch']:
        from .network.system_proxy_watch import main as watch_main
        return watch_main()
    if argv and argv[0] == '--return-proxy':
        from .desktop.return_proxy import main as return_main
        return return_main(argv)
    if argv == ['--system-dns-guard']:
        from .network.dns.system_apply import main as dns_main
        return dns_main(['_guard'])
    # Windows gives a pipe or a file an old code page, and a report with a Russian word would end the command there.
    from .base.i18n import utf8_output
    utf8_output()
    if argv[:1] == ['asset-catalog']:
        from .delivery.catalog import releases as asset_catalog
        return asset_catalog.main(argv[1:])
    if argv[:1] == ['appimage']:
        from .desktop.updates import portable_appimage
        return portable_appimage.main(argv[1:])
    if argv[:1] == ['update-preflight']:
        from .delivery import update_preflight
        return update_preflight.main(argv[1:])
    if argv[:1] == ['verify-release']:
        from .delivery import release_provenance
        return release_provenance.main(argv[1:])
    if argv[:1] == ['corporate-setup']:
        from .network.corporate import setup as corporate_setup
        return corporate_setup.main(argv[1:])
    if argv[:1] == ['vpn']:
        from .vpn import distribution as vpn_distribution
        return vpn_distribution.main(argv[1:])
    if argv[:1] == ['ssh-port']:
        from .vpn.ssh import port as ssh_port
        return ssh_port.main(argv[1:])
    if argv[:1] == ['node-port']:
        from .vpn.clients import node_port
        return node_port.main(argv[1:])
    if argv[:1] == ['unblock']:
        from .unblock.terminal import cli
        return cli.main(argv[1:])
    if argv[:1] == ['antidetect']:
        from .cli import antidetect as antidetect_cli
        return antidetect_cli.main(argv[1:])
    if argv[:1] == ['ipv6-prefix']:
        from .cli import ipv6_prefix as ipv6_prefix_cli
        return ipv6_prefix_cli.main(argv[1:])
    if argv[:1] == ['appsec-tools']:
        from .integrations.dev import appsec_tools
        return appsec_tools.main(argv[1:])
    if argv[:1] == ['wireguard-port']:
        from .vpn.wireguard import port as wireguard_port
        return wireguard_port.main(argv[1:])
    if argv[:1] == ['provider-replacement']:
        from .proxies.providers import replacement as provider_replacement
        return provider_replacement.main(argv[1:])
    if argv[:1] == ['wireguard-profile']:
        from .vpn.wireguard import profile as wireguard_profile
        return wireguard_profile.main(argv[1:])
    if argv[:1] == ['service-evidence']:
        from .proxies.health import summary as target_health
        return target_health.main(argv[1:])
    if argv[:1] == ['integrity']:
        from .sites import integrity
        return integrity.main(argv[1:])
    if argv[:1] == ['integrity-pair']:
        from .sites import integrity_pair
        return integrity_pair.main(argv[1:])
    if argv[:1] == ['ipv6-pair']:
        from .sites import ipv6_pair
        return ipv6_pair.main(argv[1:])
    if argv[:1] == ['integrity-batch']:
        from .sites import integrity_batch
        return integrity_batch.main(argv[1:])
    if argv[:1] == ['template-transfer']:
        from .proxies.own import export_templates
        return export_templates.main(argv[1:])
    if argv[:1] == ['browser-groups']:
        from .gateway import browser_groups
        return browser_groups.main(argv[1:])
    if argv[:1] == ['group-network-lab']:
        from .gateway import group_network_lab
        return group_network_lab.main(argv[1:])
    if argv[:1] == ['route-policy']:
        from .base import route_policy
        return route_policy.main(argv[1:])
    if argv[:1] == ['pac-review']:
        from .network.corporate import pac as corporate_pac
        return corporate_pac.main(argv[1:])
    if argv[:1] == ['workload-proxy']:
        from .integrations import workload_proxy
        return workload_proxy.main(argv[1:])
    if argv[:1] == ['network-lab']:
        from .network import lab as network_lab
        return network_lab.main(argv[1:])
    if argv[:1] == ['vpn-platform-evidence']:
        from .vpn import platform_evidence as vpn_platform_evidence
        return vpn_platform_evidence.main(argv[1:])
    if argv[:1] == ['dashboard-widgets']:
        from .gateway import dashboard_widgets
        return dashboard_widgets.main(argv[1:])
    if argv[:1] == ['group-metrics']:
        from .gateway import group_metrics
        return group_metrics.main(argv[1:])
    if argv[:1] == ['trusted-networks']:
        from .network.trusted import networks as trusted_networks
        return trusted_networks.main(argv[1:])
    if argv[:1] == ['launch-local']:
        from .gateway import launch_local
        return launch_local.main(argv[1:])
    if argv[:1] == ['web-bot-auth']:
        from .sites import web_bot_auth
        return web_bot_auth.main(argv[1:])
    if argv[:1] == ['tools']:
        from .cli import tools
        return tools.main(argv[1:])
    if argv[:1] == ['dev-clients']:
        from .integrations.dev import clients as dev_clients
        return dev_clients.main(argv[1:])
    if argv[:1] == ['completion']:
        from .cli import completion
        return completion.main(argv[1:])
    if argv[:1] == ['vpn-leaks']:
        from .vpn import leaks as vpn_leaks
        return vpn_leaks.main(argv[1:])
    if argv[:1] == ['invite-guides']:
        from .vpn.sharing import invite_guides as vpn_invite_guides
        return vpn_invite_guides.main(argv[1:])
    if argv[:1] == ['vpn-compat']:
        from .vpn.sharing import compat as vpn_subscription_compat
        return vpn_subscription_compat.main(argv[1:])
    if argv[:1] == ['vpn-grants']:
        from .vpn.sharing import grants as vpn_grants
        return vpn_grants.main(argv[1:])
    if argv[:1] == ['run-eta']:
        from .proxies.jobs import run_eta
        return run_eta.main(argv[1:])
    if argv[:1] == ['history-archive']:
        from .proxies.history import archive as history_archive
        return history_archive.main(argv[1:])
    if argv[:1] == ['router-profile']:
        from .network import router_profile
        return router_profile.main(argv[1:])
    if argv[:1] == ['change-monitor']:
        from .integrations.monitor import pages as change_monitor
        return change_monitor.main(argv[1:])
    if argv[:1] == ['mobile-kit']:
        from .vpn.devices import mobile_kit
        return mobile_kit.main(argv[1:])
    if argv[:1] == ['proxybroker']:
        from .integrations.proxybroker import queue as proxybroker
        return proxybroker.main(argv[1:])
    if argv[:1] == ['proxy-pool']:
        from .integrations import proxy_pool
        return proxy_pool.main(argv[1:])
    if argv[:1] == ['omega-profile']:
        from .gateway import omega_profile
        return omega_profile.main(argv[1:])
    if argv[:1] == ['chat-proxy']:
        from .gateway import chat_proxy
        return chat_proxy.main(argv[1:])
    if argv[:1] == ['whatsapp-proxy']:
        from .integrations import whatsapp_proxy
        return whatsapp_proxy.main(argv[1:])
    if argv[:1] == ['telegram-profile']:
        from .integrations.telegram import profile as telegram_profile
        return telegram_profile.main(argv[1:])
    if argv[:1] == ['provider-allowlist']:
        from .proxies.providers import allowlist as provider_allowlist
        return provider_allowlist.main(argv[1:])
    if argv[:1] == ['source-sample']:
        from .proxies.sources import sample as source_sample
        return source_sample.main(argv[1:])
    if argv[:1] == ['oci-cache']:
        from .integrations import oci_cache
        return oci_cache.main(argv[1:])
    if argv[:1] == ['reference-store']:
        from .sites import reference_store
        return reference_store.main(argv[1:])
    if argv[:1] == ['quick-find']:
        from .proxies.results import quick_find
        return quick_find.main(argv[1:])
    if argv[:1] == ['pipx-update']:
        from .delivery import pipx_update
        return pipx_update.main(argv[1:])
    if argv[:1] == ['family-kit']:
        from .vpn.devices import family_kit
        return family_kit.main(argv[1:])
    if argv[:1] == ['device-bundle']:
        from .vpn.devices import bundle as device_bundle
        return device_bundle.main(argv[1:])
    if argv[:1] == ['allowlist-from-usage']:
        from .gateway.allowlist import from_usage as allowlist_from_usage
        return allowlist_from_usage.main(argv[1:])
    if argv[:1] == ['stage-inputs']:
        from .proxies.jobs import stage_inputs
        return stage_inputs.main(argv[1:])
    if argv[:1] == ['signed-find']:
        from .proxies.own.search import signed_find
        return signed_find.main(argv[1:])
    if argv[:1] == ['watch-jobs']:
        from .proxies.jobs import watch as watch_jobs
        return watch_jobs.main(argv[1:])
    if argv[:1] == ['vpn-observe']:
        from .vpn import observe as vpn_observe
        return vpn_observe.main(argv[1:])
    if argv[:1] == ['tailnet-exit']:
        from .network import tailnet_exit
        return tailnet_exit.main(argv[1:])
    if argv[:1] == ['peers']:
        from .vpn import peers as vpn_peers
        return vpn_peers.main(argv[1:])
    if argv[:1] == ['reference-pack']:
        from .sites import reference_pack
        return reference_pack.main(argv[1:])
    if argv[:1] == ['personal-ca']:
        from .network.corporate import personal_ca as corporate_personal_ca
        return corporate_personal_ca.main(argv[1:])
    if argv[:1] == ['host-vpn']:
        from .vpn import host_vpn
        return host_vpn.main(argv[1:])
    if argv[:1] == ['region-presets']:
        from .sites.regions import presets as region_presets
        return region_presets.main(argv[1:])
    if argv[:1] == ['delivery-signature']:
        from .delivery import delivery_signature
        return delivery_signature.main(argv[1:])
    if argv[:1] == ['history-snapshots']:
        from .proxies.history import snapshots as history_snapshots
        return history_snapshots.main(argv[1:])
    if argv[:1] == ['orphans']:
        from .proxies.history import orphans
        return orphans.main(argv[1:])
    if argv[:1] == ['home-metrics']:
        from .gateway import home_metrics
        return home_metrics.main(argv[1:])
    if argv[:1] == ['offline-kit']:
        from .delivery import offline_kit
        return offline_kit.main(argv[1:])
    if argv[:1] == ['dns-lab']:
        from .network.dns import lab as dns_lab
        return dns_lab.main(argv[1:])
    if argv[:1] == ['app-routes']:
        from .vpn.clients import app_routes_cli
        return app_routes_cli.main(argv[1:])
    if argv[:1] == ['vpn-policy']:
        from .vpn.policy import policy as vpn_policy
        return vpn_policy.main(argv[1:])
    if argv[:1] == ['vpn-conflicts']:
        from .vpn import conflicts as vpn_conflicts
        return vpn_conflicts.main(argv[1:])
    if argv[:1] == ['vpn-port-windows']:
        from .vpn.windows import port as vpn_port_windows
        return vpn_port_windows.main(argv[1:])
    if argv[:1] == ['vpn-readiness']:
        from .vpn import readiness as vpn_readiness
        return vpn_readiness.main(argv[1:])
    if argv[:1] == ['workspace-plan']:
        from .workspace import plan as workspace_plan
        return workspace_plan.main(argv[1:])
    if argv[:1] == ['workspace-transfer']:
        from .workspace import transfer as workspace_transfer
        return workspace_transfer.main(argv[1:])
    if argv[:1] == ['group-plan']:
        from .gateway import group_plan
        return group_plan.main(argv[1:])
    if argv[:1] == ['domain-blocklist']:
        from .proxies.sources import domain_blocklist
        return domain_blocklist.main(argv[1:])
    if argv[:1] == ['check-bundle']:
        from .proxies.results import check_bundle
        return check_bundle.main(argv[1:])
    if argv[:1] == ['source-bundle']:
        from .proxies.sources import bundle as source_bundle
        return source_bundle.main(argv[1:])
    if argv[:1] == ['gallery-bundle']:
        from .integrations.gallery import bundle as gallery_bundle
        return gallery_bundle.main(argv[1:])
    if argv[:1] == ['profile-gallery']:
        from .integrations.gallery import profiles as profile_gallery
        return profile_gallery.main(argv[1:])
    if argv[:1] == ['page-from-countries']:
        from .cli import page_countries
        return page_countries.main(argv[1:])
    if argv[:1] == ['places']:
        from .integrations import places
        return places.main(argv[1:])
    if argv[:1] == ['polite-check']:
        from .proxies.sources import polite_hints
        return polite_hints.main(argv[1:])
    if argv[:1] == ['region-run']:
        from .sites.regions import run as region_run
        return region_run.main(argv[1:])
    if argv[:1] == ['region-report']:
        from .sites.regions import report as region_report
        return region_report.main(argv[1:])
    if argv[:1] == ['browser-check']:
        from .sites import browser_check
        return browser_check.main(argv[1:])
    if argv[:1] == ['evidence-self-check']:
        from .reports import check_evidence
        return check_evidence.main(argv[1:])
    if argv[:1] == ['explain-check']:
        from .reports import check_explanation
        return check_explanation.main(argv[1:])
    if argv[:1] == ['exit-sample']:
        from .proxies.providers import exit_sample
        return exit_sample.main(argv[1:])
    if argv[:1] == ['exit-audit']:
        from .proxies.providers import exit_audit
        return exit_audit.main(argv[1:])
    if argv[:1] == ['corporate-chain']:
        from .network.corporate import chain as corporate_chain
        return corporate_chain.main(argv[1:])
    if argv[:1] == ['corporate-check']:
        from .network.corporate import check as corporate_check
        return corporate_check.main(argv[1:])
    if argv[:1] == ['settings-transfer']:
        from .workspace import settings_transfer
        return settings_transfer.main(argv[1:])
    if argv[:1] == ['corporate-ca']:
        from .network.corporate import ca as corporate_ca
        return corporate_ca.main(argv[1:])
    if argv[:1] == ['audit-compare']:
        from .proxies.providers import audit_compare
        return audit_compare.main(argv[1:])
    if argv[:1] == ['explain-local']:
        from .reports import local_explanation
        return local_explanation.main(argv[1:])
    if argv[:1] == ['device-usage']:
        from .vpn.sharing import usage as device_usage
        return device_usage.main(argv[1:])
    if argv[:1] == ['provider-cost']:
        from .proxies.providers import cost as provider_cost
        return provider_cost.main(argv[1:])
    if argv[:1] == ['team-access']:
        from .web.api import team_access
        return team_access.main(argv[1:])
    if argv[:1] == ['provider-invoice']:
        from .proxies.providers import invoice as provider_invoice
        return provider_invoice.main(argv[1:])
    if argv[:1] == ['provider-audit']:
        from .proxies.providers import audit as provider_audit
        return provider_audit.main(argv[1:])
    if argv[:1] == ['pool-report']:
        from .reports import pool_report
        return pool_report.main(argv[1:])
    if argv[:1] == ['research-report']:
        from .reports import research_report
        return research_report.main(argv[1:])
    if argv[:1] == ['source-assessment']:
        from .proxies.sources import assessment as source_assessment
        return source_assessment.main(argv[1:])
    if argv[:1] == ['pool-alerts']:
        from .gateway.rotation import pool_alerts
        return pool_alerts.main(argv[1:])
    if argv[:1] == ['mcp-status']:
        from .integrations.mcp import status as mcp_status
        return mcp_status.main(argv[1:])
    if argv[:1] == ['har-export']:
        from .sites.regions import har_report_export
        return har_report_export.main(argv[1:])
    if argv[:1] == ['owner-har']:
        from .sites import owner_fetch_cli
        return owner_fetch_cli.main(argv[1:])
    if argv[:1] == ['har-compare']:
        from .sites.regions import har_report_compare
        return har_report_compare.main(argv[1:])
    if argv[:1] == ['redirect-report']:
        from .sites.regions import redirect_report
        return redirect_report.main(argv[1:])
    if argv[:1] == ['export-events']:
        from .proxies.export import events as export_events
        return export_events.main(argv[1:])
    if argv[:1] == ['doctor']:
        # Even CLI routing imports the network stack. Diagnose missing
        # dependencies before asking the normal parser to resolve a verb.
        from .reports import doctor
        return doctor.main(argv[1:])
    try:
        target, routed = resolve(argv)
    except ImportError as exc:
        # Routing imports the CLI parser and with it httpx: a missing package
        # fails here, before the launch is even known to be the application.
        from .base import startup_help
        code = startup_help.report(exc, argv) if _launches_app(argv) else None
        if code is None:
            raise
        return code
    if target in ('interface', 'desktop'):
        return _start(target, routed)
    from .proxies.checks import engine as proxytool
    return proxytool.main(routed)


if __name__ == '__main__':
    raise SystemExit(main())
