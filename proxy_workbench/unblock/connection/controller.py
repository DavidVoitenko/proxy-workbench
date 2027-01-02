"""The pinned core: its external controller, its process and node tests through it.

Paths and answers follow https://wiki.metacubex.one/en/api/ and `hub/route` of
the pinned release v1.19.35. The host is fixed, the secret goes only into the
`Authorization` header, and an answer body never reaches an exception: a core
message can quote a node field.

`check` measures any list of nodes with temporary cores. Account data goes to a
core only through its loopback controller, so no configuration file is written.
On macOS and Linux a small guard process owns the core and stops it when this
application dies, on Windows a job object does the same.
"""
from __future__ import annotations

import base64
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import ExitStack, closing, contextmanager, nullcontext, suppress
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from typing import NamedTuple
from urllib.parse import urlencode, urlsplit

from proxy_workbench.base.startup_help import disk_full
from proxy_workbench.network import pace
from proxy_workbench.vpn import core as vpn_core, distribution as vpn_distribution
from proxy_workbench.vpn.exits import VpnError
from .local_ports import LOOPBACK, Barrier, free_port as _free_port     # noqa: F401  (`Barrier` is used by `runtime`)
from . import pins, warm
from ..nodes.model import SECRETS, UnblockError, unique
from ..nodes import dns_guard
from ..nodes.profile import _under, single_key as _wg_key, with_own_dns


TEST_URL = 'https://www.gstatic.com/generate_204'
BATCH = 200                         # Nodes in one temporary core.
#: Why a node failed. `check` adds 'invalid' and 'not_checked'.
FAILURES = ('timeout', 'refused', 'dns', 'tls', 'auth', 'unknown')

_MAX_BODY = 32 * 1024 * 1024
_MAX_DELAY_MS = 32767               # The core parses the timeout as a signed 16-bit number.
_GEOIP = frozenset({'country.mmdb', 'geoip.metadb', 'geoip.db'})
_BAD_PROXY = re.compile(r'proxy (\d{1,5}): ')
_ID = re.compile(r'[0-9a-f-]{36}')
_ADDRESS = re.compile(r'\S+:\d+')
#: A refusal by one of the lists is about a site, and nobody else has to know of it.
_LISTED = re.compile(r'RuleSet[(,](?:refused|kids)\)')
_DIAL = re.compile(r'\[TCP\] dial (\S+) \(match InUser/(\S+)\) .*? error: (.*)', re.S)

# Checked in this order: a TLS message may also contain the word "timeout".
_REASONS = (
    ('refused', ('connection refused', 'actively refused')),
    ('dns', ('no such host', "couldn't find ip", 'dns resolve failed', 'server misbehaving')),
    ('timeout', ('i/o timeout', 'deadline exceeded', 'timed out', 'timeout')),
    ('auth', ('authentication', 'authenticate', 'unauthorized', 'auth failed', 'auth error', 'username/password',
              '407', '403', 'invalid user', 'invalid password', 'permission denied', 'no acceptable')),
    ('tls', ('tls', 'x509', 'certificate', 'handshake', 'reality')),
)


def reason(text, encrypted=False):
    """Map one core dial error to a closed code. The text itself is dropped."""
    text = _ADDRESS.sub('', text.lower())       # A host name or a port must not look like a reason.
    for code, words in _REASONS:
        if any(word in text for word in words):
            return code
    # A reset or an early close inside a TLS dial happens before any account data is sent.
    if encrypted and ('eof' in text or 'reset by peer' in text or 'forcibly closed' in text):
        return 'tls'
    return 'unknown'


@dataclass(frozen=True)
class Traffic:
    up: int = 0
    down: int = 0
    up_total: int = 0
    down_total: int = 0


@dataclass(frozen=True)
class Connection:
    """One live connection. No host or address, only what the runtime needs."""
    id: str
    chain: tuple                    # Exit first, outer groups after it.
    rule: str = ''                  # The name of our own rule set that has sent it there.


@dataclass(frozen=True)
class Group:
    name: str
    kind: str
    members: tuple
    now: str | None                 # None for load balancing, where every connection picks its own node.


class Visit(NamedTuple):
    """Who has opened a connection and what carries it. The site is left out on purpose."""
    source: str
    way: str                            # the last outbound: a server, DIRECT or REJECT
    id: str = ''
    chain: tuple = ()


def _visit(text):
    """The same from a line of the core about a new connection: `[TCP] 10.0.0.2:50000 --> site:443 match Rule using Open[Server]`."""
    head, arrow, rest = text.partition(' --> ')
    middle, using, way = rest.rpartition(' using ')
    source = head[6:].rpartition(':')[0].strip('[]')
    if head[:6] not in ('[TCP] ', '[UDP] ') or not (arrow and using and source and way):
        return None
    way = way[:-1].partition('[')[2] if way.endswith(']') else way
    return None if way == 'REJECT' and _LISTED.search(middle) else Visit(source, way)


def _count(value):
    return value if type(value) is int and value >= 0 else 0


def _segment(name):
    # Plain letters too. Otherwise the core decodes the path twice and cannot find a node called '50%20off'.
    return ''.join(f'%{byte:02X}' for byte in name.encode('utf-8'))


def loaded(status, data):
    """Nothing when the core took a configuration, otherwise its refusal as an error."""
    if status == 204:
        return
    message = data.get('message') if type(data) is dict else None
    match = _BAD_PROXY.match(message) if type(message) is str else None
    if status == 400 and match:
        raise UnblockError('invalid_node', int(match[1]))
    raise UnblockError('invalid_core_config' if status == 400 else 'controller_failed')


class Controller:
    """Stateless calls, safe from several threads. Each call has its own connection."""

    def __init__(self, port, secret, *, timeout=5.0):
        self.port, self.timeout, self._secret = port, timeout, secret
        self._pool = warm.LoopbackPool(LOOPBACK, port, self._secret)

    def close(self):
        self._pool.close()

    def _open(self, method, path, body, timeout):
        connection = HTTPConnection(LOOPBACK, self.port, timeout=timeout)
        headers = {'Authorization': 'Bearer ' + self._secret}
        if body is not None:
            headers['Content-Type'] = 'application/json'
        connection.request(method, path, body, headers)
        return connection

    def _call(self, method, path, body=None, *, timeout=None):
        """Status and parsed body. Only transport problems raise here."""
        if body is not None:
            body = json.dumps(body, ensure_ascii=False).encode('utf-8')
        try:
            if warm.REUSE_LOOPBACK and '_open' not in self.__dict__:
                status, raw = self._pool.call(method, path, body, timeout or self.timeout, max_body=_MAX_BODY)
            else:
                with closing(self._open(method, path, body, timeout or self.timeout)) as connection:
                    answer = connection.getresponse()
                    raw = answer.read(_MAX_BODY + 1)
                    if answer.length and len(raw) <= _MAX_BODY:
                        raise HTTPException     # A core that ends in the middle of an answer. `read` does not tell.
                    status = answer.status
        except (OSError, HTTPException):
            raise UnblockError('controller_unavailable') from None
        if status == 401:
            raise UnblockError('controller_denied')
        try:
            data = json.loads(raw) if raw and len(raw) <= _MAX_BODY else None
        except (ValueError, RecursionError):
            data = None
        return status, data

    def _done(self, method, path, body=None, *, timeout=None, missing='controller_failed'):
        status, data = self._call(method, path, body, timeout=timeout)
        if status == 404:
            raise UnblockError(missing)
        if not 200 <= status < 300:
            raise UnblockError('controller_failed')
        return data

    def _object(self, path, missing='controller_failed'):
        data = self._done('GET', path, missing=missing)
        if type(data) is not dict:
            raise UnblockError('controller_failed')
        return data

    # -- status ------------------------------------------------------------

    def version(self):
        value = self._object('/version').get('version')
        if type(value) is not str:
            raise UnblockError('controller_failed')
        return value

    def settings(self):
        """Running general options: actual listener ports, TUN state, mode."""
        return self._object('/configs')

    def proxy(self, name):
        return self._object('/proxies/' + _segment(name), missing='unknown_node')

    def groups(self):
        """Every proxy group by name."""
        rows = self._object('/group').get('proxies') or []
        return {row['name']: Group(row['name'], str(row.get('type')), tuple(row.get('all') or ()),
                                   row.get('now') or None)
                for row in rows if type(row) is dict and type(row.get('name')) is str}

    def current(self, group):
        """The node behind nested groups, or None when the group balances connections."""
        name = group
        for _ in range(8):
            row = self.proxy(name)
            if type(row.get('all')) is not list:
                return name
            name = row.get('now')
            if type(name) is not str or not name:
                return None
        raise UnblockError('controller_failed')

    # -- choice ------------------------------------------------------------

    def select(self, group, name):
        status, _ = self._call('PUT', '/proxies/' + _segment(group), {'name': name})
        if status in (400, 404):
            raise UnblockError('unknown_node')
        if status != 204:
            raise UnblockError('controller_failed')

    def release(self, group):
        """Drop a fixed choice inside an automatic group and its cached decision."""
        status, _ = self._call('DELETE', '/proxies/' + _segment(group))
        return status == 204        # 400: a selector or a balancer has nothing to release.

    # -- delay -------------------------------------------------------------

    def _delay_query(self, url, timeout, expected):
        query = dict(url=url, timeout=max(1, min(int(timeout * 1000), _MAX_DELAY_MS)))
        if expected:
            query['expected'] = expected
        return '/delay?' + urlencode(query)

    def delay(self, name, url, timeout=5.0, expected=None):
        """Milliseconds through one node or group. Raises 'timeout' or 'unknown'."""
        path = '/proxies/' + _segment(name) + self._delay_query(url, timeout, expected)
        status, data = self._call('GET', path, timeout=timeout + 3)
        value = data.get('delay') if type(data) is dict else None
        if status == 200 and type(value) is int and value > 0:
            # Without TLS a stranger can answer the test. The core reports the
            # time anyway and only marks the node as dead for this address.
            if expected and url.startswith('http://') and not self._satisfied(name, url):
                raise UnblockError('unknown')
            return value
        raise UnblockError({404: 'unknown_node', 504: 'timeout'}.get(status, 'unknown'))

    def _satisfied(self, name, url):
        extra = self.proxy(name).get('extra')
        state = extra.get(url) if type(extra) is dict else None
        return type(state) is dict and state.get('alive') is True

    def group_delay(self, group, url, timeout=5.0, expected=None):
        """Test a whole group at once. Only the nodes that answered are returned."""
        path = '/group/' + _segment(group) + self._delay_query(url, timeout, expected)
        status, data = self._call('GET', path, timeout=timeout + 3)
        if status == 404:
            raise UnblockError('unknown_node')
        if status == 504:
            return {}
        if status != 200 or type(data) is not dict:
            raise UnblockError('controller_failed')
        return {name: value for name, value in data.items() if type(value) is int and value > 0}

    # -- connections -------------------------------------------------------

    def connections(self):
        rows = self._object('/connections').get('connections') or []
        return [Connection(row['id'], tuple(row.get('chains') or ()),
                           str(row.get('rulePayload') or '') if row.get('rule') == 'RuleSet' else '') for row in rows
                if type(row) is dict and type(row.get('id')) is str and _ID.fullmatch(row['id'])]

    def datagrams(self):
        """Bytes sent and received by each open flow of datagrams, without the questions for names."""
        found = {}
        for row in self._object('/connections').get('connections') or []:
            told = row.get('metadata') if type(row) is dict else None
            if type(told) is dict and told.get('network') == 'udp' and str(told.get('destinationPort')) != '53':
                found[row.get('id')] = row.get('upload') or 0, row.get('download') or 0
        return found

    def flows(self):
        """{id: (`tcp` or `udp`, servers and groups on its way, bytes sent, bytes received)} of everything that is open."""
        return {row['id']: ((row.get('metadata') or {}).get('network'), tuple(row.get('chains') or ()),
                            row.get('upload') or 0, row.get('download') or 0)
                for row in self._object('/connections').get('connections') or () if type(row) is dict and row.get('id')}

    def received(self, senders):
        """What the open connections of these other devices have brought them: {address: {connection: bytes}}, nothing empty.
        First what came through a server, then what came past it.
        """
        found, past = {}, {}
        for row in self._object('/connections').get('connections') or []:
            about = row.get('metadata') if type(row) is dict else None
            sender = about.get('sourceIP') if type(about) is dict else None
            if sender in senders and type(row.get('download')) is int and row['download'] > 0:
                (past if (row.get('chains') or ['DIRECT'])[0] == 'DIRECT' else found).setdefault(
                    sender, {})[str(row.get('id'))] = row['download']
        return found, past

    def routes(self):
        """Private: where each live connection leads and what carries it: (inner, host, port, first outbound).

        `inner` is a connection of the core itself, such as the one to the second server of a pair.
        """
        found = []
        for row in self._object('/connections').get('connections') or []:
            about = row.get('metadata') if type(row) is dict else None
            if type(about) is dict and row.get('chains'):
                found.append((about.get('type') == 'Inner', about.get('host') or about.get('destinationIP'),
                              str(about.get('destinationPort')), row['chains'][0]))
        return found

    def close_direct(self, groups):
        """Close what one of these groups has sent directly, connections of the core itself included. Asked until none is left:
        while one closes another can open."""
        for _ in range(5):
            rows = [row.id for row in self.connections() if row.chain[:1] == ('DIRECT',) and groups.intersection(row.chain)]
            if not rows:
                return
            self.close_rows(rows)
        raise UnblockError('controller_failed')

    def visits(self):
        """The open connections as `Visit`, those of the core itself left out."""
        found = []
        for row in self._object('/connections').get('connections') or []:
            about = row.get('metadata') if type(row) is dict else None
            chain = tuple(row.get('chains') or ()) if type(about) is dict else ()
            if chain and about.get('type') != 'Inner' and about.get('sourceIP') and _ID.fullmatch(str(row.get('id'))):
                found.append(Visit(str(about['sourceIP']), chain[0], row['id'], chain))
        return found

    def close_all(self):
        self._done('DELETE', '/connections')

    def close_connections(self, group, *, keep=None, only=None):
        """Close what goes through `group`: except through `keep`, or just through the names in `only`."""
        rows = [row for row in self.connections()
                if group in row.chain and (keep is None or keep not in row.chain)
                and (only is None or not only.isdisjoint(row.chain))]
        for row in rows:
            self._done('DELETE', '/connections/' + row.id)
        return len(rows)

    def close_rule(self, name):
        """Close what a rule set has sent past everything else."""
        self.close_rows([row.id for row in self.connections() if row.rule == name])

    def pages(self):
        """Private: the names behind the open TLS connections of programs: {name: whether no rule of the person names it}.

        Questions of our own that bring a login, and what the core itself opens, are left out.
        """
        found = {}
        for row in self._object('/connections').get('connections') or []:
            about = row.get('metadata') if type(row) is dict else None
            if (type(about) is not dict or about.get('type') == 'Inner' or about.get('inboundUser')
                    or about.get('network') != 'tcp' or str(about.get('destinationPort')) != '443'):
                continue
            name = about.get('host') if type(about.get('host')) is str and about.get('host') else about.get('sniffHost')
            if type(name) is str and name:
                name = name.lower().rstrip('.')
                found[name] = found.get(name, True) and row.get('rule') == 'Match'
        return found

    def close_sites(self, suffixes, *, exact=False):
        """A new country rule must also reach pages already open on the old route. `exact`: these names and none below them."""
        ids = []
        for row in self._object('/connections').get('connections') or []:
            about = row.get('metadata') if type(row) is dict else None
            if type(about) is not dict or about.get('type') == 'Inner':
                continue
            ident = row.get('id')
            if type(ident) is str and _ID.fullmatch(ident) and any(
                    type(host) is str and (host.lower().rstrip('.') in suffixes if exact
                                           else _under(host.lower().rstrip('.'), suffixes))
                    for host in (about.get('host'), about.get('sniffHost'))):
                ids.append(ident)
        self.close_rows(ids)

    def close_past(self, group):
        """Close what goes neither through `group` nor stays in this network: the direct way is no longer allowed."""
        self.close_rows([row.id for row in self.connections() if group not in row.chain and not row.rule.startswith(
            ('helpers-', 'loopback-', 'private-')) and not any(name.startswith('Guest-') for name in row.chain)])

    def others(self, group, keep):
        """What goes through `group` and not through `keep` now, for `close_rows`."""
        return tuple(row.id for row in self.connections() if group in row.chain and keep not in row.chain)

    def close_rows(self, idents):
        for ident in idents:
            self._done('DELETE', '/connections/' + ident)

    def flush_dns(self):
        self._done('POST', '/cache/dns/flush')

    # -- configuration -----------------------------------------------------

    def load(self, payload, *, timeout=60.0):
        """Replace the running configuration. `payload` is the encoded document.

        A node the core cannot parse raises 'invalid_node' with its position in
        `proxies` as `detail`. Nothing of the running configuration changes then.
        """
        status, data = self._call('PUT', '/configs?force=true', {'path': '', 'payload': payload.decode('utf-8')},
                                  timeout=timeout)
        loaded(status, data)

    def open_port(self, port):
        """Start, move or stop (0) the mixed listener of the running configuration."""
        self._done('PATCH', '/configs', {'mixed-port': port})

    # -- streams -----------------------------------------------------------

    def _lines(self, path, stop):
        """JSON objects from an endless answer until the core or `stop` ends it."""
        with (suppress(OSError, HTTPException, ValueError),
              closing(self._open('GET', path, None, self.timeout)) as connection, stop.closing(connection.sock)):
            # The core sends headers together with the first object, which may take long.
            connection.sock.settimeout(None)
            answer = connection.getresponse()
            while answer.status == 200 and (line := answer.readline(65536)):
                with suppress(ValueError):
                    row = json.loads(line)
                    if type(row) is dict:
                        yield row

    def traffic(self, stop=None):
        """One `Traffic` per second until `stop.set()` or the end of the core."""
        for row in self._lines('/traffic', stop or Closer()):
            yield Traffic(*(_count(row.get(key)) for key in ('up', 'down', 'upTotal', 'downTotal')))

    def warnings(self, stop=None):
        """Core warnings. Private text: it contains node names and destinations."""
        for row in self._lines('/logs?level=warning', stop or Closer()):
            if type(row.get('payload')) is str:
                yield row['payload']

    def arrivals(self, stop=None):
        """A `Visit` for each new connection. Its line names the site too, and that part goes no further than `_visit`."""
        for row in self._lines('/logs?level=info', stop or Closer()):
            if type(row.get('payload')) is str and (found := _visit(row['payload'])) is not None:
                yield found


class Closer:
    """Ends a blocking stream from another thread by closing its socket."""

    def __init__(self):
        self._lock = threading.Lock()
        self._socks = set()
        self.stopped = False

    def set(self):
        with self._lock:
            self.stopped = True
            for sock in self._socks:
                _shutdown(sock)

    @contextmanager
    def closing(self, sock):
        with self._lock:
            self._socks.add(sock)
            if self.stopped:
                _shutdown(sock)
        try:
            yield
        finally:
            with self._lock:
                self._socks.discard(sock)


def _shutdown(sock):
    with suppress(OSError):
        sock.shutdown(socket.SHUT_RDWR)


class DialErrors:
    """Follows the core log and tells why the node of one local user could not be dialled.

    The delay endpoint answers only "timeout" or "error". The reason appears in
    the log of a real connection, so a failed node gets one such connection as
    its own local user, and the log line is found by that user name.
    """

    def __init__(self, controller):
        self._closer = Closer()
        self._changed = threading.Condition()
        self._codes, self._socks = {}, {}
        self._thread = threading.Thread(target=self._read, args=(controller,), name='unblock-dial-errors', daemon=True)
        self._thread.start()

    def _read(self, controller):
        for text in controller.warnings(self._closer):
            match = _DIAL.search(text)
            if match:
                self._found(match[2], match[3])

    def _found(self, user, text):
        with self._changed:
            encrypted, sock = self._socks.get(user, (False, None))
            self._codes.setdefault(user, reason(text, encrypted))
            self._changed.notify_all()
        if sock is not None:
            # The core retries a failed dial for five seconds. The first reason is enough.
            _shutdown(sock)

    def watch(self, user, sock, encrypted):
        with self._changed:
            self._socks[user] = encrypted, sock

    def code(self, user, wait=0.0):
        """The reason, or None when the core reported no dial error."""
        with self._changed:
            self._changed.wait_for(lambda: user in self._codes, wait)
            self._socks.pop(user, None)
            return self._codes.get(user)

    def known(self, user):
        with self._changed:
            return user in self._codes

    def close(self):
        self._closer.set()
        self._thread.join(2)


@dataclass(frozen=True)
class Result:
    """`code` is None for a working node, otherwise one of `controller.FAILURES`,
    'invalid' (the core rejects the node) or 'not_checked' (the scan ended earlier)."""
    node: object
    delay: int | None = None
    code: str | None = None

    @property
    def ok(self):
        return self.code is None

    def public(self):
        return dict(self.node.public(), delay=self.delay, code=self.code)


UNVERIFIED_PENALTY_MS = 300
#: Seconds without another working server after which the quick ones have all answered.
QUIET = 0.8


def rank(results, *, seed=None):
    """Working nodes, the fastest first. Servers without a checked identity carry a 300 ms penalty.

    With `seed`, public nodes in the good-speed band follow the order of this device.
    """
    from ..nodes.profile import proven
    ok = [row for row in results if row.ok]

    def worth(row):
        return (row.delay or 0) + (0 if proven(row.node) else UNVERIFIED_PENALTY_MS)

    def order(rows):
        return sorted(rows, key=lambda row: (worth(row), not proven(row.node), row.delay or 0))

    if not seed or len(ok) <= 1:
        return order(ok)
    from ..nodes import spread
    public = [row for row in ok if row.node.source != 'personal']
    if public:
        public = spread.order_by_speed(public, worth, lambda row: row.node.key, seed)
    return order(row for row in ok if row.node.source == 'personal') + public


def expected_status(url):
    return '204' if urlsplit(url).path.endswith('generate_204') else '200-399'


@contextmanager
def _codes(default='core_start_failed'):
    try:
        yield
    except VpnError as exc:
        raise UnblockError(exc.code) from None
    except (OSError, ValueError, subprocess.SubprocessError) as exc:    # ValueError: a descriptor number above select().
        raise UnblockError('disk_full' if disk_full(exc) else default) from None


# -- core process ----------------------------------------------------------

#: Ends a privileged core after a crash of this application, first politely, because it has routes to remove.
#: The guard of ordinary cores refuses root.
_WATCHER = """import os, sys, time
sys.stdin.buffer.read()
for number in (15, *[0] * 30, 9):
    os.kill(int(sys.argv[1]), number)
    time.sleep(.1)
"""


@contextmanager
def _watched(pid):
    if getattr(sys, 'frozen', False):
        yield                           # The packaged program cannot run a line of Python.
        return
    watcher = subprocess.Popen([sys.executable, '-I', '-S', '-c', _WATCHER, str(pid)], stdin=subprocess.PIPE,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        yield
    finally:
        watcher.kill()                  # Before the core ends, so it can never meet a reused number.
        watcher.wait(5)
        watcher.stdin.close()


@contextmanager
def _unguarded(command, port, payload, reservation, owns=None):
    """A direct child. Used for a privileged process, which the guard refuses."""
    from proxy_workbench.vpn.wireguard import port_runtime as runtime

    with tempfile.TemporaryDirectory(prefix='pwb-core-') as directory:
        env = {name: directory for name in ('HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'TMPDIR')}
        env.update((name, os.environ[name]) for name in ('SYSTEMROOT',) if name in os.environ)
        reservation.close()
        child = subprocess.Popen([*command, '-d', directory, '-f', '-'], cwd=directory, env=env, umask=0o077,
                                 stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
        try:
            with child.stdin:
                child.stdin.write(payload)
            deadline = time.monotonic() + 8
            while True:
                with suppress(subprocess.TimeoutExpired):       # A busy computer delays the proof.
                    if (owns or runtime._owns)(child.pid, port):
                        break
                if child.poll() is not None:
                    raise UnblockError('core_start_failed')
                if time.monotonic() >= deadline:
                    raise UnblockError('listener_unverified')
                time.sleep(.05)
            with _watched(child.pid):
                yield SimpleNamespace(poll=child.poll, pid=child.pid, directory=directory)
        finally:
            child.terminate()
            with suppress(subprocess.TimeoutExpired):
                child.wait(5)
            child.kill()
            child.wait(5)


@contextmanager
def _windows(tool, port, payload, reservation):
    """A child in a kill-on-close job. Its listener is matched to the process before use."""
    from proxy_workbench.vpn.windows import port as proof
    from proxy_workbench.vpn.wireguard import port_job as job

    reservation.close()
    with job.run(tool, payload) as child:
        owner = proof._Owner(child, SimpleNamespace(control_port=port, mixed_port=port))
        deadline = time.monotonic() + 8
        while not owner.check():
            if time.monotonic() >= deadline:
                raise UnblockError('listener_unverified')
            time.sleep(.05)
        yield SimpleNamespace(poll=child.poll, pid=child.pid, directory=tool.parent)


class _Copy:
    """One verified copy of the core for everything that begins while `one_copy` is open."""

    def __init__(self):
        self.stack, self.tool, self.about = ExitStack(), None, None
        self.users, self._count, self._making = 1, threading.Lock(), threading.Lock()

    def take(self, runtime, binary, digest, version):
        """The path of the copy, or None when it was made of another core."""
        with self._count:
            if not self.users:
                return None
            self.users += 1                 # Before the work, so that `leave` never waits for it.
        try:
            with self._making:
                if self.about is None:
                    self.tool = self.stack.enter_context(runtime.verified_core(binary, digest, version))
                    self.about = binary, digest, version
                if self.about == (binary, digest, version):
                    return self.tool
        except BaseException:
            self.leave()
            raise
        self.leave()                        # The core was updated meanwhile.
        return None

    def leave(self):
        with self._count:
            self.users -= 1
            last = not self.users
        if last:
            self.stack.close()


_COPIES, _COPYING = {}, threading.Lock()


@contextmanager
def one_copy(data):
    """Until the end every `Cores` of this folder starts the same verified copy.

    A search looks at servers and then connects. A copy of its own for each of these takes almost half a second:
    macOS looks at every new program before its first start. The copy goes with the last one that uses it.
    """
    data = Path(data)
    with _COPYING:
        begun = data not in _COPIES
        copy = _COPIES.setdefault(data, _Copy())
    try:
        yield
    finally:
        if begun:
            with _COPYING:
                del _COPIES[data]
            with suppress(OSError):
                copy.leave()


class Cores:
    """The pinned core: copied and verified once, then started as often as needed."""

    def __init__(self, data, *, transferable=False):
        self.data = Path(data)
        self.version = None
        self.transferable = bool(transferable)
        self._stage = None
        self._stack = ExitStack()

    def __enter__(self):
        if sys.platform == 'win32':
            from proxy_workbench.vpn.wireguard import port_windows as runtime
        elif sys.platform in ('darwin', 'linux'):
            from proxy_workbench.vpn.wireguard import port_runtime as runtime
        else:
            raise UnblockError('unsupported_platform')
        with _codes():
            binary, digest, self.version = vpn_distribution.resolve_pinned(self.data)
            if self.transferable and sys.platform in ('darwin', 'linux') and os.getuid() != 0:
                from . import handover
                self._stage = handover.stage_transferable_core(binary, digest, self.version)
                self._tool = self._stage.tool
                self._stack.callback(self._stage.cleanup)
            else:
                copy = _COPIES.get(self.data)
                self._tool = copy and copy.take(runtime, binary, digest, self.version)
                if self._tool:
                    self._stack.callback(copy.leave)
                else:
                    self._tool = self._stack.enter_context(runtime.verified_core(binary, digest, self.version))
        return self

    def detach(self):
        if self._stage is not None:
            self._stage.detached = True

    def __exit__(self, *_):
        with suppress(OSError):
            self._stack.close()

    def start(self, port, config, reservation):
        """Context manager of one process. `poll()` of its value is None while it runs."""
        if sys.platform == 'win32':
            return _windows(self._tool, port, config.to_bytes(), reservation)
        if not os.getuid():
            return _unguarded([str(self._tool)], port, config.to_bytes(), reservation)
        if self.transferable:
            from . import handover
            return handover.start_transferable(self._tool, port, config, reservation)
        from proxy_workbench.vpn.wireguard import port_runtime as runtime
        return runtime.start(self._tool, port, config, reservation)


def _idle(port, secret):
    """Only the controller. Nodes arrive through it after the listener is verified."""
    return {
        'mode': 'rule', 'rules': ['MATCH,REJECT'], 'log-level': 'silent', 'ipv6': False,
        'allow-lan': False, 'bind-address': LOOPBACK, 'find-process-mode': 'off',
        'external-controller': f'{LOOPBACK}:{port}', 'secret': secret,
        'external-controller-cors': {'allow-origins': [f'http://{LOOPBACK}:{port}'], 'allow-private-network': False},
        'profile': {'store-selected': False, 'store-fake-ip': False}, 'geo-auto-update': False,
        'tun': {'enable': False}, 'dns': {'enable': False},
    }


class Core:
    """One running core process with its controller."""

    def __init__(self, cores):
        self.secret = secrets.token_urlsafe(32)
        self._stack, self._lock = ExitStack(), threading.Lock()
        try:
            port = self._start(cores)
        except UnblockError as exc:
            if exc.code not in ('listener_unverified', 'core_timeout'):
                raise
            port = self._start(cores)       # A busy computer can miss the deadline of one start.
        self.directory = Path(self._child.directory)
        self.controller = Controller(port, self.secret)
        self.started = time.monotonic()
        try:
            self._answer()
        except BaseException:
            self.close()
            raise

    def _start(self, cores):
        with socket.socket() as reservation, _codes():
            reservation.bind((LOOPBACK, 0))
            port = reservation.getsockname()[1]
            config = vpn_core._encode(_idle(port, self.secret))
            self._child = self._stack.enter_context(cores.start(port, config, reservation))
            return port

    def _answer(self):
        pauses = (.005, .01, .02, .05)
        attempt = 0
        while True:
            try:
                return self.controller.version()
            except UnblockError:
                if not self.alive() or time.monotonic() - self.started > 5:
                    raise
                time.sleep(pauses[min(attempt, len(pauses) - 1)])
                attempt += 1

    def alive(self):
        with suppress(VpnError):
            return self._child.poll() is None
        return False

    def provide_geoip(self, data):
        """The core reads country databases from its own folder, which is new for every process."""
        with _codes('geoip_missing'):
            found = [item for item in (Path(data) / 'vpn-core').iterdir()
                     if item.name.lower() in _GEOIP and item.is_file()]
            for source in found:
                if not (self.directory / source.name).exists():
                    shutil.copyfile(source, self.directory / source.name)
        if not found:
            # Without the file the core would download one around the VPN.
            raise UnblockError('geoip_missing')

    def listen(self, port):
        """Open the mixed listener and confirm that this very core holds it."""
        self.controller.open_port(port)
        # The core reports the port even when it closed the listener because UDP was taken.
        with socket.socket() as probe:
            probe.settimeout(2)
            if self.controller.settings().get('mixed-port') != port or probe.connect_ex((LOOPBACK, port)):
                raise UnblockError('port_unavailable')

    @property
    def pid(self):
        return getattr(self._child, 'pid', None)

    @property
    def guard_pid(self):
        return getattr(self._child, 'guard_pid', None)

    @property
    def core_started(self):
        return getattr(self._child, 'core_started', '')

    @property
    def keepalive_fd(self):
        return getattr(self._child, 'keepalive_fd', None)

    @property
    def transferable(self):
        return callable(getattr(self._child, 'detach', None))

    def detach(self):
        self._detached = True
        return self._child.detach()

    def force_close(self):
        self._detached = False
        if hasattr(self._child, 'detached'):
            self._child.detached = False
        if hasattr(self._child, 'close_keepalive'):
            self._child.close_keepalive()
        return self.close()

    def close(self):
        """False when the end of the process could not be confirmed in the usual way."""
        with self._lock:
            self.controller.close()
            if getattr(self, '_detached', False):
                with suppress(VpnError, OSError, subprocess.SubprocessError):
                    self._stack.close()
                return True
            try:
                self._stack.close()
            except (VpnError, OSError, subprocess.SubprocessError):
                self._reap()
                return False
        return True

    def _reap(self):
        """The guard died without its core. Only this core knows the secret, so an answer proves the process."""
        with suppress(UnblockError, OSError):
            for _ in range(20):
                self.controller.version()
                os.kill(self._child.pid, getattr(signal, 'SIGKILL', signal.SIGTERM))
                time.sleep(.05)


# -- nodes the core refuses -------------------------------------------------

#: The core named a node, refused the whole document, or fell silent or died while reading it.
_REFUSALS = frozenset({'invalid_node', 'invalid_core_config', 'controller_failed', 'controller_unavailable'})


def refused(cores, proxies, encode, *, timeout=15.0, cancelled=None):
    """Positions of the outbounds that the core does not take even alone.

    The core names a bad node only in some errors, otherwise the list is halved until
    the node is alone. Temporary cores do the work, so a running one keeps its configuration.
    `cancelled` is a function asked before every attempt. True raises 'interrupted'.
    """
    bad, silent, waiting, core = set(), set(), [list(range(len(proxies)))], None
    try:
        while waiting:
            if cancelled and cancelled():   # Many nodes that kill the core take a minute.
                raise UnblockError('interrupted')
            part = waiting.pop()
            core = core or Core(cores)
            # The entry of a chain may be in another part. A missing one is not a fault of this node.
            rows = [{name: value for name, value in proxies[index].items() if name != 'dialer-proxy'} for index in part]
            config = dict(_idle(core.controller.port, core.secret), **{'mixed-port': 0, 'proxies': rows})
            try:
                core.controller.load(encode(config), timeout=timeout)
            except UnblockError as exc:
                if exc.code not in _REFUSALS:
                    raise
                if exc.code == 'controller_unavailable':    # It died, and that is not always visible at once.
                    core.close()
                    core = None
                if exc.code == 'invalid_node' and exc.detail < len(part):
                    bad.add(part.pop(exc.detail))
                    waiting.append(part)
                elif len(part) > 1:
                    middle = len(part) // 2
                    waiting += [part[middle:], part[:middle]]
                elif exc.code == 'controller_unavailable' and part[0] not in silent:
                    silent.add(part[0])         # A busy computer is silent too, so ask once more.
                    waiting.append(part)
                else:
                    bad.update(part)
    finally:
        if core is not None:
            core.close()
    return sorted(bad)


# -- node tests ------------------------------------------------------------

def measure(names, work, *, parallel, stopped, found, serial_key=None, stop_event=None):
    """Run `work(name)` for every name, at most `parallel` at once, and report in this thread.

    When `parallel == 1`, each item completes and `found(result)` runs before the next item is
    submitted so `stopped()` can stop after the first hit. When `serial_key` is provided and
    `parallel > 1`, items sharing the same non-None key run strictly one after the other.
    """
    names = list(names)
    if not names:
        return
    limit = max(1, min(parallel, len(names)))
    pool = ThreadPoolExecutor(limit, thread_name_prefix='unblock-test')
    waiter = warm.FutureWaiter(stop_event) if stop_event is not None else None
    try:
        if limit == 1:
            for name in names:
                if stopped():
                    break
                future = pool.submit(work, name)
                if waiter is not None:
                    waiter.track(future)
                    waiter.wait({future}, stopped, poll_fallback=.1)
                else:
                    while not future.done() and not stopped():
                        wait({future}, timeout=.1, return_when=FIRST_COMPLETED)
                if not future.done() and stopped():
                    future.cancel()
                    break
                try:
                    result = future.result()
                except InterruptedError:
                    if stopped():
                        continue
                    raise
                found(result)
            return
        if serial_key is None:
            places = {}
            for place, name in enumerate(names):
                future = pool.submit(work, name)
                if waiter is not None:
                    waiter.track(future)
                places[future] = place
            waiting = set(places)
            while waiting and not stopped():
                if waiter is not None:
                    done, waiting = waiter.wait(waiting, stopped, poll_fallback=.1)
                else:
                    done, waiting = wait(waiting, timeout=.1, return_when=FIRST_COMPLETED)
                for future in sorted(done, key=places.get):     # Of those that are ready the first of the list count.
                    try:
                        result = future.result()
                    except InterruptedError:        # It still waited for its turn when the others had found enough.
                        if stopped():
                            continue
                        raise
                    found(result)
            return
        order = {name: place for place, name in enumerate(names)}
        active_keys, queues, places, waiting = {}, {}, {}, set()
        for name in names:
            key = serial_key(name)
            if key is None or key not in active_keys:
                future = pool.submit(work, name)
                if waiter is not None:
                    waiter.track(future)
                places[future] = (order[name], key)
                waiting.add(future)
                if key is not None:
                    active_keys[key] = True
            else:
                queues.setdefault(key, []).append(name)
        while waiting and not stopped():
            if waiter is not None:
                done, waiting = waiter.wait(waiting, stopped, poll_fallback=.1)
            else:
                done, waiting = wait(waiting, timeout=.1, return_when=FIRST_COMPLETED)
            for future in sorted(done, key=lambda item: places[item][0]):
                _, key = places[future]
                try:
                    result = future.result()
                except InterruptedError:
                    if stopped():
                        continue
                    raise
                found(result)
                if key is not None and not stopped():
                    queue = queues.get(key)
                    if queue:
                        nxt = queue.pop(0)
                        nxt_future = pool.submit(work, nxt)
                        if waiter is not None:
                            waiter.track(nxt_future)
                        places[nxt_future] = (order[nxt], key)
                        waiting.add(nxt_future)
                    else:
                        active_keys.pop(key, None)
    finally:
        if waiter is not None:
            waiter.close()
        pool.shutdown(wait=False, cancel_futures=True)


def _explain(port, password, user, node, url, errors, timeout):
    """Open one real connection through a failed node and tell why it failed.

    A dial error comes from the core log. When the dial worked but the server
    hung up or answered with something else, it did not accept the account.
    """
    parts = urlsplit(url)
    target = f'{parts.hostname}:{parts.port or (443 if parts.scheme == "https" else 80)}'
    outcome, end = None, time.monotonic() + timeout

    def patient(step):
        """Wait in short turns. Windows does not wake a socket that waits when another thread shuts it down."""
        while True:
            try:
                return step()
            except TimeoutError:
                if errors.known(user) or time.monotonic() >= end:
                    raise
    # The duplicate stays valid when the TLS wrapper below takes the socket over.
    with suppress(OSError), socket.create_connection((LOOPBACK, port), timeout) as sock, sock.dup() as handle:
        errors.watch(user, handle, node.security != 'none')
        sock.settimeout(min(timeout, .2))
        try:
            token = base64.b64encode(f'{user}:{password}'.encode()).decode()
            sock.sendall(f'CONNECT {target} HTTP/1.1\r\nHost: {target}\r\nProxy-Authorization: Basic {token}\r\n\r\n'
                         .encode())
            head = b''
            while b'\r\n\r\n' not in head and (part := patient(lambda: sock.recv(4096))):
                head += part
            if parts.scheme == 'https':
                with ssl.create_default_context().wrap_socket(sock, server_hostname=parts.hostname,
                                                              do_handshake_on_connect=False) as secure:
                    patient(secure.do_handshake)
                    return 'unknown'    # It works now. The test itself failed for another reason.
            sock.sendall(f'HEAD {parts.path or "/"} HTTP/1.1\r\nHost: {parts.netloc}\r\nConnection: close\r\n\r\n'
                         .encode())
            outcome = 'unknown' if patient(lambda: sock.recv(16)) else None
        except ssl.SSLCertVerificationError:
            return 'tls'
        except TimeoutError:
            outcome = 'timeout'
        except OSError:
            pass
    code = errors.code(user, .2)
    if code or outcome:
        return code or outcome
    return 'auth' if SECRETS & node.options.keys() else 'unknown'


def _how(result):
    """What the connection to the server came to. Whoever refuses an account or a certificate has answered."""
    return {'refused': 'refused', 'timeout': 'silent', 'dns': 'silent'}.get(result.code, 'open')


class _Scan:
    """One `check` call. Every batch has its own temporary core."""

    #: So many servers are enough to begin with, and those whose names take long stay `not_checked`. 0 waits for all.
    enough = 0
    #: With so many working servers a scan ends when no other one has answered for `QUIET` seconds. 0 waits for all.
    few = 0
    quiet = None

    def __init__(self, cores, *, url, timeout, want, parallel, dns, cancelled, on_result, spoken=None, warm_core=None):
        self.cores, self.url, self.timeout, self.want = cores, url, timeout, want
        self.parallel, self.dns, self.cancelled, self.on_result = parallel, dns, cancelled, on_result
        data = getattr(cores, 'data', None)
        if isinstance(data, (str, Path)):
            self.dns = dns_guard.scan_dns(data, dns)
        self.results, self.working = {}, 0
        self.spoken = {} if spoken is None else spoken      # Key -> a server that got a connection from here.
        self._hosts = {}                    # The names of strangers' servers, see `pins`.
        self._lock = threading.Lock()
        self._warm_core = warm_core
        self._stop_event = warm.StopSignal()
        self.ended, self._heard = False, 0.0

    def stopped(self):
        if self.few and self.working >= self.few and time.monotonic() - self._heard > (
                QUIET if self.quiet is None else self.quiet):
            self.ended = True
            self._stop_event.set()
        return self.ended or bool(self.cancelled and self.cancelled())

    def found(self, result):
        with self._lock:
            if self.stopped() or result.node.key in self.results:
                return
            self.results[result.node.key] = result
            self.working += result.ok
            if result.ok:
                self._heard = time.monotonic()
            self.ended = bool(
                (self.want and self.working >= self.want)
                or (self.few and self.working >= self.few and self.quiet == 0)
            )
            if self.ended:
                self._stop_event.set()
        if self.on_result:
            self.on_result(result)

    def _links(self, node):
        """The servers that the core speaks to for this one."""
        return (node,)

    def _pinned(self, nodes):
        """Without the servers of strangers whose name leads into a private network or nowhere."""
        links = {node.key: tuple(self._links(node)) for node in nodes}
        rows = [link for part in links.values() for link in part]
        scope = {'encrypted': self.dns.resolvers} if isinstance(self.dns, dns_guard.Bootstrap) else {}
        good = {node.key for node in pins.look(rows, self.enough, **scope)}
        self._hosts.update(pins.table(rows, **scope))
        left = [node for node in nodes if all(link.key in good for link in links[node.key])]
        if len(left) < len(nodes):
            keys = {node.key for node in left}
            for node in nodes:
                if node.key not in keys and not (self.enough and any(pins.unasked(link, **scope) for link in links[node.key])):
                    self.found(Result(node, code='dns'))
        return left

    def run(self, nodes):
        try:
            self.batch(self._pinned([node for node in nodes if node.key not in self.results]))
        except BaseException:
            self.ended = True           # The rest of a long list must not delay the error.
            self._stop_event.set()
            raise

    def batch(self, nodes):
        nodes = [node for node in nodes if node.key not in self.results]
        if not nodes or self.stopped():
            return
        try:
            core = (self._warm_core.claim(wait=True, refill=True) if self._warm_core is not None else None) or Core(self.cores)
            try:
                self._run(core, nodes)
            finally:
                core.close()
        except UnblockError as exc:
            if self.stopped():
                return
            # One node took the whole core down or made the document unreadable. Halve the batch until it is alone.
            code = {'controller_unavailable': 'unknown', 'invalid_core_config': 'invalid'}.get(exc.code)
            if code is None:
                raise
            if len(nodes) == 1:
                return self.found(Result(nodes[0], code=code))
            middle = len(nodes) // 2
            self.batch(nodes[:middle])
            self.batch(nodes[middle:])

    def _config(self, nodes, password):
        users = [f'n{index}' for index in range(len(nodes))]
        config = {
            'mixed-port': 0, 'allow-lan': False, 'bind-address': LOOPBACK, 'mode': 'rule', 'log-level': 'silent',
            'ipv6': True, 'find-process-mode': 'off', 'geo-auto-update': False, 'tun': {'enable': False},
            'profile': {'store-selected': False}, 'dns': self.dns or {'enable': False}, 'hosts': dict(self._hosts),
            'authentication': [f'{user}:{password}' for user in users],
            'proxies': self._proxies(users, nodes),
            'rules': [*(f'IN-USER,{user},{user}' for user in users), 'MATCH,REJECT'],
        }
        if isinstance(self.dns, dns_guard.Bootstrap):
            dns_guard.wireguard(config['proxies'], self.dns['nameserver'])
        return dict(zip(users, nodes)), vpn_core._encode(config).to_bytes()

    def _proxies(self, users, nodes):
        return [with_own_dns(node.outbound(user)) for user, node in zip(users, nodes)]

    def _load(self, core, nodes, password):
        while nodes:
            named, payload = self._config(nodes, password)
            try:
                core.controller.load(payload)
                return named
            except UnblockError as exc:
                if exc.code != 'invalid_node' or not 0 <= exc.detail < len(nodes):
                    raise
                self.found(Result(nodes[exc.detail], code='invalid'))
                nodes = nodes[:exc.detail] + nodes[exc.detail + 1:]
        return {}

    def _run(self, core, nodes):
        password = secrets.token_urlsafe(24)
        named = self._load(core, nodes, password)
        for _ in range(3):
            with suppress(UnblockError):
                port = _free_port()
                core.listen(port)
                break
        else:
            port = None
        errors = DialErrors(core.controller)
        expected = expected_status(self.url)

        def work(user):
            node = named[user]
            self.spoken[node.key] = node
            try:
                return Result(node, core.controller.delay(user, self.url, self.timeout, expected))
            except UnblockError as exc:
                code = exc.code
            if code == 'controller_unavailable' and not self.stopped():
                raise UnblockError(code)
            if code == 'unknown' and port and not self.stopped():
                code = _explain(port, password, user, node, self.url, errors, min(self.timeout, 3))
            return Result(node, code=code)

        def paced(user):
            # A line that is too busy refuses for the servers: 3,003 of 5,609 were once called refused that way.
            return pace.through_core(lambda: work(user), named[user].server, _how, self.stopped)

        try:
            measure(list(named), paced, parallel=self.parallel, stopped=self.stopped, found=self.found,
                    serial_key=lambda user: _wg_key(named[user]), stop_event=self._stop_event)
        finally:
            errors.close()


def check(data, nodes, *, url=TEST_URL, timeout=5.0, want=None, parallel=64, batch=BATCH, jobs=2,
          dns=None, cancelled=None, on_result=None, cores=None, spoken=None, enough=0, few=0,
          warm_core=None, quiet=None):
    """Test any list of nodes with temporary cores. One `Result` per distinct node, in order.

    `want` ends the scan after that many working nodes, `cancelled` is a function
    asked about ten times a second, `on_result` runs in a scan thread. `dns` is a
    Mihomo `dns` object for the names of the servers; the default is the system resolver. `spoken` is a dict for
    the servers that got a connection, also those whose answer nobody waited for. `enough`: with so many
    servers ready the rest does not hold them up by the search for their names, and stays `not_checked`.
    `few`: with so many working ones nobody waits for the silent rest either, once a moment brings no other.
    """
    nodes = unique(nodes)
    parts = [nodes[start:start + batch] for start in range(0, len(nodes), batch)]
    if not parts:
        return []
    wg_keys = [key for node in nodes if (key := _wg_key(node))]
    if len(wg_keys) != len(set(wg_keys)):
        jobs = 1
    jobs = min(jobs, len(parts))
    with nullcontext(cores) if cores is not None else Cores(data) as ready:
        scan = _Scan(ready, url=url, timeout=timeout, want=want, parallel=max(1, parallel // jobs), dns=dns,
                     cancelled=cancelled, on_result=on_result, spoken=spoken, warm_core=warm_core)
        scan.enough, scan.few = enough, few
        if quiet is not None:
            scan.quiet = quiet
        with ThreadPoolExecutor(jobs, thread_name_prefix='unblock-scan') as pool:
            for future in [pool.submit(scan.run, part) for part in parts]:
                future.result()
    return [scan.results.get(node.key) or Result(node, code='not_checked') for node in nodes]
