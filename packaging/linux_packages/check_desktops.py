"""Real browsers on the desktops of Linux, with the installed program. Only on a disposable machine of GitHub.

The program connects through a proxy of this script, under the name of one desktop after the other. Each browser then opens
an address that exists nowhere: only whoever goes through the program gets an answer, and the script sees the question at
the far end. Afterwards the program ends by itself, is killed, or is killed together with its watching process like in a
power cut. Each time the settings have to be as they were, and browsers go their own way again.
"""
from __future__ import annotations

import base64
import contextlib
import os
from pathlib import Path
import re
import secrets
import select
import shutil
import signal
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from proxy_workbench.network import linux_next_login, system_proxy_runtime  # noqa: E402
from proxy_workbench.unblock.service.ports import command as apart  # noqa: E402

PROGRAM = '/usr/bin/proxy-workbench'
LOGIN = 'tester', secrets.token_hex(12)
HOME = Path.home()
KDE, ENTRY = HOME / '.config/kioslaverc', HOME / '.config/autostart' / linux_next_login.NAME
RECORD = HOME / '.proxy-workbench/system-proxy/system-proxy-recovery.json'
#: The names that these sessions really have. The last word: what happens there beside an ordinary end.
DESKTOPS = (('ubuntu:GNOME', {}, True), ('KDE', {'KDE_FULL_SESSION': 'true', 'KDE_SESSION_VERSION': '6'}, True), ('XFCE', {'DESKTOP_SESSION': 'xfce'}, True),
            ('X-Cinnamon', {}, False), ('MATE', {'DESKTOP_SESSION': 'mate'}, False), ('Pantheon', {}, False), ('Budgie:GNOME', {}, False), ('LXQt', {}, False))
ASKED = []


class Exit(socketserver.StreamRequestHandler):
    """The server of the person: a proxy with a password. It answers for addresses that do not exist, the rest goes out."""

    def handle(self):
        first = self.rfile.readline().decode('latin-1').split()
        headers = {}
        while (line := self.rfile.readline().decode('latin-1').strip()):
            name, _, value = line.partition(':')
            headers[name.lower()] = value.strip()
        if len(first) != 3 or headers.get('proxy-authorization') != 'Basic ' + base64.b64encode(':'.join(LOGIN).encode()).decode():
            return self.wfile.write(b'HTTP/1.1 407 Who are you\r\nProxy-Authenticate: Basic\r\nContent-Length: 0\r\n\r\n')
        method, target, _ = first
        host = re.sub(r'^http://|[:/].*$', '', target)
        if host.endswith('.invalid'):
            ASKED.append(host)
            if method == 'CONNECT':                         # The browser speaks inside, perhaps without encryption.
                self.wfile.write(b'HTTP/1.1 200 OK\r\n\r\n')
                self.rfile.readline()
            return self.wfile.write(b'HTTP/1.1 200 OK\r\nContent-Length: 3\r\nConnection: close\r\n\r\nVIA')
        name, _, port = target.partition(':') if method == 'CONNECT' else (host, '', '80')
        with contextlib.suppress(OSError), socket.create_connection((name, int(port or 443)), 10) as far:
            if method == 'CONNECT':
                self.wfile.write(b'HTTP/1.1 200 OK\r\n\r\n')
            else:
                path = re.sub(r'^http://[^/]+', '', target) or '/'
                far.sendall(f'{method} {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n'.encode())
            while True:
                ready, _, _ = select.select([far, self.connection], [], [], 30)
                if not ready:
                    return
                for one in ready:
                    if not (data := one.recv(65536)):
                        return
                    (self.connection if one is far else far).sendall(data)


def asks(name, program, env, port=None):
    """Whether this browser comes out at the far end. With `port` it is the separate window that the page offers."""
    host = f'pwb-{name}-{secrets.token_hex(4)}.invalid'
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        command = ([program, '--headless', '--no-remote', '--profile', folder, '--screenshot', folder + '/a.png', f'http://{host}/']
                   if name == 'firefox' else
                   [program, '--headless=new', '--no-sandbox', '--disable-gpu', '--user-data-dir=' + folder, '--dump-dom', f'http://{host}/'])
        if port:
            command = [program, '--headless=new', '--no-sandbox', '--disable-gpu', *apart(program, folder, port)[1:-1], '--dump-dom', f'http://{host}/']
        child = subprocess.Popen(command, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        end = time.monotonic() + 20
        while child.poll() is None and time.monotonic() < end and host not in ASKED:
            time.sleep(.1)
        with contextlib.suppress(OSError):
            os.killpg(child.pid, signal.SIGKILL)
        child.wait()
    return host in ASKED


def settings():
    """Everything that the program may touch, as it is now."""
    dump = subprocess.run(['dconf', 'dump', '/system/proxy/'], capture_output=True, text=True, check=True).stdout
    return dump, KDE.read_text() if KDE.exists() else None


def wait(done, what, seconds=60):
    end = time.monotonic() + seconds
    while not done():
        if time.monotonic() > end:
            raise SystemExit(f'FAILED: {what}')
        time.sleep(.2)


def processes(*words):
    """The numbers of the running copies, and of the watching one only with its word."""
    found = []
    for folder in Path('/proc').glob('[0-9]*'):
        with contextlib.suppress(OSError):
            if os.readlink(folder / 'exe').startswith('/opt/proxy-workbench/'):
                line = (folder / 'cmdline').read_bytes()
                if (b'--system-proxy-watch' in line) in words:
                    found.append(int(folder.name))
    return found


def kill(*words):
    for number in processes(*words):
        with contextlib.suppress(ProcessLookupError):
            os.kill(number, signal.SIGKILL)


def connected(env):
    """`unblock up` in a terminal of this desktop, until the settings point at it."""
    before = settings()
    child = subprocess.Popen([PROGRAM, 'unblock', 'up', '--system-proxy', '--install'], env=env, stdin=subprocess.DEVNULL)
    wait(lambda: child.poll() is not None or settings() != before and RECORD.exists() and ENTRY.exists(), 'no connection', 120)
    if child.poll() is not None:
        raise SystemExit(f'FAILED: the program has ended with {child.returncode}')
    time.sleep(1)
    return child


def main():
    if os.environ.get('GITHUB_ACTIONS') != 'true' or not os.getuid():
        raise SystemExit('Only on a disposable machine of GitHub, as an ordinary user.')
    socketserver.ThreadingTCPServer.daemon_threads = True
    server = socketserver.ThreadingTCPServer(('127.0.0.1', 0), Exit)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    browsers = {name: path for name in ('firefox', 'google-chrome', 'chromium', 'microsoft-edge') if (path := shutil.which(name))}
    for path in browsers.values():
        print(subprocess.run([path, '--version'], capture_output=True, text=True).stdout.strip(), flush=True)
    base = {key: value for key, value in os.environ.items() if not re.match('XDG_CURRENT|DESKTOP_SESSION|KDE_|GNOME_|PYTHON', key)}
    base.update(PROXY_WORKBENCH_LANG='en', PROXY_WORKBENCH_UPDATES='off')
    key = f'http://{LOGIN[0]}:{LOGIN[1]}@127.0.0.1:{server.server_address[1]}#Mine\n'
    subprocess.run([PROGRAM, 'unblock', 'add'], input=key, text=True, env=base, check=True)
    subprocess.run(['dconf', 'write', '/system/proxy/http/host', "'office.invalid'"], check=True)      # Something of his own.
    KDE.parent.mkdir(exist_ok=True)
    KDE.write_text('[Proxy Settings]\nNoProxyFor=internal.invalid\nProxyType=0\n')
    original = settings()

    def back(how):
        wait(lambda: settings() == original and not RECORD.exists() and not ENTRY.exists(), f'{desktop}, {how}: {settings()}')
        through = [name for name, path in browsers.items() if asks(name, path, env)]
        if through:
            raise SystemExit(f'FAILED: {desktop}, {how}: {through} still ask through the program')
        print(f'{desktop}: {how}: the settings are as before', flush=True)

    for desktop, more, hard in DESKTOPS:
        env = base | more | {'XDG_CURRENT_DESKTOP': desktop}
        os.environ.pop('DESKTOP_SESSION', None)
        os.environ.update(more, XDG_CURRENT_DESKTOP=desktop)
        expected = [name for name in browsers if name == 'firefox' or system_proxy_runtime.all_browsers()]
        child = connected(env)
        through = [name for name, path in browsers.items() if asks(name, path, env)]
        print(f'{desktop}: through the program: {", ".join(through)}', flush=True)
        if through != expected:
            raise SystemExit(f'FAILED: {desktop}: expected {expected}')
        for name in set(browsers) - set(through):
            port = int(subprocess.run(['gsettings', 'get', 'org.gnome.system.proxy.http', 'port'], capture_output=True, text=True).stdout)
            if not asks(name, browsers[name], env, port):
                raise SystemExit(f'FAILED: {desktop}: the separate window of {name} does not use the connection')
            print(f'{desktop}: a separate window of {name} goes through the program', flush=True)
        child.send_signal(signal.SIGINT)
        child.wait(60)
        back('an ordinary end')
        if hard:
            child = connected(env)
            kill(False)
            child.wait()
            back('the program was killed')
            child = connected(env)
            kill(True, False)
            child.wait()
            time.sleep(3)
            if settings() == original or not RECORD.exists():
                raise SystemExit('FAILED: nothing was left to give back')
            print(next(line for line in ENTRY.read_text().splitlines() if line.startswith('Exec=')), flush=True)
            subprocess.run(['gio', 'launch', ENTRY], env=env, check=True)       # Like the session of the desktop does.
            back('a power cut and the next login')
    print('All desktops passed')


if __name__ == '__main__':
    sys.exit(main())
