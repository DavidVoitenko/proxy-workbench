"""A person who has had enough: everything of the application leaves a disposable GitHub machine, for real.

    python packaging/newcomer/leave.py --out DIR [--setup INSTALLER]

The system proxy, the encrypted DNS, the start with the computer and a saved password are switched on first. Then the page
"Remove everything from this computer", the command line, and on Windows the uninstaller with and without a question take them
away, and after each the traces are compared with those from before the first start. See walk.py for the rest.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

import psutil
from playwright.sync_api import sync_playwright

import walk as w
from walk import MAC, WIN, check, run, say

HOME = Path.home()
OURS = re.compile(r'proxy.?workbench', re.I)
UNINSTALL = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6C0B2F1E-6C3B-4E3E-9E2B-7C7B1D0E5A21}_is1'
#: A made-up access key. It goes into the password store of this machine and nowhere else.
TOKEN = 'imitated-' + 'k' * 55


def tool(*command):
    """What a program of the system says. Not every machine has every program."""
    try:
        return run(*command)[1]
    except (OSError, subprocess.SubprocessError) as exc:
        return type(exc).__name__


def powershell(text):
    return run('powershell.exe', '-NoProfile', '-Command', text, timeout=90)[1]


def ours_in_home():
    """Files and folders of the application anywhere in the home folder, without this checkout and the results."""
    found, skip = [], {w.ROOT.resolve(), w.ROOT.parent.resolve(), w.OUT.parent.resolve()}
    for folder, names, files in os.walk(HOME):
        here = Path(folder)
        names[:] = [name for name in names if (here / name).resolve() not in skip and name not in ('DiagnosticReports', 'CrashReporter', 'hostedtoolcache', 'node_modules', '.cache', 'Containers', '.rustup', '.nuget')]
        for name in [*names, *files]:
            if OURS.search(name):
                found.append(str(here / name).replace(str(HOME), '~'))
        names[:] = [name for name in names if not OURS.search(name)]
    return sorted(found)


def traces():
    """Everything that the application can leave behind, read with the tools of the system."""
    found = dict(proxy=w.system.read(), files=ours_in_home())
    if WIN:
        import winreg
        run_key = {}
        with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Run') as key:
            for index in range(winreg.QueryInfoKey(key)[1]):
                name, value, _ = winreg.EnumValue(key, index)
                run_key[name] = value
        found['login'] = run_key
        found['dns'] = powershell("Get-DnsClientServerAddress | Sort-Object InterfaceIndex,AddressFamily | ForEach-Object { \"$($_.InterfaceAlias) $($_.AddressFamily) $($_.ServerAddresses -join ',')\" }").splitlines()
        found['dns over https'] = powershell("Get-DnsClientDohServerAddress | Where-Object { $_.AutoUpgrade } | ForEach-Object { \"$($_.ServerAddress) $($_.DohTemplate)\" }; "
                                              "Get-ChildItem 'HKLM:\\System\\CurrentControlSet\\Services\\Dnscache\\InterfaceSpecificParameters' -Recurse -ErrorAction SilentlyContinue | ForEach-Object { $_.Name }").splitlines()
        found['passwords'] = [line.strip() for line in tool('cmdkey', '/list').splitlines() if OURS.search(line)]
        found['shortcuts'] = [str(path) for root in ('Desktop', 'AppData/Roaming/Microsoft/Windows/Start Menu') for path in (HOME / root).rglob('*Proxy Workbench*')]
        path = ''
        with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as key:
            path = winreg.QueryValueEx(key, 'Path')[0]
        found['path'] = path
        listed = True
        try:
            winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL).Close()
        except FileNotFoundError:
            listed = False
        found['listed'] = listed
    elif MAC:
        found['login'] = sorted(path.name for path in (HOME / 'Library/LaunchAgents').glob('*')) if (HOME / 'Library/LaunchAgents').exists() else []
        services = [line.lstrip('*') for line in run('networksetup', '-listallnetworkservices')[1].splitlines()[1:]]
        found['dns'] = {name: run('networksetup', '-getdnsservers', name)[1] for name in services}
        found['dns over https'] = [line for line in tool('profiles', 'list').splitlines() if OURS.search(line)]
        found['passwords'] = run('security', 'find-generic-password', '-s', 'proxy-workbench.cloud')[0] == 0
    else:
        folder = HOME / '.config/autostart'
        found['login'] = sorted(path.name for path in folder.glob('*')) if folder.exists() else []
        found['dns'] = [line.strip() for line in tool('resolvectl', 'status').splitlines() if 'DNS' in line and 'Current' not in line]
        found['dns over https'] = sorted(str(path) for path in Path('/etc/systemd/resolved.conf.d').glob('*')) if Path('/etc/systemd/resolved.conf.d').exists() else []
        found['connections'] = sorted(tool('nmcli', '-t', '-f', 'NAME', 'connection').splitlines())
    return found


SETTINGS = ('proxy', 'login', 'dns', 'dns over https')


def same(name, before, now, keys):
    rest = {key: (before.get(key), now.get(key)) for key in keys if before.get(key) != now.get(key)}
    return check(name, not rest, 'the same' if not rest else json.dumps(rest, ensure_ascii=False, default=str)[:900])


class Page(w.Page):
    def ask(self, action, **more):
        """One action of the page's own programming interface, and the end of its job."""
        return self.page.evaluate('''async payload => {
            const reply = await api('/api/unblock', payload, {timeoutMs: 200000});
            if (!reply.job) return reply;
            for (let turn = 0; turn < 400; turn++) {
              await new Promise(done => setTimeout(done, 500));
              const row = (await api('/api/unblock', {action: 'state'})).jobs.find(item => item.id === reply.job);
              if (row && row.state !== 'running') return {...row, ...row.result, ok: row.state === 'done'};
            }
            return {state: 'endless'};
          }''', dict(action=action, **more))


def switch_on(app, name):
    """A connected person with everything switched on. Returns the page and the traces of that."""
    if not app.start('--no-browser'):
        return None, None
    page = Page(app)
    page.open()
    page.click('#first-run-unblock', 1.5)
    w.paste(page, f'127.0.0.1:{w.SELLER.port}:buyer:good-pass')
    if not page.connected(f'{name}: connected', 180, 1):
        return None, None
    link = page.page.locator('#ob-tip-autostart')
    if link.is_visible():
        link.click()
        page.page.wait_for_timeout(2500)
    say('       start with the computer:', page.text('#ob-tip')[:200])
    with contextlib.suppress(Exception):
        say('       a password:', page.ask('cloud.save_token', provider='hetzner', token=TOKEN))
    try:
        begun = time.time()
        plan = page.ask('dns.preview')
        say(f'       encrypted DNS, looked for {time.time() - begun:.1f} s:', {key: plan.get(key) for key in ('ok', 'code', 'reason', 'method', 'choice', 'commands')})
        if plan.get('confirm'):
            say('       encrypted DNS:', page.ask('dns.apply', confirm=plan['confirm']))
            if WIN:                             # The machine lets the application change it without a question.
                check(f'{name}: the encrypted DNS is on', traces()['dns'] != CLEAN['dns'], traces()['dns'])
                w.programs(w.at_home, f'{name}, with the encrypted DNS')
    except Exception as exc:
        say('       encrypted DNS:', type(exc).__name__, str(exc)[:300])
    page.page.wait_for_timeout(2500)
    now = traces()
    changed = {key: (CLEAN.get(key), now.get(key)) for key in now if now.get(key) != CLEAN.get(key)}
    say('       switched on:', json.dumps(changed, ensure_ascii=False, default=str)[:2500])
    for key in SETTINGS[:2] + (('passwords',) if WIN or MAC else ()):
        check(f'{name}: there is something to take away: {key}', key in changed)
    say('       changed as well:', [key for key in changed if key not in SETTINGS])
    return page, now


@w.stage('"Remove everything from this computer" on the page')
def by_the_page(app):
    page, _ = switch_on(app, 'the page')
    if page is None:
        return
    page.page.goto(app.url + '#unblock')
    page.page.wait_for_timeout(1500)
    page.page.locator('#ob-panel [data-ob-open], #page-unblock [data-ob-open="undo"]').first.wait_for(state='attached')
    page.page.evaluate("document.querySelector('[data-ob-open=\"undo\"]').click()")
    begun = time.time()
    page.page.wait_for_timeout(600)
    early = page.page.locator('#ob-undo-run')
    pressed = early.is_enabled()
    if pressed:                                 # A person does not wait for the page to finish looking.
        early.click()
    page.page.wait_for_timeout(1500)
    working = 'Возвращаем' in page.text('#ob-undo-steps') or page.page.locator('#ob-undo-steps li.ob-is-working, #ob-undo-steps li.ob-is-done').count() > 0
    check('a press while the page still looks is not lost', not pressed or working, f'button on {pressed}, {page.text("#ob-undo-steps")[:200]}')
    while 'Сейчас' not in page.text('#ob-undo-steps') and page.text('#ob-undo-end') in ('-', '') and time.time() - begun < 60:
        page.page.wait_for_timeout(300)
    say(f'       steps after {time.time() - begun:.1f} s:', page.text('#ob-undo-steps')[:500])
    page.shot('remove-everything')
    if page.text('#ob-undo-end') in ('-', '') and early.is_enabled():
        page.click('#ob-undo-run', 1)
    begun = time.time()
    while page.text('#ob-undo-end') in ('-', '') and time.time() - begun < 180:
        page.page.wait_for_timeout(500)
    say(f'       after {time.time() - begun:.1f} s:', page.text('#ob-undo-steps')[:700], '|', page.text('#ob-undo-end'), '|', page.text('#ob-undo-message'))
    page.shot('put-back')
    ticks = page.page.locator('#ob-undo-steps li.ob-is-done').count()
    check('every step has its tick', ticks == page.page.locator('#ob-undo-steps li').count(), ticks)
    same('after "Put everything back" the settings of the computer are as before', CLEAN, traces(), SETTINGS)
    say('       what goes:', page.text('#ob-undo-facts'), [item.strip() for item in page.page.locator('#ob-undo-list li').all_text_contents()])
    page.page.locator('#ob-undo-agree').check()
    page.click('#ob-undo-erase', 1)
    title = page.page.locator('.ob-bye h2')
    begun = time.time()
    while time.time() - begun < 160 and not page.page.locator('.ob-bye').evaluate_all("rows => rows.some(row => row.children[1]?.children.length)"):
        page.page.wait_for_timeout(500)
    page.shot('gone')
    say(f'       the last words after {time.time() - begun:.1f} s:', page.text('.ob-bye')[:900])
    check('the page says that everything is gone', page.page.locator('.ob-bye.ob-good').count() == 1, title.inner_text() if title.count() else '-')
    page.chrome.close()
    ended(app, 'the page')
    now = traces()
    same('after "Delete everything" no trace is left', dict(CLEAN, files=now['files'] if PROGRAM else CLEAN['files']), now, [key for key in CLEAN if key not in ('listed', 'shortcuts', 'path')])
    left = [item for item in now['files'] if item not in CLEAN['files'] and item not in PROGRAM]
    check('after "Delete everything" no file is left', not left, left)


def ended(app, name):
    begun = time.time()
    while (left := app.family()) and time.time() - begun < 40:
        time.sleep(.3)
    check(f'{name}: the application has ended', not left, [' '.join(item.cmdline())[-160:] for item in left])


@w.stage('The command line, after a power cut')
def by_the_command_line(app):
    page, _ = switch_on(app, 'the command')
    if page is None:
        return
    page.chrome.close()
    w.power_cut(app)
    code, text, error = run(*COMMAND_LINE, 'unblock', 'undo', '--yes', timeout=200, env=app.env, cwd=w.ROOT)
    check('undo --yes', code == 0, f'{code}: {text[-600:]} {error[-300:]}')
    same('after "undo" the settings of the computer are as before', CLEAN, traces(), SETTINGS)
    check('after "undo" the data is still there', app.data.exists(), app.data)
    code, text, error = run(*COMMAND_LINE, 'unblock', 'undo', '--everything', '--yes', timeout=200, env=app.env, cwd=w.ROOT)
    check('undo --everything --yes', code == 0, f'{code}: {text[-900:]} {error[-300:]}')
    now = traces()
    left = [item for item in now['files'] if item not in CLEAN['files'] and item not in PROGRAM]
    check('after "undo --everything" no file is left', not left and not app.data.exists(), left)
    same('after "undo --everything" no trace is left', CLEAN, now, [key for key in CLEAN if key not in ('files', 'listed', 'shortcuts', 'path')])


# Windows: the installer and its uninstaller ------------------------------------------

def install(target):
    code, _, error = run(SETUP, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/TASKS=addtopath,desktopicon', f'/DIR={target}', timeout=300)
    return check('the installer', code == 0 and (target / 'proxy-workbench-gui.exe').is_file(), f'{code} {error[-200:]}')


class Answers(threading.Thread):
    """Presses the buttons of the uninstaller as a person does, and writes down what it has asked."""

    def __init__(self):
        super().__init__(daemon=True)
        self.asked, self.over = [], False

    def run(self):
        import ctypes as c
        from ctypes import wintypes as t
        user = c.WinDLL('user32')
        user.PostMessageW.argtypes = [t.HWND, t.UINT, t.WPARAM, t.LPARAM]
        kind = c.WINFUNCTYPE(t.BOOL, t.HWND, t.LPARAM)

        def text(window):
            buffer = c.create_unicode_buffer(2048)
            user.GetWindowTextW(t.HWND(window), buffer, 2048)
            return buffer.value
        while not self.over:
            windows = []
            user.EnumWindows(kind(lambda window, _: windows.append(window) or True), 0)
            for window in windows:
                name = c.create_unicode_buffer(64)
                user.GetClassNameW(t.HWND(window), name, 64)
                if name.value != '#32770' or not user.IsWindowVisible(t.HWND(window)) or 'ninstall' not in text(window):
                    continue
                parts = []
                user.EnumChildWindows(t.HWND(window), kind(lambda child, _: parts.append((child, text(child))) or True), 0)
                words = ' / '.join(part for _, part in parts if part)
                self.asked.append(words or text(window))
                say('       the uninstaller asks:', words[:400])
                yes = user.GetDlgItem(t.HWND(window), 6)
                user.PostMessageW(window, 0x0111, 6 if yes else 1, 0)       # Yes, or OK where there is no question.
                if not yes and not user.GetDlgItem(t.HWND(window), 1):
                    user.PostMessageW(window, 0x0100, 0x0D, 0)
                time.sleep(1.5)
            time.sleep(.4)


def uninstall(target, *flags):
    begun = time.time()
    code, _, _ = run(target / 'unins000.exe', *flags, timeout=400)
    while (target / 'proxy-workbench-gui.exe').exists() and time.time() - begun < 200:
        time.sleep(.5)
    time.sleep(3)
    return code, time.time() - begun


@w.stage('The uninstaller asks, and a person answers "Yes, everything"')
def with_a_question(app, target):
    page, _ = switch_on(app, 'the uninstaller')
    if page is None:
        return
    page.chrome.close()
    answers = Answers()
    answers.start()
    code, took = uninstall(target)
    w.desktop_picture('uninstaller')
    answers.over = True
    check('the uninstaller has asked about the data', any('saved passwords' in words for words in answers.asked), answers.asked)
    check('the uninstaller could put everything back', not any('could not be put back' in words for words in answers.asked), answers.asked[-1:])
    check('the program is gone', code == 0 and not target.exists(), f'{code}, {took:.1f} s, {sorted(path.name for path in target.glob("*")) if target.exists() else []}')
    ended(app, 'the uninstaller')
    same('after the uninstaller and a yes no trace is left', CLEAN, traces(), list(CLEAN))


@w.stage('The silent uninstaller keeps the data and puts the settings back')
def in_silence(app, target):
    page, _ = switch_on(app, 'the silent uninstaller')
    if page is None:
        return
    page.chrome.close()
    code, took = uninstall(target, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')
    check('silent: the program is gone', code == 0 and not target.exists(), f'{code}, {took:.1f} s')
    ended(app, 'the silent uninstaller')
    now = traces()
    same('silent: the settings of the computer are as before', CLEAN, now, [*SETTINGS, 'shortcuts', 'path', 'listed'])
    check('silent: the data is kept', (app.data / 'unblock').exists(), sorted(path.name for path in app.data.glob('*'))[:20] if app.data.exists() else 'gone')
    check('silent: the password is kept', now.get('passwords') != CLEAN.get('passwords'), now.get('passwords'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--setup', type=Path)
    args = parser.parse_args()
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        parser.error('This changes the settings of the user and deletes files. Only for disposable GitHub machines.')
    w.OUT = args.out.resolve()
    w.OUT.mkdir(parents=True, exist_ok=True)
    w.system = (w.Windows if WIN else w.Mac if MAC else w.Linux)()
    w.BEFORE, w.SELLER = w.system.read(), w.Seller()
    w.SELLER.start()
    CLEAN, SETUP, PROGRAM = traces(), args.setup, []
    say('before the first start', json.dumps(CLEAN, ensure_ascii=False, default=str)[:2500])
    with sync_playwright() as playwright:
        w.playwright, w.HOME = playwright, w.direct()
        if WIN:
            target = Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'Proxy Workbench'
            COMMAND_LINE = [target / 'proxy-workbench-cli.exe']
            for number, story in enumerate((by_the_page, with_a_question, in_silence)):
                if not install(target):
                    break
                app = w.App([target / 'proxy-workbench-gui.exe'], Path(os.environ['LOCALAPPDATA']) / 'proxy-workbench')
                if story is by_the_page:
                    PROGRAM = [item for item in ours_in_home() if item not in CLEAN['files']]
                    say('       the program itself', PROGRAM)
                    story(app)
                    uninstall(target, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')
                    same('the page and then the uninstaller: no trace is left', CLEAN, traces(), list(CLEAN))
                    PROGRAM = []
                else:
                    story(app, target)
        else:
            data = Path.home() / ('Library/Application Support/proxy-workbench' if MAC else '.local/share/proxy-workbench')
            COMMAND_LINE = [sys.executable, '-m', 'proxy_workbench']
            code, text, _ = run(*COMMAND_LINE, '--print-paths', cwd=w.ROOT)
            say('       folders', text[:600])
            with contextlib.suppress(Exception):
                data = Path(json.loads(text)['layout']['data'])
            for story in (by_the_page, by_the_command_line):
                story(w.App(COMMAND_LINE, data))
    w.crashes()
    bad = [row for row in w.checks if not row['ok']]
    (w.OUT / 'checks.json').write_text(json.dumps(w.checks, ensure_ascii=False, indent=1), 'utf-8')
    say(f'===== {len(w.checks) - len(bad)} good, {len(bad)} bad')
    for row in bad:
        say('BAD', row['name'], '|', row['detail'][:500])
    sys.stdout.flush()
    os._exit(1 if bad else 0)
