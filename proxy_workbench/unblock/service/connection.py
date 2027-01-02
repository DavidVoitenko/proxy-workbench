"""The one connection of the service: start, changes, the choice of a node, the system proxy and the end.

The steps run one after another on the loop of the service. Request threads only check
what a person asked for and leave, so a slow network never holds a request.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import replace
from functools import partial
import ipaddress
import secrets
import sys
import time

from ..nodes.model import UnblockError
from ..connection import nearby
from .jobs import Reported, blocking, code_of
from .promise import CLOSED, hidden


# `use_tor` lets a search download and use Tor. `use_warp` is the person's acceptance of Cloudflare's terms.
# The page connects the whole computer unless the person has chosen otherwise: "connected" with a browser
# that goes past the connection would be a lie. The command line asks for it explicitly, see `start`.
OPTIONS = dict(mode='all', strategy='auto', domains=[], direct_domains=[], chain=[], system_proxy=True,
               kill_switch=False, allow_public=False, use_desync=False, must_open=[], device=False,
               auto=False, hide_address=False, country='', tell_lost=True, direct_apps=[], apps_mode='direct',
               block_ads=False, avoid_countries=[], use_tor=False, use_warp=False, shield='one', entry_country='',
               own_place='', checked_only=False, strange_on=False, home_off=False,
               weak_link=False, strict_network=False, two_paths=False, site_countries={},
                game_mode=False, minecraft_direct=False, minecraft_servers=[],
               first_way=False, first_way_blocked=False)
#: Listed sites through the DPI bypass, all others directly. A choice for one connection: saved, it would
#: send every site past a key that is added later.
WITHOUT_SERVER = dict(mode='blocked', strategy='auto', chain=[], use_desync=True, kill_switch=False, device=False,
                      without_server=True)
#: What a person has asked for and the way without a server cannot keep: the setting -> why the way is left out.
KEPT = dict(hide_address='address_visible', kill_switch='kill_switch_needs_server', device='device_needs_server')
#: How others reach this computer during a connection of the terminal. Never saved: `listen` holds a password.
REACHED = 'answer_ports', 'listen'
_PLATFORMS = {'darwin': 'macos', 'win32': 'windows'}
_LIVE = 200                         # the longest list that a session keeps whole, see `runtime.LIVE_MAX`
_PHASES = dict(off='stopped', on='connected', restarting='reconnecting', offline='reconnecting')
# Why our switch cannot return the settings when somebody else has changed them, or another network is in use.
_FOREIGN = ('settings_changed', 'scope_changed', 'unsupported_settings', 'pac_in_use')
#: The person's own nodes are of no use now, so the servers of strangers may help.
_NEXT = ('no_working_node', 'sites_not_open', 'invalid_node', 'address_visible', 'address_unknown')




def is_warp(node):
    from ..ways.warp import NETWORKS
    with suppress(ValueError):
        address = ipaddress.ip_address(node.server)
        return node.kind == 'wireguard' and any(
            address in ipaddress.ip_network(f'{four}/24') or address in ipaddress.ip_network(f'{six}/48')
            for four, six in NETWORKS)
    return node.server.endswith('.cloudflareclient.com')


def everywhere(settings):
    """To hide the address everything has to go through the server: a site that is not listed would see it, and so would
    one that is named as an exception. The exceptions stay saved and wait, see `service_rules.view`.
    """
    return {**settings, 'mode': 'all'} if settings['hide_address'] and settings['mode'] != 'all' else settings


#: Seconds until a closed session asks the servers of the person again.
AGAIN = 60.0


def broken_promise(settings):
    """Why the way without a server must not be chosen for these settings, or None. Only the person can take them back."""
    return next((code for name, code in KEPT.items() if settings.get(name)), None)


#: The options that come from `service_rules`.
_EXTRAS = ('mode', 'domains', 'direct_domains', 'apps', 'direct_apps', 'refused_domains', 'needed_domains', 'kid_domains',
           'site_countries', 'country_exits')


def _extras(options):
    return {name: dict(value) if type(value := getattr(options, name)) is dict else value for name in _EXTRAS}


class Connection:
    """The one session of the service. The steps run one after another in the background."""

    def __init__(self, service):
        self._service, self.session, self._turn = service, None, asyncio.Lock()
        self.generation, self.starting, self.stopping, self._chose = 0, False, False, False
        self.settings, self.wants_system, self._retry = dict(OPTIONS), False, 0.0
        self.adopted = False            # The session comes from the program before an update, see `take_over`.
        self._wanted = None                         # What the last start or search asked for.
        self.code = self.reason = None              # Why the last start failed.
        self._refused = False                       # The system or the person said no to the proxy settings.
        self._helper = self._system = self._pinned = self._seen = None
        self._left = None                           # the settings before the present ones
        self._why = self._asking = None             # Why every node of a running session stopped answering.
        self._late = None                           # Waits for an answer to the password window of the system.
        self._used = frozenset()
        self._left_out = frozenset()                # Helpers that cannot be used now, as they were last told.
        self._spare = False                         # None of the person's own nodes answered: strangers help out.
        self._alone = frozenset()                   # Strangers last seen carrying traffic without another hop.
        self._opening = False                       # The first way is open, but not yet the one that was asked for.
        self._own = False                           # A server of the person carried the traffic last.
        self._parted = False                        # The person has taken the last one away himself.
        self._card = None                           # The options of the session, while it has a card for the whole computer.
        self._shut = ()                             # Two servers in a row that were closed by the protection.
        self.extras, self._ask_again = None, 0.0    # What the running session got from `service_rules`.
        self.holding = False                        # The session has no server yet and keeps everything closed.
        self.tried = frozenset()                    # The ids that the last start gave to a session that is closed by now.
        self._asked, self._later = {}, 0.0          # What the person wants as soon as there is a server for it.
        self._state_event = self._state_loop = None

    def _notify_state(self):
        event, loop = self._state_event, self._state_loop
        if event is None or loop is None:
            return
        with suppress(RuntimeError):
            loop.call_soon_threadsafe(event.set)

    async def wait_state(self, predicate, timeout):
        """Wait until `predicate()` becomes true or `timeout` elapses, driven by state events."""
        from . import fast as service_fast
        if predicate():
            return True
        deadline = time.monotonic() + max(0.0, timeout)
        if not service_fast.EVENT_WAITS:
            while not predicate():
                if time.monotonic() >= deadline:
                    return False
                await asyncio.sleep(.05)
            return True
        loop = asyncio.get_running_loop()
        if self._state_event is None or self._state_loop is not loop:
            self._state_event = asyncio.Event()
            self._state_loop = loop
        event = self._state_event
        while not predicate():
            event.clear()
            if predicate():
                return True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            with suppress(TimeoutError):
                await asyncio.wait_for(event.wait(), timeout=remaining)
        return True

    async def wait_settled(self, timeout=20.0):
        return await self.wait_state(lambda: self.session is None or self.steady(), timeout)

    # What a person asked for, checked before anything starts

    def _extra(self, nodes=()):
        """The options that the owner of this service adds. The wall of the home gateway lets nothing of a device past while no
        server works. A card that refuses everything would also refuse our own search for the next server. With devices that
        go directly it stays, and the search goes their way, see `runtime_apart`.
        """
        extra = self._service.extra
        if extra.get('gateway') and not (extra.get('fail_open') or extra.get('direct_when_down')) and [
                node.key for node in nodes] == [CLOSED.key]:
            return {name: value for name, value in extra.items() if name in ('platform', 'test_url')}
        return extra

    def options(self, settings, port=None, nodes=(), *, main=None):
        from . import rules as service_rules
        from ..nodes.profile import Options
        device = dict(tun=True, platform=_PLATFORMS.get(sys.platform, 'linux')) if settings['device'] else {}
        if settings['device'] and settings.get('answer_ports'):
            device['answer_ports'] = [str(port) for port in settings['answer_ports']]
        if settings.get('listen'):
            device['lan'] = True
        if self._whole(settings):
            for found in filter(None, map(self._apart, nodes)):
                device.update({name: [*device.get(name, ()), *values] for name, values in found.items()})
        rules = service_rules.given(self._service, settings)
        mode = rules.pop('mode', settings['mode'])
        domains = rules.pop('domains', settings['domains'])
        direct_domains = rules.pop('direct_domains', settings['direct_domains'])
        extras = {**self._service.guard.options(), **rules, **device, **self._extra(nodes)}
        if nearby_opts := nearby.option_updates(self._service, settings):
            if extras.get('direct_private') is False and nearby_opts.get('direct_private'):
                nearby_opts = {**nearby_opts, 'direct_private': False}
            extras.update(nearby_opts)
        if approved := settings.get('stealth'):
            if approved[1] == 'records':
                if mode == 'blocked':
                    raise UnblockError('invalid_mode')
                extras.update(fragment='record')
            if approved[1] in ('records', 'chrome', 'firefox'):
                extras.update(trial=approved)
        if settings.get('weak_link'):
            extras.update(weak_link=True, interval=max(1200, extras.get('interval', 0)))
        if settings.get('two_paths') and not rules.get('site_countries') and self._two_paths(settings, nodes):
            extras['two_paths'] = True
        if settings.get('game_mode'):
            extras['game_mode'] = True
        if pin_opts := self._service.pins.options(settings, nodes, main=main):
            extras.update(pin_opts)
        extras.update(self._service.first_way.options(settings, mode))
        return Options(strategy=settings['strategy'], mode=mode, domains=domains,
                       direct_domains=direct_domains, chain=settings['chain'],
                       pairs=settings.get('pairs') or (), proving=settings.get('proving') or '',
                       allow_public=settings['allow_public'], desync_port=port,
                       **extras)

    def _two_paths(self, settings, nodes):
        from ..nodes.profile import is_local
        return (settings['strategy'] == 'auto' and not hidden(settings) and not self._service.promise.hidden_wish()
                and not settings.get('game_mode')
                and not (settings['chain'] or settings.get('pairs') or settings.get('without_server')
                         or settings.get('country') or settings.get('avoid_countries') or self._service.extra.get('gateway')
                         or settings.get('site_countries') or self._service.pins.saved()
                         or self._service.private.get('selected') or settings.get('only') in ('double', 'sealed', 'tor', 'warp'))
                and not any(is_local(node.server) for node in nodes))

    def _session_nodes(self):
        session = self.session
        if session is None:
            return ()
        return tuple(session.live()) if hasattr(session, 'live') else tuple(getattr(session, 'nodes', ()))

    def live_main(self):
        session = self.session
        if session is None:
            return ()
        if hasattr(session, 'live_main'):
            return session.live_main()
        opts = getattr(session, 'loaded', None) or getattr(session, 'options', None)
        extras = {key[1:] for item in (*getattr(opts, 'country_exits', ()), *getattr(opts, 'pin_exits', ()))
                  if (key := item.partition('>')[2]).startswith('!')}
        return tuple(node for node in self._session_nodes() if node.key not in extras)

    def _with_country_exits(self, nodes, settings, options, *, exclude=()):
        from . import rules as service_rules
        wishes = service_rules._wishes(self._service, settings) if options.site_countries else {}
        if not options.site_countries or service_rules.site_countries_waits(self._service, wishes) is not None:
            if options.site_countries or options.country_exits:
                return nodes, replace(options, site_countries={}, country_exits=())
            return nodes, options
        wishes.update(site_countries=options.site_countries, mode=options.mode, domains=options.domains,
                      direct_domains=options.direct_domains)
        extra, exits = service_rules.resolve_country_exits(self._service, wishes, nodes, exclude=exclude)
        if not extra:
            return nodes, replace(options, country_exits=exits)
        have = {node.key for node in nodes}
        return [*nodes, *(node for node in extra if node.key not in have)], replace(options, country_exits=exits)

    def _with_pin_exits(self, nodes, main_nodes, settings, options, *, exclude=()):
        if [node.key for node in main_nodes] == [CLOSED.key]:
            if options.site_pins or options.pin_exits:
                return nodes, replace(options, site_pins={}, pin_exits=())
            return nodes, options
        excluded = set(exclude)
        extra_pins = [node for node in self._service.pins.extra_nodes(settings, main_nodes)
                      if node.key[:16] not in excluded and node.key not in excluded]
        have = {node.key for node in nodes}
        all_nodes = [*nodes, *(node for node in extra_pins if node.key not in have)]
        pin_opts = self._service.pins.options(settings, all_nodes, main=main_nodes)
        if pin_opts:
            if excluded:
                pin_opts = dict(pin_opts, pin_exits=tuple(
                    item for item in pin_opts.get('pin_exits', ())
                    if item.partition('>')[0] not in excluded and item.partition('>')[2].lstrip('!') not in excluded
                ))
            reserved = {item.partition('>')[2].lstrip('!') for item in pin_opts.get('pin_exits', ())}
            return [node for node in all_nodes if node.key in have or node.key in reserved], replace(options, **pin_opts)
        if options.site_pins or options.pin_exits:
            return nodes, replace(options, site_pins={}, pin_exits=())
        return nodes, options

    def _rule_changes(self, wanted):
        return {
            'mode': wanted.get('mode', self.settings['mode']),
            'domains': tuple(wanted.get('domains', self.settings['domains'])),
            'direct_domains': tuple(wanted.get('direct_domains', self.settings['direct_domains'])),
            'apps': tuple(wanted.get('apps', ())),
            'direct_apps': tuple(wanted.get('direct_apps', ())),
            'refused_domains': tuple(wanted.get('refused_domains', ())),
            'needed_domains': tuple(wanted.get('needed_domains', ())),
            'kid_domains': tuple(wanted.get('kid_domains', ())),
            'site_countries': dict(wanted.get('site_countries', {})),
            'country_exits': tuple(wanted.get('country_exits', ())),
        }

    def check_apps(self, settings):
        """Refuse to start apps-only mode without programs, without TUN, or when unsupported on this system."""
        if settings.get('without_server') or settings.get('apps_mode') != 'only':
            return
        from . import rules as service_rules
        why = service_rules.waits(service_rules._wishes(self._service, settings, unsaved=True))
        if why == 'system' and settings.get('once'):
            raise UnblockError('apps_unsupported')
        if why == 'empty':
            raise UnblockError('apps_required')
        if why == 'device':
            raise UnblockError('apps_need_device')

    def _whole(self, settings):
        """Whether a virtual network card takes the traffic of the whole computer."""
        return bool(settings['device'] or self._service.extra.get('tun'))

    def _apart(self, node):
        """How the connections of the helper behind a node are told from all others, or None when they cannot be."""
        from ..connection.elevated import sees_programs
        for tool in list(self._service.tools.values()):
            if tool.node is not None and tool.node.key == node.key and tool.apart is not None:
                with suppress(OSError, UnblockError):
                    found = {name: values for name, values in tool.apart().items() if values}
                    return found if 'local_apps' not in found or sees_programs() else None
        return None

    def _fits(self, node, settings):
        """A program on this computer gets its own connections back from such a card, unless they are told apart."""
        from ..nodes.profile import is_local
        return not self._whole(settings) or not is_local(node.server) or bool(self._apart(node))

    def _allowed(self, settings):
        if settings.get('only') in ('double', 'sealed'):    # Two servers for each way, as the search has proved them, or nothing.
            return self._service.shield.nodes(settings.get('pairs') or ())
        from .rules import allowed
        return allowed(self._service, self._service.usable(
            settings['allow_public'], ordered=settings['strategy'] == 'fallback', only=settings.get('only'),
            country=settings.get('country', '')), settings)

    def candidates(self, settings):
        """Every node that these settings allow, whether it opens the sites or not."""
        candidates = [node for node in self._allowed(settings) if self._fits(node, settings)]
        if approved := settings.get('stealth'):
            candidates = [node for node in candidates if node.key[:16] == approved[0]]
            if not candidates:
                raise UnblockError('node_unavailable')
        return candidates

    def _tell_left_out(self, settings):
        """Say once which helpers stay out of this connection."""
        left = {node.key: node for node in self._allowed(settings) if not self._fits(node, settings)}
        for key in left.keys() - self._left_out:
            self._service.event('local_helper_needs_bypass', left[key].name)
        self._left_out = frozenset(left)

    def prepare(self, settings, port=None):
        """Nodes and options of a start. Raises the reason a person can fix."""
        from ..nodes import profile
        if settings['use_desync'] and port is None:
            port = 3
        self.check_apps(settings)
        options = self.options(settings, port)
        if settings.get('without_server'):
            if not settings['domains']:
                raise UnblockError('invalid_domain')
            profile.build([], options, mixed_port=1, control_port=2, secret='-',
                          password=(settings.get('listen') or {}).get('password'))
            return [], options
        nodes = self.candidates(settings)
        without = settings['use_desync'] and settings['mode'] == 'blocked' and not settings.get('strict_network')
        if not nodes and not without and self._allowed(settings):
            raise UnblockError('local_helper_needs_bypass')     # There are only such helpers.
        if not nodes and settings['chain']:
            raise UnblockError('chain_unknown_node')    # No nodes left for profile.build to check.
        if not nodes and settings.get('only') == 'found':
            raise UnblockError('public_nodes_need_consent' if self.candidates({**settings, 'allow_public': True})
                               else 'no_free_proxies')
        if not nodes and settings.get('country') and self._service.usable(settings['allow_public'], country=''):
            raise UnblockError('no_server_there')
        if not nodes and self._service.options()['avoid_countries'] and self._service.usable(settings['allow_public']):
            raise UnblockError('countries_avoided')
        if not nodes and settings.get('strict_network') and self._service.usable(settings['allow_public']):
            raise UnblockError('no_working_node')
        if not nodes and settings.get('game_mode') and self._service.usable(settings['allow_public']):
            raise UnblockError('no_calls_server')
        if not nodes and self._service.usable(True):
            raise UnblockError('public_nodes_need_consent')
        if not nodes and not without:
            raise UnblockError('no_nodes')
        options = self.options(settings, port, nodes)
        if (settings['chain'] or settings.get('pairs')) and any(
                not self._fits(node, settings) and (settings.get('pairs') or {node.key, node.key[:16]} & {*settings['chain']})
                for node in self._allowed(settings)):
            raise UnblockError('local_helper_needs_bypass')     # A shorter chain would be another promise.
        check_nodes, options = self._with_country_exits(nodes, settings, options)
        check_nodes, options = self._with_pin_exits(check_nodes, nodes, settings, options)
        profile.build(check_nodes, options, mixed_port=1, control_port=2, secret='-',
                      password=(settings.get('listen') or {}).get('password'))
        return nodes, options

    def _stranger(self, *idents):
        """Whether one of these ids or keys belongs to a server of a stranger."""
        return any({node.key, node.key[:16]} & {*idents} for node in self._service.usable(True, country='')
                   if node.source != 'personal')

    def _order(self, nodes, settings):
        """What to try one after the other: (nodes, settings). The automatic choice takes the fastest of the person's
        own nodes, and never leaves them for a faster stranger. Strangers come when no own node answers, and then an
        own one that answers again takes over.
        """
        chosen = self._service.private.get('selected')     # A stranger the person has named is no reserve.
        own = [node for node in nodes if node.source == 'personal' or node.key[:16] == chosen]
        others = [node for node in nodes if node.source != 'personal' and node.key[:16] != chosen]
        if (settings['strategy'] not in ('auto', 'fallback') or settings['chain'] or not others
                or not any(node.source == 'personal' for node in own)):
            return [(nodes, settings)]
        return [(own, settings)][self._spare:] + [([*own, *others], {**settings, 'strategy': 'fallback'})]

    # Commands, called by request threads

    def start(self, settings, changes=None, pressed=None):
        """Start or replace the settings of a running session. `changes` are the choices to remember, `pressed` is what the
        person has asked for.
        """
        chosen = self._service.private.get('selected')
        if not (settings['allow_public'] or settings.get('only') or settings.get('without_server')):
            if self.session is not None and self.settings['allow_public'] and not settings['chain']:
                if chosen and self._stranger(chosen):
                    self._service.private.forget('selected')    # The consent is taken back, and the choice with it.
            elif self._stranger(*(settings['chain'] or [chosen])):
                raise UnblockError('public_nodes_need_consent')     # Another server would be taken in silence.
        if self.session is not None and settings.get('listen') != self.settings.get('listen'):
            raise UnblockError('listen_needs_restart')        # The port and its password belong to the whole session.
        try:
            self.prepare(settings)
        except UnblockError as exc:
            if exc.code != 'public_nodes_need_consent' or self.session is None:
                raise
            # The person took the consent back while strangers' servers carry the traffic.
            self._service.save_options(changes or {})
            self._service.loop.submit(self._withdraw())
            return
        self._ready(settings)

        def commit():
            self._service.save_options(changes or {})
            self._service.sites.forget(self._service.sites.wanted(settings))    # A click asks for a fresh look.
            self._service.exits.forget()
            self._service.promise.press(pressed or {}, once=bool(settings.get('once')))
            self.begin(settings)

        if not self._service.accept_launch(commit):
            raise UnblockError('cancelled')

    def check(self, settings):
        """The slow half of a start for the ladder: raises why it cannot be, and changes no connection. Blocks."""
        self.prepare(settings)
        self._ready(settings)

    def _ready(self, settings):
        if not self._service.core()['installed']:
            raise UnblockError('core_missing')
        before = self._service.options() if self.session is None else self.settings
        if before['strategy'] == 'manual' != settings['strategy'] and not settings.get('without_server'):
            self._service.private.forget('selected')

    def begin(self, settings):
        """The quick half. On the loop nothing can come between a cancellation and this, so it is either or."""
        if (session := self.session) is not None:
            session.decline()               # A window of the system that still waits asks about the old wish.
        self.code = self.reason = None
        self._parted = False
        self._refused, self._spare = self._refused and self.holding, False
        self._shut = ()
        if self.session is None:
            self.settings = dict(settings)
        self._wanted = dict(settings)
        self.generation += 1
        self.starting = True
        starting = self._service.loop.submit(self._start(self.generation, dict(settings)))
        self._service.wake()
        return starting

    async def _withdraw(self):
        await (self.give_up() if self.closes() else self.stop())
        self.code = 'public_nodes_need_consent'
        self._service.event(self.code)

    def select(self, ident):
        """Pin a node, now or for the next start. None returns to the automatic choice."""
        from . import countries as service_countries
        running = self.session is not None
        if ident and (self._service.promise.options()['shield'] != 'one'
                      or self._service.options()['shield'] != 'one'
                      or running and self.settings.get('shield', 'one') != 'one'):
            raise UnblockError('shield_on')     # One server instead of two or of Tor would be less without a word.
        settings = self._wanted if self.starting else self.settings
        if ident and (running or self.starting) and settings.get('strict_network'):
            from .rules import web_like
            if not web_like(self._service.find(ident)):
                raise UnblockError('invalid_selection')
        if ident and (running or self.starting) and settings.get('game_mode'):
            from . import game as service_game
            if not service_game.suitable(self._service, self._service.find(ident)):
                raise UnblockError('invalid_selection')
        if running and ident and not self.settings['allow_public'] and self._stranger(ident):
            if not self._service.options()['allow_public']:
                raise UnblockError('public_nodes_need_consent')     # `start` asks the same when nothing runs yet.
            self.settings = {**self.settings, 'allow_public': True}
        self._service.private.set(selected=ident)
        if ident and (running or self.starting) and settings.get('country'):
            place = service_countries.of(self._service, self._service.find(ident)) or ''
            if settings['country'] != place:
                self.settings = {**self.settings, 'country': place}
                if self._wanted is not None:
                    self._wanted = {**self._wanted, 'country': place}
                auto = self._service.auto
                if auto._base is not None:
                    auto._base = {**auto._base, 'country': place}
                if auto._settings is not None:
                    auto._settings = {**auto._settings, 'country': place}
                if not settings.get('once'):
                    self._service.save_options(dict(country=place))
                settings = self._wanted if self.starting else self.settings
        self._chose = True                      # A start that has pinned its server already looks once more at its end.
        if ident and (running or self.starting) and settings['strategy'] == 'manual' and not settings['chain']:
            self.generation += 1                # A constant server is the only one in its session.
            self._service.loop.submit(self._start(self.generation, dict(settings)))
        elif not self.starting:
            self._chose = False
            if running:
                self._service.loop.soon(self._choose())

    async def _choose(self):
        async with self._turn:
            await self._pin(self.settings)

    def renew(self):
        """The list of nodes has changed: give the new one to a running session. True when there is work to do.

        A connection without a server becomes a normal one with the first new key.
        """
        if self.session is None or self.stopping or self._awaited:
            return False
        settings = dict(self._asked if self.holding else self.settings)
        if not settings.get('once'):
            settings['site_countries'] = self._service.options()['site_countries']
        if settings.get('only') in ('double', 'sealed'):    # They do not come from the list, but what the person takes out of it ends.
            if gone := self._service.shield.taken_apart():
                self._service.loop.submit(self._service.auto.take_apart(gone))
            return bool(gone)
        if settings.get('only') == 'tor' and settings.get('shield') == 'tor' and not self._allowed(settings):
            # Tor has ended. The session stays and lets nothing through until Tor is back: its end would open the address.
            if not self._service.auto.running:
                self._service.auto.lost()
            return False
        if self._service.auto.running:
            return False                        # A search reads the list itself and takes over. Else `tick` looks again after it.
        if settings.get('ladder') and settings.get('without_server'):
            return False                        # `service_auto` decides what comes after it.
        if self._shut and self._shut == tuple(settings['chain']):
            return False                        # This pair was closed for a reason. Only the person opens it again.
        if settings.get('without_server'):
            saved = self._service.options()
            if self._keys(saved) <= self._used:
                return False
            settings = dict(everywhere(saved), system_proxy=settings['system_proxy'], once=settings.get('once'),
                            **{name: settings[name] for name in REACHED if name in settings})
        self.generation += 1
        self._service.loop.submit(self._start(self.generation, settings))
        return True

    @property
    def _awaited(self):
        """Whether a closed session waits for a search of ours or for the person, and not for a server of the person.

        A card for the whole computer needs a password, and that question has to be the answer to a press.
        """
        return self.holding and (not self._asked or bool(self._asked.get('ladder'))
                                 or self._asked['device'] and not self.captured())

    @property
    def goes_on(self):
        """Whether a closed internet opens by itself as soon as a server works."""
        return not self._awaited or self.starting or self._service.auto.running or bool(self._service.auto._again)

    async def without(self, ident, settings=None, nodes=None):
        """Go on without a server that shows the address, with what ran before it. The connection never ends for it.
        Without `settings` it goes on with what runs when its turn has come, which may be something newer.

        Ending it would take the protection away: "stay offline if the connection drops" and the system proxy. When
        nothing is left that answers, the session refuses, as after the death of the last server. Two servers in a row
        have only one way out. They stay what the person has asked for, so nothing shorter takes their place.
        """
        async with self._turn:
            if self.session is None or self.stopping:
                return
            self.generation += 1                # A start that still waits has to look again.
            self.starting = False
            if settings is None:
                settings, nodes = self.settings, self._service.auto._running_nodes()
            nodes, shown = [node for node in nodes if node.key[:16] != ident], settings
            if settings.get('only') in ('double', 'sealed'):        # Without this server its whole pair is of no use.
                pairs = [pair for pair in settings.get('pairs') or () if ident not in pair.split(':')]
                if not settings.get('once') and not self._service.options()['allow_public']:
                    pairs = self._service.shield.agreed(pairs)  # The yes was taken back while this has waited for its turn.
                shown = settings = {**settings, 'pairs': pairs}
                nodes = self._service.shield.nodes(pairs)
            broken = any(item[:16] == ident for item in settings['chain'])
            if broken or not nodes and not settings.get('without_server'):
                nodes, shown = [CLOSED], {**settings, 'chain': []}
                self._shut = tuple(settings['chain'])
            port = await self._bypass(settings['use_desync'], settings.get('plain'))
            self._left, self.settings = None, dict(settings)        # Nothing may finish on the server that is left.
            run_nodes, options = self._with_country_exits(nodes, shown, self.options(shown, port, nodes), exclude=(ident,))
            run_nodes, options = self._with_pin_exits(run_nodes, nodes, shown, options, exclude=(ident,))
            await self._reload(run_nodes, options)
            self.code = self.reason = None

    def keys(self):
        """The servers of the person that are switched on."""
        return self._keys(self.settings)

    def parted(self):
        self._own, self._parted = False, True

    def _owned(self):
        """Whether a server of the person carries the traffic, or did when it broke off."""
        if self.session is not None and (current := self.session.state()['current']):
            self._own = current['source'] == 'personal'
        return self._own

    def alone(self, may):
        """A server of the person is back after strangers have helped out. They leave, or its next death would bring
        them back in silence. True when there is work to do.
        """
        if may or not self._spare or not self.steady() or self.settings.get('ladder'):
            return False
        self._own, self._spare = True, False
        return self.renew()

    def look(self):
        """Something that the rule depends on has changed. The session asks it now."""
        if self.session is not None:
            self.session.look()

    def closes(self):
        """Whether nothing may go past a connection that has ended, or that has no server: see `service_promise`.

        When the application itself ends, everything goes back: nobody would be left to open the internet again.
        """
        return not self._service._closed and not self._service.promise.back()

    def _card_closes(self, ordinary=False):
        """The lock that comes with the card for the whole computer when the person has said nothing about it."""
        if not ordinary and self.settings['device'] and nearby.mode(self._service) != 'normal':
            return True
        return bool(self.settings['device'] and self.settings['kill_switch'] and
                    'kill_switch' not in self._service.private.get('options', {}))

    @staticmethod
    def _leads(settings):
        """Whether programs of this computer are sent to our port, or through our network card."""
        return bool(settings.get('system_proxy') or settings.get('device'))

    async def obey(self, wanted=None):
        """What the rule asks for and the session cannot do alone: to be there, and to look for a server.

        Called when a wish has been saved and once a second. A start that began before the wish begins anew. `wanted` are
        the settings of a search that is about to begin.
        """
        self.look()
        if not self.closes() or self.stopping:
            return
        if self.starting and self.session is None and self._wanted and not self._wanted.get('ladder'):
            self.generation += 1
            return await self._start(self.generation, dict(self._wanted))
        async with self._turn:
            if not self.stopping and self.closes():
                # Before the first press of this run nobody has asked for anything but the saved choices.
                # Without a start of this run nobody waits for a server here: a press or the return after a restart does.
                await self._obey(wanted or self._wanted or self._service.options(), waits=not (wanted or self._wanted))

    async def _obey(self, settings, waits=False):
        if self.session is None or self.session.state()['state'] == 'off':
            if self._leads(settings):
                await self._stay(settings)
                self._asked = {} if waits else self._asked
        elif self.settings.get('without_server') and not self.holding:
            # Its only way was the direct one. From here on a server is wanted.
            saved = {**self._service.options(), **self._service.promise.options()}
            await self._bypass(False)
            await self._close({**everywhere(saved), **{name: self.settings[name] for name in ('system_proxy', 'once', *REACHED)
                                                       if name in self.settings}}, self.captured())
            self._later = 0.0                   # One of the person may take over at once.
        elif self.settings.get('device') and not settings.get('device') and self.session.state()['state'] != 'on':
            await self._close(settings, False)  # The next connection has no card, and behind a dead one nothing can be found.
        else:
            self.look()
        await self._lead(settings)

    async def _lead(self, settings):
        """A closed session closes nothing before the programs of this computer are sent to it."""
        if self._system is not None:            # A search can take long, and a power cut can come in the middle of it.
            await blocking(self._system.choices, True)
        if self.session is not None and self.closes() and self._leads(settings) and not self._led():
            self.wants_system = True
            await self._switch()

    def _led(self):
        """Whether the programs of this computer are sent to us, or the person does not want that."""
        return self._refused or self.captured() or self.wants_system and self._system is not None and (
            self._system.status()['state'] in ('active', 'starting', 'stopping'))

    async def _stay(self, settings):
        """The connection is over, and the rule does not give the direct way back: a session that lets nothing through."""
        if self.session is None or self.session.state()['state'] == 'off':
            if self.session is not None:
                await self._drop()
            await self._begin_closed(settings)
        elif not (self.holding and self._empty):
            await self._close(settings, self.captured())

    async def _begin_closed(self, settings):
        """A session without any server. The whole computer is asked for only together with one: a card would also close
        the search.
        """
        now = {**settings, 'device': False, 'chain': [], 'pairs': [], 'only': None, 'use_desync': False, 'mode': 'all',
               'strategy': 'auto', 'system_proxy': True}
        self.settings, self._left, self._asked = now, None, {} if settings.get('ladder') else dict(settings)
        await self._open([CLOSED], self.options(now, None, [CLOSED]))
        self.holding, self.wants_system, self._later = True, True, time.monotonic() + AGAIN
        await self._switch()
        # A restart of the computer must not end this wish in silence.
        self._service._keep_way({**settings, 'ladder': settings.get('ladder') or self._service.options()['auto']})

    @property
    def _empty(self):
        """Whether the session has no server at all, only the one that lets nothing through."""
        return {row['id'] for row in self.session.state()['nodes']} == {CLOSED.key[:16]}

    async def _close(self, settings, card):
        """Take every server away from the session, which goes on and lets nothing through.

        `card` keeps a virtual network card that is there. None is asked for only to close it, and one that was
        there for a first attempt in vain would also close the search for the next server.
        """
        now = {**settings, 'device': card, 'chain': [], 'use_desync': False, 'mode': 'all', 'strategy': 'auto'}
        if not self._empty:
            self.tried = frozenset(row['id'] for row in self.session.state()['nodes'])
        self._left, self.settings, self.holding, self._asked = None, now, True, dict(settings)
        self._later = time.monotonic() + AGAIN
        await self._reload([CLOSED], self.options(now, None, [CLOSED]))
        await self._lead(settings)

    def _fail_open(self):
        """Whether the gateway container keeps the core open on DIRECT while no server works."""
        return (not self.closes() and bool(self._service.extra.get('gateway'))
                and bool(self._service.extra.get('fail_open')))

    async def _stay_direct(self, settings):
        """Keep the core running with Open set to DIRECT while no server works in gateway direct mode."""
        now = {**settings, 'device': True, 'kill_switch': False, 'chain': [], 'pairs': [], 'only': None,
               'use_desync': False, 'strategy': 'auto', 'system_proxy': False}
        self.settings, self._left, self.holding = now, None, False
        options = self.options(now, None, [CLOSED])
        if self.session is None or self.session.state()['state'] == 'off':
            if self.session is not None:
                await self._drop()
            await self._open([CLOSED], options)
        elif not self._empty:
            await self._reload([CLOSED], options)

    async def _give_up(self, code, settings, card):
        """After a first start in vain: end, or stay closed when the address must not become visible."""
        if self.session is None or not self.closes():
            if self._fail_open() and code in ('no_working_node', 'node_unavailable', 'auth', 'offline'):
                if self.session is not None and self.session.state()['state'] != 'off' and not settings.get('ladder'):
                    self.holding = False
                    return
                with suppress(UnblockError):
                    await self._stay_direct(settings)
                    return
            return await self._end()
        if settings.get('ladder') or self._empty or code not in ('no_working_node', 'node_unavailable', 'auth', 'offline'):
            with suppress(UnblockError):        # Else the session stays as it is. It lets nothing through.
                await self._close(settings, card)
        else:
            self.holding = False                # The session goes on asking the servers of the person.

    async def give_up(self):
        """The search has found nothing, or was given up. What the person has not ended himself stays closed."""
        if not self.closes():
            if self._fail_open() and not self.stopping and not self._service._closed:
                if self.session is not None:
                    self.session.decline()
                async with self._turn:
                    self.generation += 1
                    self.starting = False
                    with suppress(UnblockError):
                        await self._stay_direct(self._wanted or self._service.options())
                        return
            return await self.stop()            # At once, also in the middle of a start or of a question of the system.
        if self.session is not None:
            self.session.decline()
        async with self._turn:
            self.generation += 1
            self.starting = False
            await self._end()

    async def replace(self):
        """Choose the nodes again, because one of them no longer opens what the person needs."""
        self.generation += 1
        await self._start(self.generation, dict(self.settings))

    async def swap(self, nodes, settings, check):
        """One explicit retry under the connection lock. Keep the old route if the new servers die on arrival."""
        previous, port = self._service.auto._running_nodes(), self.bypass_port()
        paths = self._service.sites.active_paths() if settings.get('two_paths') else {}
        self._left = None
        run_nodes, run_options = self._with_country_exits(nodes, settings, self.options(settings, port, nodes))
        run_nodes, run_options = self._with_pin_exits(run_nodes, nodes, settings, run_options)
        state = await self._reload(run_nodes, run_options, check=check)
        if state['state'] == 'on' and state['current'] and state['current']['id'] in {node.key[:16] for node in nodes}:
            alone = state['current']
            await self._carried(state)
            return alone
        allowed = {node.key for node in self.candidates(settings)}
        public_ok = settings.get('once') or self._service.options()['allow_public']
        previous = [node for node in previous if node.key in allowed and (public_ok or node.source == 'personal')]
        if previous and not self.stopping and self.settings == settings:
            options = self.options(settings, port, previous)
            if options.two_paths and paths:
                options = replace(options, site_paths=tuple(f'{name}>{ident}' for name, ident in paths.items()))
            prev_nodes, options = self._with_country_exits(previous, settings, options)
            prev_nodes, options = self._with_pin_exits(prev_nodes, previous, settings, options)
            await self._reload(prev_nodes, options, check=lambda: check(restoring=True))
        raise UnblockError('no_working_node')

    def look_again(self):
        """Other servers may be allowed now. The next `tick` compares them, also when none answers at the moment."""
        self._seen = None

    async def _needs_country_renew(self):
        from . import rules as service_rules
        if self.session is None or self.holding or self.settings.get('without_server'):
            return False
        wishes = service_rules._wishes(self._service, self.settings)
        prev_extras = {key[1:] for item in (self.extras or {}).get('country_exits', ())
                       if (key := item.partition('>')[2]).startswith('!')}
        active = bool(wishes.get('site_countries')) and service_rules.site_countries_waits(self._service, wishes) is None
        if self.settings.get('two_paths') and active != bool((self.extras or {}).get('site_countries')):
            return True                     # A change of selector type needs a new pool and site checks.
        if not active:
            return bool(prev_extras)
        extra_nodes, _ = await blocking(service_rules.resolve_country_exits, self._service, wishes, self.live_main())
        new_extras = {node.key for node in extra_nodes}
        live_keys = {node.key for node in self._session_nodes()}
        return new_extras != prev_extras or not new_extras.issubset(live_keys)

    async def follow(self, given):
        """Give a changed choice of `service_rules` to the running session, also while no server answers.

        The servers stay and nothing is tested: a list must not wait for a search, and a program that may no longer
        go past the connection must not go on because a site has just failed.
        """
        if self.session is None or self.starting or self.stopping or self._turn.locked() or time.monotonic() < self._ask_again:
            return
        if await self._needs_country_renew():
            self.renew()
            return
        wanted = self._rule_changes(await blocking(given, self._service, self.settings))
        if wanted == self.extras:
            return
        async with self._turn:                  # A start can have come first, with settings of its own.
            if await self._needs_country_renew():
                self.renew()
                return
            wanted = self._rule_changes(await blocking(given, self._service, self.settings))
            if self.session is None or self.stopping or wanted == self.extras or self.session.state()['state'] in ('off', 'starting'):
                return
            try:
                await blocking(self.session.change, **wanted)
                self.extras = wanted
            except UnblockError as exc:
                self._ask_again = time.monotonic() + 30     # The old ones go on until then.
                code, reason = code_of(exc, 'rules')
                self._service.event(code, reason=reason)

    def steady(self):
        """Whether a connection works and nothing is being changed in it."""
        return (self.session is not None and not (self.starting or self.stopping or self._turn.locked())
                and self.session.state()['state'] == 'on')

    def captured(self, settings=None):
        """Whether a virtual network card takes the traffic of the whole computer."""
        return self.session is not None and self._whole(settings or self.settings)

    def bypass_port(self):
        return self._helper and self._helper[1]

    def _keys(self, settings):
        """Saved keys of the person. A stranger's server never takes over from a way without a server."""
        return frozenset(entry.node.key for entry, _ in self._service.entries()
                         if entry.enabled and entry.node.source == 'personal')

    # Steps on the loop

    async def _start(self, generation, settings):
        stopped = lambda: self.stopping or generation != self.generation
        async with self._turn:
            if stopped():
                return
            if self.session is not None and self.session.state()['state'] == 'off':
                await self._end()               # It has ended by itself, and `tick` has not seen that yet.
            first, before, held = self.session is None or self.holding, self.settings, self.holding
            card = self.captured()
            fallback = not first and before.get('without_server') and not settings.get('without_server')
            asks = False
            try:
                self._start_stopped = stopped
                if self.closes():               # First of all: from the press on nothing goes past, if that is the wish.
                    await self._obey(settings)
                first, before = self.session is None or self.holding, self.settings
                fallback = fallback and not first
                await self._service.guard.ready(settings, stopped)
                if stopped():
                    return
                port = await self._bypass(settings['use_desync'], settings.get('plain'), settings.get('stealth'))
                if stopped():
                    return
                nodes, options = await blocking(self.prepare, settings, port)
                if stopped():
                    return
                self._left, self.settings, self._why = before, settings, None
                self._used = frozenset(node.key for node in nodes) or self._keys(settings)
                self._tell_left_out(settings)
                sites, watch, self._opening = self._service.sites.wanted(settings), self._service.sites, first
                state, steps = None, self._order(nodes, settings) if nodes else [(nodes, settings)]
                if (asks := len(steps) > 1 and (settings.get('loyal') if first else self._owned())
                        and not self._service.guard.may()):
                    steps = steps[:1]           # Strangers do not replace an own server in silence.
                self.tried = frozenset()
                for nodes, now in steps:
                    if stopped():
                        break
                    last = now is steps[-1][1]
                    self._spare = now is not settings
                    try:
                        state = await self._connect(nodes, now, port, sites, stopped, first, held and card)
                    except UnblockError as exc:
                        if last or exc.code not in _NEXT or stopped():
                            raise
                        continue
                    if last or state['state'] != 'no_node' or stopped():
                        break
                if stopped():
                    if fallback:
                        self.settings = before      # The next step compares with what works now.
                    return
                if fallback and state['state'] != 'on':
                    # The new key does not work. The sites that open without a server stay open.
                    reason, self.settings = await self._reason(state), before
                    await self._reload(*await blocking(self.prepare, before, await self._bypass(True)))
                    raise reason
                if first and state['state'] != 'on':
                    raise await self._reason(state, constant=settings['strategy'] == 'manual' and not settings['chain']
                                             and bool(self._service.private.get('selected')))
                if first and sites and settings['chain'] and any((await watch.live(sites, self.session.port)).values()):
                    raise UnblockError('sites_not_open')    # Two servers can only be tried together.
                self._chose = False
                await self._pin(settings, first)
                self._opening = self.holding = False
                if generation != self.generation:
                    return
                # A new list of nodes must not ask again what the system or the person has refused.
                self.wants_system = settings['system_proxy'] and not settings['device'] and not self._refused
                await self._switch()
                if self.session is not None:
                    await self._carried(self.session.state())
                await self._service.connected(self.session.port)
                self.code = self.reason = None
                if self._owned() and not settings.get('ladder'):
                    self._service.guard.settled()
            except Exception as exc:
                if self.stopping:
                    return
                code, reason = code_of(exc, 'start')
                if first and not settings.get('ladder') and code in ('no_working_node', 'node_unavailable') and (
                        await self._service.truth.clock()):
                    reason = 'clock_wrong'
                gone = code in ('no_nodes', 'public_nodes_need_consent', 'node_unavailable')
                if first and asks and code in (*_NEXT, 'auth') and reason != 'clock_wrong' and (
                        generation == self.generation and await self._ask_first(steps[0][0], settings)):
                    code = None                 # The question on the page says it all.
                elif gone and self.closes() and not self._parted and (held or not first):
                    # A subscription without servers must not show the address, least of all while nobody looks. And a
                    # server of the person that is gone is asked about like one that is silent.
                    await self._close(settings, card)
                    self._used = frozenset(node.key for node in self.candidates(settings))
                    if self._service.guard.holds:
                        self._service.guard.helps()
                elif first:
                    if generation == self.generation or not self.holding:
                        await self._give_up(code, settings, held and card)      # Else a newer wish goes on with a closed internet.
                elif gone:
                    # _end publishes the stopped state before it returns.
                    if generation == self.generation:
                        self.code, self.reason = code, reason
                    await self._end()
                elif generation == self.generation:
                    self.settings = before          # A failed reload keeps the old ones.
                    if self._pinned and settings['strategy'] == 'manual' and self._service.private.get('selected'):
                        self._service.private.set(selected=self._pinned)
                if generation == self.generation and code:  # Otherwise the person has already asked for something else.
                    if not held or (code, reason) != (self.code, self.reason):
                        self._service.event(code, reason=reason)    # The same answer once a minute is no news.
                    self.code, self.reason = code, reason
                    if asks and code in _NEXT and not settings.get('ladder'):
                        self._service.guard.helps('sites' if self._service.guard.answers() else None)
            finally:
                self._start_stopped = None
                if generation == self.generation:
                    self.starting = self._opening = False
                    if self._chose and self.session is not None and not self.holding:
                        self._chose = False
                        self._service.loop.submit(self._choose())
                self._notify_state()

    async def _ask_first(self, nodes, settings):
        """The application comes back after a restart, and the own server is silent: the connection opens closed.

        It is then as it would be without the restart. The person is asked, and an answer of the server ends the
        question. False when even that is impossible.
        """
        guard = self._service.guard
        try:
            options = self.options(settings, self.bypass_port(), nodes)
            self._own = self._service.guard.holds = True
            if self.session is None:
                await self._open(nodes, options)
            elif self._empty:                   # Closed from the start. Now it can hear the own server come back.
                self.holding = False
                await self._reload(nodes, options)
            self.look()
            self.wants_system = settings['system_proxy'] and not settings['device'] and not self._refused
            await self._switch()
            await self._service.connected(self.session.port)
        except UnblockError:
            guard.holds = False
            return False
        answers = guard.answers()               # It does, and a needed site stays closed through it.
        self.code, self.reason = 'sites_not_open' if answers else None, None
        guard.helps('sites' if answers else None)
        return True

    async def wait(self, settings):
        """The same for the search, which has ended its own attempts."""
        async with self._turn:
            self.generation += 1
            self.starting, self.settings = False, dict(settings)
            nodes, _ = await blocking(self.prepare, settings, await self._bypass(settings['use_desync']))
            self._used = frozenset(node.key for node in nodes)
            if not await self._ask_first(nodes, settings):
                await self._end()

    async def _connect(self, nodes, settings, port, sites, stopped, first, shut=False):
        """Open a session with these nodes, or give them to the one that runs. Returns its state.

        `shut`: a card for the whole computer lets nothing through now, not even a test beside it.
        """
        options, chosen = self.options(settings, port, nodes), self._service.private.get('selected')
        if sites and nodes and not settings['chain'] and not settings.get('pairs'):
            nodes = await blocking(self._service.sites.choose, nodes, {
                **settings, 'ladder': True, 'needed': list(sites)} if shut else settings, options, stopped, first=first and not shut)
            if stopped():
                raise UnblockError('interrupted')
            if options.two_paths and not self._service.sites.checked_pair(nodes):
                # With a whole-device tunnel, the ladder may have only provisional candidates.
                options = replace(options, two_paths=False)
            elif options.two_paths and options.mode == 'all':
                options = replace(options, site_paths=self._service.sites.paths(nodes, settings['must_open']))
        elif self._spare and len(nodes) > _LIVE:
            nodes = await self._shorter(nodes, stopped)
            if stopped():
                raise UnblockError('interrupted')
        if self._spare and len(nodes) <= 40 and not settings.get('weak_link'):    # An own node that is back takes over within a minute.
            options = replace(options, interval=min(options.interval, 60))
        if settings['strategy'] == 'manual' and not settings['chain']:
            # The first answer opens the way, so nobody else may be there to give it.
            nodes = [node for node in nodes if chosen in (None, node.key[:16])]
            if not nodes:
                raise UnblockError('node_unavailable')      # Turned off, or gone with its subscription.
        main_nodes = nodes
        nodes, options = self._with_country_exits(nodes, settings, options)
        nodes, options = self._with_pin_exits(nodes, main_nodes, settings, options)
        if stopped():
            raise UnblockError('interrupted')
        running = self.session is not None and self.session.state()['state'] != 'off'
        return await (self._reload(nodes, options) if running else self._open(nodes, options))

    async def _shorter(self, nodes, stopped):
        """A session keeps only the working nodes of a long list. Here the own ones have to stay, to take over again."""
        from ..connection import controller
        own = [node for node in nodes if node.source == 'personal'][:_LIVE // 2]
        others = [node for node in nodes if node.source != 'personal']
        if not self.captured():                 # Inside a whole-computer VPN a test would measure that VPN.
            url = {'url': self._service.extra['test_url']} if 'test_url' in self._service.extra else {}
            if self.settings.get('weak_link'):
                url['timeout'] = 12.0
            await blocking(self._service.shield.met.ask, others)
            rows = await blocking(controller.check, self._service.data, others, want=20, cancelled=stopped, **url)
            others = [row.node for row in controller.rank(rows) if row.ok] or others
        return [*own, *others][:_LIVE]

    async def _proven(self, nodes, options, *, cached_address=False):
        """The one gate to a session: with a promise to hide the address nobody passes who has not shown his exit."""
        generation = self.generation
        cancelled = getattr(self, '_start_stopped', None) or (lambda: self.stopping or generation != self.generation)
        return await self._service.exits.proven(nodes, self.settings, options, cancelled, cached_address=cached_address)

    async def _met(self, nodes):
        """The session asks all of these from here, so a stranger among them knows this address now. Of a pair only the
        first server is asked, and `service_shield` has noted that itself.
        """
        if not self.settings.get('pairs'):
            await blocking(self._service.shield.met.ask, nodes)

    async def note(self, rows):
        """Keep the results of the session for the list. The servers of a pair were asked one through the other, and that
        says little about each of them.
        """
        if not self.settings.get('pairs'):
            await blocking(self._service.remember, rows)

    @property
    def door(self):
        """The login for questions of our own through the connection, or None. While a pair is being proved only this one
        gets in: the programs of this computer are sent to our port already, and there they wait.
        """
        return self.settings.get('proving') and (self.settings['proving'],) * 2

    def through(self):
        """The connection as a proxy for such a question."""
        account = ':'.join(self.door) + '@' if self.door else ''
        return f'http://{account}127.0.0.1:{self.session.port}'

    async def prove(self):
        """Another pair has its turn, or this one another network. Nobody gets in but the proof. False when none answers."""
        async with self._turn:
            if self.session is None or self.stopping or not self.settings.get('pairs'):
                return False
            if not self.door:
                self.settings = {**self.settings, 'proving': f'proof-{secrets.token_hex(12)}'}
                await blocking(partial(self.session.change, proving=self.settings['proving']))
        await self.wait_state(lambda: self.session is None or self.stopping or self.session.state()['state'] == 'on', 10.0)
        return self.session is not None and not self.stopping and self.session.state()['state'] == 'on'

    async def let_in(self):
        """The pair has proved itself. From now on every program gets in."""
        async with self._turn:
            if self.session is not None and not self.stopping and self.settings.get('proving'):
                await blocking(partial(self.session.change, proving=''))
                self.settings = {**self.settings, 'proving': None}

    async def _open(self, nodes, options):
        check = getattr(self, '_start_stopped', None) or (lambda: self.stopping)
        if check():
            raise UnblockError('interrupted')
        nodes = await self._proven(nodes, options)
        if check():
            raise UnblockError('interrupted')
        await self._met(nodes)
        if check():
            raise UnblockError('interrupted')
        session = self._service.session(self.settings)
        session.rule = self._service.promise
        session.kill_switch = self._card_closes()
        self.session, self.extras, self._card = session, _extras(options), None
        if check():
            raise UnblockError('interrupted')
        self._service.wake()                    # The watch may have fallen asleep while there was no session.
        state = await blocking(session.start, nodes, options)
        if check():
            await blocking(session.stop)
            raise UnblockError('interrupted')
        self._card = options if options.tun else None
        self._notify_state()
        return state

    async def _reload(self, nodes, options, *, check=None):
        stopped = getattr(self, '_start_stopped', None)
        if check is not None:
            check()
        if stopped is not None and stopped():
            raise UnblockError('interrupted')
        nodes = await self._proven(nodes, options, cached_address=check is not None)
        await self._met(nodes)
        if check is not None:
            check()
        if stopped is not None and stopped():
            raise UnblockError('interrupted')
        system, public = self._system, any(node.source != 'personal' for node in nodes)
        if system is not None and system.personal and public:
            system.agree()                      # It was turned on for the owner's nodes only.
        self.extras, self.session.kill_switch = _extras(options), self._card_closes()
        if (self._card is not None and not options.tun and self.closes() and not self._refused
                and not self._service.extra.get('gateway')):     # Its wall stands without the card too.
            # Before the card goes, or for a moment everything would go directly. Who carries the traffic until now may be a
            # stranger without a yes, and to him the programs are not sent for a moment either.
            with suppress(UnblockError):
                await blocking(self.session.reload, [CLOSED], self._card)
                await blocking(self.session.part_port)
            self.wants_system = True
            await self._switch()
        if stopped is not None and stopped():
            raise UnblockError('interrupted')
        state = await blocking(self.session.reload, nodes, options, finish=self._may_finish())
        self._card = options if options.tun else None       # A refused card is none.
        self._notify_state()
        return state

    def _may_finish(self):
        """Whether open pages may end on the servers that the search leaves, unless they are no longer wanted."""
        now, before = self.settings, self._left
        return bool(now.get('ladder') and before) and (before['hide_address'] or not now['hide_address']) and (
            not before['allow_public'] or self._service.options()['allow_public'])

    async def _reason(self, state, constant=False):
        """The error of a start that found nothing. A short list is asked once more for the exact reasons."""
        if state['state'] == 'offline':
            return UnblockError('offline')
        if state['state'] == 'restarting':
            return UnblockError('core_crashed')
        code = await self._ask() if len(state['nodes']) <= 10 else None
        # A server that answers and refuses: the network is fine and another key is needed.
        return UnblockError('auth') if code == 'auth' else Reported(
            'node_unavailable' if constant else 'no_working_node', code)

    async def _ask(self):
        """The common reason of all nodes, or None when they differ."""
        rows = ()
        if self.session is not None:
            with suppress(UnblockError):
                rows = await blocking(self.session.test)
                if not self.captured():         # Else the question would go through the very connection that failed.
                    from .proxies import explain
                    rows = await explain(self._service, rows, lambda: self.stopping)
                await self.note(rows)
        codes = {row.code for row in rows}
        return codes.pop() if len(codes) == 1 else None

    async def _explain(self):
        self._why = await self._ask() or ''

    async def _pin(self, settings, first=False):
        """Apply the person's choice of a node to the session."""
        session, chosen = self.session, self._service.private.get('selected')
        if session is None or settings['chain'] or settings.get('without_server'):
            return
        if settings.get('shield', 'one') != 'one':
            chosen = None                       # A server chosen for the usual level would be one instead of two or of Tor.
        state, self._pinned = session.state(), chosen
        if chosen is None:
            if state['selected'] != 'auto':
                await blocking(session.select, None)
            return
        row = next((row for row in state['nodes'] if row['id'] == chosen), None)
        if row is None and settings['strategy'] == 'manual' and not first:
            return                              # `select` has begun a session for it.
        if row is None:
            node = next((node for node in self._service.usable(settings['allow_public'], country='')
                         if node.key[:16] == chosen and self._fits(node, settings)), None)
            if node is None:
                return self._service.private.forget('selected')
            if settings.get('strict_network'):
                from .rules import web_like
                if not web_like(node):
                    return
            if settings.get('game_mode'):
                from . import game as service_game
                if not service_game.suitable(self._service, node):
                    return
            # A long list was shortened to its working nodes, or a stranger was chosen while own nodes work.
            # Continue with those and the chosen one.
            kept = {row['id'] for row in state['nodes'][:_LIVE - 1]}
            nodes = [node, *(item for item in self._service.usable(settings['allow_public'], country='')
                              if item.key[:16] in kept)]
            options = self.options(settings, self._helper and self._helper[1], nodes)
            if self._service.sites.wanted(settings):
                try:
                    await blocking(self._service.sites.choose, [node], settings, options, lambda: self.stopping, first=False)
                except UnblockError:
                    return await self._unavailable(node.name)     # It does not open the sites the person needs.
            try:
                await self._reload(nodes, options)
            except UnblockError as exc:
                if exc.code not in ('address_visible', 'address_unknown'):
                    raise
                return await self._unavailable(node.name)
            row = next((row for row in session.state()['nodes'] if row['id'] == chosen), None)
        # The first answer of any node opens the way. The chosen one has to give its own before "connected" is said.
        constant = settings['strategy'] == 'manual'
        if row is None or row['code'] == 'not_checked' or not (first or constant) and row['code'] is not None:
            row = await self._measure(chosen) or row
        if row is None or row['code'] is not None:
            if constant and first:
                raise UnblockError('node_unavailable')
            if not constant:                    # A dead choice must not break an automatic connection.
                return await self._unavailable(row and row['name'])
        if session.state()['selected'] != chosen:
            await blocking(session.select, chosen)

    async def _measure(self, ident):
        """A new result of one node of the session, or None when it cannot be asked now."""
        with suppress(UnblockError):
            for row in await blocking(self.session.test, [ident]):
                await self.note([row])
        return next((row for row in self.session.state()['nodes'] if row['id'] == ident), None)

    async def _unavailable(self, name):
        """The chosen server does not work, and the automatic choice goes on. The person is told."""
        self._service.private.forget('selected')
        self._pinned = None
        if self.session.state()['selected'] != 'auto':
            await blocking(self.session.select, None)
        self._service.event('node_unavailable', name)

    async def _bypass(self, wanted, plain=False, trial=None):
        """The local helper that opens sites without a server. It lives as long as the session.

        `plain` sends everything unchanged: the names are still asked over encrypted DNS.
        """
        if wanted and self._helper is None:
            from ..ways import desync
            if trial and trial[1] == 'records':
                from ..diagnosis.stealth import Bridge
                proxy = Bridge(self._service.data, self._service.find(trial[0]))
            else:
                proxy = desync.Proxy(None if plain else self._service.strategy())
            try:
                self._helper = proxy, await proxy.start()
            except BaseException:
                await proxy.close()
                raise
        return self._helper[1] if wanted else None

    async def _switch(self):
        """Point the operating system at the port or give back its settings, as the person asked."""
        system = self._system
        if self.wants_system:
            try:
                self._system = system = system or self.session.system_proxy(self._service.manager)
                status = system.status()
                if status['state'] in ('active', 'starting'):
                    await blocking(system.choices, True)
                    return
                if status['state'] == 'off' and not status['available']:
                    # Another part of the application may be using the proxy settings now.
                    raise UnblockError(status['code'] or 'system_proxy_unsupported')
                if status['state'] == 'recovery':
                    # The record of an earlier connection would refuse this one and every later one.
                    await self._service.give_back(quiet=True)
                    if system.status()['state'] == 'recovery':
                        if not self._service.marks.get('system_proxy'):
                            self._service.marks.set(system_proxy=self.session.port)
                        raise UnblockError('recovery_pending')
                self._retry = time.monotonic() + 5
                self._service.marks.set(system_proxy=self.session.port)
                # The yes of the person, and not what this one step of the search uses: with a promise of "only my own"
                # the settings would have to go back for a moment when somebody else takes over.
                agreed = self.settings['allow_public'] or self._service.auto.wishes('allow_public')
                await blocking(system.enable, confirmed=True, allow_public=bool(agreed))
            except Exception as exc:
                # The local port goes on working, and the page tells how to use it.
                code, reason = code_of(exc, 'system_proxy')
                if (reason or code) in ('gateway_unavailable', 'gateway_changed', 'not_running', 'public_nodes_need_consent'):
                    self._retry = 0.0           # The session has just closed or opened, and nobody has refused anything.
                    return
                self.wants_system, self._refused = False, True
                if not self.stopping:       # A stop also ends an attempt that is still in progress.
                    self._service.event('system_proxy_failed', reason=reason or code)
                await self._settled(told=True)
        elif system is not None and system.status()['state'] not in ('off', 'recovery'):
            await blocking(system.disable)
            await self._settled()

    async def take_over(self):
        """The core of the program before the update goes on here, but that program has returned the settings of the system.

        Without this the page said "connected" while every browser that follows the system went past the connection.
        """
        if not self.adopted:
            return
        async with self._turn:
            self.adopted = False
            if self.session is not None and not self.stopping and self._system is None:
                self.wants_system = self.settings['system_proxy'] and not self.settings['device'] and not self._refused
                await self._switch()
                self._notify_state()

    async def _settled(self, told=False):
        """Forget the note about the system settings, or keep it for `recover` if something of ours is left."""
        from proxy_workbench.network.system_proxy import ProxyError
        system, marks = self._system, self._service.marks
        if system is None:
            return                          # The note, if there is one, belongs to an earlier connection.
        if system.status()['state'] == 'stopping':      # The system still waits for a password.
            if not told:
                self._service.event('system_proxy_failed', reason='recovery_pending')
            self._late = asyncio.ensure_future(self._answered(system))
            return
        if self._earlier(system):
            return                          # The note belongs to it, and nothing has changed since.
        if system.status()['state'] == 'recovery':
            code = system.status()['code']
            with suppress(ProxyError, OSError):
                await blocking(system._manager.release, port=marks.get('system_proxy'))
            if system.status()['state'] == 'recovery':
                if not told and code and code not in _FOREIGN:
                    self._service.event('system_proxy_failed', reason=code)
                return
        marks.forget('system_proxy')

    async def _answered(self, system):
        """Forget the note when the settings come back after all. A new switch has a note of its own."""
        while (state := system.status()['state']) == 'stopping':
            await asyncio.sleep(self._service.tick)
        # After a refusal at the start there is an error, and nothing was changed.
        if state in ('off', 'error') and not self._earlier(system) and self._system in (None, system):
            self._service.marks.forget('system_proxy')

    @staticmethod
    def _earlier(system):
        """Whether another switch of ours still waits for a password."""
        return system.status().get('holder') == system._manager.owner

    def unsettled(self):
        """Whether no live switch owns the note about the system settings."""
        return self._system is None or self._system.status()['state'] == 'recovery'

    async def _carried(self, state):
        """A stranger seeing both the address and a site cannot be a second hop later."""
        current = state['current']
        if not current or self.settings.get('pairs') or self.settings['chain']:
            return False
        carriers = {current['id']} if current['source'] != 'personal' else set()
        if self.settings.get('two_paths'):
            paths = set(self._service.sites.active_paths().values())
            carriers.update(row['id'] for row in state['nodes'] if row['id'] in paths and row['source'] != 'personal')
        opts = getattr(self.session, 'loaded', None) or getattr(self.session, 'options', None)
        if opts is not None and (getattr(opts, 'country_exits', ()) or getattr(opts, 'pin_exits', ())):
            exit_ids = {item.partition('>')[2].lstrip('!')[:16]
                        for item in (*getattr(opts, 'country_exits', ()), *getattr(opts, 'pin_exits', ()))}
            carriers.update(row['id'] for row in state['nodes'] if row['id'] in exit_ids and row['source'] != 'personal')
        if not carriers:
            return False                        # A personal server leaves the last stranger unchanged.
        new = carriers - self._alone
        self._alone = frozenset(carriers)
        for ident in new:
            await blocking(self._service.shield.carried, ident)
        return bool(new)

    async def tick(self):
        """Once a second: changes made by another process, and the system proxy after an outage."""
        if self._turn.locked() or self.stopping:
            return
        if self.holding and self._service.promise.disconnected and not (self.starting or self._service.auto.running):
            await self.give_up()                # Given up while it was being closed. Nothing stays closed for nobody.
        if self.closes() and (self.session is None or self.settings.get('without_server') or not self._led()):
            await self.obey()
        if self.session is None:
            return
        self._owned()
        entries = await blocking(self._service.entries)
        if self.session is None or self._turn.locked():
            return
        state = self.session.state()            # Read after the wait: the person may have chosen another server in it.
        if state['state'] == 'off' and not self.starting:
            return await self._ended(state.get('code'))
        if self._service.pause.active:
            return                              # The servers rest. What has died meanwhile is told after the pause.
        if state['state'] == 'on' and await self._carried(state):
            if self.session is None or self._turn.locked():
                return
            state = self.session.state()
        strangers = (
            self.settings.get('only') in ('double', 'sealed') and not self._service.options()['allow_public']
            or self.settings.get('only') == 'sealed' and not self._service.options()['use_warp']
        )
        if (strangers or entries is not self._seen) and not self._awaited and not self._service.auto.running:
            self._seen = entries                # A held session of the person goes on with a server that has come.
            nodes = self.candidates(self._asked if self.holding else self.settings)
            if self.settings.get('without_server') or self.settings.get('only') in ('double', 'sealed'):
                if self.renew():
                    return
            elif state['state'] != 'off' and {node.key for node in nodes} != self._used:
                keys = frozenset(node.key for node in nodes)
                live = self.live_main() if (state['state'] == 'on' and self.settings.get('ladder')
                                            and self.settings.get('only') == 'public') else ()
                if live and {node.key for node in live} <= keys:
                    self._used = keys
                else:
                    return self.renew()
        if state['state'] == 'on':
            self._why = None
        elif self.holding:
            if not (self._awaited or self.starting) and self._used and time.monotonic() >= self._later:
                self.renew()
            return                              # Nobody is there to ask. The search brings the first server.
        elif (state['state'] == 'no_node' and not self._spare and not self.starting and not self.settings.get('without_server')
              and not self.settings.get('ladder') and not self.settings.get('game_mode')
              and len(self._order(self.candidates(self.settings), self.settings)) > 1):
            if not self._service.guard.helps('address' if self.code in ('address_visible', 'address_unknown') else None):
                return                          # The person is asked first, and nothing goes out meanwhile.
            self._spare = True                  # The last own node has died. Strangers help until one is back.
            self.renew()
            return
        elif (state['state'] == 'no_node' and self._why is None and len(state['nodes']) <= 10
              and (self._asking is None or self._asking.done())):
            self._asking = asyncio.ensure_future(self._explain())
        if self._pinned and state['selected'] == 'auto' and self.settings['strategy'] != 'manual':
            # The chosen node died and the session went back to the automatic choice.
            self._pinned = None
            self._service.private.forget('selected')
        if not self.wants_system or self._system is None or time.monotonic() < self._retry:
            return
        # The switch hands the settings back when no node works. Ask again after that.
        status = self._system.status()
        if status['state'] in ('active', 'starting', 'stopping') or state['state'] != 'on':
            return
        if status['code'] not in ('', 'gateway_unavailable', 'gateway_changed'):
            # A change by somebody else is a decision, and a failure would only repeat itself.
            self.wants_system, self._refused = False, True
            foreign = status['code'] in _FOREIGN
            self._service.event('system_proxy_changed' if foreign else 'system_proxy_failed', reason=status['code'])
            async with self._turn:
                await self._settled(told=True)
            return
        async with self._turn:
            if self.session is not None and self.wants_system:
                await self._switch()

    async def _ended(self, code):
        """The session is over without a request: the administrator's process of the VPN card is gone.

        Another one needs a question of the system, and that has to be an answer to the person. So the search for
        another way ends here too. By the rule of `service_promise` the browser at least may stay closed.
        """
        session = self.session
        await self._service.auto.leave()
        async with self._turn:
            if self.session is session and not self.starting:
                await self._end()
                self.code, self.reason = code, None

    async def stop(self):
        self.generation += 1
        self.starting, self.stopping, self.code, self.reason = False, True, None, None
        try:
            if (session := self.session) is not None:
                await self.note(session.state()['nodes'])
                await blocking(session.stop)            # Also ends a start that is still in progress.
            async with self._turn:
                await self._end()
        finally:
            self.stopping = False

    async def _end(self):
        """The connection is over. Whether the settings of the computer go back is a question of the rule."""
        settings = (self.holding and self._asked) or self._wanted or self._service.options()
        if not self.stopping and self.closes() and self._leads(settings):
            return await self._stay(settings)
        await self._drop()

    async def _drop(self):
        session, helper = self.session, self._helper
        self.wants_system = False
        self._service._keep_way(None)
        if session is not None:
            await blocking(session.stop)
            await self._settled()
            if self._service.options()['strategy'] != 'manual':
                self._service.private.forget('selected')
        self.session = self._helper = self._system = self._pinned = None
        self._alone = frozenset()
        self._left_out, self._spare, self._opening, self._own = frozenset(), False, False, False
        self.holding, self._asked = False, {}
        self._service.truth.partly = False
        self._service.truth.forget()            # The next connection is measured anew, also through the same server.
        self._service.game.over()
        self._service.auto.unmeasured()
        if self._service._lists is not None:
            self._service._lists._found.clear()
        if helper is not None:
            await helper[0].close()
        await self._service.connected(None)
        self._notify_state()

    # What the interface shows

    def view(self):
        session = self.session
        row = session.state() if session is not None else None
        if self._service.pause.active and not (self.stopping or self.starting):
            phase = 'paused'                    # Also after a restart, when there is no session yet.
        elif row is None or row['state'] == 'off' and not self.stopping:
            looking = self._service.auto.running
            phase = 'checking' if looking or self.starting and self._service.sites.busy else (
                'starting' if self.starting else 'stopped')
        elif self.holding:
            phase = 'checking' if self.starting or self._service.auto.running else 'blocked'
        elif row['state'] == 'starting' or self._opening or self.starting and row['state'] in ('no_node', 'offline'):
            phase = 'checking' if row['nodes'] else 'starting'
        elif row['code'] == 'exit_unproven' and self.code is None and (self._service.exits.proving() or self._service.auto._unproved()):
            phase = 'checking'              # A moment: what sites see behind this server in this network.
        else:
            phase = _PHASES.get(row['state']) or ('blocked' if self._service.guard.closed(session) else 'reconnecting')
        if phase == 'connected' and row.get('silent'):
            phase = 'reconnecting'              # Pages meet nothing now, and the other servers are being asked.
        running, on = phase != 'stopped', phase == 'connected'
        settings = self.settings if running and (session is not None or phase != 'paused') else self._service.options()
        current, traffic = row and row['current'], row['traffic'] if row else {}
        system = self._system.status() if self._system is not None else dict(state='off', code='')
        # Until the settings are back, and after a failed return, the computer is on our port. A record without
        # a code is not of this connection.
        ours = system['state'] in ('active', 'stopping') or (
            system['state'] == 'recovery' and system['code'] not in ('', *_FOREIGN))
        # The system may be asking for a password now. That is neither a success nor a refusal.
        if not ours and running and (system['state'] == 'starting' or self.starting and not self._refused
                                     and settings['system_proxy']):
            ours = None
        tool = current and next((name for name, item in list(self._service.tools.items())
                                 if item.node is not None and item.node.key[:16] == current['id']), None)
        way = 'without_server' if settings.get('without_server') else settings['only'] if settings.get('only') in ('double', 'sealed') else (
            'chain') if settings['chain'] else current and (
            'public' if current['source'] == 'public' else 'key')
        # What a browser of this computer meets now. Without our proxy settings it goes past the connection.
        captured = ours or running and self.captured(settings) and not self._card_waits(row)
        if not ours and captured and row and row['state'] == 'restarting':
            # Between two cores only the kill switch holds the computer, and it lets the bypass through.
            captured = self._service.guard.closed(session) and not (settings['use_desync'] and settings['mode'] == 'blocked')
        sites = 'direct' if not captured or phase == 'paused' or row and row.get('direct') else 'connection' if on else 'closed'
        return dict(
            running=running, phase=phase, mode=settings['mode'], strategy=settings['strategy'],
            weak_link=bool(running and settings.get('weak_link')), two_paths=bool(on and row.get('two_paths')),
            game_mode=bool(running and settings.get('game_mode')),
            strict_network=bool(running and settings.get('strict_network') and settings.get('shield') == 'one'
                                and not settings.get('chain')),
            code=self.code or ('auth' if running and not on and self._why == 'auth' else None),
            reason=self.reason or (self._why or None if running and not on and str(self._why).startswith('proxy_') else None),
            way=way if on else None, sites=sites,
            address_hidden=self._hidden(settings, way, current) if on else None,
            checks=self._service.sites.rows(), device=on and settings['device'],
            domains=list(settings['domains']), direct_domains=list(settings['direct_domains']),
            current=dict(id=current['id'], name=current['name'], latency_ms=current['delay'], tool=tool,
                         source=current['source'],
                         identity=self._identity(settings, current, tool)) if current else None,
            port=session.port if running and session is not None else None,
            system_proxy=ours, system_proxy_wanted=running and self.wants_system,
            system_proxy_holder=system.get('holder'), kill_switch=self._keeps(settings, running),
            up=traffic.get('up_total', 0), down=traffic.get('down_total', 0),
            since=int(row['started_at']) if running and row and row['started_at'] else None,
            stopping=self.stopping, selected=self._service.private.get('selected'))

    @staticmethod
    def _card_waits(row):
        """Whether the card of the whole computer is still to come: the system asks for a password, or starts it."""
        return bool(row) and row['state'] == 'starting' and row.get('device', 'on') != 'on'

    def _identity(self, settings, current, tool):
        """Link identity quality to the active server: 'checked', 'unverified', 'plain' or None."""
        from ..nodes.profile import transport_quality
        if settings.get('without_server') or tool is not None:
            return None
        with suppress(UnblockError):
            if settings.get('pairs'):
                pair = self._service.shield.current()
                return transport_quality(pair.first.node) if pair is not None else None
            return transport_quality(self._service.find(current['id']))
        return None

    def _keeps(self, settings, running):
        now = self._service.promise.options()
        return bool(settings['kill_switch'] if not running else now['kill_switch'] or hidden(now) or self._card_closes())

    def _hidden(self, settings, way, current):
        """Whether sites see another address behind this connection: True, False, or None when it is not known."""
        if settings.get('without_server') or settings['mode'] == 'blocked' or self.extras and self.extras['mode'] == 'blocked':
            return False                            # All sites, or all that are not listed, are opened directly.
        if way is None or current is None:
            return None
        measured = self._service.auto.hidden(current['id'])     # Whatever nobody has measured is not said.
        return self._service.exits.hidden(settings, current['id']) if measured is None else measured

    def presumed(self):
        """Whether another address may be expected: measured, or by the place of the server. Only for a decision."""
        view = self.view()
        if view['phase'] != 'connected':
            return None
        if view['address_hidden'] is not None or view['current'] is None:
            return view['address_hidden']
        if self.settings.get('pairs'):
            return None                         # Two servers have promised more than one, so only a measurement counts.
        if view['current']['tool']:
            return True
        current = view['current']
        from ..nodes import public_nodes
        with suppress(UnblockError):
            node = self._service.find(current['id'])
            # A server inside this network has its address, and Cloudflare may tell its own sites who uses WARP.
            return True if public_nodes.public_host(node.server) and not is_warp(node) else None
        return None

    def health(self):
        """The latest result of each node of the session, by id."""
        rows = self.session.state()['nodes'] if self.session is not None else ()
        return {row['id']: row for row in rows if row['code'] != 'not_checked'}
