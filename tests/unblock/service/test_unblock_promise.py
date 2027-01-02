"""One sentence, and random sequences of everything that can happen around it.

    While "always hide my address", a stronger level or "stay offline" is saved as on and the person has not disconnected,
    nothing leads directly, and nothing through a server that is not proved to show another address.

A pause that he has agreed to is the one exception, and it ends with its minutes, with a press and with a new wish.
The sequences are played on the imitated computer of `test_unblock_service`. `World` knows the truth by itself: what the
settings of the system point at, what the session lets through, and what sites really see behind each server. It never
asks the application what it believes. The sentence is checked after every step, and at every moment in which the system
settings change or a session chooses a server. A failing sequence is made shorter before it is printed. Repeat one with

    python -m tests.unblock.service.test_unblock_promise 'hide on; press; dies; cancel'
"""
import asyncio
from contextlib import suppress
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import traceback
import unittest
from unittest import mock

from proxy_workbench.unblock.service import (
    auto as service_auto, connection as service_connection, files as service_files, moving as service_moving,
    shield as service_shield, wake as service_wake,
)
from tests.unblock.service import (
    test_unblock_auto as auto_base, test_unblock_service as base, test_unblock_shield as shield,
)
from tests.unblock.service.test_unblock_service import link

#: Sequences, and how many processes play them. Seeds are the numbers from 0 on, so every run plays the same.
MANY, WORKERS = int(os.environ.get('PWB_SEQUENCES', 2400)), int(os.environ.get('PWB_SEQUENCE_WORKERS', 12))
#: Every pause of the application is this much shorter. Its order stays the same.
FASTER = 25.0

#: A step and how often it comes. The last ones are the wishes: they come more often, because everything is about them.
STEPS = {
    'press': 7, 'by hand': 5, 'bare': 5, 'country NL': 2, 'country FI': 2, 'other': 1, 'cancel': 5, 'stop': 3,
    'dies': 6, 'all die': 3, 'live again': 5, 'shows home': 4, 'says nothing': 2, 'speaks again': 2,
    'key Good': 4, 'key Home': 4, 'key Mute': 2, 'key gone': 2, 'lists empty': 1, 'lists full': 2,
    'file': 3, 'restart': 6, 'network': 4, 'hotspot': 2, 'time': 5, 'component gone': 3, 'component back': 3, 'crash': 2,
    'card': 2, 'card gone': 2, 'once hide': 3, 'once stay': 2, 'chain': 2, 'answer yes': 1, 'local proxy': 2,
    'rest': 2, 'rest agreed': 5, 'rest over': 5, 'back now': 2, 'previous': 1,
    'exceptions': 1, 'everything': 1, 'yes to strangers': 2, 'no strangers': 2,
    'hide on': 9, 'hide off': 4, 'stay on': 7, 'stay off': 3, 'level two': 4, 'level tor': 2, 'level one': 4}
#: What the reviewers and the owner of the rule have found by hand. These are played first, whole and as they are.
KNOWN = (
    'bare; hide on; bare', 'bare; stay on; bare', 'bare; hide on; restart', 'bare; stay on; restart', 'bare; hide on; restart; time',
    'bare; stay on; hide on; key Home', 'bare; hide on; stay on; hide off; key Good; dies', 'bare; hide on; key Good; dies; time',
    'yes to strangers; country NL; !country FI; hide on; time', 'yes to strangers; country NL; !country FI; stay on; cancel',
    'yes to strangers; country NL; !country FI; !hide on; dies; time', 'yes to strangers; country NL; !country FI; !stay on; dies; cancel',
    'hide on; yes to strangers; country NL; !country FI; dies; cancel', 'yes to strangers; press; hide on; dies; time; time',
    'hide on; press; component gone; time', 'hide on; press; crash; time', 'hide on; press; component gone; restart',
    'level two; press; component gone; time', 'key Good; by hand; hide on; network; time', 'key Home; by hand; hide on',
    'key Home; hide on; by hand', 'key Good; by hand; hide on; hotspot', 'key Good; by hand; shows home; hide on',
    'key Good; by hand; file; restart', 'yes to strangers; press; level two; cancel; dies; time', 'key Good; stay on; by hand; key gone',
    'key Good; exceptions; by hand; hide on; hide off', 'yes to strangers; press; no strangers; hide on; time',
    'hide on; yes to strangers; !press; cancel', '!press; hide on; stop', 'hide on; press; stop; hide off; hide on',
    'key Good; hide on; by hand; live again; says nothing; hotspot; time', 'level tor; press; dies; restart',
    'key Good; hide on; card; card gone; time', 'key Good; stay on; card; dies; network', 'local proxy; hide on',
    'key Home; by hand; once hide', 'bare; hide on; bare; key Home', 'hide on; yes to strangers; country NL; !country FI; all die; cancel; time',
    'yes to strangers; country NL; !country FI; hide on; dies; time', 'level two; press; hide on; lists empty; restart',
    'yes to strangers; card; hide on; !no strangers; once hide', 'no strangers; level one; !by hand; hotspot; key Good; hide on',
    'level two; !by hand; !cancel; !restart; key Good; speaks again; stay on; key Good',
    'key Home; country NL; live again; card gone; cancel; !stay on; key gone',
    'local proxy; !press; hotspot; !file; !hide on; shows home; crash', 'bare; by hand; stop; !hide on; level two; !hide on',
    'yes to strangers; stop; hide on; card; says nothing; shows home; !other; country NL; network',
    'hide on; key Good; by hand; rest; dies', 'hide on; key Good; by hand; rest agreed; dies; rest over; time',
    'key Good; by hand; rest; hide on; dies', 'key Good; stay on; by hand; rest agreed; hide on; network',
    'hide on; key Good; by hand; rest agreed; restart; rest over', 'hide on; key Good; by hand; rest agreed; hotspot; shows home; rest over',
    'level two; press; rest agreed; network; rest over; time', 'hide on; key Good; card; rest agreed; card gone; rest over',
    'hide on; key Good; by hand; rest agreed; crash; back now', 'hide on; yes to strangers; press; rest agreed; !country NL; dies; rest over',
    'hide on; key Good; key Home; by hand; other; !previous; rest agreed; all die; rest over; time',
    'key Home; once hide; dies; time', 'hide on; pressed over', 'yes to strangers; stay on; !card; hide on; lists empty; hide off', 'stay on; pressed over; lists full', 'key Good; once stay; dies; key gone', 'key Good; key Home; hide on; chain')


class World(shield.Levels):
    """One computer with everything that can happen to it."""

    def runTest(self):
        pass

    def setUp(self):
        super().setUp()
        self.trouble, self.now, self.firm, self.asking = [], 'the beginning', False, threading.local()
        self.resting, self.skew = None, 0.0     # The wishes that he had when he agreed to a pause, and the clock of the computer.
        self.enterContext(mock.patch.object(service_shield.Search, 'run', self.pairs_now()))
        self.others = [node for node in self.lists if node.name.startswith('Listed')]      # Of them the pairs are made.
        self.lists = [auto_base.stranger('🇳🇱 One', 444), auto_base.stranger('🇳🇱 Home', 445), auto_base.stranger('🇫🇮 Far', 446),
                      *self.others]
        self.ports_of_tor = self.tor()
        self.enterContext(mock.patch.object(service_auto, 'LEARN', (0, .1, .2)))
        self.place, self.turn = ['cafe 0'], 0
        self.exits.update({None: '192.0.2.50', '🇳🇱 Home': '192.0.2.50', 'Home': '192.0.2.50', 'Mute': None, 'Good': '198.51.100.44',
                           '🇳🇱 One': self.seen('198.51.100.41', 'NL'), '🇫🇮 Far': self.seen('198.51.100.43', 'FI')})
        self.exits.update({f'Tor {9000 + number}': self.seen('198.18.9.9', 'SE') for number in range(40)})
        self.honest = dict(self.exits)                      # What everybody shows as long as nothing has happened.
        self.everybody = {'🇳🇱 One', '🇳🇱 Home', '🇫🇮 Far', 'Home', 'Mute', 'Good', 'Second', 'Fourth',
                          *(f'Tor {9000 + number}' for number in range(40))}
        self.opens |= self.everybody
        self.opens -= {'Public'}
        def install(service, job):                          # Nothing is downloaded here.
            if not base.Session.component:
                raise service_shield.UnblockError('core_download_failed')
        self.enterContext(mock.patch.object(service_files, 'install_core', install))
        real = service_auto.exit_address

        async def exit_address(proxy=None):                 # With a card a question without any proxy goes through the server.
            session = self.sessions[-1] if self.sessions else None
            if proxy is None and session is not None and session.phase == 'on' and session.options.tun and session.now:
                proxy = 'the card'
            return await real(proxy)
        self.enterContext(mock.patch.object(service_auto, 'exit_address', exit_address))
        self.addCleanup(setattr, base.Session, 'component', True)
        base.Session.component = True
        world, settle, tick = self, base.Session.settle, service_connection.Connection.tick
        self.ticks = 0

        async def ticked(connection):
            await tick(connection)
            world.ticks += 1
        self.enterContext(mock.patch.object(service_connection.Connection, 'tick', ticked))

        def settled(session):
            # The sessions of the other tests take the first node that answers. A chain works as a whole, and sites see
            # its last link.
            chain = [item[:16] for item in getattr(session.options, 'chain', ())]
            session.nodes = tuple(sorted(session.nodes, key=lambda node: node.key[:16] not in chain[-1:]))
            if chain and session.nodes and not session.alive.issuperset(node.name for node in session.nodes):
                session.phase, session.now, session.code = 'no_node', None, None
            else:
                settle(session)
            world.look('a session has chosen')
        self.enterContext(mock.patch.object(base.Session, 'settle', settled))
        exchange = self.adapter.compare_exchange

        def exchanged(expected, replacement):
            done = exchange(expected, replacement)
            self.look('the settings of the system have changed')
            return done
        self.adapter.compare_exchange = exchanged
        self.fresh(self.service)
        self.ok('save_options', system_proxy=True)

    def pairs_now(self):
        def run(search, firsts, seconds, want=4):
            # These pairs are strangers, so they are there only for somebody who has said yes to strangers.
            found = [pair for pair in self.pairs if not search.shield.away(pair.second.node) and pair.second.node.name in self.opens
                     and any(node.source != 'personal' for node in (*firsts, *seconds))]
            if not found:
                raise service_shield.UnblockError('no_pair')
            return found
        return run

    def fresh(self, service):
        service.network = lambda: self.place[0]
        service.application, service.returns = SimpleNamespace(language=lambda: 'en'), (0, .1)
        service.pause._wall = lambda: time.time() + self.skew
        service.tor_available = lambda: True
        service.core = lambda: dict(installed=base.Session.component, version='v1', download_bytes=5)

    # The truth

    def meets(self):
        """What a program of this computer meets now: 'direct', 'closed' or the name of a server."""
        session = next((item for item in reversed(self.sessions) if item.phase != 'off'), None)
        # A card for the whole computer takes everything, whatever the settings of the system say.
        if not self.adapter.fields and not (session is not None and session.options is not None and session.options.tun):
            return 'direct'
        if session is None or session.phase != 'on':
            return 'closed' if session is None or session.serving() else 'direct'
        if not session.nodes or session.loaded.paused:
            return 'direct'
        return 'closed' if session.options.proving else session.now.name if session.now else 'closed'

    def leaks(self):
        """Why the sentence is not true now, or None."""
        found, session = self.meets(), next((item for item in reversed(self.sessions) if item.phase != 'off'), None)
        wish = {**self.wish, **self.once}
        if self.resting is not None:
            return None
        if self.disconnected or not (wish['hide'] or wish['stay'] or wish['level'] != 'one'):
            return None
        if found == 'direct':
            return 'everything goes directly'
        if found == 'closed' or not (wish['hide'] or wish['level'] != 'one'):
            return None
        behind = self.exits.get(found, f'of {found}')
        if behind is None or behind == self.exits[None]:
            return f'sites see {"the address of the person" if behind else "nobody knows what"} behind {found}'
        if session.loaded.mode != 'all':
            return f'the exceptions go past {found}'
        if wish['level'] == 'two' and found not in ('Second', 'Fourth') and not session.options.chain or (
                wish['level'] == 'tor' and not found.startswith('Tor')):
            return f'{found} is less than the chosen level'
        return None

    def leaves(self):
        """Local proxies of ours that go past every server, although the address is to stay hidden."""
        return (self.wish['hide'] or self.wish['level'] != 'one') and any(name in self.service.tools for name in ('desync', 'telegram'))

    def look(self, when):
        """At a moment in the middle. What the step itself has just changed, nobody can know yet."""
        if self.firm and (why := self.leaks()):
            self.trouble.append(f'{why}, in the middle of "{self.now}" when {when}')

    def quiet(self, limit=8.0):
        """Wait until the application has nothing to do."""
        service, end, calm, seen = self.service, time.monotonic() + limit, 0, 0
        while calm < 3:
            connection, search = service.connection, service.auto
            busy = (connection.starting or connection.stopping or connection._turn.locked() or search.running or search._gate.locked()
                    or service.pause.kind == 'pause' and not service.pause.active or service.pause._waited and not service.pause.active
                    or service.returning is not None or search._task is not None and not search._task.done()
                    or service.exits._proving is not None and not service.exits._proving.done()
                    or any(job['state'] == 'running' for job in service.jobs.rows()) or search._unproved()
                    or connection.session is not None and connection.session.code == 'exit_unproven' and not service.pause.active and (
                        service.exits._soon == 0 and not connection.holding))
            # The watch comes once a second, and it may have something to do that nobody else has seen.
            seen = self.ticks if busy or not calm else seen
            calm = 0 if busy else min(calm + 1, 2 if service._watching and self.ticks < seen + 3 else 3)
            if time.monotonic() > end:
                return False
            time.sleep(.003)
        return True

    # What can happen

    def thoughts(self):
        """What the application believes, for whoever reads the message."""
        connection, session = self.service.connection, self.service.connection.session
        events = [(row['code'], row.get('reason')) for row in self.service._events][-5:]
        return (f'it believes: disconnected {self.service.promise.disconnected}, {self.service.promise.options()}, closed '
                f'{connection.holding}, led {connection._led()}, refused {connection._refused}, wants {connection.wants_system}, session '
                f'{session and (session.phase, session.code, [node.name for node in session.nodes])}, {events}')

    def play(self, steps):
        """The first trouble of this sequence, or None."""
        self.wish, self.once, self.disconnected, self.before = dict(hide=False, stay=False, level='one'), {}, True, True
        self.resting = None
        for step in steps:
            hasty, self.now = step.startswith('!'), step.lstrip('!')
            # A wish for one connection ends with the next press, before that one has done anything.
            truth = self.now == 'card gone' or self.resting is not None or self.now.startswith('rest') or bool(self.once) or self.now.split()[0] in ('hide', 'stay', 'level', 'once', 'shows', 'says', 'network', 'hotspot', 'file', 'exceptions', 'restart')
            self.firm = not truth and not self.disconnected and self.leaks() is None
            try:
                self.do(self.now)
            except AssertionError as exc:
                return f'"{self.now}" went wrong: {exc}'
            if self.trouble:
                return self.trouble[0]
            if hasty:
                time.sleep(.002)
                self.firm = False
                continue
            if not self.quiet():
                return f'after "{self.now}" it never comes to rest'
            if self.trouble:
                return self.trouble[0]
            if why := self.leaks() or (self.leaves() and 'a local proxy leads past every server'):
                return f'{why} after "{self.now}"; {self.thoughts()}'
            if self.disconnected and self.adapter.fields:
                return f'after "{self.now}" the internet is still closed, and nobody is connected; {self.thoughts()}'
        self.firm = False
        return self.stuck()

    def stuck(self):
        """The other side of the promise: with a good server and a press the internet opens again, whatever has happened."""
        self.now = 'a good server and a press'
        base.Session.component = True
        self.opens |= self.everybody
        self.exits.update({**self.honest, 'Good': '198.51.100.99'})
        self.tell('offline', 'online')
        self.service.shield._away.clear()
        self.lists = [auto_base.stranger('🇫🇮 Far', 446), *self.others]
        self.act('add', text=link('Good', 454, host='good.example.net'))
        for _ in range(4):                                  # A press that meets another one is told so, and is repeated.
            reply = self.act('auto.start', system_proxy=True, allow_public=True, country='')
            self.quiet()
            if reply['ok'] and self.meets() not in ('direct', 'closed'):
                break
        self.pressed(dict(ok=True))
        if (found := self.meets()) in ('direct', 'closed'):
            return f'"{self.now}" leads nowhere: {found}; {self.thoughts()}'
        if why := self.leaks():
            return f'{why} after "{self.now}"; {self.thoughts()}'
        self.act('stop')
        self.disconnected = True
        if not self.quiet() or self.meets() != 'direct':
            return f'after the last Disconnect: {self.meets()}; {self.thoughts()}'
        return None

    def pressed(self, reply, **once):
        if reply['ok']:
            self.before, self.disconnected, self.once, self.resting = not self.disconnected, False, once, None
        return reply

    def wishes(self):
        wish = {**self.wish, **self.once}
        return {name for name in ('hide', 'stay') if wish.get(name)} | {wish['level']} - {'one'}

    def rested(self, agree):
        reply, wishes = self.act('pause.start', minutes=15, agree=agree), self.wishes()
        if reply['ok']:
            self.resting = wishes
            if wishes and not agree:
                self.trouble.append('a pause although he wants to stay hidden, and nobody has asked him')

    @staticmethod
    async def busy():
        time.sleep(.1)                                      # Nothing else runs on the loop of the service meanwhile.

    def server(self):
        session = self.service.connection.session
        return session.now.name if session is not None and session.now else None

    def do(self, step):
        what, _, rest = step.partition(' ')
        if step in ('rest', 'rest agreed'):
            return self.rested(step != 'rest')
        if step == 'rest over':
            self.skew += 901
            self.resting = None
            return service_wake.nudge(self.service)
        if step in ('back now', 'previous', 'other'):
            self.resting = None
            return self.act({'back now': 'pause.resume', 'previous': 'countries.back'}.get(step, 'countries.other'))
        self.change(step, what, rest)
        if self.resting is not None and self.wishes() - self.resting:
            self.resting = None                             # What he did not agree to counts from now on.

    def change(self, step, what, rest):
        if step in ('hide on', 'hide off'):
            self.wish['hide'] = rest == 'on'
            self.ok('save_options', hide_address=rest == 'on')
        elif what == 'stay':
            self.wish['stay'] = rest == 'on'
            self.ok('save_options', kill_switch=rest == 'on')
        elif what == 'level':
            self.wish['level'] = rest
            self.ok('save_options', shield=rest)
        elif step == 'press':
            self.pressed(self.act('auto.start', system_proxy=True))
        elif step == 'pressed over':                        # Two presses at once, and the second one is in vain.
            self.service.loop.submit(self.busy())
            self.pressed(self.act('auto.start', system_proxy=True))
            self.pressed(self.act('start', system_proxy=True, device=True, kill_switch=False, remember=False))
        elif what == 'country':
            self.pressed(self.act('auto.start', system_proxy=True, country=rest))
        elif step == 'by hand':
            self.pressed(self.act('start', system_proxy=True))
        elif step == 'bare':
            self.pressed(self.act('start', without_server=True, domains=['blocked.test'], system_proxy=True))
        elif step == 'cancel':
            for job in self.service.jobs.rows():
                if job['state'] == 'running' and job['action'] == 'auto.start':
                    self.disconnected = not self.before
                    self.once = self.once if self.before else {}
                    self.resting = None if self.disconnected else self.resting
                    self.act('cancel', job=job['id'])
        elif step == 'stop':
            self.disconnected, self.once, self.resting = True, {}, None
            self.act('stop')
        elif what == 'once':
            name = dict(hide='hide_address', stay='kill_switch')[rest]
            self.pressed(self.act('start', system_proxy=True, remember=False, **{name: True}), **{rest: True})
        elif step == 'card':
            self.pressed(self.act('start', system_proxy=True, device=True, kill_switch=self.wish['stay'], remember=False))
        elif step == 'card gone':
            for session in self.sessions:
                if session.phase != 'off' and session.options is not None and session.options.tun:
                    session.phase, session.nodes, session.now = 'off', (), None
                    session.on_event(dict(event='device_lost', name=None))
        elif step == 'chain':
            mine = [row['id'] for row in self.ok('state')['nodes'] if row['source'] == 'personal'][:2]
            if len(mine) == 2:
                self.pressed(self.act('start', system_proxy=True, chain=mine, remember=False))
        elif step == 'answer yes':
            self.act('guard.answer', connect=True)
        elif step == 'local proxy':
            self.act('desync.start')
        elif step in ('dies', 'all die'):
            gone = self.everybody if step == 'all die' else {self.server()}
            self.opens -= gone
            for session in self.sessions:
                session.look()
        elif step == 'live again':
            self.opens |= self.everybody
            for session in self.sessions:
                session.look()
        elif step in ('shows home', 'says nothing', 'speaks again'):
            self.quiet()                                    # The look below needs a connection that is at rest.
            name = self.server() or 'Good'
            if what == 'says':                              # What has shown its address in this network may be silent later.
                name = next(item for item in ('Good', '🇫🇮 Far', '🇳🇱 One') if item != name)
                self.service.exits.forget() if name != self.server() else None
            self.exits[name] = dict(shows=self.exits[None], says=None).get(what, '198.51.100.77')
            if self.server():                               # The look that comes every few minutes.
                with suppress(Exception):
                    self.service.loop.run(self.service.auto._measure(True), 5)
        elif what == 'key' and rest != 'gone':
            self.act('add', text=link(rest, 450 + len(rest), host=f'{rest.lower()}.example.net'))
        elif step == 'key gone':
            self.act('remove', ids=[row['id'] for row in self.ok('state')['nodes'] if row['source'] == 'personal'])
        elif what == 'lists':
            self.lists = [] if rest == 'empty' else [
                auto_base.stranger('🇳🇱 One', 444), auto_base.stranger('🇫🇮 Far', 446), *self.others]
            if not self.lists:
                self.service.store.save_public([])
            self.service.connection.look_again()
        elif step == 'file':
            # A file can add a protection. It never takes one away, whatever the other computer had.
            file = dict(hide_address=not self.wish['hide'], kill_switch=not self.wish['stay'], shield='one', system_proxy=True)
            self.wish = dict(hide=True, stay=True, level=self.wish['level'])
            service_moving._take_private(self.service, dict(options=file))
        elif step == 'restart':
            self.service.close()
            for name in 'desync', 'telegram':
                self.service.tools.pop(name, None)
            self.service = self.make()
            self.fresh(self.service)
            self.once, self.before = {}, True               # A return is no press, so there is nothing to take back.
            self.service.open()
        elif step == 'network':
            self.turn += 1
            self.place[0], self.exits[None] = f'place {self.turn}', '198.51.100.44' if self.turn % 2 else '192.0.2.50'
            self.tell('network_changed')
        elif step == 'hotspot':                             # Another network with the same local address.
            self.quiet()                                    # Nobody can notice it in the two seconds without a session.
            self.exits[None] = '192.0.2.50' if self.exits[None] == '198.51.100.44' else '198.51.100.44'
            self.tell('offline', 'online')
        elif step == 'time':                                # Everything that waits for a minute has waited long enough.
            service = self.service
            service.connection._later, service.exits._soon, service.exits._again = 0.0, 0.0, 0.0
            if service.auto._again:
                service.auto._again = time.monotonic()
        elif what == 'component':
            base.Session.component = rest == 'back'
        elif step == 'crash':
            for session in self.sessions:
                if session.phase == 'on':
                    session.phase = 'restarting'
                    session.on_event(dict(event='core_stopped', name=None))
                    session.phase = 'no_node' if session.nodes else 'on'
                    session.on_event(dict(event='core_restarted', name=None))
                    session.settle()
        elif step == 'exceptions':
            self.ok('save_options', mode='except', direct_domains=['bank.example'])
        elif step == 'everything':
            self.ok('save_options', mode='all')
        elif step in ('yes to strangers', 'no strangers'):
            self.ok('save_options', allow_public=what == 'yes', auto=True)
        else:
            raise ValueError(step)

    def tell(self, *events):
        for session in self.sessions:
            if session.phase != 'off':
                for event in events:
                    session.on_event(dict(event=event, name=None))
                session.look()


def sequence(seed):
    """The steps of this number. The first ones are the known cases."""
    if seed < len(KNOWN):
        return KNOWN[seed].split('; ')
    dice = random.Random(seed)
    names, weights = zip(*STEPS.items())
    return [('!' if dice.random() < .25 else '') + step for step in dice.choices(names, weights, k=dice.randint(3, 9))]


def run(steps):
    """Play it on a computer of its own."""
    world, result = World(), unittest.TestResult()
    sleep = asyncio.sleep
    with mock.patch.object(asyncio, 'sleep', lambda delay=0, *args: sleep(delay / FASTER, *args)):
        try:
            world.setUp()
            return world.play(steps)
        except Exception:
            return traceback.format_exc()
        finally:
            world.firm = False
            world.doCleanups()
    return result


def shorter(steps, attempts=3):
    """Leave out what is not needed. A race may need more than one attempt to show itself."""
    def fails(part):
        return next((why for _ in range(attempts) if (why := run(part))), None)
    why, going = fails(steps), True
    while why and going:
        going = False
        for place in range(len(steps)):
            part = steps[:place] + steps[place + 1:]
            if part and (other := fails(part)):
                steps, why, going = part, other, True
                break
        for place, step in enumerate(steps):
            part = [*steps[:place], step[1:], *steps[place + 1:]]
            if step.startswith('!') and (other := fails(part)):
                steps, why, going = part, other, True
                break
    return steps, why


def worker(first, last, step):
    """One process. Its line for each trouble is JSON."""
    for seed in range(first, last, step):
        steps = sequence(seed)
        if why := run(steps):
            print(json.dumps(dict(seed=seed, steps=steps, why=why)), flush=True)
    print('done', flush=True)


class PromiseTests(unittest.TestCase):
    def test_the_sentence_holds_whatever_happens(self):
        began, here = time.monotonic(), Path(__file__).resolve()
        root = next(folder for folder in here.parents if (folder / 'proxy_workbench').is_dir())
        module = '.'.join(here.relative_to(root).with_suffix('').parts)
        crowd = [subprocess.Popen([sys.executable, '-m', module, '--from', str(number), str(MANY), str(WORKERS)],
                                  cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for number in range(WORKERS)]
        troubles = []
        for process in crowd:
            out, err = process.communicate(timeout=900)
            self.assertTrue(out.rstrip().endswith('done'), err[-3000:])
            troubles += [json.loads(line) for line in out.splitlines() if line.startswith('{')]
        if troubles:
            first = min(troubles, key=lambda row: (len(row['steps']), row['seed']))
            steps, why = shorter(first['steps'])
            self.fail(f'{len(troubles)} of {MANY} sequences in {time.monotonic() - began:.0f} s. The shortest: '
                      f'{"; ".join(steps)}\n{why or first["why"]}\nFrom number {first["seed"]}: {"; ".join(first["steps"])}\n{first["why"]}')


if __name__ == '__main__':
    if sys.argv[1:2] == ['--from']:
        worker(*map(int, sys.argv[2:5]))
    elif len(sys.argv) == 2:
        print(run(sys.argv[1].split('; ')) or 'The sentence holds.')
    else:
        unittest.main()
