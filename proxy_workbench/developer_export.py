"""One-shot developer exports and explicitly confirmed personal user defaults."""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time

from . import dev_clients, dev_user_check, dev_user_profile, system_proxy, system_proxy_gateway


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
    from . import proxytool, vpn_devices, vpn_sensitive
    from .vpn_exits import VpnError

    guard = selection._guard
    usage = getattr(selection._owner, '_listener_usage', None)
    if (not selection.personal or guard is None or selection._service._phone_paused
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


def _saved(app, payload):
    operation = payload['action']
    if operation == 'playwright-meter' and set(payload) == {'action', 'access_id'}:
        # Owner-only preflight. Keep meter identity out of downloadable files.
        selection = system_proxy_gateway.select(app, allow_public=False)
        if selection._runner.access_id != payload['access_id']:
            raise DeveloperExportError('device_denied')
        profile = _browser_profile('playwright-mcp', selection)
        usage = selection._owner._listener_usage
        if usage is None or not usage.controls_port(usage.device, selection._guard):
            raise DeveloperExportError('device_denied')
        budget = selection._service.traffic_budget
        meter = budget.snapshot() if selection._runner._device_only else budget.session_snapshot()
        if (not meter or meter['limit_bytes'] != usage.limit or meter['exhausted']
                or selection._service._phone_paused):
            raise DeveloperExportError('device_denied')
        selection.probe(selection.port)
        return dict(content=profile['content'], port=selection.port, limit_bytes=usage.limit,
                    remaining_bytes=meter['remaining_bytes'],
                    revision=hashlib.sha256(usage.session.encode('ascii')).hexdigest())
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
    except (system_proxy.ProxyError, dev_clients.DevClientError, OSError):
        raise DeveloperExportError('gateway_unavailable') from None
    return dict(tool=tool, gateway=gateway, port=port, **result)
