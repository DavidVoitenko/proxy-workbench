"""Real XDG, GTK and XEmbed acceptance in a disposable, offline Linux VM."""

import contextlib
import hashlib
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from http.client import HTTPConnection

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def wait(message, probe, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        result = probe()
        if result:
            return result
        time.sleep(0.1)
    raise RuntimeError(message)


def launch(*args):
    return subprocess.run(args, check=True, timeout=10)


@contextlib.contextmanager
def process(*args):
    with subprocess.Popen(args, stdout=subprocess.PIPE) as child:
        try:
            yield child
        finally:
            child.terminate()


def exercise(home):
    from Xlib import X, display
    from proxy_workbench.desktop import host as desktop, platform_tray
    from proxy_workbench.gateway import server as gateway

    layout = desktop.resolve_layout({desktop.DATA_ENV: str(home / 'Data Folder')})
    desktop.ensure_layout(layout)
    platform_tray.remember(layout, True)
    screen = display.Display()
    root = screen.screen().root
    wait('no system tray', lambda: screen.get_selection_owner(
        screen.intern_atom('_NET_SYSTEM_TRAY_S0')))

    def pixels():
        data = root.get_image(3, 3, 26, 26, X.ZPixmap, 0xffffff).data
        if len(set(data)) > 16:
            return hashlib.sha256(data).hexdigest()[:16]
        return ''

    def popup():
        for window in root.query_tree().children:
            rect = window.get_geometry()
            if (rect.height > 100 and rect.width > 100
                    and window.get_attributes().map_state == X.IsViewable):
                return True
        return False

    def choose(*keys):
        launch('xdotool', 'mousemove', '15', '16', 'click', '3')
        wait('GTK menu did not open', popup)
        launch('xdotool', 'key', *keys, 'Return')
        wait('GTK menu remained open', lambda: not popup())

    def status():
        instance = desktop.read_instance(layout)
        if not instance:
            return {}
        result = desktop.control_request(instance.control, instance.token, dict(action='status'))
        return result if result.get('ok') else {}

    def check_gateway(enabled):
        def matches():
            state = status()
            listener = state.get('gateway', {})
            if listener.get('running') is not enabled or listener.get('lan'):
                return False
            if state['tray']['indicator'] != ('gateway' if enabled else 'idle'):
                return False
            with socket.socket() as sock:
                sock.settimeout(1)
                connected = sock.connect_ex(('127.0.0.1', gateway.DEFAULT_PORT)) == 0
            return connected is enabled

        wait(f'expected gateway running={enabled}', matches)
        print('gateway', enabled, 'loopback port', gateway.DEFAULT_PORT)

    for enabled in (False, True):
        opened = home / 'opened'
        entry = desktop.enable_autostart(layout, gateway=enabled)
        if not entry.enabled or not entry.path.is_file():
            raise RuntimeError('missing login entry')
        print('login gateway choice', enabled)
        launch('dex', '-a', '-v', '-s', str(entry.path.parent))
        wait('desktop did not start', lambda: status().get('url'))
        wait('tray did not start', lambda: status().get('tray', {}).get('running'))
        # The first tray snapshot may predate the GUI listener.
        time.sleep(platform_tray.POLL_S + 0.3)
        check_gateway(enabled)
        initial = wait('blank tray', pixels)
        print('icon', initial, status()['tray']['ready']['backend_module'])
        if opened.exists():
            raise RuntimeError('quiet login opened the browser')
        if not enabled:
            launch('xdotool', 'mousemove', '15', '16', 'click', '1')
            wait('left click did not open the interface', opened.exists)
            url = urlsplit(opened.read_text().strip())
            if url.hostname != '127.0.0.1' or url.geturl() != status()['url']:
                raise RuntimeError('unexpected interface URL')
            with contextlib.closing(HTTPConnection(url.hostname, url.port, timeout=5)) as http:
                http.request('GET', '/')
                response = http.getresponse()
                if response.status != 200 or b'Proxy Workbench' not in response.read():
                    raise RuntimeError('interface did not load')
            opened.unlink()
            print('left click opened the local GUI URL, HTTP 200')
            choose('Home', 'Down')
            check_gateway(True)
            changed = wait('icon did not change', lambda: (p := pixels()) and p != initial and p)
            print('gateway icon', changed)
        choose('Home', 'Down')
        check_gateway(False)
        choose('End', 'Up')
        wait('login entry remained', lambda: not entry.path.exists())
        print('removed login entry via menu')
        choose('End')
        wait('Desktop did not quit', lambda: not desktop.read_instance(layout))
        wait('icon remained after quit', lambda: not pixels())
        print('quit, icon removed')
    screen.close()


def main():
    if (sys.platform != 'linux' or os.geteuid() == 0 or os.getenv('DISPLAY')
            or os.getenv('WAYLAND_DISPLAY') or {name for _, name in socket.if_nameindex()} != {'lo'}):
        raise SystemExit('Requires a non-root, headless, loopback-only Linux guest.')
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        os.chdir(home)
        os.environ.update(HOME=tmp, XDG_CONFIG_HOME=str(home / '.config'),
                          XDG_CONFIG_DIRS=str(home / 'empty'), XDG_DATA_HOME=str(home / 'data'),
                          XDG_CACHE_HOME=str(home / 'cache'), PROXY_WORKBENCH_SYSTEM_PROXY='0',
                          BROWSER='pwb-record-browser %s', PATH=tmp + os.pathsep + os.environ['PATH'])
        recorder = home / 'pwb-record-browser'
        recorder.write_text('#!/bin/sh\necho "$1" > "$HOME/opened"\n')
        recorder.chmod(0o700)
        with process('Xvfb', '-displayfd', '1', '-nolisten', 'tcp', '-screen', '0', '1024x768x24') as x:
            number = int(x.stdout.readline())
            os.environ['DISPLAY'] = f':{number}'
            with process('trayer', '--edge', 'top', '--align', 'left', '--widthtype', 'pixel',
                         '--width', '42', '--height', '36'):
                exercise(home)
    print('GTK_XDG_PASS')


if __name__ == '__main__':
    main()
