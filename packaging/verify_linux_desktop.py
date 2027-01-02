"""Verify the installed desktop's switch and independent crash watcher in the CI container only."""
import hashlib
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time

from proxy_workbench.network import system_proxy as sp, system_proxy_runtime as runtime, system_proxy_watch


PORT = 18899
HOME = Path('/nonexistent')
KDE_FILE = HOME / '.config/kioslaverc'
IMAGE = HOME / 'Workbench.AppImage'


def read(*command):
    return subprocess.check_output(command, timeout=5, text=True).strip()


def check_route(active):
    if os.environ['XDG_CURRENT_DESKTOP'] == 'KDE':
        for name, value in (('ProxyType', '1' if active else '0'),
                            ('httpProxy', f'http://127.0.0.1:{PORT}' if active else ''),
                            ('httpsProxy', f'http://127.0.0.1:{PORT}' if active else '')):
            actual = read('kreadconfig5', '--file', 'kioslaverc', '--group', 'Proxy Settings', '--key', name)
            if actual != value:
                raise RuntimeError(f'KConfig did not read back {name}')
        for scheme in ('http', 'https'):
            proxies = read('proxy', scheme + '://test.invalid/').split()
            if proxies != ([f'http://127.0.0.1:{PORT}'] if active else ['direct://']):
                raise RuntimeError(f'Unexpected libproxy route for {scheme}')
    else:
        mode = read('gsettings', 'get', 'org.gnome.system.proxy', 'mode')
        if mode != ("'manual'" if active else "'none'"):
            raise RuntimeError('Unexpected GNOME proxy mode')
        for scheme in ('http', 'https'):
            cmd = ('gsettings', 'get', 'org.gnome.system.proxy.' + scheme)
            if active and (read(*cmd, 'host') != "'127.0.0.1'" or read(*cmd, 'port') != str(PORT)):
                raise RuntimeError('Unexpected GNOME proxy address')


def session(crash):
    stop = threading.Event()

    def active():
        check_route(True)
        if crash:
            os._exit(47)       # Only the separate watcher can return the settings now.
        stop.set()

    switch = sp.Switch(runtime.default_dir(), *runtime.native())
    switch.run(PORT, probe=lambda p: sp.Gateway('fixture', '127.0.0.1', p, 1, True, False),
               stop=stop, confirmed=True, on_active=active, watch=system_proxy_watch.watch)


def image_recovery():
    """Close the real AppImage watcher's control pipe after committing a fixture route."""
    portable = HOME / 'Workbench.AppImage.profile/data/home'
    switch = sp.Switch(portable / '.proxy-workbench/system-proxy', *runtime.native())
    proof = secrets.token_bytes(32)
    env = dict(os.environ, APPIMAGE_EXTRACT_AND_RUN='1', HOME=str(portable), XDG_CONFIG_HOME=str(portable / '.config'))
    with subprocess.Popen([IMAGE, '--system-proxy-watch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          bufsize=0, env=env) as child:
        try:
            with switch._guard():
                state = switch.operations.read()
                record = switch._record(state, PORT, watch=hashlib.sha256(proof).hexdigest())
                switch._save(record)
                system_proxy_watch._arm(child, record, proof)
                if not switch.operations.compare_exchange(state, switch.adapter.target(PORT)):
                    raise RuntimeError('Fixture route did not start')
                check_route(True)
            child.stdin.close()
            if child.wait(timeout=45) or switch.journal.exists():
                raise RuntimeError('AppImage did not restore settings on EOF')
        finally:
            if child.poll() is None:
                child.kill()
    check_route(False)


def main():
    if (sys.platform != 'linux' or os.getuid() != 65534 or Path.home() != HOME or not Path('/.dockerenv').exists()
            or {name for _, name in socket.if_nameindex()} != {'lo'}
            or os.environ.get('DBUS_SESSION_BUS_ADDRESS') != 'unix:path=/run/user/65534/bus'):
        raise SystemExit('Requires the disposable desktop container with its own bus and home.')
    if len(sys.argv) > 1:
        if sys.argv[1] == 'commands':
            sys.modules['gi'] = None
        session(sys.argv[2] == 'crash')
        return
    original = b'[Proxy Settings]\nProxyType=0\nNoProxyFor=internal.invalid\n'
    with KDE_FILE.open('xb') as stream:
        stream.write(original)
    for desktop, backend in (
        ('KDE', 'file'),
        ('GNOME', 'bindings'),
        ('GNOME', 'commands'),
        ('X-Cinnamon', 'bindings'),
        ('MATE', 'bindings'),
        ('Pantheon', 'bindings'),
        ('Unity', 'bindings'),
        ('Budgie', 'bindings'),
    ):
        os.environ.update(XDG_CURRENT_DESKTOP=desktop)
        os.environ.pop('PROXY_WORKBENCH_SYSTEM_PROXY', None)
        if desktop == 'KDE':
            os.environ.update(KDE_FULL_SESSION='true', KDE_SESSION_VERSION='5')
        else:
            os.environ.pop('KDE_FULL_SESSION', None)
            os.environ.pop('KDE_SESSION_VERSION', None)
        check_route(False)
        for action in ('stop', 'crash'):
            done = subprocess.run([sys.executable, __file__, backend, action], timeout=90)
            if done.returncode != (47 if action == 'crash' else 0):
                raise RuntimeError(f'{desktop} {backend} failed on {action}')
            deadline = time.monotonic() + 30
            while (runtime.default_dir() / 'system-proxy-recovery.json').exists():
                if time.monotonic() > deadline:
                    raise RuntimeError('Watcher did not finish restoration')
                time.sleep(.1)
            check_route(False)
            entry = runtime.linux_recovery_entry_path(create=False)
            if entry is not None and entry.exists():
                raise RuntimeError(f'{desktop} {backend} left one-time recovery autostart entry after {action}')
            if KDE_FILE.read_bytes() != original:
                raise RuntimeError('KDE original settings changed')
            print(desktop, backend, action, 'verified', flush=True)
        # Simulated power cut without watcher: one-time autostart entry restores settings and removes itself.
        switch = sp.Switch(runtime.default_dir(), *runtime.native())
        with switch._guard():
            initial = switch.operations.read()
            record = switch._record(initial, PORT, watch=hashlib.sha256(b'power').hexdigest())
            switch._save(record)
            if not switch.operations.compare_exchange(initial, switch.adapter.target(PORT)):
                raise RuntimeError(f'{desktop} {backend} failed to activate for power-cut check')
        check_route(True)
        entry = runtime.linux_recovery_entry_path(create=False)
        if entry is None or not entry.is_file():
            raise RuntimeError(f'{desktop} {backend} did not create one-time recovery autostart entry')
        if runtime.restore_after_power_loss(runtime.default_dir()) != 0:
            raise RuntimeError(f'{desktop} {backend} failed power-cut recovery')
        check_route(False)
        if (runtime.default_dir() / 'system-proxy-recovery.json').exists():
            raise RuntimeError(f'{desktop} {backend} left recovery journal after power-cut recovery')
        if entry.exists():
            raise RuntimeError(f'{desktop} {backend} left one-time recovery autostart entry after power-cut recovery')
        if backend != 'commands' and desktop in ('KDE', 'GNOME'):
            image_recovery()
            if KDE_FILE.read_bytes() != original:
                raise RuntimeError('AppImage changed the original settings')
            print(desktop, 'AppImage watcher verified', flush=True)
        os.environ.pop('KDE_FULL_SESSION', None)
        os.environ.pop('KDE_SESSION_VERSION', None)


if __name__ == '__main__':
    main()
