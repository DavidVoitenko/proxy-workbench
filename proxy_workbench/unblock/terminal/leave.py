"""Commands `move` and `undo`: everything to another computer, and everything away from this one.

`undo --everything --yes` is what the uninstaller of Windows runs after the person has said yes there. With no
data folder it creates none. A tick is printed only for a step that a second look has confirmed.
"""
from __future__ import annotations

import argparse
import base64
from contextlib import nullcontext, redirect_stdout
import io
import json
from pathlib import Path

from proxy_workbench.base.i18n import tr
from .shared import Client, Failed, agree, say
from .texts import TEXT


def add_parsers(command, group):
    item = command('move', 'собрать один файл для своего другого компьютера: серверы, подписки, настройки, имена',
                   'make one file for your other computer: servers, subscriptions, choices, names')
    item.add_argument('--output', metavar='FILE', help=tr('куда сохранить. Иначе в текущую папку', 'where to save it. Else into the current folder'))
    item = command('undo', 'вернуть компьютер в прежнее состояние перед удалением приложения',
                   'put the computer back as it was before you remove the application')
    item.add_argument('--everything', action='store_true', help=tr(
        'ещё и удалить свои серверы, пароли, настройки и результаты', 'also delete your servers, passwords, choices and results'))
    item.add_argument('--yes', action='store_true', help=tr('не спрашивать подтверждение', 'do not ask for a confirmation'))
    item.add_argument('--only', choices=('helper',), help=argparse.SUPPRESS)


_LEFT = dict(
    results=('результаты проверок', 'results of checks'),
    access_keys=('ключи доступа к облакам: они в хранилище паролей системы', 'access keys to clouds: they are in the password store of the system'),
    guests=('приглашения для близких: они ведут на этот компьютер', 'invitations for people close to you: they lead to this computer'),
    home_exit=('коды своих устройств для выхода через дом: они ведут на этот компьютер',
               'codes of your own devices for the exit through your home: they lead to this computer'),
    home_door=('приглашения к порту этого компьютера', 'invitations to a port of this computer'),
    home_devices=('устройства с файлами WireGuard для этого компьютера', 'devices with WireGuard files for this computer'),
    programs=('дополнительные программы, например Tor', 'additional programs such as Tor'),
    ssh_key=('файл SSH-ключа вашего сервера: перенесите его сами', 'the SSH key file of your server: take it along yourself'))


def _move(args):
    from ..sharing import handoff
    with Client(args) as client:
        reply = client.act('moving.create')
        made = reply.pop('file')
        path = str(handoff.save_bundle(base64.b64decode(made['content']), Path(args.output or made['name']).expanduser().absolute()))
        client.show({name: value for name, value in dict(reply, path=path).items() if name != 'ok'},
                    path,
                    tr(f'Серверов: {reply["servers"]}, подписок: {reply["subscriptions"]}, прокси: {reply["proxies"]}.',
                       f'Servers: {reply["servers"]}, subscriptions: {reply["subscriptions"]}, proxies: {reply["proxies"]}.'),
                    *([tr('«Мои прокси» закрыты паролем и не попали в файл.',
                          '"My proxies" are locked with a password and are not in the file.')] if reply['proxies_locked'] else []),
                    tr('Останется здесь: ', 'Stays here: ') + '; '.join(tr(*_LEFT[name]) for name in reply['left']) + '.',
                    tr(f'Пароль: {reply["password"]}. Передайте его не вместе с файлом.',
                       f'Password: {reply["password"]}. Do not send it together with the file.'),
                    tr('На новом компьютере: proxy-workbench unblock handoff open ФАЙЛ --keep --mine',
                       'On the new computer: proxy-workbench unblock handoff open FILE --keep --mine'))


def about_moving(reply, args):
    """What `handoff open` says about the settings of another computer inside the file."""
    if moved := reply.get('moved'):
        return [tr(f'Перенесено: серверов {moved["servers"]}, подписок {moved["subscriptions"]}, прокси '
                   f'{moved["proxies"] + moved["proxies_in_list"]}, настройки и имена.',
                   f'Moved: servers {moved["servers"]}, subscriptions {moved["subscriptions"]}, proxies '
                   f'{moved["proxies"] + moved["proxies_in_list"]}, choices and names.')]
    if not reply.get('moving') or args.mine:
        return []
    return [tr('В файле есть и настройки с подписками. Если это ваш старый компьютер, добавьте --keep --mine.',
               'The file also has choices and subscriptions. If this is your old computer, add --keep --mine.')]


_STEPS = dict(connection=('интернет работает без приложения', 'the internet works without the application'),
              sharing=('доступ для других людей закрыт', 'the access for other people is closed'),
              dns=('DNS компьютера как раньше', 'the DNS of the computer is as before'),
              login=('приложение не запускается вместе с компьютером', 'the application does not start with the computer'),
              developer=('настройки git, pip и npm как раньше', 'the settings of git, pip and npm are as before'),
              helper=('помощник для VPN на весь компьютер убран', 'the helper for the VPN of the whole computer is gone'))
_WHY = dict(
    helper_left=('помощник убран не полностью: перезагрузите компьютер и повторите',
                 'the helper is not removed completely: restart the computer and repeat'),
    administrator_required=('DNS меняли от имени администратора, верните его так же', 'the DNS was changed as an administrator, give it back the same way'),
    profile=('удалите профиль DNS в настройках системы и повторите', 'remove the DNS profile in the settings of the system and repeat'),
    developer=('файлы настроек git, pip или npm изменились: уберите из них строки с адресом 127.0.0.1 сами',
               'the settings files of git, pip or npm have changed: take the lines with the address 127.0.0.1 out yourself'),
    login_other=('автозапуск принадлежит другой копии приложения', 'the start with the computer belongs to another copy of the application'))


def _step_line(row):
    title = tr(*_STEPS[row['step']])
    if row['state'] == 'done':
        return f'[x] {title}'
    return f'[ ] {title}: {say({**TEXT, **_WHY}, row["code"])}'


def _undo(args):
    from proxy_workbench.desktop import removal
    from ..connection import elevated_helper
    from ..service.undo import _waiting, forget_passwords, steps_of
    client = Client(args)
    layout, folder = removal.layout_of(client.data), client.service.folder
    everything = args.everything and args.only is None
    # Without a data folder there is nothing to disconnect, and asking would create one.
    if args.only == 'helper':
        steps = [step for step in steps_of() if step == 'helper']
    else:
        steps = steps_of()[0 if folder.exists() else 2:]
    show = (lambda *_: None) if args.json else (lambda line: print(line, flush=True))
    rows, passwords, result = [], (0, 0), None
    with client:
        if everything and not args.yes:
            shown = removal.plan(removal.places(layout))
            for row in shown['items']:
                show('  ' + row['path'])
            agree(args, tr('Удалить всё это вместе с паролями? Вернуть будет нельзя.',
                           'Delete all this together with the passwords? It cannot be taken back.'))
        for step in steps:
            rows.append({key: value for key, value in _act(client, folder, step).items() if key != 'ok'})
            show(_step_line(rows[-1]))
        failed_helper = next((row for row in rows if row['step'] == 'helper' and row['state'] != 'done'), None)
        if failed_helper is not None:
            if not args.json:
                show(tr('Помощник остался на компьютере. Уберите его вручную от имени администратора:',
                        'The helper is still on this computer. Remove it manually as an administrator:'))
                for command in elevated_helper.by_hand():
                    show('  ' + command)
            if everything:
                raise Failed(failed_helper['code'] or 'helper_left')
        if everything:
            if any(row['step'] == 'connection' and row['state'] != 'done' for row in rows):
                raise Failed('recovery_pending')    # The record of the former settings is in what would be deleted.
            passwords = forget_passwords(client.service) if folder.exists() else (0, 0)
            waiting = _waiting(client.service) if folder.exists() else tuple(
                'dns' for row in rows if row['step'] == 'dns' and row['state'] != 'done')
    if everything:
        if layout.data.exists():
            _quit(layout, args.json)
        result = removal.Farewell(layout, waiting=waiting).erase() if layout.data.exists() and removal.recognized(
            layout) else dict(done=True, code=None, left=[], strange=[])
        if passwords[1]:
            show(tr(f'Паролей осталось в хранилище системы: {passwords[1]}. Удалите записи «proxy-workbench» там.',
                    f'Passwords left in the store of the system: {passwords[1]}. Delete the entries "proxy-workbench" there.'))
        show(('[x] ' if result['done'] else '[ ] ') + tr('серверы, настройки и результаты удалены',
                                                         'servers, choices and results are deleted'))
        for path in result['left']:
            show(tr('  не удалось удалить: ', '  could not be deleted: ') + path)
        for path in result['strange']:
            show(tr('  не наше, осталось: ', '  not ours, left: ') + path)
    good = all(row['state'] == 'done' for row in rows) and not passwords[1] and (result is None or result['done'])
    if args.json:
        print(json.dumps(dict(ok=good, steps=rows, passwords=passwords[0], passwords_left=passwords[1], data=result),
                         ensure_ascii=False), flush=True)
    return 0 if good else 1


def _quit(layout, silent):
    """The running application has to end before its files can go. Nobody running is fine too."""
    from proxy_workbench.desktop.commands import _quit_running
    with redirect_stdout(io.StringIO()) if silent else nullcontext():
        _quit_running(layout)


def _act(client, folder, step):
    if folder.exists():
        return client.act('undo.step', step=step)
    from ..service.undo import perform_step
    return client.service.loop.run(perform_step(client.service, step), 120)


COMMANDS = dict(move=_move, undo=_undo)
__all__ = ['COMMANDS', 'add_parsers']
