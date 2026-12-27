"""Own proxies from a seller's letter to an open site, with everything that goes wrong on the way."""
from __future__ import annotations

import asyncio
import base64
from contextlib import suppress
import json
import os
import logging
import ssl
import subprocess
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.terminal import cli, texts as service_texts
from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.nodes import formats, proxy_check
from proxy_workbench.unblock.service import jobs as service_jobs, proxies as service_proxies
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.nodes.store import HISTORY, NETWORKS, Store
from tests.unblock.service import test_unblock_service as base
from tests.unblock.test_unblock_cli import Case as CommandLine
from tests.unblock.nodes.test_unblock_proxies import Lab, LiveTests as Live, SITE
from tests.unblock.service.test_unblock_service import link, until


LOGIN, WORD = 'customer-bob-cc-de-sessid-a1', 'p@ss:w#rd/1'


def read(text):
    rows, skipped, rest = formats.split_plain(text)
    return ([(row.host, row.port, row.username, row.password, row.kind, row.country) for row in rows],
            [(row.line, row.code) for row in skipped], rest.strip())


class SpellingTests(unittest.TestCase):
    def test_one_proxy_in_every_usual_spelling(self):
        for text in ('1.2.3.4:8080:bob:pw', 'bob:pw@1.2.3.4:8080', 'bob:pw:1.2.3.4:8080', '1.2.3.4:8080@bob:pw',
                     '1.2.3.4 8080 bob pw', '1.2.3.4\t8080\tbob\tpw', '1.2.3.4;8080;bob;pw', '1.2.3.4,8080,bob,pw',
                     '1.2.3.4|8080|bob|pw', '1.2.3.4:8080 bob:pw', '1.2.3.4:8080\tbob\tpw', '"1.2.3.4:8080:bob:pw",',
                     '1. 1.2.3.4:8080:bob:pw', '- 1.2.3.4:8080:bob:pw', 'bob pw 1.2.3.4 8080',
                     'IP: 1.2.3.4 Port: 8080 Login: bob Password: pw', 'Адрес: 1.2.3.4\nПорт: 8080\nЛогин: bob\nПароль: pw',
                     'host,port,user,pass\n1.2.3.4,8080,bob,pw', '{"ip":"1.2.3.4","port":8080,"login":"bob","password":"pw"}',
                     '{"results":[{"proxy_address":"1.2.3.4","port":"8080","username":"bob","password":"pw"}]}'):
            self.assertEqual(read(text), ([('1.2.3.4', 8080, 'bob', 'pw', None, None)], [], ''), text)

    def test_what_the_line_says_about_the_kind_and_the_country(self):
        for text, kind, country in (
                ('socks5 1.2.3.4 1080 bob pw', 'socks5', None), ('1.2.3.4:1080:bob:pw SOCKS5', 'socks5', None),
                ('socks5://1.2.3.4:1080:bob:pw', 'socks5', None), ('http://bob:pw:1.2.3.4:1080', 'http', None),
                ('https://1.2.3.4:1080:bob:pw', 'https', None), ('HTTPS 1.2.3.4:1080:bob:pw', None, None),
                ('1.2.3.4:1080:bob:pw US', None, 'US'), ('1.2.3.4:1080:bob:pw # Germany, Berlin', None, 'DE'),
                ('1.2.3.4:1080:bob:pw (Нидерланды)', None, 'NL'), ('US 1.2.3.4:1080:bob:pw', None, 'US'),
                ('ip;port;login;password;type;country\n1.2.3.4;1080;bob;pw;SOCKS5;DE', 'socks5', 'DE'),
                ('https://t.me/socks?server=1.2.3.4&port=1080&user=bob&pass=pw', 'socks5', None),
                ('curl -x http://bob:pw@1.2.3.4:1080 https://ipinfo.io', 'http', None)):
            self.assertEqual(read(text)[0], [('1.2.3.4', 1080, 'bob', 'pw', kind, country)], text)
        self.assertEqual(read('1.2.3.4:80 US 120ms elite')[0], [('1.2.3.4', 80, None, None, None, 'US')])
        self.assertEqual(read('1.2.3.4:80#DE')[0], [('1.2.3.4', 80, None, None, None, 'DE')])
        text = 'IP: 1.2.3.4\nПорт (HTTP): 8000\nПорт (SOCKS5): 8001\nЛогин: bob\nПароль: pw'
        self.assertEqual(read(text)[0], [('1.2.3.4', 8000, 'bob', 'pw', 'http', None), ('1.2.3.4', 8001, 'bob', 'pw', 'socks5', None)])

    def test_logins_with_a_session_and_passwords_with_signs(self):
        for text in (f'gate.example.com:7000:{LOGIN}:{WORD}', f'{LOGIN}:{WORD}@gate.example.com:7000',
                     f'gate.example.com:7000 {LOGIN} {WORD}', f'http://{LOGIN}:{WORD}@gate.example.com:7000'):
            row, = read(text)[0]
            self.assertEqual(row[:4], ('gate.example.com', 7000, LOGIN, WORD), text)
        row, = read('http://bob:p%40ss@gate.example.com:7000')[2].splitlines()
        self.assertEqual(formats.parse(row).nodes[0].options['password'], 'p@ss')       # An ordinary link stays one.

    def test_a_login_is_never_taken_for_a_country_or_a_comment(self):
        """"k3DE8s" was read as Germany: the login vanished, and the person was told to paste it."""
        for user, word in (('bob', 'k3DE8s#x'), ('US12345', 'pw'), ('user1DE', 'ab-US-1'), ('bob', '#pass1'), ('bob', '-pw'),
                           ('bob', '(x)y'), ('bob', '<x'), ('proxy', 'pw')):
            for form in ('1.2.3.4 80 {} {}', '1.2.3.4:80 {} {} Germany', '1.2.3.4;80;{};{}', '1.2.3.4\t80\t{}\t{}', '1.2.3.4:80 {}:{}',
                         '{}:{}@1.2.3.4:80', '{}:{}:1.2.3.4:80', 'http://1.2.3.4:80 {} {}'):
                rows, skipped, rest = read(form.format(user, word))
                self.assertEqual(([row[:4] for row in rows], skipped, rest), ([('1.2.3.4', 80, user, word)], [], ''), form)
        for text in ('Germany Berlin elite', 'South Korea', 'US 120ms elite', '- Germany', '(Texas, USA)', 'Berlin (Germany)',
                     'Moscow Russia', 'elite'):
            row, = read(f'1.2.3.4:80 {text}')[0]
            self.assertIsNone(row[2], text)

    def test_lines_of_mobile_proxies_of_chats_and_of_accounts(self):
        change = 'https://change.example/reboot?key=abc'
        for text in (f'1.2.3.4:80:bob:pw {change}', f'1.2.3.4:80:bob:pw[{change}]', f'http://bob:pw@1.2.3.4:80[{change}]',
                     f'http://1.2.3.4:80:bob:pw [{change}]', '\u2705 1.2.3.4:80:bob:pw', '\U0001f1e9\U0001f1ea 1.2.3.4:80:bob:pw',
                     'curl -x 1.2.3.4:80 -U bob:pw https://site.example/a', 'curl -i --proxy-user "bob:pw" --proxy "http://1.2.3.4:80" -k x'):
            rows, skipped, rest = read(text)
            self.assertEqual(([row[:4] for row in rows], skipped, rest), ([('1.2.3.4', 80, 'bob', 'pw')], [], ''), text)
        self.assertEqual(read('\U0001f1e9\U0001f1ea 1.2.3.4:80')[0][0][5], 'DE')
        for text in ('Server: 1.2.3.4\nPort: 8388\nPassword: pw\nMethod: aes-256-gcm', 'My keys https://sub.example/a?b=c'):
            self.assertEqual(read(text), ([], [], text))            # A key of Shadowsocks is no proxy.

    def test_a_line_that_is_no_proxy_is_not_swallowed(self):
        for text in ('Proxy: gate:closed', 'Server: see:mail'):
            self.assertEqual(read(text), ([], [], text))

    def test_a_long_key_instead_of_a_login_in_a_link(self):
        for text in ('http://long-key@1.2.3.4:80', 'http://long-key:@1.2.3.4:80/'):
            row, = formats.split_plain(text)[0]
            node = service_proxies.plain_node(row, row.kind)
            self.assertEqual(node.options['headers'], {'Proxy-Authorization': 'Basic ' + base64.b64encode(b'long-key:').decode()})

    def test_a_login_that_looks_like_an_address_has_two_readings(self):
        row, = formats.split_plain('john.doe:8080:abc@h.example.org:99')[0]
        self.assertEqual((row.host, row.port, row.username), ('h.example.org', 99, 'john.doe'))
        self.assertEqual((row.other.host, row.other.port), ('john.doe', 8080))
        self.assertNotIn('abc', repr(row))

    def test_what_cannot_work_is_named(self):
        for text, code in (('socks4://1.2.3.4:1080', 'socks4_unsupported'), ('1.2.3.4:1080 SOCKS4', 'socks4_unsupported'),
                           ('tg://proxy?server=1.2.3.4&port=443&secret=ee00', 'telegram_proxy'),
                           ('2001:db8::1:1080', 'ipv6_brackets')):
            self.assertEqual(read(text), ([], [(1, code)], ''), text)

    def test_files_of_clients_are_left_alone(self):
        clash = 'proxies:\n  - name: a\n    type: ss\n    server: 1.2.3.4\n    port: 443\n    cipher: aes-128-gcm\n    password: x\n'
        for text in (clash, clash.partition('\n')[2], '[Interface]\nAddress = 10.0.0.2/32\n[Peer]\nEndpoint = 1.2.3.4:51820',
                     json.dumps(dict(outbounds=[dict(type='socks', tag='a', server='1.2.3.4', server_port=1080)])),
                     json.dumps(dict(servers=[dict(server='1.2.3.4', server_port=8388, password='x', method='aes-128-gcm')]))):
            self.assertEqual(read(text)[:2], ([], []), text)
            self.assertEqual(read(text)[2], text.strip())

    def test_cells_sentences_and_kinds_beside_the_address(self):
        one = [('1.2.3.4', 80, 'bob', 'word')]
        for text in ('socks5:1.2.3.4:80:bob:word', '[socks5] 1.2.3.4:80:bob:word', '1.2.3.4:80 login bob password word',
                     '1.2.3.4:80 login: bob password: word', 'IP: 1.2.3.4 | Port: 80 | Login: bob | Password: word',
                     'Мой прокси: https://t.me/socks?server=1.2.3.4&port=80&user=bob&pass=word',
                     'Ваш прокси:\n\n1.2.3.4\n80\nbob\nword\n\nСпасибо!', '1.2.3.4\n80\nbob\nword\nsocks5',
                     'Proxy IP: 1.2.3.4\nProxy Port: 80\nProxy User: bob\nProxy Pass: word',
                     'IP — 1.2.3.4\nПорт — 80\nЛогин — bob\nПароль — word', 'Ваш прокси http://bob:word@1.2.3.4:80 до мая'):
            self.assertEqual([row[:4] for row in read(text)[0]], one, text)
        for text, rows in (('1.2.3.4:80\nbob:word\n1.2.3.5:81\neve:more', [*one, ('1.2.3.5', 81, 'eve', 'more')]),
                           ('1.2.3.4\n80\n1.2.3.5\n81', [('1.2.3.4', 80, None, None), ('1.2.3.5', 81, None, None)])):
            self.assertEqual([row[:4] for row in read(text)[0]], rows, text)
        row, = formats.split_plain('Hello\nIP: 1.2.3.4\nPort: 80\nCountry: United States\nLogin: bob\nPassword: word')[0]
        self.assertEqual((row.line, row.last, row.country), (2, 6, 'US'))

    def test_what_only_looks_like_a_proxy_stays_in_the_text(self):
        for text in ('see http://example.org:8080 now', '1.2.3.4:80:bob:', 'Login: bob\nPassword: word',
                     'Address: vps.example.com\nPort: 22\nUser: root\nPassword: word', 'https://sub.example/a?user=b&pass=c&host=1.2.3.4&port=80',
                     'vless://b831381d-6324-4d53-ad4f-8cda48b30811@1.2.3.4:443?security=tls#1.2.3.4:443'):
            self.assertEqual(read(text)[:2], ([], []), text)
        self.assertEqual(read('Type: SOCKS4\nIP: 1.2.3.4\nPort: 80')[:2], ([], [(1, 'socks4_unsupported')]))

    def test_several_in_a_line_and_a_long_list(self):
        self.assertEqual([row[0] for row in read('1.2.3.4:80, 5.6.7.8:80 9.9.9.9:80')[0]], ['1.2.3.4', '5.6.7.8', '9.9.9.9'])
        start = time.monotonic()
        text = '\n'.join(f'10.{n >> 8}.{n & 255}.1:8080:user{n}:pass{n} Germany' for n in range(3000))
        self.assertEqual(len(read(text)[0]), 3000)
        self.assertLess(time.monotonic() - start, 5)


class TurnTests(unittest.TestCase):
    def test_the_next_server_in_turn(self):
        def row(ident, source='personal', ok=True):
            return dict(id=ident, source=source, enabled=True, last=None if ok is None else dict(ok=ok))
        state = dict(nodes=[row('a'), row('b', ok=False), row('c'), row('d', 'public'), row('e', ok=None)],
                     session=dict(current=dict(id='c')))
        for own, found, wanted in ((False, False, 'd'), (True, False, 'a'), (False, True, 'd'), (True, True, 'd')):
            self.assertEqual(cli._turn(state, SimpleNamespace(own=own, found=found)), wanted)


class StrangerTests(CommandLine):
    """A chosen server of a stranger: a question, and never another server in silence."""

    def test_a_chosen_stranger_is_asked_about(self):
        (self.data / 'unblock').mkdir(mode=0o700)
        self.run_cli('add', stdin=link('One'))
        node = formats.parse('http://9.9.9.9:80', source='public').nodes[0]
        Store(self.data).save_group('found', [node])
        mine = next(row['id'] for row in self.json('list')['nodes'] if row['source'] == 'personal')
        for choice in (('--node', node.key[:16]), ('--chain', f'{mine}, {node.key[:16]}')):
            out, err = self.run_cli('up', *choice, code=1)
            self.assertIn('stranger', out)
            self.assertIn('confirm_required', err)
            self.assertFalse(self.sessions)

    def test_wrong_words_get_an_answer_in_words(self):
        self.run_cli('add', stdin=link('One'))
        for command, words in ((('up', '--change-every', '0'), 'minutes'), (('up', '--chain', 'a,b'), 'not in the list'),
                               (('proxies', 'copy', '--with-logins'), 'no proxies of your own')):
            self.assertIn(words, self.run_cli(*command, code=1)[1])
        with mock.patch.object(service_proxies, 'search', mock.AsyncMock(side_effect=UnblockError('no_free_proxies'))):
            self.assertIn('this country', self.run_cli('proxies', 'find', '--agree', '--country', 'DE', code=1)[1])


class OrderTests(base.Case):
    """One's own servers first, a chosen one measured first, and strangers only after a yes."""

    def stranger(self, name='Two', port=444):
        self.service.store.save_public([Node(name, formats.parse(link(name, port)).nodes[0].options, 'public')])
        return self.ident(name)

    def names(self):
        return [node.name for node in self.sessions[-1].nodes]

    def test_strangers_help_only_while_no_own_server_answers(self):
        self.ok('add', text=link('One') + '\n' + link('Three', 445))
        self.stranger()
        self.ok('start', allow_public=True, system_proxy=False)
        self.phase('connected')
        self.assertEqual((self.names(), self.sessions[-1].options.strategy), (['One', 'Three'], 'auto'))
        base.Session.alive = {'Two'}                                # The own ones die, and one comes back later.
        self.sessions[-1].settle()
        until(lambda: self.ok('state')['guard']['silent'])          # Not in silence: the person is asked first.
        self.assertIsNone(self.view()['current'])
        self.ok('guard.answer', connect=True)
        until(lambda: self.view()['way'] == 'public')
        session, = self.sessions
        self.assertEqual((self.names(), session.options.strategy), (['One', 'Three', 'Two'], 'fallback'))
        self.assertEqual(self.view()['strategy'], 'auto')           # What the person has chosen.
        self.ok('stop')
        self.phase('stopped')
        self.ok('start', system_proxy=False)                        # The same when they are dead from the beginning.
        self.assertEqual(self.phase('connected')['current']['source'], 'public')

    def test_a_stranger_is_never_replaced_in_silence(self):
        ident = self.stranger()
        self.ok('add', text=link('One'))
        self.ok('select', id=ident)
        for strategy in ('auto', 'manual'):
            self.assertEqual(self.act('start', system_proxy=False, strategy=strategy)['code'], 'public_nodes_need_consent')
        self.assertEqual(self.act('start', system_proxy=False, chain=[self.ident('One'), ident])['code'], 'public_nodes_need_consent')
        self.assertFalse(self.sessions)
        self.ok('select', id='auto')
        self.ok('start', system_proxy=False, strategy='auto', chain=[])
        self.phase('connected')
        self.assertEqual(self.act('select', id=ident)['code'], 'public_nodes_need_consent')
        self.assertEqual((self.view()['selected'], self.view()['current']['name']), (None, 'One'))
        self.ok('start', system_proxy=False, allow_public=True)
        until(lambda: not self.service.connection.starting)
        self.ok('select', id=ident)
        until(lambda: (self.view()['current'] or {}).get('name') == 'Two')

    def test_the_chosen_server_gives_its_answer_before_connected_is_said(self):
        self.ok('add', text=link('One') + '\n' + link('Two', 444))
        gate, asked, state, measure = threading.Event(), [], base.Session.state, base.Session.test
        self.addCleanup(gate.set)

        def fresh(session):
            found = state(session)
            for row in found['nodes']:
                row['code'] = 'not_checked' if row['name'] == 'Two' and not asked else row['code']
            return found

        def test(session, names=None):
            gate.wait(10)
            asked.append(names)
            return measure(session, names)
        for strategy, alive, phase in (('auto', {'One'}, 'connected'), ('manual', {'One'}, 'stopped'), ('manual', {'One', 'Two'}, 'connected')):
            with self.subTest(strategy=strategy, alive=alive), mock.patch.object(base.Session, 'state', fresh), \
                    mock.patch.object(base.Session, 'test', test):
                asked.clear()
                gate.clear()
                base.Session.alive, base.Session.answer = alive, 'timeout'
                self.ok('select', id=self.ident('Two'))
                self.ok('start', system_proxy=False, strategy=strategy)
                until(lambda: self.sessions and self.view()['phase'] == 'checking')
                time.sleep(.2)
                self.assertEqual(self.view()['phase'], 'checking')
                self.assertEqual(self.names(), ['Two'] if strategy == 'manual' else ['One', 'Two'])
                gate.set()
                until(lambda: not self.service.connection.starting)
                view = self.phase(phase)
                if phase == 'stopped':
                    self.assertEqual(view['code'], 'node_unavailable')
                else:
                    self.assertEqual(view['current']['name'], 'Two' if 'Two' in alive else 'One')
                if strategy == 'auto':
                    self.assertIn('node_unavailable', self.codes()[-3:])
                self.ok('stop')
                self.phase('stopped')

    def test_a_constant_server_that_is_turned_off_has_no_deputy(self):
        self.ok('add', text=link('One') + '\n' + link('Two', 444))
        one, two = self.ident('One'), self.ident('Two')
        self.ok('select', id=two)
        self.ok('start', system_proxy=False, strategy='manual')
        self.phase('connected')
        self.ok('select', id=one)                                   # Another constant one, and back in a hurry.
        self.ok('select', id=two)
        until(lambda: not self.service.connection._turn.locked() and self.names() == ['Two'])
        self.assertEqual(self.phase('connected')['selected'], two)
        self.ok('enable', ids=[two], enabled=False)
        # A reload stops the session before it records why the selected server is gone.
        until(lambda: self.view()['phase'] == 'stopped' and not self.service.connection._turn.locked(), 10)
        view = self.view()
        self.assertEqual(view['phase'], 'stopped')
        self.assertEqual((view['code'], self.names()), ('node_unavailable', []))
        self.ok('remove', ids=[two])                                # Nothing is left of the choice.
        self.ok('start', system_proxy=False, strategy='manual')
        self.assertEqual(self.phase('connected')['current']['name'], 'One')

    def test_first_stopped_notification_names_the_disabled_server(self):
        self.ok('add', text=link('One') + '\n' + link('Two', 444))
        chosen = self.ident('Two')
        self.ok('select', id=chosen)
        self.ok('start', system_proxy=False, strategy='manual')
        self.phase('connected')
        connection = self.service.connection
        until(lambda: not connection.starting)
        stopped = []
        notify = connection._notify_state

        def observe():
            state = connection.view()
            if state['phase'] == 'stopped':
                stopped.append(state['code'])
            notify()

        with mock.patch.object(connection, '_notify_state', observe):
            self.ok('enable', ids=[chosen], enabled=False)
            until(lambda: stopped and not connection._turn.locked())
        self.assertEqual(stopped[0], 'node_unavailable')
        self.assertEqual(self.names(), [])

    def test_a_choice_during_the_start_counts(self):
        self.ok('add', text=link('One') + '\n' + link('Two', 444))
        base.Session.gate = threading.Event()
        self.ok('select', id=self.ident('One'))
        self.ok('start', system_proxy=False, strategy='manual')
        until(lambda: self.sessions and self.sessions[0].nodes)
        self.ok('select', id=self.ident('Two'))
        base.Session.gate.set()
        until(lambda: self.names() == ['Two'])
        until(lambda: not self.service.connection.starting)
        self.assertEqual(self.phase('connected')['current']['name'], 'Two')

    def test_a_failed_connection_names_the_exact_reason(self):
        base.Session.answer = 'unknown'
        self.ok('add', text='http://bob:very-secret@192.0.2.5:80\nhttp://bob:very-secret@192.0.2.6:80')
        with mock.patch.object(proxy_check, 'examine', lambda node: proxy_check.Report('proxy_login_wrong')):
            self.ok('start', system_proxy=False)
            view = until(lambda: (found := self.view())['code'] and found)
        self.assertEqual((view['phase'], view['code'], view['reason']), ('stopped', 'no_working_node', 'proxy_login_wrong'))
        state = self.ok('state')
        self.assertEqual({node['last']['code'] for node in state['nodes']}, {'proxy_login_wrong'})
        self.assertNotIn('very-secret', json.dumps(state))

    def test_every_reason_has_a_text_and_passes_to_the_page(self):
        self.assertLessEqual(service_proxies.TEXT.keys(), service_jobs.CODES)
        self.assertIs(service_texts.TEXT['proxy_paid_out'], service_proxies.TEXT['proxy_paid_out'])
        for code, texts in service_proxies.TEXT.items():
            self.assertTrue(len(texts) == 2 and all(texts), code)
        self.assertTrue(all('unblock add' in text and 'unblock up --auto' in text for text in service_texts.TEXT['no_nodes']))


class Sellers(Lab):
    """Proxies as they are sold: with a login, for one address, without HTTPS, expired, too busy, of an old kind."""

    def __init__(self, folder):
        self.rules, self.logins, self.inner = {}, [], {}
        super().__init__(folder)

    async def _site(self, reader, writer):
        with suppress(OSError, EOFError, asyncio.LimitOverrunError):
            while True:
                path = (await reader.readuntil(b'\r\n\r\n')).split()[1]
                body = b'ip=198.51.100.7\nloc=NL\n' if path == b'/trace' else b'' if path == b'/generate_204' else b'the target'
                writer.write(b'HTTP/1.1 %s\r\nContent-Length: %d\r\n\r\n%s' % (
                    b'200 OK' if body else b'204 No Content', len(body), body))
                await writer.drain()
        writer.close()

    async def _through(self, name, target, reader, writer):
        if target not in self.inner:
            return await super()._through(name, target, reader, writer)
        self.hits.setdefault(name, []).append(target)       # The next proxy of a chain.
        there, back = await asyncio.open_connection('127.0.0.1', self.inner[target])
        await asyncio.gather(self._pipe(reader, back, []), self._pipe(there, writer, []))

    def _say(self, writer, status, text=''):
        writer.write(f'HTTP/1.1 {status}\r\nContent-Length: {len(text)}\r\nConnection: close\r\n\r\n{text}'.encode())
        writer.close()

    async def _http(self, name, reader, writer):
        rule = self.rules.get(name, {})
        head = (await reader.readuntil(b'\r\n\r\n')).decode()
        given = next((line.partition(': ')[2] for line in head.split('\r\n') if line.lower().startswith('proxy-authorization')), '')
        given = base64.b64decode(given.removeprefix('Basic ')).decode() if given else None
        self.logins.append((name, given))
        if 'mute' in rule:
            return await asyncio.sleep(30)
        if 'answer' in rule:
            return self._say(writer, *rule['answer'])
        if 'open' in rule:                                  # The refusal, and the line stays open for a second try.
            writer.write(b'HTTP/1.1 407 Proxy Authentication Required\r\nContent-Length: 0\r\n\r\n')
            return await asyncio.sleep(30)
        if 'login' in rule and given != rule['login']:
            return self._say(writer, '407 Proxy Authentication Required')
        if not head.startswith('CONNECT '):
            return self._say(writer, '204 No Content')
        if rule.get('plain'):
            return self._say(writer, '405 Method Not Allowed')
        writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
        await self._through(name, head.split()[1].partition(':')[0], reader, writer)

    async def _socks(self, name, reader, writer):
        rule = self.rules.get(name, {})
        version, count = await reader.readexactly(2)
        if version == 4 and rule.get('old'):
            writer.write(b'\0\x5a\0\0\0\0\0\0')
            return writer.close()
        if version != 5 or rule.get('old'):
            return writer.close()
        methods = await reader.readexactly(count)
        if 'login' in rule:
            if 2 not in methods:
                writer.write(b'\5\xff')
                return writer.close()
            writer.write(b'\5\2')
            size = (await reader.readexactly(2))[1]
            user = await reader.readexactly(size)
            word = await reader.readexactly((await reader.readexactly(1))[0])
            given = (user + b':' + word).decode()
            self.logins.append((name, given))
            writer.write(b'\1' + (b'\0' if given == rule['login'] else b'\1'))
            if given != rule['login']:
                return writer.close()
        else:
            writer.write(b'\5\0')
        kind = (await reader.readexactly(4))[3]
        size = {1: 4, 4: 16}.get(kind) or (await reader.readexactly(1))[0]
        target = await reader.readexactly(size)
        await reader.readexactly(2)
        writer.write(b'\5\0\0\1\0\0\0\0\0\0')
        await self._through(name, target.decode() if kind == 3 else 'address', reader, writer)

    def sell(self, name, kind, **rule):
        """Start one and return its `host:port`."""
        self.rules[name] = rule
        if rule.get('closed'):
            async def serve():
                return await asyncio.start_server(lambda r, w: w.close(), '127.0.0.1', 0)
            found = self._servers[name] = self.run(serve())
            return f'127.0.0.1:{found.sockets[0].getsockname()[1]}'
        if rule.get('secure'):
            async def start():
                context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                context.load_cert_chain(self.folder / 'real')
                return await asyncio.start_server(lambda r, w: self._quiet(name, r, w), '127.0.0.1', 0, ssl=context)
            found = self._servers[name] = self.run(start())
            return f'127.0.0.1:{found.sockets[0].getsockname()[1]}'
        return self.proxy(name, kind).partition('://')[2]

    async def _quiet(self, name, reader, writer):
        with suppress(OSError, EOFError, ValueError, asyncio.LimitOverrunError):
            await self._http(name, reader, writer)


class Trusting:
    """The checks ask the sites of the lab and trust its certificate."""

    def trust(self, lab):
        roots = lab.folder / 'lab-roots.pem'
        roots.write_text(lab.root)
        for name, value in dict(TARGET='check.test', TEST_URL='https://check.test/generate_204', PLAIN_URL='http://check.test/',
                                TRACE_URL='https://other.test/trace').items():
            patch = mock.patch.object(proxy_check, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.dict(os.environ, SSL_CERT_FILE=str(roots))
        patch.start()
        self.addCleanup(patch.stop)


class ReasonTests(base.Case, Trusting):
    def setUp(self):
        super().setUp()
        self.lab = Sellers(self.data)
        self.addCleanup(self.lab.close)
        self.trust(self.lab)
        patch = mock.patch('proxy_workbench.unblock.service.auto.exit_address', mock.AsyncMock(return_value='203.0.113.9'))
        patch.start()
        self.addCleanup(patch.stop)

    def add(self, text, **fields):
        reply = self.ok('add', text=text, **fields)
        if reply['detecting']:
            row = until(lambda: next((row for row in self.ok('state')['jobs'] if row['id'] == reply['detecting']
                                      and row['state'] != 'running'), None), 40)
            self.assertEqual(row['state'], 'done', row)
            reply['added'] += row['result']['added']
            reply['skipped'] += row['result']['unknown']
        return reply

    def test_the_reason_of_every_failure(self):
        good, sell = f'{LOGIN}:{WORD}', self.lab.sell
        lines = {
            'works http': f'http://{good}@{sell("a", "http", login=good)}',
            'works socks': f'socks5://{sell("b", "socks5", login=good)}:{good}',
            'proxy_login_wrong': f'http://bob:stale-word@{sell("c", "http", login=good)}',
            'proxy_login_wrong socks': f'socks5://bob:stale-word@{sell("d", "socks5", login=good)}',
            'proxy_login_needed': f'http://{sell("e", "http", login=good)}',
            'proxy_login_needed socks': f'socks5://{sell("f", "socks5", login=good)}',
            'proxy_no_https': f'http://{sell("g", "http", plain=True)}',
            'proxy_address_refused': f'http://{sell("h", "http", answer=("403 Forbidden", "Your IP is not whitelisted"))}',
            'proxy_closed': f'http://{sell("i", "http", closed=True)}',
            'proxy_paid_out': f'http://bob:pw@{sell("j", "http", answer=("407 Proxy Authentication Required", "Plan expired"))}',
            'proxy_paid_out 402': f'http://bob:pw@{sell("k", "http", answer=("402 Payment Required",))}',
            'proxy_busy': f'http://bob:pw@{sell("l", "http", answer=("429 Too Many Requests",))}',
            'proxy_no_way': f'http://bob:pw@{sell("m", "http", answer=("502 Bad Gateway",))}',
            'proxy_other_kind': f'http://{sell("n", "socks5")}', 'tls_intercepted': f'http://{sell("forger", "http")}',
            'proxy_silent': 'http://127.0.0.1:9'}
        self.lab.mode['forger'] = 'forge'
        self.assertEqual(self.add('\n'.join(lines.values()))['skipped'], [])
        row = self.job('proxies.check')
        self.assertEqual(row['state'], 'done', row)
        rows = {(node['port'], node['kind']): node['id'] for node in self.ok('state')['nodes']}
        found = {item['id']: item for item in row['result']['rows']}
        ports = {node['id']: node['port'] for node in self.ok('state')['nodes']}
        for name, line in lines.items():
            item = next(item for item in found.values() if f':{ports[item["id"]]}' in line)
            self.assertEqual(item['code'], None if name.startswith('works') else name.split()[0], name)
            self.assertIn(item['code'], {None, 'tls_intercepted', *service_proxies.TEXT})
        self.assertEqual((len(rows), len(found), row['result']['working'], row['result']['mine']),
                         (16, 16, 2, '203.0.113.9'))
        self.assertEqual({(item['address'], item['country']) for item in found.values() if item['ok']}, {('198.51.100.7', 'NL')})
        shown = json.dumps([self.ok('state'), row])
        for secret in (WORD, LOGIN, 'stale-word', 'bob'):
            self.assertNotIn(secret, shown)
        codes = {node['last']['code'] for node in self.ok('state')['nodes']}
        self.assertLessEqual({'proxy_login_wrong', 'proxy_no_https'}, codes)       # The list keeps the exact reason.
        ident = next(item['id'] for item in found.values() if item['code'] == 'proxy_login_wrong')
        code = lambda: next(node['last']['code'] for node in self.ok('state')['nodes'] if node['id'] == ident)      # noqa: E731
        self.service.remember([dict(id=ident, delay=None, code='unknown')])        # A connection says less, and it is later.
        self.assertEqual(code(), 'proxy_login_wrong')
        self.service.remember([dict(id=ident, delay=None, code='timeout')])
        self.assertEqual(code(), 'timeout')

    def examine(self, line, timeout=1):
        start = time.monotonic()
        return proxy_check.examine(formats.parse(line).nodes[0], timeout), time.monotonic() - start

    def test_a_login_is_not_shown_to_a_proxy_with_a_wrong_certificate(self):
        report, _ = self.examine(f'https://bob:pw@{self.lab.sell("tls", "http", secure=True)}')
        self.assertEqual(report.code, 'proxy_certificate')
        self.assertEqual([login for _, login in self.lab.logins if login], [], 'a question without a login may reach it')

    def test_a_silent_proxy_is_not_said_to_hang_up_and_an_open_line_is_not_waited_for(self):
        self.assertEqual(self.examine(f'http://{self.lab.sell("mute", "http", mute=True)}', .3)[0].code, 'proxy_silent')
        report, took = self.examine(f'http://bob:pw@{self.lab.sell("open", "http", open=True)}', 8)
        self.assertEqual(report.code, 'proxy_login_wrong')
        self.assertLess(took, 4)

    def test_an_http_proxy_named_socks5_is_not_called_silent(self):
        report, _ = self.examine(f'socks5://bob:pw@{self.lab.sell("web", "http")}')
        self.assertEqual((report.code, report.kind), ('proxy_other_kind', 'http'))

    def test_only_own_proxies_are_explained(self):
        """"Renew it with the seller" makes no sense about a proxy that nobody has bought."""
        nodes = [formats.parse('http://9.9.9.9:80', source=source).nodes[0] for source in ('public', 'personal')]
        asked = []
        with mock.patch.object(proxy_check, 'examine', lambda node: asked.append(node.source) or proxy_check.Report('proxy_silent')):
            for node in nodes:
                asyncio.run(service_proxies.explain(self.service, [controller.Result(node, None, 'timeout')]))
        self.assertEqual(asked, ['personal'])

    def test_the_kind_is_found_and_the_country_compared(self):
        old, secure = self.lab.sell('old', 'socks5', old=True), self.lab.sell('tls', 'http', secure=True)
        text = (f'{self.lab.sell("one", "http", login="bob:pw")}:bob:pw Germany\n{old}\n'
                f'https://{self.lab.sell("two", "http")}\nhttps://{secure}\n{self.lab.sell("three", "socks5")} # NL')
        reply = self.add(text)
        self.assertEqual((reply['added'], reply['skipped']), (4, [dict(line=2, code='socks4_unsupported')]))
        nodes = self.ok('state')['nodes']
        self.assertEqual([(node['kind'], node['security'], node['country']) for node in nodes],
                         [('http', 'none', 'DE'), ('http', 'none', None), ('http', 'tls', None), ('socks5', 'none', 'NL')])
        self.assertNotIn(('one', 'bob:pw'), self.lab.logins)        # Nothing was sent to learn the kind.
        rows = self.job('proxies.check')['result']['rows']
        self.assertEqual([(row['promised'], row['country'], row['other_country']) for row in rows if row['ok']],
                         [('DE', 'NL', True), (None, 'NL', False), ('NL', 'NL', False)])
        nodes = self.ok('state')['nodes']                           # The list shows what sites see, and says when it differs.
        self.assertEqual([(node['country'], node['promised'], node['other_country'], node['country_checked']) for node in nodes],
                         [('NL', 'DE', True, True), ('NL', None, False, True), (None, None, False, False), ('NL', 'NL', False, True)])
        self.assertFalse([node['name'] for node in nodes if 'DE' in node['name']])
        self.ok('remove', ids=[node['id'] for node in nodes])
        self.assertEqual((self.service.private.get('seen'), self.service.private.get('promised')), ({}, {}))

    def test_a_corrected_line_replaces_the_one_that_never_worked(self):
        good, bad = f'{LOGIN}:{WORD}', f'{LOGIN}:mistyped'
        where = self.lab.sell('one', 'http', login=good)
        shown = lambda: [(row['name'], row['last'] and row['last']['code']) for row in self.ok('state')['nodes']]
        self.add(f'{where}:{bad}')
        self.add(f'{where}:{LOGIN}:other')              # Nobody has checked the first one, so it may be good.
        self.assertEqual(len(shown()), 2)
        self.assertEqual({row['code'] for row in self.job('proxies.check')['result']['rows']}, {'proxy_login_wrong'})
        old = self.ok('state')['nodes'][0]['id']
        self.ok('rename', id=old, name='Office')
        self.service.private.set(selected=old, options=dict(chain=['f' * 16, old]))
        reply = self.add(f'{where}:{good}')
        self.assertEqual((reply['added'], reply['duplicates']), (1, 0))
        new, = self.ok('state')['nodes']
        # No "Office (2)" beside a dead "Office", and what was set for the old one means the new one.
        self.assertEqual((new['name'], new['last']), ('Office', None))
        self.assertEqual((self.service.private.get('selected'), self.service.options()['chain']), (new['id'], ['f' * 16, new['id']]))
        self.assertEqual(self.service.private.get('names'), {new['id']: 'Office'})
        self.assertEqual(self.job('proxies.check')['result']['working'], 1)

    def test_a_proxy_that_has_worked_is_never_replaced(self):
        good = f'{LOGIN}:{WORD}'
        where = self.lab.sell('one', 'http', login=good)
        self.add(f'{where}:{good}')
        self.assertEqual(self.job('proxies.check')['result']['working'], 1)
        # The seller has changed the login. Longer than the short history the old one fails, and it still has worked.
        self.lab.rules['one'] = dict(login=f'{LOGIN}:changed')
        first, = self.ok('state')['nodes']
        self.service.private.set(seen=None)
        for _ in range(HISTORY + 1):
            self.service.remember([dict(id=first['id'], code='proxy_login_wrong')])
        self.add(f'{where}:{LOGIN}:changed')
        self.assertEqual([row['id'] == first['id'] for row in self.ok('state')['nodes']], [True, False])

    def test_who_else_is_left_alone(self):
        def saved(name, **options):
            return Node(name, dict(dict(type='http', server='seller.example', port=8080, username='a', password=name), **options), 'personal')
        data = Store(self.data / 'other')
        rows = dict(failed=saved('failed'), port=saved('port', port=8081), host=saved('host', server='other.example'),
                    unchecked=saved('unchecked'), used=saved('used'), travelled=saved('travelled'),
                    socks=saved('socks', type='socks5'))
        data.add_text(json.dumps(dict(proxies=[node.outbound() for node in rows.values()])))
        for name, node in rows.items():
            for place in range(NETWORKS if name == 'travelled' else name != 'unchecked'):
                data.record([dict(key=node.key, code='timeout')], network=f'network {place}')
        new = saved('new')
        data.add_text(json.dumps(dict(proxies=[new.outbound()])))
        # Another port or host is another proxy. In as many networks as are remembered an older success may be forgotten.
        gone = data.give_way([new], lambda node: node.key == rows['used'].key)
        self.assertEqual(gone, {rows[name].key[:16]: new.key[:16] for name in ('failed', 'socks')})
        self.assertEqual({node.name for node in data.nodes(enabled=None)}, {'port', 'host', 'unchecked', 'used', 'travelled', 'new'})
        self.assertEqual(data.give_way([new], lambda node: False).keys(), {rows['used'].key[:16]})

    def test_silent_proxies_are_checked_side_by_side(self):
        ports = [self.lab.sell(f'm{number}', 'http', mute=True) for number in range(6)]
        start = time.monotonic()
        reply = self.ok('add', text='\n'.join(f'{port}:bob:pw' for port in ports))
        until(lambda: next(row for row in self.ok('state')['jobs'] if row['id'] == reply['detecting'])['total'] == 6)
        self.assertEqual({row['state'] for row in self.ok('state')['jobs']}, {'running'})
        row = until(lambda: next((row for row in self.ok('state')['jobs'] if row['id'] == reply['detecting']
                                  and row['state'] != 'running'), None))
        self.assertEqual((row['done'], [item['code'] for item in row['result']['unknown']]), (6, ['proxy_kind_needed'] * 6))
        self.assertLess(time.monotonic() - start, 15)               # Twenty seconds before, and eighteen more for a check.
        self.ok('add', text='\n'.join(f'{port}:bob:pw' for port in ports), kind='http')
        spans, examine = [], proxy_check.examine

        def timed(node):
            begin = time.monotonic()
            report = examine(node)
            spans.append((begin, time.monotonic()))
            return report
        with mock.patch.object(proxy_check, 'examine', timed):
            self.assertEqual({item['code'] for item in self.job('proxies.check')['result']['rows']}, {'proxy_silent'})
        self.assertEqual({node['last'] and node['last']['code'] for node in self.ok('state')['nodes']}, {'proxy_silent'})    # And saved.
        begun, ended = zip(*spans)
        self.assertEqual(len(spans), 6)
        self.assertLess(max(begun), min(ended))     # All are asked before the first gives up. A busy machine changes nothing.
        self.assertLess(min(end - begin for begin, end in spans), 9)    # Six seconds, and 9.4 with its questions in a row.

    def test_a_given_kind_is_only_for_lines_without_one(self):
        self.add('socks5 8.8.4.4:1080\n8.8.4.5:80', kind='http')
        self.assertEqual([node['kind'] for node in self.ok('state')['nodes']], ['socks5', 'http'])

    def test_the_second_reading_is_tried_when_the_first_one_is_silent(self):
        with mock.patch.object(proxy_check, 'kind_of', lambda row, likely=None: 'http' if row.host == 'john.doe' else None):
            self.assertEqual(self.add('john.doe:8080:abc@h.example.org:99')['added'], 1)
        node, = self.ok('state')['nodes']
        self.assertEqual((node['server'], node['port']), ('john.doe', 8080))

    def test_addresses_for_another_program(self):
        node = formats.parse('http://9.9.9.9:80', source='public').nodes[0]
        self.service.store.save_group('found', [node])
        self.ok('add', text='socks5://8.8.4.4:1080\nhttp://bob:very-secret@8.8.4.5:80')
        self.assertEqual(self.ok('proxies.addresses')['addresses'], ['http://9.9.9.9:80'])
        reply = self.ok('proxies.addresses', source='own')
        self.assertEqual((reply['addresses'], reply['with_login']), (['socks5://8.8.4.4:1080'], 1))
        self.assertEqual(self.ok('proxies.addresses', source='own', with_logins=True)['addresses'],
                         ['socks5://8.8.4.4:1080', 'http://bob:very-secret@8.8.4.5:80'])
        self.assertEqual(self.act('proxies.addresses', with_logins=True)['code'], 'invalid_request')
        self.ok('add', text='http://long-key@8.8.4.6:80')           # It had no link form, and the whole list failed.
        self.assertIn('http://long-key:@8.8.4.6:80', self.ok('proxies.addresses', source='own', with_logins=True)['addresses'])

    def test_the_search_does_not_ask_for_what_the_core_cannot_use(self):
        """Twenty SOCKS4 proxies of the fastest list ended a real search with "nothing found"."""
        lists = ['https://a.example/http.txt', 'socks4 https://a.example/list', 'https://a.example/get?protocol=socks4&x=1',
                 'https://a.example/protocols/socks4/data.txt', 'socks5 https://a.example/list', 'https://a.example/socks4.txt',
                 'geonode https://a.example/api?protocols=http%2Csocks4']
        self.assertEqual(service_proxies._useful(lists), [lists[0], lists[4], lists[6]])
        self.assertEqual(service_proxies._useful(lists[1:2]), lists[1:2])

    def test_own_proxies_come_before_strangers_in_an_ordered_list(self):
        node = formats.parse('http://9.9.9.9:80', source='public').nodes[0]
        self.service.store.save_group('found', [node])
        self.ok('add', text=link('Mine') + '\nsocks5://8.8.4.4:1080')
        self.assertEqual([node.source for node in self.service.usable(True, ordered=True)], ['personal', 'personal', 'public'])


@unittest.skipUnless(base.LIVE, 'PROXY_WORKBENCH_TEST_CORE_DATA is not set')
class ChainTests(Trusting, Live):
    """The same with the real core: what the person bought opens the site, and the next one takes over."""

    def setUp(self):
        with mock.patch('tests.unblock.nodes.test_unblock_proxies.Lab', Sellers):
            super().setUp()
        self.trust(self.lab)
        self.open()

    add = ReasonTests.add

    def connected(self, **options):
        self.ok('start', system_proxy=False, **options)
        return until(lambda: (found := self.view())['phase'] == 'connected' and found, 40)

    def test_a_bought_list_and_the_change_to_the_next_one(self):
        good = f'{LOGIN}:{WORD}'
        lines = [f'{self.lab.sell("a", "http", login=good)}:{good}', f'{good}@{self.lab.sell("b", "socks5", login=good)}',
                 f'{self.lab.sell("c", "http", login=good)}:bob:wrong', f'{self.lab.sell("d", "http", login="key:")}:key']
        self.assertEqual(self.add('\n'.join(lines))['added'], 4)
        self.assertEqual(self.job('test')['result'], dict(ok=3, failed=1))
        codes = [node['last']['code'] for node in self.ok('state')['nodes']]
        self.assertEqual(codes, [None, None, 'proxy_login_wrong', None])            # A key without a password works too.
        view = self.connected(strategy='fallback')
        first = view['current']['id']
        self.assertEqual(self.request(view['port']), b'the target')
        self.lab.kill('a')
        view = until(lambda: (found := self.view())['phase'] == 'connected' and found['current']['id'] != first and found, 40)
        self.assertEqual(self.request(view['port']), b'the target')

    def test_two_proxies_in_a_row_in_both_orders(self):
        """The site is asked by the last one, and the first one sees only the address of the last."""
        for first, last in (('http', 'socks5'), ('socks5', 'http')):
            with self.subTest(first=first):
                self.lab.hits.clear()
                entry, leave = self.lab.sell(first + '-entry', first), self.lab.sell(last + '-exit', last, login='bob:pw')
                self.lab.inner[f'{last}.exit.test'] = int(leave.rpartition(':')[2])
                self.assertEqual(self.ok('add', text=f'{first}://{entry}\n{last}://bob:pw@{last}.exit.test:4433')['added'], 2)
                nodes = {node['server']: node['id'] for node in self.ok('state')['nodes'] if node['kind'] in (first, last)}
                ident = next(node['id'] for node in self.ok('state')['nodes'] if node['port'] == int(entry.rpartition(':')[2]))
                view = self.connected(chain=[ident, nodes[f'{last}.exit.test']])
                self.assertEqual(view['way'], 'chain')
                self.assertEqual(self.request(view['port']), b'the target')
                self.assertIn(f'{last}.exit.test', self.lab.hits[first + '-entry'])
                self.assertNotIn(SITE, self.lab.hits[first + '-entry'])     # Only the test of the core goes there itself.
                self.assertIn(SITE, self.lab.hits[last + '-exit'])
                self.ok('stop')
                until(lambda: self.view()['phase'] == 'stopped')

    def test_a_constant_address_does_not_jump_to_another_one(self):
        self.add(f'http://{self.lab.sell("one", "http")}\nhttp://{self.lab.sell("two", "http")}')
        nodes = self.ok('state')['nodes']
        self.ok('select', id=nodes[1]['id'])
        view = self.connected(strategy='manual')
        until(lambda: self.view()['current']['id'] == nodes[1]['id'])
        self.lab.hits.clear()
        self.lab.kill('two')
        until(lambda: self.view()['phase'] != 'connected', 40)
        with self.assertRaises((OSError, AssertionError)):
            self.request(view['port'])
        self.assertNotIn(SITE, self.lab.hits.get('one', ()))

    def test_a_constant_server_that_has_just_died_is_not_called_connected(self):
        self.add(f'http://{self.lab.sell("one", "http")}\nhttp://{self.lab.sell("two", "http")}')
        one, two = (node['id'] for node in self.ok('state')['nodes'])
        self.assertEqual(self.job('test')['result'], dict(ok=2, failed=0))
        self.lab.kill('two')                                        # The list still says that it works.
        self.lab.hits.clear()
        self.ok('select', id=two)
        self.ok('start', system_proxy=False, strategy='manual')
        seen = []
        until(lambda: seen.append(self.view()) or seen[-1]['code'], 40)
        self.assertNotIn('connected', {view['phase'] for view in seen})
        self.assertEqual((seen[-1]['phase'], seen[-1]['code'], seen[-1]['reason']), ('stopped', 'node_unavailable', 'proxy_silent'))
        self.assertFalse(self.lab.hits)                             # Not one request went through the other server.
        self.ok('select', id=two)
        self.ok('start', system_proxy=False, strategy='auto')       # The automatic choice goes on, and says so.
        view = until(lambda: (found := self.view())['phase'] == 'connected' and found, 40)
        self.assertEqual(view['current']['id'], one)

    def test_an_own_proxy_is_not_left_for_a_faster_stranger(self):
        slow, mine = self.lab._http, self.lab.sell('mine', 'http')

        async def later(name, reader, writer):
            await asyncio.sleep(.6 if name == 'mine' else 0)
            await slow(name, reader, writer)
        self.lab._http = later
        self.add(f'http://{mine}')
        self.service.store.save_group('found', [formats.parse(f'http://{self.lab.sell("free", "http")}', source='public').nodes[0]])
        view = self.connected(allow_public=True)
        self.lab.hits.clear()
        time.sleep(3)
        self.assertEqual((view['way'], self.view()['way'], self.lab.hits.get('free')), ('key', 'key', None))
        self.service.extra['interval'] = 10
        self.ok('guard.save', helpers=True)     # Without this the person is asked first, see test_unblock_guard.
        self.lab.kill('mine')
        until(lambda: (found := self.view())['phase'] == 'connected' and found['way'] == 'public', 40)
        self.assertEqual(self.request(view['port']), b'the target')
        self.lab.proxy('mine', 'http', int(mine.rpartition(':')[2]))       # It is back, and it is still the slower one.
        until(lambda: (found := self.view())['phase'] == 'connected' and found['way'] == 'key', 40)

    @unittest.skipIf(os.name == 'nt', 'the list of processes is read with ps')
    def test_no_login_in_lists_logs_errors_and_arguments(self):
        lines, handler = [], logging.Handler()
        handler.emit = lambda record: lines.append(handler.format(record))
        root = logging.getLogger()
        root.addHandler(handler)
        level = root.level
        root.setLevel(logging.DEBUG)
        self.addCleanup(lambda: (root.removeHandler(handler), root.setLevel(level)))
        good = f'{LOGIN}:{WORD}'
        replies = [self.add(f'{self.lab.sell("a", "http", login=good)}:{good}\n{self.lab.sell("b", "socks5", login=good)}:bob:stale-word\n'
                            f'127.0.0.1:9:{good}\n1.2.3.4:99999:{good}')]
        replies += [self.job('test'), self.job('proxies.check'), self.ok('proxies.addresses', source='own')]
        self.connected()
        table = [line.split(None, 2) for line in subprocess.run(
            ['ps', '-axww', '-o', 'pid=,ppid=,args='], capture_output=True, text=True, check=True).stdout.splitlines()]
        ours = {str(os.getpid())}
        while more := {pid for pid, parent, *_ in table if parent in ours} - ours:
            ours |= more                                            # The programs that this process has started, and theirs.
        core = '\n'.join(args[0] for pid, _, *args in table if pid in ours and args)
        self.assertRegex(core, r'core -d \S+ -f -(?:\n|$)')         # It reads its settings from its standard input.
        self.ok('select', id=next(node['id'] for node in self.ok('state')['nodes'] if node['last'] and not node['last']['ok']))
        until(lambda: not self.service.connection._turn.locked())
        replies += [self.ok('state'), self.act('select', id='f' * 16), self.act('add', text=f'1.2.3.4:99999:{good}')]
        for name, text in (('answers', json.dumps(replies)), ('logs', '\n'.join(lines)), ('arguments', core)):
            for word in (LOGIN, WORD, 'stale-word', json.dumps(WORD)[1:-1]):
                self.assertNotIn(word, text, name)

    def act(self, action, **fields):
        return self.service.act({'action': action, **fields})

    def test_one_site_keeps_one_proxy(self):
        self.add('\n'.join(f'http://{self.lab.sell(name, "http")}' for name in ('one', 'two', 'three')))
        view = self.connected(strategy='balance')
        self.lab.hits.clear()
        for _ in range(6):
            self.assertEqual(self.request(view['port']), b'the target')
        self.assertEqual(sum(SITE in hits for hits in self.lab.hits.values()), 1)


for _name in dir(Live):                     # Only the preparation is shared, not its tests.
    if _name.startswith('test_') and _name not in vars(ChainTests):
        setattr(ChainTests, _name, None)
del Live                                    # Otherwise they would run here a second time.


if __name__ == '__main__':
    unittest.main()
