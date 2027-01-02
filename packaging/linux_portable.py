"""Start the source distribution with a private Linux portable profile."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile


BUNDLED = False
GNOME_FLAVOR = False
MANIFEST = 'portable-sha256.json'


def verify_bundle(root, expected=None):
    """Compare actual relative names and hashes. Never open a path from JSON."""
    if sys.version_info < (3, 11):
        raise ValueError('Python 3.11 or newer is required')
    manifest = root / MANIFEST
    if manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_size > 1024 * 1024:
        raise ValueError(f'missing or unsafe {MANIFEST}')
    content = manifest.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError('manifest SHA-256 mismatch')
    recorded = json.loads(content)
    required = {'packaging/linux_portable.py', 'requirements.txt', 'proxy_workbench/__init__.py',
                'proxy_workbench/__main__.py', 'proxy_workbench/ui/index.html'}
    if not isinstance(recorded, dict) or not required.issubset(recorded):
        raise ValueError('incomplete portable manifest')
    pending = [root]
    seen = set()
    while pending:
        for path in pending.pop().iterdir():
            name = path.relative_to(root).as_posix()
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                if name != 'portable':
                    pending.append(path)
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError(f'unsafe bundle entry: {name}')
            if name == MANIFEST:
                continue
            if name not in recorded:
                raise ValueError(f'unexpected bundle file: {name}')
            with path.open('rb') as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != recorded[name]:
                    raise ValueError(f'damaged bundle file: {name}')
            seen.add(name)
    if recorded.keys() - seen:
        raise ValueError(f'missing bundle file: {min(recorded.keys() - seen)}')
    return dict(files=len(seen), manifest_sha256=digest)


def check_dependencies(root):
    """Check declared pins using metadata, without importing third-party code."""
    from importlib import metadata
    import site

    requirements = (root / 'requirements.txt').read_text(encoding='utf-8').splitlines()
    # The launcher disables user installations. Match that search scope.
    paths = [entry for entry in sys.path if entry != site.getusersitepackages()]
    failures = []
    for line in [*requirements, 'socksio']:
        package, _, version = line.partition('==')
        name = package.partition('[')[0]
        found = next(metadata.distributions(name=name, path=paths), None)
        if found is None:
            failures.append(f'missing {line}')
        elif version and found.version != version:
            failures.append(f'need {line}, found {found.version}')
    if failures:
        raise ValueError('dependency check failed: ' + ', '.join(failures))


def private_folder(path):
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise ValueError(f'{path} must be a private directory owned by you (mode 0700)')
    # os.access can be misleading on a read-only mount or with a full quota.
    with tempfile.NamedTemporaryFile(dir=path, prefix='.write-check-') as probe:
        probe.write(b'1')
        probe.flush()
        os.fsync(probe.fileno())
    return path


def check_entries(folder):
    """Refuse redirects inside a profile, including a linked SQLite file."""
    with os.scandir(folder) as entries:
        for entry in entries:
            info = entry.stat(follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                check_entries(entry.path)
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                continue
            elif stat.S_ISSOCK(info.st_mode) and entry.name == 'desktop-control.sock':
                continue
            else:
                raise ValueError(f'unsafe portable profile entry: {entry.path}')


def profile_base(root):
    """Only an AppDir payload may select a profile beside the outer image."""
    appdir = os.environ.get('APPDIR')
    image = os.environ.get('APPIMAGE')
    if appdir and image and root == Path(appdir) / 'usr/share/proxy-workbench':
        path = Path(image)
        if (not path.is_absolute() or path.is_symlink() or not path.is_file()
                or path.resolve().is_relative_to(Path(appdir).resolve())):
            raise ValueError('invalid outer AppImage path')
        return path.resolve().with_name(path.name + '.profile')
    return root / 'portable'


def portable_environment(root):
    if not (root / 'proxy_workbench' / '__main__.py').is_file():
        raise ValueError(f'missing application in {root}')
    if os.pathsep in str(root):
        raise ValueError('the application path cannot contain the Python path separator')
    base = private_folder(profile_base(root))
    data = private_folder(base / 'data')
    check_entries(data)
    # A writable folder can still contain a read-only database or WAL
    # sidecar after a move. Keep this launcher independent of app imports
    # until the portable environment is in effect.
    for suffix in ('', '-wal', '-shm', '-journal'):
        try:
            with (data / ('proxies.sqlite3' + suffix)).open('r+b'):
                pass
        except FileNotFoundError:
            pass
    cache = private_folder(data / 'cache')
    logs = private_folder(data / 'logs')
    home = private_folder(data / 'home')
    tmp = private_folder(data / 'tmp')
    import importlib.util
    env = os.environ.copy()
    env.pop('PROXY_WORKBENCH_PREVIOUS_DATA', None)
    precompiled = Path(importlib.util.cache_from_source(str(root / 'proxy_workbench/__init__.py'))).is_file()
    env.update(
        PROXY_WORKBENCH_DATA=str(data), PROXY_WORKBENCH_CACHE=str(cache),
        PROXY_WORKBENCH_LOGS=str(logs), HOME=str(home), TMPDIR=str(tmp),
        XDG_CONFIG_HOME=str(home / '.config'), XDG_CACHE_HOME=str(cache),
        XDG_DATA_HOME=str(home / '.local/share'), XDG_STATE_HOME=str(home / '.local/state'),
        PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring',
        PYTHONNOUSERSITE='1', PYTHONSAFEPATH='1',
        PYTHONPATH=os.pathsep.join(filter(None, (str(root), env.get('PYTHONPATH')))),
    )
    if precompiled or env.get('PYTHONDONTWRITEBYTECODE') == '1':
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        env.pop('PYTHONPYCACHEPREFIX', None)
    else:
        pycache = private_folder(cache / 'pycache')
        env.pop('PYTHONDONTWRITEBYTECODE', None)
        env['PYTHONPYCACHEPREFIX'] = str(pycache)
    return env


def portable_arguments(argv, root):
    """Allow commands requiring --data to name only this copy's profile."""
    data = profile_base(root) / 'data'
    forwarded = []
    supplied = False
    tokens = iter(argv)
    for arg in tokens:
        option, equals, value = arg.partition('=')
        # argparse accepts unambiguous abbreviations of --data. The marker
        # command would instead write next to the Python interpreter.
        if option in ('--d', '--da', '--dat', '--portable', '--autostart'):
            raise ValueError(f'Linux portable mode does not accept {option}')
        if option == '--data':
            if not equals:
                value = next(tokens, '')
            # Compare lexically without opening a caller-supplied path. Always
            # forward our own absolute path, even if the caller used "..".
            if supplied or not value or os.path.abspath(value) != str(data):
                raise ValueError(f'--data may only name this portable profile once: {data}')
            supplied = True
            forwarded.extend(('--data', str(data)))
        else:
            forwarded.append(arg)
    return forwarded


class DesktopBrowser:
    """Keep the external Linux browser's files out of the portable profile."""

    def __init__(self):
        # Snapshot before prepare() redirects HOME and XDG. A browser can leave
        # lock symlinks there, preventing even --quit from opening the profile.
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(('PROXY_WORKBENCH_', '_PYI_', 'APPIMAGE'))
                    and k not in ('APPDIR', 'ARGV0', 'OWD', 'LD_LIBRARY_PATH')}
        if GNOME_FLAVOR:
            for name in ('GIO_MODULE_DIR', 'GI_TYPELIB_PATH'):
                self.env.pop(name, None)
            share = str(Path(sys._MEIPASS) / 'share')
            self.env['XDG_DATA_DIRS'] = os.pathsep.join(
                p for p in self.env.get('XDG_DATA_DIRS', '').split(os.pathsep) if p and p != share)
        if 'LD_LIBRARY_PATH_ORIG' in self.env:
            self.env['LD_LIBRARY_PATH'] = self.env.pop('LD_LIBRARY_PATH_ORIG')

    def open(self, url, new=0, autoraise=True):
        import shlex
        import subprocess

        # Honour BROWSER's ordered commands and %s placeholder without a shell.
        choices = self.env.get('BROWSER', '').split(os.pathsep)
        for choice in [*choices, 'xdg-open', 'gio open', 'x-www-browser']:
            try:
                args = [choice] if choice.startswith('/') and os.path.isfile(choice) else shlex.split(choice)
                if args and args[-1] == '&':
                    args.pop()
                if not args or '%s' in args[0]:
                    continue
                if '%s' not in choice:
                    args.append('%s')
                subprocess.Popen([arg.replace('%s', url) for arg in args], env=self.env,
                                 start_new_session=True, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except (OSError, ValueError):
                continue
        return False


def gnome_probe():
    """Probe the desktop bindings before opening a profile or creating Settings."""
    import ctypes
    import importlib

    frozen = bool(getattr(sys, 'frozen', False))
    os.environ.update(GSETTINGS_BACKEND='memory', DBUS_SESSION_BUS_ADDRESS='disabled:',
                      DBUS_SYSTEM_BUS_ADDRESS='disabled:')
    report = dict(frozen=frozen, checked=[])
    step = 'PyGObject'
    try:
        if frozen and not GNOME_FLAVOR:
            report['failed'] = 'GNOME flavor required'
            print(json.dumps(report))
            return 1
        gi = importlib.import_module('gi')
        root = Path(sys._MEIPASS).resolve() if frozen else None
        if root and not Path(gi._gi.__file__).resolve().is_relative_to(root):
            raise ImportError
        report['pygobject'] = gi.__version__
        report['checked'].append(step)

        for name in ('GLib', 'GObject', 'Gio'):
            step = name + '-2.0'
            gi.require_version(name, '2.0')
            importlib.import_module('gi.repository.' + name)
            if root:
                # A missing typelib can silently resolve from the build host.
                path = gi.Repository.get_default().get_typelib_path(name)
                if Path(path).resolve() != root / 'gi_typelibs' / (step + '.typelib'):
                    raise ImportError
                if not (root / ('lib' + name.lower() + '-2.0.so.0')).is_file():
                    raise ImportError
            report['checked'].append(step)

        step = 'desktop_linux_events'
        if frozen:
            events = importlib.import_module('proxy_workbench.desktop.linux_events')
            gio, glib = events._bindings()
        else:
            from gi.repository import Gio as gio, GLib as glib
        # Construct local objects only. Never start the observer or open a bus.
        if not (glib.MainContext.new() and gio.Cancellable.new()
                and callable(gio.DBusConnection.new_for_address_sync)
                and callable(gio.DBusProxy.new_sync)
                and gio.DBusMessage.new_method_call('org.freedesktop.DBus', '/org/freedesktop/DBus',
                                                    'org.freedesktop.DBus', 'GetId')):
            raise ImportError
        report['checked'].append('Gio.DBus')

        step = 'system_proxy_gnome'
        if frozen:
            proxy = importlib.import_module('proxy_workbench.network.system_proxy_gnome')
            if proxy._bindings() is not gio:
                raise ImportError
        if not callable(gio.Settings.new_full) or not callable(gio.Settings.apply):
            raise ImportError
        report['checked'].append('Gio.Settings')

        step = 'org.gnome.system.proxy'
        if root:
            schemas = gio.SettingsSchemaSource.new_from_directory(
                str(root / 'share/glib-2.0/schemas'), None, False)
        else:
            schemas = gio.SettingsSchemaSource.get_default()
        children = {'http': ('host', 'port', 'use-authentication'), 'https': ('host', 'port'),
                    'ftp': ('host',), 'socks': ('host',)}
        for child, keys in {'': ('mode', 'use-same-proxy', 'autoconfig-url'), **children}.items():
            schema = schemas.lookup(step + ('.' + child if child else ''), not frozen)
            if (not schema or schema.get_path() != '/system/proxy/' + (child + '/' if child else '')
                    or not all(schema.has_key(key) for key in keys)
                    or (not child and not children.keys() <= set(schema.list_children()))):
                raise ImportError
        report['checked'].append(step)

        step = 'libdconfsettings.so'
        if root:
            modules = root / 'gio_modules'
            if os.environ.get('GIO_MODULE_DIR') != str(modules):
                raise ImportError
        else:
            # Use the same native module directory as PyInstaller's Gio hook.
            hooks = importlib.import_module('PyInstaller.utils.hooks.gi')
            modules = Path(hooks.GiModuleInfo('Gio', '2.0').get_libdir()) / 'gio/modules'
        ctypes.CDLL(str(modules / step))
        report['checked'].append(step)
    except Exception:
        # Never pass native error text, host paths or environment values through.
        report['failed'] = step
    if frozen:
        try:
            report['system_bus_socket'] = Path('/run/dbus/system_bus_socket').is_socket()
        except OSError:
            report['system_bus_socket'] = None
    print(json.dumps(report))
    return 1 if 'failed' in report else 0


def _gnome_config(base, watcher):
    """Pin GLib's cached config directory before portable HOME redirection."""
    import pwd
    from proxy_workbench.network import system_proxy_gnome as proxy

    try:
        proxy._desktop_scope()
        home = Path(pwd.getpwuid(os.getuid()).pw_dir)
        expected = base / 'data/home' if watcher else home
        if (not home.is_absolute() or os.environ.get('HOME') != str(expected)
                or os.environ.get('XDG_RUNTIME_DIR') != f'/run/user/{os.getuid()}'):
            return None
        # The recovery child inherits the portable HOME. Derive the login
        # directory independently, never from an application-supplied path.
        config = str(home / '.config')
        previous = os.environ.get('XDG_CONFIG_HOME')
        try:
            os.environ['XDG_CONFIG_HOME'] = config
            from gi.repository import GLib
            if GLib.get_user_config_dir() == config:
                return GLib, config
        finally:
            if previous is None:
                os.environ.pop('XDG_CONFIG_HOME', None)
            else:
                os.environ['XDG_CONFIG_HOME'] = previous
    except (proxy.ProxyError, KeyError, ImportError, AttributeError, OSError, ValueError):
        pass
    return None


def frozen_main(argv):
    """Run the self-contained Linux image and every worker through one guard."""
    import sqlite3
    from proxy_workbench.desktop.updates import portable_profile

    os.umask(0o077)
    appdir = Path(sys.executable).resolve().parents[2]
    base = appdir.with_name(appdir.name + '.profile')
    try:
        if argv[:2] == ['--wireguard-guard', 'device']:
            # The one part for the administrator. It must not open the profile of the person.
            from proxy_workbench.__main__ import main as launch_guard
            return launch_guard(argv)
        if os.geteuid() == 0:
            raise ValueError('Run Proxy Workbench as your normal user.')
        if (not os.environ.get('APPDIR') or Path(os.environ['APPDIR']).resolve() != appdir
                or Path(sys.executable).resolve() != appdir / 'usr/bin/proxy-workbench'):
            raise ValueError('Start the AppImage or its extracted AppRun.')
        installed = ((appdir / 'usr/share/proxy-workbench/installed-package').is_file()
                     and not os.environ.get('APPIMAGE'))
        if argv == ['--restore-system-proxy']:
            from proxy_workbench.network import system_proxy_runtime
            if installed:
                return system_proxy_runtime.restore_after_power_loss()
            if os.environ.get('APPIMAGE'):
                base = profile_base(Path(os.environ['APPDIR']) / 'usr/share/proxy-workbench')
            if base.resolve().is_relative_to(appdir):
                raise ValueError('The portable profile must be outside the AppDir.')
            for ancestor in (base, base / 'data', base / 'data/home'):
                if ancestor.is_symlink():
                    raise ValueError('Unsafe portable profile directory.')
                if ancestor.exists():
                    info = ancestor.lstat()
                    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
                        raise ValueError('Unsafe portable profile directory.')
            journal_dir = base / 'data/home/.proxy-workbench/system-proxy'
            if GNOME_FLAVOR:
                config = _gnome_config(base, False)
                saved_env = {k: os.environ.get(k) for k in ('HOME', 'XDG_CONFIG_HOME', 'GSETTINGS_BACKEND')}
                saved_login = dict(portable_profile.login)
                try:
                    portable_profile.login.update(
                        HOME=saved_env['HOME'],
                        XDG_CONFIG_HOME=saved_env['XDG_CONFIG_HOME'],
                    )
                    if not config or config[0].get_user_config_dir() != config[1]:
                        os.environ['GSETTINGS_BACKEND'] = 'memory'
                    os.environ['HOME'] = str(base / 'data/home')
                    os.environ['XDG_CONFIG_HOME'] = str(base / 'data/home/.config')
                    return system_proxy_runtime.restore_after_power_loss(journal_dir)
                finally:
                    portable_profile.login.clear()
                    portable_profile.login.update(saved_login)
                    for key, value in saved_env.items():
                        if value is None:
                            os.environ.pop(key, None)
                        else:
                            os.environ[key] = value
            return system_proxy_runtime.restore_after_power_loss(journal_dir)
        if argv[:1] == ['appimage']:
            # A stopped profile can be absent, damaged or in a recovery
            # directory. Opening it here would invalidate the saved receipt.
            from proxy_workbench.desktop.updates import portable_appimage
            return portable_appimage.main(argv[1:])
        if argv == ['--check-gnome']:
            return gnome_probe()
        if argv == ['ssh-port', '--supervise']:
            from proxy_workbench.vpn.ssh import port as ssh_port
            return ssh_port.main(argv[1:])
        if argv and argv[0] in ('--wireguard-guard', '--wireguard-desktop', '--ssh-desktop'):
            # A private re-exec receives a pinned launch through private pipes.
            # It must not open another portable profile inside the mounted image.
            from proxy_workbench.__main__ import main as launch_guard
            return launch_guard(argv)
        if installed:
            # Installed .deb/.rpm/Arch package: keep normal XDG user profile instead of /opt/*.profile.
            private_echo = argv[:1] == ['--udp-echo-stdin']
            if private_echo:
                argv = argv[1:]
                if not (not argv or argv[0] == 'gui' or
                        (argv[:2] == ['proxybroker', 'serve'] and '--confirm-udp' in argv
                         and '--confirm-owner' in argv and '--udp-target' in argv)):
                    raise ValueError('Use --udp-echo-stdin before gui or confirmed proxybroker serve.')
                from proxy_workbench.vpn import udp as vpn_udp
                vpn_udp.configure_private_pipe(sys.stdin)
            browser = DesktopBrowser()
        else:
            # A manually extracted AppRun has no APPIMAGE. Put its profile beside
            # the extracted tree, even if the unpacked program itself is writable.
            if os.environ.get('APPIMAGE'):
                base = profile_base(Path(os.environ['APPDIR']) / 'usr/share/proxy-workbench')
            if base.resolve().is_relative_to(appdir):
                raise ValueError('The portable profile must be outside the AppDir.')
            if '--portable' in argv:
                raise ValueError('This AppImage is already portable.')
            result = portable_profile.transfer(base, argv, linux=True)
            if result is not None:
                return result
            browser = DesktopBrowser()
            proxy_choice = os.environ.get('PROXY_WORKBENCH_SYSTEM_PROXY')
            plasma = 'kde' in {part.strip().casefold()
                               for part in os.environ.get('XDG_CURRENT_DESKTOP', '').split(':') if part.strip()}
            if GNOME_FLAVOR:
                config = _gnome_config(base, argv == ['--system-proxy-watch'])
            private_echo = argv[:1] == ['--udp-echo-stdin']
            if private_echo:
                argv = argv[1:]
                if not (not argv or argv[0] == 'gui' or
                        (argv[:2] == ['proxybroker', 'serve'] and '--confirm-udp' in argv
                         and '--confirm-owner' in argv and '--udp-target' in argv)):
                    raise ValueError('Use --udp-echo-stdin before gui or confirmed proxybroker serve.')
            if portable_profile.prepare(base, argv, linux=True):
                return 0
            # prepare clears inherited settings, including the desktop's explicit choice.
            if proxy_choice == '0' or (plasma and proxy_choice == '1'):
                os.environ['PROXY_WORKBENCH_SYSTEM_PROXY'] = proxy_choice
            if private_echo:
                # Read after inherited state has been cleared. Keep it out of
                # argv, the portable profile, the GUI and worker environments.
                from proxy_workbench.vpn import udp as vpn_udp
                vpn_udp.configure_private_pipe(sys.stdin)
            if GNOME_FLAVOR:
                if not config or config[0].get_user_config_dir() != config[1]:
                    # Never let the adapter read from a portable shadow database
                    # while the session's dconf service writes to the login one.
                    os.environ['GSETTINGS_BACKEND'] = 'memory'
    except (OSError, sqlite3.Error, ValueError, RuntimeError) as exc:
        return portable_profile.failure(exc, base, linux=True)
    from proxy_workbench.__main__ import _launches_app, main as launch
    if (_launches_app(argv) and (os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY'))
            and (not argv or argv[0] not in ('--quit', '--status', '--print-paths'))):
        import webbrowser
        webbrowser.register('appimage-desktop', None, browser, preferred=True)
    if _launches_app(argv):
        from proxy_workbench.delivery import rollout
        return rollout.launch(launch, argv)
    return launch(argv)


def main(argv):
    if getattr(sys, 'frozen', False):
        return frozen_main(argv)
    if os.name != 'posix':
        print('Linux portable mode requires POSIX file permissions.', file=sys.stderr)
        return 2
    os.umask(0o077)
    try:
        root = Path(__file__).resolve().parents[1]
        argv = portable_arguments(argv, root)
        verify = argv[:1] == ['--verify-bundle']
        if verify and len(argv) > 2:
            raise ValueError('usage: --verify-bundle [SHA256]')
        if BUNDLED or verify:
            result = verify_bundle(root, argv[1] if verify and len(argv) == 2 else None)
            check_dependencies(root)
            if verify:
                print(json.dumps(dict(result, dependencies='metadata checked')))
                return 0
        if argv[:1] == ['appimage'] or (argv[:1] == ['doctor'] and '--migration-plan' in argv):
            # Neither a cold copy nor a migration plan may initialize a profile.
            # The normal environment builder creates and probes the profile.
            env = dict(os.environ, PYTHONPATH=str(root), PYTHONNOUSERSITE='1',
                       PYTHONSAFEPATH='1', PYTHONDONTWRITEBYTECODE='1',
                       PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring')
        else:
            env = portable_environment(root)
        os.execve(sys.executable, [sys.executable, '-m', 'proxy_workbench', *argv], env)
    except (OSError, ValueError, RecursionError) as exc:
        print(f'Linux portable launch refused: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
