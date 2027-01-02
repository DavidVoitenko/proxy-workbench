"""Build a local Home Assistant app. Only the image calls run(), inside its own network."""
from __future__ import annotations

from contextlib import suppress
import json
import os
from pathlib import Path
import signal
import stat
import sys
import tempfile
import threading

from proxy_workbench import __version__
from proxy_workbench.base.i18n import tr, utf8_output
from proxy_workbench.base.local_files import local_path, publish_private_file
from proxy_workbench.unblock.nodes import formats, links, profile, store
from proxy_workbench.unblock.nodes.model import UnblockError
from .home_router import local_endpoint
from .wireguard import profile as wg

_CONFIG = {
    'name': 'Proxy Workbench Home', 'slug': 'proxy_workbench_home', 'version': __version__,
    'description': 'HTTP and SOCKS5 with a password through your own VPN server',
    'url': 'https://github.com/DavidVoitenko/proxy-workbench',
    'arch': ['amd64', 'aarch64'], 'startup': 'application', 'boot': 'manual', 'init': True,
    'host_network': False, 'ports': {'7890/tcp': None},
    'ports_description': {'7890/tcp': 'HTTP and SOCKS5 proxy (trusted home network only)'},
    'options': {'enabled': False},
    'schema': {'enabled': 'bool', 'server': 'password?', 'password': 'password?'},
}
_DOCKERFILE = f"""FROM ghcr.io/davidvoitenko/proxy-workbench:{__version__}
COPY home_assistant.py /app/proxy_workbench/vpn/home_assistant.py
USER 0:0
RUN chmod 0644 /app/proxy_workbench/vpn/home_assistant.py
ENTRYPOINT ["python", "-c", "from proxy_workbench.vpn.home_assistant import run; raise SystemExit(run())"]
"""


def _cleanup_folder(folder, parent, created, dirs=()):
    for target, info in reversed(created):
        with suppress(OSError):
            if os.path.samestat(info, target.lstat()):
                os.unlink(target)
    for target, info in reversed(dirs):
        with suppress(OSError):
            if os.path.samestat(info, target.lstat()):
                target.rmdir()
    with suppress(OSError):
        if os.path.samestat(parent, folder.lstat()):
            folder.rmdir()


def build(destination):
    from . import home_assistant_translations

    folder = local_path(destination)
    with Path(__file__).open('rb') as stream:
        source = stream.read(65537)
    if not source or len(source) > 65536:
        raise ValueError
    created, dirs = [], []
    folder.mkdir(mode=0o700)
    parent = folder.lstat()
    try:
        for name, body in (('.dockerignore', b'*\n!home_assistant.py\n'), ('Dockerfile', _DOCKERFILE.encode()),
                           ('home_assistant.py', source), ('config.yaml', json.dumps(_CONFIG, indent=2).encode())):
            target = folder / name
            publish_private_file(target, body, expected_parent=parent)
            created.append((target, target.lstat()))
        translations = folder / 'translations'
        if os.name != 'nt':
            fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                if not os.path.samestat(parent, os.fstat(fd)):
                    raise ValueError
                os.mkdir('translations', 0o700, dir_fd=fd)
                tr_parent = os.stat('translations', dir_fd=fd, follow_symlinks=False)
            finally:
                os.close(fd)
        else:
            if not os.path.samestat(parent, folder.lstat()):
                raise ValueError
            translations.mkdir(mode=0o700)
            tr_parent = translations.lstat()
            if (not os.path.samestat(parent, folder.lstat())
                    or not stat.S_ISDIR(tr_parent.st_mode)
                    or (getattr(tr_parent, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)):
                raise ValueError
        dirs.append((translations, tr_parent))
        for locale in home_assistant_translations.LOCALES:
            target = translations / f'{locale}.yaml'
            publish_private_file(target, home_assistant_translations.render_yaml(locale), expected_parent=tr_parent)
            created.append((target, target.lstat()))
    except BaseException:
        _cleanup_folder(folder, parent, created, dirs)
        raise


def settings(raw):
    options = json.loads(raw)
    if type(options) is not dict or options.keys() - _CONFIG['schema'].keys():
        raise ValueError
    if options.get('enabled', False) is False:
        return None
    secret, server = options.get('password'), options.get('server')
    server = server.strip() if type(server) is str else server          # A copied link brings a line break along.
    if (options['enabled'] is not True or type(secret) is not str or type(server) is not str
            or not 12 <= len(secret) <= 255 or not secret.isascii() or not secret.isprintable() or ' ' in secret
            or not server.startswith('vless://') or not server.isprintable()):
        raise ValueError
    server = server.partition('#')[0]
    if any(ch.isspace() for ch in server):
        raise ValueError
    node = links.parse_link(server)
    down = (node.options.get('xhttp-opts') or {}).get('download-settings') or {}
    if (node.kind != 'vless' or node.security not in ('tls', 'reality') or not profile.proven(node)
            or node.options.get('skip-cert-verify') or local_endpoint(node.server)
            or down.get('tls') is False or down.get('skip-cert-verify')
            or down.get('server') and local_endpoint(down['server'])):
        raise ValueError
    # Reject anything Service's add path would split into extra nodes, plain proxies or a subscription.
    rows, refused, rest = formats.split_plain(server)
    if rows or refused or rest != server or store.subscription_url(server) is not None:
        raise ValueError
    parsed = formats.parse(server, 'personal')
    if parsed.kind != 'links' or parsed.skipped or parsed.nodes != (node,):
        raise ValueError
    return {'PW_VPN_MODE': 'proxy', 'PW_VPN_KEY': server, 'PROXY_WORKBENCH_VPN_PASSWORD': secret}


def run():
    try:
        # Supervisor owns /data. Drop privileges before parsing or starting the container service.
        raw, _ = wg.read_local_conf('/data/options.json')
        os.setgroups([])
        os.setgid(10001)
        os.setuid(10001)
        env = settings(raw)
        if env is None:
            print(tr('Приложение выключено.', 'App disabled.'))
            return 0
        from . import container
        # Remove the temp folder on SIGTERM while preparing instead of dying immediately.
        previous = None
        if threading.current_thread() is threading.main_thread():
            def _stop(signum, _frame):
                signal.signal(signum, signal.SIG_IGN)
                raise SystemExit(128 + signum)
            with suppress(ValueError, OSError):
                previous = signal.signal(signal.SIGTERM, _stop)
        try:
            # Each start gets only the current server, even after the previous key was removed.
            with tempfile.TemporaryDirectory(dir='/app/data') as data:
                previous_data = os.environ.get('PROXY_WORKBENCH_DATA')
                os.environ['PROXY_WORKBENCH_DATA'] = data
                os.environ[container.cli.PASSWORD] = env[container.cli.PASSWORD]
                try:
                    return container.main(env, [])
                finally:
                    os.environ.pop(container.cli.PASSWORD, None)
                    if previous_data is not None:
                        os.environ['PROXY_WORKBENCH_DATA'] = previous_data
                    else:
                        os.environ.pop('PROXY_WORKBENCH_DATA', None)
        finally:
            if previous is not None:
                with suppress(ValueError, OSError):
                    signal.signal(signal.SIGTERM, previous)
    except (OSError, ValueError, UnblockError, RecursionError):
        print(tr('Не удалось запустить приложение. Проверьте личный ключ VLESS и пароль.',
                 'Could not start the app. Check your personal VLESS key and password.'), file=sys.stderr)
        return 1


def main(argv=None):
    utf8_output()
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1 or args[0].startswith('-'):
        print('python -m proxy_workbench.vpn.home_assistant NEW_FOLDER', file=sys.stderr)
        return 0 if args == ['--help'] else 2
    try:
        build(args[0])
    except (ValueError, OSError, NotImplementedError):
        print(tr('Не удалось создать папку. Укажите новое имя.', 'Could not create the folder. Choose a new name.'),
              file=sys.stderr)
        return 1
    print(tr('Папка готова. Скопируйте её в /local_apps (раньше /addons) на Home Assistant.',
             'Folder ready. Copy it to /local_apps (formerly /addons) on Home Assistant.'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
