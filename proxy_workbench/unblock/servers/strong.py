"""Install three entrances from a source checkout with one SSH command."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile

from proxy_workbench.base.i18n import tr
from proxy_workbench.base.local_files import publish_private_file
from ..nodes.model import UnblockError, host, port
from . import install, server, strong_plan, strong_worker

ACTIONS = ('install', 'rotate', 'finish', 'rollback', 'updates-on', 'updates-off', 'remove')


def sources():
    source = Path(__file__).resolve().with_name('awg.go')
    engine = source.parents[3] / 'native/android-vpn/engine'
    if not source.is_file() or not (engine / 'go.sum').is_file():
        raise UnblockError('source_checkout_required')
    return source, engine


async def build_awg(target):
    """Use the same locked modules as the phone. No Go toolchain on the server."""
    source, engine = sources()
    env = dict(os.environ, GOOS='linux', GOARCH=target.split('-')[1], CGO_ENABLED='0', GOAMD64='v1', GOWORK='off')
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / 'awg'
        try:
            proc = await asyncio.create_subprocess_exec(
                'go', 'build', '-p', '2', '-mod=readonly', '-trimpath', '-tags', 'with_gvisor',
                '-o', str(output), str(source), cwd=engine, env=env, stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            try:
                async with asyncio.timeout(600):
                    if await proc.wait():
                        raise UnblockError('go_build_failed')
            finally:
                if proc.returncode is None:
                    try:
                        proc.kill()
                    except ProcessLookupError:
                        pass
                    await proc.wait()
            with output.open('rb') as binary:
                raw = binary.read(32 * 1024**2 + 1)
        except OSError:
            raise UnblockError('go_build_failed') from None
        if not raw.startswith(b'\x7fELF') or len(raw) > 32 * 1024**2:
            raise UnblockError('go_build_failed')
        return raw


def _check(facts):
    try:
        if facts['target'] not in install._cores() or type(facts['limited']) is not bool:
            raise ValueError
        row = facts['state']
        if row is None:
            return
        if (type(row) is not dict or set(row) != {'sets', 'version', 'auto'} or type(row['auto']) is not bool
                or not re.fullmatch(r'v[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}', row['version'])
                or type(row['sets']) is not list or not 1 <= len(row['sets']) <= 2):
            raise ValueError
        used = set()
        for pair in row['sets']:
            if type(pair) is not list or len(pair) != 2:
                raise ValueError
            for number in pair:
                if type(number) is not int or port(number) in used:
                    raise ValueError
                used.add(number)
    except (KeyError, TypeError, ValueError, UnblockError):
        raise UnblockError('invalid_answer') from None


def _ports(pairs):
    return [entry for number, awg in pairs for entry in [('tcp', number), ('udp', number), ('udp', awg)]]


def prepare(args, facts):
    _check(facts)
    action, before = args.action, facts['state']
    if action == 'install' and before:
        raise UnblockError('already_installed')
    if action != 'install' and not before:
        raise UnblockError('not_installed')
    pairs = before['sets'] if before else []
    request = dict(action=action, before=before, target=facts['target'])
    item = None
    if action in ('install', 'rotate'):
        if len(pairs) == 2:
            raise UnblockError('finish_rotation_first')
        if not facts['limited']:
            raise UnblockError('firewall_required')
        item = strong_plan.create(args.address, args.cover, args.port, args.awg_port)
        pair = [item.plan.port, item.awg_port]
        if pairs and set(pair).intersection(pairs[0]):
            raise UnblockError('port_conflict')
        pairs = [pair, *pairs]
        config, awg, _, _ = strong_plan.render([item])
        request.update(pair=pair, configs=[config, awg])
    elif action in ('finish', 'rollback'):
        if len(pairs) != 2:
            raise UnblockError('no_rotation')
        pairs = [pairs[0 if action == 'finish' else 1]]
    elif action == 'remove':
        pairs = []
    if pairs and not action.startswith('updates-'):
        request['rules'] = strong_plan.firewall(_ports(pairs))
    return request, item, pairs


def _save(item, output):
    # Publish before touching the server. A lost SSH reply cannot lose the new access.
    files, kits = {}, {}
    for device in strong_plan.DEVICES:
        text, qr = item.transfer(device)
        kits[device] = dict(text=text, qr=qr)
        files[device + '.txt'] = text.encode('ascii') + b'\n'
        files[device + '.svg'] = qr.encode('ascii')
    output.mkdir(mode=0o700)
    for name, content in files.items():
        publish_private_file(output / name, content)
    return kits


def _confirm():
    return input(tr('Введите да для продолжения: ', 'Type yes to continue: ')).strip().lower() in ('да', 'yes')


def _describe(request, item, pairs):
    action = request['action']
    if action == 'install':
        print(tr('Сборка AmneziaWG на этом компьютере из исходников проекта. На сервере будут установлены',
                 'Build AmneziaWG here from project sources. The server will receive'),
              'Mihomo', server.core_version(), '+ AmneziaWG (pwb-strong, systemd).')
        print(tr('Автообновление выключено.', 'Automatic updates are off.'))
    elif action == 'rotate':
        print(tr('Новые ключи. Прежние входы останутся до команды finish.',
                 'New keys. The old entrances stay open until you run finish.'))
    elif action == 'remove':
        print(tr('Удалить все входы pwb-strong, службы, таймер, правила, файлы и системную учётную запись.',
                 'Remove all pwb-strong entrances, services, timer, rules, files and system account.'))
    elif action == 'updates-on':
        print(tr('Раз в день проверять версию Mihomo на GitHub проекта. После проверки сумм перезапускать Mihomo.',
                 'Check the project on GitHub daily for a new Mihomo. Restart Mihomo after checksum checks.'))
    elif action == 'updates-off':
        print(tr('Остановить автоматические обновления Mihomo.', 'Stop automatic Mihomo updates.'))
    else:
        gone = next(pair for pair in request['before']['sets'] if pair not in pairs)
        print(tr('Отключить ключи и закрыть порты', 'Retire keys and close ports'), *gone)
    if item:
        print(tr('Сайт для маскировки', 'Cover site'), item.plan.cover)
    if action in ('install', 'rotate', 'finish', 'rollback'):
        print(tr('Обновить правила межсетевого экрана для этих портов.',
                 'Update firewall rules for these ports.'))
    if pairs:
        print(tr('Порты после изменения', 'Ports after this change'), *(f'{p}/{n}' for p, n in _ports(pairs)))


async def execute(args):
    address = host(args.address)
    print(tr('Проверка отпечатка SSH, затем просмотр настроек без изменений.',
             'Check the SSH fingerprint, then read the current settings without changing them.'))
    found = await install.scan_host_key(address, args.ssh_port)
    access = install.Access(address, args.user, str(Path(args.identity).expanduser()), found['host_key'], args.ssh_port)
    print(address, access.fingerprint)
    print(tr('Сверьте отпечаток с тем, что показывает хостинг.', 'Compare this fingerprint with the hosting panel.'))
    if not _confirm():
        return False
    program = strong_worker.program()
    facts = await install._remote(access, dict(action='inspect'), program=program)
    request, item, pairs = prepare(args, facts)
    if request['before']:
        print(tr('Сейчас открыты порты', 'Current ports'),
              *(f'{p}/{n}' for p, n in _ports(request['before']['sets'])))
    _describe(request, item, pairs)
    if item:
        output = args.out or Path.home() / f'pwb-strong-{item.plan.port}-{secrets.token_hex(3)}'
        print(tr('Личные файлы с ключами и QR', 'Private key and QR files'), output)
        if output.exists():
            raise UnblockError('output_exists')
    if not _confirm():
        return False
    blob = b''
    if item:
        cover = await server.check_cover(item.plan.cover)
        if not cover.ok:
            print(tr('Сайт не прошёл проверку. Вход Reality может не открыться.',
                     'Cover check failed. The Reality entrance may be unavailable.'))
            if not _confirm():
                return False
        if args.action == 'install':
            blob = await build_awg(request['target'])
            request.update(awg_sha256=hashlib.sha256(blob).hexdigest(), worker=program.decode('ascii'))
        _save(item, output)
    done = await install._remote(access, request, program=program, blob=blob, timeout=900)
    if done.get('applied') is not True:
        raise UnblockError('invalid_answer')
    if item:
        print(tr('Скопируйте строку из computer.txt. На телефоне отсканируйте phone.svg.',
                 'Copy the line from computer.txt. Scan phone.svg on the phone.'))
    return True


def parse(argv):
    parser = argparse.ArgumentParser(description=tr('Три входа на своём сервере', 'Three entrances on your own server'))
    actions = parser.add_subparsers(dest='action', required=True)
    for name in ACTIONS:
        command = actions.add_parser(name)
        command.add_argument('address')
        command.add_argument('--identity', default='~/.ssh/id_ed25519')
        command.add_argument('--user', default='root')
        command.add_argument('--ssh-port', type=int, default=22)
        if name in ('install', 'rotate'):
            command.add_argument('--cover', required=True)
            command.add_argument('--port', type=int, default=443, required=name == 'rotate')
            command.add_argument('--awg-port', type=int, default=51820, required=name == 'rotate')
            command.add_argument('--out', type=Path)
    return parser.parse_args(argv)


def main(argv=None):
    try:
        if asyncio.run(execute(parse(argv))):
            print(tr('Готово.', 'Done.'))
        else:
            print(tr('Отменено.', 'Cancelled.'))
        return 0
    except (EOFError, KeyboardInterrupt):
        return 130
    except (UnblockError, OSError, ValueError, RecursionError) as error:
        code = error.code if isinstance(error, UnblockError) else 'input_or_file_error'
        print(tr('Не удалось выполнить команду.', 'Could not complete the command.'), code, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
