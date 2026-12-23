"""`unblock service`: the text of a systemd unit that connects with the system. It is printed, nothing is installed.

The administrator reads it, puts it where he wants and starts it himself.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import shlex
import sys

from proxy_workbench.base.i18n import tr


NAME = 'proxy-workbench-vpn.service'


def _quoted(word):
    """One word of `ExecStart`. A percent sign and a dollar mean something to systemd, also inside quotes."""
    word = word.replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%').replace('$', '$$')
    return word if re.fullmatch(r'[\w@+=:,./%$-]+', word, re.A) else f'"{word}"'


def program():
    """(the command that starts this program, its working folder or None)."""
    if getattr(sys, 'frozen', False):
        from ..connection.elevated import _image
        return [_image() or sys.executable], None
    return [sys.executable, '-m', 'proxy_workbench'], str(Path(__file__).resolve().parents[3])


def words(argv):
    """The words after `service` as `up` gets them from a service that starts in another folder."""
    found, argv = [], [part for word in argv for part in (
        word.split('=', 1) if word.startswith('--') and '=' in word else [word])]
    while argv:
        word = argv.pop(0)
        if word == '--json':
            continue
        if word in ('--data', '--password-file', '--archive') and argv:
            value = argv.pop(0)
            if word != '--data':                # The unit names the folder itself.
                found += [word, str(Path(value).expanduser().resolve())]
            continue
        found.append(word)
    return found


def unit(options, *, data, device, user=None):
    """The whole file. `options` are the words after `unblock up`."""
    command, folder = program()
    line = ' '.join(map(_quoted, [*command, 'unblock', '--data', str(data), 'up', *options]))
    lines = ['# ' + tr('Создано командой proxy-workbench unblock service.', 'Made by proxy-workbench unblock service.')]
    if device:
        lines += ['# ' + tr('Пока служба не подключилась и пока она перезапускается, сеть работает напрямую.',
                            'Until the service has connected, and while it restarts, the network works directly.')]
    lines += ['[Unit]', 'Description=Proxy Workbench VPN', 'Wants=network-online.target', 'After=network-online.target',
              'StartLimitIntervalSec=0', '', '[Service]', 'Type=exec']
    if user:
        lines.append(f'User={user}')
    if folder:
        lines.append('WorkingDirectory=' + folder.replace('%', '%%'))
    # Only the program itself is asked to stop: it gives the network back before it ends. When it was killed instead, the
    # process of the administrator does that. `mixed` would kill that one as well, and the rules of the closed network
    # would stay behind.
    lines += ['ExecStart=' + line, 'Restart=on-failure', 'RestartSec=15', 'SuccessExitStatus=130',
              'KillMode=' + ('process' if device else 'mixed'), 'TimeoutStopSec=90', 'UMask=0077',
              '', '[Install]', 'WantedBy=multi-user.target']
    return '\n'.join(lines) + '\n'


def steps(options):
    """What to do with the text, for the person and not for the file."""
    # Under sudo the keys are those of root, so a command without it would find none.
    sudo = 'sudo ' if os.environ.get('SUDO_USER') and user() is None else ''
    tried = f'{sudo}proxy-workbench unblock up {shlex.join([*options, "--try-minutes", "5"])}'
    return [
        tr('1. Сначала проверьте вручную. Через 5 минут всё вернётся само:',
           '1. Try it by hand first. After 5 minutes everything goes back by itself:'), '   ' + tried,
        tr(f'2. Сохраните текст выше в /etc/systemd/system/{NAME}, например добавив к команде:',
           f'2. Save the text above as /etc/systemd/system/{NAME}, for example by adding this to the command:'),
        f'   | sudo tee /etc/systemd/system/{NAME}',
        tr('3. Включите службу:', '3. Turn the service on:'),
        f'   sudo systemctl daemon-reload && sudo systemctl enable --now {NAME}',
        tr('Состояние и причина отказа:', 'The state and the reason of a refusal:') + f' journalctl -u {NAME} -e',
    ]


def user():
    """The account of the service without administrator's rights, or None for root."""
    if not hasattr(os, 'geteuid') or not os.geteuid():
        return None
    import pwd
    return pwd.getpwuid(os.geteuid()).pw_name
