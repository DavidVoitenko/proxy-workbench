"""Register one reviewed personal WireGuard profile, in memory and disconnected.

No external process ever receives key material or a user-controlled command.
Only the validated subset reserialized by wireguard_nm enters libnm.
"""
from __future__ import annotations

from contextlib import ExitStack, nullcontext
import hashlib
import hmac
import ipaddress
import json
import os
import re
import sys
import time
import uuid

from proxy_workbench.base import local_files as corporate_bundle
from . import nm as wireguard_nm
from ..exits import VpnError
from .profile import WireGuardProfileError as Refusal, audit, parse

_NM = 'org.freedesktop.NetworkManager'
_SETTINGS = _NM + '.Settings'
_PATH = '/org/freedesktop/NetworkManager/Settings'
_BUS = 'org.freedesktop.DBus'
_REVIEW = re.compile(r'm1\.([0-9]{10})\.([0-9a-f]{32})\.([0-9a-f]{64})')
_MEMORY_BLOCK_AUTOCONNECT = 0x02 | 0x20


def _local_user():
    if not sys.platform.startswith('linux'):
        raise Refusal('linux_required')
    if not os.getuid() or os.getuid() != os.geteuid() or os.getgid() != os.getegid():
        raise Refusal('ordinary_user_required')
    import pwd
    user = pwd.getpwuid(os.getuid()).pw_name
    if not wireguard_nm._LOGIN.fullmatch(user) or user == 'root':
        raise Refusal('invalid_nm_user')
    return user


def _bindings():
    try:
        import gi
        gi.require_version('NM', '1.0')
        from gi.repository import Gio, GLib, NM
        if not hasattr(NM, 'keyfile_read'):
            raise ImportError
    except (ImportError, ValueError, AttributeError):
        raise Refusal('libnm_required') from None
    return Gio, GLib, NM


def _check_settings(data, profile, identifier, user, *, include_secrets):
    conn = data['connection']
    name = 'pwbwg-' + identifier.hex[:9]
    if (conn['uuid'] != str(identifier) or conn['type'] != 'wireguard'
            or conn['id'] != name or conn['interface-name'] != name
            or conn.get('autoconnect') is not False or conn['permissions'] != ['user:' + user + ':']):
        raise Refusal('nm_profile_mismatch')
    wire = data['wireguard']
    peers = wire.get('peers', ())
    if len(peers) != 1:
        raise Refusal('nm_profile_mismatch')
    peer = peers[0]
    host = profile.endpoint_host
    if ':' in host:
        host = '[' + host + ']'
    if (wire.get('peer-routes', True) is not True or peer['public-key'] != profile.public_key
            or peer.get('endpoint') != f'{host}:{profile.endpoint_port}'
            or set(peer.get('allowed-ips', ())) != set(profile.allowed_ips)
            or peer.get('persistent-keepalive', 0) != (profile.persistent_keepalive or 0)
            or wire.get('mtu', 0) != (profile.mtu or 0)
            or wire.get('listen-port', 0) != (profile.listen_port or 0)):
        raise Refusal('nm_profile_mismatch')
    if include_secrets and (wire.get('private-key') != profile.private_key
                            or peer.get('preshared-key') != profile.preshared_key):
        raise Refusal('nm_secret_mismatch')
    for family in (4, 6):
        group = data['ipv' + str(family)]
        expected = {ipaddress.ip_interface(a) for a in profile.addresses if ipaddress.ip_interface(a).version == family}
        found = {ipaddress.ip_interface(f"{a['address']}/{a['prefix']}") for a in group.get('address-data', ())}
        if group['method'] != ('manual' if expected else 'disabled') or expected != found:
            raise Refusal('nm_profile_mismatch')
        dns = [ip for ip in profile.dns_servers if ipaddress.ip_address(ip).version == family]
        observed = group.get('dns-data')
        if observed is None:
            # Older libnm exposes IPv4 as network-order uint32 and IPv6 as byte arrays.
            legacy = group.get('dns', [])
            if family == 4:
                observed = [str(ipaddress.IPv4Address(n.to_bytes(4, sys.byteorder))) for n in legacy]
            else:
                observed = [str(ipaddress.IPv6Address(bytes(n))) for n in legacy]
        if observed != dns:
            raise Refusal('nm_dns_not_preserved')
        if expected and list(profile.search_domains) != group.get('dns-search', []):
            raise Refusal('nm_dns_not_preserved')


def _serialize(GLib, NM, payload, profile, identifier, user):
    try:
        keyfile = GLib.KeyFile.new()
        keyfile.load_from_data(payload.decode('ascii'), len(payload), GLib.KeyFileFlags.NONE)
        connection = NM.keyfile_read(keyfile, '/', NM.KeyfileHandlerFlags.NONE, None)
        if not connection.verify() or not connection.verify_secrets():
            raise Refusal('nm_invalid_profile')
        settings = connection.to_dbus(NM.ConnectionSerializationFlags.ALL)
        _check_settings(settings.unpack(), profile, identifier, user, include_secrets=True)
        return settings
    except Refusal:
        raise
    except Exception:
        raise Refusal('nm_invalid_profile') from None


def _system_bus(Gio):
    bus_flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
    return Gio.DBusConnection.new_for_address_sync('unix:path=/run/dbus/system_bus_socket',
                                                   bus_flags, None, None)


def registration_settings(manager, profile):
    """Read only the non-secret settings of a verified in-memory registration."""
    Gio, GLib, _ = _bindings()
    bus = _system_bus(Gio)
    try:
        settings, = bus.call_sync(manager.owner, profile.path, _SETTINGS + '.Connection',
                                  'GetSettings', None, GLib.VariantType.new('(a{sa{sv}})'),
                                  Gio.DBusCallFlags.NO_AUTO_START, 10000, None).unpack()
        if settings['connection']['uuid'] != profile.uuid:
            raise Refusal('nm_profile_mismatch')
        # Last-used time is metadata set by NetworkManager upon activation.
        timestamp = settings['connection'].pop('timestamp', None)
        return settings, timestamp
    finally:
        bus.close_sync(None)


def _add(Gio, GLib, settings, profile, identifier, user, issued, change_guard):
    from ..host_vpn import _runtime
    from ..linux.host_vpn import Identity, Profile
    from .service import record_registration
    info = dict(uuid=str(identifier), activation_requested=False)
    bus = _system_bus(Gio)

    def call(service, path, interface, method, params, signature):
        return bus.call_sync(service, path, interface, method, params, GLib.VariantType.new(signature),
                             Gio.DBusCallFlags.NO_AUTO_START, 10000, None).unpack()

    def version(path):
        try:
            revision, = call(owner, path, _BUS + '.Properties', 'Get',
                             GLib.Variant('(ss)', (_SETTINGS + '.Connection', 'VersionId')), '(v)')
            return revision
        except Exception:
            # Older daemons can still register but cannot authorize a service action.
            return None

    try:
        bus_id, = call(_BUS, '/org/freedesktop/DBus', _BUS, 'GetId', None, '(s)')
        owner, = call(_BUS, '/org/freedesktop/DBus', _BUS, 'GetNameOwner',
                      GLib.Variant('(s)', (_NM,)), '(s)')
        args = GLib.VariantBuilder.new(GLib.VariantType.new('(a{sa{sv}}ua{sv})'))
        args.add_value(settings)
        args.add_value(GLib.Variant('u', _MEMORY_BLOCK_AUTOCONNECT))
        args.add_value(GLib.Variant('a{sv}', {}))
        parameters = args.end()
        with _runtime(create=True) as directory, ExitStack() as files:
            with change_guard():
                if not 0 <= time.time() - issued < wireguard_nm._TTL:
                    raise Refusal('preview_expired')
                try:
                    fd = os.open('wireguard-used-' + identifier.hex,
                                 os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=directory)
                except FileExistsError:
                    raise Refusal('confirmation_used') from None
                files.callback(os.close, fd)
                try:
                    path, _ = call(owner, _PATH, _SETTINGS, 'AddConnection2', parameters, '(oa{sv})')
                except Exception:
                    return dict(info, ok=False, code='registration_unconfirmed', registered=None)
            try:
                if not re.fullmatch(_PATH + '/[0-9]+', path):
                    raise Refusal('unexpected_profile')
                revision = version(path)
                current, = call(owner, path, _SETTINGS + '.Connection', 'GetSettings', None, '(a{sa{sv}})')
                _check_settings(current, profile, identifier, user, include_secrets=False)
                unsaved, = call(owner, path, _BUS + '.Properties', 'Get',
                                GLib.Variant('(ss)', (_SETTINGS + '.Connection', 'Unsaved')), '(v)')
                if unsaved is not True:
                    raise Refusal('unexpected_persistence')
                service = revision is not None
                if service:
                    if revision != version(path):
                        raise Refusal('nm_profile_mismatch')
                    record_registration(fd, Identity(bus_id, owner),
                                        Profile(str(identifier), 'wireguard', path), revision)
            except Exception:
                # A timeout may happen after a commit. Never retry a write, delete
                # a replacement profile or assert that the service did nothing.
                return dict(info, ok=False, code='registration_unconfirmed', registered=None)
        return dict(info, ok=True, code='profile_registered', registered=True, service_available=service,
                    autoconnect=False, persistent=False)
    finally:
        try:
            bus.close_sync(None)
        except Exception:
            pass


def _register(conf, confirm, change_guard):
    user = _local_user()
    path = corporate_bundle.local_path(conf)
    raw, stamp = wireguard_nm._read(path)
    report = audit(raw)
    if not report['ok']:
        return dict(report, registered=False, activation_requested=False)
    if 'allowed_ip_host_bits' in report['warnings']:
        raise Refusal('noncanonical_allowed_ips')
    profile = parse(raw)
    if confirm is None:
        issued, identifier = int(time.time()), uuid.uuid4()
    else:
        match = _REVIEW.fullmatch(confirm)
        if not match:
            raise Refusal('invalid_confirmation')
        issued, identifier = int(match[1]), uuid.UUID(hex=match[2])
        if identifier.version != 4 or not 0 <= time.time() - issued < wireguard_nm._TTL:
            raise Refusal('preview_expired')
    payload = wireguard_nm._keyfile(profile, identifier, user)
    scope = json.dumps(['workbench-wg-register-memory-v1', issued, identifier.hex, user,
                        os.getuid(), str(path), stamp], separators=(',', ':')).encode()
    mac = hmac.new(hashlib.sha256(raw).digest(), scope + b'\0' + payload, hashlib.sha256)
    token = f'm1.{issued}.{identifier.hex}.{mac.hexdigest()}'
    if confirm is not None and not hmac.compare_digest(token, confirm):
        raise Refusal('preview_changed')
    Gio, GLib, NM = _bindings()
    settings = _serialize(GLib, NM, payload, profile, identifier, user)
    if confirm is None:
        return dict(ok=True, code='preview', uuid=str(identifier), register_preview=token,
                    expires_at=issued + wireguard_nm._TTL, summary=report['summary'], warnings=report['warnings'],
                    registered=False, persistent=False, autoconnect=False, activation_requested=False)
    if (raw, stamp) != wireguard_nm._read(corporate_bundle.local_path(conf)):
        raise Refusal('preview_changed')
    return _add(Gio, GLib, settings, profile, identifier, user, issued, change_guard)


def register(conf, confirm=None, *, change_guard=nullcontext):
    """Keep all exceptions from libnm, key parsing and D-Bus out of stdout and stderr."""
    try:
        return _register(conf, confirm, change_guard)
    except Refusal as exc:
        code = exc.code
    except VpnError as exc:
        code = exc.code if exc.code in ('disabled', 'lan_enabled', 'stale_review', 'busy') else 'registration_unavailable'
    except Exception:
        code = 'registration_unavailable'
    return dict(ok=False, code=code, registered=False, activation_requested=False)
