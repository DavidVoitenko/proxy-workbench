"""Check an existing or temporary USB forward to one foreground Workbench session."""
from __future__ import annotations

import argparse
import asyncio
import base64
import getpass
import hmac
from pathlib import Path
import re
import secrets
import ssl
import threading
import time
import warnings
from contextlib import suppress

from ..exits import VpnError


_CHALLENGE = re.compile(
    rb'HTTP/1\.1 407 Proxy Authentication Required\r\n'
    rb'Proxy-Authenticate: WorkbenchUSB ([A-Za-z0-9_-]{43})\.([A-Za-z0-9_-]{43})\r\n'
    rb'Content-Length: 0\r\n\r\n')


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error('duplicate argument')
        setattr(namespace, self.dest, values)


def add_arguments(usb):
    ports = usb.add_mutually_exclusive_group(required=True)
    ports.add_argument('--port', action=_Once, type=int, help='existing local port returned by adb forward')
    ports.add_argument('--phone-port', action=_Once, type=int, help='temporary port displayed on the phone')
    usb.add_argument('--serial', action=_Once, help='exact USB serial for --phone-port')
    usb.add_argument('--adb', action=_Once, type=Path, help='absolute platform-tools adb path for --phone-port')
    usb.add_argument('--allow-desktop-once', metavar='PROFILE', action=_Once, type=Path,
                     help='issue one 5-minute Desktop code for this running local macOS/Linux/Windows profile')
    usb.add_argument('--adb-sha256', action=_Once, help='trusted lowercase adb SHA-256 for --allow-desktop-once')
    usb.add_argument('--adb-winapi-sha256', action=_Once,
                     help='Windows Desktop only: trusted lowercase SHA-256 of AdbWinApi.dll next to adb.exe')
    usb.add_argument('--adb-winusbapi-sha256', action=_Once,
                     help='Windows Desktop only: trusted lowercase SHA-256 of AdbWinUsbApi.dll next to adb.exe')
    usb.add_argument('--confirm-forward', action='store_true', help='allow one temporary USB forward and its removal')
    usb.add_argument('--host', required=True, action=_Once, help='service name as approved on the phone')
    usb.add_argument('--address', required=True, action=_Once, help='public IPv4 approved on the phone')
    usb.add_argument('--password-stdin', action='store_true', help='read one session password from a private pipe')
    usb.add_argument('--confirm-owned-service', action='store_true', help='authorize one HTTPS HEAD to your service')


def _secret(stream, piped):
    try:
        if piped:
            if stream.isatty():
                raise ValueError
            value = stream.readline(46).removesuffix('\n').removesuffix('\r')
        else:
            if not stream.isatty():
                raise ValueError
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                value = getpass.getpass('Android USB session password: ')
        return _password(value)
    except (ValueError, TypeError, EOFError, OSError, getpass.GetPassWarning):
        raise VpnError('usb_password_required') from None


def _password(value):
    if type(value) is not str or not re.fullmatch('[A-Za-z0-9_-]{43}', value):
        raise VpnError('usb_password_required')
    return value.encode('ascii')


def _proof(key, role, host, address, challenge, nonce):
    message = b'\n'.join((b'workbench-usb-v1', role, host, address, b'443', challenge, nonce))
    return base64.urlsafe_b64encode(hmac.digest(key, message, 'sha256')).rstrip(b'=')


async def _pair(reader, writer, host, address, key):
    request = (b'CONNECT ' + host + b':443 HTTP/1.1\r\nHost: ' + host +
               b':443\r\nProxy-Authorization: WorkbenchUSB ')
    challenge = secrets.token_urlsafe(32).encode('ascii')
    writer.write(request + challenge + b'\r\n\r\n')
    await writer.drain()
    reply = _CHALLENGE.fullmatch(await reader.readuntil(b'\r\n\r\n'))
    if reply is None:
        raise VpnError('usb_pairing_failed')
    nonce, proof = reply.groups()
    if not hmac.compare_digest(proof, _proof(key, b'phone', host, address, challenge, nonce)):
        raise VpnError('usb_pairing_failed')
    writer.write(request + _proof(key, b'computer', host, address, challenge, nonce) + b'\r\n\r\n')
    await writer.drain()
    if await reader.readuntil(b'\r\n\r\n') != b'HTTP/1.1 200 Connection Established\r\n\r\n':
        raise VpnError('usb_pairing_failed')


async def _exchange(host, address, port, key, context):
    started = time.monotonic()
    stage = 'usb_forward_unavailable'
    try:
        async with asyncio.timeout(20):
            async with asyncio.timeout(5):
                reader, writer = await asyncio.open_connection('127.0.0.1', port, limit=16384)
            try:
                stage = 'usb_pairing_failed'
                async with asyncio.timeout(5):
                    await _pair(reader, writer, host.encode('ascii'), address.encode('ascii'), key)
                stage = 'usb_tls_failed'
                await writer.start_tls(context, server_hostname=host, ssl_handshake_timeout=10)
                stage = 'usb_http_failed'
                writer.write(b'HEAD / HTTP/1.1\r\nHost: ' + host.encode('ascii') +
                             b'\r\nConnection: close\r\n\r\n')
                await writer.drain()
                header = await reader.readuntil(b'\r\n\r\n')
                status = re.fullmatch(rb'HTTP/1\.[01] ([2-5][0-9]{2})(?: [^\r\n]*)?', header.split(b'\r\n', 1)[0])
                if not status:
                    raise VpnError(stage)
                code = int(status[1])
                return dict(outcome='passed' if code < 300 else 'http_error', status=code,
                            elapsed_ms=round((time.monotonic() - started) * 1000))
            finally:
                writer.close()
                with suppress(TimeoutError, OSError):
                    await asyncio.wait_for(writer.wait_closed(), .5)
    except ssl.SSLCertVerificationError:
        raise VpnError('usb_certificate_failed') from None
    except (OSError, EOFError, asyncio.LimitOverrunError, TimeoutError, ValueError, RuntimeError):
        raise VpnError(stage) from None


def _service(host, address, port):
    from proxy_workbench.sites.browser_check import BrowserCheckError, normalize_domain
    from proxy_workbench.base.browser_origin import public_ipv4
    from proxy_workbench.proxies.checks.engine import SOURCE_METADATA_HOSTS

    try:
        if type(port) is not int or not 1024 <= port <= 65535 or normalize_domain(host) != host:
            raise ValueError
        if public_ipv4(address) in SOURCE_METADATA_HOSTS:
            raise ValueError
    except (BrowserCheckError, ValueError):
        raise VpnError('invalid_mobile_service') from None
    return host, address, port


def check(args, stream):
    if not args.confirm_owned_service:
        raise VpnError('confirmation_required')
    if args.allow_desktop_once is None and args.adb_sha256 is not None:
        raise VpnError('invalid_arguments')
    if args.adb_winapi_sha256 is not None or args.adb_winusbapi_sha256 is not None:
        from . import android_usb_forward
        if args.allow_desktop_once is None or not android_usb_forward.WINDOWS:
            raise VpnError('invalid_arguments')
    if args.phone_port is not None:
        from . import android_usb_forward
        android_usb_forward.validate(args.adb, args.serial, args.confirm_forward)
        port = args.phone_port
    else:
        if args.adb is not None or args.serial is not None or args.confirm_forward:
            raise VpnError('invalid_arguments')
        port = args.port
    _service(args.host, args.address, port)
    if args.allow_desktop_once is not None:
        from . import android_usb_approval
        return android_usb_approval.issue(args)
    try:
        context = ssl.create_default_context()
    except (ValueError, OSError):
        raise VpnError('invalid_mobile_service') from None
    key = _secret(stream, args.password_stdin)
    if args.phone_port is None:
        return asyncio.run(_exchange(args.host, args.address, port, key, context))
    with android_usb_forward.temporary(args) as local:
        result = asyncio.run(_exchange(args.host, args.address, local, key, context))
    return dict(result, temporary_forward='removed')


class DesktopCheck:
    """One review and at most one exchange per owner session, independent of the watcher."""

    def __init__(self, data=None):
        self.data = data
        self.lock = threading.Lock()
        self.review = self.active = None
        self.closed = False

    def close(self):
        with self.lock:
            self.closed = True
            self.review = None
            self._cancel()

    def _cancel(self):
        if self.active:
            _, task = self.active
            task.get_loop().call_soon_threadsafe(task.cancel)

    def action(self, payload):
        action = payload['action']
        if action in ('usb-review', 'usb-forward-review'):
            temporary = action == 'usb-forward-review'
            if set(payload) != {'action', 'host', 'address', 'code' if temporary else 'port'}:
                raise VpnError('invalid_request')
            host, address = payload['host'], payload['address']
            with self.lock:
                if self.closed or self.active:
                    raise VpnError('unavailable')
                approval = None
                if temporary:
                    from . import android_usb_approval
                    approval = android_usb_approval.redeem(self.data, payload['code'], host, address)
                    self.review = None
                    approval.validate()
                    service = _service(host, address, approval.phone_port)
                else:
                    service = _service(host, address, payload['port'])
                    if service[2] == 5037:  # Never address the local ADB server.
                        raise VpnError('invalid_mobile_service')
                token = secrets.token_hex(16)
                self.review = token, time.monotonic(), service, approval
                if approval:
                    return dict(revision=token, phone_port=approval.phone_port)
                return dict(revision=token)
        token = payload.get('revision')
        if type(token) is not str:
            raise VpnError('invalid_request')
        if action == 'usb-cancel' and set(payload) == {'action', 'revision'}:
            with self.lock:
                if self.review and self.review[0] == token:
                    self.review = None
                if self.active and self.active[0] == token:
                    self._cancel()
            return dict(outcome='cancelled')
        fields = {'action', 'revision', 'password', 'confirm'}
        temporary = action == 'usb-forward-check'
        if temporary and payload.get('confirm_forward') is True:
            fields.add('confirm_forward')
        elif action != 'usb-check':
            raise VpnError('invalid_request')
        if set(payload) != fields or payload['confirm'] is not True:
            raise VpnError('invalid_request')
        return asyncio.run(self._run(token, _password(payload['password']), temporary))

    async def _run(self, token, key, temporary):
        with self.lock:
            if self.closed or not self.review or self.review[0] != token:
                raise VpnError('stale_review')
            _, created, service, approval = self.review
            self.review = None
            if temporary != bool(approval) or not 0 <= time.monotonic() - created < 300:
                raise VpnError('stale_review')
            self.active = token, asyncio.current_task()
        try:
            context = ssl.create_default_context()
            if approval is None:
                return await _exchange(*service, key, context)
            from . import android_usb_forward
            approval.recheck(self.data)
            await asyncio.sleep(0)
            with android_usb_forward.temporary(approval) as local:
                try:
                    # Cancellation during allocation must still go through the guard.
                    await asyncio.sleep(0)
                    approval.current()
                    result = await _exchange(service[0], service[1], local, key, context)
                except asyncio.CancelledError:
                    result = dict(outcome='cancelled')
            return dict(result, temporary_forward='removed')
        except asyncio.CancelledError:
            return dict(outcome='cancelled')
        finally:
            with self.lock:
                self.active = None
