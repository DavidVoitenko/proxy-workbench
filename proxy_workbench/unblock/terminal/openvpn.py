"""`unblock add --file office.ovpn`: the questions of an OpenVPN file in the terminal."""
from __future__ import annotations

from pathlib import Path
import sys

from proxy_workbench.base.i18n import tr
from ..nodes import openvpn
from ..service.incoming import openvpn_file
from .shared import Client, Failed, secret

NOTES = {
    'name_not_checked': ('Проверяется, кто подписал сертификат сервера, но не имя в нём.',
                         'The app checks who signed the certificate of the server, but not the name in it.'),
    'old_cipher': ('В файле указан устаревший шифр. Серверу будут предложены современные.',
                   'The file names an outdated cipher. The server is offered modern ones instead.'),
    'many_servers': ('В файле очень много адресов. Взяты первые 32.', 'There are many addresses in this file. The first 32 were taken.'),
    'inside': ('Возможно, файл ведёт только в закрытую сеть, например рабочую. Тогда обычные сайты через него не откроются, и программа скажет, что сервер не отвечает.',
               'This file may lead only into a closed network, for example of work. Then ordinary sites do not open through it, and the app will say that the server does not answer.'),
}


def _beside(path, text):
    """Files that the settings name, out of the folder of this file and only of the kinds that hold keys."""
    folder, found = Path(path).expanduser().resolve().parent, {}
    for name in openvpn.named(text):
        file = folder / name
        try:
            if name.lower().endswith(openvpn_file.BESIDE) and not file.is_symlink() and file.is_file() and (
                    file.stat().st_size <= openvpn.MAX_FILE):
                found[name] = file.read_text('utf-8-sig')
        except (OSError, UnicodeError):
            continue
    return found


def add(args, text):
    """Ask what the file asks for, then save its servers."""
    with Client(args) as client:
        given = args.file if args.file and args.file != '-' else ''
        shown = client.act('openvpn.preview', text=text, name=Path(given).name, files=_beside(given, text) if given else {})
        answers = {}
        if (shown['login'] or shown['key_password']) and not sys.stdin.isatty():
            client.act('openvpn.cancel', confirm=shown['confirm'])
            raise Failed('ovpn_login' if shown['login'] else 'ovpn_key_password')
        if shown['login']:
            print(tr('Этот VPN просит имя и пароль.', 'This VPN asks for a name and a password.'), file=sys.stderr, flush=True)
            answers.update(username=input(tr('Имя: ', 'Name: ')), password=secret(None, tr('Пароль (не виден):', 'Password (hidden):')))
        if shown['key_password']:
            answers['key_password'] = secret(None, tr('Пароль от ключа в файле (не виден):', 'Password of the key in the file (hidden):'))
        reply = client.act('openvpn.add', confirm=shown['confirm'], **answers)
        if reply.get('again'):
            client.act('openvpn.cancel', confirm=reply['confirm'])
            raise Failed(reply['again'])
        keys = [*shown['notes'], *(['inside'] if shown.get('inside') else ())]
        notes = [NOTES[name] for name in keys if name in NOTES]
        client.show(dict(added=reply['added'], duplicates=reply['duplicates'], skipped=[], failed=[]),
                    tr(f'Добавлено серверов: {reply["added"]}. Уже были: {reply["duplicates"]}.',
                       f'Servers added: {reply["added"]}. Already saved: {reply["duplicates"]}.'),
                    *(f'{row["name"]}  {row["address"]}  {row["method"]}' for row in shown['servers'][:20]), *(tr(*row) for row in notes))
