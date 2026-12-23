"""One-shot developer exports and explicitly confirmed personal user defaults."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
import weakref

from . import clients as dev_clients, user_check as dev_user_check, user_profile as dev_user_profile
from proxy_workbench.network import system_proxy, system_proxy_gateway


_lock = threading.Lock()


class DeveloperExportError(ValueError):
    """Fixed owner API codes. Never echo settings or backend messages."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _settings(tool, port):
    # Reuse the CLI policy and loopback endpoint. Build tools use their own
    # command options, so they need only the common part of the curl plan.
    plan = dev_clients.plan(tool if tool in dev_clients.TOOLS else 'curl', port)
    proxy = plan.proxy
    host = dev_clients.HOST
    exclusions = dev_clients.EXCLUSIONS
    if tool == 'git':
        name = 'pwb-git.conf'
        content = f'[http]\n\tproxy = {proxy}\n'
        command = f'git -c http.proxy={proxy}'
        usage = f'git -c "include.path=$PWD/{name}"'
    elif tool == 'curl':
        # The executable suffix avoids the curl alias in Windows PowerShell.
        program = 'curl.exe' if os.name == 'nt' else 'curl'
        name = 'pwb-curl.conf'
        content = f'proxy = "{proxy}"\nnoproxy = "{exclusions}"\n'
        command = f'{program} -q --proxy {proxy} --noproxy "{exclusions}"'
        usage = f'{program} -q --config ./{name}'
    elif tool == 'npm':
        name = 'pwb-npmrc'
        content = f'proxy={proxy}\nhttps-proxy={proxy}\nnoproxy={exclusions}\n'
        command = f'npm --proxy={proxy} --https-proxy={proxy} --noproxy="{exclusions}"'
        usage = f'npm --userconfig=./{name}'
    elif tool == 'pip':
        name = 'pwb-pip.conf'
        content = f'[global]\nproxy = {proxy}\ndisable-pip-version-check = true\n'
        if os.name == 'nt':
            command = f'python -m pip --proxy {proxy}'
            # The configuration variable exists only inside this Python child.
            usage = ('python -c "import os,runpy; '
                     f"os.environ['PIP_CONFIG_FILE']=os.path.abspath('{name}'); "
                     "runpy.run_module('pip',run_name='__main__')\"")
        else:
            program, = plan.commands['pip']
            command = f'{program} --proxy {proxy}'
            usage = f'env PIP_CONFIG_FILE="$PWD/{name}" {program}'
    elif tool == 'gradle':
        name = 'gradle.properties'
        content = ''.join(f'systemProp.{scheme}.proxyHost={host}\nsystemProp.{scheme}.proxyPort={port}\n'
                          for scheme in ('http', 'https'))
        command = 'gradle --no-daemon ' + ' '.join(
            f'"-D{scheme}.proxyHost={host}" "-D{scheme}.proxyPort={port}"' for scheme in ('http', 'https'))
        usage = 'gradle --no-daemon --gradle-user-home ./workbench-gradle'
    else:  # apt
        name = 'pwb-apt.conf'
        content = ''.join(f'Acquire::{scheme}::Proxy "{proxy}";\n' for scheme in ('http', 'https'))
        command = f'apt-get -o Acquire::http::Proxy={proxy} -o Acquire::https::Proxy={proxy}'
        usage = f'apt-get -c ./{name}'
    return dict(command=command, filename=name, content=content, usage=usage)


_BROWSER_TOOLS = ('playwright-mcp', 'browser-use')


def _playwright_settings(proxy, approved):
    origins = ';'.join('https://' + host for host in approved)
    return {'mcpServers': {'workbench-browser': {
        'command': 'playwright-mcp',
        'args': ['--isolated', '--proxy-server', proxy, '--allowed-origins', origins]}}}


def _browser_profile(tool, selection):
    """Project only a measured personal port's already approved, exact HTTPS host names."""
    from proxy_workbench.proxies.checks import engine as proxytool
    from proxy_workbench.vpn.clients import devices as vpn_devices
    from proxy_workbench.vpn import sensitive as vpn_sensitive
    from proxy_workbench.vpn.exits import VpnError

    guard = selection._guard
    usage = getattr(selection._owner, '_listener_usage', None)
    if (not selection.personal or guard is None or selection._service._admission_paused()
            or usage is None or not usage.controls_port(usage.device, guard)
            or selection._service.traffic_budget is None or selection._service.traffic_budget.exhausted):
        raise DeveloperExportError('device_denied')
    policy = guard.destination_policy
    if policy is None:
        raise DeveloperExportError('device_denied')
    try:
        rules = vpn_devices._destination_rules(policy.document())
    except (ValueError, VpnError):
        raise DeveloperExportError('device_denied') from None
    approved = sorted({name for name, decision in rules if decision == 'allow' and policy.allows(name, 443)})
    if (not 1 <= len(approved) <= 16 or sum(map(len, approved)) > 1024
            or any(proxytool._is_blocked_source_hostname(name) or vpn_sensitive.matches(name)
                   or name.endswith(('.internal', '.lan', '.home.arpa', '.local')) for name in approved)):
        raise DeveloperExportError('device_denied')
    proxy = f'http://127.0.0.1:{selection.port}'
    if tool == 'playwright-mcp':
        settings = _playwright_settings(proxy, approved)
        filename = 'workbench-playwright-mcp.json'
    else:
        settings = {'proxy': {'server': proxy}, 'allowed_domains': approved}
        filename = 'workbench-browser-use.json'
    content = json.dumps(settings, indent=2, ensure_ascii=True) + '\n'
    if len(content) > 2048:
        raise DeveloperExportError('invalid_request')
    return dict(filename=filename, content=content, command=json.dumps(settings, separators=(',', ':')),
                usage=filename, approved=approved)


def _require_browser_clear(marker):
    try:
        marker.lstat()
    except FileNotFoundError:
        return
    raise DeveloperExportError('device_denied')


def _browser_meter(app, payload):
    """Only a live, owner-assigned network route can inherit a reduced ceiling."""
    operation = payload['action']
    fields = {'action', 'access_id'}
    if operation != 'playwright-meter':
        fields.add('revision')
    if operation == 'browser-finish':
        fields.update(('ticket', 'status'))
    if set(payload) != fields:
        raise DeveloperExportError('invalid_request')
    selection = system_proxy_gateway.select(app, allow_public=False)
    runner, service = selection._runner, selection._service
    if runner.access_id != payload['access_id']:
        raise DeveloperExportError('device_denied')
    profile = _browser_profile('playwright-mcp', selection)
    usage = selection._owner._listener_usage
    if usage is None or not usage.controls_port(usage.device, selection._guard):
        raise DeveloperExportError('device_denied')
    network = service.network_limit
    routed = bool(network and network.routes)
    if routed and (network.listener is not runner or not network.auto or not network.allowed()):
        raise DeveloperExportError('device_denied')
    budget = service.traffic_budget
    meter = budget.snapshot() if runner._device_only else budget.session_snapshot()
    if (not meter or meter['exhausted'] or type(meter['limit_bytes']) is not int
            or not 0 < meter['remaining_bytes'] <= meter['limit_bytes'] <= usage.limit
            or meter['limit_bytes'] != usage.limit and not routed):
        raise DeveloperExportError('device_denied')
    selection.probe(selection.port)
    if network is not service.network_limit or service._admission_paused():
        raise DeveloperExportError('device_denied')
    revision = hashlib.sha256(usage.session.encode('ascii')).hexdigest()
    result = dict(content=profile['content'], port=selection.port, limit_bytes=meter['limit_bytes'],
                  remaining_bytes=meter['remaining_bytes'], revision=revision, routed=routed)
    # Reserve before navigation. A crash, refusal or lost meter must never
    # permit a second browser to retry the page through another exit.
    marker = app.data / 'mcp-browser.blocked'
    with _lock:
        original, assignment = getattr(app, '_browser_export', (None, None))
        if original != runner.phone_binding and not (routed and assignment == network.revocation):
            raise DeveloperExportError('device_denied')
        if operation == 'playwright-meter':
            _require_browser_clear(marker)
            # The operator may have downloaded the profile before assigning
            # networks. Bind it while the original listener is still present.
            if routed and original == runner.phone_binding:
                app._browser_export = (original, network.revocation)
            return result
        if not routed or revision != payload['revision']:
            raise DeveloperExportError('revision_changed')
        if operation == 'browser-begin':
            marker.mkdir(mode=0o700)
            ticket = secrets.token_hex(32)
            app._browser_pending = (ticket, revision, meter['remaining_bytes'], marker.lstat())
            result['ticket'] = ticket
        else:
            pending = getattr(app, '_browser_pending', None)
            status = payload['status']
            if (not pending or pending[:2] != (payload['ticket'], revision)
                    or type(status) is not int or not 200 <= status <= 599):
                raise DeveloperExportError('invalid_request')
            app._browser_pending = None
            if (200 <= status < 300 and meter['remaining_bytes'] < pending[2]
                    and os.path.samestat(marker.lstat(), pending[3])):
                marker.rmdir()
    return result


def _omega_merge(payload, port):
    """No paths or browser access. Keep only a digest of the exact proposal."""
    from proxy_workbench.gateway import omega_profile

    encoded, name = payload['backup'], payload['name']
    if (type(encoded) is not str or len(encoded) > 4 * ((omega_profile.MAX_BYTES + 2) // 3)
            or type(name) is not str):
        raise DeveloperExportError('invalid_request')
    try:
        raw = base64.b64decode(encoded, validate=True)
        if base64.b64encode(raw).decode('ascii') != encoded:
            raise ValueError
        data, suffix, preserved = omega_profile.merge_backup(raw, name, port)
    except ValueError as exc:
        code = str(exc)
        raise DeveloperExportError(code if code in ('invalid_profile_name', 'result_too_large')
                                   else 'invalid_or_unsupported_backup') from None
    digest = hashlib.sha256(data).hexdigest()
    binding = hashlib.sha256(raw + b'\0' + name.encode('utf-8') + b'\0' + digest.encode('ascii')).digest()
    return data, binding, dict(suffix=suffix, preserved=preserved, sha256=digest)


def _omega(app, payload):
    """Bind the preview to a live, personal gateway and one exact export."""
    from proxy_workbench.gateway import omega_profile

    merge = payload['action'].startswith('omega-merge-')
    preview = payload['action'].endswith('-plan')
    fields = {'action', 'backup', 'name'} if merge else {'action'}
    if not preview:
        fields.update(('revision', 'confirm'))
        if merge:
            fields.add('suffix')
    if set(payload) != fields:
        raise DeveloperExportError('invalid_request')
    if preview:
        selection = system_proxy_gateway.select(app, allow_public=False)
        binding, summary = None, {}
        if merge:
            _, binding, summary = _omega_merge(payload, selection.port)
            selection.probe(selection.port)
        revision = secrets.token_hex(32)
        with _lock:
            app._omega_plan = (revision, time.monotonic() + 60, weakref.ref(selection._runner),
                               selection.port, binding)
        return dict(port=selection.port, revision=revision, **summary)
    if (payload['confirm'] is not True or type(payload['revision']) is not str
            or not re.fullmatch('[a-f0-9]{64}', payload['revision'])):
        raise DeveloperExportError('invalid_request')
    with _lock:
        plan = getattr(app, '_omega_plan', None)
        if not plan or not secrets.compare_digest(plan[0], payload['revision']):
            raise DeveloperExportError('revision_changed')
        app._omega_plan = None
    _, expiry, runner, port, binding = plan
    if time.monotonic() >= expiry or merge != (binding is not None):
        raise DeveloperExportError('revision_changed')
    selection = system_proxy_gateway.select(app, allow_public=False)
    if selection._runner is not runner() or selection.port != port:
        raise DeveloperExportError('revision_changed')
    if merge:
        data, current, summary = _omega_merge(payload, port)
        if (not secrets.compare_digest(binding, current)
                or type(payload['suffix']) is not type(summary['suffix']) or payload['suffix'] != summary['suffix']):
            raise DeveloperExportError('revision_changed')
        filename = 'workbench-zeroomega-merged.bak'
    else:
        data = omega_profile.render(port, confirm_local=True)
        filename = 'workbench-zeroomega.bak'
    selection.probe(port)
    return dict(port=port, filename=filename, content=data.decode('utf-8'))


def _saved(app, payload):
    operation = payload['action']
    if operation in ('omega-plan', 'omega-download', 'omega-merge-plan', 'omega-merge-download'):
        return _omega(app, payload)
    if operation in ('playwright-meter', 'browser-begin', 'browser-finish'):
        return _browser_meter(app, payload)
    if operation == 'user-plan' and set(payload) == {'action', 'tools'}:
        tools = payload['tools']
        if (type(tools) is not list or not 1 <= len(tools) <= 5
                or not all(type(tool) is str and tool in ('git', 'npm', 'pip', 'gradle', 'apt') for tool in tools)
                or len(set(tools)) != len(tools)):
            raise DeveloperExportError('invalid_request')
        dev_clients._passwordless()
        selection = system_proxy_gateway.select(app, allow_public=False)
        if not selection.personal:
            raise DeveloperExportError('gateway_unavailable')
        result = dev_user_profile.manage('plan', tools=tools, port=selection.port, desktop=True)
        selection.probe(selection.port)
        with _lock:
            app._developer_preview = (time.monotonic() + 180, selection, tools, result['revision'])
        return result
    if operation == 'user-status' and set(payload) == {'action'}:
        return dev_user_profile.manage('status', desktop=True)
    if (operation not in ('user-apply', 'user-restore', 'user-check')
            or set(payload) != {'action', 'confirm', 'revision'} or payload['confirm'] is not True
            or type(payload['revision']) is not str or not re.fullmatch('[a-f0-9]{64}', payload['revision'])):
        raise DeveloperExportError('invalid_request')
    revision = payload['revision']
    options = dict(desktop=True, revision=revision, confirm=True)
    if operation == 'user-apply':
        dev_clients._passwordless()
        with _lock:
            pending = getattr(app, '_developer_preview', None)
            app._developer_preview = None
        if not pending or pending[0] < time.monotonic() or pending[3] != revision:
            raise DeveloperExportError('revision_changed')
        _, selection, tools, _ = pending
        selection.probe(selection.port)
        return dev_user_profile.manage('apply', tools=tools, port=selection.port, **options)
    if operation == 'user-restore':
        return dev_user_profile.manage('restore', **options)
    profile = dev_user_profile.manage('check', **options)
    return dev_user_check.run(profile)


def action(app, payload):
    """Keep the original two-field export read-only and separate from profile operations."""
    if type(payload) is dict and 'action' in payload:
        try:
            return _saved(app, payload)
        except DeveloperExportError:
            raise
        except (system_proxy.ProxyError, dev_clients.DevClientError):
            raise DeveloperExportError('gateway_unavailable') from None
        except dev_user_profile.Conflict:
            raise DeveloperExportError('revision_changed') from None
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            raise DeveloperExportError('profile_unavailable') from None
    if type(payload) is not dict or set(payload) != {'tool', 'gateway'}:
        raise DeveloperExportError('invalid_request')
    tool, gateway = payload['tool'], payload['gateway']
    if (type(tool) is not str or tool not in (*dev_clients.TOOLS, 'gradle', 'apt', *_BROWSER_TOOLS)
            or type(gateway) is not str or gateway not in ('personal', 'public')):
        raise DeveloperExportError('invalid_request')
    if tool in _BROWSER_TOOLS and gateway != 'personal':
        raise DeveloperExportError('device_denied')
    try:
        selection = system_proxy_gateway.select(app, allow_public=gateway == 'public')
        if selection.personal is not (gateway == 'personal'):
            raise DeveloperExportError('gateway_unavailable')
        port = selection.port
        result = (_browser_profile(tool, selection) if tool in _BROWSER_TOOLS else _settings(tool, port))
        # Recheck the same instance after preparing the export. A replacement
        # on the old port cannot silently become the selected destination.
        selection.probe(port)
        if tool in _BROWSER_TOOLS:
            network = selection._service.network_limit
            with _lock:
                _require_browser_clear(app.data / 'mcp-browser.blocked')
                app._browser_export = (selection._runner.phone_binding, network.revocation if network else None)
    except (system_proxy.ProxyError, dev_clients.DevClientError, OSError):
        raise DeveloperExportError('gateway_unavailable') from None
    return dict(tool=tool, gateway=gateway, port=port, **result)
