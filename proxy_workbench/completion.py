"""Generate static shell completions. No Workbench processes run on Tab."""
from __future__ import annotations

import argparse
import json
import re
import sys

from .i18n import tr, utf8_output


_SHELLS = ('bash', 'zsh', 'fish', 'powershell')
_MAX_INPUT = 64 * 1024
# Script literals are deliberately limited, even for an explicitly supplied list.
_NAME = re.compile(r'[^\W_][\w-]{0,31}')
_PRIVATE = re.compile(r'(?i)secret|token|password|passwd|bearer|auth|api[-_]?key|^(?:pwk|pwg|grt|sk|wbk)[_-]')


def _names(stream):
    from .route_policy import unique_fields
    raw = stream.buffer.read(_MAX_INPUT + 1) if hasattr(stream, 'buffer') else stream.read(_MAX_INPUT + 1)
    if len(raw) > _MAX_INPUT:
        raise ValueError
    doc = json.loads(raw, object_pairs_hook=unique_fields)
    if not isinstance(doc, dict) or set(doc) - {'collections', 'pools', 'profiles', 'groups', 'tags'}:
        raise ValueError
    for entries in doc.values():
        if not isinstance(entries, list) or len(entries) > 256:
            raise ValueError
        for word in entries:
            if not isinstance(word, str) or not _NAME.fullmatch(word) or _PRIVATE.search(word):
                raise ValueError
    return doc


# These commands build their parser inside main(). Never execute a tool to
# discover its grammar. Tests compare this public subset to each real parser
# before it can read stdin, open a file or run an action. "=" marks a value.
_LIST_INPUT = '--format= --plain= --except-file= --except-name='
_TOOLS = {
    'verify-release': '--all= --commit= --json',
    'verify-release/save': '--commit= --proof= --json',
    'verify-release/check': '--commit= --proof= --proof-sha256= --file= --checksums= --platform= --subset --json',
    'wireguard-profile': '--conf= --stdin --register-nm --connect-nm= --disconnect-nm= --export-nm= --nm-user= --confirm=',
    'vpn': '--data= --archive= --repair= --download --mirror= --status --inventory --rollback',
    'vpn-leaks': '--before= --after= --policy= --webrtc-before= --webrtc-after= --timezone',
    'history-snapshots': '--point= --keep-latest= --pin= --retired= --budget-bytes=',
    'invite-guides': '--data= --install=',
    'vpn-compat': '--devices= --server-requirements= --client=',
    'vpn-grants': '--data=',
    'run-eta': '--data= --job=',
    'vpn-grants/status': '',
    'vpn-grants/hours': '--id= --timezone= --days= --window= --minutes= --clear --confirm=',
    'vpn-grants/attention': '--days=',
    'vpn-grants/activity': '',
    'vpn-grants/journal': '',
    'vpn-grants/revoke': '',
    'vpn-grants/revoke-all': '',
    'vpn-grants/revoke-batch': '--id= --expires-within-hours= --reason= --confirm=',
    'vpn-grants/shorten': '--id= --until= --reason= --confirm=',
    'home-metrics': '--data= --min= --max-age= --label= --format= --write=',
    'vpn-policy/admission': '--file= --app= --blocklist= --transport= --reference= --reference-sha256= --measurements= --history= --save-review= --check-review=',
    'vpn-policy/explain': '--file= --blocklist= --transport= --app= --profile=',
    'vpn-policy/linux-status': '--verify-firewall --home --wait-recovered=',
    'ipv6-pair/serve-echo': '--ipv4= --ipv6= --confirm-owned= --port= --seconds= --cert= --key=',
    'vpn-policy/windows-service': '--profile= --output= --arch= --confirm-owner --confirm=',
    'vpn-policy/windows-status': '--split-stdin --profile= --confirm-owner',
    'vpn-policy/macos-status': '',
    'vpn-policy/macos-status/installed/approve-install': '--profile= --team-id=',
    'vpn-policy/macos-status/installed/status': '--profile= --team-id=',
    'vpn-policy/macos-status/installed/start': '--profile= --team-id=',
    'vpn-policy/macos-status/installed/stop': '--profile= --team-id=',
    'vpn-policy/macos-status/installed/pf-arm': '--profile= --team-id= --accept-disconnect',
    'vpn-policy/macos-status/installed/pf-status': '--team-id=',
    'vpn-policy/macos-status/installed/pf-release': '--team-id= --accept-direct',
    'vpn-policy/macos-service': '--profile= --output= --data= --confirm-owner --confirm=',
    'vpn-policy/linux-guard': '--profile= --output= --core-uid= --systemd= --always-on --confirm-network-loss --resume-on-network-change --pause-on-portal --confirm-resume --confirm-home-resume --home-link= --home-address= --home-client= --confirm-home --confirm-owner --confirm=',
    'vpn-policy/validate': '--blocklist=',
    'vpn-policy/dry-run': '--file= --app= --exit-id= --answer= --blocklist=',
    'vpn-conflicts': '--local --format= --json --data-dir= --lang= --guidance',
    'vpn-port-windows': '--data=',
    'vpn-readiness': '--data= --leaks= --conflicts=',
    'group-plan/export': '--data= --group= --tag=',
    'group-plan/check': '--strict',
    'group-plan/plan': '--data=',
    'group-plan/apply': '--data= --confirm= --approve-policy= --approve-create=',
    'domain-blocklist/inspect': _LIST_INPUT,
    'domain-blocklist/compile': _LIST_INPUT + ' --output= --strict',
    'domain-blocklist/check': '--signed-filter= --list=',
    'domain-blocklist/preset': '--name= --download --except-file= --confirm-sha256= --output=',
    'domain-blocklist/dns-export': '--signed-filter= --list= --output= --confirm-sha256=',
    'domain-blocklist/policy': '--signed-filter= --list= --base= --output=',
    'explain-check': '--json --html= --lang= --attempt= --compare= --evidence',
    'evidence-self-check': '--json --lang=',
    'exit-audit': '--log= --terms= --since= --until= --output= --share=',
    'corporate-check': '--data= --pem= --confirm-sha256= --origin= --target= --proxy=',
    'settings-transfer': '--local= --select=',
    'corporate-ca': '--pem= --confirm-sha256= --bundle-dir=',
    'provider-audit': '--report= --terms= --output= --html= --invoice-csv=',
    'pool-report': '--data= --output=',
    'research-report': '--db= --before= --output= --sqlite --measurements --verify --reproduce --all-history',
    'source-assessment': '--data= --input= --compare-input= --source-format= --collection= --profile= --profile-revision= --output= --baseline= --diagnostics --history=',
    'pool-alerts': '--data= --min= --once --interval= --send --notify --dry-run',
    'gui': '--version --data= --port= --no-browser --api-port= --no-api --gateway-port= '
           '--gateway-host= --gateway-interface= --gateway-token= --no-gateway --lan',
}


def _grammar(names):
    from . import browser_check, corporate_chain, exit_sample, region_report, region_run, workspace_plan, workspace_transfer
    from . import asset_catalog, check_bundle, dashboard_widgets, offline_kit, source_bundle
    from . import apiv1, diagnostics, dns_lab, doctor, doctor_explain, domain_blocklist
    from . import audit_compare, dev_clients, group_metrics, launch_local, trusted_networks
    from . import local_explanation, device_usage, provider_cost
    from . import team_access, web_bot_auth
    from . import browser_groups, group_network_lab, corporate_pac, workload_proxy
    from . import export_events, target_health, vpn_platform_evidence
    from . import export_templates, integrity, integrity_batch, integrity_pair, network_lab, update_preflight
    from . import gallery_bundle, home_metrics, i18n, orphans, profile_gallery, proxytool, vpn_conflicts

    cli = proxytool.parser(defaults=False)
    verbs = next(action.choices for action in cli._actions if action.dest == 'command')
    operands = {}
    switches = set()
    table = {'root': [*verbs, 'sources'], 'cli': [*verbs, 'sources']}

    def flags(parser, path=''):
        result = []
        for action in parser._actions:
            if action.nargs != 0:
                operands.setdefault(path, set()).update(action.option_strings)
            else:
                switches.update(action.option_strings)
            if action.help == argparse.SUPPRESS:
                continue
            if isinstance(action, argparse._SubParsersAction):
                for sub, child in action.choices.items():
                    # A slash separates levels and cannot be part of a word.
                    if not re.fullmatch(r'[\w-]+', sub):
                        raise ValueError
                    flags(child, path + '/' + sub)
            for flag in action.option_strings:
                result.append(flag)
                if action.choices:
                    scope = path + '/' if path else ''
                    table['value/' + scope + flag] = [
                        str(v) if type(v) is int else v for v in action.choices if type(v) is int or v
                    ]
        table.setdefault('flags/' + path if path else 'flags', []).extend(result)

    flags(cli)
    flags(doctor.parser(), 'doctor')
    flags(_parser(), 'completion')
    flags(dns_lab._parser(), 'dns-lab')
    flags(orphans._parser(), 'orphans')
    flags(group_metrics._parser(), 'group-metrics')
    flags(dashboard_widgets._parser(), 'dashboard-widgets')
    flags(trusted_networks._parser(), 'trusted-networks')
    flags(web_bot_auth._parser(), 'web-bot-auth')
    flags(dev_clients._parser(), 'dev-clients')
    flags(launch_local._parser(), 'launch-local')
    flags(audit_compare._parser(), 'audit-compare')
    flags(target_health._parser(), 'service-evidence')
    flags(vpn_platform_evidence._parser(), 'vpn-platform-evidence')
    from . import har_report_compare, har_report_export, mcp_status, owner_fetch_cli, redirect_report
    flags(har_report_export._parser(), 'har-export')
    flags(har_report_compare._parser(), 'har-compare')
    flags(owner_fetch_cli._parser(), 'owner-har')
    flags(mcp_status._parser(), 'mcp-status')
    flags(redirect_report._parser(), 'redirect-report')
    flags(export_events._parser(), 'export-events')
    from . import export_events_github
    for verb in ('publish', 'github-workflow', 'gitea-workflow', 'publish-github', 'publish-gitea'):
        flags(export_events_github._parser(verb), 'export-events/' + verb)
    flags(integrity._parser(), 'integrity')
    flags(integrity_batch._parser(), 'integrity-batch')
    flags(integrity_pair._parser(), 'integrity-pair')
    from . import ipv6_pair, ipv6_pair_export
    from . import ipv6_pair_domain, ipv6_pair_site
    flags(ipv6_pair_site._parser(), 'ipv6-pair/site')
    flags(ipv6_pair_domain._parser(), 'ipv6-pair/domain')
    flags(ipv6_pair._parser(), 'ipv6-pair')
    flags(ipv6_pair_export._parser(), 'ipv6-pair/export')
    from . import provider_invoice
    flags(provider_invoice._parser(), 'provider-invoice')
    flags(asset_catalog._parser(), 'asset-catalog')
    table['value/asset-catalog/create/--asset'] = tuple(asset_catalog._LIMITS)
    flags(update_preflight._parser(), 'update-preflight')
    flags(export_templates._parser(), 'template-transfer')
    table['value/integrity-batch/--sample-encoding'] = tuple(integrity.SAMPLE_ENCODINGS)
    flags(network_lab._parser(), 'network-lab')
    flags(browser_groups._parser(), 'browser-groups')
    flags(group_network_lab._parser(), 'group-network-lab')
    from . import route_policy
    flags(route_policy._parser(), 'route-policy')
    flags(corporate_pac._parser(), 'pac-review')
    flags(workload_proxy._parser(), 'workload-proxy')
    table['value/integrity/report/--sample-encoding'] = tuple(integrity.SAMPLE_ENCODINGS)
    flags(profile_gallery._parser(), 'profile-gallery')
    flags(gallery_bundle._parser(), 'gallery-bundle')
    flags(check_bundle._parser(), 'check-bundle')
    flags(source_bundle._parser(), 'source-bundle')
    flags(offline_kit._parser(), 'offline-kit')
    from . import history_archive, router_profile, region_presets, delivery_signature
    flags(history_archive._parser(), 'history-archive')
    flags(router_profile._parser(), 'router-profile')
    from . import watch_jobs, stage_inputs, tailnet_exit, reference_pack, corporate_personal_ca
    flags(stage_inputs._parser(), 'stage-inputs')
    table['value/stage-inputs/--collection'] = names.get('collections', ())
    flags(watch_jobs._parser(), 'watch-jobs')
    flags(tailnet_exit._parser(), 'tailnet-exit')
    from . import vpn_observe
    flags(vpn_observe._parser(), 'vpn-observe')
    flags(reference_pack._parser(), 'reference-pack')
    flags(corporate_personal_ca._parser(), 'personal-ca')
    from . import app_routes_cli
    flags(app_routes_cli._parser(), 'app-routes')
    from . import host_vpn
    flags(host_vpn._parser(), 'host-vpn')
    flags(region_presets._parser(), 'region-presets')
    from . import allowlist_from_usage, device_bundle, family_kit
    flags(family_kit._parser(), 'family-kit')
    flags(device_bundle._parser(), 'device-bundle')
    flags(allowlist_from_usage._parser(), 'allowlist-from-usage')
    group_ids = [name for name in names.get('groups', ()) if allowlist_from_usage._GROUP.fullmatch(name)]
    for action in ('import', 'export', 'clear', 'dry-run', 'from-pac', 'restore'):
        table[f'value/route-policy/{action}/--group'] = group_ids
    for action in ('plan', 'apply', 'rollback-plan', 'rollback', 'run'):
        path = 'allowlist-from-usage/' + action
        flags(allowlist_from_usage._parser(action), path)
        table[f'value/{path}/--group'] = group_ids
    from . import quick_find, pipx_update
    flags(quick_find._parser(), 'quick-find')
    flags(quick_find._parser(resume=True), 'quick-find')
    flags(quick_find._parser(batch=True), 'quick-find')
    flags(pipx_update._parser(), 'pipx-update')
    from . import oci_cache, reference_store
    flags(oci_cache._parser(), 'oci-cache')
    flags(reference_store._parser(), 'reference-store')
    from . import omega_profile, telegram_profile, provider_allowlist, source_sample
    flags(omega_profile._parser(), 'omega-profile')
    from . import whatsapp_proxy
    flags(whatsapp_proxy._parser(), 'whatsapp-proxy')
    from . import wireguard_port, provider_replacement
    from . import ssh_host, ssh_port, ssh_port_batch, ssh_port_cost
    flags(ssh_port._parser(), 'ssh-port')
    flags(ssh_host.parser(), 'ssh-port/host')
    flags(ssh_port_cost._parser(), 'ssh-port/estimate')
    flags(ssh_port_batch._parser(), 'ssh-port/check-saved')
    from . import node_port
    flags(node_port._parser(), 'node-port')
    flags(wireguard_port._parser(), 'wireguard-port')
    table['value/wireguard-port/--group'] = group_ids
    flags(provider_replacement._parser(), 'provider-replacement')
    flags(telegram_profile._parser(), 'telegram-profile')
    flags(provider_allowlist._parser(), 'provider-allowlist')
    flags(source_sample._parser(), 'source-sample')
    from . import change_monitor, mobile_kit, proxybroker, proxy_pool
    from . import change_monitor_servers
    flags(change_monitor._parser(), 'change-monitor')
    flags(change_monitor_servers._parser(), 'change-monitor/server-images')
    flags(mobile_kit._parser(), 'mobile-kit')
    flags(proxybroker._parser(), 'proxybroker')
    flags(proxy_pool._parser(), 'proxy-pool')
    flags(delivery_signature._parser(), 'delivery-signature')
    flags(browser_check._parser(), 'browser-check')
    flags(region_report._parser(), 'region-report')
    flags(region_run._parser(), 'region-run')
    flags(exit_sample._parser(), 'exit-sample')
    from . import corporate_setup
    flags(corporate_setup._parser(), 'corporate-setup')
    flags(corporate_chain._parser(), 'corporate-chain')
    flags(corporate_chain._live_parser(), 'corporate-chain/live')
    flags(local_explanation._parser(), 'explain-local')
    flags(device_usage._parser(), 'device-usage')
    flags(provider_cost._parser(), 'provider-cost')
    flags(team_access._parser(), 'team-access')
    flags(workspace_plan._parser(), 'workspace-plan')
    flags(workspace_transfer._parser(), 'workspace-transfer')
    for path, spec in _TOOLS.items():
        options = spec.split()
        operands[path] = {word[:-1] for word in options if word.endswith('=')}
        switches.update(word for word in options if not word.endswith('='))
        table['flags/' + path] = ['-h', '--help', *(word.rstrip('=') for word in options)]
    for key in list(table):
        if key.startswith('flags/'):
            # Each completion is a single word, even for nested subparsers.
            path = key.removeprefix('flags/')
            while '/' in path:
                path, sub = path.rsplit('/', 1)
                table.setdefault('flags/' + path, ['-h', '--help'])
                table.setdefault('after/' + path, []).append(sub)
            table['root'].append(path)
    for path in ('group-plan/export', 'network-lab', 'group-network-lab/run'):
        table[f'value/{path}/--group'] = names.get('groups', ())
    table['value/group-plan/export/--tag'] = names.get('tags', ())
    table['value/home-metrics/--format'] = home_metrics.OUTPUT_FILES.keys()
    table['value/vpn-conflicts/--format'] = ['auto', 'json', *(k for k in vpn_conflicts.FORMATS if k != 'records')]
    table['value/vpn-conflicts/--lang'] = vpn_conflicts.LANGUAGES
    from . import release_provenance
    table['value/verify-release/check/--platform'] = release_provenance.PLATFORMS
    table['value/vpn-policy/windows-service/--arch'] = ['amd64', 'arm64']
    table['value/vpn-policy/linux-guard/--systemd'] = ['arm64', 'amd64']
    table['value/vpn-policy/admission/--transport'] = ['tcp', 'udp', 'quic']
    table['value/vpn-policy/explain/--transport'] = ['tcp', 'udp', 'quic']
    from . import filter_presets
    table['value/domain-blocklist/preset/--name'] = tuple(filter_presets.PRESETS)
    for sub in ('inspect', 'compile'):
        table[f'value/domain-blocklist/{sub}/--format'] = domain_blocklist.FORMATS
        table[f'value/domain-blocklist/{sub}/--plain'] = domain_blocklist.PLAIN
    table['value/explain-check/--lang'] = ('en', 'ru')
    table['value/evidence-self-check/--lang'] = ('en', 'ru')
    table['value/source-assessment/--source-format'] = table['value/--source-format']
    for path in ('source-assessment', 'source-sample', 'proxy-pool', 'quick-find',
                 'export-events/publish', 'export-events/github-workflow', 'export-events/gitea-workflow'):
        table[f'value/{path}/--collection'] = names.get('collections', ())
        table[f'value/{path}/--profile'] = names.get('profiles', ())
    table['value/quick-find/--profile-id'] = names.get('profiles', ())
    for path in ('team-access/preview', 'team-access/issue'):
        table[f'value/{path}/--collection'] = names.get('collections', ())
        table[f'value/{path}/--pool'] = names.get('pools', ())
    table['value/profile-gallery/export/--name'] = names.get('profiles', ())
    codes = set(diagnostics.CODES) | set(i18n.CODES) | set(doctor_explain._ALIASES) | set(apiv1.MESSAGES)
    codes.update(('PORT_UNAVAILABLE', 'DATABASE_VERSION', 'DATABASE_BUSY', 'DEPENDENCY_MISSING', 'DISK_LOW',
                  'E_DATA_WRITE', 'E_DATA_READ', 'DEADLINE_EXCEEDED', 'STARTUP_ACCESS_DENIED'))
    table['value/doctor/--explain'] = [
        code for code in codes if re.fullmatch('[A-Z0-9_]+', code) and doctor_explain.explain(code)]
    # Management actions are positional items rather than argparse subparsers.
    actions = {
        'source': proxytool.SOURCE_SUBCOMMANDS, 'sources': proxytool.SOURCE_SUBCOMMANDS,
        'pool': proxytool.POOL_SUBCOMMANDS, 'completion': _SHELLS,
        'profile': ('list', 'show'), 'geo': ('status',), 'preset': ('list', 'search'),
        'schedule': ('list', 'add', 'preview', 'remove', 'delete', 'enable', 'disable', 'next'),
        'backup': ('create', 'now', 'list', 'verify', 'preview', 'restore', 'rollback', 'retention', 'cleanup', 'rebind'),
        'diagnose': ('funnel', 'zero', 'health', 'control', 'bundle'),
        'import': ('preview', 'commit', 'list'),
        'settings-transfer': ('encrypt', 'decrypt', 'merge-views'),
        'api-key': ('bootstrap', 'init', 'list', 'create', 'rotate', 'revoke', 'disable', 'enable', 'delete'),
    }
    for verb, actions_for_verb in actions.items():
        table['after/' + verb] = actions_for_verb
    for flag in ('--collection', '--scope-collection'):
        table['value/' + flag] = names.get('collections', ())
    table['value/--profile-id'] = names.get('profiles', ())
    table['name/profile'] = table['arg/profile/show'] = names.get('profiles', ())
    table['name/pool'] = names.get('pools', ())
    for sub in set(proxytool.POOL_SUBCOMMANDS) - {'list', 'create', 'watch'}:
        table['arg/pool/' + sub] = names.get('pools', ())

    # Some flags take an operand only in certain parsers. For example,
    # --text consumes a value in the shared CLI but is a provider-cost switch.
    # An empty path denotes the shared CLI, including options before the verb.
    values = set().union(*operands.values()) - switches
    for path, options in operands.items():
        scoped = options & switches
        if scoped:
            table['operand/' + path] = scoped
    # Never interpolate help text, defaults, paths or arbitrary choice syntax.
    if any(not re.fullmatch(r'[\w/-]+', key) for key in table):
        raise ValueError
    for words in [values, *table.values()]:
        if any(not isinstance(word, str) or not re.fullmatch(r'[\w-]+', word) for word in words):
            raise ValueError
    return sorted(values), {key: sorted(set(words)) for key, words in sorted(table.items())}


# In all four shells, verb tracks the full parser path. Sub and tail
# track positional arguments (e.g. pool status NAME) after that path.
# Both shells expose a token array. Never reparse COMP_LINE or BUFFER.
_POSIX = r"""_proxy_workbench_complete() {
    local cur word verb='' sub='' tail='' scope='' expect='' key='' head='' item
    local root=root
    local -a candidates matches
    @START@
    for word in "@WORDS@"; do
        root=cli
        if [[ -n $expect ]]; then
            [[ $word == '=' ]] || expect=''
            continue
        fi
        case "$scope/$word" in @OPERANDS@) expect=$word; continue ;; esac
        case "$word" in
            --) return 0 ;;
            @VALUES@) expect=$word ;;
            -*) ;;
            *) if [[ -z $verb ]]; then
                   verb=$word
                   case "$verb" in @TOOLS@) scope=$verb ;; esac
               elif [[ -z $sub ]]; then
                   case "$verb/$word" in
                       @NESTED@) verb="$verb/$word"; scope=$verb ;;
                       *) sub=$word ;;
                   esac
               else tail=1; fi ;;
        esac
    done
    if [[ -z $expect && $cur == --*=* ]]; then
        expect=${cur%%=*}
        head="$expect="
        @BREAKS@
        cur=${cur#*=}
    fi
    if [[ -n $expect && -n $scope ]]; then key="value/$scope/$expect"
    elif [[ $expect == --name ]]; then key="name/$verb"
    elif [[ -n $expect ]]; then key="value/$expect"
    elif [[ $cur == -* || -n $verb ]]; then
        if [[ -n $scope ]]; then key="flags/$scope"; else key=flags; fi
        if [[ $cur != -* && -z $tail ]]; then
            case "$verb/$sub" in
                @ACTIONS@) key="after/$verb" ;;
                @ARGS@) key="arg/$verb/$sub" ;;
            esac
        fi
    else key=$root; fi
    case "$key" in
@TABLE@
        *) return 0 ;;
    esac
    matches=()
    for item in "${candidates[@]}"; do
        if [[ $item == "$cur"* ]]; then matches+=("$head$item"); fi
    done
    @FINISH@
}
@REGISTER@
"""


_FISH = r"""function __proxy_workbench_complete
    set -l tokens (commandline -opc)
    set -e tokens[1]
    set -l cur (commandline -ct)
    set -q cur[1]; or set cur ''
    set -l verb ''
    set -l sub ''
    set -l tail ''
    set -l scope ''
    set -l expect ''
    set -l head ''
    set -l key root
    for word in $tokens
        set key cli
        if test -n "$expect"
            set expect ''
            continue
        end
        switch "$scope/$word"
            case @OPERANDS@
                set expect "$word"
                continue
        end
        switch "$word"
            case '--'
                return
            case @VALUES@
                set expect "$word"
            case '-*'
                continue
            case '*'
                if test -z "$verb"
                    set verb "$word"
                    if contains -- "$verb" @TOOLS@
                        set scope "$verb"
                    end
                else if test -z "$sub"
                    if contains -- "$verb/$word" @NESTED@
                        set verb "$verb/$word"
                        set scope "$verb"
                    else
                        set sub "$word"
                    end
                else
                    set tail 1
                end
        end
    end
    if test -z "$expect"; and string match -q -- '--*=*' "$cur"
        set -l parts (string split -m 1 '=' -- "$cur")
        set expect "$parts[1]"
        set head "$expect="
    end
    if test -n "$expect"; and test -n "$scope"
        set key "value/$scope/$expect"
    else if test "$expect" = --name
        set key "name/$verb"
    else if test -n "$expect"
        set key "value/$expect"
    else if test -n "$verb"; or string match -q -- '-*' "$cur"
        set key flags
        if test -n "$scope"
            set key "flags/$scope"
        end
        if test -z "$tail"; and not string match -q -- '-*' "$cur"
            switch "$verb/$sub"
                case @ACTIONS@
                    set key "after/$verb"
                case @ARGS@
                    set key "arg/$verb/$sub"
            end
        end
    end
    set -l candidates
    switch "$key"
@TABLE@
    end
    for item in $candidates
        printf '%s\n' "$head$item"
    end
end
complete -c proxy-workbench -f -a '(__proxy_workbench_complete)'
"""


_POWERSHELL = r"""Register-ArgumentCompleter -Native -CommandName proxy-workbench,proxy-workbench.exe,proxy-workbench-cli.exe -ScriptBlock {
    param($wordToComplete, $commandAst, $cursorPosition)
    $wordToComplete = [string]$wordToComplete
    $values = @(@VALUES@)
    $table = @{
@TABLE@
    }
    $verb = $sub = $tail = $scope = $expect = $head = ''
    $key = 'root'
    foreach ($node in ($commandAst.CommandElements | Select-Object -Skip 1)) {
        if ($node.Extent.EndOffset -gt ($cursorPosition - $wordToComplete.Length)) { break }
        $key = 'cli'
        $word = $node.Extent.Text
        if ($expect) { $expect = ''; continue }
        if ($word -eq '--') { return }
        if ($values -ccontains $word -or $table["operand/$scope"] -ccontains $word) { $expect = $word; continue }
        if ($word.StartsWith('-')) { continue }
        if (!$verb) { $verb = $word }
        elseif (!$sub -and $table.ContainsKey("flags/$verb/$word")) { $verb = "$verb/$word" }
        elseif (!$sub) { $sub = $word }
        else { $tail = '1' }
        if ($table.ContainsKey("flags/$verb")) { $scope = $verb }
    }
    if (!$expect -and $wordToComplete -cmatch '^(--[a-z0-9-]+)=(.*)$') {
        $expect = $Matches[1]
        $head = "$expect="
        $wordToComplete = $Matches[2]
    }
    if ($expect -and $scope) { $key = "value/$scope/$expect" }
    elseif ($expect -eq '--name') { $key = "name/$verb" }
    elseif ($expect) { $key = "value/$expect" }
    elseif ($verb -or $wordToComplete.StartsWith('-')) {
        $key = 'flags'
        if ($scope) { $key = "flags/$scope" }
        if (!$tail -and !$wordToComplete.StartsWith('-')) {
            if (!$sub -and $table.ContainsKey("after/$verb")) { $key = "after/$verb" }
            elseif ($table.ContainsKey("arg/$verb/$sub")) { $key = "arg/$verb/$sub" }
        }
    }
    foreach ($item in $table[$key]) {
        if ($item.StartsWith($wordToComplete, [StringComparison]::Ordinal)) {
            [System.Management.Automation.CompletionResult]::new(
                "$head$item", $item, [System.Management.Automation.CompletionResultType]::ParameterValue, $item)
        }
    }
}
"""


def _literals(words, sep=' '):
    # Quoted even after validation so Zsh global aliases cannot expand them.
    return sep.join(f"'{word}'" for word in words)


def render(shell, names=None):
    """Emit a self-contained script. All variable tokens come from the shell at completion time."""
    values, table = _grammar(names or {})
    actions = [key.removeprefix('after/') + '/' for key in table if key.startswith('after/')]
    args = [key.removeprefix('arg/') for key in table if key.startswith('arg/')]
    if shell == 'powershell':
        rows = [f"        '{key}' = @({_literals(words, ', ')})" for key, words in table.items()]
        return _POWERSHELL.replace('@VALUES@', _literals(values, ', ')).replace('@TABLE@', '\n'.join(rows))
    if shell == 'fish':
        script = _FISH
        rows = [f"        case '{key}'\n            set candidates {_literals(words)}" for key, words in table.items()]
        sep = ' '
    elif shell in ('bash', 'zsh'):
        if shell == 'bash':
            start = 'COMPREPLY=()\n    cur=${COMP_WORDS[COMP_CWORD]}'
            words = '${COMP_WORDS[@]:1:COMP_CWORD-1}'
            # Bash 3 can keep the option in COMP_WORDS while Readline
            # replaces only the part after the word break.
            breaks = 'if [[ $COMP_WORDBREAKS == *=* ]]; then head=""; fi'
            finish = 'COMPREPLY=("${matches[@]}")'
            register = 'complete -F _proxy_workbench_complete proxy-workbench'
        else:
            start = 'emulate -L zsh\n    cur=${words[CURRENT]}'
            words = '${words[@]:1:$((CURRENT-2))}'
            breaks = ''
            finish = 'if (( ${#matches[@]} )); then compadd -- "${matches[@]}"; fi'
            register = 'compdef _proxy_workbench_complete proxy-workbench'
        script = _POSIX.replace('@START@', start).replace('@WORDS@', words).replace(
            '@FINISH@', finish).replace('@REGISTER@', register).replace('@BREAKS@', breaks)
        rows = [f"        '{key}') candidates=({_literals(words)}) ;;" for key, words in table.items()]
        sep = '|'
    else:
        raise ValueError
    paths = [key.removeprefix('flags/') for key in table if key.startswith('flags/')]
    operands = [key.removeprefix('operand/') + '/' + word
                for key, words in table.items() if key.startswith('operand/') for word in words]
    replacements = {'TOOLS': [path for path in paths if '/' not in path],
                    'NESTED': [path for path in paths if '/' in path],
                    'VALUES': values, 'OPERANDS': operands, 'ACTIONS': actions, 'ARGS': args}
    for key, items in replacements.items():
        script = script.replace('@' + key + '@', _literals(items, sep))
    return script.replace('@TABLE@', '\n'.join(rows))


def _parser():
    parser = argparse.ArgumentParser(prog='proxy-workbench completion', allow_abbrev=False, exit_on_error=False)
    parser.add_argument('shell', nargs='?', choices=_SHELLS)
    parser.add_argument('--names-stdin', action='store_true',
                        help=tr('прочитать JSON со списком публичных имён из stdin',
                                'read a JSON list of approved public names from stdin'))
    return parser


def main(argv=None):
    utf8_output()
    try:
        args, extra = _parser().parse_known_args(argv)
        if extra or not args.shell:
            raise ValueError
        names = _names(sys.stdin) if args.names_stdin else {}
        print(render(args.shell, names), end='')
    except (argparse.ArgumentError, OSError, ValueError, RecursionError):
        print(tr('Проверьте оболочку и список имён. См. completion --help.',
                 'Check the shell and public names list. See completion --help.'), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
