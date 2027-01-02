"""The new address of a shared server in one signed message for all its members.

An invitation holds two things that this module needs, so no invitation has to change: the public key
of the server, which is the same for everybody, and the account of one member. The owner signs with the
private key of the server (XEdDSA, https://signal.org/docs/specifications/xeddsa/), and the content opens
only with an account that the owner still serves. A removed member cannot read the next message.

The message holds no key and no name, so it may be sent to a shared chat. `FamilyAddress.java` reads
the same format on Android.

    PWADDR1- base64url( time 4 | nonce 12 | number of slots 1 | slots 16 each | AES-128-GCM | signature 64 )
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import re
import secrets
import time

from ..nodes.model import UnblockError, host as _host, port as _port
from . import family_links

PREFIX = 'PWADDR1-'
MAX_SLOTS = 32
_TOKEN = re.compile(r'PWADDR1-[A-Za-z0-9_-]{150,1400}(?![A-Za-z0-9_-])')
_CONTEXT = b'proxy-workbench/family-address/v1\0'
_HEAD, _SLOT, _SIGNATURE = 17, 16, 64

# Edwards25519, RFC 8032 section 5.1. The owner signs on their own computer a few times in the life of a
# server, so Python's variable-time integers are not reachable by an observer.
_P = 2**255 - 19
_Q = 2**252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, -1, _P) % _P
_X = 15112221349535400772501151409588531511454012693041857206046113283949847762202
_Y = 4 * pow(5, -1, _P) % _P
_BASE = _X, _Y, 1, _X * _Y % _P


def _add(first, second):
    x1, y1, z1, t1 = first
    x2, y2, z2, t2 = second
    a, b = (y1 - x1) * (y2 - x2) % _P, (y1 + x1) * (y2 + x2) % _P
    c, d = 2 * _D * t1 * t2 % _P, 2 * z1 * z2 % _P
    e, f, g, h = b - a, d - c, d + c, b + a
    return e * f % _P, g * h % _P, f * g % _P, e * h % _P


def _times(number):
    result, point = (0, 1, 1, 0), _BASE
    while number:
        if number & 1:
            result = _add(result, point)
        point, number = _add(point, point), number >> 1
    return result


def _pack(point):
    x, y, z, _ = point
    inverse = pow(z, -1, _P)
    return (y * inverse % _P | (x * inverse % _P & 1) << 255).to_bytes(32, 'little')


def _number(*parts):
    return int.from_bytes(hashlib.sha512(b''.join(parts)).digest(), 'little') % _Q


def sign(private, message):
    """An Ed25519 signature with an X25519 key, so that `verify` needs only the public key of every invitation."""
    scalar = int.from_bytes(private, 'little') & ~7 & (2**254 - 1) | 2**254
    public = _pack(_times(scalar))
    scalar = (-scalar if public[31] >> 7 else scalar) % _Q
    public = public[:31] + bytes([public[31] & 127])
    nonce = _number(b'\xfe' + b'\xff' * 31, scalar.to_bytes(32, 'little'), message, secrets.token_bytes(64))
    point = _pack(_times(nonce))
    return point + ((nonce + _number(point, public, message) * scalar) % _Q).to_bytes(32, 'little')


def verify(public, message, signature):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    u = int.from_bytes(public, 'little') & (2**255 - 1)
    if len(public) != 32 or u >= _P - 1:
        return False
    y = (u - 1) * pow(u + 1, -1, _P) % _P
    try:
        Ed25519PublicKey.from_public_bytes(y.to_bytes(32, 'little')).verify(signature, message)
    except (InvalidSignature, ValueError):
        return False
    return True


def _pad(account, nonce):
    return hmac.digest(account.encode('ascii'), _CONTEXT + nonce, 'sha256')[:_SLOT]


def _mix(first, second):
    return bytes(a ^ b for a, b in zip(first, second, strict=True))


def write(plan, members, *, now=None):
    """The message about the address in `plan` for the accounts with these names."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from ..servers import server

    accounts = [user.uuid for user in plan.users if user.name in members]
    if not 1 <= len(accounts) <= MAX_SLOTS:
        raise UnblockError('nothing_to_share')
    key, nonce = secrets.token_bytes(_SLOT), secrets.token_bytes(12)
    slots = [_mix(key, _pad(account, nonce)) for account in accounts]
    slots += [secrets.token_bytes(_SLOT) for _ in range(-len(slots) % 4)]      # Nobody can count the family.
    secrets.SystemRandom().shuffle(slots)
    head = int(time.time() if now is None else now).to_bytes(4, 'big') + nonce + bytes([len(slots)]) + b''.join(slots)
    body = json.dumps(dict(server=plan.address, port=plan.port, hysteria=plan.hysteria_port,
                           pin=plan.fingerprint[:32]), separators=(',', ':')).encode('ascii')
    raw = head + AESGCM(key).encrypt(nonce, body, _CONTEXT + head)
    raw += sign(server._decode(plan.private_key), _CONTEXT + raw)
    return PREFIX + base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')


def find(text):
    """The message inside a text with other words around it, or None."""
    found = _TOKEN.search(text) if type(text) is str else None
    return found and found[0]


@dataclass(frozen=True)
class Change:
    issuer: str                 # A short hash of the public key of the server.
    at: int
    place: str                  # The new address as people write it.
    pairs: tuple                # (saved node, the same node at the new address)


def _public(node):
    try:
        raw = base64.urlsafe_b64decode(node.options['reality-opts']['public-key'] + '=')
        return raw if len(raw) == 32 else None
    except (KeyError, TypeError, ValueError):
        return None


def read(text, nodes):
    """What a message changes in these saved servers. Raises unless the owner of one of them has signed it."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    token = find(text)
    if token is None:
        raise UnblockError('invalid_link')
    coded = token.removeprefix(PREFIX)
    try:
        raw = base64.urlsafe_b64decode(coded + '=' * (-len(coded) % 4))
    except ValueError:
        raise UnblockError('invalid_link') from None
    count = raw[_HEAD - 1]
    start, end = _HEAD + count * _SLOT, len(raw) - _SIGNATURE
    if not 1 <= count <= MAX_SLOTS or end - start < 17 or base64.urlsafe_b64encode(raw).decode().rstrip('=') != coded:
        raise UnblockError('invalid_link')
    signed, signature, nonce = _CONTEXT + raw[:end], raw[end:], raw[4:16]
    members = [node for node in nodes if node.kind == 'vless' and _public(node)]
    public = next((key for key in dict.fromkeys(map(_public, members)) if verify(key, signed, signature)), None)
    if public is None:
        raise UnblockError('server_not_found')
    members, body = [node for node in members if _public(node) == public], None
    for account in dict.fromkeys(node.options['uuid'] for node in members):
        pad = _pad(account, nonce)
        for place in range(_HEAD, start, _SLOT):
            try:
                body = AESGCM(_mix(raw[place:place + _SLOT], pad)).decrypt(nonce, raw[start:end], _CONTEXT + raw[:start])
                break
            except InvalidTag:
                continue
    if body is None:            # Signed by the owner and closed for this account: the owner has removed it.
        raise UnblockError('server_not_found')
    try:
        row = json.loads(body)
        address, number, second, pin = _host(row['server']), _port(row['port']), row['hysteria'], row['pin']
        second = None if second is None else _port(second)
        if type(pin) is not str or not re.fullmatch('[0-9a-f]{32}', pin):
            raise ValueError
    except (ValueError, KeyError, TypeError, RecursionError):
        raise UnblockError('invalid_link') from None
    pairs = [(node, node.replace(server=address, port=number)) for node in members]
    if second is not None:
        pairs += [(node, node.replace(server=address, port=second)) for node in nodes if node.kind == 'hysteria2'
                  and str(node.options.get('fingerprint')).replace(':', '').lower().startswith(pin)]
    for _, moved in pairs:
        family_links._check(moved)          # Never this computer or the home network.
    known, unique_pairs = {node.key for node in nodes}, []
    for old, moved in pairs:
        if moved.key not in known:
            known.add(moved.key)
            unique_pairs.append((old, moved))
    return Change(hashlib.sha256(public).hexdigest()[:16], int.from_bytes(raw[:4], 'big'),
                  f'[{address}]:{number}' if ':' in address else f'{address}:{number}',
                  tuple(unique_pairs))
