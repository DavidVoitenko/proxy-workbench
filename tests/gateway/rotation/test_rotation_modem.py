"""Reconnecting an own modem: the order of steps, the way back online and the wire format of every device.

Devices are small servers on 127.0.0.1 and scripts that stand for mmcli, nmcli and adb. They keep state, refuse
wrong tokens and passwords, and check the sign-in with their own arithmetic.
"""
import asyncio
from base64 import b64decode, b64encode
import contextlib
import hashlib
import hmac
import html
import itertools
import json
import logging
import os
from pathlib import Path
import re
import socket
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from cryptography.exceptions import UnsupportedAlgorithm

from proxy_workbench.gateway.rotation import automatic as rotation, modem as rm
from proxy_workbench.gateway.rotation.mobile import Result
from proxy_workbench.unblock.nodes.model import UnblockError

PASSWORD = 'S3cret pass'
FAST = dict(hold=.02, poll=.005, settle=.02, change_timeout=.4, restore_timeout=20, min_interval=0)
#: The device under test is the gateway, and Wi-Fi stays as another way out.
BACKUP = [rm.Route('usb0', '127.0.0.1'), rm.Route('en0', '192.0.2.1')]


def md5(text):
    return hashlib.md5(text.encode()).hexdigest()


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def b64(data):
    return b64encode(data if isinstance(data, bytes) else data.encode()).decode()


class Case(unittest.IsolatedAsyncioTestCase):
    async def fails(self, code, work):
        with self.assertRaises(UnblockError) as caught:
            await work
        self.assertEqual(caught.exception.code, code)
        self.assertNotIn(PASSWORD, repr(caught.exception) + repr(caught.exception.detail))


class Scripted(rm.Modem):
    """A modem in memory. `address` is what the outside sees while it is online."""

    kind = 'scripted'
    methods = {'data': (('disconnect', 'connect'), ('internet',), (1, 2))}

    def __init__(self, before='198.51.100.1', after='198.51.100.2', fallback=None, **options):
        super().__init__(**{**FAST, 'routes': lambda: BACKUP, 'probe': self.outside, **options})
        self.address, self.after, self.fallback = before, after, fallback
        self.online, self.log, self.trouble, self._id = True, [], {}, object()

    async def outside(self):
        if not self.online and self.fallback is None:
            raise OSError('offline')
        return self.address if self.online else self.fallback

    async def _enter(self):
        self.log.append('enter')

    async def _leave(self):
        self.log.append('leave')

    async def _read(self):
        self.log.append('read')
        self._addresses = {'127.0.0.1'}

    async def _switch(self, on):
        self.log.append('on' if on else 'off')
        for code in self.trouble.get('on' if on else 'off', [])[:1]:
            self.trouble['on' if on else 'off'].pop(0)
            raise code if isinstance(code, Exception) else UnblockError(code)
        if on and not self.online:
            self.address = self.after
        self.online = on


class FlowTests(Case):
    async def test_changed_address_and_the_order_of_steps(self):
        modem = Scripted()
        result = await modem.rotate()
        self.assertEqual(result, Result('changed', '198.51.100.1', '198.51.100.2'))
        self.assertTrue(result.changed)
        self.assertEqual(modem.log, ['enter', 'read', 'off', 'on', 'leave'])
        self.assertEqual(modem.public()['last']['state'], 'changed')

    async def test_the_same_address_is_reported_honestly_and_soon(self):
        modem = Scripted(after='198.51.100.1', change_timeout=30)
        started = time.monotonic()
        self.assertEqual(await modem.rotate(), Result('same_ip', '198.51.100.1', '198.51.100.1'))
        self.assertLess(time.monotonic() - started, 5)

    async def test_another_connection_never_counts_as_a_new_address(self):
        # The computer falls back to Wi-Fi during the pause. The probe then answers with the Wi-Fi address.
        modem = Scripted(after='203.0.113.9', fallback='203.0.113.9')
        self.assertEqual((await modem.rotate()).state, 'other_exit')
        modem = Scripted(after='198.51.100.1', fallback='198.51.100.1')
        self.assertEqual((await modem.rotate()).state, 'other_exit')

    async def test_a_slow_probe_gets_its_time_during_the_pause_too(self):
        modem = Scripted(after='203.0.113.9', fallback='203.0.113.9')

        async def slow():
            await asyncio.sleep(.05)
            return await modem.outside()
        self.assertEqual((await modem.rotate(slow)).state, 'other_exit')

    async def test_an_ipv6_change_needs_another_prefix(self):
        modem = Scripted('2001:db8:1:2::10', '2001:db8:1:2:aaaa::1')
        self.assertEqual((await modem.rotate()).state, 'same_ip')
        modem = Scripted('2001:db8:1:2::10', '2001:db8:1:3::10')
        self.assertEqual((await modem.rotate()).state, 'changed')
        # The probe answered over IPv6 before and over IPv4 after. That proves nothing.
        modem = Scripted('2001:db8:1:2::10', '198.51.100.7')
        self.assertEqual((await modem.rotate()).state, 'unverified')

    async def test_without_a_probe_or_an_old_address_nothing_is_claimed(self):
        self.assertEqual(await Scripted(probe=None).rotate(), Result('unverified'))
        modem = Scripted('not an address')
        self.assertEqual(await modem.rotate(), Result('unverified', None, '198.51.100.2'))

    async def test_a_plain_function_works_as_a_probe(self):
        modem = Scripted()
        answers = iter(['198.51.100.1', None, '198.51.100.3'])
        self.assertEqual((await modem.rotate(lambda: next(answers, '198.51.100.3'))).new, '198.51.100.3')

    async def test_an_error_while_disconnecting_still_connects_again(self):
        for code in ('modem_unreachable', 'modem_timeout', 'modem_refused'):
            modem = Scripted()
            modem.trouble['off'] = [code]
            await self.fails(code, modem.rotate())
            self.assertEqual(modem.log, ['enter', 'read', 'off', 'on', 'leave'])
            self.assertEqual(modem.public()['error'], code)

    async def test_a_refusal_before_any_change_needs_no_way_back(self):
        modem = Scripted()
        modem.trouble['off'] = ['modem_permission']
        await self.fails('modem_permission', modem.rotate())
        self.assertEqual(modem.log, ['enter', 'read', 'off', 'leave'])

    async def test_connecting_again_is_repeated_with_a_new_sign_in(self):
        modem = Scripted()
        modem.trouble['on'] = ['modem_unreachable', KeyError('an answer that nobody expected')]
        self.assertTrue((await modem.rotate()).changed)
        self.assertEqual(modem.log, ['enter', 'read', 'off', 'on', 'enter', 'on', 'enter', 'on', 'leave'])

    async def test_a_modem_that_stays_offline_is_a_separate_error(self):
        ticks = itertools.count()
        modem = Scripted(restore_timeout=.05, clock=lambda: next(ticks) / 100)
        modem.trouble['on'] = ['modem_unreachable'] * 100
        await self.fails('modem_left_offline', modem.rotate())
        self.assertGreater(modem.log.count('on'), 1)

    async def test_cancellation_connects_again_before_it_ends(self):
        modem = Scripted(hold=30)
        modem.trouble['on'] = ['modem_unreachable'] * 3
        task = asyncio.create_task(modem.rotate())
        while modem.online:
            await asyncio.sleep(.001)
        task.cancel()
        await asyncio.sleep(.004)
        task.cancel()  # An impatient second click must not leave the modem offline.
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(modem.online)
        self.assertEqual(modem.log[-1], 'leave')
        self.assertTrue(modem._lock.acquire(blocking=False))

    async def test_a_closing_loop_connects_again_too(self):
        # The application ends: first the job is cancelled, then every task, and so the one that connects again.
        modem = Scripted(hold=30, poll=.05)
        modem.trouble['on'] = ['modem_unreachable']
        task = asyncio.create_task(modem.rotate())
        async with asyncio.timeout(10):
            while modem.online:
                await asyncio.sleep(.001)
            task.cancel()
            while modem.trouble['on']:
                await asyncio.sleep(.001)
        self.assertFalse(modem.online)
        tasks = asyncio.all_tasks() - {asyncio.current_task()}
        self.assertEqual(len(tasks), 2)
        for each in tasks:
            each.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.assertTrue(task.cancelled())
        self.assertTrue(modem.online)

    async def test_a_cancelled_sign_out_leaves_the_modem_free(self):
        modem, reached = Scripted(), asyncio.Event()

        async def leave():
            reached.set()
            await asyncio.sleep(30)
        for work in (modem.rotate, modem.preview):
            reached.clear()
            with mock.patch.object(modem, '_leave', leave):
                task = asyncio.create_task(work())
                await reached.wait()
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
            self.assertIn((await modem.rotate()).state, ('changed', 'same_ip'))

    async def test_the_only_connection_needs_an_explicit_permission(self):
        for routes, code in ((BACKUP[:1], 'modem_only_exit'), (None, 'modem_exit_unknown')):
            modem = Scripted(routes=lambda routes=routes: routes)
            await self.fails(code, modem.rotate())
            self.assertNotIn('off', modem.log)
            self.assertEqual(modem.wait, 0)
            self.assertTrue((await modem.rotate(allow_main=True)).changed)
        modem = Scripted(routes=lambda: BACKUP[:1], allow_main=True)
        await self.fails('modem_only_exit', modem.rotate(allow_main=False))
        self.assertTrue((await modem.rotate()).changed)

    async def test_preview_changes_nothing(self):
        modem = Scripted(routes=lambda: BACKUP[:1], min_interval=60)
        plan = await modem.preview()
        self.assertEqual((plan['exit'], plan['needs_allow_main'], plan['address']), ('only', True, '198.51.100.1'))
        self.assertEqual((plan['steps'], plan['loses'], plan['wait']), (['disconnect', 'connect'], ['internet'], 0))
        self.assertEqual(modem.log, ['enter', 'read', 'leave'])
        json.dumps(plan)

    async def test_interval_and_parallel_calls(self):
        now = [100.0]
        modem = Scripted(min_interval=60, clock=lambda: now[0], probe=None)
        first, second = await asyncio.gather(modem.rotate(), modem.rotate())
        self.assertEqual((first.state, second.state), ('unverified', 'busy'))
        self.assertEqual(await modem.rotate(), Result('wait', retry_after=60))
        now[0] += 60
        self.assertEqual((await modem.rotate()).state, 'unverified')
        self.assertEqual(modem.log.count('off'), 2)
        modem.trouble['off'] = ['modem_refused']
        now[0] += 60
        await self.fails('modem_refused', modem.rotate())
        self.assertEqual(modem.wait, 60, 'a failed attempt may have reached the operator too')

    async def test_the_gateway_takes_a_modem_as_a_rotator(self):
        exit_url = 'http://127.0.0.1:3128'
        modem = Scripted()
        policy = rotation.Rotation(rotation.Policy(), rotators={exit_url: modem})
        await policy._change_mobile(next(iter(policy.rotators)), modem)
        self.assertEqual(policy.snapshot()['renewals'], {'changed': 1})

    def test_options(self):
        for options, code in ((dict(method='x'), 'modem_method'), (dict(min_interval=-1), 'modem_interval'),
                              (dict(hold=600), 'modem_interval'), (dict(restore_timeout='x'), 'modem_interval'),
                              (dict(probe=5), 'modem_probe')):
            with self.assertRaises(UnblockError) as caught:
                rm.modem('hilink', **options)
            self.assertEqual(caught.exception.code, code)
        for kind, args, code in (('x', (), 'modem_kind'), ('keenetic', (), 'modem_options'),
                                 ('keenetic', ('UsbLte0 down\nsystem reboot',), 'modem_name'),
                                 ('openwrt', ('--all',), 'modem_name'), ('android', ('-e',), 'modem_name'),
                                 ('modemmanager', ('0 --reset',), 'modem_name'),
                                 ('hilink', ('http://8.8.8.8',), 'modem_address'),
                                 ('hilink', ('http://[::ffff:8.8.8.8]',), 'modem_address'),
                                 ('hilink', ('http://router.example',), 'modem_address'),
                                 ('zte', ('http://a:b@192.168.0.1',), 'modem_address')):
            with self.assertRaises(UnblockError) as caught:
                rm.modem(kind, *args)
            self.assertEqual(caught.exception.code, code, (kind, args))
        for kind, cls in rm.KINDS.items():
            for method, (steps, loses, seconds) in cls.methods.items():
                self.assertLessEqual(set(loses), set(rm.LOSSES), (kind, method))
                self.assertLess(*seconds)
                self.assertTrue(steps)


class RouteTests(unittest.TestCase):
    def test_three_systems(self):
        linux = ('Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n'
                 'eth1\t00000000\t0108A8C0\t0003\t0\t0\t100\t00000000\t0\t0\t0\n'
                 'wwan0\t00000000\t00000000\t0001\t0\t0\t700\t00000000\t0\t0\t0\n'
                 'lo\t00000000\t00000000\t0201\t0\t0\t999\t00000000\t0\t0\t0\n'
                 'eth1\t0008A8C0\t00000000\t0001\t0\t0\t100\t00FFFFFF\t0\t0\t0\n')
        self.assertEqual(rm.parse_routes('linux', linux), [('eth1', '192.168.8.1'), ('wwan0', None)])
        mac = ('Routing tables\n\nInternet:\nDestination        Gateway            Flags               Netif Expire\n'
               'default            192.168.8.1        UGScg                 en7\n'
               'default            link#20            UCSIg               utun4\n'
               '127                127.0.0.1          UCS                   lo0\n')
        self.assertEqual(rm.parse_routes('darwin', mac), [('en7', '192.168.8.1'), ('utun4', None)])
        windows = ('Aktive Routen:\n     Netzwerkziel    Netzwerkmaske          Gateway    Schnittstelle Metrik\n'
                   '          0.0.0.0          0.0.0.0      192.168.8.1    192.168.8.100     25\n'
                   '          0.0.0.0          0.0.0.0   Auf Verbindung         10.8.0.2      5\n'
                   'Ständige Routen:\n          0.0.0.0          0.0.0.0      192.168.9.1  Standard\n')
        self.assertEqual(rm.parse_routes('win32', windows), [('192.168.8.100', '192.168.8.1'), ('10.8.0.2', None)])

    @unittest.skipUnless(sys.platform in ('linux', 'darwin', 'win32'), 'known systems')
    def test_this_computer_can_be_read(self):
        self.assertIsInstance(rm.default_routes(), list)

    def test_exit_of(self):
        wifi, stick, vpn = rm.Route('en0', '192.168.1.1'), rm.Route('en7', '192.168.8.1'), rm.Route('utun4', '10.8.0.1')
        local = {'192.168.1.1': '192.168.1.5', '192.168.1.9': '192.168.1.5', '192.168.8.1': '192.168.8.100'}.get
        device = dict(addresses={'192.168.8.1'}, device='192.168.8.1', source=local)
        self.assertEqual(rm.exit_of([stick, wifi], **device), 'backup')
        self.assertEqual(rm.exit_of([stick], **device), 'only')
        self.assertEqual(rm.exit_of([stick, vpn, rm.Route('ppp0', None)], **device), 'only')  # A tunnel is not spare.
        self.assertEqual(rm.exit_of([wifi], **device), 'separate')
        # The modem page answers through the home router, so the router may live on this very modem.
        behind = dict(addresses={'192.168.1.9'}, device='192.168.1.9', source=local)
        self.assertEqual(rm.exit_of([wifi], **behind), 'behind')
        self.assertEqual(rm.exit_of([wifi, stick], **behind), 'backup')
        self.assertEqual(rm.exit_of([wifi], {'10.0.0.1'}, device='10.0.0.1', source=local), 'unknown')
        self.assertEqual(rm.exit_of([wifi], {''}, device='', source=local), 'unknown')
        self.assertEqual(rm.exit_of(None, **device), 'unknown')
        # A tunnel carries the page and the internet, so the page may be the modem of the home router.
        tunnel = {'192.168.1.1': '192.168.1.5', '192.168.8.1': '198.18.0.1', '192.0.2.1': '198.18.0.1'}.get
        self.assertEqual(rm.exit_of([wifi], **dict(device, source=tunnel)), 'behind')
        self.assertEqual(rm.exit_of([], **dict(device, source=tunnel)), 'behind')
        self.assertEqual(rm.exit_of([rm.Route('wwan0', None)], interfaces={'wwan0'}), 'only')
        self.assertEqual(rm.exit_of([rm.Route('wwan0', None), wifi], interfaces={'wwan0'}), 'backup')


class Page:
    """A device page. `answer(method, path, headers, body)` returns status, header pairs and text. None hangs up."""

    def __init__(self):
        self.calls, self.silent, self.online = [], 0, True

    async def open(self, case):
        server = await asyncio.start_server(self._client, '127.0.0.1', 0)

        async def close():
            server.close()
        case.addAsyncCleanup(close)
        self.url = 'http://127.0.0.1:%d' % server.sockets[0].getsockname()[1]
        return self

    async def _client(self, reader, writer):
        try:
            head = (await reader.readuntil(b'\r\n\r\n')).decode('latin-1').split('\r\n')
            method, target, _ = head[0].split(' ')
            headers = {name.lower(): value for name, value in (line.split(': ', 1) for line in head[1:] if line)}
            body = (await reader.readexactly(int(headers.get('content-length', 0)))).decode()
            if self.silent:
                self.silent -= 1
                return
            self.calls.append((method, target, body))
            reply = self.answer(method, target, headers, body)
            if reply is None:
                return
            status, extra, data = reply
            lines = [f'HTTP/1.1 {status} X', f'Content-Length: {len(data.encode())}', 'Connection: close',
                     *(f'{name}: {value}' for name, value in extra)]
            writer.write('\r\n'.join(lines).encode() + b'\r\n\r\n' + data.encode())
            await writer.drain()
        finally:
            writer.close()

    def outside(self):
        self.blind -= self.blind > 0  # A restarting modem misses the first questions.
        return None if self.blind or not self.online else self.after if self.moved else '198.51.100.1'

    after, moved, blind = '198.51.100.2', False, 0

    def switch(self, on):
        self.moved |= on and not self.online
        self.online = on


class WebCase(Case):
    def modem(self, cls, page, *args, **options):
        modem = cls(*args, url=page.url, **{**FAST, 'routes': lambda: BACKUP, 'probe': page.outside, **options})
        for text in (repr(modem), str(modem.public()), str(vars(modem).get('last'))):
            self.assertNotIn(PASSWORD, text)
        return modem


class HuaweiPage(Page):
    """HiLink with one-time tokens, a session cookie and a choice of sign-in."""

    def __init__(self, login=None, password_type='4'):
        super().__init__()
        self.login, self.password_type, self.password = login, password_type, PASSWORD
        self.tokens, self.count, self.signed = [], 0, False
        self.data, self.mode = '1', dict(NetworkMode='00', NetworkBand='3FFFFFFF', LTEBand='7FFFFFFFFFFFFFFF')
        self.modes, self.wrong = [], 0

    def token(self):
        self.count += 1
        self.tokens = [f'token{self.count}']
        return self.tokens[0]

    def answer(self, method, path, headers, body):
        def ok(text, extra=()):
            return 200, extra, f'<?xml version="1.0" encoding="UTF-8"?><response>{text}</response>'

        def error(code):
            return 200, (), f'<?xml version="1.0"?><error><code>{code}</code><message></message></error>'
        path = path.removeprefix('/api/')
        row = {name: html.unescape(value) for name, value in re.findall(r'<(\w+)>([^<]*)</\1>', body)}
        if path == 'webserver/SesTokInfo':
            return ok(f'<SesInfo>SessionID=abc=</SesInfo><TokInfo>{self.token()}</TokInfo>')
        if headers.get('cookie') != 'SessionID=abc=':
            return error(125002)
        if method == 'POST' and headers.get('__requestverificationtoken') not in self.tokens:
            return error(125003)
        used = (self.tokens or [''])[0]
        extra = [('__RequestVerificationToken', self.token())] if method == 'POST' else []
        if path == 'user/state-login':
            return ok(f'<State>-1</State><password_type>{self.password_type}</password_type>')
        if path == 'user/challenge_login':
            if self.login != 'scram':
                return error(100002)
            self.first, self.final = row['firstnonce'], row['firstnonce'] + 'server'
            return ok(f'<salt>{"ab" * 32}</salt><iterations>100</iterations>'
                      f'<servernonce>{self.final}</servernonce>', extra)
        if path == 'user/authentication_login':
            return self.scram(row, ok, error, extra)
        if path == 'user/login':
            inner = b64(sha(self.password))
            wanted = b64(sha('admin' + inner + used)) if self.password_type == '4' else b64(self.password)
            if row != dict(Username='admin', Password=wanted, password_type=self.password_type):
                self.wrong += 1
                return error(108006)
            self.signed = True
            return ok('OK', extra)
        if self.login and not self.signed:
            return error(100003)
        if path == 'user/logout':
            self.signed = False
            return ok('OK', extra)
        if path == 'dialup/mobile-dataswitch':
            if method == 'POST':
                self.data = row['dataswitch']
                self.switch(self.data == '1')
                return ok('OK', extra)
            return ok(f'<dataswitch>{self.data}</dataswitch>')
        if path == 'net/net-mode':
            if method == 'POST':
                self.modes.append(row)
                self.switch(row['NetworkMode'] == self.mode['NetworkMode'])
                return ok('OK', extra)
            return ok(''.join(f'<{name}>{value}</{name}>' for name, value in (self.modes or [self.mode])[-1].items()))
        return 404, (), ''

    def scram(self, row, ok, error, extra):
        """What the firmware does: rebuild the client key from the proof and compare its digest."""
        salted = hashlib.pbkdf2_hmac('sha256', self.password.encode(), bytes.fromhex('ab' * 32), 100)
        said = f'{self.first},{self.final},{self.final}'.encode()
        stored = hashlib.sha256(hmac.new(b'Client Key', salted, 'sha256').digest()).digest()
        mask = hmac.new(said, stored, 'sha256').digest()
        client = bytes(a ^ b for a, b in zip(bytes.fromhex(row['clientproof']), mask))
        if hashlib.sha256(client).digest() != stored or row['finalnonce'] != self.final:
            self.wrong += 1
            return error(108006)
        self.signed = True
        server = hmac.new(said, hmac.new(b'Server Key', salted, 'sha256').digest(), 'sha256').hexdigest()
        return ok(f'<serversignature>{server}</serversignature>', extra)


class HiLinkTests(WebCase):
    async def test_data_switch_goes_off_and_on(self):
        page = await HuaweiPage().open(self)
        result = await self.modem(rm.HiLink, page).rotate()
        self.assertEqual((result.state, page.data), ('changed', '1'))
        posts = [re.findall(r'<request>(.*)</request>', body) for method, _, body in page.calls if method == 'POST']
        self.assertEqual(posts, [['<dataswitch>0</dataswitch>'], ['<dataswitch>1</dataswitch>']])

    async def test_every_sign_in(self):
        for login, kind in (('scram', '4'), ('legacy', '4'), ('legacy', '0')):
            page = await HuaweiPage(login, kind).open(self)
            self.assertTrue((await self.modem(rm.HiLink, page, password=PASSWORD).rotate()).changed, (login, kind))
            self.assertFalse(page.signed, 'the page accepts one session, so ours has to end')
            self.assertEqual(page.wrong, 0)
            self.assertNotIn(PASSWORD, str(page.calls) if kind == '4' else '')

    async def test_a_wrong_password_is_tried_once(self):
        for login, kind in (('scram', '4'), ('legacy', '4'), ('legacy', '0')):
            page = await HuaweiPage(login, kind).open(self)
            await self.fails('modem_password_wrong', self.modem(rm.HiLink, page, password='other').rotate())
            self.assertEqual((page.wrong, page.data), (1, '1'))
        page = await HuaweiPage('scram').open(self)
        await self.fails('modem_password', self.modem(rm.HiLink, page).rotate())

    async def test_a_forged_device_signature_is_refused(self):
        page = await HuaweiPage('scram').open(self)
        real = page.scram
        page.scram = lambda *args: (200, (), re.sub(r'<serversignature>..', '<serversignature>zz', real(*args)[2]))
        await self.fails('modem_reply', self.modem(rm.HiLink, page, password=PASSWORD).rotate())

    async def test_a_stale_token_is_replaced(self):
        page = await HuaweiPage().open(self)
        real, stale = page.answer, [1]

        def answer(method, path, headers, body):
            if method == 'POST' and stale:
                stale.pop()
                page.token()
            return real(method, path, headers, body)
        page.answer = answer
        self.assertTrue((await self.modem(rm.HiLink, page).rotate()).changed)
        # The hash of a sign-in contains the token, so the same bytes must not be sent with the next one.
        page = await HuaweiPage('legacy', '0').open(self)
        real, stale = page.answer, [1]
        page.answer = lambda *call: (answer if call[1].endswith('user/login') else real)(*call)
        await self.fails('modem_refused', self.modem(rm.HiLink, page, password=PASSWORD).rotate())
        self.assertEqual([call[1] for call in page.calls].count('/api/user/login'), 1)

    async def test_network_mode_returns_to_the_exact_original(self):
        page = await HuaweiPage('scram').open(self)
        real, broken = page.answer, [1, 1]

        def answer(method, path, headers, body):
            if path.endswith('net-mode') and method == 'POST' and page.modes and broken:
                broken.pop()
                return 500, (), ''  # The first attempts to restore fail and sign in again.
            return real(method, path, headers, body)
        page.answer = answer
        self.assertTrue((await self.modem(rm.HiLink, page, password=PASSWORD, method='network').rotate()).changed)
        self.assertEqual(page.modes, [dict(page.mode, NetworkMode='02'), page.mode])
        self.assertEqual(page.data, '1')

    async def test_an_answer_over_the_other_network_type_still_comes_from_the_modem(self):
        page = await HuaweiPage().open(self)
        modem = self.modem(rm.HiLink, page, method='network')
        # The new address comes with 3G already and stays after the way back to 4G.
        result = await modem.rotate(lambda: '198.51.100.9' if page.modes else '198.51.100.1')
        self.assertEqual(result, Result('changed', '198.51.100.1', '198.51.100.9'))

    async def test_two_objects_never_change_one_modem_at_once(self):
        # The second would read the temporary network type and bring that one back as the original.
        page = await HuaweiPage().open(self)
        states = [result.state for result in await asyncio.gather(*(
            self.modem(rm.HiLink, page, method='network').rotate() for _ in range(2)))]
        self.assertEqual(sorted(states), ['busy', 'changed'])
        self.assertEqual(page.modes, [dict(page.mode, NetworkMode='02'), page.mode])

    async def test_a_page_that_hangs_up_right_after_the_token(self):
        page = await HuaweiPage('scram').open(self)
        real, broken = page.answer, [1, 1]

        def answer(method, path, headers, body):
            if path.endswith('state-login') and broken:
                broken.pop()
                return None
            return real(method, path, headers, body)
        page.answer = answer
        self.assertTrue((await self.modem(rm.HiLink, page, password=PASSWORD).rotate()).changed)

    async def test_a_token_that_needs_the_session_of_the_page(self):
        page = await Page().open(self)
        state = dict(data='1', token='', refused=0)

        def answer(method, path, headers, body):
            if path == '/':
                return 200, [('Set-Cookie', 'SessionID=x; path=/')], '<html></html>'
            if path == '/api/webserver/SesTokInfo' or headers.get('cookie') != 'SessionID=x':
                return 200, (), '<error><code>100002</code></error>'
            if path == '/api/webserver/token':
                state['token'] = 'fresh'
                return 200, (), '<response><token>fresh</token></response>'
            if method == 'POST':
                if headers.get('__requestverificationtoken') != state['token']:
                    state['refused'] += 1  # A sign-in is not repeated, so its first token has to be right.
                    return 200, (), '<error><code>125003</code></error>'
                state.update(token=state['token'] + '+', data=re.search(r'<dataswitch>(\d)', body)[1])
                page.switch(state['data'] == '1')
                return 200, [('__RequestVerificationToken', state['token'])], '<response>OK</response>'
            return 200, (), f'<response><dataswitch>{state["data"]}</dataswitch></response>'
        page.answer = answer
        self.assertTrue((await self.modem(rm.HiLink, page).rotate()).changed)
        self.assertEqual(state, dict(data='1', token='fresh++', refused=0))

    async def test_data_that_the_owner_turned_off_stays_off(self):
        page = await HuaweiPage().open(self)
        page.data = '0'
        await self.fails('modem_data_off', self.modem(rm.HiLink, page).rotate())
        self.assertNotIn('POST', {call[0] for call in page.calls})

    async def test_old_firmware_with_tokens_in_the_page(self):
        page = await Page().open(self)
        state = dict(data='1', left=['one', 'two'])

        def answer(method, path, headers, body):
            if path == '/':
                return 302, [('Location', page.url + '/html/home.html'), ('Set-Cookie', 'SessionID=x; path=/')], ''
            if path == '/html/home.html':
                return 200, (), ''.join(f'<meta name="csrf_token" content="{token}"/>' for token in state['left'])
            if path != '/api/dialup/mobile-dataswitch' or headers.get('cookie') != 'SessionID=x':
                return 404, (), ''
            if method == 'GET' and '__requestverificationtoken' in headers:
                return 403, (), ''  # A question would spend the token of the next command.
            if method == 'POST':
                self.assertEqual(headers['__requestverificationtoken'], state['left'].pop(0))
                state['left'].append(f'next{len(page.calls)}')
                state['data'] = re.search(r'<dataswitch>(\d)', body)[1]
                page.switch(state['data'] == '1')
                return 200, [('__RequestVerificationToken', state['left'][-1])], '<response>OK</response>'
            return 200, (), f'<response><dataswitch>{state["data"]}</dataswitch></response>'
        page.answer = answer
        self.assertTrue((await self.modem(rm.HiLink, page).rotate()).changed)

    def test_the_known_proof(self):
        # Computed with scram_client_proof of Salamek/huawei-lte-api, a port of the script on the device.
        first, salt = 'aa' * 32, bytes.fromhex('00112233445566778899aabbccddeeff')
        self.assertEqual(
            rm.huawei_proof(PASSWORD, salt, 1000, first, first + 'bb' * 16),
            ('134bbdcff3fe28682642486039edf39f0ce989a157993c44aca724fb316ed15e',
             '208dd4f676c3f845f86e45bddc3f5f072eb7c3ba71a28abb4077e9f287a73eeb'))


class ZtePage(Page):
    def __init__(self, salt='A1B2C3', version='BD_MF79U', fresh='77', user=''):
        super().__init__()
        self.salt, self.version, self.fresh, self.user = salt, version, fresh, user
        self.left, self.cookie, self.commands, self.quiet_after, self.lost = '5', None, [], 0, 0

    def answer(self, method, path, headers, body):
        if headers.get('referer') != self.url + '/index.html':
            return 403, (), ''
        if method == 'GET':
            names = parse_qs(urlsplit(path).query)['cmd'][0].split(',')
            known = dict(LD=self.salt, RD=self.fresh, wa_inner_version=self.version, cr_version='CR1',
                         psw_fail_num_str=self.left, ppp_status='ppp_connected' if self.online else 'ppp_disconnected')
            return 200, (), json.dumps({name: known.get(name, '') for name in names})
        row = {name: values[0] for name, values in parse_qs(body).items()}
        name = row['goformId']
        self.commands.append(name)
        digest = (lambda text: sha(text).upper()) if 'MC888' in self.version else md5
        token = digest(digest(self.version + 'CR1') + self.fresh) if self.fresh else None
        if name != 'LOGIN' and row.get('AD') != token:
            return 200, (), '{"result":"failure"}'
        if name.startswith('LOGIN'):
            if name != ('LOGIN_MULTI_USER' if self.user else 'LOGIN'):
                return 200, (), '{"result":"1"}'
            wanted = sha(sha(PASSWORD).upper() + self.salt).upper() if self.salt else b64(PASSWORD)
            if row['password'] != wanted or row.get('user', '') != self.user:
                self.left = str(int(self.left) - 1)
                return 200, (), '{"result":"3"}'
            self.cookie = 'stok=abc'
            return 200, [('Set-Cookie', 'stok="abc"; path=/')], '{"result":"0"}'
        if self.cookie and headers.get('cookie') != self.cookie:
            return 200, (), '{"result":"failure"}'
        if name == 'LOGOUT':
            self.cookie = None
        elif name == 'CONNECT_NETWORK' and self.lost:
            self.lost -= 1
        else:
            self.switch(name == 'CONNECT_NETWORK')
            self.silent = self.quiet_after if name == 'DISCONNECT_NETWORK' else 0
        return 200, (), '{"result":"success"}'


class ZteTests(WebCase):
    async def test_every_firmware_family(self):
        for options in (dict(), dict(salt='', fresh=''), dict(version='BD_MC888'), dict(user='admin')):
            page = await ZtePage(**options).open(self)
            modem = self.modem(rm.ZteGoform, page, password=PASSWORD, username=options.get('user'))
            self.assertTrue((await modem.rotate()).changed, options)
            self.assertEqual(page.commands, ['LOGIN_MULTI_USER' if page.user else 'LOGIN', 'DISCONNECT_NETWORK',
                                             'CONNECT_NETWORK', 'LOGOUT'])

    async def test_a_router_that_falls_silent_is_waited_for(self):
        page = await ZtePage().open(self)
        page.quiet_after = 5
        self.assertTrue((await self.modem(rm.ZteGoform, page, password=PASSWORD).rotate()).changed)
        self.assertTrue(page.online)
        self.assertEqual(page.silent, 0)

    async def test_a_connect_command_that_was_accepted_and_lost(self):
        page = await ZtePage().open(self)
        page.lost = 2
        self.assertTrue((await self.modem(rm.ZteGoform, page, password=PASSWORD).rotate()).changed)
        self.assertEqual(page.commands.count('CONNECT_NETWORK'), 3)

    async def test_the_last_login_attempt_is_never_spent(self):
        page = await ZtePage().open(self)
        modem = self.modem(rm.ZteGoform, page, password='other')
        await self.fails('modem_password_wrong', modem.rotate())
        self.assertEqual(page.left, '4')
        page.left = '1'
        await self.fails('modem_locked', modem.rotate())
        self.assertEqual(page.commands, ['LOGIN'])

    async def test_disconnected_by_the_owner(self):
        page = await ZtePage().open(self)
        page.online = False
        await self.fails('modem_data_off', self.modem(rm.ZteGoform, page, password=PASSWORD).rotate())
        self.assertFalse(page.online)


class KeeneticPage(Page):
    """KeeneticOS. `record` is the 5.2 sign-in, `old` the challenge that every version has."""

    def __init__(self, record=False, offer=False, old=True):
        super().__init__()
        self.record, self.offer, self.old, self.signed, self.commands = record, offer or record, old, False, []
        self.count = self.wrong = 0
        self.rows = dict(UsbLte0=dict(id='UsbLte0', state='up', link='up', defaultgw=True),
                         ISP=dict(id='ISP', state='up', defaultgw=False))

    def answer(self, method, path, headers, body):
        value = json.loads(body) if body else None
        if path == '/auth' and method == 'GET':
            if self.signed and headers.get('cookie') == f'session={self.count}':
                return 200, (), ''
            if headers.get('cookie'):
                return 403, (), ''  # A spent session gets no new challenge.
            self.count += 1
            offers = [('WWW-Authenticate', 'x-ndw2-interactive realm="K"')]
            if self.offer:
                offers.append(('WWW-Authenticate', 'x-ndw4-interactive realm="K", endpoint="/auth/ndw4"'))
            return 401, [('Set-Cookie', f'session={self.count}; HttpOnly'), ('X-NDM-Realm', 'K'),
                         ('X-NDM-Challenge', f'nonce{self.count}'), *offers], ''
        if headers.get('cookie') != f'session={self.count}':
            return 401, (), ''
        if path == '/auth':
            wanted = sha(f'nonce{self.count}' + md5(f'admin:K:{PASSWORD}'))
            self.signed = self.old and value == dict(login='admin', password=wanted)
            self.wrong += not self.signed
            return 200 if self.signed else 401, (), ''
        if path == '/auth/ndw4':
            status, reply = self.ndw4(value)
            return status, [('X-NDM-Data', b64(json.dumps(reply)))] if reply is not None else [], ''
        if not self.signed:
            return 401, (), ''
        if path == '/rci/show/interface':
            return 200, (), json.dumps(self.rows)
        self.commands.append((path, value))
        if path == '/rci/':
            row = value[0]['interface']
            if row['name'] not in self.rows:
                return 200, (), '[{"interface":{"status":[{"status":"error","code":"1"}]}}]'
            self.switch('up' in row)
        else:
            self.blind = 3
            self.switch(False)
            self.switch(True)
        return 200, (), '[{"interface":{"status":[{"status":"message"}]}}]'

    def ndw4(self, value):
        """The router side with its own arithmetic: it knows only the stored and the server key."""
        from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
        salt = b'0123456789abcdef'
        salted = Argon2id(salt=salt, length=64, iterations=2, lanes=1, memory_cost=64).derive(PASSWORD.encode())
        stored = hashlib.sha3_512(hmac.new(salted, b'NDW4 Interactive Client Key', 'sha3_512').digest()).digest()
        server = hmac.new(salted, b'NDW4 Interactive Server Key', 'sha3_512').digest()

        def proves(proof, text):
            mask = hmac.new(stored, text.encode(), 'sha3_512').digest()
            return hashlib.sha3_512(bytes(a ^ b for a, b in zip(b64decode(proof), mask))).digest() == stored
        if 'proof' in value:
            first, final = self.nonce, value['nonce']
            self.said = (f'login1=admin,nonce1={first};iter2=2,memcost2=64,nonce2={final},salt2={b64(salt)};'
                         f'login3=admin,nonce3={final}')
            self.proved, self.sign = proves(value['proof'], self.said), b64(hmac.new(server, self.said.encode(),
                                                                                    'sha3_512').digest())
            self.wrong += not self.proved
            return 200, dict(signature=self.sign)
        if 'signature-proof' in value:
            self.signed = self.proved and proves(value['signature-proof'], f'{self.said};signature4={self.sign}')
            return 200 if self.signed else 401, {}
        if not self.record:
            return 401, None
        self.nonce = value['nonce']
        return 401, dict(nonce=self.nonce + 'router', salt=b64(salt), iter=2, memcost='64')


class KeeneticTests(WebCase):
    async def test_the_pause_belongs_to_the_device_and_not_to_the_object(self):
        page = await KeeneticPage().open(self)
        page.rows['UsbLte1'] = dict(state='up')
        first, second, other = (self.modem(rm.Keenetic, page, name, password=PASSWORD, min_interval=60)
                                for name in ('UsbLte0', 'UsbLte0', 'UsbLte1'))
        self.assertTrue((await first.rotate()).changed)
        self.assertEqual((await second.rotate()).state, 'wait')
        self.assertEqual((second.wait > 50, other.wait), (True, 0))

    async def test_every_sign_in(self):
        for options in (dict(), dict(record=True, old=False), dict(offer=True)):
            page = await KeeneticPage(**options).open(self)
            modem = self.modem(rm.Keenetic, page, 'UsbLte0', password=PASSWORD)
            self.assertTrue((await modem.rotate()).changed, options)
            self.assertEqual(page.commands, [('/rci/', [{'interface': {'name': 'UsbLte0', 'down': True}}]),
                                             ('/rci/', [{'interface': {'name': 'UsbLte0', 'up': True}}])])
            self.assertNotIn(PASSWORD, str(page.calls))

    async def test_a_wrong_password_is_sent_once(self):
        for options in (dict(), dict(record=True)):
            page = await KeeneticPage(**options).open(self)
            await self.fails('modem_password_wrong',
                             self.modem(rm.Keenetic, page, 'UsbLte0', password='other').rotate())
            self.assertEqual((page.wrong, page.commands), (1, []))

    async def test_a_new_sign_in_that_cannot_be_finished(self):
        page = await KeeneticPage(record=True).open(self)
        page.ndw4 = lambda value: (500, None) if 'proof' in value else (
            401, dict(nonce=value['nonce'] + 'router', salt=b64(b'0' * 16), iter=2, memcost=64))
        with mock.patch('cryptography.hazmat.primitives.kdf.argon2.Argon2id', side_effect=UnsupportedAlgorithm('')):
            await self.fails('modem_unsupported', self.modem(rm.Keenetic, page, 'UsbLte0', password=PASSWORD).rotate())
        await self.fails('modem_reply', self.modem(rm.Keenetic, page, 'UsbLte0', password=PASSWORD).rotate())
        self.assertEqual(page.commands, [])

    async def test_power_is_one_command_that_the_router_finishes_itself(self):
        page = await KeeneticPage().open(self)
        page.rows['UsbLte0']['state'] = 'down'  # A hung modem may need exactly this.
        modem = self.modem(rm.Keenetic, page, 'UsbLte0', password=PASSWORD, method='power')
        self.assertTrue((await modem.rotate()).changed)
        self.assertEqual(page.commands, [('/rci/parse', 'interface UsbLte0 usb power-cycle 1000')])

    async def test_a_rejected_command_has_status_200(self):
        page = await KeeneticPage().open(self)
        modem = self.modem(rm.Keenetic, page, 'UsbLte0', password=PASSWORD)
        await self.fails('modem_name', self.modem(rm.Keenetic, page, 'UsbQmi0', password=PASSWORD).rotate())
        await modem._inspect()
        del page.rows['UsbLte0']
        await self.fails('modem_refused', modem._switch(False))

    async def test_another_provider_line_of_the_router_is_a_spare_exit(self):
        page = await KeeneticPage().open(self)
        modem = self.modem(rm.Keenetic, page, 'UsbLte0', password=PASSWORD, routes=lambda: BACKUP[:1])
        await self.fails('modem_only_exit', modem.rotate())
        page.rows['UsbLte0']['defaultgw'] = False
        page.rows['Wireguard0'] = dict(id='Wireguard0', state='up', defaultgw=True)  # It runs over this very modem.
        await self.fails('modem_only_exit', modem.rotate())
        page.rows['ISP']['defaultgw'] = True
        self.assertEqual((await modem.preview())['exit'], 'backup')
        self.assertTrue((await modem.rotate()).changed)


class OpenWrtPage(Page):
    def __init__(self, exec_allowed=True):
        super().__init__()
        self.exec_allowed, self.commands, self.session = exec_allowed, [], 'ab' * 16
        # What uqmi leaves: the interface itself has no route, and its dynamic child has.
        way = [dict(target='0.0.0.0', mask=0, nexthop='10.0.0.1')]
        self.rows = [dict(interface='loopback', up=True, l3_device='lo', device='lo', route=[]),
                     dict(interface='wwan', up=True, autostart=True, l3_device='wwan0', device='wwan0', route=[]),
                     dict(interface='wwan_4', up=True, dynamic=True, l3_device='wwan0', device='wwan0', route=way)]

    def answer(self, method, path, headers, body):
        doc = json.loads(body)
        session, name, call, fields = doc['params']

        def result(*values):
            return 200, (), json.dumps(dict(jsonrpc='2.0', id=doc['id'], result=list(values)))
        if (name, call) == ('session', 'login'):
            if session != '0' * 32 or (fields['username'], fields['password']) != ('root', PASSWORD):
                return result(6)
            return result(0, dict(ubus_rpc_session=self.session))
        if session != self.session:
            return 200, (), json.dumps(dict(jsonrpc='2.0', id=1, error=dict(code=-32002, message='Access denied')))
        if (name, call) == ('network.interface', 'dump'):
            return result(0, dict(interface=self.rows))
        if name == 'file' and not self.exec_allowed:
            return result(6)
        self.commands.append((fields['command'], *fields['params']) if name == 'file' else (call, fields['interface']))
        self.switch(self.commands[-1][0].endswith('up'))
        return result(0, dict(code=0)) if name == 'file' else result(0)


class OpenWrtTests(WebCase):
    async def test_luci_rights_and_narrower_rights(self):
        for allowed, commands in ((True, [('/sbin/ifdown', 'wwan'), ('/sbin/ifup', 'wwan')]),
                                  (False, [('down', 'wwan'), ('up', 'wwan')])):
            page = await OpenWrtPage(allowed).open(self)
            self.assertTrue((await self.modem(rm.OpenWrt, page, 'wwan', password=PASSWORD).rotate()).changed)
            self.assertEqual(page.commands, commands)

    async def test_refusals(self):
        page = await OpenWrtPage().open(self)
        await self.fails('modem_password_wrong', self.modem(rm.OpenWrt, page, 'wwan', password='other').rotate())
        await self.fails('modem_password', self.modem(rm.OpenWrt, page, 'wwan').rotate())
        await self.fails('modem_name', self.modem(rm.OpenWrt, page, 'wan', password=PASSWORD).rotate())
        page.rows[1].update(up=False, autostart=False)
        await self.fails('modem_data_off', self.modem(rm.OpenWrt, page, 'wwan', password=PASSWORD).rotate())
        self.assertEqual(page.commands, [])

    async def test_a_second_provider_line(self):
        page = await OpenWrtPage().open(self)
        modem = self.modem(rm.OpenWrt, page, 'wwan', password=PASSWORD, routes=lambda: BACKUP[:1])
        self.assertEqual((await modem.preview())['exit'], 'only')
        way = [dict(target='0.0.0.0', mask=0, nexthop='192.0.2.1')]
        page.rows += [dict(interface='vpn', up=True, l3_device='wg0', device='wg0', route=way),
                      dict(interface='lte', up=True, l3_device='wwan0', device='wwan0', route=way),
                      dict(interface='wan', up=False, device='eth1', route=[])]
        self.assertEqual((await modem.preview())['exit'], 'only')  # A tunnel over the modem and an alias of it.
        del page.rows[-2]
        del page.rows[1]['l3_device'], page.rows[1]['device']
        page.rows[2].update(l3_device='wwan0m1', device='wwan0m1')
        self.assertEqual((await modem.preview())['exit'], 'only')  # A modem that is just coming up.
        page.rows[-1].update(up=True, l3_device='eth1', route=way)
        self.assertEqual((await modem.preview())['exit'], 'backup')


class RequestTests(WebCase):
    async def test_a_redirect_never_carries_the_session_to_another_host(self):
        other = await Page().open(self)
        page = await Page().open(self)
        page.answer = lambda *_: (302, [('Location', other.url + '/x'), ('Set-Cookie', 'session=1')], '')
        await self.fails('modem_redirect', rm._Web(page.url).call('/'))
        page.answer = lambda *_: (302, [('Location', '/again')], '')
        await self.fails('modem_redirect', rm._Web(page.url).call('/'))
        self.assertEqual((other.calls, len(page.calls)), ([], 5))

    async def test_an_endless_or_missing_answer(self):
        page = await Page().open(self)
        page.answer = lambda *_: (200, (), 'x' * 5000)
        with mock.patch.object(rm, 'MAX_REPLY', 4999):
            await self.fails('modem_reply', rm._Web(page.url).call('/'))
        page.silent = 1
        await self.fails('modem_unreachable', rm._Web(page.url).call('/'))
        with socket.socket() as gone:
            gone.bind(('127.0.0.1', 0))
            url = 'http://127.0.0.1:%d' % gone.getsockname()[1]
        await self.fails('modem_unreachable', rm._Web(url).call('/'))

    async def test_nothing_is_logged(self):
        page = await ZtePage(salt='').open(self)
        with self.assertLogs(level=logging.DEBUG) as logs:
            logging.getLogger('test').debug('start')
            await self.modem(rm.ZteGoform, page, password=PASSWORD).rotate()
        text = '\n'.join(logs.output)
        self.assertNotIn(b64(PASSWORD), text)
        self.assertNotIn(PASSWORD, text)
        self.assertNotIn('stok', text)  # The cookie of the session is worth as much as the password.


TOOL = '''\
#!{python} -IS
import json, os, sys, time
home = os.path.dirname(os.path.abspath(__file__))
name, args = os.path.basename(__file__), sys.argv[1:]
with open(home + '/state.json') as file:
    state = json.load(file)
def save():
    with open(home + '/state.json', 'w') as file:
        json.dump(state, file)
def fail(text):
    sys.exit(text)
with open(home + '/log', 'a') as file:
    print(name, *args, file=file)
line = ' '.join(args)
print(state.get('warning', ''), file=sys.stderr)
for text, reply in state.get('fail', {{}}).items():
    if text in name + ' ' + line:
        if reply == 'hang':
            time.sleep(30)
        fail(reply)
{body}
'''
MODEM = '''\
path, bearer = '/org/freedesktop/ModemManager1/Modem/3', '/org/freedesktop/ModemManager1/Bearer/7'
yes = lambda value: 'yes' if value else 'no'
if name == 'nmcli':
    if not state['nm']:
        fail("Error: Device 'cdc-wdm0' not found.")
    if 'show' in args:
        print(state['nm'])
    else:
        if not state['radio']:
            fail('Error: Connection activation failed: No suitable device found')
        state['up'] = 'up' in args
        save()
elif line == '-m any --output-json':
    print(json.dumps(dict(modem={'3gpp': {}, 'dbus-path': path, 'generic': {
        'state': 'connected' if state['up'] else 'registered', 'primary-port': 'cdc-wdm0', 'bearers': [bearer],
        'ports': ['cdc-wdm0 (qmi)', 'wwan0 (net)', 'ttyUSB0 (at)']}})))
elif line == '-b ' + bearer + ' --output-json':
    print(json.dumps(dict(bearer=dict(status=dict(connected=yes(state['up']), interface='wwan0')))))
elif line in ('-b ' + bearer + ' --disconnect', '-b ' + bearer + ' --connect'):
    if not state['radio']:
        fail('error: modem not enabled')
    state['up'] = args[-1] == '--connect'
    save()
elif line in ('-m ' + path + ' --disable', '-m ' + path + ' --enable'):
    state['radio'] = args[-1] == '--enable'
    state['up'] = state['up'] and state['radio']
    save()
else:
    fail('error: unexpected ' + line)
'''
PHONE = '''\
if args == ['start-server']:
    sys.exit()
if args[:2] != ['-s', 'R58M'] and args[:1] != ['-d']:
    fail('error: device not found')
args = args[2:] if args[0] == '-s' else args[1:]
if args == ['get-state']:
    print('device')
    sys.exit()
command = args[1]
if command == 'settings list global':
    print('adb_enabled=1\\nmobile_data=0\\nmobile_data1=%d\\nmobile_data2=0' % state['data'])
    print('multi_sim_data_call=%d' % state.get('sim', 1))
elif command == 'ip -o -4 addr show':
    print('1: lo    inet 127.0.0.1/8 scope host lo\\n9: rndis0    inet 192.168.42.129/24 brd 192.168.42.255')
elif command.startswith('svc data '):
    state['data'] = command == 'svc data enable'
elif command.startswith('cmd connectivity airplane-mode'):
    if state['old']:
        print('Unknown command: airplane-mode')
    elif command.endswith('able'):
        state['plane'] = command.endswith('enable')
    else:
        print(state.get('odd', 'enabled') if state['plane'] else 'disabled')
else:
    fail('unexpected ' + command)
save()
'''


@unittest.skipUnless(os.name == 'posix', 'the stand-ins are scripts')
class ProgramTests(Case):
    def tools(self, body, names, **state):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.set(**state)
        for name in names:
            tool = self.home / name
            tool.write_text(TOOL.format(python=sys.executable, body=textwrap.dedent(body)))
            tool.chmod(0o700)
            yield str(tool)

    def set(self, **state):
        (self.home / 'state.json').write_text(json.dumps(state))

    def state(self):
        return json.loads((self.home / 'state.json').read_text())

    def log(self):
        """The changing commands only, and a clean journal for the next step."""
        path = self.home / 'log'
        lines = path.read_text().splitlines() if path.exists() else []
        path.unlink(missing_ok=True)
        reads = ('--output-json', ' show ', 'start-server', 'get-state', 'settings list', 'ip -o', '|| true')
        return [line for line in lines if not any(text in line for text in reads)]

    def manager(self, nm='', method='data', routes=(rm.Route('wwan0', None), rm.Route('eth0', '192.0.2.1')), **state):
        mmcli, nmcli = self.tools(MODEM, ('mmcli', 'nmcli'), up=True, radio=True, nm=nm, **state)
        return rm.ModemManager('any', method, mmcli=mmcli, nmcli=nmcli, **dict(FAST, routes=lambda: list(routes)))

    async def test_bearers_of_modemmanager(self):
        modem = self.manager()
        self.assertEqual((await modem.rotate()).state, 'unverified')
        bearer = 'mmcli -b /org/freedesktop/ModemManager1/Bearer/7 '
        self.assertEqual(self.log(), [bearer + '--disconnect', bearer + '--connect'])
        self.assertTrue(self.state()['up'])

    async def test_networkmanager_owns_the_connection(self):
        uuid = '12345678-1234-1234-1234-123456789abc'
        modem = self.manager(uuid, 'airplane')
        await modem.rotate()
        path = '/org/freedesktop/ModemManager1/Modem/3'
        self.assertEqual(self.log(), [
            f'nmcli --wait 90 connection down uuid {uuid}', f'mmcli -m {path} --disable', f'mmcli -m {path} --enable',
            f'nmcli --wait 90 connection up uuid {uuid} ifname cdc-wdm0'])
        self.assertTrue(self.state()['up'] and self.state()['radio'])
        # A warning must not hide the owner of the connection, or its address and routes would not come back.
        modem = self.manager(uuid, warning="Warning: nmcli (1.42.4) and NetworkManager (1.40.0) versions don't match.")
        await modem.rotate()
        self.assertEqual([line.split()[0] for line in self.log()], ['nmcli', 'nmcli'])

    async def test_the_modem_as_the_only_exit(self):
        modem = self.manager(routes=[rm.Route('wwan0', None)])
        self.assertEqual((await modem.preview())['exit'], 'only')
        await self.fails('modem_only_exit', modem.rotate())
        self.assertEqual(self.log(), [])

    async def test_missing_rights(self):
        denied = 'GDBus.Error:org.freedesktop.ModemManager1.Error.Core.Unauthorized: PolicyKit authorization failed'
        modem = self.manager(fail={'--disconnect': denied})
        await self.fails('modem_permission', modem.rotate())
        self.assertEqual(len(self.log()), 1, 'nothing changed, so nothing is connected again')
        # The connection went down and only the second command was refused: now it has to come back.
        modem = self.manager('12345678-1234-1234-1234-123456789abc', 'airplane', fail={'--disable': denied})
        await self.fails('modem_permission', modem.rotate())
        self.assertTrue(self.state()['up'])

    async def test_no_modem_no_connection_no_program(self):
        await self.fails('modem_missing', self.manager(fail={'mmcli': "error: couldn't find modem"}).rotate())
        modem = self.manager()
        for profile in ('', '12345678-1234-1234-1234-123456789abc'):
            self.set(up=False, radio=True, nm=profile)
            await self.fails('modem_data_off', modem.rotate())
        await self.fails('modem_tool_missing', rm.ModemManager(mmcli=str(self.home / 'none'), **FAST).rotate())
        await self.fails('modem_tool_missing', rm.ModemManager(mmcli='pw-no-such-program', **FAST).rotate())

    def test_a_program_is_found_without_the_path_of_a_terminal(self):
        adb, = self.tools(PHONE, ('adb',))
        folder = self.home / {'darwin': 'Library/Android/sdk'}.get(sys.platform, 'Android/Sdk') / 'platform-tools'
        folder.mkdir(parents=True)
        os.rename(adb, folder / 'adb')
        real = os.path.isfile  # This computer may have an adb of its own in the usual places.
        with mock.patch.dict(os.environ, HOME=str(self.home), PATH='/usr/bin:/bin'), \
                mock.patch('os.path.isfile', lambda path: path.startswith((str(self.home), '.')) and real(path)):
            self.assertEqual(rm._program('adb'), str(folder / 'adb'))
            os.environ.update(HOME='/nonexistent', PATH=f'/usr/bin:{folder}')
            self.assertEqual(rm._program('adb'), str(folder / 'adb'))
            # A program that lies in the current folder must never run instead.
            os.environ.update(PATH='.:/usr/bin')
            with contextlib.chdir(folder):
                self.assertTrue(os.path.isabs(rm._program('adb')))

    async def test_a_hung_program_is_stopped(self):
        tool, = self.tools(PHONE, ('adb',), fail={'get-state': 'hang'})
        started = time.monotonic()
        await self.fails('modem_timeout', rm._run(tool, '-d', 'get-state', timeout=.2))
        self.assertLess(time.monotonic() - started, 5)

    def phone(self, method='data', serial='R58M', routes=(), **state):
        adb, = self.tools(PHONE, ('adb',), **{**dict(data=1, plane=False, old=False), **state})
        return rm.AndroidPhone(serial, method, adb=adb, **dict(FAST, routes=lambda: list(routes) or BACKUP))

    async def test_mobile_data_of_a_phone(self):
        for serial, target in (('R58M', '-s R58M'), (None, '-d')):
            await self.phone(serial=serial).rotate()
            self.assertEqual(self.log(), [f'adb {target} shell svc data {word}' for word in ('disable', 'enable')])
            self.assertTrue(self.state()['data'])
        await self.fails('modem_data_off', self.phone(data=0).rotate())
        # Data is on for the first SIM card only, and the command would switch it on for the second.
        await self.fails('modem_data_off', self.phone(sim=2).rotate())
        await self.phone(sim=-1).rotate()

    async def test_airplane_mode_of_a_phone(self):
        await self.phone('airplane').rotate()
        self.assertEqual([line.rpartition(' ')[2] for line in self.log()], ['enable', 'disable'])
        self.assertFalse(self.state()['plane'])
        await self.fails('modem_unsupported', self.phone('airplane', odd='WARNING: linker').rotate())
        self.assertEqual([line.rpartition(' ')[2] for line in self.log()], ['enable', 'disable'])
        self.assertFalse(self.state()['plane'], 'the mode was on already when the phone gave a strange answer')
        await self.fails('modem_data_off', self.phone('airplane', plane=True).rotate())
        await self.fails('modem_unsupported', self.phone('airplane', old=True).rotate())
        self.assertEqual(self.log(), [])
        for serial in ('192.168.1.7:5555', 'adb-R58M-x1y2z3._adb-tls-connect._tcp'):
            rm.AndroidPhone(serial)
            with self.assertRaises(UnblockError) as caught:
                rm.AndroidPhone(serial, 'airplane')
            self.assertEqual(caught.exception.code, 'modem_adb_wireless')

    async def test_a_tethered_phone_is_found_in_the_routes(self):
        modem = self.phone(routes=[rm.Route('en8', '192.168.42.129')])
        await self.fails('modem_only_exit', modem.rotate())
        self.assertEqual((await self.phone(routes=[rm.Route('en0', '192.0.2.1')]).preview())['exit'], 'separate')

    async def test_messages_of_adb(self):
        for text, code in (('error: device unauthorized.', 'modem_permission'),
                           ('error: device offline', 'modem_missing'),
                           ('error: no devices/emulators found', 'modem_missing'),
                           ('error: more than one device/emulator', 'modem_adb_many')):
            await self.fails(code, self.phone(fail={'get-state': text}).rotate())


if __name__ == '__main__':
    unittest.main()
