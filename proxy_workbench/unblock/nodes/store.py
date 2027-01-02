"""Saved nodes and subscriptions of one profile: `<data>/unblock/nodes.json`.

The file holds keys and subscription addresses, so it is private (0600), replaced
atomically and changed under a lock shared by every process of the profile. A node
stays while somebody owns it: the person who pasted it, a subscription or the
public list. A refresh therefore never touches nodes that were added by hand.
"""
from __future__ import annotations

import asyncio
import base64
from collections import namedtuple
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, field
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import threading
import time
from urllib.parse import unquote

from proxy_workbench.base.held import patiently as _patiently
from proxy_workbench.base.maintenance import exclusive_lock
from . import modern, public_nodes, put_aside
from .model import MAX_NAME, MAX_NODES, Node, UnblockError, unique


SCHEMA = 1
MAX_FILE = 64 * 1024 * 1024
MAX_SUBSCRIPTIONS = 100
HISTORY = 20                    # checks that count towards the success share
NETWORKS = 8                    # networks remembered for each node
MAX_REMOVED = 20_000            # public servers the person removed, the oldest are forgotten first
LOCK_WAIT = 10.0
INTERVAL = 12 * 3600
MIN_INTERVAL, MAX_INTERVAL = 15 * 60, 30 * 86400
RETRY = 15 * 60                 # first pause after a failed refresh, doubled up to the interval
PARALLEL = 4
EXPORTS = ('links', 'base64', 'mihomo')
#: Proxies the core always has. One node with such a name makes it refuse the whole file.
BUILT_IN = frozenset({'DIRECT', 'REJECT', 'REJECT-DROP', 'COMPATIBLE', 'PASS', 'PASS-RULE', 'GLOBAL'})
MANUAL, PUBLIC = 'manual', 'public'
#: Proxies that the application has found and checked, and the person's own ones from "My proxies".
FOUND, OWN = 'found', 'own'
STRANGERS = frozenset({PUBLIC, FOUND})
GROUPS = frozenset({MANUAL, PUBLIC, FOUND, OWN})
_CODE = re.compile(r'[a-z][a-z0-9_]{0,39}')
_ID = re.compile(r's-[0-9a-f]{12}')
_KEY = re.compile('[0-9a-f]{64}')
_CHECK = {'history', 'delay', 'code', 'at'}
_DEEP = re.compile(r'(?!https?:)[a-z][a-z0-9+.-]*://'
                   r'(?:[^\s?#]*\?(?:[^\s#]*&)?url=|(?:import|add|install-sub|install-config)/)'
                   r'(https(?:://|%3a%2f%2f)[^\s"\'<>]+)', re.I)
_PACKED = re.compile(r'(?:shadowrocket://add/)?sub://([\w+/-]+)', re.I | re.A)
#: Query fields of an HTTPS proxy, `https://host:port?sni=...`. A subscription has fields of its own.
_PROXY_FIELDS = frozenset('sni peer insecure allowinsecure allow-insecure skip-cert-verify pcs pinsha256 hpkp fp alpn '
                          'ech tls security udp tfo mptcp ip-version remark remarks'.split())

#: The beginning of a saved node or subscription, for a damaged file.
_ROW = re.compile(r'\{\s*"(?:name|id)"\s*:')

#: A line of a paste that was not read, with the same names as `formats.Skip`.
Skipped = namedtuple('Skipped', 'line code')


def _label(value, limit=MAX_NAME):
    return ' '.join(''.join(c if c.isprintable() else ' ' for c in str(value or '')).split())[:limit]


@dataclass
class _Record:
    node: Node
    owners: list
    enabled: bool = True
    added: int = 0
    checks: dict = field(default_factory=dict)

    def row(self):
        return dict(name=self.node.name, options=self.node.options, owners=self.owners,
                    enabled=self.enabled, added=self.added, checks=self.checks)


@dataclass
class _Subscription:
    id: str
    url: str = field(repr=False)
    name: str = ''
    interval: int | None = None     # None follows the provider's hint
    hint: int | None = None
    enabled: bool = True
    added: int = 0
    attempted: int | None = None
    updated: int | None = None      # last good version
    failures: int = 0
    error: str | None = None
    userinfo: dict = field(default_factory=dict)
    ignored: list = field(default_factory=list)     # nodes the person removed from it

    def __post_init__(self):
        moments = (self.interval, self.hint, self.attempted, self.updated)
        if not (_ID.fullmatch(self.id) and type(self.name) is str and type(self.error) in (str, type(None))
                and all(type(value) in (int, type(None)) for value in moments)
                and type(self.failures) is type(self.added) is int and type(self.enabled) is bool
                and type(self.userinfo) is dict and all(type(value) is int for value in self.userinfo.values())
                and type(self.ignored) is list):
            raise ValueError
        public_nodes.clean_url(self.url)

    @property
    def pause(self):
        wanted = self.interval or self.hint or INTERVAL
        return min(wanted, RETRY * 2 ** min(self.failures - 1, 16)) if self.failures else wanted

    @property
    def next(self):
        return 0 if self.attempted is None else self.attempted + self.pause

    def public(self, nodes):
        info = self.userinfo
        total, used = info.get('total'), info.get('upload', 0) + info.get('download', 0)
        host = public_nodes.httpx.URL(self.url).host
        return dict(id=self.id, name=self.name or host, host=host, enabled=self.enabled, nodes=nodes,
                    interval=self.interval or self.hint or INTERVAL, added=self.added, attempted=self.attempted,
                    updated=self.updated, next=self.next, failures=self.failures, error=self.error,
                    traffic=dict(used=used, total=total or None, left=max(0, total - used) if total else None)
                    if info else None, expires=info.get('expire') or None)


@dataclass
class _State:
    salt: str
    nodes: dict = field(default_factory=dict)
    subscriptions: dict = field(default_factory=dict)
    unreadable: list = field(default_factory=list)  # rows of another version, kept as they are
    removed: dict = field(default_factory=dict)     # keys of public servers that must not come back


@dataclass(frozen=True)
class Entry:
    """A saved node with its state. `check` is the latest result, or None."""

    node: Node
    enabled: bool
    manual: bool
    subscriptions: tuple
    added: int
    check: dict | None
    groups: tuple = ()              # PUBLIC, FOUND and OWN

    def public(self):
        return dict(self.node.public(), enabled=self.enabled, manual=self.manual,
                    subscriptions=list(self.subscriptions), added=self.added,
                    check=dict(self.check) if self.check else None)


@dataclass(frozen=True)
class Added:
    """`added` nodes are new, `known` were already saved. `subscriptions` holds ids to pass to `refresh`."""

    added: int
    known: int
    skipped: tuple
    kind: str
    subscriptions: tuple = ()


@dataclass(frozen=True)
class Refreshed:
    """`state` is 'updated', 'unchanged' or 'failed'. After a failure the previous nodes stay."""

    id: str
    state: str
    code: str | None = None
    added: int = 0
    removed: int = 0
    total: int = 0


@dataclass(frozen=True)
class Exported:
    """`skipped` holds `(node id, code)` for nodes the format cannot express."""

    data: bytes = field(repr=False)
    count: int
    skipped: tuple


def subscription_url(text):
    """The https address when the text is one address or a client's import button, else None.

    `ssconf://` is an https address in the spelling of Outline, `sub://` holds one in base64.
    """
    text = text.strip() if isinstance(text, str) else ''
    if not text or len(text) > 2 * public_nodes.MAX_URL or len(text.split()) != 1:
        return None
    text = re.sub('^ssconf://', 'https://', text, flags=re.I)
    packed, deep = _PACKED.match(text), _DEEP.match(text)
    if packed:
        body = packed[1].replace('-', '+').replace('_', '/')
        try:
            text = base64.b64decode(body + '=' * (-len(body) % 4)).decode().strip()
        except ValueError:
            return None
    elif deep:
        text = deep[1]
        # An encoded address ends at the next parameter, a plain one is the rest of the text.
        if '%3a%2f%2f' in text[:16].lower():
            text = unquote(re.split('[&#]', text)[0])
    if not re.match('https://', text, re.I):
        return None
    try:
        url = public_nodes.httpx.URL(public_nodes.clean_url(text))
    except UnblockError:
        return None
    # `https://user:password@host:port` without a path is a proxy, not a subscription.
    fields = {name.lower().replace('_', '-') for name in url.params}
    return str(url) if url.path not in ('', '/') or fields - _PROXY_FIELDS else None


def userinfo(value):
    """Numbers of a `subscription-userinfo` header. Unknown and broken fields are left out."""
    result = {}
    for item in str(value or '')[:1024].lower().replace(' ', '').split(';'):
        name, _, number = item.partition('=')
        if name in ('upload', 'download', 'total', 'expire'):
            try:
                number = float(number) if not number.isdigit() else int(number)
                if 0 <= number < 2 ** 63:
                    result[name] = int(number)
            except ValueError:
                pass
    return result


def _notes(raw):
    """Subscription headers, or the same fields written as comments at the top of the text."""
    found = dict(getattr(raw, 'headers', None) or {})
    for line in bytes(raw[:4096]).decode('utf-8', 'replace').splitlines():
        name, colon, value = line.lstrip('#/ ').partition(':')
        if line.startswith(('#', '//')) and colon and name.strip().lower() in public_nodes.HEADERS:
            found.setdefault(name.strip().lower(), value.strip())
    title = found.get('profile-title', '')
    if title.startswith('base64:'):
        try:
            title = base64.b64decode(title[7:] + '=' * (-len(title[7:]) % 4)).decode()
        except ValueError:
            title = ''
    hours = found.get('profile-update-interval', '')
    try:
        hint = min(MAX_INTERVAL, max(3600, int(float(hours) * 3600)))
    except (ValueError, OverflowError):
        hint = None
    return _label(title), hint, userinfo(found.get('subscription-userinfo'))


def _check(item):
    """`(node reference, delay, code)` from a mapping, or from an object with the same names."""
    def read(*names):
        for name in names:
            value = item.get(name) if isinstance(item, dict) else getattr(item, name, None)
            if value is not None:
                return value

    delay, code = read('delay'), read('code', 'error')
    if code is None and not (type(delay) in (int, float) and math.isfinite(delay) and delay >= 0):
        code = 'unknown'
    if code is not None and not (isinstance(code, str) and _CODE.fullmatch(code)):
        code = 'unknown'
    return read('key', 'node', 'id'), None if code else round(delay), code


def _readable(check):
    """A damaged check is dropped alone: the node it belongs to still works."""
    return (type(check) is dict and check.keys() == _CHECK and type(check['at']) is int
            and type(check['history']) is str and re.fullmatch('[01]+', check['history'])
            and type(check['delay']) in (int, type(None)) and type(check['code']) in (str, type(None)))


def _view(checks, network):
    """The check to show: of the given network, or the most recent one."""
    if network is None and checks:
        network = max(checks, key=lambda name: checks[name]['at'])
    row = checks.get(network)
    if not row:
        return None
    return dict(ok=row['history'].endswith('1'), at=row['at'], delay=row['delay'], code=row['code'],
                success=round(row['history'].count('1') / len(row['history']), 3), network=network)


def _rank(entry):
    check = entry.check
    if check is None:
        return 1, 0, 0
    return 0 if check['ok'] else 2, -check['success'], check['delay'] if check['delay'] is not None else math.inf


def exact(code, before):
    """The core often knows only that a proxy failed. The reason that the proxy itself has named says more."""
    return before if code == 'unknown' and str(before).startswith('proxy_') else code


class Store:
    """All methods may be called from any thread. Every change is one locked read, edit and replace."""

    def __init__(self, data_dir, *, clock=time.time, vault=None):
        self.folder = Path(data_dir) / 'unblock'
        self.path = self.folder / 'nodes.json'
        self._clock = clock
        self._vault = vault
        self._mutex = threading.RLock()
        self._cache = None

    def _profile_vault(self):
        if self._vault is None:
            from proxy_workbench.base.vault import ProfileVault
            self._vault = ProfileVault(self.folder.parent)
        return self._vault

    # File

    def _stamp(self):
        try:
            info = os.stat(self.path)
        except FileNotFoundError:
            return None
        except OSError:
            raise UnblockError('store_unreadable') from None
        return info.st_mtime_ns, info.st_size, info.st_ino

    def _load(self):
        stamp = self._stamp()
        if stamp is None:
            return _State(secrets.token_hex(16))
        if self._cache and self._cache[0] == stamp:
            return self._cache[1]
        code = 'store_damaged'
        try:
            from proxy_workbench.base import vault as os_vault
            fd = os.open(self.path, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0))
            with os.fdopen(fd, 'rb') as stream:
                raw = stream.read(MAX_FILE + 1)
            if len(raw) > MAX_FILE:
                raise ValueError
            if os_vault.is_sealed(raw):
                try:
                    raw = self._profile_vault().unseal_bytes(raw, item='nodes')
                except os_vault.VaultLockedError:
                    raise UnblockError('vault_locked') from None
                except os_vault.VaultKeyLostError:
                    raise UnblockError('vault_key_lost') from None
                except os_vault.VaultUnavailableError:
                    raise UnblockError('vault_locked') from None
                except os_vault.VaultCorruptError:
                    raise ValueError from None
            document = json.loads(raw)
            if type(document) is dict and type(document.get('schema')) is int and document['schema'] > SCHEMA:
                code = 'store_newer'
            else:
                state = self._decode(document)
                self._cache = stamp, state
                return state
        except UnblockError as exc:
            if exc.code in ('vault_locked', 'vault_key_lost'):
                raise
        except OSError:
            code = 'store_unreadable'
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            pass
        # The file stays as it is: it may be the only copy of somebody's keys.
        raise UnblockError(code)

    @staticmethod
    def _decode(document):
        if document['schema'] != SCHEMA or type(document['salt']) is not str:
            raise ValueError
        state = _State(document['salt'])
        state.removed = {key: None for key in document.get('removed') or () if type(key) is str and _KEY.fullmatch(key)}
        for row in document['subscriptions']:
            item = _Subscription(**row)
            state.subscriptions[item.id] = item
        for row in document['nodes']:
            try:
                node = Node.build(row['options'], row['name'])
                checks = {network: check for network, check in row['checks'].items() if _readable(check)}
                state.nodes[node.key] = _Record(node, list(map(str, row['owners'])), row['enabled'] is True,
                                                int(row['added']), checks)
            except (UnblockError, KeyError, TypeError, ValueError, AttributeError, OverflowError):
                state.unreadable.append(row)
        return state

    def repair(self):
        """Put a damaged file aside and go on with what can be read in it. True when that was necessary.

        The damaged file stays next to the new one, because it may be the only copy of somebody's keys.
        """
        with self._mutex, self._locked():
            try:
                self._load()
                put_aside.take_back(self)
                return False
            except UnblockError as exc:
                if exc.code != 'store_damaged':
                    raise
            try:
                from proxy_workbench.base import vault as os_vault
                with _patiently(lambda: open(self.path, 'rb')) as stream:
                    raw = stream.read(MAX_FILE)
                aside = self.folder / f'nodes.damaged-{secrets.token_hex(4)}.json'
                _patiently(lambda: os.replace(self.path, aside))
                os_vault.restrict_path(aside, 0o600)
            except OSError:
                raise UnblockError('store_unwritable') from None
            try:
                self._save(_salvage(raw))
            except UnblockError:
                with suppress(OSError):
                    _patiently(lambda: os.replace(aside, self.path))  # The next start tries again.
                raise
            return True

    def _save(self, state):
        document = dict(schema=SCHEMA, salt=state.salt, subscriptions=[asdict(s) for s in state.subscriptions.values()],
                        nodes=[r.row() for r in state.nodes.values()] + state.unreadable,
                        removed=list(state.removed)[-MAX_REMOVED:])
        raw = json.dumps(document, ensure_ascii=False, separators=(',', ':')).encode()
        if len(raw) > MAX_FILE:             # `_load` would refuse this file, and with it every saved node.
            raise UnblockError('too_many_nodes')
        from proxy_workbench.base import vault as os_vault
        pv = self._profile_vault()
        if pv.is_enabled():
            try:
                raw = pv.seal_bytes(raw, item='nodes')
            except os_vault.VaultKeyLostError:
                raise UnblockError('vault_key_lost') from None
            except os_vault.VaultError:
                raise UnblockError('vault_locked') from None
            if len(raw) > MAX_FILE:
                raise UnblockError('too_many_nodes')
        # One name under the lock: a copy with keys left by a killed process is replaced, not kept.
        os_vault.ensure_private_dir(self.folder, 0o700)
        temporary = self.folder / '.nodes-new.tmp'
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
        try:
            _patiently(lambda: temporary.unlink(missing_ok=True))
            with os.fdopen(os.open(temporary, flags, 0o600), 'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            _patiently(lambda: os.replace(temporary, self.path))
        except OSError:
            with suppress(OSError):
                _patiently(lambda: temporary.unlink(missing_ok=True))
            raise UnblockError('store_unwritable') from None
        self._cache = self._stamp(), state

    @contextmanager
    def _locked(self):
        try:
            from proxy_workbench.base import vault as os_vault
            os_vault.ensure_private_dir(self.folder, 0o700)
        except OSError:
            raise UnblockError('store_unwritable') from None
        deadline = time.monotonic() + LOCK_WAIT
        while True:
            lock = exclusive_lock(self.folder / 'nodes.lock')
            try:
                lock.__enter__()
                break
            except RuntimeError:            # another process is writing
                if time.monotonic() > deadline:
                    raise UnblockError('store_busy') from None
                time.sleep(0.02)
            except OSError:
                raise UnblockError('store_unwritable') from None
        try:
            yield
        finally:
            lock.__exit__(None, None, None)

    @contextmanager
    def _edit(self):
        """Load under the lock, let the caller change the state, save it if nothing was raised."""
        with self._mutex, self._locked():
            state = self._load()
            # A failed edit leaves this object half changed, so it must not be reused.
            self._cache = None
            yield state
            self._save(state)

    # Lookup

    @staticmethod
    def _finder(state):
        """A lookup of the record key by a Node, a full key or the 16-character public id."""
        short = {key[:16]: key for key in state.nodes}

        def find(reference):
            reference = reference.key if isinstance(reference, Node) else reference
            if type(reference) is not str or len(reference) not in (16, 64):
                return None
            key = short.get(reference[:16])
            return key if key and key.startswith(reference) else None
        return find

    def _targets(self, state, references):
        nodes, subscriptions, find = {}, {}, self._finder(state)
        for reference in references:
            if type(reference) is str and reference in state.subscriptions:
                subscriptions[reference] = state.subscriptions[reference]
                continue
            key = find(reference)
            if key is None:
                raise UnblockError('unknown_id')
            nodes[key] = None
        return list(nodes), list(subscriptions.values())

    @staticmethod
    def _network(state, network):
        if network is None:
            return None
        return hmac.new(state.salt.encode(), str(network).encode(), hashlib.sha256).hexdigest()[:16]

    def entries(self, *, enabled=None, source=None, subscription=None, network=None, order='added'):
        """Saved nodes as `Entry` objects. `network` is any private name of the current network.

        `order='best'` puts nodes that work on this network first, then untested ones.
        """
        with self._mutex:
            state = self._load()
            network = self._network(state, network)
            result = []
            # Labels are made distinct over all nodes, so a filter never renames one.
            labels = unique(record.node for record in state.nodes.values())
            for label, record in zip(labels, state.nodes.values()):
                owners = record.owners
                active = record.enabled and any(
                    o in GROUPS or o in state.subscriptions and state.subscriptions[o].enabled
                    for o in owners)
                node = Node(label.name, label.options, PUBLIC if STRANGERS.issuperset(owners) else 'personal')
                if (enabled not in (None, active) or source not in (None, node.source)
                        or subscription is not None and subscription not in owners):
                    continue
                result.append(Entry(node, active, MANUAL in owners,
                                    tuple(o for o in owners if o not in GROUPS), record.added,
                                    _view(record.checks, network), tuple(o for o in owners if o in GROUPS - {MANUAL})))
        return tuple(sorted(result, key=_rank) if order == 'best' else result)

    def nodes(self, *, enabled=True, source=None, subscription=None, network=None, order='added'):
        """Nodes ready for `profile.build`. Only the enabled ones unless `enabled=None`."""
        return tuple(entry.node for entry in self.entries(
            enabled=enabled, source=source, subscription=subscription, network=network, order=order))

    def subscriptions(self):
        """Safe rows for the interface. The address is a password, so only its host is shown."""
        with self._mutex:
            state = self._load()
            return tuple(item.public(_owned(state, item.id)) for item in state.subscriptions.values())

    def secret_url(self, reference):
        """The full subscription address, for an explicit copy by its owner."""
        with self._mutex:
            item = self._load().subscriptions.get(reference)
        if item is None:
            raise UnblockError('unknown_id')
        return item.url

    def public(self, *, network=None):
        """Everything the interface needs, without keys and addresses of subscriptions."""
        with self._mutex:
            return dict(nodes=[entry.public() for entry in self.entries(network=network)],
                        subscriptions=list(self.subscriptions()), unreadable=len(self._load().unreadable))

    # Changes

    def _own(self, state, nodes, owner):
        """Give `owner` these nodes. Returns how many were not saved before."""
        added, given = 0, set()
        for node in nodes:
            key = node.key
            record = state.nodes.get(key)
            given.add(key)
            if record is None:
                added += 1
                # Proxy lists, including subscriptions, keep their existing opt-in and refresh behaviour.
                explicit_proxy = node.kind in ('http', 'socks5')
                enabled = explicit_proxy or not modern.warning(node)
                state.nodes[key] = _Record(node, [owner], enabled=enabled, added=int(self._clock()))
                continue
            if owner not in record.owners:
                record.owners.append(owner)
            if record.owners[0] == owner and MANUAL not in record.owners:
                record.node = node          # Providers write the location or the load into the label.
        extra = len(state.nodes) - MAX_NODES
        if extra > 0:
            # The public list can be downloaded again, so it gives way: old entries first, then the last ones.
            spare = [key for key, record in state.nodes.items() if STRANGERS.issuperset(record.owners)]
            spare = sorted(reversed(spare), key=given.__contains__)[:extra]
            if len(spare) < extra:
                raise UnblockError('too_many_nodes')
            for key in spare:
                del state.nodes[key]
        return added

    @staticmethod
    def _disown(state, owner, keep=()):
        """Take nodes outside `keep` from `owner`. Returns how many had no other owner left."""
        removed = 0
        for key, record in list(state.nodes.items()):
            if owner in record.owners and key not in keep:
                record.owners.remove(owner)
                if not record.owners:
                    del state.nodes[key]
                    removed += 1
        return removed

    def add_text(self, text):
        """Save everything recognized in pasted text or a file. Returns `Added`.

        A line with a subscription address, or a client's import link with one, becomes
        a subscription. Its nodes appear after `refresh`.
        """
        if isinstance(text, (bytes, bytearray)):
            raw = bytes(text)
            try:
                text = raw.decode('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig')
            except UnicodeDecodeError:
                pass        # the parser knows other encodings
        addresses, rest = [], text
        if isinstance(text, str):
            lines = text.splitlines()
            # Emptied, not deleted: the parser reports the numbers of the lines it skipped.
            urls = [subscription_url(line) for line in lines]
            addresses = [url for url in urls if url]
            rest = '\n'.join('' if url else line for url, line in zip(urls, lines)) if addresses else text
        nodes, skipped, kind = (), (), 'subscription'
        if not addresses or rest.strip():
            try:
                parsed = public_nodes.parse(rest, 'personal')
                nodes, skipped, kind = unique(parsed.nodes), tuple(parsed.skipped), parsed.kind
            except UnblockError as exc:
                if not addresses:
                    raise UnblockError(exc.code, exc.detail) from None
                skipped = (Skipped(None, exc.detail or exc.code),)
        if not addresses and not nodes:
            raise UnblockError('nothing_recognized')
        with self._edit() as state:         # Everything or nothing, so a repeated paste is safe.
            added = self._own(state, nodes, MANUAL)
            subscriptions = tuple(self._subscribe(state, url) for url in dict.fromkeys(addresses))
        return Added(added, len(nodes) - added, skipped, kind, subscriptions)

    def add_subscription(self, url, *, name='', interval=None):
        """Save an https address and return its id. The same address is saved once."""
        url, interval = public_nodes.clean_url(url), _interval(interval)
        with self._edit() as state:
            return self._subscribe(state, url, _label(name), interval)

    def _subscribe(self, state, url, name='', interval=None):
        for item in state.subscriptions.values():
            if item.url == url:
                return item.id
        if len(state.subscriptions) >= MAX_SUBSCRIPTIONS:
            raise UnblockError('too_many_subscriptions')
        item = _Subscription('s-' + secrets.token_hex(6), url, name, interval, added=int(self._clock()))
        state.subscriptions[item.id] = item
        return item.id

    def edit_subscription(self, reference, *, name=None, interval=None):
        """Rename a subscription or set its interval in seconds."""
        interval = _interval(interval)
        with self._edit() as state:
            item = state.subscriptions.get(reference)
            if item is None:
                raise UnblockError('unknown_id')
            item.name = item.name if name is None else _label(name)
            item.interval = interval or item.interval

    def remove(self, *references):
        """Delete nodes and subscriptions by id. Returns the number of deleted nodes.

        A subscription takes along the nodes nobody else owns. A single node deleted
        from a subscription does not come back with the next refresh, and a public one
        does not come back with the next collection. Emptying the whole public list says
        nothing about its servers, so the next collection fills it again.
        """
        with self._edit() as state:
            keys, items = self._targets(state, references)
            before, emptied = len(state.nodes), _emptied(state, keys)
            for key in keys:
                for owner in state.nodes.pop(key).owners:
                    if owner in state.subscriptions:
                        state.subscriptions[owner].ignored.append(key)
                    elif owner in STRANGERS and not emptied:
                        state.removed.pop(key, None)        # Last in the order again.
                        state.removed[key] = None
            for item in items:
                del state.subscriptions[item.id]
                self._disown(state, item.id)
            return before - len(state.nodes)

    def give_way(self, nodes, worked):
        """Delete own proxies that never worked where `nodes` bring a new line for the same address. Returns `{old id: new id}`.

        The delay of a check stays when later ones fail, so it tells of every success in that network. A node that
        nobody has checked may be good, and of a node with as many networks as are remembered an older success may be
        forgotten: both stay. So does what `worked(node)` knows better, and what a subscription brings again.
        """
        fresh, places = {node.key for node in nodes}, {}
        for node in nodes:
            places.setdefault((node.server.casefold(), node.port), node.key[:16])

        def replaced(state):
            return {key: new for key, record in state.nodes.items()
                    if key not in fresh and record.owners == [MANUAL] and record.node.kind in ('http', 'socks5')
                    and (new := places.get((record.node.server.casefold(), record.node.port)))
                    and 0 < len(record.checks) < NETWORKS and not worked(record.node)
                    and not any('1' in check['history'] or check['delay'] is not None for check in record.checks.values())}
        with self._mutex:
            if not replaced(self._load()):
                return {}
        with self._edit() as state:
            old = replaced(state)
            for key in old:
                del state.nodes[key]
        return {key[:16]: new for key, new in old.items()}

    def enable(self, *references, enabled=True):
        """Switch nodes and subscriptions on or off by id."""
        with self._edit() as state:
            keys, items = self._targets(state, references)
            for key in keys:
                state.nodes[key].enabled = bool(enabled)
            for item in items:
                item.enabled = bool(enabled)

    def removed(self, nodes):
        """How many of these servers the person removed from the public list."""
        with self._mutex:
            return len(self._load().removed.keys() & {node.key for node in nodes})

    def unwanted(self):
        """Keys of the public servers the person removed, for `public_nodes.collect(exclude=...)`."""
        with self._mutex:
            return frozenset(self._load().removed)

    def save_public(self, nodes, *, replace=True, restore=False):
        """Replace the public list. Own nodes always fit first. Returns the number saved.

        `replace=False` keeps the older entries: use it when some lists did not answer,
        because their nodes are still good. Servers the person removed stay away until
        `restore=True`.
        """
        nodes = [node for node in unique(nodes) if node.source == PUBLIC]
        with self._edit() as state:
            if restore:
                state.removed.clear()
            nodes = [node for node in nodes if node.key not in state.removed]
            if replace:
                self._disown(state, PUBLIC, {node.key for node in nodes})
            self._own(state, nodes, PUBLIC)
            return _owned(state, PUBLIC)

    def save_group(self, group, nodes):
        """Replace FOUND or OWN with these nodes, in this order. Returns the number saved."""
        source = PUBLIC if group == FOUND else 'personal'
        nodes = [node for node in unique(nodes) if node.source == source]
        with self._edit() as state:
            if group == FOUND:
                nodes = [node for node in nodes if node.key not in state.removed]
            self._disown(state, group, {node.key for node in nodes})
            for node in nodes:                  # The order says which to try first.
                record = state.nodes.get(node.key)
                if record is not None and record.owners == [group]:
                    state.nodes[node.key] = state.nodes.pop(node.key)
            self._own(state, nodes, group)
            return _owned(state, group)

    def move(self, pairs):
        """Put servers with a new address in the place of the old ones. `pairs` is `(old, new)`; all of them or none.

        The place in the list, the name and the switch stay. Checks belong to the old address.
        """
        moved = {old.key: new for old, new in pairs}
        with self._edit() as state:
            if (moved.keys() - state.nodes.keys() or len({new.key for new in moved.values()}) != len(moved)
                    or any(new.key in state.nodes for new in moved.values())):
                raise UnblockError('review_changed')
            state.nodes = {moved[key].key if key in moved else key:
                           _Record(moved[key].replace(name=record.node.name), record.owners, record.enabled, record.added)
                           if key in moved else record for key, record in state.nodes.items()}

    def record(self, results, *, network=None):
        """Save check results: items with `key` (or `node`, `id`), `delay` in ms and `code` on failure.

        `network` is any private name of the network. Only its salted hash is stored,
        because the same node can work at home and be blocked on a mobile network.
        Results with the code 'not_checked' say nothing about the node and are ignored.
        Returns how many results matched a saved node.
        """
        rows, now, matched = [_check(item) for item in results], int(self._clock()), 0
        rows = [row for row in rows if row[2] != 'not_checked']
        if not rows:
            return 0
        with self._edit() as state:
            network = self._network(state, network or '')
            find = self._finder(state)
            for reference, delay, code in rows:
                key = find(reference)
                if key is None:
                    continue
                checks = state.nodes[key].checks
                old = checks.get(network, {})
                code = exact(code, old.get('code'))
                checks[network] = dict(history=(old.get('history', '') + ('0' if code else '1'))[-HISTORY:],
                                       delay=old.get('delay') if code else delay, code=code, at=now)
                while len(checks) > NETWORKS:
                    del checks[min(checks, key=lambda name: checks[name]['at'])]
                matched += 1
        return matched

    # Refresh

    async def refresh(self, fetch=None, *, only=None, due=False):
        """Download subscriptions with `fetch(url) -> bytes` and return `Refreshed` for each.

        `due=True` takes only those whose time has come. A failed download, an empty
        answer or a notice instead of servers keeps the previous nodes.
        """
        fetch, gate = fetch or public_nodes.fetcher(), asyncio.Semaphore(PARALLEL)

        async def one(reference, url):
            async with gate:
                code, nodes, raw = await self._download(fetch, url)
            return await asyncio.to_thread(self._apply, reference, url, code, nodes, raw)

        # Nothing is locked during a download, so only plain values are taken from the store here.
        work = await asyncio.to_thread(self._work, only, due)
        tasks = [asyncio.create_task(one(*item)) for item in work]
        try:
            return tuple(await asyncio.gather(*tasks))
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    def _work(self, only, due):
        now = self._clock()
        with self._mutex:
            saved = self._load().subscriptions
            if only is None:
                chosen = [item for item in saved.values() if item.enabled]
            else:
                only = dict.fromkeys([only] if isinstance(only, str) else only)
                if any(reference not in saved for reference in only):
                    raise UnblockError('unknown_id')
                chosen = [saved[reference] for reference in only]
            # A time ahead of the clock means the clock was wrong then.
            return [(item.id, item.url) for item in chosen
                    if not due or item.next <= now or item.attempted > now]

    @staticmethod
    async def _download(fetch, url):
        raw = None
        try:
            async with asyncio.timeout(public_nodes.FETCH_TIMEOUT + 5):
                raw = await public_nodes.download(fetch, url)
            parsed = await asyncio.to_thread(public_nodes.parse, raw, 'personal')
            # Providers answer an expired account with fake entries that lead nowhere.
            nodes = [node for node in unique(parsed.nodes) if not _nowhere(node.server)]
            code = None if nodes else 'subscription_inactive' if parsed.nodes else 'subscription_empty'
            return code, nodes, raw
        except UnblockError as exc:
            code = exc.code
        except TimeoutError:
            code = 'source_timeout'
        except Exception:
            code = 'source_failed'
        return code, [], raw

    def _apply(self, reference, url, code, nodes, raw):
        """One transaction: either the whole new list with its headers, or only the failure."""
        if code is None:
            try:
                return self._accept(reference, url, nodes, raw)
            except UnblockError as exc:
                if exc.code != 'too_many_nodes':
                    raise
                code = exc.code
        with self._edit() as state:
            item = state.subscriptions.get(reference)
            if item is None or item.url != url:
                return Refreshed(reference, 'failed', 'unknown_id')
            self._describe(item, raw)
            item.failures, item.error = item.failures + 1, code
            return Refreshed(reference, 'failed', code, total=_owned(state, reference))

    def _accept(self, reference, url, nodes, raw):
        with self._edit() as state:
            item = state.subscriptions.get(reference)
            if item is None or item.url != url:         # deleted during the download
                return Refreshed(reference, 'failed', 'unknown_id')
            self._describe(item, raw)
            item.updated, item.failures, item.error = item.attempted, 0, None
            before = _listed(state, reference)
            keys = {node.key for node in nodes}
            item.ignored = [key for key in item.ignored if key in keys]
            wanted = [node for node in nodes if node.key not in item.ignored]
            removed = self._disown(state, reference, keys)
            added = self._own(state, wanted, reference)
            after = _listed(state, reference)
            return Refreshed(reference, 'unchanged' if after == before else 'updated', None,
                             added, removed, len(after))

    def _describe(self, item, raw):
        item.attempted = int(self._clock())
        if raw is not None:
            title, hint, info = _notes(raw)
            item.name, item.hint = item.name or title, hint or item.hint
            item.userinfo = info or item.userinfo

    def export(self, kind, **filters):
        """Enabled nodes for another client: 'links', 'base64' or 'mihomo'. Contains the keys."""
        if kind not in EXPORTS:
            raise UnblockError('unknown_export')
        nodes, skipped = self.nodes(**filters), []
        if kind == 'mihomo':
            document = dict(proxies=[node.outbound(f'{node.name} {node.key[:6]}' if node.name in BUILT_IN else None)
                                     for node in nodes])
            return Exported(json.dumps(document, ensure_ascii=False, indent=2).encode(), len(nodes), ())
        from .links import to_link
        lines = []
        for node in nodes:
            try:
                lines.append(to_link(node))
            except UnblockError as exc:
                skipped.append((node.key[:16], exc.code))
        data = ''.join(line + '\n' for line in lines).encode()
        return Exported(base64.b64encode(data) if kind == 'base64' else data, len(lines), tuple(skipped))


def _salvage(raw):
    """The complete rows of a cut or changed file."""
    text, state, decoder, end = raw.decode('utf-8', 'replace'), _State(secrets.token_hex(16)), json.JSONDecoder(), 0
    for found in _ROW.finditer(text):
        if found.start() < end:
            continue                        # A part of the row before.
        with suppress(UnblockError, KeyError, TypeError, ValueError, AttributeError, OverflowError, RecursionError):
            row, end = decoder.raw_decode(text, found.start())
            if 'url' in row:
                item = _Subscription(**row)
                state.subscriptions[item.id] = item
                continue
            node, owners = Node.build(row['options'], row['name']), row['owners']
            owners = [item for item in owners if item in GROUPS or item in state.subscriptions]
            state.nodes[node.key] = _Record(node, owners or [MANUAL], row.get('enabled') is not False)
    return state


def _listed(state, owner):
    return {key: record.node.name for key, record in state.nodes.items() if owner in record.owners}


def _owned(state, owner):
    return len(_listed(state, owner))


def _emptied(state, keys):
    """Whether these nodes are the whole public list and not all of them were found dead. Nobody has judged
    each server then: the person wants no public list now, not other servers in it."""
    public = {key for key, record in state.nodes.items() if STRANGERS.issuperset(record.owners)}
    return len(public) > 1 and public <= set(keys) and not all(
        (check := _view(state.nodes[key].checks, None)) and not check['ok'] for key in public)


def _interval(value):
    if value is None:
        return None
    if type(value) is not int or not MIN_INTERVAL <= value <= MAX_INTERVAL:
        raise UnblockError('invalid_interval')
    return value


def _nowhere(server):
    address = public_nodes._address(server)
    if address is None:
        return server.rstrip('.') == 'localhost'
    return address.is_unspecified or address.is_loopback or address.is_link_local
