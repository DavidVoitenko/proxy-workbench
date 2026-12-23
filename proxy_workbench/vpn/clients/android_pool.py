"""Reviewed Trojan/TLS rows for the separate Android client. No network or filesystem I/O."""
from __future__ import annotations

import hashlib
import re
import secrets

from .. import core as vpn_core
from . import nodes as vpn_nodes
from ..exits import VpnError


FILENAME = 'pool.txt'
ENCRYPTED_FILENAME = 'pool.pwb'
MAGIC = b'PWBPOOL\x01'


def numbers(selection):
    if type(selection) is not str or not re.fullmatch(r'[1-8](?:,[1-8]){0,7}', selection):
        raise VpnError('invalid_android_selection')
    rows = tuple(map(int, selection.split(',')))
    if len(set(rows)) != len(rows):
        raise VpnError('invalid_android_selection')
    return rows


def select(selection, nodes):
    order = numbers(selection)
    if max(order) > len(nodes):
        raise VpnError('invalid_android_selection')
    result = [(i, nodes[i - 1]) for i in order]
    seen = set()
    for _, node in result:
        address = (node.server, node.port)
        if (node.kind != 'trojan' or address in seen
                or not re.fullmatch(r'[A-Za-z0-9_-]{12,128}', node.credential)
                or not re.fullmatch('[a-z]{2,63}', node.sni.rsplit('.', 1)[-1])):
            raise VpnError('incompatible_android_pool')
        seen.add(address)
    return result


def render(selection, nodes):
    """Output canonical URLs without input fragments, extra settings or survey URLs."""
    entries = select(selection, nodes)
    data = ''.join(f'trojan://{node.credential}@{node.server}:{node.port}?sni={node.sni}\n'
                   for _, node in entries).encode('ascii')
    if len(data) > 4096 or vpn_nodes.parse(data) != tuple(node for _, node in entries):
        raise VpnError('incompatible_android_pool')
    return vpn_core.PrivateConfig(data)


def validate_passphrase(passphrase):
    if (type(passphrase) is not str or not 16 <= len(passphrase) <= 128
            or not passphrase.strip() or not passphrase.isprintable()):
        raise VpnError('invalid_passphrase')


def encrypt(profile, passphrase):
    """PoolFile.java v1. Authenticate the entire fixed header and the canonical TXT together."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    validate_passphrase(passphrase)
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    header = MAGIC + salt + nonce
    key = hashlib.pbkdf2_hmac('sha256', passphrase.encode('utf-8'), salt, 600_000, dklen=32)
    sealed = AESGCM(key).encrypt(nonce, profile.to_bytes(), header)
    return vpn_core.PrivateConfig(header + sealed)
