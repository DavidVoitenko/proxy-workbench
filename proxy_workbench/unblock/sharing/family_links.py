"""One portable server. Its ordinary link also works in a phone's existing importer."""
from __future__ import annotations

from dataclasses import replace

from ..connection.pins import dial_hosts
from ..nodes import links, public_nodes
from ..nodes.model import UnblockError
from . import share

MAX_LINK = 2048
KINDS = ('ss', 'vless', 'trojan', 'hysteria2', 'tuic', 'vmess')
_MEETING = 'hysteria2+realm'            # A home that waits at a meeting point, only over HTTPS.


def _check(node):
    if node.kind not in KINDS or node.options.keys() & {'plugin', 'xhttp-opts'}:
        raise UnblockError('unsupported_link')
    if 'realm-opts' in node.options and not node.options['realm-opts']['server-url'].startswith('https://'):
        raise UnblockError('not_encrypted')
    if public_nodes.plain(node) or node.options.get('skip-cert-verify'):
        raise UnblockError('not_encrypted')
    if not all(public_nodes.public_host(host) and '%' not in host for host in dial_hosts(node)):
        raise UnblockError('local_server')


def encode(node):
    _check(node)
    # A short identity detects a damaged paste. It does not authenticate the sender.
    # No local nickname, subscription address, rules or system settings travel.
    name = 'Found-' if node.source == 'public' else 'Family-'
    portable = links.parse_link(links.to_link(node.replace(name='Family')))
    text = links.to_link(portable.replace(name=name + portable.key[:12]))
    if len(text) > MAX_LINK or not text.isascii():
        raise UnblockError('link_too_long')
    return text


def decode(text, *, public=False):
    if type(text) is not str or len(text) > MAX_LINK or not text.isascii():
        raise UnblockError('invalid_link')
    text = text.strip()
    if text.partition('://')[0] not in (*KINDS, _MEETING) or any(c.isspace() for c in text):
        raise UnblockError('invalid_link')
    try:
        node = links.parse_link(text)
        if public:
            node = replace(node, source='public')
        if text == encode(node):
            return node
    except (UnblockError, ValueError, RecursionError, TypeError, OverflowError):
        pass
    raise UnblockError('invalid_link')


def delivery(node):
    text = encode(node)
    return dict(link=text, qr_svg=share.qr_svg(text) if share.qr_fits(text) else None,
                kind=node.kind, server=node.server, port=node.port)
