"""Step by step to an entry inside a country whose network opens only approved addresses.

    wizard = Wizard(data)
    wizard.step()                                   # the screen to show now
    await wizard.act('check_network')               # what its button does; returns the next screen

The person needs a server abroad (the exit) and rents a server inside the country whose address the
network lets through (the entry). `whitelist_relay` joins them. Only facts are saved and the state is
derived from them, so closing the application loses nothing.

* An address passes only after it answered here and now, on a network that at the same moment opened
  approved sites and nothing else. A published list is only a hint.
* Nothing is installed until the person confirmed that the provider knows who rents.
* The state file holds the keys of both servers: mode 0600, replaced atomically. `step()`, `public()`
  and errors carry none. `connection()` returns them for the button `connect`.

A phone or a friend in the limited network can measure instead. The task and the answer are JSON, plain
or as a link for a QR code: `pwb-entry://task/<base64url>`, `pwb-entry://result/...`

    {"pwb": "entry-task", "v": 1, "id": "...", "until": unix, "timeout": 6, "sites": ["ya.ru"],
     "control": [["1.1.1.1", "one.one.one.one"]],       closed under the limits: [address or name, TLS name]
     "target": {"address": "...", "port": 443, "names": ["max.ru"]}}         absent for a network check
    {"pwb": "entry-result", "v": 1, "id": "...", "vpn": false, "link": "mobile",
     "sites": ["passed"], "control": ["no_tcp"], "target": ["refused"]}

The answer lists `whitelist.OUTCOMES` in the order of the task, at least one in every list, null
when not tried, and no verdict. A task shows the entry, but not the exit or a key. A stranger may
have written it, so besides the target a device contacts only `SITES` and `CONTROL`: others need a new `v`.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import ExitStack, suppress
from dataclasses import dataclass, replace
from decimal import Decimal
from functools import lru_cache
import hashlib
import importlib
import inspect
import ipaddress
import json
import os
from pathlib import Path
import random
import re
import secrets
import sys
import threading
import time
from types import SimpleNamespace
from typing import TYPE_CHECKING

from proxy_workbench.base.held import patiently
from proxy_workbench.base.maintenance import exclusive_lock
from ..nodes.model import Node, UnblockError, host as _host, port as _port

if TYPE_CHECKING:               # the packagers read here what `_use` loads
    from ..connection import controller
    from ..diagnosis import diagnose
    from ..nodes import links, profile
    from . import portmap, server, install as server_install
    from ..sharing import share
    from ..ways import whitelist, whitelist_relay


STATES = ('check_network', 'need_exit', 'owner_identified', 'choose_hosting', 'address_check', 'address_rejected',
          'address_passed', 'install_entry', 'verify_chain', 'ready', 'degraded')
VANTAGES = ('computer', 'phone', 'friend')
#: Found by `watch` and `verify_chain`. These need a change, `UNCLEAR` only another look.
FAILURES = ('entry_blocked', 'entry_down', 'exit_down', 'name_rejected')
UNCLEAR = ('offline', 'network_unclear', 'check_failed')
PORT = 443
NAMES = 6                       # approved names tried at one address
COVERS = 24                     # approved names looked at as a cover for Reality
TRIES_PER_HOSTING = 3           # rejected addresses before another provider is the first suggestion
TASK_SECONDS, MAX_MESSAGE = 1800, 8192
FRESH = 86400                   # the lists change: after a day an old success is not called working
SITES = ('ya.ru', 'vk.com', 'max.ru', 'ozon.ru')
#: Independent foreign services of different kinds. One closed item proves nothing: some are blocked anyway.
CONTROL = (('github.com', 'github.com'), ('www.wikipedia.org', 'www.wikipedia.org'), ('1.1.1.1', 'one.one.one.one'),
           ('8.8.8.8', 'dns.google'), ('9.9.9.9', 'dns.quad9.net'))
#: The kind of task that fits each step.
_TASKS = {STATES[0]: 'network', **dict.fromkeys(STATES[4:7], 'address'), **dict.fromkeys(STATES[8:], 'entry')}
_HOTSPOT = ['connect_hotspot', 'turn_off_vpn']
#: Borrowing the name of a bank or an authority may look like phishing to the provider.
_AVOID = re.compile(r'bank|gos|gov|nalog|mos\.ru|sber|tinkoff|vtb|mvd|fsb|kremlin')

#: The saved facts: a type, or the keys a dictionary needs. `exit` and `relay` hold secrets.
_SHAPE = dict(
    schema=int, revision=int, skipped=bool, rejected=list, price=str, provider=str, address=str, identified=int,
    network={'limited', 'code'}, exit={'options', 'name', 'source'}, identity={'path', 'public'}, relay={'entry'},
    alive=bool, verdict={'passed', 'code', 'at', 'vantage', 'names'}, login={'access', 'fingerprint', 'accepted'},
    review={'changes', 'warnings', 'confirm'}, installed={'at', 'outside', 'warnings'}, seen={'at', 'vantage'},
    chain={'delay', 'at', 'limited_at'}, trouble={'code', 'at', 'vantage'}, ready=int, notice=str,
    task={'id', 'until', 'kind', 'names', 'address', 'vantage'})
_START = dict(dict.fromkeys(_SHAPE), schema=1, revision=0, skipped=False, rejected=[])
_NOT_INSTALLED = dict.fromkeys(('review', 'installed', 'seen', 'chain', 'trouble', 'ready', 'notice', 'task'))
_NEW_ADDRESS = dict(_NOT_INSTALLED, address=None, alive=None, verdict=None, login=None, relay=None)


def _use(name):         # a sibling module, loaded when a step first needs it
    return importlib.import_module(f'.{name}', __package__)


@dataclass(frozen=True)
class Look:
    """Greetings sent at one moment from one network. `limited` is None when they prove neither state."""

    vantage: str
    limited: bool | None
    online: bool
    at: int
    address: str | None = None
    reading: str | None = None          # 'greeted', 'closed' (refused by the machine itself), 'lost' or 'silent'
    passed: tuple = ()                  # names that were answered at the address
    name_passes: bool | None = None     # an approved name also opens a foreign address


def limits(sites, control):
    """True when at least two approved sites opened and every other one kept silent, None when unclear."""
    if 'passed' in control:
        return False
    # An answer without TLS is a login page or a filter, a part of a greeting came from abroad: no silence.
    silent = len(control) - control.count(None) >= 3 and not {'not_tls', 'tls_partial'} & {*control}
    return True if silent and sites.count('passed') >= 2 else None


def read(outcomes, forged=False):
    """`Look.reading` for all names at one address. `forged`: this network also refuses closed addresses."""
    if 'passed' in outcomes:
        return 'greeted'
    if {'tls_silent', 'tls_reset', 'tls_partial', 'not_tls'} & {*outcomes}:
        return 'lost'
    return 'closed' if 'refused' in outcomes and not forged else 'silent'


# --- phone tasks --------------------------------------------------------------------------------

def _pack(kind, body):
    raw = json.dumps(dict(pwb=f'entry-{kind}', v=1, **body), separators=(',', ':')).encode('ascii')
    return f'pwb-entry://{kind}/' + base64.urlsafe_b64encode(raw).decode('ascii').rstrip('=')


def _unpack(kind, text):
    try:
        text = text.strip()[:MAX_MESSAGE]               # the rest of a longer one does not parse
        if text.startswith(f'pwb-entry://{kind}/'):
            data = text.rpartition('/')[2]
            text = base64.b64decode(data + '=' * (-len(data) % 4), altchars=b'-_', validate=True).decode()
        body = json.loads(text)
        if (body['pwb'], type(body['v'])) != (f'entry-{kind}', int) or not re.fullmatch(r'[\w-]{8,64}', body['id']):
            raise ValueError
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        raise UnblockError(f'invalid_{kind}') from None
    if body['v'] != 1:
        raise UnblockError(f'newer_{kind}')
    return body


@lru_cache(maxsize=4)
def _qr(link):
    return _use('.sharing.share').qr_svg(link) if _use('.sharing.share').qr_fits(link) else None


def read_task(text):
    """A task from somebody else, checked. Show its `target` to the person before `run_task`."""
    body = _unpack('task', text)
    try:
        target, names, wait = body.get('target'), (), body['timeout']
        if target is not None:
            names = [_host(name) for name in target['names']]
            target = dict(address=_address(target['address']), port=_port(target['port']), names=names)
        sites, control = [_host(item) for item in body['sites']], [(_host(a), _host(b)) for a, b in body['control']]
        # Anything else could be a device at home, or a page of the author that writes down who came.
        known = {*sites} <= {*SITES} and {*control} <= {*CONTROL} and 1 <= len(sites) <= 8 and 1 <= len(control) <= 8
        if not known or bool(target) != (1 <= len(names) <= 12) or type(wait) not in (int, float) or not 0 < wait <= 15:
            raise ValueError
    except (KeyError, TypeError, ValueError, UnblockError):
        raise UnblockError('invalid_task') from None
    return dict(id=body['id'], timeout=wait, sites=sites, control=control, target=target)


async def run_task(text, *, connect=None, vpn=None, link='unknown'):
    """Do a task on this device and return the answer as a link. Only TLS greetings are sent."""
    task, connect, slots = read_task(text), connect or _use('.ways.whitelist').handshake, asyncio.Semaphore(4)

    async def greet(address, port, name, patient=True):
        async with slots:
            outcome = await connect(address, port, name, task['timeout'])
            if patient and outcome != 'passed':     # phones lose first packets, a false silence looks like the limits
                outcome = await connect(address, port, name, task['timeout'] * 2)
            return outcome

    async def own(address, port, names):
        found = [None] * len(names)
        for index, name in enumerate(names):
            found[index] = await greet(address, port, name, patient=index == 0)
            # Without a connection no other name can help.
            if found[index] == 'passed' or index == 2 and read(found[:3]) in ('closed', 'silent'):
                break
        return found

    async with asyncio.TaskGroup() as group:
        sites = [group.create_task(greet(name, PORT, name)) for name in task['sites']]
        control = [group.create_task(greet(address, PORT, name)) for address, name in task['control']]
        target = group.create_task(own(**task['target'])) if task['target'] else None
    return _pack('result', dict(id=task['id'], vpn=vpn, link=link, sites=[item.result() for item in sites],
                                control=[item.result() for item in control], target=target.result() if target else []))


def add_key(line):
    """The command for the console of a server that already exists. A public key is no secret.

    The line before may have no end, and a key glued to it would break both.
    """
    return f"umask 077; mkdir -p ~/.ssh; printf '\\n%s\\n' '{line}' >> ~/.ssh/authorized_keys"


def new_identity(folder, name='entry-ssh'):
    """A separate SSH key for one server, made once: its path and the public line for the provider."""
    from cryptography.hazmat.primitives import serialization as form
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from proxy_workbench.vpn.exits import VpnError

    path, flags = Path(folder).resolve() / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL
    temporary = path.with_name(f'.{name}-{secrets.token_hex(6)}')
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if path.exists():
            key = form.load_ssh_private_key(patiently(path.read_bytes), None)
        else:
            key = Ed25519PrivateKey.generate()
            if sys.platform == 'win32':     # OpenSSH accepts a key only with an access list for this user alone
                from proxy_workbench.base.storage import private_windows as storage
                with ExitStack() as stack:
                    storage._Windows(temporary).file(stack, temporary, create=True)
                flags = os.O_WRONLY | os.O_BINARY
            with os.fdopen(os.open(temporary, flags, 0o600), 'wb') as stream:
                stream.write(key.private_bytes(form.Encoding.PEM, form.PrivateFormat.OpenSSH, form.NoEncryption()))
            patiently(lambda: os.replace(temporary, path))
        line = key.public_key().public_bytes(form.Encoding.OpenSSH, form.PublicFormat.OpenSSH).decode('ascii')
    except (OSError, TypeError, ValueError, VpnError):      # TypeError: a key with a password
        raise UnblockError('identity_unavailable') from None
    finally:
        with suppress(OSError):
            patiently(lambda: temporary.unlink(missing_ok=True))
    return dict(path=str(path), public=line + ' proxy-workbench')


async def install_entry(access, relay, *, confirm=None, archive=None, on_progress=None, timeout=600):
    """Without `confirm` list the changes. With the value from that list make them and look from outside.

    The files are those of `server_install` with the rules of the relay: this entry may dial only the
    exit. Otherwise everybody with the link could browse from an address registered to the person.
    The core judges the first packet of a UDP session, so an exit over UDP is held less strictly.
    """
    server, remote, relays, plan = _use('server'), _use('install'), _use('.ways.whitelist_relay'), relay.entry
    own = next(item.data for item in relays.render(relay) if item.path == relays.CONFIG)
    files = [(path, own if path == server.CONFIG else raw, mode, private)
             for path, raw, mode, private in remote._files(plan)]
    common = dict(ports=server.ports(plan), firewall=json.loads(server.render_server(plan)['firewall.json']))
    facts = await remote._remote(access, dict(common, action='inspect', paths=[row[0] for row in files]))
    try:
        if facts['busy']:
            raise UnblockError('port_busy')
        changes, before = remote._changes(plan, facts, files), facts['files']
        # Reality refuses a client whose clock is more than two minutes away.
        warnings = ['clock_skew'] if abs(facts['time'] - time.time()) > 60 else []
        if not facts['limited'] and 'udp' in relay.networks:
            warnings.append('private_networks_open')     # nothing here can hold later packets of a UDP session
        send = archive is not None and not facts['core']
        bound = [access.server, access.port, access.user, access.fingerprint, changes, before,
                 [hashlib.sha256(raw).hexdigest() for _, raw, _, _ in files]]
        token = hashlib.sha256(json.dumps(bound, sort_keys=True).encode()).hexdigest()
        result = dict(changes=changes, warnings=warnings, confirm=token)
        if confirm is None:
            return result
        if confirm != token:
            raise UnblockError('review_changed')
        blob = await asyncio.to_thread(remote._archive, archive, facts['system']['target']) if send else b''
    except (KeyError, TypeError, IndexError):
        raise UnblockError('invalid_answer') from None
    if changes:
        rows = [dict(path=path, data=base64.b64encode(raw).decode('ascii'), mode=mode, private=private)
                for path, raw, mode, private in files]
        done = await remote._remote(access, dict(common, action='apply', files=rows, before=before),
                                    blob=blob, on_progress=on_progress, timeout=timeout)
        if done.get('firewall') is not True:
            warnings.append('firewall_failed')
    return dict(result, outside=await server.verify_outside(plan))


def chain_delay(data, relay, *, url=None, timeout=10.0, tries=2):
    """Milliseconds to a foreign site through both servers in the pinned core, None without an answer. Blocks."""
    controller, (first, *_, last) = _use('.connection.controller'), _use('.ways.whitelist_relay').client_nodes(relay)
    url = url or controller.TEST_URL
    # The core gives the name of the exit to the entry, so nothing is resolved in this network.
    config = {'mixed-port': 0, 'allow-lan': False, 'mode': 'rule', 'rules': ['MATCH,REJECT'], 'log-level': 'silent',
              'ipv6': True, 'find-process-mode': 'off', 'geo-auto-update': False, 'tun': {'enable': False},
              'dns': {'enable': False}, 'profile': {'store-selected': False},
              'proxies': [first.outbound('entry'), last.outbound('exit', via='entry')]}
    with controller.Cores(data) as cores:
        core = controller.Core(cores)
        try:
            core.controller.load(controller.vpn_core._encode(config).to_bytes())
            for _ in range(tries):
                try:
                    return core.controller.delay('exit', url, timeout, controller.expected_status(url))
                except UnblockError as exc:
                    if exc.code not in ('timeout', 'unknown'):
                        raise                           # the test itself did not work
        finally:
            core.close()


# --- the wizard ---------------------------------------------------------------------------------

def _address(value):
    with suppress(ValueError):
        address = ipaddress.ip_address(str(value).strip())
        if _use('portmap').allowed(address):
            return str(address)
        raise UnblockError('public_address_required')
    raise UnblockError('address_required')


def _money(value):
    text = str(value).strip().replace(',', '.')
    if not re.fullmatch(r'[0-9]{1,7}(\.[0-9]{1,2})?', text):
        raise UnblockError('invalid_price')
    return text


def _button(label, action, *needs, **values):
    """`needs` names what the person types in, `values` go along unchanged."""
    return dict(label=label, action=action, needs=list(needs), values=values)


def _checks(action):
    return [_button(f'check_by_{vantage}', action, vantage=vantage) for vantage in VANTAGES]


_LOOK = _button('look_at_server', 'look_at_server', 'user', 'port', user='root', port=22)


class _Facts(SimpleNamespace):
    def __repr__(self):
        return '_Facts()'               # they hold keys


class Wizard:
    """One entry of one profile, for any thread or event loop. `connect` replaces `whitelist.handshake`."""

    ACTIONS = frozenset((
        'check_network', 'prepare_anyway', 'set_exit', 'confirm_owner_identified', 'set_address', 'another_hosting',
        'check_address', 'phone_task', 'accept_phone_result', 'cancel_phone_task', 'look_at_server', 'review',
        'install', 'change_name', 'verify_chain', 'restart'))

    def __init__(self, data, *, lists=None, connect=None, clock=time.time):
        self.data, self.folder = Path(data), Path(data) / 'unblock'
        self.path, self.lists = self.folder / 'entry.json', lists or _use('.ways.whitelist').Lists()
        self._connect, self._clock, self._lock = connect, clock, threading.RLock()
        self._load()

    def _load(self):
        try:
            saved = _use('portmap').load_private(self.path, _START)
            if saved['schema'] > _START['schema']:
                raise UnblockError('wizard_file_newer')
            for name, shape in _SHAPE.items():
                value = saved[name]
                fits = shape <= value.keys() if type(shape) is set and type(value) is dict else type(value) is shape
                if not fits and not (value is None and _START[name] is None):
                    raise ValueError
            self._facts = f = _Facts(**saved)
            if saved.keys() != _SHAPE.keys() or bool(f.identified) != bool(f.identity):
                raise ValueError
            self.exit, self.relay, f.address and _address(f.address)        # each one checks what it reads
        except (UnblockError, KeyError, TypeError, ValueError, AttributeError) as exc:
            # The file stays: it may hold the only copy of the keys of a paid server.
            code = 'wizard_file_newer' if str(exc) == 'wizard_file_newer' else 'wizard_file_damaged'
            raise UnblockError(code) from None

    def _commit(self, *, only=None, plan=None, **changes):
        """Save new facts. `only` is the address and `plan` the saved relay they were measured for."""
        with self._lock:
            if only is not None and only != self._facts.address:
                raise UnblockError('address_changed')
            if plan is not None and plan != self._facts.relay:
                raise UnblockError('wizard_changed')
            number = self._facts.revision
            facts = {**vars(self._facts), **changes, 'revision': number + 1}
            try:
                self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
                with exclusive_lock(self.folder / 'entry.lock', blocking=True):
                    if _use('portmap').load_private(self.path, _START)['revision'] != number:
                        self._load()                        # another window was faster: show its result
                        raise UnblockError('wizard_changed')
                    _use('portmap').save_private(self.path, facts)
            except OSError:
                raise UnblockError('storage_failed') from None
            self._facts = _Facts(**facts)

    @property
    def exit(self):
        row = self._facts.exit
        return Node.build(row['options'], row['name'], row['source']) if row else None

    @property
    def relay(self):
        """The `whitelist_relay.RelayPlan` with the keys of both servers."""
        return _use('.ways.whitelist_relay').RelayPlan.from_dict(self._facts.relay) if self._facts.relay else None

    @property
    def state(self):
        f = self._facts
        if not f.skipped and not (f.network or {}).get('limited'):
            return 'check_network'
        if not (f.exit and f.identified and f.address):
            return 'need_exit' if not f.exit else 'choose_hosting' if f.identified else 'owner_identified'
        if f.installed:
            done = f.ready and f.seen and f.chain
            return 'degraded' if f.trouble and f.ready else 'ready' if done and not f.trouble else 'verify_chain'
        if not f.verdict:
            return 'address_check'
        return 'address_rejected' if not f.verdict['passed'] else 'install_entry' if f.login else 'address_passed'

    def _require(self, *states):
        if self.state not in states:
            raise UnblockError('wrong_step')

    @staticmethod
    def _elsewhere(vantage):
        if vantage not in VANTAGES:
            raise UnblockError('invalid_vantage')
        return vantage != 'computer'

    def _names(self, count, first=None):
        """Approved names in a random order: the same one everywhere would mark users of this application."""
        names = [name for name in self.lists.candidates(80) if not _AVOID.search(name) and name != first][:40]
        names = random.SystemRandom().sample(names, min(count, len(names)))
        if not names:
            raise UnblockError('no_names')
        return tuple([first, *names][:count]) if first else tuple(names)

    async def _look(self, address=None, names=(), want=1):
        """The state of the network and the address at the same moment. `want`: names that are enough, None for all."""
        diagnose, whitelist = _use('.diagnosis.diagnose'), _use('.ways.whitelist')
        work = [diagnose.whitelist()]
        if address:
            work.append(whitelist.scan_sni(self._connect or whitelist.handshake, address, names, control=(), want=want))
        report, *scans = await diagnose._together(*work)
        if any(item.stage == 'dns' and any(map(diagnose._fake, item.detail.split())) for item in report.evidence):
            raise UnblockError('vpn_is_on')
        # One approved site and a silent rest may be an ordinary bad connection.
        limited = None if report.active and report.confidence == 'low' else report.active
        online = bool(report.names or report.addresses or report.active is False)
        forged = any(item.probe == 'control' and item.outcome == 'refused' for item in report.evidence)
        reading = read([probe.outcome for probe in scans[0].probes], forged) if scans else None
        return Look('computer', limited, online, int(self._clock()), address, reading, scans[0].passed if scans else (),
                    report.name_passes)

    async def _whole(self):
        """One request through both servers, and a closer look at the entry only when that fails."""
        relay, plan = self.relay, self._facts.relay
        look, delay = await _use('.diagnosis.diagnose')._together(self._look(), asyncio.to_thread(chain_delay, self.data, relay))
        if delay is None:
            # All names: with `want` a lost packet of the cover would not be repeated once another name passed.
            look = await self._look(relay.address, self._names(NAMES, relay.entry.cover), want=None)
        else:                                               # the request went through the entry under this very name
            look = replace(look, address=relay.address, reading='greeted', passed=(relay.entry.cover,))
        return look, dict(delay=delay), plan

    async def check_network(self, vantage='computer'):
        if self._elsewhere(vantage):
            self._require('check_network')
            return self.phone_task(vantage)
        self._network(await self._look())

    def _network(self, look):
        code = 'entry_not_needed' if look.limited and look.name_passes else None if look.limited else 'whitelist_off'
        if look.limited is None:
            code = 'network_unclear' if look.online else 'offline'
        # Limits seen once are enough to go on: they come and go within a day.
        known = code is None or bool((self._facts.network or {}).get('limited'))
        self._commit(task=None, notice=code, network=dict(
            limited=known, code=code, vantage=look.vantage, at=look.at, name_passes=look.name_passes))

    def prepare_anyway(self):
        self._commit(skipped=True, notice=None)             # at home before the limits come; tests still need them

    def set_exit(self, link):
        """The link, or a Node, of a server abroad. The entry has to be installed again for another exit."""
        node = link if isinstance(link, Node) else _use('.nodes.links').parse_link(link)
        if _use('.ways.whitelist_relay')._open_text(node):
            raise UnblockError('exit_not_encrypted')        # the provider of the entry would read everything
        _use('.ways.whitelist_relay')._check('reality', self._facts.address or 'entry.invalid', node)    # before any payment
        changes, old = dict(exit=dict(name=node.name, source=node.source, options=node.options)), self.relay
        if old is not None:
            plan = replace(self._plan(node, old.entry.cover), entry=old.entry)      # phones keep their keys
            changes.update(_NOT_INSTALLED, relay=plan.to_dict())
        self._commit(**changes)

    def _exit_warnings(self):
        node, near = self.exit, ()
        with suppress(ValueError):
            near = self.lists.find_address(ipaddress.ip_address(node.server))       # on a list of this country
        unchecked = node.options.get('skip-cert-verify') and not node.options.get('fingerprint')
        found = dict(exit_is_public=node.source == 'public',        # strangers run it and may read or close it
                     exit_not_verified=unchecked and node.security != 'reality', exit_looks_local=any(near))
        return [code for code, true in found.items() if true]

    def confirm_owner_identified(self, understood=False):
        if understood is not True:
            raise UnblockError('confirmation_required')
        self._commit(identified=int(self._clock()), identity=new_identity(self.folder), notice=None)

    def hostings(self):
        """Providers by the published lists, without those that failed here. A hint with a date."""
        failed = [row['provider'] for row in self._facts.rejected]
        found = [(item, failed.count(item.id)) for item in _use('.ways.whitelist').advise_hosting(self.lists, kind='server')]
        return [dict(item.public(), rejected=times) for item, times in found if times < TRIES_PER_HOSTING]

    def set_address(self, address, provider=None, price=None):
        """The address of the server the person has just rented. `price` is what this try costs them."""
        address, f = _address(address), self._facts
        if f.exit and address == f.exit['options']['server']:
            raise UnblockError('same_server')
        provider = f.provider if provider is None else provider
        if provider is not None and not (type(provider) is str and re.fullmatch(r'[^\x00-\x1f\x7f]{0,64}', provider)):
            raise UnblockError('invalid_provider')
        terms = dict(provider=provider, price=f.price if price in (None, '') else _money(price))
        if address != f.address:
            terms = dict(_NEW_ADDRESS, address=address, rejected=self._left(), **terms)
        self._commit(**terms)

    def another_hosting(self):
        self._commit(**_NEW_ADDRESS, provider=None, price=None, rejected=self._left())

    def _left(self):
        """The rejected addresses, with the current one if it failed after the installation: it was paid for."""
        f, code = self._facts, (self._facts.trouble or {}).get('code')
        if not f.installed or code in (None, 'exit_down'):
            return f.rejected
        return self._with_rejected(code, f.installed['outside'].get('ok') is True, f.trouble['vantage'])

    def _with_rejected(self, code, certain, vantage):
        f = self._facts
        row = dict(code=code, certain=certain, vantage=vantage, at=int(self._clock()))
        row.update(address=f.address, provider=f.provider, price=f.price)
        return [*(item for item in f.rejected if item['address'] != f.address), row]

    def tries(self):
        """Addresses the person has paid for so far, and the sum of the prices they entered."""
        f = self._facts
        prices = [row['price'] for row in f.rejected if row['address'] != f.address] + [f.price] * bool(f.address)
        known = [Decimal(price) for price in prices if price is not None]
        return dict(count=len(prices), spent=str(sum(known)) if known else None, without_price=len(prices) - len(known))

    async def check_address(self, address=None, vantage='computer', provider=None, price=None):
        """Whether the limited network lets the address through. Only a fresh answer counts."""
        elsewhere = self._elsewhere(vantage)
        if address is not None:
            self.set_address(address, provider, price)
        self._require('address_check', 'address_rejected', 'address_passed')
        if elsewhere:
            return self.phone_task(vantage)
        self._judge(await self._look(self._facts.address, self._names(NAMES)))

    def _judge(self, look):
        f, answered, code, changes = self._facts, look.reading != 'silent', None, dict(task=None)
        verdict = dict(vantage=look.vantage, at=look.at, names=list(look.passed))
        if look.limited is None:
            code = 'network_unclear' if look.online else 'offline'
        elif not look.limited:                              # it only tells whether the machine is alive
            code, changes['alive'] = 'whitelist_off_now' if answered else 'server_silent', answered
        elif look.reading in ('greeted', 'closed'):
            verdict.update(passed=True, code='address_passed' if look.reading == 'greeted' else 'address_answers')
            changes.update(verdict=verdict, alive=True)
            changes['rejected'] = [row for row in f.rejected if row['address'] != f.address]
        elif look.reading == 'silent' and f.alive is False:
            code = 'server_silent'                          # nobody has seen this server answer yet
        else:
            failure, certain = 'greeting_lost' if look.reading == 'lost' else 'address_silent', f.alive is True
            verdict.update(passed=False, code=failure, certain=certain)     # certain: it answers without the limits
            changes.update(verdict=verdict, rejected=self._with_rejected(failure, certain, look.vantage))
        self._commit(only=look.address, notice=code, **changes)

    def phone_task(self, vantage='phone'):
        """A new task for the current step, see `task`. The previous one stops being accepted."""
        kind = _TASKS.get(self.state)
        if kind is None or not self._elsewhere(vantage):
            raise UnblockError('wrong_step')
        names = () if kind == 'network' else self._names(NAMES, self.relay.entry.cover if kind == 'entry' else None)
        self._commit(task=dict(id=secrets.token_urlsafe(16), until=int(self._clock()) + TASK_SECONDS, kind=kind,
                               names=list(names), address=self._facts.address if names else None, vantage=vantage))
        return self.task()

    def cancel_phone_task(self):
        self._commit(task=None)

    def task(self):
        """The waiting task as text, link and QR code, or None."""
        row = self._facts.task
        if not row or row['until'] <= self._clock() or row['kind'] != _TASKS.get(self.state):
            return None
        target = dict(target=dict(address=row['address'], port=PORT, names=row['names'])) if row['names'] else {}
        link = _pack('task', dict(id=row['id'], until=row['until'], timeout=6, sites=SITES, control=CONTROL, **target))
        return dict(kind=row['kind'], until=row['until'], link=link, qr_svg=_qr(link),
                    text=json.dumps(_unpack('task', link)))

    def accept_phone_result(self, text):
        """Judge what the phone saw. An answer counts once, for its own task and while that is fresh."""
        body, task = _unpack('result', text), self._facts.task
        if not task or body['id'] != task['id']:
            raise UnblockError('unknown_task')
        if self.task() is None:
            raise UnblockError('task_expired' if task['until'] <= self._clock() else 'wrong_step')
        known = {None, *_use('.ways.whitelist').OUTCOMES}
        rows = sites, control, target = [body.get(key) for key in ('sites', 'control', 'target')]
        for row, size in zip(rows, (len(SITES), len(CONTROL), len(task['names']))):
            if (type(row) is not list or len(row) != size or set(map(type, row)) - {str, type(None)}
                    or set(row) - known or row and not any(row)):       # nothing tried is not a silence
                raise UnblockError('invalid_result')
        if body.get('vpn') is True:
            raise UnblockError('vpn_is_on')                 # the task stays, so it can be repeated at once
        passed = tuple(name for name, outcome in zip(task['names'], target) if outcome == 'passed')
        look = Look(task['vantage'], limits(sites, control), 'passed' in sites + control, int(self._clock()),
                    task['address'], read(target, 'refused' in control) if target else None, passed)
        dict(network=self._network, address=self._judge, entry=self._settle)[task['kind']](look)

    async def look_at_server(self, user='root', port=22, identity=None):
        """Read the host key of the server. The person compares its fingerprint before any login."""
        self._require('address_passed', 'install_entry')
        address, port, mine = self._facts.address, _port(port), new_identity(self.folder)       # it may have moved
        found = await _use('install').scan_host_key(address, port)
        access = dict(server=address, user=str(user), identity=str(identity or mine['path']),
                      host_key=found['host_key'], port=port)
        _use('install').Access(**access)                # refuses a wrong name of the user now
        login = dict(access=access, fingerprint=found['fingerprint'], accepted=False)
        self._commit(only=address, identity=mine, login=login, review=None, notice=None, task=None)

    async def _cover(self, chosen=None):
        """An approved name whose site can stand in front of Reality. Names that passed here go first."""
        passed, avoid = self._facts.verdict['names'], self._facts.verdict.get('avoid')
        names = [chosen] if chosen else [name for name in dict.fromkeys([*passed, *self._names(COVERS)])
                                         if name != avoid and not _AVOID.search(name)]
        for start in range(0, len(names), 4):
            for found in await _use('.diagnosis.diagnose')._together(*map(_use('server').check_cover, names[start:start + 4])):
                if found.ok and (chosen or 'shared_cdn' not in found.warnings):
                    return found.host
        raise UnblockError('cover_unsuitable' if chosen else 'no_cover_name')

    def _plan(self, node, cover):
        return _use('.ways.whitelist_relay').relay_plan(self._facts.address, node, port=PORT, sni=cover, lists=self.lists)

    async def review(self, fingerprint=None, name=None):
        """List every change on the server. First with the `fingerprint` the person compared. `name`: a wanted cover."""
        self._require('install_entry')
        address, login, relay = self._facts.address, self._facts.login, self.relay
        if not login['accepted']:
            if fingerprint != login['fingerprint']:
                raise UnblockError('fingerprint_mismatch')
            self._commit(only=address, login=dict(login, accepted=True))
        if relay is None or name and name != relay.entry.cover:
            # The plan is saved before the server learns its keys.
            relay = self._plan(self.exit, await self._cover(name))
            self._commit(only=address, relay=relay.to_dict(), review=None)
        self._commit(only=address, plan=self._facts.relay, review=await install_entry(
            _use('install').Access(**login['access']), relay))

    async def install(self, confirm, *, archive=None, on_progress=None):
        """Make the reviewed changes. `confirm` is the value shown with them."""
        f = self._facts
        self._require('install_entry')                      # this step needs `confirm_owner_identified`
        if not f.login['accepted'] or not f.review or type(confirm) is not str:
            raise UnblockError('review_required')
        done = await install_entry(_use('install').Access(**f.login['access']), self.relay, confirm=confirm,
                                   archive=archive, on_progress=on_progress)
        installed = dict(at=int(self._clock()), warnings=done['warnings'], outside=done['outside'])
        self._commit(only=f.address, plan=f.relay, **dict(_NOT_INSTALLED, installed=installed))

    def change_name(self):
        """Another approved name with new keys at the same address. The next review chooses it."""
        self._require('verify_chain', 'ready', 'degraded')
        self._commit(**_NOT_INSTALLED, relay=None, verdict=dict(self._facts.verdict, avoid=self.relay.entry.cover))

    async def verify_chain(self, vantage='computer'):
        """Open a foreign site through both servers. Ready also needs the entry seen from the limited network."""
        self._require('verify_chain', 'ready', 'degraded')
        if self._elsewhere(vantage):
            return self.phone_task(vantage)
        self._settle(*await self._whole())

    def _verdict(self, look, chain):
        """One code for a look after the installation."""
        limited = look.limited
        if chain and chain['delay'] is not None:
            return 'ready' if limited else 'chain_works' if limited is None else 'whitelist_off'
        if limited is None:
            return 'network_unclear' if look.online else 'offline'
        if self.relay.entry.cover in look.passed:
            return 'exit_down' if chain else 'entry_passes' if limited else 'whitelist_off_now'
        if look.reading == 'greeted' and limited:
            return 'name_rejected'
        # A refusal comes from the machine itself, so the network lets the address through.
        return 'entry_blocked' if limited and look.reading != 'closed' else 'entry_down'

    def _settle(self, look, chain=None, plan=None):
        f, trouble = self._facts, self._facts.trouble
        if plan not in (None, f.relay):
            raise UnblockError('wizard_changed')            # a look at other servers says nothing about the new ones
        code = self._verdict(look, chain)
        changes = dict(notice=code, task=f.task if look.vantage == 'computer' else None)
        if look.limited and self.relay.entry.cover in look.passed:
            changes['seen'] = dict(at=look.at, vantage=look.vantage)
            trouble = trouble if trouble and trouble['code'] == 'exit_down' else None
        if chain and chain['delay'] is not None:
            limited_at = look.at if look.limited else (f.chain or {}).get('limited_at')
            changes['chain'] = dict(delay=chain['delay'], at=look.at, limited_at=limited_at)
            # Work on another network does not mean that the limited one lets the entry through again.
            trouble = trouble if trouble and trouble['code'] in ('entry_blocked', 'name_rejected') else None
        if code in FAILURES:
            trouble = dict(code=code, at=look.at, vantage=look.vantage)
            seen = None if code in ('entry_blocked', 'name_rejected') else changes.get('seen', f.seen)
            changes.update(chain=None, seen=seen)           # an older success proves nothing after a failure
            if code == 'name_rejected':
                changes['verdict'] = dict(f.verdict, names=list(look.passed))
        if changes.get('chain', f.chain) and changes.get('seen', f.seen) and not trouble:
            changes['ready'] = f.ready if f.ready and f.chain and f.seen and not f.trouble else look.at
        self._commit(only=look.address, plan=plan, trouble=trouble, **changes)

    async def watch(self, *, every=300.0, recheck=20.0, failures=2):
        """Look again until another server or name is chosen. Yields the first screen and every changed finding."""
        # `found`: 'ready', 'whitelist_off', one of FAILURES after `failures` looks in a row, or one of UNCLEAR.
        self._require('ready', 'degraded')
        plan, last, bad = self._facts.relay, None, 0
        while self._facts.relay == plan and self.state in ('ready', 'degraded'):
            problem = None
            try:
                look, chain, _ = await self._whole()
            except UnblockError as exc:
                problem = exc.code
            if self._facts.relay != plan or self.state not in ('ready', 'degraded'):
                return
            code = 'check_failed' if problem else self._verdict(look, chain)
            bad = bad + 1 if code in FAILURES else 0
            waiting = 0 < bad < failures
            if not waiting:
                if problem is None:
                    with suppress(UnblockError):            # another window may save at the same moment
                        self._settle(look, chain, plan)
                if code != last:
                    last = code
                    yield dict(self.step(), found=code, problem=problem)
            await asyncio.sleep(recheck if waiting else every)

    def connection(self):
        """Nodes for the store, with keys, and `profile.Options`: approved sites direct, the rest by both servers."""
        self._require('ready', 'degraded')
        relays, relay = _use('.ways.whitelist_relay'), self.relay
        # An ordinary site of the country is closed directly under the limits, but opens through the chain.
        direct = _use('.ways.whitelist').direct_domains(self.lists, country=False)
        options = _use('.nodes.profile').Options(mode='except', chain=relays.chain(relay), direct_domains=direct)
        return relays.client_nodes(relay), options

    def restart(self, confirm=False):
        """Forget both servers and their keys. Rejected addresses and the SSH key file stay."""
        if confirm is not True:
            raise UnblockError('confirmation_required')
        self._commit(**dict(_START, rejected=self._facts.rejected))

    async def act(self, action, **values):
        """Run one button and return the next screen. A refusal is the same screen with `problem`."""
        if action not in self.ACTIONS:
            raise UnblockError('unknown_action')
        try:
            inspect.signature(getattr(self, action)).bind(**values)
        except TypeError:
            raise UnblockError('invalid_request') from None
        try:
            answer = getattr(self, action)(**values)
            await answer if inspect.isawaitable(answer) else None
            return self.step()
        except UnblockError as exc:
            return dict(self.step(), problem=exc.code)

    def step(self):
        """The current screen: `code`, what to do, one main button, other ways and data. No keys."""
        state, waiting = self.state, self.task()
        code, todo, button, more, data = getattr(self, f'_{state}_screen')()
        if waiting:
            code, todo, data = 'waiting_for_phone', ['turn_off_vpn', 'send_task_privately'], dict(task=waiting)
            button, more = _button('answer', 'accept_phone_result', 'text'), [_button('back', 'cancel_phone_task')]
        return dict(state=state, code=code, todo=todo, button=button, more=more, data=data, problem=None,
                    step=STATES.index(state) + 1, steps=len(STATES))

    def public(self):
        """The screen and everything reached so far, without keys."""
        f, keys = self._facts, ('address', 'provider', 'rejected', 'identified', 'installed', 'chain', 'seen', 'ready')
        return dict({key: getattr(f, key) for key in keys}, state=self.state, step=self.step(), tries=self.tries(),
                    exit=self.exit.public() if f.exit else None, name=self.relay.entry.cover if f.relay else None)

    def _other_address(self):
        """Two buttons. After several failures at one provider another provider comes first."""
        here = [row['provider'] for row in self._facts.rejected].count(self._facts.provider or self)
        ways = [_button('another_address', 'set_address', 'address', 'price'),
                _button('another_hosting', 'another_hosting')]
        return ways if here < TRIES_PER_HOSTING else ways[::-1]

    def _about_address(self):
        """`listed` repeats the published lists. It is a hint and never says that the address passes."""
        f = self._facts
        found = _use('.ways.whitelist').address_evidence(f.address, self.lists)
        rows = found.withdrawn if found.code == 'withdrawn' else found.listed
        # The date of the list that gave the hint, not of a newer and weaker one.
        dates = [row.date for row in rows if row.date and found.code in ('withdrawn', f'listed_{row.evidence}')]
        listed = dict(hint=found.code, date=max(dates, default=None))
        return dict(address=f.address, provider=f.provider, listed=listed, alive=f.alive, tries=self.tries())

    def _about_chain(self):
        f = self._facts
        # A working chain refutes a wrong clock and a closed port.
        found = [code for code in f.installed['warnings'] if not f.chain or code == 'private_networks_open']
        return dict(address=f.address, name=self.relay.entry.cover, exit=self.exit.public(), chain=f.chain, seen=f.seen,
                    installed=f.installed, warnings=self._exit_warnings() + found)

    def _check_network_screen(self):
        (here, *more), network = _checks('check_network'), self._facts.network
        more.append(_button('prepare_anyway', 'prepare_anyway'))
        return network['code'] if network else 'network_not_checked', _HOTSPOT, here, more, dict(network=network)

    def _need_exit_screen(self):
        return 'exit_needed', [], _button('add_exit', 'set_exit', 'link'), [], {}

    def _owner_identified_screen(self):
        button = _button('i_understand', 'confirm_owner_identified', understood=True)
        return 'owner_identified', [], button, [], dict(warnings=self._exit_warnings())

    def _choose_hosting_screen(self):
        button = _button('address_is_ready', 'set_address', 'address', 'provider', 'price')
        data = dict(hostings=self.hostings(), lists_date=self.lists.date, ssh_key=self._facts.identity['public'],
                    tries=self.tries(), warnings=self._exit_warnings())
        return 'choose_hosting', ['rent_by_the_hour', 'paste_ssh_key', 'copy_address'], button, [], data

    def _address_check_screen(self):
        here, *more = *_checks('check_address'), self._other_address()[0]
        return self._facts.notice or 'address_not_checked', _HOTSPOT, here, more, self._about_address()

    def _address_rejected_screen(self):
        verdict, checks, ways = self._facts.verdict, _checks('check_address'), self._other_address()
        data = dict(self._about_address(), certain=verdict['certain'], at=verdict['at'], hostings=self.hostings()[:5])
        unsure = verdict['code'] == 'address_silent' and not verdict['certain']     # off or closed is cheaper to fix
        todo = ['check_server_in_panel', 'open_port_in_panel'] * unsure + ['get_new_before_delete']
        button, *more = [*checks, *ways] if unsure else [*ways, *checks]        # look again before another payment
        return self._facts.notice or verdict['code'], todo, button, more, data

    def _address_passed_screen(self):
        verdict, button = self._facts.verdict, dict(_LOOK, label='begin_installation')
        # 'address_passed' was proven by a TLS greeting, 'address_answers' only by a refused connection.
        data = dict(self._about_address(), at=verdict['at'], vantage=verdict['vantage'], proof=verdict['code'])
        code, more = self._facts.notice or verdict['code'], _checks('check_address')
        return code, ['use_ordinary_network'], button, more, data

    def _install_entry_screen(self):
        f, plan, line = self._facts, self.relay, self._facts.identity['public']
        # `relay_plan` does not know that the address passed, and maybe the name.
        login, tried = f.login, not plan or plan.entry.cover in f.verdict['names']
        warnings = [] if tried else [code for code in plan.warnings if code.startswith('name_')]
        data = dict(address=f.address, name=plan.entry.cover if plan else None, warnings=warnings, ssh_key=line,
                    user=login['access']['user'], port=login['access']['port'], fingerprint=login['fingerprint'],
                    # For a provider that gives only a password: both are typed into its console.
                    key_command=add_key(line),
                    fingerprint_command='ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub')
        if not login['accepted']:
            same = _button('it_is_the_same', 'review', fingerprint=login['fingerprint'])
            return 'compare_fingerprint', [], same, [_LOOK], data
        changes = _button('show_changes', 'review')
        if not f.review:
            return 'review_needed', ['use_ordinary_network'], changes, [_LOOK], data
        data.update(changes=f.review['changes'], warnings=warnings + f.review['warnings'])
        button = _button('install', 'install', confirm=f.review['confirm'])
        return 'review_changes', ['use_ordinary_network'], button, [changes], data

    def _verify_chain_screen(self):
        f, (here, *more) = self._facts, _checks('verify_chain')
        if f.trouble:
            return self._degraded_screen()
        code, todo = f.notice or 'chain_not_checked', list(_HOTSPOT)
        if f.chain and code == 'whitelist_off':
            code = 'check_from_limited_network'
        elif f.seen and code not in UNCLEAR:
            code, todo = 'entry_passes', ['turn_off_vpn']
        if f.installed['outside'].get('code') in ('port_closed', 'no_answer'):
            todo.append('open_port_in_panel')
        return code, todo, here, more, self._about_chain()

    def _ready_screen(self):
        f, together = self._facts, self._facts.chain['limited_at'] is not None
        code = 'chain_not_checked' if self._clock() - f.chain['at'] > FRESH else f.notice
        code = code if code in ('chain_not_checked', 'whitelist_off', *UNCLEAR) else 'ready'
        todo = ['open_a_site_on_the_phone'] * (not together) + ['ordinary_key_is_enough'] * (code == 'whitelist_off')
        data = dict(self._about_chain(), proof='one_network' if together else 'two_networks', since=f.ready)
        return code, todo, _button('connect', 'connect'), _checks('verify_chain'), data

    def _degraded_screen(self):
        trouble, checks, ways = self._facts.trouble, _checks('verify_chain'), self._other_address()
        todo, button, more = {
            'entry_blocked': (['get_new_before_delete'], ways[0], [ways[1], *checks]),
            'entry_down': (['check_server_in_panel', 'open_port_in_panel'], checks[0], [*checks[1:], ways[0]]),
            'exit_down': (['replace_exit'], _button('add_exit', 'set_exit', 'link'), checks),
            'name_rejected': ([], _button('change_name', 'change_name'), [ways[0], *checks]),
        }[trouble['code']]
        return trouble['code'], todo, button, more, dict(self._about_chain(), at=trouble['at'], tries=self.tries())
