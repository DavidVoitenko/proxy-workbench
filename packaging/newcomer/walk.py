"""A newcomer's first day with Proxy Workbench on a disposable GitHub machine, with the REAL system proxy.

The application starts as a person starts it, the page is used in an ordinary Chrome, and the servers are the real public
ones. After every step the settings of the system are read with the tools of the system and compared with those before the
first start. Programs that follow the system proxy say which address the sites see. Then the bad endings come.

It changes the proxy settings of the user. Never run it on a computer that somebody uses: it refuses without GITHUB_ACTIONS.
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import functools
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback

import psutil
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
WIN, MAC = os.name == 'nt', sys.platform == 'darwin'
TRACE = 'https://www.cloudflare.com/cdn-cgi/trace'
START, checks, shots = time.time(), [], 0
#: The same visits that decide in the application whether a way counts.
SITES = '''import asyncio, sys, ssl
from proxy_workbench.unblock.diagnosis import blocked_sites, diagnose_net; from proxy_workbench.unblock.service import sites as service_sites
print(sys.version.split()[0], ssl.OPENSSL_VERSION)
print(asyncio.run(service_sites.visits(diagnose_net.Network(), blocked_sites.SITES, 8)))
'''


def say(*words):
    print(f'{time.time() - START:7.1f}', *words, flush=True)


def check(name, good, detail=''):
    checks.append(dict(name=name, ok=bool(good), detail=str(detail)[:600], at=round(time.time() - START, 1)))
    say('  OK  ' if good else ' FAIL ', name, '|', str(detail)[:500])
    return bool(good)


def run(*command, timeout=60, **more):
    done = subprocess.run([str(part) for part in command], capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL, **more)
    return done.returncode, done.stdout.decode('utf-8', 'replace').strip(), done.stderr.decode('utf-8', 'replace').strip()


def seen(text):
    """(address, country) of an answer of the trace page."""
    address, country = re.search(r'ip=([0-9a-fA-F.:]+)', text or ''), re.search(r'loc=(\w\w)', text or '')
    return (address and address[1], country and country[1])


def at_home(pair):
    """The machines of GitHub leave through several addresses of one network."""
    return bool(pair[0]) and pair[0].rpartition('.')[0] == HOME[0].rpartition('.')[0]


def shown(pair):
    address, country = pair
    return f'{country} {re.sub(r"[.:][^.:]*$", ".x", address)}' if address else 'no answer'


# What the system says ------------------------------------------------------------

class Windows:
    KEY = r'Software\Microsoft\Windows\CurrentVersion\Internet Settings'

    def read(self):
        import ctypes as c
        import winreg
        found = {}
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.KEY) as key:
            for name in ('ProxyEnable', 'ProxyServer', 'ProxyOverride', 'AutoConfigURL', 'AutoDetect'):
                with contextlib.suppress(OSError):
                    found[name] = winreg.QueryValueEx(key, name)[0]
        with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.KEY + r'\Connections') as key:
            for name in ('DefaultConnectionSettings', 'SavedLegacySettings'):
                with contextlib.suppress(OSError):
                    raw = winreg.QueryValueEx(key, name)[0]
                    found[name] = (raw[:4] + raw[8:]).hex()        # Bytes 4 to 8 count the changes.

        class Config(c.Structure):
            _fields_ = [('detect', c.c_int), ('pac', c.c_wchar_p), ('proxy', c.c_wchar_p), ('bypass', c.c_wchar_p)]
        config = Config()
        if c.WinDLL('winhttp').WinHttpGetIEProxyConfigForCurrentUser(c.byref(config)):
            found['live'] = [config.detect, config.pac, config.proxy, config.bypass]
        return found

    def port(self, state):
        server = str(state.get('ProxyServer') or '')
        return int(server.rpartition(':')[2]) if state.get('ProxyEnable') and '127.0.0.1' in server else None

    def programs(self):
        web = f"[Net.ServicePointManager]::SecurityProtocol='Tls12'; (Invoke-WebRequest -UseBasicParsing -TimeoutSec 40 '{TRACE}').Content"
        yield 'Windows PowerShell', lambda: run('powershell.exe', '-NoProfile', '-Command', web)[1]
        yield 'PowerShell 7', lambda: run('pwsh', '-NoProfile', '-Command', f"(Invoke-WebRequest -TimeoutSec 40 '{TRACE}').Content")[1]
        yield 'Chrome', lambda: browser('chrome')
        yield 'Edge', lambda: browser('msedge')


class Mac:
    SWIFT = '''import Foundation
let gate = DispatchSemaphore(value: 0)
let config = URLSessionConfiguration.ephemeral
config.timeoutIntervalForRequest = 40
URLSession(configuration: config).dataTask(with: URL(string: CommandLine.arguments[1])!) { data, _, error in
  print(data.flatMap { String(data: $0, encoding: .utf8) } ?? "error \\(error!.localizedDescription)")
  gate.signal()
}.resume()
gate.wait()
'''

    def __init__(self):
        self.client = OUT / 'client'
        source = OUT / 'client.swift'
        source.write_text(self.SWIFT)
        code, _, error = run('swiftc', source, '-o', self.client, timeout=400)
        say('CFNetwork client', 'built' if not code else error[-300:])

    def read(self):
        # A proxy that is switched off and one that never was mean the same: the second has no line.
        found = {'scutil': re.sub(r'\n\s*HTTPS?Enable : 0(?=\n)', '', run('scutil', '--proxy')[1])}
        for service in run('networksetup', '-listallnetworkservices')[1].splitlines()[1:]:
            name = service.lstrip('*')
            found[name] = [run('networksetup', what, name)[1] for what in (
                '-getwebproxy', '-getsecurewebproxy', '-getsocksfirewallproxy', '-getautoproxyurl', '-getproxyautodiscovery', '-getproxybypassdomains')]
        return found

    def port(self, state):
        text = state['scutil']
        on, host, port = (re.search(rf'{name} : (\S+)', text) for name in ('HTTPSEnable', 'HTTPSProxy', 'HTTPSPort'))
        return int(port[1]) if on and on[1] == '1' and host and host[1] == '127.0.0.1' and port else None

    def programs(self):
        yield 'CFNetwork', lambda: run(self.client, TRACE)[1]
        yield 'curl with the values of scutil', self.curl
        yield 'Chrome', lambda: browser('chrome')

    def curl(self):
        port = self.port(self.read())
        return run('curl', '-sS', '-m', '40', *(['-x', f'http://127.0.0.1:{port}'] if port else ['--noproxy', '*']), TRACE)[1]


class Linux:
    GIO = r'''import sys
from gi.repository import Gio
url = sys.argv[1]
host, _, path = url.partition("//")[2].partition("/")
print("proxies", Gio.ProxyResolver.get_default().lookup(url, None), file=sys.stderr)
link = Gio.SocketClient(tls=True, timeout=40).connect_to_uri(url, 443, None)
link.get_output_stream().write_all(f"GET /{path} HTTP/1.0\r\nHost: {host}\r\n\r\n".encode(), None)
data = b""
while chunk := link.get_input_stream().read_bytes(65536, None).get_data():
    data += chunk
print(data.decode("utf-8", "replace"))
'''

    def read(self):
        return dict(gsettings=sorted(run('gsettings', 'list-recursively', 'org.gnome.system.proxy')[1].splitlines()),
                    dconf=run('dconf', 'dump', '/system/proxy/')[1])

    def port(self, state):
        rows = dict(re.findall(r'^org\.gnome\.system\.(proxy\S* \S+) (.*)$', '\n'.join(state['gsettings']), re.M))
        return int(rows['proxy.https port']) if rows.get('proxy mode') == "'manual'" and rows.get('proxy.https host') == "'127.0.0.1'" else None

    def programs(self):
        yield 'GNOME program (Gio)', self.gio
        yield 'Chrome', lambda: browser('chrome')

    def gio(self):
        code, text, error = run('/usr/bin/python3', '-c', self.GIO, TRACE)
        return text or error[-300:]


def browser(channel):
    """A fresh ordinary browser. It asks the system for its proxy, as the one of a person does."""
    found = playwright.chromium.launch(channel=channel, headless=True)
    try:
        page = found.new_page()
        page.goto(TRACE, timeout=60_000)
        return page.inner_text('body')
    finally:
        found.close()


def direct():
    return seen(run('curl', '-sS', '-m', '30', '--noproxy', '*', TRACE)[1])


def programs(expect, name):
    """What every program sees. `expect(pair)` says whether that is right."""
    result = {}
    for title, ask in system.programs():
        pair = (None, None)
        for _ in range(2):
            try:
                text = ask()
                pair = seen(text)
            except Exception as exc:
                text = f'{type(exc).__name__}: {str(exc)[:160]}'
            if pair[0]:
                break
            time.sleep(2)
        result[title] = pair
        check(f'{name}: {title}', expect(pair), shown(pair) if pair[0] else ' '.join(str(text).split())[:220])
    return result


def difference(before, now):
    return {key: (before.get(key), now.get(key)) for key in {*before, *now} if before.get(key) != now.get(key)}


def restored(name, seconds=60):
    """Seconds until the settings of the system are exactly those from before the first start."""
    begun = time.time()
    while (rest := difference(BEFORE, system.read())) and time.time() - begun < seconds:
        time.sleep(.25)
    took = time.time() - begun
    return check(name, not rest, f'after {took:.1f} s' if not rest else f'still different after {took:.0f} s: {json.dumps(rest, default=str)[:420]}')


# The application -------------------------------------------------------------------

class App:
    def __init__(self, command, data, env=None):
        self.command, self.data, self.env = [str(part) for part in command], Path(data), {**os.environ, **(env or {})}
        self.process, self.url, self.count = None, None, 0

    def start(self, *more):
        self.count += 1
        log = OUT / f'app-{self.count}.log'
        address = self.data / 'gui-address.json'
        # The file stays: from it the application takes its last port again, and the browser knows the page.
        before = address.read_text('utf-8') if address.exists() else None
        begun = time.time()
        with log.open('wb') as stream:
            self.process = subprocess.Popen([*self.command, *more], stdout=stream, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=self.env, cwd=ROOT)
        while time.time() - begun < 120:
            with contextlib.suppress(OSError, ValueError, KeyError):
                if (written := address.read_text('utf-8')) == before:
                    raise ValueError
                port = json.loads(written)['port']
                with socket.create_connection(('127.0.0.1', port), 1):
                    self.url = f'http://127.0.0.1:{port}/'
                    break
            time.sleep(.2)
        else:
            self.url = None
        check(f'start {self.count} of the application', self.url, f'{time.time() - begun:.1f} s' if self.url else log.read_text('utf-8', 'replace')[-400:])
        return self.url

    def family(self):
        """The application and everything that it has started, also what has left its tree."""
        own = []
        for item in psutil.process_iter(['pid', 'name', 'cmdline', 'create_time']):
            with contextlib.suppress(psutil.Error):
                line = ' '.join(item.info['cmdline'] or [])
                if item.pid != os.getpid() and item.info['create_time'] > START and 'walk.py' not in line and (
                        str(self.data) in line or 'proxy_workbench' in line or 'proxy-workbench' in (item.info['name'] or '') or (item.info['name'] or '').lower() in ('core', 'core.exe')
                        or self.process is not None and any(parent.pid == self.process.pid for parent in item.parents())):
                    own.append(item)
        return own

    def heart(self):
        """The process that shows the page. Around it a packed program has one more, and an AppImage two."""
        port = int(self.url.rstrip('/').rsplit(':', 1)[1])
        for item in self.family():
            with contextlib.suppress(psutil.Error):
                if any(link.status == psutil.CONN_LISTEN and link.laddr.port == port for link in item.net_connections('tcp')):
                    return item
        return psutil.Process(self.process.pid)

    def quit(self):
        self.end(lambda: run(*self.command, '--quit', timeout=100, env=self.env, cwd=ROOT), 'asked to quit')

    def end(self, how, name):
        begun = time.time()
        how()
        try:
            self.process.wait(60)
            say(f'{name}: ended in {time.time() - begun:.1f} s with {self.process.returncode}')
        except subprocess.TimeoutExpired:
            check(f'{name}: the application ends', False, 'not within 60 s')
            self.process.kill()


class Page:
    def __init__(self, app):
        self.app, self.state = app, {}
        self.chrome = playwright.chromium.launch(channel='chrome', headless=True)
        self.page = self.chrome.new_context(viewport=dict(width=1440, height=900), locale='ru-RU', color_scheme='dark').new_page()
        self.page.set_default_timeout(20_000)
        self.page.on('response', self.learn)
        self.page.on('pageerror', lambda error: check('no error on the page', False, error))

    def learn(self, response):
        if response.url.endswith('/api/unblock'):
            with contextlib.suppress(Exception):
                body, reply = response.request.post_data_json, response.json()
                if body['action'] == 'state':
                    self.state = reply
                else:
                    say('      ', body['action'], reply.get('ok'), reply.get('code') or '')

    def text(self, selector):
        found = self.page.locator(selector)
        return re.sub(r'\s*\n\s*', ' / ', found.inner_text().strip()) if found.count() and found.is_visible() else '-'

    def card(self):
        return ' | '.join(self.text(part) for part in ('#ob-headline', '#ob-connect', '#ob-progress', '#ob-note', '#ob-main-message', '#ob-place', '#ob-shield'))

    def lens(self):
        return self.page.evaluate("document.querySelector('#ob-hero')?.dataset.lens")

    def shot(self, name):
        global shots
        shots += 1
        with contextlib.suppress(Exception):
            self.page.screenshot(path=OUT / f'{shots:02d}-{re.sub(r"[^\w.-]+", "-", name)}.png')

    def click(self, selector, pause=.7):
        self.page.locator(selector).click()
        self.page.wait_for_timeout(int(pause * 1000))

    def watch(self, seconds, until=('connected', 'trouble')):
        """Say every change of the card until the round button shows one of these states."""
        last, begun = '', time.time()
        while time.time() - begun < seconds:
            now = self.card()
            if now != last:
                state = self.state
                say('     ', now[:300], '~', *(f'{key}={state.get(key)}' for key in ('restoring', 'returning', 'recovery') if state.get(key)), state.get('session', {}).get('phase'))
                last = now
            if self.lens() in until:
                break
            self.page.wait_for_timeout(300)
        self.page.wait_for_timeout(2500)
        return self.lens(), time.time() - begun

    def open(self):
        self.page.goto(self.app.url)
        self.page.wait_for_timeout(1500)

    def connected(self, name, seconds=300, tries=3, until=('connected', 'trouble')):
        for attempt in range(tries):
            state, took = self.watch(seconds, until)
            if state == 'connected':
                break
            self.shot(f'{name}-not-yet-{attempt + 1}')
            say('       not connected:', self.card()[:300], self.state.get('session', {}).get('code'), self.state.get('auto', {}).get('steps'))
            self.explain()
            if attempt + 1 < tries and self.page.locator('#ob-again').is_visible():
                self.click('#ob-again')
        self.shot(name)
        if state == 'connected' and not self.state.get('session', {}).get('system_proxy'):
            self.explain()
        return check(f'{name}: connected', state == 'connected', f'{took:.1f} s, attempt {attempt + 1}: {self.card()[:260]}')

    def explain(self):
        """What the sites answered: directly, and through the servers that were tried."""
        state, found = self.state, {}
        for node in state.get('nodes', []):
            for row in node.get('checks') or []:
                key = f'{row["site"]}: {row.get("code") or "opens"}'
                found[key] = found.get(key, 0) + 1
        say('       sites through servers', found, '| last checks', state.get('session', {}).get('checks'))
        codes = {}
        for node in state.get('nodes', []):
            code = 'never' if not node.get('last') else node['last'].get('code') or 'works'
            codes[code] = codes.get(code, 0) + 1
        say('       servers', codes)
        say('       events', [(row['code'], row.get('reason')) for row in state.get('events', [])][-8:])

    def off(self):
        begun = time.time()
        self.click('#ob-connect', 0)
        self.watch(40, ('off',))
        say(f'       off after {time.time() - begun:.1f} s')


class Seller(threading.Thread):
    """A bought proxy with a login, on this machine: CONNECT only."""

    def __init__(self):
        super().__init__(daemon=True)
        self.sock = socket.create_server(('127.0.0.1', 0))
        self.port, self.served = self.sock.getsockname()[1], 0

    def run(self):
        while True:
            threading.Thread(target=self.serve, args=self.sock.accept()[:1], daemon=True).start()

    def serve(self, near):
        with contextlib.suppress(OSError, ValueError, IndexError):
            head = b''
            while b'\r\n\r\n' not in head:
                if not (part := near.recv(4096)):
                    return
                head += part
            if b'Basic ' + base64.b64encode(b'buyer:good-pass') not in head:
                near.sendall(b'HTTP/1.1 407 Proxy Authentication Required\r\nProxy-Authenticate: Basic realm="x"\r\nContent-Length: 0\r\n\r\n')
                return near.close()
            host, port = head.split()[1].decode().rsplit(':', 1)
            far = socket.create_connection((host.strip('[]'), int(port)), 15)
            near.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
            self.served += 1

            def pump(source, target):
                with contextlib.suppress(OSError):
                    while part := source.recv(65536):
                        target.sendall(part)
                for end in (source, target):
                    with contextlib.suppress(OSError):
                        end.shutdown(socket.SHUT_RDWR)
            threading.Thread(target=pump, args=(far, near), daemon=True).start()
            pump(near, far)


def stage(name):
    def wrap(work):
        @functools.wraps(work)
        def go(*args):
            say('=====', name)
            try:
                return work(*args)
            except Exception as exc:
                check(f'{name}: the walk itself', False, f'{type(exc).__name__}: {str(exc)[:300]}')
                traceback.print_exc()
        return go
    return wrap


def crashes():
    """The reports of macOS about our programs that have crashed. Nobody sees them on the page."""
    reports = sorted((Path.home() / 'Library/Logs/DiagnosticReports').glob('*orkbench*')) if MAC else []
    for path in reports:
        with contextlib.suppress(OSError, ValueError, KeyError, IndexError):
            text = path.read_text('utf-8')
            shutil.copy(path, OUT)
            row = json.loads(text.partition('\n')[2])
            stack = next(item for item in row['threads'] if item.get('triggered'))['frames'][:14]
            say('       crash of', row['procName'], row.get('exception'), row.get('termination'), row.get('asi'), 'after', row.get('procLaunch'), row.get('captureTime'))
            for frame in stack:
                say('          ', row['usedImages'][frame['imageIndex']].get('name'), frame.get('symbol'), frame.get('sourceFile'), frame.get('sourceLine'))
    check('none of our programs has crashed', not reports, [path.name for path in reports])


def desktop_picture(name):
    """The whole screen, for the icon near the clock."""
    with contextlib.suppress(Exception):
        if MAC:
            run('screencapture', '-x', OUT / f'screen-{re.sub(r"[^\w.-]+", "-", name)}.png')
        elif WIN:
            from PIL import ImageGrab
            ImageGrab.grab().save(OUT / f'screen-{re.sub(r"[^\w.-]+", "-", name)}.png')


# The steps ----------------------------------------------------------------------------

@stage('First start, first question, first connection')
def first(app, page):
    page.open()
    page.shot('first-question')
    check('the first question', page.page.locator('#first-run-unblock').is_visible(), page.text('#first-run')[:160])
    page.click('#first-run-unblock', 1.5)
    page.shot('off')
    check('the settings are untouched before the first press', not difference(BEFORE, system.read()))
    page.click('#ob-connect')
    page.shot('consent')
    page.click('#ob-find-agree', .3)
    if page.connected('first-connection'):
        public(page, 'first connection')
        desktop_picture('connected')


def public(page, name, country=None):
    state, port = system.read(), None
    port = system.port(state)
    session = page.state.get('session', {})
    check(f'{name}: the system proxy points to the application', port and port == session.get('port'), f'system {port}, application {session.get("port")}, {session.get("system_proxy")}')
    found = programs(lambda pair: pair[0] and not at_home(pair) and (country is None or pair[1] == country), name)
    say('       the card says', page.text('#ob-place'), '|', page.text('#ob-shield'), '| programs see', sorted({pair[1] for pair in found.values() if pair[1]}))


@stage('A country')
def country(app, page):
    page.click('#ob-place' if page.page.locator('#ob-place').is_visible() else '#ob-tile-country', 3)
    page.shot('countries')
    row = page.page.locator('#ob-country-lists .ob-line', has_text='Германия').first
    row.click()
    page.page.wait_for_timeout(2500)
    if page.connected('germany', 240, 2):
        public(page, 'Germany', 'DE')


@stage('Disconnect')
def disconnect(app, page):
    page.off()
    page.shot('off-again')
    restored('after "Disconnect" the settings are as before', 15)
    programs(at_home, 'after "Disconnect"')


def paste(page, line):
    door = '#ob-home-own' if page.page.locator('#ob-home-own').is_visible() else '#ob-help-own'
    if not page.page.locator('#ob-text').is_visible():
        page.click(door)
    page.page.locator('#ob-text').fill(line)
    page.click('#ob-add-run', 3)


@stage('An own proxy: dead, wrong password, good')
def own(app, page):
    free = socket.create_server(('127.0.0.1', 0))
    dead = free.getsockname()[1]
    free.close()
    for name, line in (('dead', f'127.0.0.1:{dead}:buyer:good-pass'), ('wrong-password', f'127.0.0.1:{SELLER.port}:buyer:bad-pass')):
        paste(page, line)
        page.page.wait_for_timeout(9000)
        page.shot('own-' + name)
        check(f'a proxy, {name}: said, and nothing is switched on', page.text('#ob-main-message') != '-' and not difference(BEFORE, system.read()), page.text('#ob-main-message'))
    paste(page, f'127.0.0.1:{SELLER.port}:buyer:good-pass')
    if page.connected('own-good', 150, 1):
        check('the corrected proxy has replaced the wrong one', len([node for node in page.state['nodes'] if node['source'] != 'public']) == 1, [node['name'] for node in page.state['nodes'] if node['source'] != 'public'])
        served = SELLER.served
        programs(at_home, 'own proxy')
        check('the programs went through the own proxy', SELLER.served > served, f'{SELLER.served - served} connections')


def family(app, when):
    names = sorted(f'{item.info["name"]}' for item in app.family())
    say(f'       processes {when}:', names)
    return names


@stage('The application is killed while connected')
def killed(app, page):
    family(app, 'while connected')
    heart = app.heart()
    say('       kill', heart.pid, heart.name(), 'started was', app.process.pid)
    heart.kill()
    app.process.wait(20)
    restored('killed: the watcher gives the settings back')
    time.sleep(6)
    left = [name for name in family(app, 'six seconds after the kill')]
    check('killed: nothing of the application stays behind', not left, left)
    programs(at_home, 'after the kill')


@stage('Started again after the kill')
def again(app, page):
    app.start('--no-browser')
    page.open()
    page.shot('after-kill-at-once')
    say('       at once:', page.card()[:300])
    if page.connected('after-kill', 90, 1):
        check('after the restart the system proxy is on again', system.port(system.read()) == page.state['session'].get('port'))
        programs(at_home, 'connected again after the kill')


@stage('A second copy')
def second(app, page):
    code, text, error = run(*app.command, '--no-browser', timeout=60, env=app.env, cwd=ROOT)
    check('a second start leaves at once and names the first', code == 0, f'{code}: {text[-200:]} {error[-200:]}')
    page.page.wait_for_timeout(2500)
    check('the first copy stays connected', page.lens() == 'connected' and system.port(system.read()), page.card()[:160])


def notes(app):
    """What the application has written down for its next start."""
    found = {}
    for name in ('service.json', 'running.json'):
        for path in app.data.rglob(name):
            with contextlib.suppress(OSError, ValueError):
                row = json.loads(path.read_text('utf-8'))
                found[name] = {key: row.get(key) for key in ('resume', 'system_proxy', 'port') if key in row}
    return found


def power_cut(app):
    """Everything of the application ends in one moment, also its watcher."""
    members = app.family()
    for item in members:
        with contextlib.suppress(psutil.Error):
            item.suspend()
    for item in members:
        with contextlib.suppress(psutil.Error):
            item.kill()
    psutil.wait_procs(members, 20)
    app.process.wait(20)
    time.sleep(2)
    say('       written down for the next start', notes(app))


@stage('A power cut: the application and its watcher end together')
def cut(app, page):
    power_cut(app)
    check('after a power cut the settings still point to the closed port (nobody was left to restore them)', system.port(system.read()), difference(BEFORE, system.read()).keys())
    app.start('--no-browser')
    page.open()
    page.shot('after-power-cut-at-once')
    say('       at once:', page.card()[:300])
    # For five seconds the application waits for its watcher, then it restores the settings itself and connects again.
    if page.connected('after-power-cut', 90, 1, ('connected',)):
        programs(at_home, 'connected again after the power cut')
    page.off()
    restored('after the power cut and "Disconnect" the settings are as before', 15)


@stage('Five power cuts, one after the other')
def cuts(app, page):
    if not page.connected('before the cuts', 5, 1, ('connected',)):
        page.click('#ob-connect', .5)
        page.connected('before the cuts, by hand', 90, 1)
    for number in range(1, 6):
        power_cut(app)
        app.start('--no-browser')
        page.open()
        if not page.connected(f'cut {number}', 60, 1, ('connected',)):
            say('       written down now', notes(app))
            page.click('#ob-connect', .5)
            page.connected(f'cut {number}, by hand', 60, 1)
        page.page.wait_for_timeout(number * 900)


@stage('The application quits while connected')
def leave(app, page):
    page.click('#ob-connect', .5)
    if page.connected('before-quit', 90, 1):
        app.quit()
        restored('after "Quit" the settings are as before', 15)
        time.sleep(4)
        left = family(app, 'after the end')
        check('after "Quit" nothing of the application stays behind', not left, left)


def walk(app):
    app.start('--no-browser')
    page = Page(app)
    try:
        first(app, page)
        country(app, page)
        disconnect(app, page)
        own(app, page)
        killed(app, page)
        again(app, page)
        second(app, page)
        cut(app, page)
        if os.environ.get('PWB_CUTS'):
            cuts(app, page)
            page.off()
        leave(app, page)
    finally:
        page.chrome.close()
        for item in app.family():
            with contextlib.suppress(psutil.Error):
                item.kill()


@stage('Installed on Windows, and removed after a power cut')
def installed(setup):
    target = Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'Proxy Workbench test'
    code, _, error = run(setup, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', f'/DIR={target}', timeout=300)
    program = target / 'proxy-workbench-gui.exe'
    if not check('the installer', code == 0 and program.is_file(), f'{code} {error[-200:]} {sorted(path.name for path in target.glob("*"))}'):
        return
    app = App([program], Path(os.environ['LOCALAPPDATA']) / 'proxy-workbench')
    app.start('--no-browser')
    page = Page(app)
    try:
        first(app, page)
        disconnect(app, page)
        own(app, page)
        killed(app, page)
        again(app, page)
        family(app, 'of the installed application')
        power_cut(app)
        check('after the power cut the settings point to the closed port', system.port(system.read()))
        begun = time.time()
        code, text, error = run(target / 'unins000.exe', '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', timeout=300)
        while program.exists() and time.time() - begun < 120:       # It goes on in a copy of itself.
            time.sleep(.5)
        check('the uninstaller removes the program', code == 0 and not program.exists(), f'{code}, {time.time() - begun:.1f} s, left: {sorted(path.name for path in target.glob("*")) if target.exists() else []}')
        restored('after the uninstaller the settings are as before', 20)
        programs(at_home, 'after the uninstaller')
    finally:
        page.chrome.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--setup', type=Path, help='the Windows installer: walk with the installed application')
    parser.add_argument('--image', type=Path, help='the Linux AppImage: walk with it')
    args = parser.parse_args()
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        parser.error('This changes the proxy settings of the user. Only for disposable GitHub machines.')
    OUT = args.out.resolve()
    OUT.mkdir(parents=True, exist_ok=True)
    system = (Windows if WIN else Mac if MAC else Linux)()
    BEFORE, SELLER = system.read(), Seller()
    SELLER.start()
    say('settings before', json.dumps(BEFORE, default=str)[:900])
    with sync_playwright() as playwright:
        HOME = direct()
        say('without the application', shown(HOME))
        programs(at_home, 'before the application')
        if args.setup:
            installed(args.setup)
        elif args.image:
            image = Path.home() / 'Applications' / args.image.name
            image.parent.mkdir(exist_ok=True)
            shutil.copyfile(args.image, image)
            image.chmod(0o755)
            walk(App([image], image.with_name(image.name + '.profile') / 'data'))
        else:
            say('sites as the application sees them without a server:', run(sys.executable, '-c', SITES, cwd=ROOT, env={**os.environ, 'PYTHONPATH': str(ROOT)}))
            data = OUT.parent / 'newcomer-data'
            walk(App([sys.executable, '-m', 'proxy_workbench'], data, dict(PROXY_WORKBENCH_DATA=str(data))))
    restored('at the very end the settings are as before', 5)
    crashes()
    bad = [row for row in checks if not row['ok']]
    (OUT / 'checks.json').write_text(json.dumps(checks, ensure_ascii=False, indent=1), 'utf-8')
    say(f'===== {len(checks) - len(bad)} good, {len(bad)} bad')
    for row in bad:
        say('BAD', row['name'], '|', row['detail'][:300])
    for source in (OUT.parent / 'newcomer-data').glob('*.log'):
        shutil.copy(source, OUT)
    sys.stdout.flush()
    os._exit(1 if bad else 0)
