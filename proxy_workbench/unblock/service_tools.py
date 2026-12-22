"""What the action modules share: running helpers, consent, paths a person pasted and the way out.

`service_actions` registers its own actions and imports the other `service_*` modules,
so that one import makes the whole list complete.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

from .model import Node, UnblockError
from .service_jobs import action


@dataclass
class Tool:
    """A running helper. `view` must answer at once; `close` is a coroutine function; `node` joins the list."""

    view: object
    close: object
    node: Node | None = None
    refresh: object = None          # a blocking call that updates what `view` returns
    way: str | None = None          # the name of the node's way in a field report, when the node does not show it
    #: A call: how its own connections are told from all others, as fields of `profile.Options`. A virtual network
    #: card takes them too, and without that the core would lead them to this very helper again.
    apart: object = None


def programs(*paths):
    """`apart` of a helper that consists of these programs. Empty when the system will not name one of them."""
    found = []
    for path in map(os.path.realpath, paths):
        with open(path, 'rb') as stream:
            script = stream.read(2) == b'#!'        # The system names its interpreter instead.
        if script or ',' in path or not path.isprintable():
            return {}
        found.append(path)
    return dict(local_apps=found)


def stopper(tool, name=None):
    """Register the action that ends a tool."""
    @action(name or f'{tool}.stop')
    def stop_tool(service):
        service.loop.soon(service.drop(tool), 5)
    return stop_tool


def agreed(value, code='consent_required'):
    if value is not True:
        raise UnblockError(code)


def given(changes):
    """The fields that a request really has."""
    return {name: value for name, value in changes.items() if value is not None}


def through(service):
    """The local port as a proxy address, or None while there is no connection."""
    view = service.connection.view()
    return f'http://127.0.0.1:{view["port"]}' if view['phase'] == 'connected' else None


_QUOTES = re.compile(r"""^\s*(["'`\u201c\u2018\u00ab])(.*)(["'`\u201d\u2019\u00bb])\s*$""", re.S)


def local_path(text):
    """A path as people paste it: in quotes from Windows, as `file://` from a browser, with `~` from a guide."""
    text = text.strip()
    if found := _QUOTES.match(text):
        text = found[2].strip()
    if text.lower().startswith('file://'):
        parts = urlsplit(text)
        text = url2pathname(unquote(parts.path) if parts.netloc in ('', 'localhost') else '')
    if not text or '\0' in text:
        raise UnblockError('invalid_path')
    return Path(text).expanduser()
