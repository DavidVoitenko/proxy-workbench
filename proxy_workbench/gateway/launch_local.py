"""Start one trusted local program with a passwordless loopback gateway."""

import argparse
import os
import re
import shutil
import subprocess
import sys

from . import client_adapters as clients, launch_browser
from proxy_workbench.base.i18n import tr, utf8_output


USAGE = '''python -m proxy_workbench.launch_local --port N -- PROGRAM [ARG ...]
python -m proxy_workbench.launch_local --port N --browser chrome|chromium|edge
python -m proxy_workbench.launch_local [--port N] --choose-browser'''
NOTICE = tr(
    'Программа может игнорировать HTTP_PROXY и HTTPS_PROXY или учитывать NO_PROXY. '
    'Маршрутизация через шлюз не гарантируется.',
    'Programs may ignore HTTP_PROXY and HTTPS_PROXY or honor NO_PROXY. '
    'Routing through the gateway is not guaranteed.')
# Start from an allowlist. In particular, do not export Workbench controls,
# arbitrary credentials, injection hooks or a pre-existing ALL_PROXY.
KEEP = ('PATH', 'HOME', 'USERPROFILE', 'SYSTEMROOT', 'WINDIR', 'APPDATA', 'LOCALAPPDATA',
        'TEMP', 'TMP', 'TMPDIR', 'LANG', 'LC_ALL', 'LC_CTYPE', 'LC_MESSAGES', 'TERM',
        'NO_PROXY', 'no_proxy')
CREDENTIAL = re.compile(
    r'://[^/?#\s]*@|(?:^|[-_?&/;\s])(?:authorization|token|key|api[-_]?key|password|passwd|'
    r'secret|proxy-user|cookie)(?:[=:\s]|$)', re.IGNORECASE)


def _environment(port):
    env = {name: os.environ[name] for name in KEEP if name in os.environ
           and not (os.name == 'nt' and name == 'no_proxy')}
    url = f'http://127.0.0.1:{port}'
    env.update(HTTP_PROXY=url, HTTPS_PROXY=url)
    if os.name != 'nt':  # Windows environment names already ignore case.
        env.update(http_proxy=url, https_proxy=url)
    return env


def _error(message, code=2):
    # Never echo the original command, an unparsed port or process exceptions.
    print(message, file=sys.stderr)
    return code


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse errors normally repeat the input, including credentials.
        raise ValueError()


def _parser():
    parser = _Parser(prog='proxy-workbench launch-local', usage=USAGE, allow_abbrev=False,
                     description=tr('Только локальный шлюз без пароля. Не передавайте секреты в аргументах.',
                                    'Passwordless loopback gateway only. Keep secrets out of arguments.'),
                     epilog=NOTICE + ' ' + launch_browser.NOTICE)
    parser.add_argument('--port', metavar='N')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--browser', choices=tuple(launch_browser.NAMES))
    mode.add_argument('--choose-browser', action='store_true',
                      help=tr('Выбрать браузер и порт в окне.', 'Choose browser and port in a dialog.'))
    return parser


def _valid_port(value):
    return re.fullmatch('[0-9]{1,5}', value) and 1 <= int(value) <= 65535


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    # Keep every argument after the first separator literal, including --help.
    boundary = args.index('--') if '--' in args else len(args)
    flags = args[:boundary]
    try:
        options = _parser().parse_args(flags)
    except SystemExit as exc:
        return exc.code
    except ValueError:
        return _error(USAGE)
    browser, choose, port = options.browser, options.choose_browser, options.port
    names = [arg.partition('=')[0] for arg in flags]
    if any(names.count(key) > 1 for key in ('--browser', '--choose-browser', '--port')):
        return _error(USAGE)
    if choose and port is None:
        port = str(clients.DEFAULT_PORT)
    if port is None or not _valid_port(port):
        return _error(USAGE)
    if browser or choose:
        if boundary != len(args):
            return _error(USAGE)
    else:
        command = args[boundary + 1:]
        if (not command or not command[0] or command[0].startswith(('-', '//', '\\\\'))
                or '://' in command[0]):
            return _error(USAGE)

    # clients.check_gateway automatically sends this password when present.
    # Refuse before any socket operation, without mutating the parent environment.
    if os.environ.get('PROXY_WORKBENCH_GATEWAY_TOKEN'):
        return _error(tr('Запуск требует шлюза без пароля и окружения без PROXY_WORKBENCH_GATEWAY_TOKEN.',
                         'Use a passwordless gateway and an environment without PROXY_WORKBENCH_GATEWAY_TOKEN.'))
    if choose or browser:
        found = launch_browser.installed()
        if not found or (browser and browser not in found):
            return _error(tr('Не найден поддерживаемый браузер.', 'Supported browser not found.'), 127)
        if choose:
            try:
                selection = launch_browser.choose(found, port)
            except (ImportError, OSError, ValueError):
                return _error(tr('Не удалось открыть окно выбора. Используйте --browser и --port.',
                                 'Cannot open the dialog. Use --browser and --port.'), 1)
            if selection is None:
                return 0
            browser, port = selection
            if browser not in found or not _valid_port(port):
                return _error(tr('Выберите браузер и порт от 1 до 65535.',
                                 'Choose a browser and a port from 1 to 65535.'))
        command = [found[browser]]

    port = int(port)
    env = _environment(port)
    if browser:
        env.pop('NO_PROXY', None)
        env.pop('no_proxy', None)
        if sys.platform.startswith('linux'):
            for name in ('DISPLAY', 'WAYLAND_DISPLAY', 'XDG_RUNTIME_DIR', 'XAUTHORITY'):
                if name in os.environ:
                    env[name] = os.environ[name]
    return launch(command, env, lambda: clients.check_gateway(port=port), browser=browser)


# What cmd.exe would read as a command of its own in the arguments of a .cmd file.
_BATCH = re.compile(r'[&|<>^%!"\r\n]')


def launch(command, env, check=None, *, browser=None, own=False):
    """Run a local executable after checking the chosen listener.

    `own` is the developer's own command (`tools run`): its arguments are not judged, and npm style
    .cmd files of Windows run when no argument could be read by cmd.exe as a command.
    """
    if (not command or not command[0] or command[0].startswith(('-', '//', '\\\\'))
            or '://' in command[0]):
        return _error(USAGE)
    secrets = [os.environ[name] for name in os.environ if name.upper().startswith('PROXY_WORKBENCH_')
               and name.upper().endswith(('_TOKEN', '_KEY', '_PASSWORD', '_SECRET')) and os.environ[name]]
    if (not own and any(CREDENTIAL.search(arg) for arg in command)
            or not own and any(arg in ('-u', '-U', '--user') and ':' in value and not os.path.isabs(value)
                               for arg, value in zip(command, command[1:]))
            or any('@' in value or CREDENTIAL.search(value)
                   for value in (env.get('NO_PROXY', ''), env.get('no_proxy', '')))
            or any(secret in value for secret in secrets for value in (*command, *env.values()))):
        return _error(tr('Не передавайте ключи, пароли и другие секреты программе.',
                         'Keep keys, passwords and other credentials out of the launch.'))

    try:
        executable = command[0] if browser else shutil.which(command[0])
        if not executable or executable.startswith(('//', '\\\\')) or (
                os.name == 'nt' and executable.lower().endswith(('.bat', '.cmd'))
                and (not own or any(map(_BATCH.search, (executable, *command[1:]))))):
            return _error(tr('Укажите локальный исполняемый файл.', 'Choose a local executable.'), 127)
        if check is not None:
            check()
    except clients.GatewayError as exc:
        if exc.code == 'authentication':
            return _error(tr('Шлюз требует пароль. Команда поддерживает только шлюз без пароля.',
                             'The gateway requires authentication. Only passwordless gateways are supported.'), 1)
        return _error(str(exc), 1)
    except (OSError, ValueError):
        return _error(tr('Не удалось найти программу.', 'Cannot locate the program.'), 127)

    print(launch_browser.NOTICE if browser else NOTICE, file=sys.stderr, flush=True)
    try:
        if browser:
            result = launch_browser.run(executable, env)
        else:
            result = subprocess.run([executable, *command[1:]], env=env, shell=False)
    except (OSError, ValueError):
        return _error(tr('Не удалось запустить программу.', 'Cannot start the program.'), 126)
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


if __name__ == '__main__':
    utf8_output()
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
