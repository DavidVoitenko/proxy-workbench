"""Lists of this project that come from a mirror.

GitHub hands out the lists itself, and TLS proves that. A mirror is somebody else, and it could hand out a list of its own
servers under our name. So the first line of every list of servers is signed:

    # signed 1 fresh.txt 2026-12-24T03:00:00Z 50 <hash>,<hash>,... <signature>

Each hash belongs to the next 50 lines, so the beginning of a list that a network has cut can be proved as well. The same
rule is in native/android-vpn/engine/signed.go, and native/android-vpn/engine/testdata/signed_list.txt is read by the tests of both.

A mirror can also hand out a true list of last month, or only its beginning. Such a list is not whole: another address is asked,
and it is used only when nobody has a better one.
"""
from __future__ import annotations

import base64
import binascii
from datetime import datetime, timezone
import hashlib
import re
import time

#: Whoever signs has the first. The second lies apart, for the day when the first is lost.
KEYS = ('5c17fd1c5b7dd65399b428a45fb2413a8f8482d8c7f8febe8c2016ab551586b9',
        '0f5715a28186e765c98cbfc10b465622171488831e56ac52f8fb87f9614f96dc')
LINES = 50
#: GitHub makes a new list every three hours. After three days without one a mirror has forgotten us, or wants to.
FRESH = 3 * 86400
_OURS = re.compile(r'(?i:https)://[^/]+/(?:[^?#]+/)?DavidVoitenko/proxy-workbench[@/]servers/((?:fresh|servers/[A-Z]{2})\.txt)')
_OUR_GITHUB = re.compile(r'(?i:https)://(?i:raw\.githubusercontent\.com)/DavidVoitenko/proxy-workbench/servers/((?:fresh|servers/[A-Z]{2})\.txt)')
_HEAD = re.compile(rb'(# signed 1 (\S+) (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (\d{1,4}) ([0-9a-f,]*)) ([A-Za-z0-9+/]{86}==)')


def path_of(url):
    """Which list of ours this address of a mirror means. None: nothing has to be proved."""
    if github_path_of(url):
        return None             # Only our own folder there. The copy of somebody else on GitHub is a mirror as well.
    found = _OURS.fullmatch(url)
    return found[1] if found else None


def github_path_of(url):
    """Which list of ours this direct GitHub raw address means, or None."""
    found = _OUR_GITHUB.fullmatch(url)
    return found[1] if found else None


def _blocks(body, lines):
    rows = body.splitlines(keepends=True) if b'\r' not in body else re.findall(rb'[^\n]*\n|[^\n]+$', body)
    return [b''.join(rows[at:at + lines]) for at in range(0, len(rows), lines)]


def _hash(block):
    return hashlib.sha256(block).hexdigest()[:32]


def head(path, body, stamp, sign):
    """The first line for this list. `sign(message)` returns the 64 bytes of the signature."""
    message = f'# signed 1 {path} {stamp} {LINES} {",".join(map(_hash, _blocks(body, LINES)))}'.encode('ascii')
    return message + b' ' + base64.b64encode(sign(message)) + b'\n'


def proved(path, raw, keys=KEYS):
    """The part of the list that is surely ours, without its first line. None: it is not ours at all."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    first, _, body = bytes(raw).partition(b'\n')
    found = _HEAD.fullmatch(first)
    if not found or found[2] != path.encode('ascii') or not int(found[4]):
        return None
    for key in keys:
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(key)).verify(base64.b64decode(found[6]), found[1])
            break
        except (InvalidSignature, binascii.Error):
            continue
    else:
        return None
    lines, whole = int(found[4]), []
    blocks, hashes = _blocks(body, lines), found[5].decode('ascii').split(',')
    if len(blocks) > len(hashes):
        return None
    for at, block in enumerate(blocks):
        if _hash(block) != hashes[at]:
            if at == len(blocks) - 1:       # the network has cut it here
                break
            return None
        whole.append(block)
    return b''.join(whole)


def whole(raw, sure, now=None):
    """Whether `sure`, the proved part of `raw`, is all of a list that is still fresh."""
    found = _HEAD.fullmatch(bytes(raw).partition(b'\n')[0])
    try:
        made = datetime.strptime(found[3].decode('ascii'), '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return False
    return (time.time() if now is None else now) - made < FRESH and len(_blocks(sure, int(found[4]))) == found[5].count(b',') + 1
