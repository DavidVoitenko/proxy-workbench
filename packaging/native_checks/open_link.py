#!/usr/bin/env python3
"""A click on a server link, on a disposable machine: the system hands it to the program, and the program only asks.

    python packaging/native_checks/open_link.py [--app 'dist/Proxy Workbench.app' | --program dist/proxy-workbench-gui.exe]

Without a name the program of this folder is started with this Python. Checked are: nothing is registered before the switch is
turned on, a link then reaches the running program and also starts one that does not run, nothing is saved before the answer, no
journal repeats the link, and the entry is gone afterwards. The link leads nowhere, and nothing connects. Changes the entries of
the account, so it refuses to run outside GitHub Actions.
"""
from __future__ import annotations

import argparse
import contextlib
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from proxy_workbench.desktop import host as desktop, link_handler  # noqa: E402

SECRET = '11111111-2222-4333-8444-5555555555'
WINDOWS, MAC = sys.platform == 'win32', sys.platform == 'darwin'


def link(number):
    return f'vless://{SECRET}{number:02}@192.0.2.{number}:443?security=tls&sni=a.example&type=ws&path=%2Fa%20b#Server%20{number}'


def require(ok, message):
    if not ok:
        raise SystemExit(f'FAIL  {message}')


def wait(what, message, seconds=90):
    end = time.monotonic() + seconds
    while True:
        try:
            if found := what():
                return found
        except (OSError, ValueError, KeyError, http.client.HTTPException):
            pass
        require(time.monotonic() < end, message)
        time.sleep(.5)


def click(text):
    """What a browser or a chat does with a link of another kind."""
    if WINDOWS:
        try:
            os.startfile(text)
        except OSError as exc:              # "No application is associated with the specified file."
            return f'refused: {exc.winerror}'
        return 'handed over'
    command = ['/usr/bin/open', text] if MAC else ['gio', 'open', text]
    # A program that this click starts keeps the output open as long as it runs, so a pipe would never end.
    with tempfile.TemporaryFile('w+') as said:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=said, stderr=subprocess.STDOUT, timeout=60)
        said.seek(0)
        return 'handed over' if not done.returncode else f'refused: {said.read().strip()[-60:]}'


class Program:
    def __init__(self, layout, command, environment, bundle=None):
        self.layout, self.command, self.environment, self.session, self.bundle = layout, command, environment, None, bundle

    def start(self, by_system=True):
        """`by_system`: as from the Finder. Otherwise as the login item of macOS does it, which the system does not count."""
        options = ['--no-browser', '--no-gateway', '--no-api', '--no-tray']
        command = [*self.command, *options]
        if not by_system:
            command.append('--background')
        if self.bundle and by_system:
            command = ['/usr/bin/open', '--env', 'PROXY_WORKBENCH_UPDATES=off', '--env', 'PROXY_WORKBENCH_LANG=en', str(self.bundle),
                       '--args', *options]
        subprocess.Popen(command, env=self.environment, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        self.reached()

    def reached(self):
        """Wait for the page of whichever copy runs now."""
        def up():
            running = desktop.read_instance(self.layout)
            if running is None or not running.url:
                return None
            self.address, self.session = urlsplit(running.url).netloc, None
            return self.ask('state')['ok'] and running
        return wait(up, 'the program does not come up', 180)

    def stop(self):
        running = desktop.read_instance(self.layout)
        if running is not None:
            desktop.control_request(running.control, running.token, dict(action='quit', reason='command'))
            wait(lambda: desktop.read_instance(self.layout) is None, 'the program does not end', 90)
            time.sleep(2)

    def send(self, path, body):
        peer = http.client.HTTPConnection(self.address, timeout=30)
        headers = {'Content-Type': 'application/json', 'Origin': f'http://{self.address}', 'X-Workbench-Request': 'gui',
                   'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'same-origin', 'Sec-Fetch-Dest': 'empty'}
        if self.session:
            headers['X-Workbench-Session'] = self.session
        try:
            peer.request('POST', path, json.dumps(body), headers)
            return json.loads(peer.getresponse().read())
        finally:
            peer.close()

    def ask(self, action, **fields):
        self.session = self.session or self.send('/api/session', {})['session']
        return self.send('/api/unblock', dict(action=action, **fields))

    def waiting(self):
        return self.ask('state')['tools']['links']['waiting']

    def saved(self):
        return [item['server'] for item in self.ask('state')['nodes']]


def traces(folder):
    """Files outside the list of servers that repeat the link."""
    found = []
    for path in folder.rglob('*'):
        if path.is_file() and path.name not in ('nodes.json', 'nodes.json.bak'):
            try:
                if SECRET.encode() in path.read_bytes():
                    found.append(path.name)
            except OSError:
                pass
    return found


def dock(layout, bundle):
    """Whether (a second opening, Quit) reach the program. With the icon in the menu bar macOS sends them to the icon."""
    def within(what, seconds=15):
        end = time.monotonic() + seconds
        while not (found := what()) and time.monotonic() < end:
            time.sleep(.5)
        return bool(found)
    before = reopened(layout)
    subprocess.run(['/usr/bin/open', str(bundle)], check=True, timeout=60)
    again = within(lambda: reopened(layout) > before)
    with contextlib.suppress(subprocess.TimeoutExpired):
        subprocess.run(['/usr/bin/osascript', '-e', 'tell application id "org.proxyworkbench.app" to quit'], capture_output=True, timeout=30)
    return again, within(lambda: desktop.read_instance(layout) is None)


def reopened(layout):
    journal = desktop.journal_path(layout)
    return journal.read_text('utf-8', 'replace').count('instance.reopened') if journal.is_file() else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', type=Path)
    parser.add_argument('--program', type=Path)
    args = parser.parse_args()
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('This check changes which program opens links. It runs only on a machine of GitHub.')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        home = Path(name).resolve()
        if sys.platform == 'linux':
            os.environ.update(HOME=str(home), XDG_DATA_HOME=str(home / 'share'), XDG_CONFIG_HOME=str(home / 'config'))
            page = home / 'browser'
            page.write_text(f'#!/bin/sh\necho "$1" >> {home}/pages\n')
            page.chmod(0o755)
            os.environ['BROWSER'] = str(page)
        # The same folder for the copy that the system starts on its own: on macOS it gets no environment of ours.
        if not MAC:
            os.environ.update({desktop.DATA_ENV: str(home / 'data'), desktop.LOGS_ENV: str(home / 'logs'),
                               desktop.CACHE_ENV: str(home / 'cache')})
        # A real page would open and take the link before this check can ask about it.
        if WINDOWS:
            os.environ['BROWSER'] = 'C:/Windows/System32/where.exe'
        if MAC:
            for name, value in (('BROWSER', '/usr/bin/true'), ('PROXY_WORKBENCH_UPDATES', 'off')):
                subprocess.run(['launchctl', 'setenv', name, value], check=True, timeout=30)
                os.environ[name] = value
        environment = dict(os.environ, PROXY_WORKBENCH_UPDATES='off', PROXY_WORKBENCH_LANG='en', PYTHONUTF8='1')
        os.environ['PROXY_WORKBENCH_UPDATES'] = 'off'
        if args.app:
            bundle = args.app.resolve()
            command = [str(bundle / 'Contents' / 'MacOS' / 'Proxy Workbench')]
            layout = desktop.resolve_layout(frozen_=True, executable=command[0])
        else:
            command = [str(args.program.resolve())] if args.program else [sys.executable, str(ROOT / 'proxy_workbench' / 'desktop.py')]
            command += ['--data', str(home / 'data')]
            layout = desktop.resolve_layout()
        program = Program(layout, command, environment, args.app and args.app.resolve())
        try:
            run(program, home, layout)
        finally:
            try:
                program.ask('links.turn', on=False)
                program.stop()
            except (SystemExit, OSError, AttributeError, KeyError):
                pass


def run(program, home, layout):
    program.start()
    now = program.ask('links.status')
    require(now['ok'] and now['supported'] and not now['on'], f'a new program has links on: {now}')
    print('ok    nothing is registered at first; other programs:', now['other'] or 'none', flush=True)
    said = click(link(1))
    time.sleep(6)
    require(program.waiting() is None and not program.saved(), 'a link came in before the switch was on')
    print(f'ok    a click before the switch ({said}) brings nothing', flush=True)

    now = program.ask('links.turn', on=True)
    require(now.get('on') is True, f'the switch does not turn on: {now}')
    said = click(link(2))
    wait(program.waiting, f'the link did not arrive ({said})', 60)
    require(not program.saved(), 'a server was saved without a question')
    shown = program.ask('link.preview')
    require(shown['ok'] and shown['servers'][0]['address'] == '192.0.2.2:443' and shown['servers'][0]['name'] == 'Server 2', f'{shown}')
    require(SECRET not in json.dumps(shown) and not program.saved(), 'the question holds the account of the server')
    print('ok    a click reaches the running program, which shows the server and has saved nothing', flush=True)
    program.ask('link.cancel', confirm=shown['confirm'])
    require(not program.saved(), 'a refused server was saved')
    click(link(3))
    wait(program.waiting, 'the second link did not arrive', 60)
    shown = program.ask('link.preview')
    require(program.ask('link.add', confirm=shown['confirm'])['added'] == 1 and program.saved() == ['192.0.2.3'], 'the chosen server was not saved')
    state = program.ask('state')
    require(state['session']['phase'] == 'stopped', f'the program connects by itself: {state["session"]["phase"]}')
    print('ok    the answer "Add only" saves it, and nothing connects', flush=True)

    program.stop()
    pages = home / 'pages'                      # Only on Linux a little script stands in for the browser.
    before = pages.read_text().count('\n') if sys.platform == 'linux' else 0
    said = click(link(4))
    program.reached()
    wait(program.waiting, f'the program was started without the link ({said})', 60)
    if sys.platform == 'linux':
        page = wait(lambda: pages.read_text().split('\n')[before:-1], 'no page was opened')[0]
        require(page.endswith('?ob=open-link#unblock'), f'the first page does not ask: {page}')
    require(program.ask('link.preview')['servers'][0]['address'] == '192.0.2.4:443', 'another link')
    require(program.saved() == ['192.0.2.3'], 'a server was saved without a question')
    click(link(7))
    wait(program.waiting, 'after such a start the next click is lost', 60)
    require(program.ask('link.preview')['servers'][0]['address'] == '192.0.2.7:443', 'another link')
    print('ok    a click starts a program that does not run, with the same question, and the next click arrives too', flush=True)
    if MAC:
        clicked = dock(layout, program.bundle)
        program.stop()
        subprocess.run(['/usr/bin/open', str(program.bundle)], check=True, timeout=60)
        program.reached()
        time.sleep(5)
        usual = dock(layout, program.bundle)
        require(clicked == usual, f'the Dock acts differently: after a click {clicked}, after a usual start {usual}')
        print(f'ok    after a start by a click the Dock acts as after a usual one: opened again {usual[0]}, Quit {usual[1]}', flush=True)

    if MAC:
        program.stop()
        program.start(by_system=False)
        click(link(6))
        wait(program.waiting, 'the link did not reach a program that the login item has started', 60)
        require(program.ask('link.preview')['servers'][0]['address'] == '192.0.2.6:443', 'another link')
        wait(lambda: subprocess.run(['/usr/bin/pgrep', '-x', 'server-links'], capture_output=True).returncode, 'the small program stays', 30)
        print('ok    a click also reaches a program that macOS has not started itself, and the small program has ended', flush=True)

    now = program.ask('links.turn', on=False)
    require(now.get('on') is False, f'the switch does not turn off: {now}')
    require(link_handler.left_over(layout) == [], 'an entry has stayed')
    if MAC:
        require(not link_handler._macos_paths(layout)[0].parent.exists(), 'the small program has stayed')
        require(link_handler.LINKS_ID not in {link_handler._macos_opener(name) for name in link_handler.SCHEMES}, 'macOS still knows it')
    if sys.platform == 'linux':
        entry, chosen = link_handler._linux_paths()
        require(not entry.exists() and link_handler.DESKTOP_NAME not in chosen.read_text(), 'an entry has stayed')
    if WINDOWS:
        require(not [*link_handler._windows_ours()], 'an entry has stayed in the registry')
    said = click(link(5))
    time.sleep(6)
    require(program.waiting() is None, 'a link came in after the switch was off')
    print(f'ok    after the switch is off nothing is registered, and a click ({said}) brings nothing', flush=True)
    folders = {home, layout.data, layout.logs}
    found = sorted({name for folder in folders if folder.is_dir() for name in traces(folder)})
    require(not found, f'these files repeat a link: {found}')
    print('ok    no journal and no other file repeats a link', flush=True)


if __name__ == '__main__':
    main()
