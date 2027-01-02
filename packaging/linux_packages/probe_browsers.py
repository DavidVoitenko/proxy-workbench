"""Ask real browsers which desktop setting of the proxy they read. A disposable machine only.

For every name of a desktop and for each of the two places of the setting, GSettings and `kioslaverc`, each installed
browser opens one address. A small proxy of this script notes who has asked it.
"""
from __future__ import annotations

import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

SCHEMA = 'org.gnome.system.proxy'
HITS = []
DESKTOPS = (
    ('GNOME', {}), ('ubuntu:GNOME', {}), ('X-Cinnamon', {}), ('Cinnamon', {}), ('MATE', {}), ('MATE', {'DESKTOP_SESSION': 'mate'}),
    ('Pantheon', {}), ('Unity', {}), ('Budgie:GNOME', {}), ('Budgie', {}), ('Budgie', {'DESKTOP_SESSION': 'budgie-desktop'}),
    ('KDE', {'KDE_FULL_SESSION': 'true', 'KDE_SESSION_VERSION': '5'}), ('KDE', {'KDE_FULL_SESSION': 'true', 'KDE_SESSION_VERSION': '6'}),
    ('XFCE', {}), ('XFCE', {'DESKTOP_SESSION': 'xfce'}), ('LXQt', {}), ('COSMIC', {}), ('sway', {}), ('', {}),
)


class Proxy(BaseHTTPRequestHandler):
    def do_GET(self):
        HITS.append(self.path)
        body = b'<title>proxy</title>VIA'
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_CONNECT(self):
        HITS.append(self.path)
        self.send_error(502)

    def log_message(self, *_):
        pass


def setting(place, port):
    kde = Path.home() / '.config/kioslaverc'
    kde.parent.mkdir(exist_ok=True)
    on = place == 'gsettings'
    for key, value in (('mode', 'manual' if on else 'none'), ('http host', '127.0.0.1' if on else ''), ('http port', str(port) if on else '8080'),
                       ('https host', '127.0.0.1' if on else ''), ('https port', str(port) if on else '0')):
        child, _, name = key.rpartition(' ')
        subprocess.run(['gsettings', 'set', SCHEMA + ('.' + child if child else ''), name, value], check=True)
    kde.write_text(f'[Proxy Settings]\nProxyType=1\nhttpProxy=http://127.0.0.1:{port}\nhttpsProxy=http://127.0.0.1:{port}\n'
                   if place == 'kioslaverc' else '[Proxy Settings]\nProxyType=0\n')


def asks(name, program, env):
    HITS.clear()
    url = f'http://pwb-{name}.invalid/'
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        command = ([program, '--headless', '--no-remote', '--profile', folder, '--screenshot', folder + '/a.png', url] if 'firefox' in name else
                   [program, '--headless=new', '--no-sandbox', '--disable-gpu', '--user-data-dir=' + folder, '--dump-dom', url])
        child = subprocess.Popen(command, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        end = time.monotonic() + 15
        while child.poll() is None and time.monotonic() < end and not hit(name):
            time.sleep(.1)
        with contextlib.suppress(OSError):
            os.killpg(child.pid, signal.SIGKILL)
        child.wait()
        time.sleep(.2)
    return hit(name)


def hit(name):
    return any(f'pwb-{name}.invalid' in row for row in HITS)


def main():
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('Only on a disposable machine of GitHub.')
    server = ThreadingHTTPServer(('127.0.0.1', 0), Proxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    browsers = {name: path for name in ('firefox', 'google-chrome', 'chromium', 'microsoft-edge') if (path := shutil.which(name))}
    for name, path in browsers.items():
        print(name, subprocess.run([path, '--version'], capture_output=True, text=True).stdout.strip(), flush=True)
    rows = []
    for place in ('gsettings', 'kioslaverc'):
        setting(place, server.server_port)
        for desktop, more in DESKTOPS:
            env = {k: v for k, v in os.environ.items() if k not in ('XDG_CURRENT_DESKTOP', 'DESKTOP_SESSION', 'KDE_FULL_SESSION',
                                                                   'KDE_SESSION_VERSION', 'GNOME_DESKTOP_SESSION_ID', 'http_proxy', 'https_proxy')}
            env.update(more)
            if desktop:
                env['XDG_CURRENT_DESKTOP'] = desktop
            row = dict(place=place, desktop=desktop, **{k: v for k, v in more.items() if k != 'KDE_FULL_SESSION'},
                       reads=[name for name, path in browsers.items() if asks(name, path, env)])
            rows.append(row)
            print(json.dumps(row), flush=True)
    setting('none', 0)


if __name__ == '__main__':
    sys.exit(main())
