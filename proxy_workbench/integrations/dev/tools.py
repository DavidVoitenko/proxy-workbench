"""Loopback endpoints and developer tool environments. Never start a VPN or gateway here."""
import os
from pathlib import Path
import shutil
import socket
import sys

from proxy_workbench.base.i18n import tr
from proxy_workbench.gateway import client_adapters, launch_local
from proxy_workbench.unblock.nodes.model import UnblockError
from . import clients, profile, tool_files

FILES = ('git', 'npm', 'pip', 'docker', 'cargo', 'gradle', 'vscode')
ENV = ('curl', 'wget', 'go', 'uv', 'pnpm', 'yarn', 'maven', 'powershell',
       'codex', 'claude', 'gemini', 'opencode', 'cursor')
ALIASES = {'vscode': ('code',), 'maven': ('mvn',), 'pip': ('pip', 'pip3'), 'powershell': ('pwsh', 'powershell')}
NAMES = (*FILES, *ENV, 'env')


def installed(name):
    if name == 'env' or any(shutil.which(exe) for exe in ALIASES.get(name, (name,))):
        return True
    if name == 'vscode':
        if sys.platform == 'darwin':
            return any((base / 'Visual Studio Code.app/Contents/MacOS/Electron').is_file()
                       for base in (Path('/Applications'), Path.home() / 'Applications'))
        if os.name == 'nt':
            return any((Path(os.environ[key]) / sub / 'Microsoft VS Code/Code.exe').is_file()
                       for key, sub in (('LOCALAPPDATA', 'Programs'), ('ProgramFiles', '')) if os.getenv(key))
    return False


def plain(name):
    """Whether a plain `tools on` takes it: on Linux the Docker entry would cut containers off."""
    return name != 'docker' or not sys.platform.startswith('linux')


def _session(data):
    from proxy_workbench.unblock.service.service import ask
    try:
        return ask(data / 'unblock', {'action': 'state'}, timeout=2).get('session') or {}
    except (UnblockError, OSError, ValueError):
        return {}


class Unavailable(ValueError):
    pass


def endpoint(data, source=None, port=None):
    """Use only the active Workbench session or a gateway with a valid /status."""
    if source != 'gateway':
        session = _session(data)
        if session.get('phase') == 'connected' and session.get('running'):
            actual = clients._port(session.get('port'))
            if port is None or actual == port:
                # The mixed port accepts HTTP and SOCKS. Negotiate no auth without sending a destination.
                try:
                    with socket.create_connection(('127.0.0.1', actual), timeout=2) as sock:
                        sock.sendall(b'\x05\x01\x00')
                        with sock.makefile('rb') as stream:
                            reply = stream.read(2)
                except OSError:
                    reply = b''
                if reply == b'\x05\x00':
                    return 'vpn', actual
                if reply in (b'\x05\xff', b'\x05\x02'):
                    raise Unavailable(_password())
                raise Unavailable(tr('Порт VPN не отвечает.', 'The VPN port is not responding.'))
        if source == 'vpn':
            raise Unavailable(tr('VPN на этом порту не работает. Проверьте unblock status.',
                                 'The VPN is not running on this port. Check unblock status.'))
    clients._passwordless()
    port = clients._port(port if port is not None else os.getenv('PROXY_WORKBENCH_GATEWAY_PORT',
                                                                 str(client_adapters.DEFAULT_PORT)))
    try:
        client_adapters.check_gateway(port=port)
    except client_adapters.GatewayError as exc:
        raise Unavailable(_password() if exc.code == 'authentication' else str(exc)) from None
    return 'gateway', port


def _password():
    return tr('Нужен пароль. Оставьте защиту и выберите отдельный локальный порт без пароля.',
              'A password is required. Keep protection on and choose a separate passwordless local port.')


def environment(names, port):
    selected = set(names)
    plan = clients.plan(['curl', *(key for key in ('git', 'npm', 'pip') if key in selected)], port)
    values = dict(plan.variables, ALL_PROXY=plan.proxy, all_proxy=plan.proxy)
    if 'yarn' in selected:
        values.update(YARN_HTTP_PROXY=plan.proxy, YARN_HTTPS_PROXY=plan.proxy)
    if 'cargo' in selected:
        values['CARGO_HTTP_PROXY'] = plan.proxy
    if 'maven' in selected or 'gradle' in selected:
        properties = profile._build_files(plan.proxy, port)['gradle.properties']
        flags = ' '.join('-D' + line.removeprefix('systemProp.') for line in properties.splitlines())
        for name in ('maven', 'gradle'):
            if name in selected:
                values[name.upper() + '_OPTS'] = flags
    if selected & {'codex', 'claude', 'gemini', 'opencode', 'pnpm', 'yarn', 'npm'}:
        values['NODE_USE_ENV_PROXY'] = '1'
    return values


def export(shell, values):
    fmt = {'sh': "export {}='{}'\n", 'fish': "set -gx {} '{}'\n", 'ps1': "$env:{} = '{}'\n"}[shell]
    return ''.join(fmt.format(key, value) for key, value in values.items())


def docker_notice(port):
    url = f'http://127.0.0.1:{port}'
    print(tr('В настройки клиента Docker пишется', 'Written into the Docker client settings:'),
          tool_files.docker_url(port), file=sys.stderr)
    print(tr('docker pull использует прокси службы Docker. Настройки клиента действуют для новых сборок '
             'и контейнеров. В контейнере 127.0.0.1 указывает на сам контейнер. Для службы на этом компьютере '
             'пример ниже. В Docker Desktop используйте настройки Proxies.',
             'docker pull uses the Docker daemon proxy. Client settings apply to new builds and containers. '
             'Inside a container 127.0.0.1 points to the container itself. Example for a daemon on this host '
             'below. In Docker Desktop use Proxies settings.'), file=sys.stderr)
    print(f'HTTP_PROXY={url}\nHTTPS_PROXY={url}\nNO_PROXY={clients.EXCLUSIONS}', file=sys.stderr, flush=True)
    print(tr('Полный пример для службы Docker, Compose и возврата назад: proxy-workbench tools docker',
             'Full Docker daemon, Compose and undo instructions: proxy-workbench tools docker'),
          file=sys.stderr, flush=True)


# Replaced for the child, in any spelling: an inherited one must not win over ours.
_PROXY_NAMES = {'http_proxy', 'https_proxy', 'all_proxy', 'no_proxy', 'npm_config_proxy',
                'npm_config_https_proxy', 'npm_config_noproxy'}


def child_environment(name, port):
    """The person's environment (keys and homes included) with our proxy variables."""
    env = {key: value for key, value in os.environ.items() if key.lower() not in _PROXY_NAMES
           and not (key.upper().startswith('PROXY_WORKBENCH_')
                    and key.upper().endswith(('_TOKEN', '_KEY', '_PASSWORD', '_SECRET')))}
    values = environment([name], port)
    own = os.environ.get('NO_PROXY') or os.environ.get('no_proxy')
    if own:
        both = ','.join(dict.fromkeys(f'{own},{clients.EXCLUSIONS}'.split(',')))
        values['NO_PROXY'] = values['no_proxy'] = both
    count = os.environ.get('GIT_CONFIG_COUNT', '')
    if 'GIT_CONFIG_COUNT' in values and count.isdigit() and int(count):
        # Git takes numbered pairs: add ours after the person's own.
        values[f'GIT_CONFIG_KEY_{count}'] = values.pop('GIT_CONFIG_KEY_0')
        values[f'GIT_CONFIG_VALUE_{count}'] = values.pop('GIT_CONFIG_VALUE_0')
        values['GIT_CONFIG_COUNT'] = str(int(count) + 1)
    # Windows names ignore case: one spelling of each.
    env.update({k: v for k, v in values.items() if os.name != 'nt' or k == k.upper() or k.upper() not in values})
    if name == 'ollama':
        # Ollama warns that HTTP_PROXY can break access to the local server.
        for key in ('HTTP_PROXY', 'http_proxy', 'ALL_PROXY', 'all_proxy'):
            env.pop(key, None)
    return env


def run(command, port):
    program = Path(command[0]).stem.lower()
    name = next((name for name, aliases in ALIASES.items() if program in aliases), program)
    if name == 'docker':
        docker_notice(port)
    if name == 'ollama' and command[1:2] != ['serve']:
        print(tr('Модели скачивает служба Ollama, а не эта команда. Остановите службу и запустите: '
                 'tools run -- ollama serve',
                 'Models are downloaded by the Ollama server, not by this command. Stop the server and start: '
                 'tools run -- ollama serve'), file=sys.stderr, flush=True)
    env = child_environment(name, port)
    if name == 'curl':
        command = [command[0], '-q', *command[1:]]
    return launch_local.launch(command, env, own=True)
