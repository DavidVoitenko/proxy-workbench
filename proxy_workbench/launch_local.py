"""Start one trusted local program with a passwordless loopback gateway."""

import os
import re
import shutil
import subprocess
import sys

from . import clients
from .i18n import tr, utf8_output


USAGE = 'python -m proxy_workbench.launch_local --port N -- PROGRAM [ARG ...]'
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


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args in (['--help'], ['-h']):
        print(USAGE)
        print(tr('Только локальный шлюз без пароля. Не передавайте секреты в аргументах.',
                 'Passwordless loopback gateway only. Keep secrets out of arguments.'))
        print(NOTICE)
        return 0
    if (len(args) < 4 or args[0] != '--port' or args[2] != '--' or not args[3]
            or args[3].startswith(('-', '//', '\\\\')) or '://' in args[3]
            or not re.fullmatch('[0-9]{1,5}', args[1]) or not 1 <= int(args[1]) <= 65535):
        return _error(USAGE)
    port, command = int(args[1]), args[3:]

    # clients.check_gateway automatically sends this password when present.
    # Refuse before any socket operation, without mutating the parent environment.
    if os.environ.get('PROXY_WORKBENCH_GATEWAY_TOKEN'):
        return _error(tr('Запуск требует шлюза без пароля и окружения без PROXY_WORKBENCH_GATEWAY_TOKEN.',
                         'Use a passwordless gateway and an environment without PROXY_WORKBENCH_GATEWAY_TOKEN.'))
    env = _environment(port)
    secrets = [os.environ[name] for name in os.environ if name.upper().startswith('PROXY_WORKBENCH_')
               and name.upper().endswith(('_TOKEN', '_KEY', '_PASSWORD', '_SECRET')) and os.environ[name]]
    if (any(CREDENTIAL.search(arg) for arg in command)
            or any(arg in ('-u', '-U', '--user') and ':' in value and not os.path.isabs(value)
                   for arg, value in zip(command, command[1:]))
            or any('@' in value or CREDENTIAL.search(value)
                   for value in (env.get('NO_PROXY', ''), env.get('no_proxy', '')))
            or any(secret in value for secret in secrets for value in (*command, *env.values()))):
        return _error(tr('Не передавайте ключи, пароли и другие секреты программе.',
                         'Keep keys, passwords and other credentials out of the launch.'))

    try:
        executable = shutil.which(command[0])
        if not executable or executable.startswith(('//', '\\\\')) or (
                os.name == 'nt' and executable.lower().endswith(('.bat', '.cmd'))):
            return _error(tr('Укажите локальный исполняемый файл.', 'Choose a local executable.'), 127)
        clients.check_gateway(port=port)
    except clients.GatewayError as exc:
        if exc.code == 'authentication':
            return _error(tr('Шлюз требует пароль. Команда поддерживает только шлюз без пароля.',
                             'The gateway requires authentication. Only passwordless gateways are supported.'), 1)
        return _error(str(exc), 1)
    except (OSError, ValueError):
        return _error(tr('Не удалось найти программу.', 'Cannot locate the program.'), 127)

    print(NOTICE, file=sys.stderr, flush=True)
    try:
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
