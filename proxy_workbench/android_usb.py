"""Confirm an existing USB forward to one foreground Workbench session."""
from __future__ import annotations

import asyncio
import base64
import getpass
import hmac
import re
import secrets
import ssl
import time
import warnings
from contextlib import suppress

from .browser_check import BrowserCheckError, normalize_domain
from .browser_origin import public_ipv4
from .vpn_exits import VpnError


_CHALLENGE = re.compile(
    rb'HTTP/1\.1 407 Proxy Authentication Required\r\n'
    rb'Proxy-Authenticate: WorkbenchUSB ([A-Za-z0-9_-]{43})\.([A-Za-z0-9_-]{43})\r\n'
    rb'Content-Length: 0\r\n\r\n')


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
        if not re.fullmatch('[A-Za-z0-9_-]{43}', value):
            raise ValueError
        return value.encode('ascii')
    except (ValueError, TypeError, EOFError, OSError, getpass.GetPassWarning):
        raise VpnError('usb_password_required') from None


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


def check(args, stream):
    if not args.confirm_owned_service:
        raise VpnError('confirmation_required')
    try:
        if not 1024 <= args.port <= 65535 or normalize_domain(args.host) != args.host:
            raise ValueError
        address = public_ipv4(args.address)
        context = ssl.create_default_context()
    except (BrowserCheckError, ValueError, OSError):
        raise VpnError('invalid_mobile_service') from None
    key = _secret(stream, args.password_stdin)
    return asyncio.run(_exchange(args.host, address, args.port, key, context))
