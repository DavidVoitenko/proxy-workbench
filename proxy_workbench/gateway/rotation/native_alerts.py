"""Local desktop notifications for :mod:`proxy_workbench.gateway.rotation.pool_alerts`.

One adapter per platform, each calling a program that ships with the system:

- macOS: ``/usr/bin/osascript`` with ``display notification``;
- Linux: ``notify-send`` from a fixed system path (libnotify);
- Windows: Windows PowerShell 5.1 showing a WinRT toast.

The title and text are built here only from the alert's fixed event and state
names, its integer counts and the local time. They never contain addresses, paths, names,
webhook settings or error details. They are passed to the system as data:
as ``argv`` items after a fixed script on macOS and Linux, and as Base64
literals inside a fixed, encoded script on Windows. No shell is used, the
program is never looked up on ``PATH`` and nothing is sent over the network.

A notification counts as shown only when the program exits with status 0.
That status confirms the request was accepted, not that the user saw it.
"""
from __future__ import annotations

import base64
import ntpath
import os
import subprocess
import sys
import time

from proxy_workbench.base import i18n


TIMEOUT_SECONDS = 15
APP_NAME = 'Proxy Workbench'

OSASCRIPT = '/usr/bin/osascript'
# Data arrives as argv; it is never part of the AppleScript source.
MAC_SCRIPT = ('on run argv',
              'display notification (item 2 of argv) with title (item 1 of argv)',
              'end run')

NOTIFY_SEND = ('/usr/bin/notify-send', '/bin/notify-send')

# PowerShell's own registered AppUserModelID, so the toast needs no installer.
WINDOWS_APP_ID = r'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
WINDOWS_SCRIPT = '\n'.join((
    "$ErrorActionPreference = 'Stop'",
    "$t = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{title}'))",
    "$m = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{text}'))",
    '$null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, '
    'ContentType = WindowsRuntime]',
    '$x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent('
    '[Windows.UI.Notifications.ToastTemplateType]::ToastText02)',
    "$n = $x.GetElementsByTagName('text')",
    '$null = $n.Item(0).AppendChild($x.CreateTextNode($t))',
    '$null = $n.Item(1).AppendChild($x.CreateTextNode($m))',
    f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{WINDOWS_APP_ID}')"
    '.Show([Windows.UI.Notifications.ToastNotification]::new($x))',
))
_CREATE_NO_WINDOW = 0x08000000

_MAX_TEXT = 200

# Indirection so tests replace the only call that starts a process.
_run = subprocess.run


def _platform(platform):
    platform = sys.platform if platform is None else platform
    return 'linux' if platform.startswith('linux') else platform


def _powershell():
    root = os.environ.get('SystemRoot') or r'C:\Windows'
    return ntpath.join(root, 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')


def executable(platform=None, exists=os.path.isfile):
    """Return the system program for ``platform``, or ``None`` if there is none."""
    platform = _platform(platform)
    if platform == 'darwin':
        candidates = (OSASCRIPT,)
    elif platform == 'linux':
        candidates = NOTIFY_SEND
    elif platform == 'win32':
        candidates = (_powershell(),)
    else:
        return None
    return next((path for path in candidates if exists(path)), None)


def _clean(value):
    # Defence in depth: the inputs are fixed words and integers already.
    text = ''.join(c if c.isprintable() else ' ' for c in str(value))
    return text[:_MAX_TEXT]


def command(platform, program, title, text):
    """The exact ``argv`` that shows one notification on ``platform``."""
    platform = _platform(platform)
    title, text = _clean(title), _clean(text)
    if platform == 'darwin':
        argv = [program]
        for line in MAC_SCRIPT:
            argv += ['-e', line]
        return argv + [title, text]
    if platform == 'linux':
        return [program, f'--app-name={APP_NAME}', '--', title, text]
    if platform == 'win32':
        encode = lambda value: base64.b64encode(value.encode('utf-8')).decode('ascii')  # noqa: E731
        script = WINDOWS_SCRIPT.replace('{title}', encode(title)).replace('{text}', encode(text))
        encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
        return [program, '-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden', '-EncodedCommand', encoded]
    raise ValueError('unsupported platform')


def _clock(at):
    try:
        return time.strftime('%H:%M', time.localtime(at))
    except (OverflowError, OSError, ValueError):
        return '--:--'


def message(body, lang=None):
    """Return ``(title, text)`` for a pool alert, a ``missed`` schedule alert or a ``dropped`` summary."""
    ru = (i18n.LANG if lang is None else lang) == 'ru'

    def tr(r, e):
        return r if ru else e

    event, at = body['event'], _clock(body['at'])
    if event == 'missed':
        count, total = body['count'], body['total']
        return (tr('Proxy Workbench: пропуски расписания', 'Proxy Workbench: missed schedule runs'),
                tr(f'Расписаний с новыми пропусками: {count}, всего с пропусками: {total}. '
                   f'Пропущено или не выполнено подряд не менее 2 запусков. В {at}.',
                   f'{count} schedules started missing runs, {total} in total. '
                   f'At least 2 runs in a row were missed or failed. At {at}.'))
    if event == 'dropped':
        count = body['count']
        return (tr('Proxy Workbench: уведомления не показаны', 'Proxy Workbench: notifications dropped'),
                tr(f'Не показано уведомлений: {count} (с {at}). Очередь была переполнена.',
                   f'{count} notifications were not shown (since {at}). The queue was full.'))
    state, available, minimum = body['state'], body['available'], body['minimum']
    if event == 'recovered':
        return (tr('Proxy Workbench: пул восстановлен', 'Proxy Workbench: pool recovered'),
                tr(f'Доступно адресов: {available}, минимум {minimum}. В {at}.',
                   f'{available} addresses available, minimum {minimum}. At {at}.'))
    prefix = tr('Напоминание. ', 'Reminder. ') if event == 'reminder' else ''
    if state == 'below':
        title = tr('Proxy Workbench: мало адресов', 'Proxy Workbench: few addresses')
        text = tr(f'Доступно адресов: {available}, нужно не меньше {minimum}. С {_clock(body["since"])}.',
                  f'{available} addresses available, at least {minimum} needed. Since {_clock(body["since"])}.')
    elif state == 'unavailable':
        title = tr('Proxy Workbench: публикация недоступна', 'Proxy Workbench: publication unavailable')
        text = tr(f'Активную публикацию не удалось прочитать. С {_clock(body["since"])}.',
                  f'The active publication could not be read. Since {_clock(body["since"])}.')
    else:
        title = tr('Proxy Workbench: публикация повреждена', 'Proxy Workbench: publication corrupt')
        text = tr(f'Публикация не прошла проверку. С {_clock(body["since"])}.',
                  f'The publication failed verification. Since {_clock(body["since"])}.')
    return title, prefix + text


def show(program, title, text, platform=None):
    """Show one notification. ``True`` only if the system program exited with 0."""
    platform = _platform(platform)
    try:
        argv = command(platform, program, title, text)
        options = dict(shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=TIMEOUT_SECONDS, check=False)
        if platform == 'win32':
            options['creationflags'] = _CREATE_NO_WINDOW
        return _run(argv, **options).returncode == 0
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError):
        return False
