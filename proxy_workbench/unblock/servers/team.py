"""Small team on a dedicated Linux host. Run with python -m proxy_workbench.unblock.servers.team."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, suppress
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import re
import signal
import socket
import sqlite3
import stat
import sys
import threading
import time

from proxy_workbench.base import local_files, maintenance
from proxy_workbench.base.i18n import tr
from proxy_workbench.vpn.exits import VpnError
from ..nodes.model import UnblockError
from ..sharing import friend
from . import portmap, unit as server_unit
from .team_access import Bindings, name


MAX_PEOPLE = 10
MAX_DEVICES = 3
_ERRORS = (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError, OSError, sqlite3.Error)


def _check(condition, code='invalid_team'):
    if not condition:
        raise UnblockError(code)


def _private(path, *, folder=False, lock=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if folder:
            raise
        return
    _check(info.st_uid == os.geteuid() and not info.st_mode & (0o022 if lock else 0o077) and (
        stat.S_ISDIR(info.st_mode) if folder else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    ), 'unsafe_path')


class _Direct(portmap.PortMap):
    """The host already has its public address. Never discover or change router rules."""

    def __init__(self, address, port):
        super().__init__(gateways={})
        self.address, self.port = address, port

    def open(self, wanted):
        _check(wanted == [('tcp', self.port, self.port)], 'port_busy')
        self.mappings = [portmap.Mapping('tcp', self.port, self.port, self.address, 'direct', confirmed=False)]
        return portmap.Opened(self.address, tuple(self.mappings))


def _ipv4(address, own):
    # A dual-stack host could otherwise present two different addresses to the same site.
    return ':' not in address and portmap.allowed(address, own)


class Team:
    def __init__(self, data):
        self.data = data
        root = data / 'team'
        _private(root / 'unblock' / 'friend.json')
        _private(root / 'unblock' / 'friend.lock', lock=True)
        self.sharing = friend.Sharing(root, core=lambda _: friend._start_core(data),
                                      relay=lambda: friend.Relay(permit=_ipv4))
        self._validate()

    def _validate(self):
        sharing = self.sharing
        members = {}
        for ident, row in sharing.guests.items():
            _check(re.fullmatch('g[0-9a-f]{8}', ident) and type(row['name']) is str)
            member, device = map(name, row['name'].split('/'))
            devices = members.setdefault(member, set())
            _check(device not in devices and len(devices) < MAX_DEVICES)
            devices.add(device)
            limits = row['limits']
            _check(limits.devices == 1 and limits.days and limits.mbit and limits.mb_per_day)
            _check(row['seen'] is None or type(row['seen']) in (int, float) and 0 <= row['seen'] < 253402300800)
            for key in ('used', 'total', 'expires', 'day'):
                _check(type(row[key]) is int and 0 <= row[key] < 2**63)
            _check(row['expires'] < 253402300800)
        _check(len(members) <= MAX_PEOPLE)
        plan = sharing.plan
        if plan:
            _check(sharing.settings and not plan.domain and not plan.hysteria_port)
            _check(set(sharing.guests) <= {user.name for user in plan.users})
            _check(len({user.uuid for user in plan.users}) == len(plan.users))
            _check(all(re.fullmatch('g[0-9a-f]{8}', user.name) for user in plan.users))

    def _bindings(self):
        _private(self.data / 'team' / 'access.json')
        return Bindings(self.data)

    def _devices(self, member):
        return {row['name'].split('/')[1]: ident for ident, row in self.sharing.guests.items()
                if row['name'].split('/')[0] == member}

    def roster(self):
        state = self.sharing.state()
        people = {}
        for guest in state['guests']:
            member, device = guest['name'].split('/')
            expires = datetime.fromtimestamp(guest['expires'], timezone.utc).isoformat()
            people.setdefault(member, {})[device] = dict(
                status=guest['status'], expires=expires, used_mb=round(guest['used_today'] / 1e6, 3),
                daily_mb=guest['limits']['mb_per_day'], mbit=guest['limits']['mbit'],
                connections=guest['connections'])
        bindings = self._bindings()
        return dict(ok=True, phase=state['phase'], people=[
            dict(member=member, devices=people.get(member, {}), access=bindings.for_member(member))
            for member in sorted(people.keys() | set(bindings.owners.values()))])

    def add(self, member, device, mb, days, mbit):
        people = {row['member'] for row in self.roster()['people']}
        devices = self._devices(member)
        _check(member in people or len(people) < MAX_PEOPLE, 'team_full')
        _check(member not in people or devices, 'finish_revocation')
        _check(device not in devices, 'device_exists')
        _check(len(devices) < MAX_DEVICES, 'device_limit')
        limits = friend.Limits(mb_per_day=mb, days=days, mbit=mbit, devices=1)
        self.sharing.add_guest(f'{name(member)}/{name(device)}', limits)

    def invite(self, member, device):
        ident = self._devices(member).get(device)
        _check(ident, 'unknown_device')
        guest = next(row for row in self.sharing.state()['guests'] if row['id'] == ident)
        _check(guest['status'] != 'expired', 'expired')
        invitation = self.sharing.invite(ident)
        filename = f'{member}.{device}.txt'
        local_files.publish_private_file(self.data / 'team' / filename, (invitation['link'] + '\n').encode())
        return dict(ok=True, file='team/' + filename)

    def set_limits(self, member, device, mb, days, mbit):
        _check(any(value is not None for value in (mb, days, mbit)), 'invalid_arguments')
        ident = self._devices(member).get(device)
        _check(ident, 'unknown_device')
        current = self.sharing.guests[ident]['limits']
        limits = friend.Limits(
            mb_per_day=current.mb_per_day if mb is None else mb,
            days=current.days if days is None else days,
            mbit=current.mbit if mbit is None else mbit,
            devices=1,
        )
        self.sharing.set_limits(ident, limits)

    def _remove_invite(self, member, device):
        """The name of a file that could not be deleted. Its link opens nothing any more."""
        filename = f'team/{member}.{device}.txt'
        invite_path = self.data / filename
        try:
            _private(invite_path)
            invite_path.unlink(missing_ok=True)
        except (UnblockError, OSError):
            return filename

    def leave(self, member, confirm):
        devices = self._devices(name(member))
        try:
            bindings = self._bindings()
        except (UnblockError, *_ERRORS):
            bindings = None
        access = bindings.for_member(member) if bindings else {}
        _check(devices or access or bindings is None, 'unknown_member')
        if not confirm:
            return dict(ok=bindings is not None, preview=True, member=member, devices=sorted(devices),
                        access=access, access_unreadable=bindings is None)

        closed = dict(devices=[], grant=[], api=[])
        failed = dict(devices=[], grant=[], api=[])
        left = []
        # Revoke the actual server keys first, even when a separate store is unavailable.
        for device, ident in devices.items():
            try:
                self.sharing.revoke(ident)
            except (UnblockError, *_ERRORS):
                failed['devices'].append(device)
            else:
                closed['devices'].append(device)
                if kept := self._remove_invite(member, device):
                    left.append(kept)
        if bindings is None:
            failed['bindings'] = 'unreadable'
        else:
            try:
                bindings.revoke(member, closed, failed)
            except (UnblockError, *_ERRORS):
                failed['bindings'] = 'check_store'
        return dict(ok=not any(failed.values()), member=member, closed=closed, failed=failed, left=left)

    def serve(self, address, port, cover, confirm):
        _check(portmap.address_kind(address) == 'public' and ipaddress.ip_address(address).version == 4,
               'invalid_address')
        _check(1024 <= port <= 65535, 'invalid_port')
        sharing = self.sharing
        _check(sharing.guests, 'empty_team')
        settings = friend.Settings(port=port, public_host=address, cover=cover, title='Team', hysteria=False,
                                   guests=tuple(row['name'] for row in sharing.guests.values()))
        if sharing.plan:
            # Do not silently invalidate links or fall back to another port.
            _check((address, port, settings.cover) == (sharing.plan.address, sharing.plan.port, sharing.plan.cover),
                   'server_changed')
        review = dict(self.roster(), address=address, tcp=port, cover=settings.cover, preview=not confirm)
        if confirm:
            sharing.ports = _Direct(address, port)
            sharing.internal = dict(tcp=port)
            sharing.start(sharing.preview(settings)['confirm'])
            review['phase'] = sharing.state()['phase']
        return review

    def command(self, args):
        if args.action == 'leave':
            return self.leave(args.member, args.confirm)
        if args.action == 'invite':
            return self.invite(args.member, args.device)
        if args.action == 'add':
            self.add(args.member, args.device, args.mb, args.days, args.mbit)
        if args.action == 'limits':
            self.set_limits(args.member, args.device, args.mb, args.days, args.mbit)
        if args.action == 'bind':
            _check(self._devices(args.member), 'unknown_member')
            self._bindings().bind(args.member, args.id)
        return self.roster()


def _table(result):
    states = dict(active=tr('доступно', 'active'), expired=tr('срок истёк', 'expired'),
                  daily_limit=tr('лимит исчерпан', 'daily limit'))
    print(tr('Состояние', 'State'), result['phase'])
    print(tr('Человек          Устройство       Сегодня, МБ       Мбит/с  До (UTC)          Доступ',
             'Member           Device           Today, MB         Mbit/s  Until (UTC)       Access'))
    for row in result['people']:
        for device, info in row['devices'].items():
            quota = f"{info['used_mb']}/{info['daily_mb']}"
            until = info['expires'][:16].replace('T', ' ')
            status = states.get(info['status'], info['status'])
            print(f"{row['member']:16} {device:16} {quota:17} {info['mbit']:<7} {until}  {status}")
        for ident, kind in row['access'].items():
            print(f"{row['member']:16} {kind:16} {ident}")


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UnblockError('invalid_arguments')


def _parser():
    parser = _Parser(prog='python -m proxy_workbench.unblock.servers.team', allow_abbrev=False,
                     description=tr('Команда на своём сервере Linux', 'Team on your own Linux server'))
    parser.add_argument('--data', type=Path, required=True, help=tr('личная папка данных', 'private data folder'))
    actions = parser.add_subparsers(dest='action', required=True)
    for action, help_text in (
        ('add', tr('добавить устройство', 'add a device')),
        ('limits', tr('обновить лимиты или срок устройства', 'update limits or expiry for a device')),
        ('list', tr('показать людей и лимиты', 'list people and limits')),
        ('bind', tr('привязать ID подписки или гостевого ключа API', 'link a grant or guest API key ID')),
        ('invite', tr('сохранить личное приглашение', 'save a private invitation')),
        ('leave', tr('закрыть все доступы сотрудника', 'revoke all access for one member')),
        ('serve', tr('показать параметры или начать раздачу', 'preview or start sharing')),
        ('service', tr('показать файл службы systemd', 'print a systemd service unit')),
        ('stop', tr('остановить раздачу', 'stop sharing')),
    ):
        sub = actions.add_parser(action, help=help_text, allow_abbrev=False)
        if action in ('add', 'limits', 'bind', 'invite', 'leave'):
            sub.add_argument('member', type=name)
        if action in ('add', 'limits', 'invite'):
            sub.add_argument('device', type=name)
        if action == 'add':
            sub.add_argument('--mb', type=int, default=5000)
            sub.add_argument('--days', type=int, default=30)
            sub.add_argument('--mbit', type=int, default=25)
        if action == 'limits':
            sub.add_argument('--mb', type=int, default=None)
            sub.add_argument('--days', type=int, default=None)
            sub.add_argument('--mbit', type=int, default=None)
        if action == 'bind':
            sub.add_argument('id')
        if action == 'list':
            sub.add_argument('--json', action='store_true')
        if action in ('serve', 'service'):
            sub.add_argument('--address', required=True)
            sub.add_argument('--port', type=int, default=8443)
            sub.add_argument('--cover', required=True)
        if action in ('leave', 'serve'):
            sub.add_argument('--confirm', action='store_true', help=tr('применить изменения', 'apply the changes'))
    return parser


def _unit(data, address, port, cover):
    _check(portmap.address_kind(address) == 'public' and ipaddress.ip_address(address).version == 4,
           'invalid_address')
    _check(1024 <= port <= 65535, 'invalid_port')
    cover = friend.server._cover(cover)
    command, folder = server_unit.program()
    if not getattr(sys, 'frozen', False):
        command = [sys.executable]
    exec_args = [
        *command, '-m', 'proxy_workbench.unblock.servers.team',
        '--data', str(data),
        'serve', '--address', address, '--port', str(port), '--cover', cover, '--confirm',
    ]
    user = server_unit.user()
    lines = [
        '# ' + tr('Создано командой proxy_workbench.unblock.servers.team service.',
                  'Made by proxy_workbench.unblock.servers.team service.'),
        '[Unit]',
        'Description=Proxy Workbench Team Server',
        'Wants=network-online.target',
        'After=network-online.target',
        '',
        '[Service]',
        'Type=exec',
    ]
    if user:
        lines.append(f'User={user}')
    if folder:
        lines.append('WorkingDirectory=' + folder.replace('%', '%%'))
    lines += [
        'ExecStart=' + ' '.join(map(server_unit._quoted, exec_args)),
        'Restart=on-failure',
        'RestartSec=15',
        'SuccessExitStatus=130',
        'KillMode=process',
        'TimeoutStopSec=30',
        'UMask=0077',
        '',
        '[Install]',
        'WantedBy=multi-user.target',
    ]
    return '\n'.join(lines) + '\n'


def _failure(exc):
    code = exc.code if isinstance(exc, (UnblockError, VpnError)) else 'invalid_team'
    if isinstance(exc, FileExistsError):
        code = 'file_exists'
    return dict(ok=False, error=code)


def _read(sock, limit):
    deadline = time.monotonic() + sock.gettimeout()
    raw = bytearray()
    while not raw.endswith(b'\n'):
        left = deadline - time.monotonic()
        _check(left > 0 and len(raw) < limit, 'invalid_message')
        sock.settimeout(left)
        part = sock.recv(limit - len(raw))
        _check(part, 'invalid_message')
        raw.extend(part)
    return json.loads(raw)


def _send(sock, item):
    sock.sendall(json.dumps(item).encode('ascii') + b'\n')


def _remote(path, words):
    info = path.lstat()
    _check(stat.S_ISSOCK(info.st_mode) and info.st_uid == os.geteuid(), 'unsafe_path')
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(90)
        sock.connect(str(path))
        _send(sock, words)
        result = _read(sock, 32768)
        _check(type(result) is dict and type(result.get('ok')) is bool, 'invalid_message')
        return result


def _serve(team, path, args):
    # The control socket is inside an owner-only directory. No TCP admin listener.
    with socket.socket(socket.AF_UNIX) as listener, ExitStack() as cleanup:
        if path.exists() or path.is_symlink():
            _check(stat.S_ISSOCK(path.lstat().st_mode), 'unsafe_path')
            path.unlink()  # A previous process died while it held the lock.
        listener.bind(str(path))
        os.chmod(path, 0o600)
        cleanup.callback(path.unlink, missing_ok=True)
        listener.listen(4)
        listener.settimeout(0.5)
        stopping = threading.Event()
        if threading.current_thread() is threading.main_thread():
            previous = signal.signal(signal.SIGTERM, lambda *_: stopping.set())
            cleanup.callback(signal.signal, signal.SIGTERM, previous)
        review = team.serve(args.address, args.port, args.cover, True)
        cleanup.callback(team.sharing.close)
        print(json.dumps(review, indent=2), flush=True)
        while not stopping.is_set():
            try:
                peer, _ = listener.accept()
            except TimeoutError:
                continue
            with peer:
                peer.settimeout(3)
                try:
                    words = _read(peer, 4096)
                    _check(type(words) is list and len(words) <= 24 and all(type(word) is str for word in words)
                           and not set(words) & {'--help', '-h'}, 'invalid_message')
                    command = _parser().parse_args(words)
                    _check(command.action not in ('serve', 'service'), 'already_running')
                    if command.action == 'stop':
                        team.sharing.stop()
                        with suppress(OSError):
                            _send(peer, dict(ok=True, phase='stopped'))
                        return dict(ok=True, phase='stopped')
                    result = team.command(command)
                except (UnblockError, VpnError, *_ERRORS) as exc:
                    result = _failure(exc)
                with suppress(OSError):
                    _send(peer, result)
        team.sharing.stop()
        return dict(ok=True, phase='stopped')


def run(words, args=None):
    _check(os.name == 'posix', 'unsupported_platform')
    args = args or _parser().parse_args(words)
    data = local_files.local_path(args.data)
    if args.action == 'service':
        return dict(ok=True, unit=_unit(data, args.address, args.port, args.cover))
    _private(data, folder=True)
    root = data / 'team'
    for folder in (root, root / 'unblock'):
        folder.mkdir(mode=0o700, exist_ok=True)
        _private(folder, folder=True)
    path = root / 'control.sock'
    _private(root / 'owner.lock', lock=True)
    with ExitStack() as stack:
        try:
            stack.enter_context(maintenance.exclusive_lock(root / 'owner.lock'))
        except maintenance.DataBusy:
            return _remote(path, words)
        if args.action == 'stop':
            return dict(ok=True, phase='stopped')
        team = Team(data)
        if args.action == 'serve':
            if not args.confirm:
                return team.serve(args.address, args.port, args.cover, False)
            return _serve(team, path, args)
        return team.command(args)


def main(argv=None):
    try:
        words = sys.argv[1:] if argv is None else argv
        args = _parser().parse_args(words)
        result = run(words, args)
        if result['ok'] and args.action == 'service':
            print(result['unit'], end='')
            return 0
        if result['ok'] and args.action == 'list' and not args.json:
            _table(result)
            return 0
    except (UnblockError, VpnError, maintenance.DataBusy, *_ERRORS) as exc:
        result = _failure(exc)
    except KeyboardInterrupt:
        return 130
    print(json.dumps(result, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
