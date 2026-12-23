"""Use a saved system VPN by UUID on Linux (NetworkManager), macOS (SystemConfiguration) or Windows (RAS)."""
from __future__ import annotations

import argparse
from contextlib import contextmanager, suppress
import json
import os
from pathlib import Path
import secrets
import stat
import sys

from .linux.host_vpn import Identity, NetworkManager, Profile, Session, profile_uuid
from .exits import VpnError


_RECEIPT = 'activation.json'
_MESSAGES = {
    'personal_bundle': 'Check the Personal VPN app, permissions and Workbench version.',
    'personal_location': 'Install Proxy Workbench VPN.app under /Applications or ~/Applications.',
    'personal_signature': 'Personal VPN publisher, capability or launch could not be verified.',
    'personal_team': 'Supply the expected Apple Developer Team ID from a trusted source.',
    'invalid_uuid': 'Use the complete profile UUID from host-vpn list.',
    'invalid_timeout': 'Choose a timeout from 1 to 120 seconds.',
    'confirmation_required': 'Review the UUID and repeat with --confirm to change the connection.',
    'unsupported_platform': 'This command needs Linux with NetworkManager, macOS with SystemConfiguration or Windows with RAS.',
    'ordinary_user_required': 'Run Workbench as your regular user without privilege elevation.',
    'win_unavailable': 'Cannot verify Windows RAS data. Check VPN status in Windows Settings.',
    'win_profile': 'Choose a unique, saved personal Windows VPN UUID from host-vpn list.',
    'win_identity': 'Cannot verify the original Windows RAS session. Check Windows Settings. No stop was sent.',
    'win_channel': 'Windows session control is unavailable. Check the VPN in Windows Settings.',
    'win_activation': 'Windows VPN dialog cancelled or connection failed. Check Windows Settings.',
    'win_stop': 'Windows did not confirm the stop. Check the first terminal and Windows Settings.',
    'win_interrupted': 'Command interrupted. Check the VPN in Windows Settings before retrying.',
    'mac_unavailable': 'Cannot read system VPN services. Check System Settings and your account permissions.',
    'mac_profile': 'Choose an enabled system VPN service UUID from host-vpn list.',
    'mac_activation': 'macOS did not confirm activation. Check the saved VPN in System Settings.',
    'mac_identity': 'Cannot identify the same VPN activation. No stop was sent. Check System Settings.',
    'mac_shared': 'macOS did not confirm disconnection. Another client may still need the VPN. Check System Settings.',
    'mac_interrupted': 'The Workbench connection holder ended. Check VPN status in System Settings.',
    'mac_storage': 'The private macOS connection channel is unavailable. Check your login and System Settings.',
    'nmcli_unavailable': 'The system nmcli executable is unavailable.',
    'busctl_unavailable': 'The system busctl executable is unavailable.',
    'unsupported_tools': 'The system tools do not support the required NetworkManager fields or JSON output.',
    'manager_unavailable': 'Cannot read NetworkManager on the system bus. Check the service and your permissions.',
    'permission_denied': 'NetworkManager denied the operation. Check your user permissions in network settings.',
    'credentials_required': 'The profile needs credentials. Configure them in your system VPN settings.',
    'base_connection_missing': 'Connect to a suitable base network first.',
    'plugin_unavailable': 'Check the VPN plugin for this profile in NetworkManager.',
    'ambiguous_profile': 'NetworkManager returned an ambiguous profile. Resolve duplicate UUIDs in network settings.',
    'temporary_profile': 'Select a saved, user-configured profile in NetworkManager.',
    'profile_unavailable': 'That UUID is not a visible VPN or WireGuard profile. Refresh host-vpn list.',
    'already_active': 'This profile already has an activation. Workbench will not take ownership.',
    'tunnel_conflict': 'Another VPN or tunnel is active or transitioning. Review host-vpn status.',
    'not_owned': 'No matching Workbench activation. Use the original connection manager.',
    'session_ended': 'The Workbench activation already ended. Any replacement was left untouched. Run host-vpn status.',
    'manager_changed': 'The system bus or NetworkManager restarted. No previous session can be claimed.',
    'state_changed': 'The connection identity changed during the operation. Read host-vpn status again.',
    'storage_unavailable': 'Private runtime storage is unavailable. Use the same signed-in Linux user.',
    'invalid_receipt': 'The local activation receipt cannot be trusted. Check the connection in NetworkManager.',
    'busy': 'Another Workbench VPN command is running. Wait for it to finish.',
    'activation_failed': 'The activation ended before it became active. Check the VPN plugin and saved credentials.',
    'operation_failed': 'NetworkManager rejected the requested change. Check host-vpn status.',
    'connect_pending': 'Activation has not completed. Use status or disconnect with the same UUID.',
    'disconnect_pending': 'Deactivation has not completed. Check status before trying again.',
    'outcome_unknown': 'A change may have started. Check NetworkManager before issuing another command.',
    'receipt_rollback': 'Could not save ownership. Workbench cancelled its new activation and confirmed it stopped.',
    'receipt_lost': 'Could not save ownership or confirm cancellation. Check NetworkManager immediately.',
    'interrupted': 'Command interrupted. Check NetworkManager before retrying.',
}


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, '{"ok":false,"code":"invalid_arguments","message":"Use host-vpn --help."}\n')


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error('duplicate option')
        setattr(namespace, self.dest, values)


def _parser():
    parser = _Parser(prog='proxy-workbench host-vpn', description=__doc__, allow_abbrev=False)
    parser.add_argument('--json', action='store_true', help='print a machine-readable report')
    commands = parser.add_subparsers(dest='operation', required=True)
    for name, help_text in (
        ('list', 'show visible VPN and WireGuard profile UUIDs without names or credentials'),
        ('status', 'read live activation state and Workbench ownership'),
        ('connect', 'activate one saved profile (Windows and macOS keep this command in the foreground)'),
        ('disconnect', 'stop only the Workbench activation of the specified UUID'),
    ):
        sub = commands.add_parser(name, help=help_text, allow_abbrev=False)
        sub.add_argument('--json', action='store_true', default=argparse.SUPPRESS)
        change = name in ('connect', 'disconnect')
        if name != 'list':
            sub.add_argument('--uuid', action=_Once, required=change, help='complete system VPN profile UUID')
        if change:
            sub.add_argument('--confirm', action='store_true', help='confirm this network change')
            sub.add_argument('--timeout', action=_Once, type=int, help='wait for state change, 1–120 seconds (default 30)')
    native = commands.add_parser('personal', allow_abbrev=False,
                                 help='inspect or open the separate macOS IKEv2 app without connecting')
    native.add_argument('--app', required=True, action=_Once, metavar='APP')
    native.add_argument('--team-id', action=_Once, metavar='TEAM')
    native.add_argument('--open', action='store_true', help='open a publisher-verified installed app')
    native.add_argument('--json', action='store_true', default=argparse.SUPPRESS)
    return parser


@contextmanager
def _runtime(*, create):
    """Lock a private, per-login directory. Listing never creates a directory."""
    import fcntl

    uid = os.geteuid()
    path = Path(os.environ.get('XDG_RUNTIME_DIR') or f'/run/user/{uid}')
    if not path.is_absolute() or path.anchor != '/' or '..' in path.parts:
        raise VpnError('storage_unavailable')
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    directory = None
    try:
        try:
            base = os.open(path, flags)
        except FileNotFoundError:
            if create:
                raise
            yield None
            return
        try:
            info = os.fstat(base)
            if info.st_uid != uid or info.st_mode & 0o077:
                raise VpnError('storage_unavailable')
            name = 'proxy-workbench-host-vpn'
            if create:
                with suppress(FileExistsError):
                    os.mkdir(name, 0o700, dir_fd=base)
            try:
                directory = os.open(name, flags, dir_fd=base)
            except FileNotFoundError:
                if create:
                    raise
        finally:
            os.close(base)
        if directory is not None:
            info = os.fstat(directory)
            if info.st_uid != uid or info.st_mode & 0o077:
                raise VpnError('storage_unavailable')
            try:
                mode = fcntl.LOCK_EX if create else fcntl.LOCK_SH
                fcntl.flock(directory, mode | fcntl.LOCK_NB)
            except BlockingIOError:
                raise VpnError('busy') from None
        yield directory
    except OSError:
        raise VpnError('storage_unavailable') from None
    finally:
        if directory is not None:
            os.close(directory)


def _load(directory):
    if directory is None:
        return None
    try:
        fd = os.open(_RECEIPT, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    except FileNotFoundError:
        return None
    try:
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid()
                    or info.st_mode & 0o7077 or not 0 < info.st_size <= 2048):
                raise ValueError
            raw = stream.read(2049)
        row = json.loads(raw.decode('ascii'))
        if (type(row) is not dict or set(row) != {'schema', 'uid', 'bus', 'owner', 'uuid', 'kind', 'settings', 'active'}
                or type(row['schema']) is not int or row['schema'] != 1
                or type(row['uid']) is not int or row['uid'] != os.geteuid()
                or len(raw) != info.st_size or json.dumps(row, sort_keys=True).encode('ascii') != raw):
            raise ValueError
        session = Session(Identity(row['bus'], row['owner']),
                          Profile(row['uuid'], row['kind'], row['settings']), row['active'])
        if not session.valid():
            raise ValueError
        return session
    except (ValueError, KeyError, TypeError, RecursionError):
        raise VpnError('invalid_receipt') from None


def _save(directory, session):
    row = dict(schema=1, uid=os.geteuid(), bus=session.manager.bus, owner=session.manager.owner,
               uuid=session.profile.uuid, kind=session.profile.kind, settings=session.profile.path, active=session.path)
    name = '.new-' + secrets.token_hex(12)
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(json.dumps(row, sort_keys=True).encode('ascii'))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, _RECEIPT, src_dir_fd=directory, dst_dir_fd=directory)
        os.fsync(directory)
    finally:
        with suppress(FileNotFoundError):
            os.unlink(name, dir_fd=directory)


def _forget(directory, session):
    if _load(directory) != session:
        raise VpnError('state_changed')
    os.unlink(_RECEIPT, dir_fd=directory)
    os.fsync(directory)


def _inspect(manager, uuid):
    # A missing receipt never authorizes adoption. Still report live state
    # when login storage cannot be read or a writer is completing a change.
    storage = 'ok'
    try:
        with _runtime(create=False) as directory:
            saved = _load(directory)
    except VpnError as exc:
        saved = None
        storage = exc.code
    profiles = manager.profiles()
    active, other = manager.active()
    if saved is not None and saved not in active:
        storage = 'stale'
    rows = []
    for session, state in active.items():
        profile = session.profile
        if uuid is None or profile.uuid == uuid:
            rows.append(dict(uuid=profile.uuid, type=profile.kind, state=state,
                             managed_by_workbench=session == saved))
    for profile in profiles.values():
        if (uuid is None or profile.uuid == uuid) and not any(s.profile == profile for s in active):
            rows.append(dict(uuid=profile.uuid, type=profile.kind, state='inactive', managed_by_workbench=False))
    if uuid is not None and not rows:
        raise VpnError('profile_unavailable')
    return dict(profiles=sorted(rows, key=lambda row: (row['uuid'], row['state'])),
                active_profiles=len(active), other_tunnels=other, ownership=storage)


def _connect(manager, directory, uuid, timeout, *, reviewed=None):
    profile = manager.profiles().get(uuid)
    if profile is None:
        raise VpnError('profile_unavailable')
    if reviewed is not None and profile != reviewed[0]:
        raise VpnError('state_changed')
    session = manager.activate(profile, version=reviewed[1]) if reviewed is not None else manager.activate(profile)
    # Save the returned active object before polling. An activation that
    # outlives this CLI call can still be stopped with the same UUID.
    try:
        _save(directory, session)
    except OSError:
        try:
            manager.deactivate(session)
            manager.wait(session, stopping=True, timeout=timeout)
        except VpnError:
            raise VpnError('receipt_lost') from None
        raise VpnError('receipt_rollback') from None
    try:
        state = manager.wait(session, stopping=False, timeout=timeout)
    except VpnError as exc:
        if exc.code == 'activation_failed':
            _forget(directory, session)
        raise
    return dict(uuid=uuid, type=profile.kind, state=state, managed_by_workbench=True)


def _disconnect(manager, directory, saved, uuid, timeout, *, expected_state=None):
    if saved is None or saved.profile.uuid != uuid:
        raise VpnError('not_owned')
    if saved.manager != manager.identity:
        raise VpnError('manager_changed')
    stopped = (manager.deactivate(saved, expected_state=expected_state)
               if expected_state is not None else manager.deactivate(saved))
    if not stopped:
        _forget(directory, saved)
        raise VpnError('session_ended')
    state = manager.wait(saved, stopping=True, timeout=timeout)
    _forget(directory, saved)
    return dict(uuid=uuid, type=saved.profile.kind, state=state, managed_by_workbench=False)


def _execute(args):
    if args.operation == 'personal':
        from .macos import personal_app as personal_vpn_macos
        return personal_vpn_macos.inspect(args.app, team=args.team_id, launch=args.open)
    uuid = profile_uuid(args.uuid) if getattr(args, 'uuid', None) is not None else None
    change = args.operation in ('connect', 'disconnect')
    if change and args.confirm is not True:
        raise VpnError('confirmation_required')
    timeout = args.timeout if change and args.timeout is not None else 30
    if not 1 <= timeout <= 120:
        raise VpnError('invalid_timeout')
    if sys.platform in ('darwin', 'win32'):
        if sys.platform == 'win32':
            from .windows import host_vpn as holder
        else:
            from .macos import host_vpn as holder

        def ready(result):
            _print(dict(ok=True, operation=args.operation, **result), args.json)
            if not args.json:
                print('Keep this command open. Use host-vpn disconnect in another terminal.')
            sys.stdout.flush()

        return holder.execute(args.operation, uuid, timeout, ready,
                              confirmed=getattr(args, 'confirm', False))
    if not change:
        return _inspect(NetworkManager(), uuid)
    manager = NetworkManager()
    with _runtime(create=True) as directory:
        saved = _load(directory)
        if args.operation == 'connect':
            return _connect(manager, directory, uuid, timeout)
        return _disconnect(manager, directory, saved, uuid, timeout)


def _print(report, as_json):
    if as_json:
        print(json.dumps(report, sort_keys=True))
    elif not report['ok']:
        print(report['message'], file=sys.stderr)
    elif report['operation'] == 'personal':
        publisher = 'publisher verified' if report['publisher_verified'] else 'publisher not verified'
        print(f"Proxy Workbench VPN {report['version']} (IKEv2), {publisher}.")
        print('Open request sent.' if report['opened'] else 'Inspection only. No connection requested.')
    elif 'profiles' in report:
        print('UUID                                  TYPE        STATE           WORKBENCH SESSION')
        for row in report['profiles']:
            owned = 'yes' if row['managed_by_workbench'] else 'no'
            print(f"{row['uuid']}  {row['type']:<10}  {row['state']:<14}  {owned}")
        if not report['profiles']:
            print('No visible VPN or WireGuard profiles.')
        if report['other_tunnels'] is None:
            print(f"{report['active_profiles']} active or transitioning system VPN connections.")
        else:
            print(f"{report['active_profiles']} active VPN/WireGuard connections. {report['other_tunnels']} other tunnels.")
        if report['ownership'] != 'ok':
            print('Local ownership record is ' + report['ownership'] + '.')
    else:
        print(f"{report['type']} {report['uuid']} — {report['state']}")


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        result = _execute(args)
        if result is None:  # The holder already emitted the activation report.
            return 0
        report = dict(ok=True, operation=args.operation, **result)
    except VpnError as exc:
        code = exc.code if exc.code in _MESSAGES else 'operation_failed'
        report = dict(ok=False, operation=args.operation, code=code, message=_MESSAGES[code])
    except KeyboardInterrupt:
        code = {'darwin': 'mac_interrupted', 'win32': 'win_interrupted'}.get(sys.platform, 'interrupted')
        report = dict(ok=False, operation=args.operation, code=code, message=_MESSAGES[code])
    _print(report, args.json)
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
