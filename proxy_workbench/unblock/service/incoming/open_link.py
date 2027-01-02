"""A server link that somebody clicked, and the switch that makes this program open such links.

The link waits in memory, see `desktop.link_handler`. The page asks for it once, shows the server without its keys, and saves
nothing and connects to nothing until the person says so.
"""
from __future__ import annotations

from ...nodes import formats
from ...nodes.model import UnblockError
from . import openvpn_file
from ..jobs import action

CONFIRM_ACTION = 'link.add'
SHOWN = 20                      # servers of one key that the page lists


def _handler():
    from proxy_workbench.desktop import link_handler
    return link_handler


def _layout(service):
    """The folders of the desktop program. A program without a window of its own has no links to open."""
    if service.application is None:
        return None
    host = getattr(getattr(service.application, '_unblock', None), 'host', None)
    if getattr(host, 'layout', None) is not None:
        return host.layout
    from proxy_workbench.desktop.host import resolve_layout
    layout = resolve_layout()
    return layout if layout.data.resolve() == service.data.resolve() else None


def view():
    """For every state of the page: whether a link waits. Nothing of the link itself."""
    return dict(waiting=_handler().WAITING.look())


@action('links.status', local=True)
def status(service):
    """Whether links open here, and which kinds belong to another program of this computer."""
    return dict(_handler().status(_layout(service)), schemes=list(_handler().SCHEMES))


@action('links.turn', local=True, on=bool)
def turn(service, on):
    """Write or remove the entry of this account in the system."""
    layout = _layout(service)
    try:
        if layout is not None:
            _handler().turn(layout, on)
    except OSError:
        raise UnblockError('links_not_changed') from None
    return status(service)


@action('link.preview', local=True)
def preview(service):
    """The server of the link that waits. The link is gone from the memory afterwards."""
    link = _handler().WAITING.take()
    if link is None:
        raise UnblockError('link_gone')
    try:
        found = formats.parse(link)
    except UnblockError as exc:
        # The first reason of the reader says more than "nothing was recognized".
        raise UnblockError(exc.detail if exc.code == 'nothing_recognized' and exc.detail else exc.code) from None
    nodes = found.nodes
    return dict(confirm=service.confirm.issue(CONFIRM_ACTION, nodes), count=len(nodes),
                servers=openvpn_file.described(service, nodes[:SHOWN]), skipped=len(found.skipped))


@action('link.add', local=True, confirm=str)
def add(service, confirm):
    return openvpn_file.save(service, service.confirm.take(CONFIRM_ACTION, confirm))


@action('link.cancel', local=True, confirm=(str, ''))
def cancel(service, confirm):
    service.confirm.discard(CONFIRM_ACTION, confirm or None)
    return {}
