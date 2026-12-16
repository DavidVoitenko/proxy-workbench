"""Generate one project-local developer export from the selected desktop listener."""
from __future__ import annotations

import os

from . import dev_clients, system_proxy, system_proxy_gateway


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


def action(app, payload):
    """Return generated text only. No command execution, client probes or disk writes."""
    if type(payload) is not dict or set(payload) != {'tool', 'gateway'}:
        raise DeveloperExportError('invalid_request')
    tool, gateway = payload['tool'], payload['gateway']
    if (type(tool) is not str or tool not in (*dev_clients.TOOLS, 'gradle', 'apt')
            or type(gateway) is not str or gateway not in ('personal', 'public')):
        raise DeveloperExportError('invalid_request')
    try:
        selection = system_proxy_gateway.select(app, allow_public=gateway == 'public')
        if selection.personal is not (gateway == 'personal'):
            raise DeveloperExportError('gateway_unavailable')
        port = selection.port
        result = _settings(tool, port)
        # Recheck the same instance after preparing the export. A replacement
        # on the old port cannot silently become the selected destination.
        selection.probe(port)
    except (system_proxy.ProxyError, dev_clients.DevClientError, OSError):
        raise DeveloperExportError('gateway_unavailable') from None
    return dict(tool=tool, gateway=gateway, port=port, **result)
