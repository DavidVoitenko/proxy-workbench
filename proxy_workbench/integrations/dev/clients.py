"""One-shot settings for trusted developer tools and a passwordless loopback gateway.

Integration interface (no other module needs to change):

    plan(tools, port) -> Plan
        Variables that route curl, Git, pip and npm through
        ``http://127.0.0.1:PORT``.  Nothing is written: no gitconfig, .npmrc,
        pip.conf, curlrc, shell profile or system proxy setting.
    shell_snippets(tools, port, shell='posix'|'powershell') -> (apply, restore)
        Text for the user's current terminal.  ``apply`` refuses to run when
        any of its variables is already set, so ``restore`` (unset them all)
        brings back exactly the previous state.
    one_shot(tools, port) -> str
        A POSIX ``env VAR=... PROGRAM`` prefix for a single command.
    child_environment(tools, port, base=os.environ) -> dict
        launch_local.KEEP allowlist plus the plan, for subprocess.run(env=...).
    check(tools, port, url=None, *, runner=subprocess.run) -> list[dict]
        Fixed read-only actions with fixed programs (``curl``, ``git``,
        ``pip3``/``pip``, ``npm`` from PATH) in an empty temporary directory.
        Without ``url`` only the effective configuration is read.  With
        ``url`` (plain http/https, no user, query or special characters) curl
        sends one GET, ``git ls-remote`` lists refs and ``npm ping`` pings
        a registry; probes ignore stored credentials.  pip has no network probe.
    project_plan(tool, project, target, port) -> dict
        Preview a single project command. Only the user runs the resulting text.
    profile-create, profile-run, profile-rollback -- persistent project settings.
    project-create, project-check, project-rollback -- Gradle and apt profiles.
    setup plan/apply/status/check/restore -- one selected set of project tools.
    setup ... --scope user -- preview, save and undo selected user defaults.
    main(argv) -- CLI: ``plan``, ``restore``, ``project`` and ``check`` subcommands.

Rules: loopback only, passwordless gateway only (a nonempty
PROXY_WORKBENCH_GATEWAY_TOKEN stops everything, as in launch_local), no shell,
no arbitrary programs or arguments, no TLS changes, no installs, writes only
in a temporary directory or a confirmed profile, and no raw tool output.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

from proxy_workbench.gateway import client_adapters as clients
from . import profile as dev_profile
from proxy_workbench.base.i18n import tr, utf8_output
from proxy_workbench.gateway.launch_local import CREDENTIAL, KEEP


TOOLS = ('curl', 'git', 'pip', 'npm')
SHELLS = ('posix', 'powershell')
HOST = '127.0.0.1'
EXCLUSIONS = 'localhost,127.0.0.1,::1'
TIMEOUT = 20
# Deliberately narrow: scheme, host, optional port and a plain path. No user
# information, query, fragment, percent escapes or shell/cmd.exe metacharacters.
URL = re.compile(r'(https?)://([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)(?::([0-9]{1,5}))?(/[A-Za-z0-9._~/+=-]*)?')
REDACT = (
    (re.compile(r'(://)[^/@\s]+@'), r'\1***@'),
    (re.compile(r'(?i)((?:authorization|_auth(?:token)?|token|password|secret|bearer|basic)[\s:=]+)'
                r'(?:(?:bearer|basic|token)\s+)?\S+'), r'\1***'),
)
USAGE = ('python -m proxy_workbench.dev_clients plan --port N --tool TOOL [--tool TOOL] [--shell posix|powershell] [--json]\n'
         'proxy-workbench dev-clients setup {plan,apply,status,check,restore} --help\n'
         'python -m proxy_workbench.dev_clients restore --tool TOOL [--shell posix|powershell]\n'
         'python -m proxy_workbench.dev_clients check --port N --tool TOOL [--url http(s)://host/path] [--json]\n'
         'python -m proxy_workbench.dev_clients project --tool gradle|apt --project DIR --target NAME (--port N | --directory DIR) [--json]\n'
         'python -m proxy_workbench.dev_clients project-create --directory DIR --project DIR --port N --confirm\n'
         'python -m proxy_workbench.dev_clients project-check --directory DIR --project DIR\n'
         'python -m proxy_workbench.dev_clients project-rollback --directory DIR --project DIR --confirm\n'
         'python -m proxy_workbench.dev_clients profile-create --directory DIR --project DIR --port N --confirm\n'
         'python -m proxy_workbench.dev_clients profile-run --directory DIR --tool git|pip|npm [--url URL] --confirm\n'
         'python -m proxy_workbench.dev_clients profile-rollback --directory DIR --project DIR --confirm\n'
         'python -m proxy_workbench.dev_clients docker-create --directory DIR --base-compose FILE --service NAME --network NAME --port N --confirm\n'
         'python -m proxy_workbench.dev_clients docker-check --directory DIR --base-compose FILE\n'
         'python -m proxy_workbench.dev_clients docker-rollback --directory DIR --project DIR --confirm\n'
         f'TOOL: {", ".join(TOOLS)} or all')


class DevClientError(ValueError):
    """A refusal with a stable code. The message never echoes user input."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Plan:
    tools: tuple
    port: int
    proxy: str
    variables: dict    # name -> value, exactly what is set and later unset
    commands: dict     # tool -> fixed argv prefix to use with the plan
    notes: tuple


def _tools(tools):
    if isinstance(tools, str):
        tools = [tools]
    selected = []
    for tool in tools:
        for name in (TOOLS if tool == 'all' else (tool,)):
            if name not in TOOLS:
                raise DevClientError('invalid_tool', tr(
                    'Выберите curl, git, pip, npm или all.', 'Choose curl, git, pip, npm or all.'))
            if name not in selected:
                selected.append(name)
    if not selected:
        raise DevClientError('invalid_tool', tr('Выберите инструмент.', 'Choose a tool.'))
    return tuple(name for name in TOOLS if name in selected)


def _port(port):
    if isinstance(port, str) and re.fullmatch('[0-9]{1,5}', port):
        port = int(port)
    if type(port) is not int or not 1 <= port <= 65535:
        raise DevClientError('invalid_port', tr('Укажите порт шлюза от 1 до 65535.',
                                                'Choose a gateway port from 1 to 65535.'))
    return port


def _passwordless():
    # clients.check_gateway would send this password, and a password-protected
    # gateway would tempt users to put credentials into proxy URLs.
    if os.environ.get('PROXY_WORKBENCH_GATEWAY_TOKEN'):
        raise DevClientError('token', tr(
            'Настройка инструментов поддерживает только шлюз без пароля. '
            'Уберите PROXY_WORKBENCH_GATEWAY_TOKEN из окружения.',
            'Developer tool setup supports passwordless gateways only. '
            'Remove PROXY_WORKBENCH_GATEWAY_TOKEN from the environment.'))


def plan(tools, port):
    """Return the variables for the selected tools. Nothing is written or started."""
    tools, port = _tools(tools), _port(port)
    _passwordless()
    proxy = f'http://{HOST}:{port}'
    variables = {'HTTP_PROXY': proxy, 'HTTPS_PROXY': proxy, 'NO_PROXY': EXCLUSIONS,
                 # curl reads only lowercase http_proxy; other tools accept both.
                 'http_proxy': proxy, 'https_proxy': proxy, 'no_proxy': EXCLUSIONS}
    commands, notes = {}, []
    if 'curl' in tools:
        # -q must be first: it skips ~/.curlrc, which may set proxy, noproxy or -k.
        commands['curl'] = ('curl', '-q')
        notes.append(tr('curl: начинайте команду с curl -q, иначе ~/.curlrc может переопределить прокси.',
                        'curl: start with curl -q, otherwise ~/.curlrc can override the proxy.'))
    if 'git' in tools:
        # Command scope: beats system, global and repository http.proxy without
        # editing any of them. URL-specific http.<url>.proxy can still win.
        variables.update(GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='http.proxy', GIT_CONFIG_VALUE_0=proxy)
        commands['git'] = ('git',)
        notes.append(tr('git: http.<адрес>.proxy в ваших настройках сильнее; check покажет его область.',
                        'git: a URL-specific http.<url>.proxy in your config still wins; check reports its scope.'))
    if 'pip' in tools:
        variables['PIP_PROXY'] = proxy  # pip: environment beats pip.conf
        commands['pip'] = ('pip3' if shutil.which('pip3') else 'pip',)
        notes.append(tr('pip: PIP_PROXY может направить через шлюз даже адреса из NO_PROXY.',
                        'pip: PIP_PROXY can route even NO_PROXY addresses through the gateway.'))
    if 'npm' in tools:
        # npm: environment beats project, user and global .npmrc.
        variables.update(npm_config_proxy=proxy, npm_config_https_proxy=proxy, npm_config_noproxy=EXCLUSIONS)
        commands['npm'] = ('npm',)
    notes.append(tr('Используйте только https:// для реестров и репозиториев: по http шлюз видит токены.',
                    'Use https:// registries and remotes only: over http the gateway sees tokens.'))
    return Plan(tools, port, proxy, variables, commands, tuple(notes))


def shell_snippets(tools, port, shell='posix'):
    """Return (apply, restore) text. Values contain only digits, dots, colons and letters."""
    current = plan(tools, port)
    names = list(current.variables)
    if shell == 'posix':
        test = ''.join(f'${{{name}+x}}' for name in names)
        message = tr('Proxy Workbench: переменные прокси уже заданы. Выполните команду восстановления или откройте новый терминал.',
                     'Proxy Workbench: proxy variables are already set. Run the restore command or open a new terminal.')
        lines = [f'if [ -n "{test}" ]; then', f"  echo '{message}' >&2", 'else']
        lines += [f"  export {name}='{value}'" for name, value in current.variables.items()]
        lines.append('fi')
        return '\n'.join(lines), 'unset ' + ' '.join(names)
    if shell == 'powershell':
        listed = ','.join(f"'{name}'" for name in names)
        message = tr('Proxy Workbench: переменные прокси уже заданы. Выполните команду восстановления или откройте новый терминал.',
                     'Proxy Workbench: proxy variables are already set. Run the restore command or open a new terminal.')
        lines = [f'if (@({listed}) | Where-Object {{ Test-Path "Env:$_" }}) {{',
                 f"  Write-Error '{message}'", '} else {']
        lines += [f"  $env:{name} = '{value}'" for name, value in current.variables.items()]
        lines.append('}')
        restore = f'@({listed}) | ForEach-Object {{ Remove-Item "Env:$_" -ErrorAction SilentlyContinue }}'
        return '\n'.join(lines), restore
    raise DevClientError('invalid_shell', tr('Выберите posix или powershell.', 'Choose posix or powershell.'))


def restore_snippet(tools, shell='posix'):
    """The restore text without contacting anything. The port does not matter for unset."""
    return shell_snippets(tools, 1, shell)[1]


def one_shot(tools, port):
    """POSIX prefix for one command; the terminal itself is left unchanged."""
    current = plan(tools, port)
    assignments = ' '.join(f"{name}='{value}'" for name, value in current.variables.items())
    return f'env {assignments}'


def child_environment(tools, port, base=None):
    """Allowlisted environment plus the plan. Credentials and *_PROXY leftovers are dropped."""
    base = os.environ if base is None else base
    current = plan(tools, port)
    env = {name: base[name] for name in KEEP if name in base and name.upper() != 'NO_PROXY'}
    for name, value in current.variables.items():
        if os.name == 'nt' and name != name.upper() and name.upper() in current.variables:
            continue  # Windows names ignore case: one entry each.
        env[name] = value
    return env


def _url(url):
    match = URL.fullmatch(url) if isinstance(url, str) and len(url) <= 512 else None
    port = match.group(3) if match else None
    host = match.group(2).lower().rstrip('.') if match else ''
    # Some clients normalize mixed decimal/hex IPv4 spellings before NO_PROXY.
    numeric = all(re.fullmatch(r'0x[0-9a-f]+|[0-9]+', part) for part in host.split('.'))
    if (not match or (port is not None and not 1 <= int(port) <= 65535) or CREDENTIAL.search(url)
            or host == 'localhost' or host.endswith('.localhost') or numeric):
        raise DevClientError('invalid_url', tr(
            'Укажите http(s)://имя-хоста/путь без логина, параметров и спецсимволов. '
            'Локальные адреса и IP идут мимо шлюза и не подходят.',
            'Give http(s)://hostname/path without user, query or special characters. '
            'Local names and IP addresses bypass the gateway and are refused.'))
    return url


def _program(tool):
    for name in (('pip3', 'pip') if tool == 'pip' else (tool,)):
        path = shutil.which(name)
        if path and not path.startswith(('//', '\\\\')):
            # Windows npm is npm.cmd; its arguments here are fixed or match URL.
            if os.name == 'nt' and path.lower().endswith(('.bat', '.cmd')) and tool != 'npm':
                continue
            return path
    return None


def _redact(text):
    line = next((item.strip() for item in text.splitlines() if item.strip()), '')
    for pattern, replacement in REDACT:
        line = pattern.sub(replacement, line)
    return line[:200]


def _actions(tool, proxy, url, work):
    """Yield (name, argv tail, extra env, parser). Every argv element is fixed or a validated URL."""
    probe_git = {'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.path.join(work, 'empty-gitconfig'),
                 'GIT_TERMINAL_PROMPT': '0', 'GIT_ALLOW_PROTOCOL': 'http:https',
                 'GIT_CONFIG_COUNT': '3', 'GIT_CONFIG_KEY_1': 'credential.helper', 'GIT_CONFIG_VALUE_1': '',
                 'GIT_CONFIG_KEY_2': 'http.followRedirects', 'GIT_CONFIG_VALUE_2': 'false'}
    quiet_npm = {'npm_config_update_notifier': 'false', 'npm_config_fund': 'false',
                 'npm_config_audit': 'false', 'npm_config_cache': os.path.join(work, 'npm-cache')}
    if tool == 'curl':
        yield 'version', ['-q', '--version'], {}, lambda out: {'ok': out.startswith('curl ')}
        if url:
            def fetched(out):
                parts = out.split()
                code = int(parts[0]) if parts and re.fullmatch('[0-9]{3}', parts[0]) else 0
                used = parts[1] if len(parts) > 1 and parts[1] in ('0', '1') else None
                return {'ok': 200 <= code < 400 and used != '0', 'http_status': code,
                        'proxy_used': None if used is None else used == '1'}
            yield 'probe', ['-q', '-sS', '--proto', '=http,https', '--max-redirs', '0', '--max-time', '10',
                            '-o', os.devnull, '-w', '%{http_code} %{proxy_used}', url], {}, fetched
    elif tool == 'git':
        def effective(out):
            scope, _, value = out.strip().partition('\t')
            # Report the scope, never the value: user values may hold credentials.
            return {'ok': value == proxy, 'scope': scope if scope.isalpha() else None}
        yield 'config', ['config', '--show-scope', '--get-urlmatch', 'http.proxy',
                         url or 'https://workbench.invalid/'], {}, effective
        if url:
            yield 'probe', ['ls-remote', '--', url], probe_git, \
                lambda out: {'ok': True, 'refs': sum(1 for line in out.splitlines() if '\trefs/' in line)}
    elif tool == 'pip':
        def listed(out):
            seen = any(line.strip() == f":env:.proxy='{proxy}'" for line in out.splitlines())
            return {'ok': seen}
        yield 'config', ['config', 'list'], {'PIP_DISABLE_PIP_VERSION_CHECK': '1', 'PIP_NO_INPUT': '1'}, listed
    elif tool == 'npm':
        def keys(out):
            values = dict(line.partition('=')[::2] for line in out.splitlines() if '=' in line)
            return {'ok': values.get('proxy') == proxy and values.get('https-proxy') == proxy
                    and values.get('noproxy') == EXCLUSIONS}
        yield 'config', ['config', 'get', 'proxy', 'https-proxy', 'noproxy'], \
            {**quiet_npm, 'npm_config_offline': 'true'}, keys
        if url:
            # Empty user and global .npmrc: stored registry tokens are never sent.
            isolated = {**quiet_npm, 'npm_config_userconfig': os.path.join(work, 'user-npmrc'),
                        'npm_config_globalconfig': os.path.join(work, 'global-npmrc'),
                        'npm_config_fetch_retries': '0'}
            yield 'probe', ['ping', '--registry', url], isolated, lambda out: {'ok': True}


def check(tools, port, url=None, *, runner=subprocess.run, timeout=TIMEOUT, verify_gateway=True):
    """Run fixed read-only actions and return one dict per action. Raises DevClientError."""
    current = plan(tools, port)
    if url is not None:
        url = _url(url)
    if verify_gateway:
        try:
            clients.check_gateway(port=current.port)
        except clients.GatewayError as exc:
            raise DevClientError(exc.code, str(exc)) from None
    results = []
    with tempfile.TemporaryDirectory(prefix='workbench-dev-clients-') as work:
        for name in ('empty-gitconfig', 'user-npmrc', 'global-npmrc'):
            open(os.path.join(work, name), 'w', encoding='utf-8').close()
        base = child_environment(current.tools, current.port)
        # Never discover a repository above the empty working directory.
        base['GIT_CEILING_DIRECTORIES'] = os.path.dirname(work)
        for tool in current.tools:
            program = _program(tool)
            if not program:
                results.append({'tool': tool, 'action': 'locate', 'ok': False, 'detail': tr(
                    'Программа не найдена в PATH.', 'Program not found on PATH.')})
                continue
            for action, args, extra, parse in _actions(tool, current.proxy, url, work):
                record = {'tool': tool, 'action': action}
                # A global config override alone does not isolate ~/.netrc.
                env = {**base, **extra}
                if action == 'probe':
                    env.update(HOME=work, USERPROFILE=work, APPDATA=work, LOCALAPPDATA=work)
                try:
                    done = runner([program, *args], env=env, cwd=work, shell=False,
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  encoding='utf-8', errors='replace', timeout=timeout)
                except subprocess.TimeoutExpired:
                    results.append({**record, 'ok': False, 'detail': tr('Превышено время.', 'Timed out.')})
                    continue
                except (OSError, ValueError):
                    results.append({**record, 'ok': False, 'detail': tr('Не удалось запустить.', 'Cannot start.')})
                    continue
                facts = parse(done.stdout or '') if done.returncode == 0 or action == 'probe' else {'ok': False}
                record.update(facts, exit_code=done.returncode)
                record['ok'] = bool(facts.get('ok')) and done.returncode == 0
                if not record['ok'] and done.stderr:
                    record['detail'] = _redact(done.stderr)
                results.append(record)
    return results


def project_plan(tool, project, target, port):
    """Render a POSIX subshell command. No client lookup, execution or file changes."""
    _passwordless()
    port = _port(port)
    if tool not in ('gradle', 'apt'):
        raise DevClientError('invalid_tool', tr('Выберите gradle или apt.', 'Choose gradle or apt.'))
    pattern = r'[a-z0-9][a-z0-9+.-]{1,127}' if tool == 'apt' else r'[A-Za-z][A-Za-z0-9_-]{0,127}'
    if not isinstance(target, str) or not re.fullmatch(pattern, target):
        raise DevClientError('target', tr('Укажите одно имя задачи или пакета.',
                                          'Give a single task or package name.'))
    try:
        folder = Path(project).resolve(strict=True)
        if (not project or not folder.is_dir() or not str(folder).isprintable()
                or folder in (folder.parent, Path.home().resolve())
                or folder.is_relative_to(Path('/etc').resolve())):
            raise ValueError
    except (OSError, ValueError, RuntimeError, TypeError):
        raise DevClientError('project', tr('Выберите отдельную локальную папку проекта.',
                                           'Choose a separate local project folder.')) from None
    proxy = f'http://{HOST}:{port}'
    if tool == 'apt':
        argv = ['apt-get', '-o', 'Acquire::http::Proxy=' + proxy,
                '-o', 'Acquire::https::Proxy=' + proxy, 'download', target]
    else:
        argv = ['gradle', '--no-daemon', '--gradle-user-home', './.gradle-user-home',
                f'-Dhttp.proxyHost={HOST}', f'-Dhttp.proxyPort={port}',
                f'-Dhttps.proxyHost={HOST}', f'-Dhttps.proxyPort={port}', target]
    # The subshell contains cd and umask even on failure. No export or unset.
    invocation = shlex.join(['env', f'HOME={folder}', *argv])
    command = f'(umask 077 && cd {shlex.quote(str(folder))} && {invocation})'
    restore = tr('Параметры прокси действуют одну команду. После завершения ничего сбрасывать не нужно.',
                 'Proxy options expire when this command exits. No reset is needed.')
    return dict(tool=tool, project=str(folder), proxy=proxy, argv=argv, one_shot=command,
                restore=restore, executed=False)


def _profile_run(tool, port, files, url, package):
    """Run only fixed, read-only client actions from a verified snapshot."""
    if url is not None:
        url = _url(url)
    if tool == 'pip' and url:
        if (not url.startswith('https://') or not package
                or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,100}', package)):
            raise DevClientError('usage', USAGE)
    elif package is not None:
        raise DevClientError('usage', USAGE)
    program = _program(tool)
    if not program:
        raise DevClientError('locate', tr('Программа не найдена.', 'Program not found.'))
    endpoint = f'http://{HOST}:{port}'
    with tempfile.TemporaryDirectory(prefix='workbench-tool-') as work:
        # Never pass live profile paths to an external process. A change after
        # validation cannot substitute a config file or redirect a write.
        for name, value in files.items():
            if name != 'profile.json':
                (Path(work) / name).write_text(value, encoding='utf-8')
        env = {key: os.environ[key] for key in KEEP if key in os.environ and key.upper() != 'NO_PROXY'}
        env.update(HOME=work, GIT_CONFIG_GLOBAL=work + '/gitconfig', GIT_CONFIG_NOSYSTEM='1',
                   GIT_CEILING_DIRECTORIES=os.path.dirname(work), GIT_TERMINAL_PROMPT='0',
                   GIT_ALLOW_PROTOCOL='http:https', PIP_CONFIG_FILE=work + '/pip.conf',
                   npm_config_userconfig=work + '/npmrc', npm_config_globalconfig=work + '/empty-npmrc',
                   npm_config_cache=work + '/npm-cache', npm_config_audit='false')
        # No proxy variables: the client must read its persistent settings.
        config = {'git': ['config', '--get', 'http.proxy'],
                  'pip': ['config', 'list'],
                  'npm': ['config', 'get', 'proxy']}

        def run(args):
            return subprocess.run([program, *args], env=env, cwd=work, shell=False, timeout=TIMEOUT,
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  encoding='utf-8', errors='replace')

        result = run(config[tool])
        # pip config get ignores PIP_CONFIG_FILE in some versions.
        loaded = (f"global.proxy='{endpoint}'" in result.stdout.splitlines()
                  if tool == 'pip' else result.stdout.strip() == endpoint)
        if result.returncode or not loaded:
            raise DevClientError('config', tr('Клиент не прочитал профиль.', 'Client did not load profile.'))
        if not url:
            return dict(action='config', tool=tool, proxy=endpoint)
        clients.check_gateway(port=port)
        if tool == 'git':
            args = ['ls-remote', '--', url]
        elif tool == 'npm':
            args = ['ping', '--registry', url]
        else:
            args = ['index', 'versions', '--retries', '0', '--no-cache-dir',
                    '--index-url', url, package]
        reply = run(args)
        if reply.returncode:
            raise DevClientError('probe', tr('Запрос клиента не выполнен.', 'Client request failed.'))
        return dict(action='probe', tool=tool, proxy=endpoint)


def _profile(options):
    group, _, action = options['command'].partition('-')
    kind = 'project' if group == 'project' else 'developer'
    if action != 'rollback':
        _passwordless()
    port = _port(options['port']) if action == 'create' else None
    try:
        project = Path.cwd() if action == 'run' else options['project']
        port, files = dev_profile.manage(action, options['directory'], project, kind=kind,
                                         confirm=options.get('confirm', False), port=port)
        if kind == 'project':
            return dict(action=action, port=port, files=['apt.conf', 'gradle.properties'],
                        executed=False, removed=action == 'rollback')
        if action == 'run':
            return _profile_run(options['tool'], port, files, options['url'], options['package'])
        return dict(action=action, port=port)
    except DevClientError:
        raise
    except clients.GatewayError as exc:
        raise DevClientError(exc.code, str(exc)) from None
    except subprocess.TimeoutExpired:
        raise DevClientError('timeout', tr('Превышено время.', 'Timed out.')) from None
    except (OSError, ValueError, RecursionError):
        raise DevClientError('profile', tr(
            'Проверьте папку профиля, проект, права и целостность файлов. Нужна система POSIX.',
            'Check profile directory, project, permissions and file integrity. POSIX required.')) from None


def _docker(options):
    from . import docker as dev_docker
    action = options['command'].removeprefix('docker-')
    if action == 'create':
        _passwordless()
    port = _port(options['port']) if action == 'create' else None
    try:
        return dev_docker.manage(action, options['directory'], confirm=options.get('confirm', False),
                                 project=options.get('project'), base_compose=options.get('base_compose'),
                                 service=options.get('service'), network=options.get('network'), port=port)
    except (OSError, ValueError, RecursionError):
        raise DevClientError('docker', tr(
            'Проверьте отдельную папку профиля Docker, файлы и разрешённую службу внутренней сети Compose.',
            'Check the private Docker profile directory, file integrity and approved internal Compose service.')) from None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never echo an untrusted URL or value from argv.
        raise DevClientError('usage', USAGE)


def _setup_parser(commands):
    from .user_profile import SHELL_PROFILES
    parser = commands.add_parser('setup', allow_abbrev=False,
                                 help='Manage POSIX defaults for a user or a project.')
    actions = parser.add_subparsers(dest='action', required=True)
    for action, description in (
            ('plan', 'Preview the selected files and invocation prefixes offline.'),
            ('apply', 'Save the previewed user defaults or create a private project profile.'),
            ('status', 'Check the full profile and its Compose binding offline.'),
            ('check', 'From the project root, check a saved client setting or probe a URL.'),
            ('restore', 'Remove the complete profile only if all its files are unchanged.')):
        sub = actions.add_parser(action, help=description, description=description, allow_abbrev=False)
        sub.add_argument('--scope', choices=('project', 'user'), default='project',
                         help='Use user for persistent POSIX defaults without command prefixes.')
        sub.add_argument('--project', help='Required for project profiles and Docker Compose review')
        sub.add_argument('--directory', help='Separate directory for project profiles only')
        if action == 'apply':
            sub.add_argument('--revision', help='Required for user scope. Copy from setup plan.')
        if action == 'restore':
            sub.add_argument('--recover', action='store_true', help='Resume an interrupted user profile change')
        sub.add_argument('--json', action='store_true')
        if action in ('apply', 'check', 'restore'):
            sub.add_argument('--confirm', required=True, action='store_true')
        if action in ('plan', 'apply'):
            sub.add_argument('--shell-profile', choices=tuple(SHELL_PROFILES),
                             help='With --scope user, append APT or Docker exports to the selected '
                                  'startup file (~/.profile, ~/.bashrc or ~/.zshrc). Repeat on apply.')
            sub.add_argument('--port', required=True)
            sub.add_argument('--tool', action='append', required=True, choices=(*dev_profile.SETUP_FILES, 'all'),
                             help='Repeat to select tools. Docker and all require the three Compose options.')
            sub.add_argument('--base-compose', help='JSON-compatible Compose file at the project root')
            sub.add_argument('--service', help='Approved proxy service')
            sub.add_argument('--network', help='Internal Compose bridge')
        if action == 'check':
            sub.add_argument('--tool', choices=tuple(dev_profile.SETUP_FILES),
                             help='User scope checks the whole selection by default')
            sub.add_argument('--url', help='Optional remote, registry or HTTPS package index')
            sub.add_argument('--package', help='Package for a pip index lookup')


def _setup_selection(options, port):
    from . import docker as dev_docker
    requested = options['tool']
    tools = [name for name in dev_profile.SETUP_FILES if 'all' in requested or name in requested]
    compose = (options['base_compose'], options['service'], options['network'])
    docker = None
    if 'docker' in tools:
        if not all(compose):
            raise DevClientError('usage', tr(
                'Для Docker укажите --base-compose, --service и --network.',
                'Docker requires --base-compose, --service and --network.'))
        docker = dev_docker.review_binding(options['project'], *compose, port)
    elif any(value is not None for value in compose):
        raise DevClientError('usage', tr('Параметры Compose требуют выбора Docker.',
                                         'Compose options require selecting Docker.'))
    return dict(tools=tools, docker=docker)


def _setup_prefixes(directory, tools, port):
    root = Path(directory).absolute()
    # Keep Gradle caches away from the verified profile. Project previews
    # likewise project the saved proxy values into JVM system properties.
    commands = {
        'git': ['git', '-c', f'include.path={root / "gitconfig"}'],
        'pip': ['env', f'PIP_CONFIG_FILE={root / "pip.conf"}', 'python', '-m', 'pip'],
        'npm': ['npm', '--userconfig', str(root / 'npmrc')],
        'gradle': ['gradle', '--no-daemon', f'-Dhttp.proxyHost={HOST}', f'-Dhttp.proxyPort={port}',
                   f'-Dhttps.proxyHost={HOST}', f'-Dhttps.proxyPort={port}'],
        'apt': ['apt-get', '-c', str(root / 'apt.conf'), 'download'],
        'docker': ['docker', '--config', str(root)],
    }
    return {tool: shlex.join(commands[tool]) for tool in tools}


def _user_setup(options):
    from . import user_check as dev_user_check, user_profile as dev_user_profile
    action = options['action']
    if options.get('directory') is not None or any(options.get(key) is not None for key in ('url', 'package')):
        raise DevClientError('usage', USAGE)
    if action in ('plan', 'apply'):
        _passwordless()
        if action == 'apply' and not options['revision']:
            raise DevClientError('usage', tr('Сначала получите --revision из setup plan --scope user.',
                                             'First get --revision from setup plan --scope user.'))
    try:
        kwargs = {}
        if action in ('plan', 'apply'):
            port = _port(options['port'])
            if ('docker' in options['tool'] or 'all' in options['tool']) and not options['project']:
                raise DevClientError('usage', tr('Для Docker нужен --project.', 'Docker requires --project.'))
            kwargs = dict(port=port, shell_profile=options.get('shell_profile'), **_setup_selection(options, port))
            if kwargs['shell_profile'] and not {'apt', 'docker'}.intersection(kwargs['tools']):
                raise DevClientError('usage', tr('Для --shell-profile выберите APT или Docker.',
                                                 'Select APT or Docker with --shell-profile.'))
        result = dev_user_profile.manage(action, project=options.get('project'), revision=options.get('revision'),
                                         confirm=options.get('confirm', False), recover=options.get('recover', False),
                                         **kwargs)
        if action == 'check':
            return dev_user_check.run(result, options['tool'])
        return result
    except DevClientError:
        raise
    except dev_user_profile.Conflict:
        raise DevClientError('conflict', tr(
            'Проверьте версию плана, файлы профиля и переменные окружения. Сначала восстановите прежний профиль.',
            'Check plan revision, profile files and environment overrides. Restore any previous profile first.')) from None
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        raise DevClientError('profile', tr(
            'Нужны обычная учётная запись POSIX, доступ к личным настройкам и верные параметры профиля.',
            'An unprivileged POSIX account, accessible user files and valid profile options are required.')) from None


def _setup(options):
    from . import docker as dev_docker
    action, project, directory = options['action'], options['project'], options['directory']
    if options.get('scope') == 'user':
        return _user_setup(options)
    if (not directory or not project or options.get('revision') is not None or options.get('recover')
            or options.get('shell_profile')
            or action == 'check' and options.get('tool') not in ('git', 'pip', 'npm')):
        raise DevClientError('usage', USAGE)
    if action != 'restore':
        _passwordless()
    creating = action in ('plan', 'apply')
    port = _port(options['port']) if creating else None
    try:
        selection = _setup_selection(options, port) if creating else None
        operation = {'apply': 'create', 'status': 'check', 'restore': 'rollback'}.get(action, action)
        port, files = dev_profile.manage(operation, directory, project, kind='setup', binding=selection,
                                         confirm=options.get('confirm', False), port=port)
        if port is None:
            if action == 'status':
                return dict(action=action, state='absent', executed=False)
            raise ValueError
        if action == 'restore':
            return dict(action=action, state='removed', executed=False)
        if not creating:
            selection = json.loads(files[dev_profile.SETUP_MARKER])['selection']
            binding = selection['docker']
            if binding:
                source = Path(project) / binding['compose']
                try:
                    reviewed = dev_docker.review_binding(project, source, binding['service'], binding['network'], port)
                    if reviewed != binding:
                        raise ValueError
                except (OSError, ValueError, RecursionError):
                    raise DevClientError('compose', tr(
                        'Файл Compose изменился или недоступен. Проверьте проект перед использованием Docker.',
                        'Compose has changed or is unavailable. Review the project before using Docker.')) from None
        tools = selection['tools']
        if action == 'check':
            tool = options['tool']
            if tool not in tools or Path(project).absolute() != Path.cwd():
                raise DevClientError('profile', tr(
                    'Запустите проверку из корня проекта и выберите сохранённый инструмент.',
                    'Run the check at the project root and select a configured tool.'))
            name = dev_profile.SETUP_FILES[tool]
            return _profile_run(tool, port, {name: files[name]}, options['url'], options['package'])
        result = dict(action=action, state={'plan': 'planned', 'apply': 'created', 'status': 'verified'}[action],
                      port=port, tools=tools, files=[dev_profile.SETUP_FILES[t] for t in tools] +
                      [dev_profile.SETUP_MARKER], prefixes=_setup_prefixes(directory, tools, port),
                      executed=False, connectivity_verified=False)
        if any(tool != 'docker' for tool in tools):
            result['proxy'] = f'http://{HOST}:{port}'
        if selection['docker']:
            result['docker'] = dict(effective=json.loads(files['config.json'])['proxies']['default'],
                                    network=selection['docker']['network'], daemon_pull_configured=False)
        return result
    except DevClientError:
        raise
    except clients.GatewayError as exc:
        raise DevClientError(exc.code, str(exc)) from None
    except subprocess.TimeoutExpired:
        raise DevClientError('timeout', tr('Превышено время.', 'Timed out.')) from None
    except FileExistsError:
        raise DevClientError('exists', tr('Выберите новую папку профиля.', 'Choose a new profile directory.')) from None
    except dev_profile.ProfileConflict as exc:
        detail = tr('Профиль изменён. Удаление заблокировано.', 'Profile changed. Removal blocked.')
        if exc.names:
            detail += ' ' + tr('Проверьте ', 'Inspect ') + ', '.join(exc.names) + '.'
        if exc.extra:
            detail += ' ' + tr('В папке есть лишние файлы.', 'The directory contains extra files.')
        raise DevClientError('conflict', detail) from None
    except (OSError, ValueError, RecursionError):
        raise DevClientError('profile', tr(
            'Проверьте проект, отдельную папку профиля, права, целостность файлов и параметры Compose. Нужна POSIX.',
            'Check project, separate profile directory, permissions, file integrity and Compose settings. POSIX required.')) from None


def _setup_cli(options):
    try:
        result = _setup(options)
    except DevClientError as exc:
        if not options['json']:
            raise
        print(json.dumps(dict(action=options['action'], state='error', code=exc.code, error=str(exc)),
                         ensure_ascii=False))
        return 2 if exc.code in ('usage', 'invalid_port', 'invalid_url') else 1
    if options['json']:
        print(json.dumps(result, ensure_ascii=False))
    elif options.get('scope') == 'user':
        print(result['state'])
        shell = result.get('shell_profile')
        if shell and options['action'] == 'restore':
            print(tr('Закройте терминалы, унаследовавшие переменные.', 'Close terminals that inherited the exports.'))
        if options['action'] != 'restore':
            for item in result.get('preview', ()):
                print(item['tool'], item['file'], 'update' if item['existing'] else 'create')
                print(item['settings'].rstrip())
                if item['activation']:
                    print(tr('Один раз на сеанс', 'Once per session'), item['activation'])
                if 'session' in item:
                    print(item['variable'], item['session'])
            if shell:
                print(shell['file'], 'update' if shell['existing'] else 'create')
                print(shell['settings'].rstrip())
                print(tr('После сохранения откройте новый терминал, который читает этот файл.',
                         'After applying, start a new shell that reads this file.'))
                if 'docker' in result['tools']:
                    print(tr('Все такие терминалы будут использовать отдельный каталог Docker CLI.',
                             'All such shells will use a separate Docker CLI directory.'))
            for check_result in result.get('checks', ()):
                print(check_result['tool'], check_result['result'])
            if options['action'] == 'plan':
                print('--revision', result['revision'])
            if result.get('preview'):
                print(tr('Сеть не проверялась. Для Docker и Gradle проверяется только версия клиента.',
                         'Connectivity untested. Docker and Gradle checks run only the version command.'))
    elif options['action'] == 'check':
        print('OK', result['tool'], result['action'], result['proxy'])
    else:
        print(result['state'], *result.get('files', []))
        if 'proxy' in result:
            print(result['proxy'])
        if 'docker' in result:
            print('Docker', result['docker']['effective']['httpProxy'], result['docker']['network'])
            print(tr('Только новые контейнеры и сборки. Настройки демона остаются прежними.',
                     'New containers and builds only. Daemon settings stay unchanged.'))
        if 'prefixes' in result:
            print(tr('Префиксы команд для корня проекта. Подключение не проверялось.',
                     'Command prefixes for the project root. Connectivity has not been checked.'))
            for prefix in result['prefixes'].values():
                print(prefix)
    return 1 if result.get('state') == 'failed' else 0


def _parser():
    parser = _Parser(prog='proxy-workbench dev-clients', allow_abbrev=False,
                     description='Use a passwordless local gateway for a project, command or shell.')
    commands = parser.add_subparsers(dest='command', required=True)
    _setup_parser(commands)
    for command in ('plan', 'restore', 'check'):
        sub = commands.add_parser(command, allow_abbrev=False)
        sub.add_argument('--tool', action='append', required=True, choices=(*TOOLS, 'all'))
        if command != 'restore':
            sub.add_argument('--port', required=True)
            sub.add_argument('--json', action='store_true')
        if command == 'check':
            sub.add_argument('--url')
        else:
            sub.add_argument('--shell', choices=SHELLS, default='posix')
    project = commands.add_parser('project', allow_abbrev=False,
                                  help='Preview a single POSIX project command without running it.')
    project.add_argument('--tool', required=True, choices=('gradle', 'apt'))
    project.add_argument('--project', required=True)
    project.add_argument('--target', required=True, help='Gradle task or Debian package name')
    source = project.add_mutually_exclusive_group(required=True)
    source.add_argument('--port')
    source.add_argument('--directory', help='Read a verified Gradle and apt profile')
    project.add_argument('--json', action='store_true')
    for verb, help_text in (
            ('create', 'Save private Gradle and apt proxy files for a POSIX project.'),
            ('check', 'Verify both saved files offline without executing build scripts.'),
            ('rollback', 'Remove only an unchanged Gradle and apt profile.')):
        sub = commands.add_parser('project-' + verb, allow_abbrev=False, help=help_text)
        sub.add_argument('--directory', required=True)
        sub.add_argument('--project', required=True)
        sub.add_argument('--json', action='store_true')
        if verb != 'check':
            sub.add_argument('--confirm', action='store_true', required=True)
        if verb == 'create':
            sub.add_argument('--port', required=True)
    for verb, help_text in (
            ('create', 'Save a private Git, pip and npm profile outside a POSIX project.'),
            ('run', 'Read client settings from the bound project, or probe a URL.'),
            ('rollback', 'Remove an unchanged project profile.')):
        sub = commands.add_parser('profile-' + verb, allow_abbrev=False, help=help_text)
        sub.add_argument('--directory', required=True)
        sub.add_argument('--confirm', action='store_true', required=True)
        sub.add_argument('--json', action='store_true')
        if verb == 'run':
            sub.add_argument('--tool', required=True, choices=('git', 'pip', 'npm'))
            sub.add_argument('--url', help='Remote, registry or HTTPS package index')
            sub.add_argument('--package', help='Package for a pip index lookup')
        else:
            sub.add_argument('--project', required=True)
        if verb == 'create':
            sub.add_argument('--port', required=True)
    for verb, help_text in (
            ('create', 'Save Docker CLI proxy defaults for an approved internal Compose service.'),
            ('check', 'Check the separate client config against Compose offline.'),
            ('rollback', 'Remove only an unchanged Docker CLI profile.')):
        sub = commands.add_parser('docker-' + verb, allow_abbrev=False, help=help_text)
        sub.add_argument('--directory', required=True)
        sub.add_argument('--json', action='store_true')
        if verb != 'check':
            sub.add_argument('--confirm', action='store_true', required=True)
        if verb == 'rollback':
            sub.add_argument('--project', required=True, help='Directory containing the Compose file')
        else:
            sub.add_argument('--base-compose', required=True, help='JSON-compatible Compose file')
        if verb == 'create':
            sub.add_argument('--service', required=True)
            sub.add_argument('--network', required=True)
            sub.add_argument('--port', required=True)
    return parser


def main(argv=None):
    try:
        try:
            options = vars(_parser().parse_args(argv))
        except SystemExit as exc:
            return exc.code
        command = options['command']
        if command == 'setup':
            return _setup_cli(options)
        if command.startswith('docker-'):
            result = _docker(options)
            print(json.dumps(result, indent=None if options['json'] else 2))
            return 0
        if command.startswith(('profile-', 'project-')):
            result = _profile(options)
            if options['json']:
                print(json.dumps(result))
            elif command.startswith('project-'):
                print(f"OK {command} apt.conf gradle.properties 127.0.0.1:{result['port']}")
            else:
                print('OK ' + ' '.join(map(str, result.values())))
            return 0
        if command == 'project':
            port = options['port']
            if options['directory'] is not None:
                port = _profile(dict(options, command='project-check'))['port']
            preview = project_plan(options['tool'], options['project'], options['target'], port)
            if options['json']:
                print(json.dumps(preview, ensure_ascii=False, indent=2))
            else:
                print(tr('# Предпросмотр. Команда не запускалась.', '# Preview only. Command has not run.'))
                print(preview['one_shot'])
                print('# ' + preview['restore'])
            return 0
        if command == 'restore':
            print(restore_snippet(options['tool'], options['shell']))
            return 0
        if command == 'plan':
            current = plan(options['tool'], options['port'])
            apply, restore = shell_snippets(current.tools, current.port, options['shell'])
            if options['json']:
                print(json.dumps({'tools': current.tools, 'proxy': current.proxy, 'variables': current.variables,
                                  'commands': current.commands, 'apply': apply, 'restore': restore,
                                  'one_shot': one_shot(current.tools, current.port), 'notes': current.notes},
                                 ensure_ascii=False, indent=2))
                return 0
            print(tr('# Применить в текущем терминале (глобальные файлы не меняются):',
                     '# Apply in this terminal (no global files are changed):'))
            print(apply)
            print(tr('# Восстановить:', '# Restore:'))
            print(restore)
            if options['shell'] == 'posix':
                print(tr('# Или для одной команды (дополните своими аргументами):',
                         '# Or for a single command (append your own arguments):'))
                for tool in current.tools:
                    print(one_shot(current.tools, current.port) + ' ' + ' '.join(current.commands[tool]))
            for note in current.notes:
                print('# ' + note)
            return 0
        results = check(options['tool'], options['port'], options['url'])
    except DevClientError as exc:
        print(str(exc), file=sys.stderr)
        return 2 if exc.code in ('usage', 'invalid_tool', 'invalid_port', 'invalid_shell', 'invalid_url', 'target', 'project') else 1
    if options['json']:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for item in results:
            extra = ' '.join(f'{key}={item[key]}' for key in ('scope', 'http_status', 'proxy_used', 'refs')
                             if key in item)
            print(f"{'OK  ' if item['ok'] else 'FAIL'} {item['tool']} {item['action']} {extra}".rstrip()
                  + (f" — {item['detail']}" if item.get('detail') else ''))
    return 0 if results and all(item['ok'] for item in results) else 1


if __name__ == '__main__':
    utf8_output()
    raise SystemExit(main())
