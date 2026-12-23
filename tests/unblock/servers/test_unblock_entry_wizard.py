"""The entry wizard against a simulated network, server and core.

Real parts: `diagnose.whitelist`, `whitelist.scan_sni`, `whitelist_relay`, the file list and the
change list of `server_install`, and the QR code. Only sockets, SSH and the core are replaced.

`PROXY_WORKBENCH_TEST_CORE_DATA=<folder with the verified core>` adds a run through the real core
on loopback.
"""
import asyncio
import base64
from contextlib import suppress
from datetime import datetime, timedelta, timezone
import functools
import hashlib
import http.server
import inspect
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.vpn.ssh import port as ssh_port
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.diagnosis import diagnose
from proxy_workbench.unblock.servers import entry_wizard, server, install as server_install
from proxy_workbench.unblock.nodes import links, profile
from proxy_workbench.unblock.ways import whitelist, whitelist_relay
from proxy_workbench.unblock.diagnosis.diagnose_net import DNS, Visit
from proxy_workbench.unblock.servers.entry_wizard import Wizard, limits, read, read_task, run_task
from proxy_workbench.unblock.nodes.model import Node, UnblockError


ADDRESS, SECOND, THIRD, FOURTH = '87.228.101.7', '87.228.102.8', '87.228.103.9', '87.228.104.10'
EXIT, OTHER_EXIT = '45.76.10.20', '45.76.10.21'
UUID, PUBLIC_KEY = 'b831381d-6324-4d53-ad4f-8cda48b30811', server._encode(server.x25519(b'\x11' * 32))
HOST_KEY = 'ssh-ed25519 ' + base64.b64encode(ssh_port._PREFIX + b'\x07' * 32).decode()
FINGERPRINT = server_install._fingerprint(server_install._key(HOST_KEY))
FOREIGN = ('github.com', 'www.wikipedia.org', '1.1.1.1', '8.8.8.8', '9.9.9.9')
SITES = (*entry_wizard.SITES, *diagnose.ALLOWED)


def exit_node(address=EXIT, **changes):
    options = {'type': 'vless', 'server': address, 'port': 443, 'uuid': UUID, 'tls': True, 'udp': True,
               'servername': 'www.example.org', 'reality-opts': {'public-key': PUBLIC_KEY, 'short-id': '01'}}
    return Node.build(dict(options, **{key.replace('_', '-'): value for key, value in changes.items()}), 'My exit')


class World:
    """What the network lets through and what the server does."""

    def __init__(self):
        self.mode = 'limited'               # 'limited', 'open', 'offline' or 'odd'
        self.addresses = {}                 # address -> outcome, or a mapping of names with '*' for the rest
        self.refuses = False                # the network answers for closed addresses with a refusal
        self.fake_dns = False
        self.one_site = False
        self.name_passes = False
        self.greetings, self.busy = [], 0
        self.delay = None                   # milliseconds through both servers, None, or an error
        self.tests = 0
        self.gate = None
        self.lost = set()                   # names whose first greeting disappears

    # diagnose.Network

    async def system_dns(self, name, *, timeout):
        if self.mode == 'offline':
            return DNS('timeout')
        number = 1 + sum(name.encode()) % 200
        return DNS('ok', (f'198.18.0.{number}' if self.fake_dns else f'93.184.216.{number}',))

    async def visit(self, address, port, name, *, timeout, fetch=True, **options):
        if name in diagnose.ALLOWED and not (address == '1.1.1.1'):
            works = self.mode in ('limited', 'open', 'odd') and (not self.one_site or name == diagnose.ALLOWED[0])
        elif name in diagnose.ALLOWED:
            works = self.name_passes
        else:
            works = self.mode == 'open'
        if works:
            return Visit('ok', 'ok')
        if self.mode == 'odd':
            return Visit('ok', 'mismatch')
        return Visit('refused' if self.refuses else 'timeout')

    # whitelist.handshake

    async def greet(self, address, port, name=None, timeout=6.0):
        self.greetings.append((address, port, name, timeout))
        self.busy += 1
        try:
            if self.gate is not None and address in self.addresses:
                await self.gate.wait()
            await asyncio.sleep(0)
            if address in SITES:
                return 'passed' if self.mode in ('limited', 'open') else 'no_tcp'
            if address in FOREIGN:
                return 'passed' if self.mode == 'open' else 'refused' if self.refuses else 'no_tcp'
            if name in self.lost:
                self.lost.remove(name)
                return 'no_tcp'
            found = self.addresses.get(address, 'no_tcp')
            return found if isinstance(found, str) else found.get(name, found.get('*', 'tls_silent'))
        finally:
            self.busy -= 1

    def chain_delay(self, data, relay):
        self.tests += 1
        if isinstance(self.delay, Exception):
            raise self.delay
        return self.delay


class Host:
    """The remote program of `server_install` with a file system in memory."""

    def __init__(self):
        self.files, self.requests, self.busy, self.skew, self.error = {}, [], [], 0, None
        self.firewall = True
        self.before_apply = lambda: None

    async def remote(self, access, request, *, blob=b'', on_progress=None, timeout=60):
        self.requests.append((access, json.loads(json.dumps(request))))
        if self.error:
            raise UnblockError(self.error)
        if request['action'] == 'inspect':
            ready = bool(self.files)
            return dict(system=dict(id='debian', version='12', target='linux-amd64-compatible'),
                        service=dict(active=ready, enabled=ready), account=ready, core=ready, busy=self.busy,
                        files={path: self.digest(path) for path in request['paths']}, firewall=[], limited=False,
                        time=time.time() + self.skew)
        self.before_apply()
        assert request['before'] == {row['path']: self.digest(row['path']) for row in request['files']}
        self.files = {row['path']: base64.b64decode(row['data']) for row in request['files']}
        return dict(changed=list(self.files), core=True, firewall=self.firewall, time=time.time())

    def digest(self, path):
        return hashlib.sha256(self.files[path]).hexdigest() if path in self.files else None

    @property
    def config(self):
        return json.loads(self.files[server.CONFIG])


class Case(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.world, self.host, self.now = World(), Host(), 1_800_000_000
        self.covers, self.asked, self.outside = {}, [], dict(ok=True, cover=True, foreign_name=True, code=None)
        measure, scan = diagnose.whitelist, whitelist.scan_sni

        async def check_cover(host, *, address=None, port=443, timeout=8.0, cafile=None):
            self.asked.append(host)
            return self.covers.get(host) or server.Cover(host, True, True, True, True)

        for target, name, fake in (
                (diagnose, 'whitelist', lambda: measure(self.world, timeout=1)),
                (whitelist, 'scan_sni', functools.partial(scan, rate=1000)),
                (entry_wizard, 'chain_delay', self.world.chain_delay),
                (server, 'check_cover', check_cover),
                (server, 'verify_outside', mock.create_autospec(server.verify_outside, side_effect=self.look_outside)),
                (server_install, '_remote', mock.create_autospec(server_install._remote, side_effect=self.host.remote)),
                (server_install, 'scan_host_key', mock.create_autospec(
                    server_install.scan_host_key, side_effect=self.host_key))):
            self.enterContext(mock.patch.object(target, name, fake))
        self.wizard = self.open()

    async def asyncSetUp(self):
        asyncio.get_running_loop().set_debug(False)     # it slows the QR code and the plans down several times

    async def look_outside(self, plan, **options):
        return dict(self.outside)

    async def host_key(self, address, port=22, *, timeout=10):
        return dict(host_key=HOST_KEY, fingerprint=FINGERPRINT)

    def open(self):
        return Wizard(self.data, connect=self.world.greet, clock=lambda: self.now)

    def secrets(self):
        found, relay = [UUID, 'PRIVATE KEY'], self.wizard.relay
        if relay and relay.entry:
            found += [relay.entry.private_key, relay.entry.obfs_password, relay.entry.users[0].uuid,
                      relay.entry.users[0].password, relay.entry.users[0].short_id]
        return found

    def screen(self, step=None):
        """The current screen after the checks that hold for every one of them."""
        step = step or self.wizard.step()
        for button in [step['button'], *step['more']]:
            self.assertEqual(set(button), {'label', 'action', 'needs', 'values'})
            if button['action'] != 'connect':
                self.assertIn(button['action'], Wizard.ACTIONS)
                values = dict(dict.fromkeys(button['needs']), **button['values'])
                inspect.signature(getattr(self.wizard, button['action'])).bind(**values)
        self.assertEqual(step['state'], self.wizard.state)
        text = json.dumps([step, self.wizard.public()]) + repr(self.wizard) + repr(self.wizard._facts)
        for secret in self.secrets():
            self.assertNotIn(secret, text)
        return step

    async def act(self, action, code=None, problem=None, **values):
        step = self.screen(await self.wizard.act(action, **values))
        self.assertEqual(step['problem'], problem)
        if code is not None:
            self.assertEqual(step['code'], code)
        return step

    async def press(self, step, **typed):
        """The main button, as a person without experience would."""
        button = step['button']
        self.assertLessEqual(typed.keys(), set(button['needs']))
        return self.screen(await self.wizard.act(button['action'], **dict(button['values'], **typed)))

    def fails(self, code, call, *args, **values):
        with self.assertRaises(UnblockError) as caught:
            call(*args, **values)
        self.assertEqual(caught.exception.code, code)

    async def to_hosting(self):
        await self.act('check_network', 'exit_needed')
        await self.act('set_exit', 'owner_identified', link=exit_node())
        return await self.act('confirm_owner_identified', 'choose_hosting', understood=True)

    async def to_passed(self, outcome='refused'):
        await self.to_hosting()
        self.world.addresses[ADDRESS] = outcome
        return await self.act('check_address', address=ADDRESS, provider='selectel', price='120')

    async def to_installed(self, **options):
        await self.press(await self.to_passed())
        step = await self.press(self.wizard.step())
        self.assertEqual(step['code'], 'review_changes')
        self.world.addresses[ADDRESS] = {self.wizard.relay.entry.cover: 'passed'}
        return await self.press(step)

    async def to_ready(self):
        await self.to_installed()
        self.world.delay = 180
        return await self.act('verify_chain', 'ready')


class Evidence(unittest.TestCase):
    def test_limits_need_open_sites_and_complete_silence_elsewhere(self):
        for sites, control, expected in (
                (['passed'] * 4, ['no_tcp'] * 5, True),
                (['passed', 'passed', 'no_tcp', None], ['no_tcp', 'refused', 'tls_reset', None, None], True),
                (['passed'] * 4, ['no_tcp'] * 4 + ['passed'], False),
                (['no_tcp'] * 4, ['no_tcp'] * 4 + ['passed'], False),
                (['passed', 'no_tcp', 'no_tcp', 'no_tcp'], ['no_tcp'] * 5, None),
                (['no_tcp'] * 4, ['no_tcp'] * 5, None),
                (['passed'] * 4, ['no_tcp', 'no_tcp', None, None, None], None),
                (['passed'] * 4, ['no_tcp'] * 4 + ['tls_partial'], None),    # some bytes did come from abroad
                (['passed'] * 4, ['no_tcp'] * 4 + ['not_tls'], None)):       # a login page answers for everything
            with self.subTest(sites=sites, control=control):
                self.assertIs(limits(sites, control), expected)

    def test_reading_prefers_the_weaker_claim(self):
        for outcomes, forged, expected in (
                (['tls_silent', 'passed'], False, 'greeted'), (['refused', 'tls_silent'], False, 'lost'),
                (['not_tls'], False, 'lost'), (['tls_partial'], False, 'lost'), (['refused'] * 3, False, 'closed'),
                (['refused'] * 3, True, 'silent'), (['no_tcp', 'unreachable'], False, 'silent'),
                ([None], False, 'silent')):
            with self.subTest(outcomes=outcomes, forged=forged):
                self.assertEqual(read(outcomes, forged), expected)


class Beginning(Case):
    async def test_the_network_decides_the_first_step(self):
        self.assertEqual(self.screen()['code'], 'network_not_checked')
        self.world.mode = 'open'
        self.assertEqual((await self.press(self.wizard.step()))['code'], 'whitelist_off')
        self.world.mode = 'offline'
        await self.act('check_network', 'offline')
        self.world.mode = 'odd'                                 # foreign names get a strange certificate
        await self.act('check_network', 'network_unclear')
        self.world.mode, self.world.one_site = 'limited', True
        await self.act('check_network', 'network_unclear')      # one open site is a bad connection as well
        self.world.one_site, self.world.name_passes = False, True
        await self.act('check_network', 'entry_not_needed')
        self.assertEqual(self.wizard.state, 'check_network')
        self.world.name_passes = False
        await self.act('check_network', 'exit_needed')
        self.world.mode = 'open'                                # the limits come and go: known is known
        await self.act('check_network', 'exit_needed')

    async def test_a_vpn_on_this_computer_is_noticed_and_nothing_is_saved(self):
        self.world.fake_dns = True
        await self.act('check_network', 'network_not_checked', problem='vpn_is_on')
        self.assertFalse(self.wizard.path.exists())

    async def test_preparing_in_advance_does_not_replace_the_test(self):
        self.world.mode = 'open'
        await self.act('check_network', 'whitelist_off')
        await self.act('prepare_anyway', 'exit_needed')
        await self.act('set_exit', link=exit_node())
        await self.act('confirm_owner_identified', understood=True)
        self.world.addresses[ADDRESS] = 'passed'
        await self.act('check_address', 'whitelist_off_now', address=ADDRESS)
        self.assertEqual(self.wizard.state, 'address_check')

    async def test_exit_is_checked_before_a_server_is_paid_for(self):
        await self.act('check_network')
        for link, problem in ((exit_node(tls=None, reality_opts=None, servername=None), 'exit_not_encrypted'),
                              (Node.build(dict(type='socks5', server=EXIT, port=1080)), 'exit_not_encrypted'),
                              (exit_node('192.168.1.5'), 'public_address_required'),
                              (exit_node('localhost'), 'public_address_required'), ('no link', None)):
            step = self.screen(await self.wizard.act('set_exit', link=link))
            self.assertEqual(step['state'], 'need_exit')
            self.assertEqual(step['problem'], problem) if problem else self.assertTrue(step['problem'])
        step = await self.act('set_exit', 'owner_identified', link=links.to_link(exit_node()))
        self.assertEqual(step['data']['warnings'], [])
        self.assertEqual((self.wizard.exit.server, self.wizard.exit.options['uuid']), (EXIT, UUID))
        doubtful = Node.build({'type': 'trojan', 'server': ADDRESS, 'port': 443, 'password': UUID,
                               'skip-cert-verify': True}, source='public')
        step = await self.act('set_exit', link=doubtful)
        self.assertEqual(step['data']['warnings'], ['exit_is_public', 'exit_not_verified', 'exit_looks_local'])

    async def test_nothing_goes_on_without_the_confirmation_about_the_owner(self):
        await self.act('check_network')
        await self.act('set_exit', link=exit_node())
        self.world.addresses[ADDRESS] = 'passed'
        for value in (False, 'yes', 1, None):
            step = await self.wizard.act('confirm_owner_identified', understood=value)
            self.assertEqual((step['problem'], step['code']), ('confirmation_required', 'owner_identified'))
        await self.act('set_address', 'owner_identified', address=ADDRESS)
        for action, values in (('check_address', {}), ('look_at_server', {}), ('review', {}), ('phone_task', {}),
                               ('install', dict(confirm='x'))):
            await self.act(action, 'owner_identified', problem='wrong_step', **values)
        self.assertEqual((self.world.greetings, self.host.requests, self.wizard.path.with_name('entry-ssh').exists()),
                         ([], [], False))
        await self.act('confirm_owner_identified', 'address_not_checked', understood=True)
        self.assertEqual(self.wizard.public()['identified'], self.now)

    async def test_ssh_key_is_private_accepted_by_the_installer_and_made_once(self):
        step = await self.to_hosting()
        path = self.wizard.path.with_name('entry-ssh')
        kind, public, name = step['data']['ssh_key'].split()
        self.assertEqual((kind, name, len(base64.b64decode(public))), ('ssh-ed25519', 'proxy-workbench', 51))
        again = entry_wizard.new_identity(self.wizard.folder)
        self.assertEqual(again, dict(path=str(path), public=step['data']['ssh_key']))
        if os.name != 'nt':
            self.assertEqual(ssh_port._input(path, private=True)[0], path.read_bytes())
            self.assertEqual((path.stat().st_mode & 0o777, self.wizard.path.stat().st_mode & 0o777), (0o600, 0o600))
        names = {item.name for item in self.wizard.folder.iterdir()}
        self.assertEqual(names, {'entry-ssh', 'entry.json', 'entry.lock'})
        path.write_bytes(b'damaged')
        self.fails('identity_unavailable', entry_wizard.new_identity, self.wizard.folder)
        self.assertEqual(path.read_bytes(), b'damaged')


class Address(Case):
    async def test_a_list_is_a_hint_and_only_an_answer_passes(self):
        step = await self.to_hosting()
        self.assertGreater(len(step['data']['hostings']), 5)
        self.assertTrue(step['data']['hostings'][0]['notes'] and step['data']['lists_date'])
        step = await self.act('set_address', 'address_not_checked', address=ADDRESS)
        # The date belongs to this evidence. Volunteers have a newer list, which is weaker.
        self.assertEqual(step['data']['listed'], dict(hint='listed_sim', date='2026-07-10'))
        await self.act('check_address', 'address_silent')
        self.world.addresses['45.80.1.1'] = 'passed'            # on no list at all
        step = await self.act('check_address', 'address_passed', address='45.80.1.1')
        self.assertEqual(step['data']['listed'], dict(hint='unlisted', date=None))
        self.assertEqual(step['data']['proof'], 'address_passed')

    async def test_every_outcome_under_every_state_of_the_network(self):
        names = {'*': 'tls_silent'}
        for mode, outcome, alive, state, code in (
                ('limited', 'passed', None, 'address_passed', 'address_passed'),
                ('limited', 'refused', None, 'address_passed', 'address_answers'),
                ('limited', names, None, 'address_rejected', 'greeting_lost'),
                ('limited', 'no_tcp', None, 'address_rejected', 'address_silent'),
                ('limited', 'no_tcp', True, 'address_rejected', 'address_silent'),
                ('limited', 'no_tcp', False, 'address_check', 'server_silent'),
                ('open', 'passed', None, 'address_check', 'whitelist_off_now'),
                ('open', 'refused', None, 'address_check', 'whitelist_off_now'),
                ('open', 'no_tcp', None, 'address_check', 'server_silent'),
                ('odd', 'passed', None, 'address_check', 'network_unclear'),
                ('offline', 'no_tcp', None, 'address_check', 'offline')):
            with self.subTest(mode=mode, outcome=outcome, alive=alive):
                self.wizard.path.unlink(missing_ok=True)
                self.wizard, self.world.mode = self.open(), 'limited'
                await self.to_hosting()
                await self.act('set_address', address=ADDRESS)
                if alive is not None:
                    self.world.mode, self.world.addresses[ADDRESS] = 'open', 'refused' if alive else 'no_tcp'
                    await self.act('check_address')
                self.world.mode, self.world.addresses[ADDRESS] = mode, outcome
                step = await self.act('check_address', code)
                self.assertEqual(step['state'], state)
                if state == 'address_rejected':
                    self.assertIs(step['data']['certain'], alive is True)
                    # A server that may be off is looked at again before another one is paid for.
                    unsure = code == 'address_silent' and alive is None
                    self.assertEqual(step['button']['label'], 'check_by_computer' if unsure else 'another_address')

    async def test_a_refusal_made_by_the_network_is_not_an_answer(self):
        self.world.refuses = True
        step = await self.to_passed('refused')
        self.assertEqual((step['state'], step['code']), ('address_rejected', 'address_silent'))

    async def test_greetings_go_to_this_address_with_ordinary_approved_names(self):
        await self.to_passed({'*': 'tls_silent'})
        names = {name for address, port, name, _ in self.world.greetings}
        self.assertEqual({row[:2] for row in self.world.greetings}, {(ADDRESS, 443)})
        self.assertEqual(len(names), entry_wizard.NAMES)
        lists = whitelist.Lists()
        for name in names:
            self.assertEqual(whitelist.name_evidence(name, lists).code, 'listed_sim')
            self.assertNotRegex(name, 'bank|gosuslugi')

    async def test_tries_are_counted_with_the_money_and_lead_to_another_provider(self):
        self.world.addresses.update(dict.fromkeys((SECOND, THIRD, FOURTH), 'tls_reset'))
        step = await self.to_passed('tls_reset')
        self.assertEqual(step['data']['tries'], dict(count=1, spent='120', without_price=0))
        self.assertEqual([step['button']['action'], step['more'][0]['label']], ['set_address', 'another_hosting'])
        await self.act('check_address')                         # the same address again is not another payment
        step = await self.act('check_address', address=SECOND, price='99,50')
        self.assertEqual(step['data']['tries'], dict(count=2, spent='219.50', without_price=0))
        self.assertEqual(step['button']['label'], 'another_address')
        step = await self.press(step, address=THIRD)
        self.assertEqual(step['code'], 'address_not_checked')
        step = await self.press(step)
        self.assertEqual((step['data']['tries']['spent'], step['button']['label']), ('319.00', 'another_hosting'))
        self.assertNotIn('selectel', [row['id'] for row in step['data']['hostings']])
        step = await self.press(step)
        self.assertEqual((step['code'], step['data']['tries']['count']), ('choose_hosting', 3))
        self.assertNotIn('selectel', [row['id'] for row in step['data']['hostings']])
        step = await self.act('check_address', address=FOURTH, provider='timeweb')
        self.assertEqual(step['data']['tries'], dict(count=4, spent='319.00', without_price=1))
        self.assertEqual([row['address'] for row in self.wizard.public()['rejected']], [ADDRESS, SECOND, THIRD, FOURTH])
        self.world.addresses[FOURTH] = 'refused'                # the lists change: it works an hour later
        step = await self.act('check_address', 'address_answers')
        self.assertEqual([row['address'] for row in self.wizard.public()['rejected']], [ADDRESS, SECOND, THIRD])

    async def test_silence_of_a_server_nobody_saw_is_checked_in_the_panel_before_another_payment(self):
        cheap = ['check_server_in_panel', 'open_port_in_panel']
        step = await self.to_passed('no_tcp')
        self.assertEqual((step['data']['certain'], step['todo']), (False, [*cheap, 'get_new_before_delete']))
        self.assertEqual([item['label'] for item in (step['button'], *step['more'])],
                         ['check_by_computer', 'check_by_phone', 'check_by_friend', 'another_address', 'another_hosting'])
        self.assertEqual((await self.press(step))['code'], 'address_silent')
        self.world.addresses[ADDRESS] = {'*': 'tls_reset'}      # its port is open, so the panel cannot help
        step = await self.act('check_address', 'greeting_lost')
        self.assertEqual(step['todo'], ['get_new_before_delete'])
        self.world.mode, self.world.addresses[ADDRESS] = 'open', 'refused'
        await self.act('check_address', 'whitelist_off_now')
        self.world.mode, self.world.addresses[ADDRESS] = 'limited', 'no_tcp'
        step = await self.act('check_address', 'address_silent')
        self.assertEqual((step['data']['certain'], step['todo']), (True, ['get_new_before_delete']))

    async def test_input_is_checked(self):
        await self.to_hosting()
        for values, problem in ((dict(address='server.example'), 'address_required'),
                                (dict(address='10.0.0.1'), 'public_address_required'),
                                (dict(address='64:ff9b::c0a8:101'), 'public_address_required'),     # 192.168.1.1
                                (dict(address=EXIT), 'same_server'),
                                (dict(address=ADDRESS, price='free'), 'invalid_price'),
                                (dict(address=ADDRESS, price='-1'), 'invalid_price'),
                                (dict(address=ADDRESS, price='nan'), 'invalid_price'),
                                (dict(address=ADDRESS, provider='a\nb'), 'invalid_provider'),
                                (dict(address=ADDRESS, provider=5), 'invalid_provider')):
            await self.act('set_address', 'choose_hosting', problem=problem, **values)
        await self.act('check_address', 'choose_hosting', problem='wrong_step')
        await self.act('set_address', 'address_not_checked', address=ADDRESS)
        await self.act('check_address', problem='invalid_vantage', vantage='satellite')
        for action, values, code in (
                ('_commit', {}, 'unknown_action'), ('connection', {}, 'unknown_action'),
                ('set_address', {}, 'invalid_request'), ('restart', dict(now=1), 'invalid_request'),
                ('check_address', dict(address=ADDRESS, cost=1), 'invalid_request')):
            with self.assertRaises(UnblockError) as caught:
                await self.wizard.act(action, **values)
            self.assertEqual(caught.exception.code, code)

    async def test_a_late_answer_does_not_reach_another_address(self):
        await self.to_hosting()
        await self.act('set_address', address=ADDRESS)
        self.world.addresses, self.world.gate = {ADDRESS: 'passed'}, asyncio.Event()
        work = asyncio.create_task(self.wizard.act('check_address'))
        while not self.world.busy:
            await asyncio.sleep(0)
        self.wizard.set_address(SECOND)
        self.world.gate.set()
        step = await work
        self.assertEqual((step['problem'], step['code'], step['data']['address']),
                         ('address_changed', 'address_not_checked', SECOND))

    async def test_cancelling_closes_every_probe_and_keeps_the_facts(self):
        await self.to_hosting()
        await self.act('set_address', address=ADDRESS)
        before = self.wizard.path.read_bytes()
        self.world.addresses, self.world.gate = {ADDRESS: 'passed'}, asyncio.Event()
        work = asyncio.create_task(self.wizard.check_address())
        while not self.world.busy:
            await asyncio.sleep(0)
        work.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await work
        self.assertEqual((self.world.busy, self.wizard.path.read_bytes()), (0, before))


class Phone(Case):
    async def task(self, vantage='phone'):
        await self.to_hosting()
        await self.act('set_address', address=ADDRESS)
        step = await self.act('check_address', 'waiting_for_phone', vantage=vantage)
        self.assertEqual(self.world.greetings, [])              # nothing was measured here
        return step['data']['task']

    def answer(self, task, **changes):
        body = json.loads(task['text'])
        body = dict(pwb='entry-result', v=1, id=body['id'], vpn=False, link='mobile', sites=['passed'] * 4,
                    control=['no_tcp'] * 5, target=['refused'] * 3 + [None] * 3)
        return json.dumps(dict(body, **changes))

    async def test_task_shows_the_entry_but_no_exit_and_no_key(self):
        task = await self.task()
        body = json.loads(task['text'])
        target = body['target']
        self.assertEqual((target['address'], target['port'], len(target['names'])), (ADDRESS, 443, 6))
        self.assertEqual((body['pwb'], body['v'], body['until']), ('entry-task', 1, self.now + 1800))
        self.assertNotIn(EXIT, task['text'])
        self.assertRegex(task['link'], r'\Apwb-entry://task/[A-Za-z0-9_-]+\Z')
        self.assertEqual(read_task(task['link']), read_task(task['text']))
        self.assertTrue(task['qr_svg'].startswith('<svg'))

    async def test_a_friend_runs_the_task_and_the_answer_is_judged_here(self):
        for mode, outcome, state, code in (('limited', 'passed', 'address_passed', 'address_passed'),
                                           ('limited', 'refused', 'address_passed', 'address_answers'),
                                           ('limited', 'no_tcp', 'address_rejected', 'address_silent'),
                                           ('open', 'passed', 'address_check', 'whitelist_off_now'),
                                           ('offline', 'no_tcp', 'address_check', 'offline')):
            with self.subTest(mode=mode, outcome=outcome):
                self.wizard.path.unlink(missing_ok=True)
                self.wizard, self.world.mode, self.world.greetings = self.open(), 'limited', []
                task = await self.task('friend')
                self.world.mode, self.world.addresses[ADDRESS] = mode, outcome
                result = await run_task(task['link'], connect=self.world.greet, vpn=False, link='mobile')
                step = await self.act('accept_phone_result', code, text=result)
                self.assertEqual(step['state'], state)
                if state == 'address_passed':
                    self.assertEqual(step['data']['vantage'], 'friend')

    async def test_a_phone_network_that_refuses_everything_proves_nothing(self):
        task = await self.task()
        self.world.refuses, self.world.addresses[ADDRESS] = True, 'refused'
        result = await run_task(task['link'], connect=self.world.greet)
        await self.act('accept_phone_result', 'address_silent', text=result)

    async def test_an_answer_counts_once_for_its_own_fresh_task(self):
        old = await self.task()
        task = (await self.act('phone_task', 'waiting_for_phone', problem=None))['data']['task']
        await self.act('accept_phone_result', problem='unknown_task', text=self.answer(old))
        for changes, problem in ((dict(vpn=True), 'vpn_is_on'), (dict(v=2), 'newer_result'),
                                 (dict(pwb='entry-task'), 'invalid_result'),
                                 (dict(sites=['passed'] * 3), 'invalid_result'),
                                 (dict(target=['fine'] * 6), 'invalid_result'),
                                 (dict(target=[{}] * 6), 'invalid_result'),
                                 (dict(target=[None] * 6), 'invalid_result'),   # not tried is not a silence
                                 (dict(control=[None] * 5), 'invalid_result'),
                                 (dict(control=None), 'invalid_result'), (dict(id='\ud800' * 9), 'invalid_result'),
                                 (dict(id=5), 'invalid_result')):
            with self.subTest(changes=changes):
                step = await self.act('accept_phone_result', 'waiting_for_phone', problem=problem,
                                      text=self.answer(task, **changes))
                self.assertEqual(step['data']['task'], task)    # the same task can be done again
        for text in ('', 'pwb-entry://result/', 'pwb-entry://result/e30', task['link'], '[]', '9' * 9000, None, 7):
            await self.act('accept_phone_result', 'waiting_for_phone', problem='invalid_result', text=text)
        await self.act('accept_phone_result', 'address_answers', text=self.answer(task))
        await self.act('accept_phone_result', 'address_answers', problem='unknown_task', text=self.answer(task))

    async def test_an_old_task_expires_and_a_left_step_ends_it(self):
        task = await self.task()
        self.now += 1800
        self.assertEqual(self.screen()['code'], 'address_not_checked')
        await self.act('accept_phone_result', problem='task_expired', text=self.answer(task))
        await self.act('check_address', vantage='phone')
        await self.act('set_address', 'address_not_checked', address=SECOND)
        await self.act('check_address', vantage='phone')
        await self.act('cancel_phone_task', 'address_not_checked')
        await self.act('phone_task', problem='wrong_step', vantage='computer')

    async def test_the_phone_can_also_find_the_limits(self):
        step = await self.act('check_network', 'waiting_for_phone', vantage='phone')
        self.world.mode = 'open'
        result = await run_task(step['data']['task']['link'], connect=self.world.greet)
        await self.act('accept_phone_result', 'whitelist_off', text=result)
        await self.act('accept_phone_result', 'whitelist_off', problem='unknown_task', text=result)
        self.world.mode = 'limited'
        task = (await self.act('check_network', vantage='phone'))['data']['task']
        self.assertIsNone(read_task(task['link'])['target'])
        result = await run_task(task['link'], connect=self.world.greet)
        await self.act('accept_phone_result', 'exit_needed', text=result)
        self.assertEqual(self.wizard._facts.network['vantage'], 'phone')

    async def test_running_a_task_repeats_lost_packets_and_stops_at_a_dead_address(self):
        task, tries = await self.task(), {}
        self.world.addresses[ADDRESS] = 'no_tcp'

        async def lossy(address, port, name, timeout):
            tries[address, name] = tries.get((address, name), 0) + 1
            outcome = await self.world.greet(address, port, name, timeout)
            return 'no_tcp' if tries[address, name] == 1 and address == 'github.com' else outcome

        self.world.mode = 'open'
        result = json.loads(json.dumps(entry_wizard._unpack('result', await run_task(task['link'], connect=lossy))))
        self.assertEqual(result['control'][0], 'passed')        # one lost packet did not become a silence
        self.assertEqual(result['target'], ['no_tcp'] * 3 + [None] * 3)
        first = [row[3] for row in self.world.greetings if row[0] == ADDRESS]
        self.assertEqual(first, [6, 12, 6, 6])
        self.assertLessEqual(len(self.world.greetings), 25)

    async def test_a_foreign_task_cannot_reach_a_home_network_or_scan(self):
        body = json.loads((await self.task())['text'])
        wrong = [dict(target=dict(body['target'], **change)) for change in (
            dict(address='192.168.1.1'), dict(names=[]), dict(names=['a.ru'] * 13), dict(port=0))]
        for changes in (*wrong, dict(sites=['a.ru'] * 9), dict(sites='ya.ru'), dict(control=[]),
                        dict(control=[['a.ru']]), dict(timeout=60), dict(timeout='6'),
                        dict(timeout=float('nan')), dict(target=5), dict(sites=[None]),
                        dict(target=dict(body['target'], address='64:ff9b::c0a8:101')),
                        dict(control=[['192.168.1.1', 'one.one.one.one']]), dict(sites=['router.lan']),
                        dict(sites=['localhost']), dict(control=[['tracker.example', 'github.com']]),
                        dict(control=[['github.com', 'tracker.example']])):
            with self.subTest(changes=changes):
                with self.assertRaises(UnblockError) as caught:
                    await run_task(json.dumps(dict(body, **changes)), connect=self.world.greet)
                self.assertEqual(caught.exception.code, 'invalid_task')
        self.assertEqual(self.world.greetings, [])


class Installation(Case):
    async def test_from_the_order_to_a_running_entry_with_the_main_button(self):
        step = await self.to_passed()
        self.assertEqual((step['code'], step['data']['proof']), ('address_answers', 'address_answers'))
        step = await self.press(step)
        self.assertEqual((step['code'], step['data']['fingerprint']), ('compare_fingerprint', FINGERPRINT))
        self.assertEqual(self.host.requests, [])                # no login before the comparison
        await self.act('review', 'compare_fingerprint', problem='fingerprint_mismatch', fingerprint='SHA256:other')
        await self.act('review', 'compare_fingerprint', problem='fingerprint_mismatch')
        await self.act('install', 'compare_fingerprint', problem='review_required', confirm='x')
        step = await self.press(step)
        self.assertEqual(step['code'], 'review_changes')
        # The address answered here. Its name was never tried: only a refusal came back.
        self.assertEqual(step['data']['warnings'], ['name_not_tried_here'])
        self.assertIn(dict(action='create', path=server.CONFIG, mode='0600'), step['data']['changes'])
        self.assertNotIn('private_networks_open', step['data']['warnings'])
        self.assertEqual([request['action'] for _, request in self.host.requests], ['inspect'])
        await self.act('install', 'review_changes', problem='review_changed', confirm='0' * 64)
        await self.act('install', 'review_changes', problem='review_required', confirm=None)
        self.assertEqual(self.host.files, {})

        def saved_first():
            self.assertEqual(self.open().relay, self.wizard.relay)
        self.host.before_apply = saved_first                    # a crash now would not lose the keys
        step = await self.press(step)
        self.assertEqual((step['state'], step['code']), ('verify_chain', 'chain_not_checked'))
        access = self.host.requests[-1][0]
        self.assertEqual((access.server, access.user, access.port), (ADDRESS, 'root', 22))
        self.assertEqual(access.fingerprint, FINGERPRINT)
        self.assertEqual(access.identity, str(self.wizard.path.with_name('entry-ssh')))

    async def test_the_entry_may_dial_only_the_exit(self):
        await self.to_installed()
        self.assertEqual(self.host.config['rules'], [
            f'AND,((NETWORK,TCP),(IP-CIDR,{EXIT}/32,no-resolve),(DST-PORT,443)),DIRECT', 'MATCH,REJECT'])
        listener, = self.host.config['listeners']
        entry = self.wizard.relay.entry
        self.assertEqual((listener['port'], listener['reality-config']['server-names']), (443, [entry.cover]))
        self.assertEqual(listener['users'][0]['uuid'], entry.users[0].uuid)
        self.assertNotIn(UUID, json.dumps(self.host.config))    # the entry never learns the key of the exit
        # Everything else is what the ordinary installer sends.
        ordinary = {path: raw for path, raw, _, _ in server_install._files(entry)}
        self.assertEqual({path: raw for path, raw in self.host.files.items() if path != server.CONFIG},
                         {path: raw for path, raw in ordinary.items() if path != server.CONFIG})

    async def test_an_exit_over_udp_gets_its_own_rule(self):
        await self.to_hosting()
        await self.act('set_exit', link=Node.build(dict(type='hysteria2', server=EXIT, port=8443, password=UUID)))
        self.world.addresses[ADDRESS] = 'refused'
        await self.press(await self.act('check_address', address=ADDRESS))
        step = await self.press(self.wizard.step())
        self.assertIn('private_networks_open', step['data']['warnings'])    # no firewall tool on this server
        await self.press(step)
        self.assertEqual(self.host.config['rules'], [
            f'AND,((NETWORK,UDP),(IP-CIDR,{EXIT}/32,no-resolve),(DST-PORT,8443)),DIRECT', 'MATCH,REJECT'])

    async def test_repeating_an_interrupted_installation_changes_nothing(self):
        await self.to_installed()
        files, relay = dict(self.host.files), self.wizard.relay
        access = self.host.requests[-1][0]
        found = await entry_wizard.install_entry(access, relay)
        self.assertEqual(found['changes'], [])
        count = len(self.host.requests)
        done = await entry_wizard.install_entry(access, relay, confirm=found['confirm'])
        self.assertEqual(([request['action'] for _, request in self.host.requests[count:]], self.host.files),
                         (['inspect'], files))
        self.assertTrue(done['outside']['ok'])

    async def test_cover_is_a_name_that_passed_and_suits_reality(self):
        await self.to_passed()
        passed = ['sberbank.ru', 'kion.ru', 'hh.ru', 'ozon.ru']
        self.wizard._commit(verdict=dict(self.wizard._facts.verdict, names=passed))
        self.covers = {'kion.ru': server.Cover('kion.ru', problems=('http2',)),
                       'hh.ru': server.Cover('hh.ru', True, True, True, True, warnings=('shared_cdn',))}
        await self.press(self.wizard.step())
        await self.press(self.wizard.step())
        self.assertEqual(self.wizard.relay.entry.cover, 'ozon.ru')
        self.assertNotIn('sberbank.ru', self.asked)
        keys = self.wizard.relay.entry.private_key
        await self.act('review', 'review_changes')              # a second look keeps the plan and its keys
        self.assertEqual(self.wizard.relay.entry.private_key, keys)
        await self.act('review', problem='cover_unsuitable', name='kion.ru')
        step = await self.act('review', 'review_changes', name='max.ru')
        self.assertEqual((step['data']['name'], self.wizard.relay.entry.cover), ('max.ru', 'max.ru'))

    async def test_no_suitable_cover_is_said_and_not_replaced_by_a_bad_one(self):
        await self.press(await self.to_passed())
        bad = server.Cover('x', problems=('tls13',))
        with mock.patch.object(server, 'check_cover', mock.AsyncMock(return_value=bad)):
            step = await self.press(self.wizard.step())
        self.assertEqual((step['problem'], step['code']), ('no_cover_name', 'review_needed'))
        self.assertIsNone(self.wizard.relay)

    async def test_a_refused_login_stays_on_the_step_with_a_way_out(self):
        await self.press(await self.to_passed())
        self.host.error = 'login_refused'
        step = await self.press(self.wizard.step())
        self.assertEqual((step['problem'], step['code']), ('login_refused', 'review_needed'))
        self.assertIn(step['data']['ssh_key'], step['data']['key_command'])
        self.host.error, self.host.busy = None, ['tcp/443']
        await self.act('review', 'review_needed', problem='port_busy')
        self.host.busy, self.host.skew = [], 300
        step = await self.act('review', 'review_changes')
        self.assertIn('clock_skew', step['data']['warnings'])
        await self.act('look_at_server', problem='invalid_login', user='Root!')
        await self.act('look_at_server', problem='invalid_login', user=5)
        await self.act('look_at_server', 'compare_fingerprint', user='admin', port='2222')
        self.assertIsNone(self.wizard._facts.review)

    async def test_a_closed_port_in_the_panel_is_named(self):
        self.outside = dict(ok=False, cover=False, foreign_name=None, code='no_answer')
        step = await self.to_installed()
        self.assertIn('open_port_in_panel', step['todo'])

    async def test_warnings_of_the_installation_stay_until_the_chain_works(self):
        self.host.firewall, self.host.skew = False, 300
        step = await self.to_installed()
        self.assertEqual(step['data']['warnings'], ['clock_skew', 'firewall_failed'])
        step = await self.act('verify_chain', 'exit_down')      # a wrong clock looks the same from outside
        self.assertEqual(step['data']['warnings'], ['clock_skew', 'firewall_failed'])
        self.world.delay = 90
        self.assertEqual((await self.act('verify_chain', 'ready'))['data']['warnings'], [])

    async def test_a_name_that_passed_is_not_called_untried(self):
        await self.press(await self.to_passed('passed'))
        step = await self.press(self.wizard.step())
        self.assertIn(self.wizard.relay.entry.cover, self.wizard._facts.verdict['names'])
        self.assertEqual(step['data']['warnings'], [])

    async def test_a_moved_profile_uses_the_key_in_its_new_folder(self):
        await self.to_passed()
        old = self.wizard.folder
        self.data = self.data / 'moved'
        self.data.mkdir()
        old.rename(self.data / 'unblock')
        self.wizard = self.open()
        await self.act('look_at_server', 'compare_fingerprint')
        path = self.data / 'unblock' / 'entry-ssh'
        self.assertEqual(self.wizard._facts.login['access']['identity'], str(path))
        path.unlink()                                           # a lost key is replaced and shown again
        before = self.wizard.step()['data']['ssh_key']
        step = await self.act('look_at_server', 'compare_fingerprint')
        self.assertTrue(path.exists())
        self.assertNotEqual(step['data']['ssh_key'], before)
        self.assertIn(step['data']['ssh_key'], step['data']['key_command'])

    async def test_an_exit_changed_during_the_installation_is_not_called_installed(self):
        await self.press(await self.to_passed())
        step = await self.press(self.wizard.step())
        self.host.before_apply = lambda: self.wizard.set_exit(exit_node(OTHER_EXIT))
        step = await self.press(step)
        self.assertEqual((step['problem'], step['code']), ('wizard_changed', 'review_needed'))

    async def test_a_list_of_changes_for_a_former_exit_is_not_shown(self):
        await self.press(await self.to_passed())
        await self.press(self.wizard.step())
        remote = server_install._remote.side_effect

        async def slow(*args, **options):
            self.wizard.set_exit(exit_node(OTHER_EXIT))
            return await remote(*args, **options)
        with mock.patch.object(server_install, '_remote', slow):
            step = await self.wizard.act('review')
        self.assertEqual((step['problem'], step['code']), ('wizard_changed', 'review_needed'))


class WholeWay(Case):
    async def test_both_proofs_on_the_limited_network(self):
        await self.to_installed()
        self.world.delay, self.world.greetings = 180, []
        step = await self.act('verify_chain', 'ready')
        self.assertEqual((step['data']['proof'], step['data']['chain']['delay']), ('one_network', 180))
        self.assertEqual(step['todo'], [])
        self.assertEqual((step['button']['action'], self.world.greetings), ('connect', []))
        nodes, options = self.wizard.connection()
        self.assertEqual([node.server for node in nodes], [ADDRESS, EXIT])
        config = profile.build(nodes, options, mixed_port=17890)
        entry, last = config['proxies']
        self.assertEqual((last['server'], last['dialer-proxy']), (EXIT, entry['name']))
        self.assertIn('max.ru', options.direct_domains)
        self.assertNotIn('ru', options.direct_domains)          # unlisted sites of the country need the way too

    async def test_work_on_an_open_network_is_not_ready_until_the_phone_saw_the_entry(self):
        await self.to_installed()
        self.world.mode, self.world.delay = 'open', 90
        step = await self.act('verify_chain', 'check_from_limited_network')
        self.assertEqual(step['state'], 'verify_chain')
        self.fails('wrong_step', self.wizard.connection)
        step = await self.act('verify_chain', 'waiting_for_phone', vantage='phone')
        task = read_task(step['data']['task']['link'])
        self.assertEqual(task['target']['names'][0], self.wizard.relay.entry.cover)
        # The phone is on home Wi-Fi: this proves nothing.
        result = await run_task(step['data']['task']['link'], connect=self.world.greet)
        await self.act('accept_phone_result', text=result)
        self.assertEqual(self.wizard.state, 'verify_chain')
        step = await self.act('verify_chain', vantage='phone')
        self.world.mode = 'limited'
        step = await self.act('accept_phone_result', 'ready',
                              text=await run_task(step['data']['task']['link'], connect=self.world.greet))
        self.assertEqual((step['data']['proof'], step['todo']), ('two_networks', ['open_a_site_on_the_phone']))

    async def test_the_phone_first_and_the_chain_after_it(self):
        await self.to_installed()
        step = await self.act('verify_chain', vantage='phone')
        step = await self.act('accept_phone_result', 'entry_passes',
                              text=await run_task(step['data']['task']['link'], connect=self.world.greet))
        self.assertEqual(step['state'], 'verify_chain')
        self.world.mode, self.world.delay = 'open', 90
        await self.act('verify_chain', 'whitelist_off')
        self.assertEqual(self.wizard.state, 'ready')

    async def test_every_failure_names_what_to_change(self):
        await self.to_installed()
        cover = self.wizard.relay.entry.cover
        for mode, outcome, code, action in (
                ('limited', 'no_tcp', 'entry_blocked', 'set_address'),
                ('limited', {'*': 'tls_reset'}, 'entry_blocked', 'set_address'),
                ('limited', 'refused', 'entry_down', 'verify_chain'),
                ('open', 'no_tcp', 'entry_down', 'verify_chain'),
                ('limited', {cover: 'passed'}, 'exit_down', 'set_exit'),
                ('open', {cover: 'passed'}, 'exit_down', 'set_exit'),
                ('limited', {cover: 'tls_silent', '*': 'passed'}, 'name_rejected', 'change_name')):
            with self.subTest(mode=mode, outcome=outcome):
                self.world.mode, self.world.addresses[ADDRESS] = mode, outcome
                step = await self.act('verify_chain', code)
                self.assertEqual((step['state'], step['button']['action']), ('verify_chain', action))
        self.world.mode = 'offline'
        await self.act('verify_chain', 'name_rejected')         # an offline moment does not change the finding

    async def test_one_lost_packet_does_not_blame_the_name(self):
        await self.to_installed()
        cover = self.wizard.relay.entry.cover
        self.world.addresses[ADDRESS] = {'*': 'passed'}
        for _ in range(3):
            self.world.lost = {cover}
            await self.act('verify_chain', 'exit_down')
            self.assertEqual(self.world.lost, set())

    async def test_after_a_failure_the_site_has_to_open_again(self):
        await self.to_ready()
        cover, self.world.delay = self.wizard.relay.entry.cover, None
        self.world.addresses[ADDRESS] = 'refused'
        self.assertEqual((await self.act('verify_chain', 'entry_down'))['state'], 'degraded')
        self.world.addresses[ADDRESS], self.now = {cover: 'passed'}, self.now + 7200
        step = await self.act('verify_chain', vantage='phone')
        step = await self.act('accept_phone_result', 'entry_passes',        # half of the proof, as at the beginning
                              text=await run_task(step['data']['task']['link'], connect=self.world.greet))
        self.assertEqual((step['state'], step['data']['chain']), ('verify_chain', None))
        self.fails('wrong_step', self.wizard.connection)
        self.world.delay = 90
        step = await self.act('verify_chain', 'ready')
        self.assertEqual(step['data']['since'], self.now)
        self.now += 60
        self.assertEqual((await self.act('verify_chain', 'ready'))['data']['since'], self.now - 60)

    async def test_an_old_success_is_not_called_working(self):
        await self.to_ready()
        self.now += entry_wizard.FRESH
        self.assertEqual(self.open().step()['code'], 'ready')
        self.now += 1
        for notice in ('ready', 'whitelist_off', 'offline'):
            self.wizard._commit(notice=notice)
            step = self.screen(self.open().step())
            self.assertEqual((step['state'], step['code'], step['button']['action']),
                             ('ready', 'chain_not_checked', 'connect'))
        await self.act('verify_chain', 'ready')

    async def test_a_result_for_former_servers_is_thrown_away(self):
        for change in (lambda: self.wizard.change_name(), lambda: self.wizard.set_exit(exit_node(OTHER_EXIT))):
            for delay, outcome in ((None, 'no_tcp'), (120, 'passed')):
                with self.subTest(delay=delay):
                    self.wizard.path.unlink(missing_ok=True)
                    self.wizard, self.host.files = self.open(), {}
                    await self.to_installed()
                    self.world.addresses[ADDRESS], real = outcome, self.wizard._look

                    async def look(*args, **options):
                        found = await real(*args, **options)
                        if args or delay:                       # the last look of this check
                            change()
                        return found
                    self.world.delay = delay
                    with mock.patch.object(self.wizard, '_look', look):
                        await self.act('verify_chain', 'review_needed', problem='wizard_changed')
                    self.world.delay, facts = None, self.wizard._facts
                    self.assertEqual((facts.trouble, facts.chain, facts.seen, facts.ready), (None,) * 4)

    async def test_a_test_that_did_not_run_blames_nobody(self):
        await self.to_installed()
        for error in ('core_missing', 'core_start_failed'):
            self.world.delay = UnblockError(error)
            await self.act('verify_chain', 'chain_not_checked', problem=error)

    async def test_another_name_brings_new_keys_and_a_name_that_passed(self):
        await self.to_installed()
        old = self.wizard.relay.entry
        self.world.addresses[ADDRESS] = {old.cover: 'tls_silent', '*': 'passed'}
        step = await self.act('verify_chain', 'name_rejected')
        passed = self.wizard._facts.verdict['names']
        self.assertTrue(passed and old.cover not in passed)
        step = await self.press(step)
        self.assertEqual(step['code'], 'review_needed')
        await self.press(step)
        new = self.wizard.relay.entry
        self.assertIn(new.cover, passed)
        self.assertNotEqual((new.private_key, new.users), (old.private_key, old.users))
        await self.press(self.wizard.step())
        self.assertEqual(self.host.config['listeners'][0]['reality-config']['server-names'], [new.cover])

    async def test_another_exit_is_installed_again_and_phones_keep_their_entry(self):
        await self.to_ready()
        old = self.wizard.relay.entry
        self.world.delay = None
        step = await self.act('verify_chain', 'exit_down')
        self.assertEqual(step['state'], 'degraded')
        self.world.delay = 200
        step = await self.press(step, link=links.to_link(exit_node(OTHER_EXIT, port=8443)))
        self.assertEqual((step['state'], step['code']), ('install_entry', 'review_needed'))
        self.assertEqual(self.wizard.relay.entry, old)
        await self.press(step)
        await self.press(self.wizard.step())
        self.assertIn(f'(IP-CIDR,{OTHER_EXIT}/32,no-resolve),(DST-PORT,8443)', self.host.config['rules'][0])
        await self.act('verify_chain', 'ready')

    async def test_a_blocked_entry_is_one_more_paid_try(self):
        await self.to_ready()
        self.world.delay, self.world.addresses[ADDRESS] = None, 'no_tcp'
        step = await self.act('verify_chain', 'entry_blocked')
        self.assertEqual(step['todo'], ['get_new_before_delete'])
        step = await self.press(step, address=SECOND, price='80')
        self.assertEqual(step['state'], 'address_check')
        self.assertEqual(step['data']['tries'], dict(count=2, spent='200', without_price=0))
        row, = self.wizard.public()['rejected']
        self.assertEqual((row['address'], row['code'], row['certain']), (ADDRESS, 'entry_blocked', True))
        self.assertIsNone(self.wizard.relay)
        self.assertEqual(self.wizard.exit, exit_node())

    async def test_a_paid_server_that_failed_is_counted_whichever_way_the_person_leaves_it(self):
        for outcome, code, count in (('no_tcp', 'entry_blocked', 1), ('refused', 'entry_down', 1),
                                     ({'*': 'passed'}, 'name_rejected', 1), ({}, 'exit_down', 0)):
            for action, values in (('another_hosting', {}), ('set_address', dict(address=SECOND))):
                with self.subTest(code=code, action=action):
                    self.wizard.path.unlink(missing_ok=True)
                    self.wizard, self.host.files = self.open(), {}
                    await self.to_ready()
                    self.world.delay, cover = None, self.wizard.relay.entry.cover
                    mine = {} if type(outcome) is str else {cover: 'tls_silent' if outcome else 'passed'}
                    self.world.addresses[ADDRESS] = dict(outcome, **mine) if mine else outcome
                    await self.act('verify_chain', code)
                    await self.act(action, **values)
                    self.assertEqual([(row['address'], row['code'], row['price'], row['provider'])
                                      for row in self.wizard.public()['rejected']],
                                     [(ADDRESS, code, '120', 'selectel')] * count)
                    self.assertEqual(self.wizard.tries()['count'], count + (action == 'set_address'))

    async def test_home_internet_does_not_clear_a_block_on_the_phone(self):
        await self.to_ready()
        self.world.delay, self.world.addresses[ADDRESS] = None, 'no_tcp'
        await self.act('verify_chain', 'entry_blocked')
        self.world.mode, self.world.delay = 'open', 70
        await self.act('verify_chain', 'entry_blocked')
        self.world.mode = 'limited'
        await self.act('verify_chain', 'ready')
        # A phone that sees the entry again is half of the proof, the chain is the other half.
        self.world.delay = None
        step = await self.act('verify_chain', 'entry_blocked')
        self.world.addresses[ADDRESS] = {self.wizard.relay.entry.cover: 'passed'}
        step = await self.act('verify_chain', vantage='phone')
        step = await self.act('accept_phone_result', 'entry_passes',
                              text=await run_task(step['data']['task']['link'], connect=self.world.greet))
        self.assertEqual(step['state'], 'verify_chain')


class Watching(Case):
    async def test_changes_are_reported_once_and_a_failure_only_after_a_second_look(self):
        await self.to_ready()
        cover, blocked = {self.wizard.relay.entry.cover: 'passed'}, 'no_tcp'
        plan = iter([('limited', 180, cover), ('limited', 170, cover), ('open', 90, cover), ('limited', None, blocked),
                     ('limited', 160, cover), ('limited', None, blocked), ('limited', None, blocked),
                     ('limited', None, blocked), ('offline', None, blocked), ('limited', None, cover),
                     ('limited', None, cover), ('limited', 150, cover)])
        looks, whole = [], self.wizard._whole

        async def next_look():
            self.world.mode, self.world.delay, self.world.addresses[ADDRESS] = row = next(plan)
            looks.append(row)
            return await whole()

        found = []
        with mock.patch.object(self.wizard, '_whole', next_look):
            watch = self.wizard.watch(every=0.001, recheck=0)
            async for step in watch:
                self.screen({key: value for key, value in step.items() if key != 'found'})
                found.append((step['found'], step['state'], step['code'], len(looks)))
                if len(looks) == 12:
                    break
            await watch.aclose()
        self.assertEqual(found, [
            ('ready', 'ready', 'ready', 1), ('whitelist_off', 'ready', 'whitelist_off', 3),
            ('ready', 'ready', 'ready', 5),
            ('entry_blocked', 'degraded', 'entry_blocked', 7), ('offline', 'degraded', 'entry_blocked', 9),
            ('exit_down', 'degraded', 'exit_down', 11), ('ready', 'ready', 'ready', 12)])

    async def test_every_good_look_renews_the_proof(self):
        await self.to_ready()
        looks, whole = [], self.wizard._whole

        async def next_look():
            self.now += 300
            looks.append(self.now)
            if len(looks) == 4:
                self.world.mode = 'offline'
                self.world.delay = None
            return await whole()
        with mock.patch.object(self.wizard, '_whole', next_look):
            found = []
            async for step in self.wizard.watch(every=0.001):
                found.append(step['found'])
                if step['found'] == 'offline':
                    break
        self.assertEqual((found, self.wizard._facts.chain['at']), (['ready', 'offline'], looks[2]))

    async def test_it_ends_quietly_when_the_name_changes_during_a_look_or_between_two(self):
        for during in (True, False):
            with self.subTest(during=during):
                self.wizard.path.unlink(missing_ok=True)
                self.wizard, self.host.files = self.open(), {}
                await self.to_ready()
                watch, whole = self.wizard.watch(every=0.001), self.wizard._whole
                await anext(watch)
                self.world.delay = None

                async def next_look():
                    found = await whole()
                    self.wizard.change_name()
                    return found
                with mock.patch.object(self.wizard, '_whole', next_look if during else whole):
                    None if during else self.wizard.change_name()
                    with self.assertRaises(StopAsyncIteration):
                        await anext(watch)
                self.assertIsNone(self.wizard._facts.trouble)

    async def test_a_check_that_fails_itself_changes_nothing(self):
        await self.to_ready()
        before, self.world.delay = self.wizard.path.read_bytes(), UnblockError('core_missing')
        watch = self.wizard.watch(every=0.001)
        step = await anext(watch)
        self.assertEqual((step['found'], step['problem'], step['state']), ('check_failed', 'core_missing', 'ready'))
        self.assertEqual(self.wizard.path.read_bytes(), before)
        self.wizard.set_address(SECOND)
        with self.assertRaises(StopAsyncIteration):
            await anext(watch)
        with self.assertRaises(UnblockError):
            await anext(self.wizard.watch())


class Saved(Case):
    async def test_closing_the_application_at_any_step_loses_nothing(self):
        steps = []

        async def reopen(coroutine):
            step = await coroutine
            again = self.open()
            self.assertEqual(json.loads(json.dumps(again.step())), json.loads(json.dumps(self.wizard.step())))
            self.assertEqual((again.exit, again.relay), (self.wizard.exit, self.wizard.relay))
            self.wizard = again
            steps.append(step['state'])

        await reopen(self.act('check_network'))
        await reopen(self.act('set_exit', link=exit_node()))
        await reopen(self.act('confirm_owner_identified', understood=True))
        await reopen(self.act('set_address', address=ADDRESS))
        await reopen(self.act('check_address'))
        await reopen(self.act('check_address', vantage='phone'))
        await reopen(self.act('cancel_phone_task'))
        self.world.addresses[ADDRESS] = 'refused'
        await reopen(self.act('check_address'))
        await reopen(self.act('look_at_server'))
        await reopen(self.act('review', fingerprint=FINGERPRINT))
        await reopen(self.press(self.wizard.step()))
        self.world.delay = 100
        await reopen(self.act('verify_chain'))
        self.world.delay = None
        await reopen(self.act('verify_chain'))
        self.assertEqual(steps, ['need_exit', 'owner_identified', 'choose_hosting', 'address_check', 'address_rejected',
                                 'address_rejected', 'address_rejected', 'address_passed', 'install_entry',
                                 'install_entry', 'verify_chain', 'ready', 'degraded'])
        self.assertEqual(set(entry_wizard.STATES) - set(steps), {'check_network'})

    async def test_a_damaged_or_newer_file_is_kept(self):
        await self.to_installed()
        path = self.wizard.path
        good = json.loads(path.read_bytes())
        for change, code in ((dict(schema=2), 'wizard_file_newer'), (dict(extra=1), 'wizard_file_damaged'),
                             (dict(address='10.0.0.1'), 'wizard_file_damaged'),
                             (dict(identity=None), 'wizard_file_damaged'),
                             (dict(login=dict(accepted=True)), 'wizard_file_damaged'),
                             (dict(skipped=1), 'wizard_file_damaged'),
                             (dict(relay=dict(good['relay'], mode='dnat')), 'wizard_file_damaged'),
                             (dict(exit=dict(good['exit'], options=dict(type='vless'))), 'wizard_file_damaged')):
            with self.subTest(change=change):
                raw = json.dumps(dict(good, **change)).encode()
                path.write_bytes(raw)
                self.fails(code, self.open)
                self.assertEqual(path.read_bytes(), raw)
        for raw in (b'', b'[]', b'{"schema": 1}', b'{"schema": "1"}'):
            path.write_bytes(raw)
            self.fails('wizard_file_damaged', self.open)

    async def test_a_second_window_never_overwrites_the_first(self):
        await self.act('check_network')
        other = self.open()
        await self.act('set_exit', link=exit_node())
        step = await other.act('prepare_anyway')
        self.assertEqual((step['problem'], step['code']), ('wizard_changed', 'owner_identified'))
        self.assertEqual(other.exit, exit_node())
        self.assertIsNone((await other.act('prepare_anyway'))['problem'])
        self.assertTrue(self.open()._facts.skipped)

    async def test_starting_again_forgets_the_keys_but_not_the_rejected_addresses(self):
        await self.to_passed('no_tcp')
        self.world.addresses[SECOND] = 'refused'
        await self.act('check_address', address=SECOND)
        await self.press(self.wizard.step())
        await self.press(self.wizard.step())
        key = self.wizard.relay.entry.private_key
        self.assertIn(key, self.wizard.path.read_text())
        await self.act('restart', 'review_changes', problem='confirmation_required')
        await self.act('restart', 'network_not_checked', confirm=True)
        text = self.wizard.path.read_text()
        self.assertNotIn(key, text)
        self.assertNotIn(UUID, text)
        self.assertEqual([row['address'] for row in self.open()._facts.rejected], [ADDRESS])

    @unittest.skipIf(os.name == 'nt', 'POSIX modes')
    async def test_the_state_file_is_private_even_when_the_folder_was_open(self):
        self.wizard.folder.mkdir(mode=0o755)
        await self.to_installed()
        self.assertEqual(self.wizard.path.stat().st_mode & 0o777, 0o600)
        self.assertIn(self.wizard.relay.entry.private_key, self.wizard.path.read_text())


class ChainTest(unittest.TestCase):
    """`chain_delay` with a recorded core."""

    def run_with(self, *answers):
        relay = whitelist_relay.relay_plan(ADDRESS, exit_node(), sni='max.ru')
        calls, answers = SimpleNamespace(loaded=None, delays=[], closed=0), iter(answers)

        def delay(name, url, timeout=5.0, expected=None):
            calls.delays.append((name, url, expected))
            answer = next(answers)
            if isinstance(answer, str):
                raise UnblockError(answer)
            return answer

        def close():
            calls.closed += 1

        core = SimpleNamespace(close=close, controller=SimpleNamespace(
            load=lambda payload: setattr(calls, 'loaded', json.loads(payload)), delay=delay))
        with mock.patch.object(controller, 'Cores', mock.MagicMock()), \
                mock.patch.object(controller, 'Core', lambda cores: core):
            try:
                calls.result = entry_wizard.chain_delay('data', relay)
            except UnblockError as exc:
                calls.result = exc.code
        return calls

    def test_the_request_goes_to_the_exit_through_the_entry_and_nowhere_else(self):
        calls = self.run_with(150)
        first, last = calls.loaded['proxies']
        self.assertEqual((first['name'], first['server'], first['servername']), ('entry', ADDRESS, 'max.ru'))
        self.assertEqual((last['name'], last['server'], last['dialer-proxy']), ('exit', EXIT, 'entry'))
        self.assertEqual((calls.loaded['rules'], calls.loaded['mixed-port'], calls.loaded['tun'], calls.loaded['dns']),
                         (['MATCH,REJECT'], 0, {'enable': False}, {'enable': False}))
        self.assertEqual((calls.result, calls.delays, calls.closed), (150, [('exit', controller.TEST_URL, '204')], 1))

    def test_silence_is_no_answer_and_other_errors_are_raised(self):
        self.assertEqual([self.run_with('timeout', 90).result, self.run_with('timeout', 'unknown').result], [90, None])
        calls = self.run_with('controller_unavailable')
        self.assertEqual((calls.result, calls.closed), ('controller_unavailable', 1))


CORE_DATA = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')


@unittest.skipUnless(CORE_DATA, 'needs a folder with the verified core')
class Live(unittest.TestCase):
    """Both servers and the test through them in the pinned core, on loopback only."""

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.core = str(vpn_distribution.resolve_pinned(Path(CORE_DATA))[0])

    def free_port(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            return sock.getsockname()[1]

    def site(self, context=None):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(204)
                self.end_headers()
            do_HEAD = do_GET

            def log_message(self, *args):
                pass
        service = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        if context:
            service.socket = context.wrap_socket(service.socket, server_side=True)
        self.addCleanup(service.server_close)
        self.addCleanup(service.shutdown)
        threading.Thread(target=service.serve_forever, args=(0.05,), daemon=True).start()
        return service.server_address[1]

    def cover(self):
        text, key = server._certificate('cover.example', time.time())
        path = self.folder / 'cover.pem'
        path.write_text(text + key)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_3
        context.set_alpn_protocols(['h2'])
        context.load_cert_chain(path)
        return self.site(context)

    def start(self, name, config, plan, dest):
        config['listeners'][0]['listen'] = '127.0.0.1'
        config['listeners'][0]['reality-config']['dest'] = f'127.0.0.1:{dest}'
        home = self.folder / name
        home.mkdir()
        (home / 'config.yaml').write_text(json.dumps(config))
        process = subprocess.Popen([self.core, '-d', str(home)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.kill)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            with suppress(OSError), socket.create_connection(('127.0.0.1', plan.port), 1):
                return process
            time.sleep(0.05)
        self.fail(f'{name} did not start')

    def test_delay_through_two_real_servers_and_silence_after_the_exit_stops(self):
        origin, dest = self.site(), self.cover()
        far = server.create_plan('127.0.0.1', port=self.free_port(), cover='cover.example', hysteria=False)
        config = json.loads(server.render_server(far)['config.yaml'])
        config['rules'] = ['MATCH,DIRECT']                      # only here: the site is on loopback
        last = self.start('exit', config, far, dest)
        near = server.create_plan('127.0.0.1', port=self.free_port(), cover='cover.example', hysteria=False)
        relay = whitelist_relay.RelayPlan('reality', '127.0.0.1', near.port, server.client_nodes(far)[0], near)
        config = next(item.data for item in whitelist_relay.render(relay) if item.path == whitelist_relay.CONFIG)
        self.start('entry', json.loads(config), near, dest)
        url = f'http://127.0.0.1:{origin}/generate_204'
        self.assertGreater(entry_wizard.chain_delay(CORE_DATA, relay, url=url), 0)
        last.kill()
        last.wait(10)
        self.assertIsNone(entry_wizard.chain_delay(CORE_DATA, relay, url=url, timeout=2, tries=1))


if __name__ == '__main__':
    unittest.main()
