"""The service behind the card for a TV or a console. The network, the system and the servers are written here."""
from __future__ import annotations

import asyncio
from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.gateway.lan import Interface
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.nodes.profile import Options
from proxy_workbench.vpn.home import desktop, manager as home

OWN, TV, BOX, ROUTER = '192.168.1.10', '192.168.1.60', '192.168.1.61', '192.168.1.1'
CARD = Interface('en0', '192.168.1.0/24', (4,))
MINE, FOREIGN = 'a' * 16, 'b' * 16


class Private(dict):
    def set(self, **changes):
        self.update(changes)


class Device:
    """The administrator's process as far as the gateway speaks with it."""

    def __init__(self):
        self.asked, self.known, self.link, self.code = [], False, True, None

    def request(self, op, **fields):
        self.asked.append((op, *fields.values()))
        if self.code:
            raise UnblockError(*self.code)
        if op == 'home.close':
            self.known = False
            return {}
        if op == 'home.open':
            self.known = True
        return dict(open=self.known and self.link, known=self.known)


class Session(SimpleNamespace):
    paused = forsaken = direct = False

    def state(self):
        return dict(direct=self.direct)


class Service:
    def __init__(self):
        self.device, self.private, self.tools = Device(), Private(), {}
        self.received, self.past = {}, {}
        core = SimpleNamespace(controller=SimpleNamespace(received=lambda devices: (self.received, self.past)))
        self.connection = SimpleNamespace(
            whole=True, calm=True, settings=dict(allow_public=False, without_server=False, shield='one'), holding=False,
            _card=Options(tun=True, direct_private=True), session=Session(_device=self.device, _core=core))
        self.connection.captured = lambda: self.connection.whole
        self.connection.steady = lambda: self.connection.calm
        self.promise = SimpleNamespace(hidden=False, hidden_wish=lambda: self.promise.hidden)
        self.guard, self.place = SimpleNamespace(holds=False), 'home'
        self.strange = SimpleNamespace(read=lambda: SimpleNamespace(sign=self.place, snapshot=self.place))
        self.lent, self.returned = [], []
        ports = SimpleNamespace(lend=self._lend, give_back=lambda: self.returned.append(self.lent[-1]), view=lambda: dict(rows=[
            dict(id=ident, port=19101, state=self.port_state) for ident in self.lent]))
        self.many, self.port_state = SimpleNamespace(ports=ports), 'on'

    def _lend(self, ident):
        if self.port_state == 'no core':
            raise UnblockError('core_missing')
        self.lent.append(ident)
        return dict(id=ident, port=19101)

    def options(self):
        return {}

    def entries(self):
        for ident, source, security in ((MINE, 'personal', 'reality'), (FOREIGN, 'public', 'reality'), ('c' * 16, 'personal', 'none')):
            yield (SimpleNamespace(enabled=True, node=SimpleNamespace(source=source, kind='vless')),
                   dict(id=ident, name=ident[:3], security=security))

    async def hold(self, name, tool):
        if old := self.tools.pop(name, None):   # As the real one does.
            async with asyncio.timeout(2):
                await old.close()
        self.tools[name] = tool


class Case(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.cards, self.kind, self.ipv6, self.ports = {OWN: CARD}, dict(kind='unknown', reasons=[]), False, {}
        self.router, self.sharing = ROUTER, False
        for target, name, value in (
                (home.lan, 'interfaces', lambda: dict(self.cards)),
                (home.share_page, 'addresses', lambda: [dict(host=host) for host in self.cards]),
                (home.handoff_page, 'network_state', lambda *_: self.kind), (home, 'default_gateways', lambda: {4: self.router}),
                (home.discovery, 'check_ipv6_on', lambda card: self.ipv6), (home.elevated_home, 'supported', lambda: True),
                (home.discovery, 'check_ports_free', lambda *_, **__: dict(dict(taken=[], needs_rights=[]), **self.ports)),
                (desktop, '_forwarding', lambda card: self.sharing), (home, 'LOOK', .01), (home, 'RARELY', 0)):
            self.enterContext(mock.patch.object(target, name, value))
        self.service = Service()
        self.manager = home.Manager(self.service)

    async def asyncTearDown(self):
        await self.manager.stop()

    async def codes(self, devices=(TV,), **more):
        reply = await self.manager.start(list(devices), **dict(dict(mode='everything'), **more))
        return [row['code'] for row in reply['issues']]

    async def until(self, check):
        for _ in range(400):
            if check():
                return
            await asyncio.sleep(.01)
        self.fail('never')


class Everything(Case):
    async def test_the_start_tells_four_numbers_and_remembers_the_choice(self):
        self.assertEqual(await self.codes([f' {TV} ', TV, BOX, 5]), [])
        self.assertEqual(self.service.device.asked[0], ('home.open', OWN, [TV, BOX]))
        status = self.manager.status()
        self.assertEqual(status['devices'][0], dict(address=TV, mask='255.255.255.0', gateway=OWN, dns='1.1.1.1', seen=None, past=False))
        self.assertEqual((status['on'], status['open'], status['mode']), (True, True, 'everything'))
        self.assertEqual(self.service.private[home.NAME], dict(mode='everything', devices=[TV, BOX], server=None))
        self.assertIn(home.NAME, self.service.tools)
        self.assertEqual(await self.manager.stop(), dict(stopped=True, passing=False))
        self.assertEqual((self.manager.status()['on'], self.service.tools, self.service.device.known), (False, {}, False))
        self.assertEqual(self.manager.status()['saved']['devices'], [TV, BOX])
        self.assertEqual(await self.codes(), [])
        self.sharing = True                                 # A virtual machine has begun meanwhile, and its permission stays.
        self.assertEqual(await self.manager.stop(), dict(stopped=True, passing=True))

    async def test_a_locked_vault_does_not_take_the_page_down(self):
        self.assertEqual(await self.codes(), [])
        self.assertEqual([row['id'] for row in self.manager.status()['servers']], [MINE])
        self.service.entries = mock.Mock(side_effect=UnblockError('vault_locked'))
        self.assertEqual((self.manager.status()['servers'], self.manager.status()['on']), ([], True))

    async def test_what_speaks_against_it_is_named_and_nothing_is_asked_of_the_system(self):
        service, connection = self.service, self.service.connection
        self.assertEqual(await self.codes([]), ['invalid_device'])
        for device, code in ((OWN, 'invalid_device'), ('192.168.1.255', 'invalid_device'), ('10.0.0.5', 'invalid_device'),
                             ('tv', 'invalid_device'), (ROUTER, 'device_is_router')):
            self.assertEqual(await self.codes([device]), [code])
        connection.whole = False
        self.assertEqual(await self.codes(), ['vpn_needed'])
        connection.whole, connection.calm = True, False
        self.assertEqual(await self.codes(), ['vpn_needed'])
        connection.calm = True
        connection.settings['without_server'] = True        # The sites would see the address of this home.
        self.assertEqual(await self.codes(), ['vpn_needed'])
        connection.settings['without_server'] = False
        connection._card, card = replace(connection._card, direct_private=False), connection._card
        self.assertEqual(await self.codes(), ['home_closed'])
        connection._card = replace(card, mode='blocked', apps=('/usr/bin/true',))   # Everything else goes past the VPN then.
        self.assertEqual(await self.codes(), ['only_programs'])
        connection._card = card
        for name in ('paused', 'forsaken', 'direct'):       # The core is there, and it sends everybody past the servers.
            setattr(connection.session, name, True)
            self.assertEqual(await self.codes(), ['vpn_needed'])
            setattr(connection.session, name, False)
        self.assertEqual(await self.codes([f'192.168.1.{item}' for item in range(20, 29)]), ['too_many_devices'])
        connection.settings['allow_public'] = True
        self.assertEqual(await self.codes(), ['stranger_server'])
        connection.settings['allow_public'] = False
        self.ipv6 = True
        self.assertEqual(await self.codes(), ['ipv6_enabled'])
        self.kind = dict(kind='public', reasons=['open_wifi'])
        self.assertEqual(await self.codes(), ['foreign_wifi', 'ipv6_enabled'])
        self.cards.clear()
        self.assertEqual(await self.codes(), ['no_home_network'])
        self.assertEqual(service.device.asked, [])
        self.assertEqual((service.private, service.tools), ({}, {}))

    async def test_every_stronger_protection_wins_before_and_during(self):
        service = self.service
        for change in (dict(hide_address=True), dict(shield='two'), dict(chain=['x']), dict(strict_network=True), dict(only='tor')):
            with self.subTest(change=change):
                service.connection.settings.update(change)
                self.assertEqual(await self.codes(), ['protected'])
                for key in change:
                    service.connection.settings.pop(key)
        self.assertEqual(await self.codes(), [])
        service.promise.hidden = True
        await self.until(lambda: self.manager.reason == 'protected')
        self.assertEqual((service.device.known, self.manager.open), (False, False))
        service.promise.hidden = False
        await self.until(lambda: self.manager.open)
        self.assertTrue(service.device.known)

    async def test_it_waits_for_the_vpn_and_comes_back_with_it(self):
        service = self.service
        self.assertEqual(await self.codes(ipv6_off=True), [])
        service.connection.calm = False                     # The server changes: nothing is taken down for that.
        await self.until(lambda: self.manager.reason == 'vpn_needed')
        self.assertFalse(self.manager.open)
        self.assertTrue(service.device.known)
        service.connection.session = None                   # The session has ended and another one begins.
        await asyncio.sleep(.05)
        self.assertEqual(self.manager.reason, 'vpn_needed')
        service.device = Device()
        service.connection.session = Session(_device=service.device, _core=None)
        service.connection.calm = True
        await self.until(lambda: self.manager.open)
        self.assertIn(('home.open', OWN, [TV]), service.device.asked)
        service.device.link = False                         # The core of this moment is gone.
        await self.until(lambda: self.manager.reason == 'vpn_needed')

    async def test_a_pause_and_a_lost_connection_lead_no_device_past_the_vpn(self):
        service, session = self.service, self.service.connection.session
        self.assertEqual(await self.codes(), [])
        for name in ('paused', 'forsaken', 'direct'):
            with self.subTest(name):
                setattr(session, name, True)
                await self.until(lambda: self.manager.reason == 'vpn_needed')
                self.assertEqual((service.device.known, self.manager.open), (False, False))
                setattr(session, name, False)
                await self.until(lambda: self.manager.open)
                self.assertTrue(service.device.known)
        card = service.connection._card
        service.connection._card = replace(card, mode='blocked', apps=('/usr/bin/true',))
        await self.until(lambda: self.manager.reason == 'only_programs')
        self.assertFalse(service.device.known)
        service.connection._card = card
        await self.until(lambda: self.manager.open)

    async def test_ipv6_that_comes_later_is_told(self):
        self.assertEqual(await self.codes(), [])
        self.assertFalse(self.manager.status()['ipv6'])
        self.ipv6 = True                                    # The provider has turned it on overnight.
        await self.until(lambda: self.manager.status()['ipv6'])
        self.assertTrue(self.manager.open)
        self.assertEqual(await self.codes(ipv6_off=True), [])   # On the device itself it is off.
        await asyncio.sleep(.05)
        self.assertFalse(self.manager.status()['ipv6'])

    async def test_another_program_that_passes_packets_on_is_told_while_ours_is_closed(self):
        service = self.service
        self.assertEqual(await self.codes(), [])
        self.sharing = True                                 # It is ours.
        await asyncio.sleep(.08)
        self.assertEqual(self.manager.reason, '')
        service.connection.calm = False                     # A server changes, and our way stays meanwhile.
        await asyncio.sleep(.08)
        self.assertEqual(self.manager.reason, 'vpn_needed')
        service.connection.whole = False                    # Now only the sharing of somebody else can be meant.
        await self.until(lambda: self.manager.reason == 'forwarding_on')
        self.sharing = False
        await self.until(lambda: self.manager.reason == 'vpn_needed')

    async def test_a_second_network_does_not_end_the_first_one(self):
        self.assertEqual(await self.codes(), [])
        cable = Interface('en7', '10.0.5.0/24', (7,))       # A cable to another router, and the internet goes there now.
        self.cards = {'10.0.5.20': cable, OWN: CARD}
        self.router, self.service.place = '10.0.5.1', 'another router'
        await asyncio.sleep(.08)
        self.assertTrue(self.manager.open)
        self.router, self.service.place = ROUTER, 'home'
        await asyncio.sleep(.05)
        self.service.place = 'the same numbers in a café'
        await self.until(lambda: self.manager.reason == 'other_network')

    async def test_a_device_of_the_second_network_is_connected_there(self):
        cable = Interface('en7', '10.0.5.0/24', (7,))
        self.cards = {OWN: CARD, '10.0.5.20': cable}
        self.assertEqual(await self.codes(['10.0.5.60']), [])
        self.assertEqual(self.service.device.asked[0], ('home.open', '10.0.5.20', ['10.0.5.60']))
        self.assertEqual(self.manager.status()['devices'][0]['gateway'], '10.0.5.20')
        await asyncio.sleep(.05)
        self.assertTrue(self.manager.open)
        for devices in (['10.0.5.60', TV], ['10.0.5.20']):  # One gateway has one network, and no device is this computer.
            self.assertIn('invalid_device', await self.codes(devices))

    async def test_a_router_that_shows_itself_later_counts_from_then_on(self):
        self.service.place = None
        self.assertEqual(await self.codes(), [])
        await asyncio.sleep(.08)
        self.assertTrue(self.manager.open)
        self.service.place = 'home'
        await asyncio.sleep(.05)
        self.assertTrue(self.manager.open)
        self.service.place = 'the same numbers in a café'
        await self.until(lambda: self.manager.reason == 'other_network')

    async def test_nobody_in_a_network_of_strangers_is_asked_or_shown(self):
        asked = []

        def discover(own, network, name, **_):
            asked.append(own)
            return [dict(address=item, kind='tv', label='') for item in (TV, ROUTER, '10.0.5.20') if item != own]
        self.enterContext(mock.patch.object(home.discovery, 'discover_devices', discover))
        self.cards['10.0.5.20'] = Interface('en7', '10.0.5.0/24', (7,))
        found = self.manager.discover(lambda: False)
        self.assertEqual(([row['address'] for row in found['devices']], found['issues']), ([TV], []))
        self.kind = dict(kind='public', reasons=['open_wifi'])
        asked.clear()
        found = self.manager.discover(lambda: False)
        self.assertEqual((found['devices'], asked), ([], []))
        self.assertEqual(found['issues'][0], dict(code='foreign_wifi', reasons=['open_wifi']))

    async def test_a_second_start_replaces_the_first_one(self):
        self.assertEqual(await self.codes([TV]), [])
        self.assertEqual(await self.codes([TV, BOX]), [])
        self.assertEqual([row['address'] for row in self.manager.status()['devices']], [TV, BOX])
        self.assertEqual(await self.codes([ROUTER]), ['device_is_router'])
        self.assertEqual((self.manager.status()['on'], self.service.tools, self.service.device.known), (False, {}, False))

    async def test_a_router_that_is_forgotten_for_a_moment_is_still_the_same(self):
        self.enterContext(mock.patch.object(home, 'BLANK', 30))
        self.assertEqual(await self.codes(), [])
        self.service.place = None
        await asyncio.sleep(.08)
        self.assertTrue(self.manager.open)
        await self.until(lambda: self.manager.reason == 'other_network')
        self.service.place = 'home'
        await self.until(lambda: self.manager.open)

    async def test_strangers_and_another_network_never_come_in_later(self):
        service = self.service
        self.assertEqual(await self.codes(), [])
        service.connection.settings['allow_public'] = True
        await self.until(lambda: self.manager.reason == 'stranger_server')
        self.assertFalse(service.device.known)
        service.connection.settings['allow_public'] = False
        await self.until(lambda: self.manager.open)
        service.place = 'the same numbers in a café'
        await self.until(lambda: self.manager.reason == 'other_network')
        self.assertFalse(service.device.known)
        service.place = 'home'
        await self.until(lambda: self.manager.open)
        service.connection.settings['allow_public'] = True
        self.assertEqual(await self.codes(accept_strangers=True), [])
        await asyncio.sleep(.05)
        self.assertTrue(self.manager.open)

    async def test_a_refusal_of_the_system_leaves_nothing(self):
        for code, told in ((('blocked_by_protection', 'forwarding'), 'forwarding_on'), (('kill_switch_unavailable', 'pf'), 'failed'),
                           (('controller_unavailable',), 'vpn_needed')):
            self.service.device.code = code
            self.assertEqual(await self.codes(), [told])
            self.assertEqual((self.manager.status()['on'], self.service.tools, self.service.private), (False, {}, {}))

    async def test_forwarding_attribute_error_does_not_kill_watch(self):
        self.assertEqual(await self.codes(), [])
        self.service.connection.whole = False
        with mock.patch.object(desktop, '_forwarding', side_effect=AttributeError('no sysctl')):
            await asyncio.sleep(.08)
        self.assertEqual(self.manager.reason, 'vpn_needed')
        self.assertFalse(self.manager.open)
        self.assertFalse(self.manager._task.done())

    async def test_status_snapshots_devices_without_racing_clear(self):
        self.assertEqual(await self.codes([TV, BOX]), [])
        real_numbers = home.numbers
        called = 0

        def racing_numbers(own, card, device, mode):
            nonlocal called
            called += 1
            if called == 1:
                self.manager._clear()
            return real_numbers(own, card, device, mode)

        with mock.patch.object(home, 'numbers', racing_numbers):
            status = self.manager.status()
        self.assertEqual([row['address'] for row in status['devices']], [TV, BOX])

    async def test_starting_everything_preserves_saved_web_server(self):
        self.service.private.set(**{home.NAME: dict(mode='web', devices=[TV], server=MINE)})
        self.assertEqual(await self.codes([TV], mode='everything'), [])
        self.assertEqual(self.service.private[home.NAME], dict(mode='everything', devices=[TV], server=MINE))

    async def test_seen_means_that_an_answer_came_through_the_vpn(self):
        self.assertEqual(await self.codes([TV, BOX]), [])
        await asyncio.sleep(.05)
        self.assertEqual([row['seen'] for row in self.manager.status()['devices']], [None, None])
        self.service.received = {TV: {'c1': 500}}
        await self.until(lambda: self.manager.status()['devices'][0]['seen'] is not None)
        self.assertIsNone(self.manager.status()['devices'][1]['seen'])
        self.manager._seen[TV] -= 90                        # The same bytes again are no new answer.
        await asyncio.sleep(.05)
        self.assertGreaterEqual(self.manager.status()['devices'][0]['seen'], 90)
        self.service.received = {TV: {'c1': 900}}
        await self.until(lambda: self.manager.status()['devices'][0]['seen'] < 5)
        self.assertFalse(self.manager.status()['devices'][1]['past'])
        self.service.past = {BOX: {'c2': 900}, TV: {'c3': 5}}   # The rules for sites lead these past the VPN.
        await self.until(lambda: self.manager.status()['devices'][1]['past'])
        self.assertEqual([(row['past'], row['seen'] is None) for row in self.manager.status()['devices']],
                         [(False, False), (True, True)])


class Pages(Case):
    def setUp(self):
        super().setUp()
        self.service.connection.whole = False
        self.opened = []
        test = self

        class Gateway:
            seen = {TV: 0.0}

            def __init__(self, wish):
                self.home, self.questions = wish, mock.Mock()

            async def open(self):
                test.opened.append(self.home)

            async def close(self):
                test.opened.remove(self.home)

        self.enterContext(mock.patch.object(desktop, 'Gateway', Gateway))
        sleep = asyncio.sleep
        self.enterContext(mock.patch.object(home.asyncio, 'sleep', lambda _: sleep(.01)))

    async def test_an_own_server_gets_a_port_only_for_this_time(self):
        self.assertEqual(await self.codes(mode='web', server=MINE), [])
        self.assertEqual(self.opened, [desktop.Home(OWN, (TV,), 19101)])
        self.assertEqual(self.manager.status()['devices'][0]['dns'], OWN)
        await self.manager.stop()
        self.assertEqual((self.opened, self.service.returned), ([], [MINE]))
        self.service.port_state = 'no core'                 # The page has words for it, and nothing stays behind.
        with self.assertRaises(UnblockError) as caught:
            await self.codes(mode='web', server=MINE)
        self.assertEqual((caught.exception.code, self.opened, self.service.returned), ('core_missing', [], [MINE, MINE]))
        self.assertFalse(self.manager.status()['on'])

    async def test_what_the_connection_of_this_computer_does_changes_nothing_for_it(self):
        self.assertEqual(await self.codes(mode='web', server=MINE), [])
        self.service.connection.session.paused = True
        self.service.connection.calm = False
        await asyncio.sleep(.08)
        self.assertTrue(self.manager.status()['open'])
        self.service.connection.whole = True                # The other way is better then, and the page says so.
        await self.until(lambda: not self.manager.status()['on'])
        self.assertEqual((self.opened, self.manager.status()['reason']), ([], 'use_everything'))

    async def test_refusals(self):
        for server in (None, FOREIGN, 'c' * 16, 'x'):
            self.assertEqual(await self.codes(mode='web', server=server), ['no_server'])
        self.ports = dict(taken=[53, 443], needs_rights=[80])
        reply = await self.manager.start([TV], mode='web', server=MINE)
        self.assertEqual(reply['issues'], [dict(code='port_taken', ports=[53, 443]), dict(code='needs_rights', ports=[80])])
        self.ports = {}
        for answer in (mock.Mock(return_value=True), mock.Mock(side_effect=OSError)):
            with mock.patch.object(desktop, '_forwarding', answer):
                self.assertEqual(await self.codes(mode='web', server=MINE), ['forwarding_on'])
        self.service.connection.whole = True
        self.assertEqual(await self.codes(mode='web', server=MINE), ['use_everything'])
        self.service.connection.whole = False
        with mock.patch.object(home.sys, 'platform', 'linux'):
            self.assertEqual(await self.codes(mode='web', server=MINE), ['system'])
        self.assertEqual((self.opened, self.service.lent), ([], []))

    async def test_a_lost_server_ends_it_and_the_reason_stays(self):
        self.assertEqual(await self.codes(mode='web', server=MINE), [])
        self.service.port_state = 'off'
        await self.until(lambda: not self.manager.status()['on'])
        self.assertEqual((self.manager.status()['reason'], self.opened, self.service.returned, self.service.tools),
                         ('server_gone', [], [MINE], {}))

    async def test_a_changed_network_ends_it(self):
        self.assertEqual(await self.codes(mode='web', server=MINE), [])
        self.cards[OWN] = Interface('en0', '192.168.1.0/24', (4, 'a route of another card'))
        await asyncio.sleep(.08)
        self.assertTrue(self.manager.status()['open'])
        for step in (lambda: setattr(self.service, 'place', 'another router'),
                     lambda: self.cards.update({OWN: Interface('en0', '192.168.1.0/24', (9,))}), self.cards.clear):
            if not self.manager.status()['on']:
                self.assertEqual(await self.codes(mode='web', server=MINE), [])
            step()
            await self.until(lambda: self.manager.status()['reason'] == 'other_network')
            self.assertEqual(self.opened, [])


class Words(unittest.TestCase):
    def test_every_code_has_its_text_in_both_languages(self):
        import re
        from pathlib import Path
        root = Path(home.__file__).resolve().parents[3]
        source = Path(home.__file__).read_text(encoding='utf-8')
        codes = set(re.findall(r"code='([a-z_0-9]+)'", source)) | {'port_taken', 'needs_rights', 'failed', 'vpn_needed', 'forwarding_on'}
        waits = set(re.findall(r"(?:return|reason =) '([a-z_]+)'", source)) | {'failed', 'vpn_needed', 'forwarding_on'}
        for language in ('en', 'ru'):
            text = (root / f'frontend/app/{language}.mjs').read_text(encoding='utf-8')
            for code in codes:
                self.assertIn(f"'workspace.unblock.homegw.issue.{code}'", text)
            for code in waits - {'server_gone', 'use_everything'}:
                self.assertIn(f"'workspace.unblock.homegw.wait.{code}'", text)
            for code in ('server_gone', 'use_everything', 'other_network', 'protected', 'forwarding_on', 'failed'):   # Ends of "only sites".
                self.assertIn(f"'workspace.unblock.homegw.issue.{code}'", text)


if __name__ == '__main__':
    unittest.main()
