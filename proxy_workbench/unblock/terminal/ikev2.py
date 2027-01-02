"""CLI commands for `proxy-workbench unblock ikev2`: preview, install, devices, profile, revoke and remove."""
from __future__ import annotations

from pathlib import Path
import sys

from proxy_workbench.base.i18n import tr
from ..servers.ikev2 import CERT_MODES, PLATFORMS, RENEW_DAYS
from .shared import Client, agree, certificate, hold


def add_parsers(command, group):
    yes = tr('не спрашивать подтверждение', 'do not ask for a confirmation')
    sub = group('ikev2', 'свой сервер IKEv2 для iPhone, iPad, Mac и Apple TV без приложений',
                'your own IKEv2 server for iPhone, iPad, Mac and Apple TV without apps')

    for name, ru, en in (
        ('preview', 'показать, что изменится на сервере', 'show what will change on the server'),
        ('install', 'установить strongSwan IKEv2 после согласия', 'install strongSwan IKEv2 after a yes'),
    ):
        item = command(name, ru, en, sub)
        add = item.add_argument
        add('--host', required=True, help=tr('адрес сервера', 'server address'))
        add('--user', default='root')
        add('--ssh-port', type=int, default=22)
        add('--identity', required=True, metavar='FILE', help=tr('файл своего ключа SSH', 'file with your SSH key'))
        add('--host-key', required=True, metavar='KEY', help=tr('открытый ключ сервера: ssh-ed25519 AAAA…',
                                                                 'public key of the server: ssh-ed25519 AAAA…'))
        add('--domain', help=tr('свой домен (нужен для Let\'s Encrypt)', 'your domain (required for Let\'s Encrypt)'))
        add('--cert', choices=CERT_MODES, default='ca',
            help=tr('сертификат: свой центр (ca) или Let\'s Encrypt', 'certificate: own CA (ca) or Let\'s Encrypt'))
        add('--device', default='iPhone', help=tr('имя первого устройства', 'name of the first device'))
        add('--platform', choices=PLATFORMS, default='iphone', help=tr('тип устройства', 'device type'))
        if name == 'install':
            add('--yes', action='store_true', help=yes)
            add('--output', metavar='FILE', help=tr('сохранить профиль .mobileconfig в файл', 'save the .mobileconfig profile to a file'))
            add('--no-always', action='store_true', help=tr('не включать автоподключение «по требованию»', 'disable On-Demand auto-connect'))
            add('--except-wifi', action='append', default=[], metavar='SSID',
                help=tr('не включать VPN в этой сети Wi-Fi', 'do not turn VPN on in this Wi-Fi network'))

    command('status', 'проверить сервер IKEv2', 'check the IKEv2 server', sub)
    command('devices', 'показать список устройств', 'show the list of devices', sub)

    item = command('add', 'добавить устройство и обновить сервер', 'add a device and update the server', sub)
    item.add_argument('name', help=tr('имя устройства, например iPad', 'device name, for example iPad'))
    item.add_argument('--platform', choices=PLATFORMS, default='iphone')
    item.add_argument('--output', metavar='FILE', help=tr('сохранить профиль .mobileconfig в файл', 'save the .mobileconfig profile to a file'))
    item.add_argument('--no-always', action='store_true')
    item.add_argument('--except-wifi', action='append', default=[], metavar='SSID')

    item = command('profile', 'выдать профиль .mobileconfig для устройства', 'export a .mobileconfig profile for a device', sub)
    item.add_argument('device', nargs='?', help=tr('имя устройства', 'device name'))
    item.add_argument('--output', metavar='FILE', help=tr('сохранить профиль .mobileconfig в файл', 'save the .mobileconfig profile to a file'))
    item.add_argument('--page', action='store_true', help=tr('показать QR-код для Safari в этой сети Wi-Fi',
                                                             'show a QR code for Safari in this Wi-Fi'))
    item.add_argument('--minutes', type=int, default=10)
    item.add_argument('--no-always', action='store_true')
    item.add_argument('--except-wifi', action='append', default=[], metavar='SSID')

    item = command('revoke', 'отозвать доступ одного устройства', 'revoke access of one device', sub)
    item.add_argument('name', help=tr('имя устройства', 'device name'))
    item.add_argument('--yes', action='store_true', help=yes)

    command('remove', 'убрать IKEv2 и вернуть прежние настройки сервера',
            'remove IKEv2 and restore previous server settings', sub).add_argument('--yes', action='store_true', help=yes)


def _save_file(path, content):
    from ..sharing import ikev2_profile
    return ikev2_profile.save_profile(Path(path).expanduser(), content.encode('utf-8'))


def _export_profile(client, args, device_name):
    reply = client.act(
        'ikev2.profile',
        device=device_name,
        always=not getattr(args, 'no_always', False),
        all_traffic=True,
        except_wifi=getattr(args, 'except_wifi', []),
    )
    if args.output:
        saved = _save_file(args.output, reply['file']['content'])
        return dict(path=str(saved), device=reply['device'], summary=reply['summary'])
    return reply


def _unused(args):
    """The two options describe a profile. Without a file there is none yet, and nothing remembers them."""
    return [tr('--no-always и --except-wifi ни на что не повлияли: они относятся к профилю. Укажите их в команде ikev2 profile.',
               '--no-always and --except-wifi have changed nothing: they belong to a profile. Give them to the command ikev2 profile.')
            ] if (args.no_always or args.except_wifi) and not args.output else []


def _serve_page(args):
    from ..sharing.share import qr_matrix
    from .cli import _picture

    with Client(args, control=True) as client:
        reply = client.act(
            'ikev2.page',
            device=args.device,
            minutes=args.minutes,
            always=not args.no_always,
            all_traffic=True,
            except_wifi=args.except_wifi,
        )
        lines = [*(_picture(qr_matrix(reply['url'])) if sys.stdout.isatty() else ()), reply['url'],
                 tr('Откройте код камерой iPhone или iPad в этой же сети Wi-Fi. Профиль ставится через Safari.',
                    'Open the code with the camera of your iPhone or iPad on the same Wi-Fi. Safari installs the profile.'),
                 *certificate(reply)]
        client.show({k: v for k, v in reply.items() if k not in ('ok', 'qr_svg')}, *lines,
                    tr('Остановить: Ctrl+C.', 'Stop: Ctrl+C.'))
        hold(client, lambda state: state['tools'].get('page', {}).get('running'),
             lambda: client.act('share.page_stop'))


def handle(args):
    if args.what == 'profile' and args.page:
        return _serve_page(args)

    with Client(args) as client:
        if args.what == 'status':
            result = client.job('ikev2.status')
            ok = bool(result.get('active') and result.get('listening'))
            msg = tr('Сервер IKEv2 работает.', 'The IKEv2 server works.') if ok else tr('Сервер IKEv2 не запущен.', 'The IKEv2 server is not running.')
            days = result.get('certificate_days')
            if ok and days is not None and days <= RENEW_DAYS:
                msg = tr(f'Сервер IKEv2 работает. Осталось дней до конца его сертификата: {max(0, days)}. Ещё раз выполните ikev2 install: '
                         'устройства и профили останутся прежними.',
                         f'The IKEv2 server works. Days until its certificate ends: {max(0, days)}. Run ikev2 install once more: '
                         'your devices and profiles stay as they are.')
            if ok and result.get('firewall') is False:
                msg = tr('Сервер IKEv2 запущен, но на нём не хватает правил файрвола, и сайты могут не открываться. Ещё раз выполните ikev2 install.',
                         'The IKEv2 server runs, but some of its firewall rules are missing, and sites may not open. Run ikev2 install once more.')
            return client.show(result, msg)

        if args.what == 'devices':
            reply = client.act('ikev2.devices')
            lines = [f'{row["name"]} ({row["platform"]})' for row in reply['devices']] or [
                tr('Устройств пока нет.', 'No devices yet.')
            ]
            return client.show({k: v for k, v in reply.items() if k != 'ok'}, *lines)

        if args.what == 'add':
            result = client.job('ikev2.add_device', name=args.name, platform=args.platform)
            lines = [tr(f'Устройство добавлено: {args.name}.', f'Device added: {args.name}.'), *_unused(args)]
            if args.output:
                exported = _export_profile(client, args, args.name)
                result['profile'] = exported
                lines.append(tr(f'Профиль сохранён: {exported["path"]}', f'Profile saved: {exported["path"]}'))
            return client.show(result, *lines)

        if args.what == 'profile':
            reply = _export_profile(client, args, args.device)
            if args.output:
                return client.show(reply, reply['path'])
            return client.show({k: v for k, v in reply.items() if k != 'ok'}, reply['file']['content'].rstrip('\n'))

        if args.what == 'revoke':
            agree(args, tr(f'Отозвать доступ устройства «{args.name}»?', f'Revoke access for device "{args.name}"?'))
            result = client.job('ikev2.revoke', name=args.name)
            return client.show(result, tr(f'Доступ отозван: {args.name}.', f'Access revoked: {args.name}.'))

        if args.what == 'remove':
            agree(args, tr('Убрать с сервера IKEv2 и вернуть прежние настройки?',
                           'Remove IKEv2 from the server and restore previous settings?'))
            result = client.job('ikev2.remove')
            return client.show(result, tr('Убрано.', 'Removed.'))

        shown = client.act(
            'ikev2.preview',
            host=args.host, user=args.user, ssh_port=args.ssh_port,
            identity=args.identity, host_key=args.host_key,
            domain=args.domain, cert_mode=args.cert,
            device=args.device, platform=args.platform,
        )
        lines = ['- ' + line for line in shown['changes']] or [tr('Менять нечего.', 'There is nothing to change.')]
        if args.what == 'preview':
            return client.show(
                dict(changes=shown['changes'], warnings=shown['warnings'],
                     packages=shown['packages'], fingerprint=shown['fingerprint']),
                *lines,
            )
        if not client.json:
            print('\n'.join(lines), flush=True)
        agree(args, tr('Выполнить эти изменения?', 'Make these changes?'))
        result = client.job('ikev2.install', confirm=shown['confirm'])
        out_lines = [tr('Готово. Сервер IKEv2 настроен.', 'Done. The IKEv2 server is ready.'), *_unused(args)]
        if args.output:
            exported = _export_profile(client, args, args.device)
            result['profile'] = exported
            out_lines.append(tr(f'Профиль сохранён: {exported["path"]}', f'Profile saved: {exported["path"]}'))
        return client.show(result, *out_lines)
