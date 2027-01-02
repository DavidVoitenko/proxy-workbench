"""Fixed browser locations, native local selection and a disposable profile."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from proxy_workbench.base.i18n import tr


NAMES = {'chrome': 'Google Chrome', 'chromium': 'Chromium', 'edge': 'Microsoft Edge'}
NOTICE = tr(
    'Временный профиль. Браузер может игнорировать параметры прокси. '
    'Маршрутизация через шлюз не гарантируется.',
    'Temporary profile. The browser may ignore proxy settings. '
    'Routing through the gateway is not guaranteed.')
PORT = tr('Порт HTTP-шлюза на 127.0.0.1', 'HTTP gateway port on 127.0.0.1')
LAUNCH = tr('Запустить через шлюз', 'Launch through gateway')
CANCEL = tr('Отмена', 'Cancel')


def _locations():
    # Never resolve a browser from PATH, a file picker or an argument.
    if sys.platform == 'darwin':
        for key, name in NAMES.items():
            yield key, Path('/Applications') / f'{name}.app' / 'Contents/MacOS' / name
    elif sys.platform == 'win32':
        for var in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
            root = Path(os.environ.get(var, ''))
            if root.is_absolute() and len(root.drive) == 2:
                yield 'chrome', root / 'Google/Chrome/Application/chrome.exe'
                yield 'chromium', root / 'Chromium/Application/chrome.exe'
                yield 'edge', root / 'Microsoft/Edge/Application/msedge.exe'
    elif sys.platform.startswith('linux'):
        for key, binary in (('chrome', 'google-chrome-stable'), ('chrome', 'google-chrome'),
                            ('chromium', 'chromium'), ('chromium', 'chromium-browser'),
                            ('edge', 'microsoft-edge-stable'), ('edge', 'microsoft-edge')):
            yield key, Path('/usr/bin') / binary


def installed():
    found = {}
    for key, path in _locations():
        if key not in found and path.is_file() and os.access(path, os.X_OK):
            found[key] = str(path)
    return found


# Pass labels as data. Return only the selected label and the typed port.
_MAC_CHOOSE = """on run argv
    set choices to items 6 thru -1 of argv
    try
        set picked to choose from list choices with title "Proxy Workbench" with prompt (item 1 of argv) cancel button name (item 2 of argv)
        if picked is false then return ""
        set browserName to item 1 of picked
        set promptText to browserName & return & (item 3 of argv)
        set reply to display dialog promptText default answer (item 4 of argv) with title "Proxy Workbench" buttons {item 2 of argv, item 5 of argv} default button 2 cancel button 1
        return browserName & linefeed & (text returned of reply)
    on error number -128
        return ""
    end try
end run"""


def choose(found, port):
    """Return a browser key and raw port for validation, or None on cancel."""
    labels = {NAMES[key]: key for key in found}
    if sys.platform == 'darwin':
        result = subprocess.run(
            ['/usr/bin/osascript', '-e', _MAC_CHOOSE, NOTICE, CANCEL, PORT, port, LAUNCH, *labels],
            env={}, shell=False, stdin=subprocess.DEVNULL, capture_output=True, encoding='utf-8')
        if result.returncode:
            raise OSError()
        answer = result.stdout.removesuffix('\n')
        if not answer:
            return None
        name, _, value = answer.partition('\n')
        return labels.get(name), value

    import tkinter as tk
    from tkinter import ttk

    try:
        window = tk.Tk()
        window.title('Proxy Workbench')
        panel = ttk.Frame(window, padding=16)
        panel.pack()
        ttk.Label(panel, text=NOTICE, wraplength=360).pack(pady=6)
        browser = ttk.Combobox(panel, values=list(labels), state='readonly')
        browser.current(0)
        browser.pack(fill='x')
        ttk.Label(panel, text=PORT).pack(pady=6)
        entry = ttk.Entry(panel)
        entry.insert(0, port)
        entry.pack(fill='x')
        choice = None

        def submit():
            nonlocal choice
            choice = labels.get(browser.get()), entry.get()
            window.destroy()

        ttk.Button(panel, text=LAUNCH, command=submit).pack(side='right', pady=10)
        ttk.Button(panel, text=CANCEL, command=window.destroy).pack(side='left', pady=10)
        window.mainloop()
        return choice
    except tk.TclError:
        raise OSError() from None


def run(executable, env):
    with tempfile.TemporaryDirectory(prefix='workbench-browser-') as profile:
        command = [executable, '--proxy-server=' + env['HTTP_PROXY'], '--user-data-dir=' + profile,
                   '--no-first-run', '--no-default-browser-check', '--disable-background-networking',
                   '--disable-sync', 'about:blank']
        return subprocess.run(command, env=env, shell=False, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


_PROXY_ENV_KEYS = frozenset({'http_proxy', 'https_proxy', 'all_proxy', 'no_proxy'})


def launch_isolated(executable, proxy_url, start_url):
    """Start a disposable browser profile pointed strictly at ``proxy_url`` and return ``(proc, tempdir)``."""
    profile = tempfile.TemporaryDirectory(prefix='workbench-signin-')
    command = [
        executable,
        '--proxy-server=' + proxy_url,
        '--proxy-bypass-list=<-loopback>',
        '--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1',
        '--disable-quic',
        '--dns-prefetch-disable',
        '--user-data-dir=' + profile.name,
        '--no-first-run',
        '--no-default-browser-check',
        '--disable-background-networking',
        '--disable-sync',
        '--disable-extensions',
        '--incognito',
        start_url,
    ]
    env = {key: value for key, value in os.environ.items() if key.lower() not in _PROXY_ENV_KEYS}
    try:
        proc = subprocess.Popen(
            command,
            env=env,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        profile.cleanup()
        raise
    return proc, profile


def close_isolated(proc, profile, timeout=3.0):
    """Terminate the disposable browser process and delete its temporary profile."""
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=timeout)
        except OSError:
            pass
    if profile is not None:
        for attempt in range(4):
            try:
                profile.cleanup()
                break
            except OSError:
                if attempt < 3:
                    time.sleep(0.1)
