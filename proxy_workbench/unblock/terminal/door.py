"""`proxy-workbench unblock door`: one port of this computer for one person, and the way in with such an invitation.

The commands and the window talk to the same service and hold the same lock, so a door opened here is seen there.
"""
from __future__ import annotations

from datetime import datetime
import sys

from proxy_workbench.base.i18n import tr
from ..sharing import door, door_invite
from .shared import Client, Failed, agree, foreground, hold, private_input


def add_parsers(command, group):
    yes = tr('не спрашивать подтверждение', 'do not ask for a confirmation')
    sub = group('door', 'открыть один порт этого компьютера одному человеку', 'open one port of this computer to one person')
    item = command('open', 'создать приглашение и держать доступ открытым до Ctrl+C',
                   'make an invitation and keep the access open until Ctrl+C', sub)
    item.add_argument('kind', choices=tuple(door.KINDS))
    item.add_argument('--port', type=int, help=tr('другой порт, для other обязательно', 'another port, required for other'))
    item.add_argument('--protocol', choices=('tcp', 'udp', 'both'), default='tcp', help=tr('только для other', 'only for other'))
    item.add_argument('--name', default=tr('Друг', 'Friend'), help=tr('для кого приглашение', 'whom the invitation is for'))
    item.add_argument('--hours', type=int, default=6, help=tr('через сколько часов доступ закроется', 'hours until the access closes'))
    item.add_argument('--by-hand', action='store_true', help=tr('порт на роутере уже открыт вручную',
                                                                'the port on the router is already open by hand'))
    item.add_argument('--host', metavar='NAME', help=tr('имя домашнего адреса (DDNS)', 'name of the home address (DDNS)'))
    item.add_argument('--yes', action='store_true', help=yes)
    command('again', 'снова открыть доступ прежним приглашениям', 'open the access again for earlier invitations', sub).add_argument(
        '--yes', action='store_true', help=yes)
    command('status', 'кто приглашён и кто сейчас подключён', 'who is invited and who is connected now', sub)
    command('code', 'показать приглашение ещё раз', 'show an invitation once more', sub).add_argument('guest')
    command('remove', 'забрать доступ у одного человека', 'take the access away from one person', sub).add_argument('guest')
    command('close', 'закрыть доступ для всех', 'close the access for everybody', sub)
    item = command('join', 'открыть приглашение с другого компьютера', 'open an invitation from another computer', sub)
    item.add_argument('--file', metavar='FILE', help=tr('файл с приглашением вместо ввода', 'a file with the invitation instead of typing it'))
    item.add_argument('--yes', action='store_true', help=yes)


def _ports(rows):
    return ', '.join(f'{row["protocol"].upper()} {row["port"]}' for row in rows)


def _moment(value):
    return datetime.fromtimestamp(value).strftime('%d.%m %H:%M')


def _guests(view):
    for row in view['guests']:
        state = (tr('время вышло', 'the time is over') if row['over'] else tr('подключён', 'connected') if row['connected']
                 else tr('не подключён', 'not connected'))
        yield f'{row["id"]}  {row["name"]}  {_ports(row["ports"])}  {tr("до", "until")} {_moment(row["expires"])}  {state}'


def _warn(client):
    if not client.json:
        print(tr('Роутер откроет порт для этого приглашения. Гость увидит ваш домашний адрес, а программа за портом увидит его как '
                 'этот самый компьютер. Остальные порты, домашняя сеть и интернет закрыты.',
                 'The router opens a port for this invitation. The guest sees your home address, and the program behind the port '
                 'sees the guest as this very computer. Other ports, the home network and the internet stay closed.'), flush=True)


def _door(state):
    return state['tools'].get('door', {}).get('running')


def _pasted(path):
    """The invitation alone or the whole message with it. In a terminal the line with the invitation is the last one needed."""
    if path or not sys.stdin.isatty():
        return private_input(path, '')
    print(tr('Вставьте сообщение с приглашением и нажмите Enter:', 'Paste the message with the invitation and press Enter:'), file=sys.stderr, flush=True)
    return next((line for line in sys.stdin if door_invite.PREFIX in line), '')


def _join(args):
    from .cli import _component
    code = _pasted(args.file)

    def start(client):
        found = client.act('visit.read', code=code)
        if not client.json:
            print(tr(f'Откроется: {_ports(found["ports"])}, до {_moment(found["until"])}. Тот, кто пригласил, увидит ваш адрес.',
                     f'It opens {_ports(found["ports"])} until {_moment(found["until"])}. Whoever has invited you sees your address.'),
                  flush=True)
        agree(args, tr('Открыть приглашение?', 'Open the invitation?'))
        _component(client, args)
        return client.job('visit.open', code=code, agree=True)

    def text(reply):
        lines = [f'{row["protocol"].upper()} {row["port"]}  →  {row["address"]}' for row in reply['ports']]
        if not reply['reached']:
            lines.append(tr('Тот компьютер пока не отвечает. Программа пробует дальше.',
                            'The other computer does not answer yet. The app keeps trying.'))
        return '\n'.join([*lines, tr('Отключиться: Ctrl+C.', 'Disconnect: Ctrl+C.')])
    return foreground(args, 'visit', start, text)


#: The same codes mean something else in the other commands.
_HERE = dict(
    vpn_is_on=('Включён VPN для всего компьютера, поэтому войти на него не может никто. Отключите его или оставьте только для браузера.',
               'A VPN for the whole computer is on, so nobody can get in. Turn it off or leave it only for the browser.'),
    port_busy=('Нужный порт занят другой программой. Закройте её и повторите.', 'Another program holds the port that is needed. Close it and repeat.'))


def handle(args):
    try:
        return _handle(args)
    except Failed as exc:
        if args.json or exc.code not in _HERE:
            raise
        print(tr(*_HERE[exc.code]), file=sys.stderr, flush=True)
        return 1


def _handle(args):
    from .cli import _component
    if args.what == 'join':
        return _join(args)
    if args.what in ('open', 'again'):
        with Client(args, control=True) as client:
            _warn(client)
            agree(args, tr('Открыть доступ?', 'Open the access?'))
            _component(client, args)
            if args.what == 'open':
                made = client.act('door.open', kind=args.kind, port=args.port, protocol=args.protocol, name=args.name, hours=args.hours,
                                  forwarded=args.by_hand, host=args.host, agree=True)['invite']
                client.show(dict(invite=made), tr(f'Приглашение работает до {_moment(made["expires"])}. Отправьте его личным сообщением:',
                                                  f'The invitation works until {_moment(made["expires"])}. Send it in a private message:'),
                            made['code'], tr('Закрыть доступ: Ctrl+C.', 'Close the access: Ctrl+C.'))
            else:
                client.job('door.again', agree=True)
                shown = client.act('state')['tools']['door']
                client.show(dict(door=shown), *_guests(shown), tr('Закрыть доступ: Ctrl+C.', 'Close the access: Ctrl+C.'))
            hold(client, _door, lambda: client.act('door.stop'))
        return None
    with Client(args) as client:
        if args.what == 'code':
            made = client.act('door.code', guest=args.guest)['invite']
            return client.show(dict(invite=made), made['code'])
        if args.what == 'remove':
            client.job('door.remove', guest=args.guest)
        elif args.what == 'close':
            client.act('door.stop')
        shown = client.act('state')['tools']['homepc']['door']
        client.show(dict(door=shown), tr('Доступ открыт.', 'The access is open.') if shown['running'] else tr(
            'Доступ закрыт.', 'The access is closed.'), *_guests(shown))
    return None
