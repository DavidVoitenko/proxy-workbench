"""Preview and import of an OpenVPN client file (`.ovpn`) on the Internet tab.

The page learns the places of the server, their country and what the file asks for. Keys, certificates and passwords stay
in this process under a confirmation of one use, and no error repeats a word of the file. Nothing connects by itself.
"""
from __future__ import annotations

from pathlib import Path

from ...nodes import model, openvpn, profile, store
from ...nodes.model import UnblockError
from .. import countries as service_countries
from . import wireguard_conf
from ..jobs import Reported, action, blocking, job

CONFIRM_ACTION = 'openvpn.add'
MAX_FILES = 12
#: Kinds of files that belong to a client file and hold text.
BESIDE = ('.crt', '.cer', '.pem', '.key', '.ca', '.txt', '.auth', '.ta')
_PART = {'ca': 'ca', 'cert': 'cert', 'key': 'key', 'tls-auth': 'tls', 'tls-crypt': 'tls', 'tls-crypt-v2': 'tls'}


def stem(name):
    """The label out of a file name. The name is shown and never opened."""
    base = Path(name.replace('\\', '/')).name
    return store._label(base[:-5] if base.lower().endswith('.ovpn') else base)


def told(error):
    """The same code with its word, which the interface has a sentence for."""
    detail = error.detail if type(error.detail) is str else None
    return Reported(error.code, _PART.get(detail, detail))


def described(service, nodes, label=''):
    """What the page may show about servers before they are saved."""
    service_countries.known_places(service)
    db = wireguard_conf._offline_db(service)
    known = {node.key for node in service.store.nodes(enabled=None)}
    return [dict(name=node.name, server=node.server, port=node.port, address=wireguard_conf._display_address(node),
                 country=wireguard_conf._country_of(service, node, label, db), method=node.public()['method'],
                 way=profile.transport_quality(node), duplicate=node.key in known) for node in nodes]


def _checked(files):
    if len(files) > MAX_FILES or any(type(body) is not str or not name.lower().endswith(BESIDE) for name, body in files.items()):
        raise UnblockError('ovpn_beside')
    if sum(map(len, files.values())) > openvpn.MAX_FILE:
        raise UnblockError('file_too_large')
    return files


def _places(file, label):
    """Servers for the preview, before a name and a password are known. Such a node is shown and never kept."""
    given = file._replace(login=False, key_password=False, options={
        key: value for key, value in file.options.items() if not (file.key_password and key in ('cert', 'key'))})
    if file.login or file.key_password:
        given.options.setdefault('username', '-')
        given.options.setdefault('password', '-')
    return openvpn.build(given, label)


@action('openvpn.preview', local=True, text=str, name=(str, ''), files=(dict, {}))
def preview(service, text, name, files):
    """Read one file and say where it leads, what it asks for and what the program cannot do with it."""
    try:
        file = openvpn.read(text, _checked(files))
        label = file.title or stem(name)
        servers = described(service, _places(file, label), label)
    except UnblockError as exc:
        service.confirm.discard(CONFIRM_ACTION)
        raise told(exc) from None
    if file.login or file.key_password:         # Its key is known only with the answers.
        for server in servers:
            server['duplicate'] = False
    return dict(confirm=service.confirm.issue(CONFIRM_ACTION, (file, label)), servers=servers, login=file.login,
                key_password=file.key_password, notes=list(file.notes), inside=file.inside)


@action('openvpn.add', local=True, confirm=str, username=(str, ''), password=(str, ''), key_password=(str, ''))
def add(service, confirm, username, password, key_password):
    """Save the servers of the file that was shown. A wrong answer keeps the file, so nobody has to choose it again."""
    plan = service.confirm.take(CONFIRM_ACTION, confirm)
    file, label = plan
    try:
        if any(len(value) > 1024 or '\n' in value or '\r' in value for value in (username, password, key_password)):
            raise UnblockError('ovpn_login')
        nodes = model.unique(openvpn.build(file, label, username=username, password=password, key_password=key_password))
    except UnblockError as exc:
        return dict(added=0, again=exc.code, confirm=service.confirm.issue(CONFIRM_ACTION, plan))
    return save(service, nodes)


def save(service, nodes):
    """Into the list of the person. A server that was switched off there is wanted again."""
    known = {node.key for node in service.store.nodes(enabled=None)}
    ids = service.save_nodes(nodes)
    off = [entry.node.key[:16] for entry in service.store.entries(enabled=False) if entry.node.key[:16] in set(ids)]
    if off:
        service.store.enable(*off, enabled=True)
    service.connection.renew()
    added = len({node.key for node in nodes} - known)
    return dict(added=added, duplicates=len(ids) - added, ids=ids)


@job('servers.first', ids=list)
async def first(service, job, ids):
    """Which of the places of one server answers now. A connection to a chosen server holds only that one, and a file names its
    places in order because OpenVPN goes on to the next. The first one when none answers: the connection then says why.
    """
    from ...connection import controller
    if not ids:
        raise UnblockError('no_nodes')
    if any(type(ident) is not str for ident in ids[:openvpn.MAX_REMOTES]):
        raise UnblockError('invalid_request')
    nodes, heard = service.shield.unseen([service.find(ident) for ident in ids[:openvpn.MAX_REMOTES]]), []
    if len(nodes) > 1:
        job.progress(0, len(nodes))

        def found(row):
            heard.append(row)
            job.progress(len(heard))
        await blocking(service.shield.met.ask, nodes)
        options = {'url': service.extra['test_url']} if 'test_url' in service.extra else {}
        await blocking(controller.check, service.data, nodes, want=1, timeout=8.0, on_result=found, cancelled=job.stopped, **options)
        await blocking(service.remember, heard)
    return dict(id=next((row.node.key[:16] for row in heard if row.ok), ids[0]))


@action('openvpn.cancel', local=True, confirm=(str, ''))
def cancel(service, confirm):
    service.confirm.discard(CONFIRM_ACTION, confirm or None)
    return {}
