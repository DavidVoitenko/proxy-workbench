"""One port of a computer for one person, both sides. Loopback and stand-ins only: no router and no outside server.

`Live` runs the pinned core on both sides when PROXY_WORKBENCH_TEST_CORE_DATA names a data folder that contains it.
"""
from contextlib import suppress
import ipaddress
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.unblock.nodes import links
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.servers import portmap, server
from proxy_workbench.unblock.service import undo
from proxy_workbench.unblock.sharing import door, door_actions, door_guest, door_invite, friend
from tests.unblock.service import test_unblock_service as fixture
from tests.unblock.sharing import test_unblock_friend as friends
from tests.unblock.sharing.test_unblock_friend import CORE, LOCAL, PUBLIC, Case, FakeCore, FakePorts, Site, login, until


NOW = 1_800_000_000.0


class Relay(Case):
    """What a guest reaches, asked in the way the core asks."""

    def setUp(self):
        self.now, self.game, self.other = [NOW], Site(), Site()
        for site in (self.game, self.other):
            self.addCleanup(site.close)
        self.relay = door.DoorRelay(lambda: self.now[0])
        self.relay.start()
        self.addCleanup(self.relay.close)
        self.add('g1', ('tcp', self.game.port), ('udp', self.game.udp_port))

    def add(self, ident, *ports, seconds=60):
        self.relay.accounts[ident] = friend.Account(ident, door.ONE_PERSON)
        self.relay.doors[ident] = NOW + seconds, ports

    def ask(self, name, number, command=1, ident='g1'):
        sock, answer = login(self, self.relay, ident, self.relay.accounts[ident].password)
        if answer != b'\1\0':
            return sock, None
        with suppress(ValueError):
            packed = ipaddress.ip_address(name).packed
            sock.sendall(bytes([5, command, 0, 1 if len(packed) == 4 else 4]) + packed + number.to_bytes(2, 'big'))
            return sock, sock.recv(10)
        sock.sendall(bytes([5, command, 0, 3, len(name)]) + name.encode() + number.to_bytes(2, 'big'))
        return sock, sock.recv(10)

    def code(self, *target, **options):
        return self.ask(*target, **options)[1][1]

    def test_only_the_chosen_port_of_this_computer_answers(self):
        sock, reply = self.ask(LOCAL, self.game.port)
        self.assertEqual(reply[1], 0)
        sock.sendall(b'hello')
        self.assertEqual(sock.recv(10), b'hello')
        for name, number in ((LOCAL, self.other.port), (LOCAL, self.game.udp_port), ('127.0.0.2', self.game.port), ('::1', self.game.port),
                             ('localhost', self.game.port), ('192.168.0.1', self.game.port), (PUBLIC, 80), ('site.test', 443),
                             ('door.invalid', 81), (LOCAL, 25)):
            with self.subTest(name=name, number=number):
                self.assertEqual(self.code(name, number), 2)
        self.assertEqual(self.other.accepted, 0)

    def packet(self, sock, relay, name, number):
        sock.sendto(b'\0\0\0\1' + socket.inet_aton(name) + number.to_bytes(2, 'big') + b'abc', relay)

    def test_every_packet_is_judged_and_not_only_the_first(self):
        control, reply = self.ask('0.0.0.0', 0, command=3)
        relay = LOCAL, int.from_bytes(reply[8:], 'big')
        with control, socket.socket(type=socket.SOCK_DGRAM) as sock:
            sock.settimeout(5)
            self.packet(sock, relay, LOCAL, self.game.udp_port)
            self.assertEqual(sock.recv(100)[-3:], b'cba')
            sock.settimeout(.4)
            for number in (self.other.udp_port, self.game.port):
                self.packet(sock, relay, LOCAL, number)
                self.assertRaises(TimeoutError, sock.recv, 100)
            sock.settimeout(5)
            self.packet(sock, relay, LOCAL, self.game.udp_port)
            self.assertEqual(sock.recv(100)[-3:], b'cba')

    def test_nobody_uses_the_port_of_another_guest(self):
        self.add('g2', ('tcp', self.other.port))
        self.assertEqual((self.code(LOCAL, self.other.port, ident='g2'), self.code(LOCAL, self.game.port, ident='g2'),
                          self.code(LOCAL, self.other.port)), (0, 2, 2))

    def test_the_clock_on_the_wall_closes_the_door_before_any_watch_looks(self):
        """After a sleep the first connection can come sooner than the watch."""
        self.now[0] += 61
        try:
            self.assertEqual(self.ask(LOCAL, self.game.port)[1], b'')
        except ConnectionError:                 # It hangs up right after the password.
            pass
        self.assertEqual(self.game.accepted, 0)
        self.now[0] = NOW
        control, reply = self.ask('0.0.0.0', 0, command=3)
        with control, socket.socket(type=socket.SOCK_DGRAM) as sock:
            self.now[0] += 61
            sock.settimeout(.4)
            self.packet(sock, (LOCAL, int.from_bytes(reply[8:], 'big')), LOCAL, self.game.udp_port)
            self.assertRaises(TimeoutError, sock.recv, 100)

    def test_an_open_line_ends_at_the_named_moment_without_the_watch(self):
        """The watch may be waiting for a slow router. Nobody calls it here."""
        sock, _ = self.ask(LOCAL, self.game.port)
        sock.sendall(b'hello')
        self.assertEqual(sock.recv(10), b'hello')
        self.now[0] += 61
        with suppress(ConnectionError):
            self.assertEqual(sock.recv(10), b'')

    def test_the_greeting_tells_the_time_and_a_game_that_is_not_started(self):
        with socket.create_server((LOCAL, 0)) as probe:
            silent = probe.getsockname()[1]
        self.add('g1', ('tcp', silent))
        for wanted in ([], [silent]):
            sock, _ = self.ask(*door.HELLO)
            sock.sendall(b'GET / HTTP/1.1\r\nHost: door.invalid\r\n\r\n')
            raw = b''
            while data := sock.recv(4096):
                raw += data
            self.assertEqual(json.loads(raw.partition(b'\r\n\r\n')[2]), dict(left=60, silent=wanted))
            self.assertEqual(self.code(LOCAL, silent), 5)
        self.assertIn('g1', self.relay.met)


class Invitations(Case):
    NODE = ('hysteria2://secret@9.9.9.7:443/?sni=a.example&insecure=0#x',)

    def write(self, **changes):
        return door_invite.write(*{**dict(kind='desktop', ports=[('tcp', 3389)], until=NOW + 60, texts=self.NODE), **changes}.values())

    def test_it_is_found_in_a_message_and_survives_a_broken_line(self):
        code = self.write()
        for text in (code, f'Hi! Paste this:\n\n{code}\n\nSee you', f'«{code}»', code[:70] + '\n' + code[70:]):
            found = door_invite.read(text, now=NOW)
            self.assertEqual((found.kind, found.ports, found.until, found.nodes[0].server),
                             ('desktop', (('tcp', 3389),), int(NOW) + 60, '9.9.9.7'))
        self.assertNotIn('secret', repr(found) + json.dumps(found.public()))
        self.assertNotIn('9.9.9.7', repr(found) + json.dumps(found.public()))

    def test_anything_else_is_refused(self):
        code = self.write()
        bad = [None, '', 'PWDOOR1-', code[:-9], code[:60] + 'AAAA' + code[64:], 'vless://' + code[8:],
               self.write(kind='../x'), self.write(ports=[]), self.write(ports=[('icmp', 1)]), self.write(ports=[('tcp', 0)]),
               self.write(ports=[('tcp', 80)] * 2), self.write(ports=[('tcp', n) for n in range(1, 20)]), self.write(texts=[]),
               self.write(texts=['socks5://9.9.9.7:1080#x']),
               # An invitation leads to another home and never into this one.
               *(self.write(texts=[f'hysteria2://secret@{host}:443/?sni=a.example#x']) for host in (LOCAL, '192.168.1.1', 'localhost', '[::1]'))]
        for text in bad:
            with self.subTest(str(text)[:40]):
                self.fails('invalid_invite', door_invite.read, text, now=NOW)
        self.fails('invite_expired', door_invite.read, code, now=NOW + 60)

    def test_a_small_text_that_unpacks_into_a_huge_one_is_refused(self):
        import base64
        import zlib
        bomb = door_invite.PREFIX + base64.urlsafe_b64encode(zlib.compress(b' ' * 3_000_000, 9)).rstrip(b'=').decode()
        self.assertLess(len(bomb), 6000)
        self.fails('invalid_invite', door_invite.read, bomb)


class Pretended(Case):
    """A core and a router that only pretend."""

    def setUp(self):
        self.patch(portmap, 'own_networks', lambda outside: ())
        self.patch(portmap, 'tunnelled', lambda local: False)
        self.patch(portmap, '_ORDINARY', ())
        self.data, self.now, self.ports, self.cores = self.folder(), [NOW], FakePorts(), []

    def home(self, ports=None, tick=3600):
        def core(data):
            self.cores.append(FakeCore())
            return self.cores[-1]
        home = door.HomeDoor(self.data, ports=ports or self.ports, core=core, clock=lambda: self.now[0], tick=tick)
        self.addCleanup(home.close)
        return home

    @staticmethod
    def admit(home, name='Anna', kind='minecraft_java', seconds=3600, **more):
        return home.admit(name, kind, door.ports_of(kind, more.pop('port', None)), seconds, **more)


class Home(Pretended):
    def test_the_invitation_opens_one_port_and_the_core_is_told_the_same(self):
        home = self.home()
        made = self.admit(home)
        found = door_invite.read(made['code'], now=NOW)
        self.assertEqual((found.kind, found.ports, found.until), ('minecraft_java', (('tcp', 25565),), int(NOW) + 3600))
        self.assertEqual([node.kind for node in found.nodes], ['vless', 'hysteria2'])
        ident = made['guest']
        self.assertEqual(made['ports'], [dict(protocol='tcp', port=25565)])
        self.assertEqual(self.cores[-1].documents[-1]['rules'], [
            f'AND,((IN-USER,{ident}),(NETWORK,TCP),(DOMAIN,door.invalid),(DST-PORT,80)),{ident}',
            f'AND,((IN-USER,{ident}),(NETWORK,TCP),(IP-CIDR,127.0.0.1/32,no-resolve),(DST-PORT,25565)),{ident}', 'MATCH,REJECT'])
        self.assertEqual(home._relay.doors, {ident: (int(NOW) + 3600, (('tcp', 25565),))})
        shown = home.view()
        self.assertEqual([(row['name'], row['connected'], row['over']) for row in shown['guests']], [('Anna', False, False)])
        self.assertNotIn(PUBLIC, json.dumps(shown))
        home._relay.met[ident] = time.monotonic()
        self.assertEqual((home.view()['connected'], home.view()['guests'][0]['connected']), (1, True))

    def test_the_time_of_the_last_guest_closes_the_port_of_the_router(self):
        home = self.home()
        self.admit(home, seconds=600)
        self.admit(home, 'Boris', 'desktop', seconds=1200)
        self.now[0] += 601
        home.check()
        self.assertEqual([(row['name'], row['over']) for row in home.view()['guests']], [('Anna', True), ('Boris', False)])
        self.assertTrue(home.view()['running'])
        self.now[0] += 600
        home.check()
        self.assertEqual((home.view()['running'], home.view()['again'], self.ports.mappings, self.cores[-1].live),
                         (False, False, [], False))
        self.fails('invite_expired', home.again)
        self.assertFalse(self.home().wanted)

    def test_after_a_restart_one_press_brings_the_same_invitation_back(self):
        home = self.home()
        code = self.admit(home)['code']
        self.now[0] += 60
        self.admit(home, 'Boris', seconds=60)
        home.close()                                    # The application ends, or the computer.
        self.now[0] += 300
        home = self.home()
        self.assertEqual((home.view()['running'], home.view()['waiting'], home.view()['again']), (False, True, True))
        home.again()
        self.assertEqual([row['name'] for row in home.view()['guests']], ['Anna'])       # The time of Boris is over.
        self.assertFalse(home.view()['guests'][0]['outdated'])
        self.assertEqual(home.invite(home.view()['guests'][0]['id'])['code'], code)
        home.stop()
        self.assertEqual((home.view()['waiting'], home.view()['again']), (False, True))    # He has closed it himself.

    def test_a_home_with_a_new_address_says_that_the_old_text_does_not_fit(self):
        home = self.home()
        ident, code = (made := self.admit(home))['guest'], made['code']
        home.close()
        home = self.home(FakePorts('9.9.9.10'))
        home.again()
        self.assertTrue(home.view()['guests'][0]['outdated'])
        again = home.invite(ident)['code']                  # The same key, another address.
        self.assertNotEqual(again, code)
        self.assertEqual({node.server for node in door_invite.read(again, now=NOW).nodes}, {'9.9.9.10'})
        self.assertFalse(home.view()['guests'][0]['outdated'])

    def test_two_processes_never_open_it_at_once(self):
        self.admit(self.home())
        second = self.home(FakePorts())
        self.fails('already_running', second.again)
        self.fails('already_running', self.admit, second, 'Boris')

    def test_a_failed_attempt_leaves_nothing_and_keeps_earlier_invitations(self):
        home = self.home()
        code = self.admit(home)['code']
        home.stop()
        self.ports.error = 'carrier_nat'
        self.fails('carrier_nat', self.admit, home, 'Boris')
        self.assertEqual([row['name'] for row in home.view()['guests']], ['Anna'])
        self.ports.error = None
        home.again()
        self.assertEqual(home.invite(home.view()['guests'][0]['id'])['code'], code)

    def test_a_port_that_the_owner_has_opened_by_hand(self):
        self.patch(portmap, 'default_gateways', lambda: {4: LOCAL})
        self.patch(portmap, 'stun_address', lambda server: PUBLIC)
        number = next(n for n in range(18443, 19443) if portmap.is_free('tcp', n) and portmap.is_free('udp', n))
        self.patch(door, 'by_hand_port', lambda known=None: known or number)
        home = self.home()
        found = door_invite.read(self.admit(home, forwarded=True)['code'], now=NOW)
        self.assertEqual({node.port for node in found.nodes}, {number})
        self.assertFalse([row for row in self.ports.log if type(row) is list])           # The router was asked for nothing.

    def test_wrong_wishes(self):
        home = self.home()
        for code, wish in (('invalid_ttl', dict(seconds=5)), ('invalid_ttl', dict(seconds=31 * 86400)), ('invalid_name', dict(name=' '))):
            self.fails(code, self.admit, home, **wish)
        for code, wish in (('invalid_preset', ('steam', None)), ('invalid_port', ('other', None)), ('invalid_port', ('moonlight', 80)),
                           ('invalid_port', ('files', 70000)), ('invalid_protocol', ('other', 80, 'icmp'))):
            self.fails(code, door.ports_of, *wish)
        self.assertEqual(door.ports_of('other', 7777, 'both'), (('tcp', 7777), ('udp', 7777)))
        self.assertEqual((self.cores, self.ports.log), ([], []))

    def test_a_damaged_file_is_said(self):
        home = self.home()
        self.admit(home)
        home.close()
        saved = json.loads(home.path.read_text('utf-8'))
        saved['guests'][0]['ports'] = [['tcp', 'x']]
        home.path.write_text(json.dumps(saved), 'utf-8')
        self.fails('storage_failed', self.home)


class Wire:
    """The two cores and the internet between them in one: every tunnel of the guest ends in the relay at home."""

    pid = os.getpid()

    def __init__(self, home):
        self.home, self.socks, self.live = home, [], True

    def load(self, payload):
        self.document = json.loads(payload)
        for row in self.document['tunnels']:
            host, _, number = row['address'].rpartition(':')
            udp = row['network'] == ['udp']
            sock = socket.socket(type=socket.SOCK_DGRAM if udp else socket.SOCK_STREAM)
            if os.name != 'nt' and not udp:         # As the core does it: the same port again right after a restart.
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((host, int(number)))
            self.socks.append(sock)
            if not udp:
                sock.listen()
                threading.Thread(target=self.listen, args=(sock, row['target']), daemon=True).start()

    def listen(self, sock, target):
        with suppress(OSError):
            while True:
                threading.Thread(target=self.serve, args=(sock.accept()[0], target), daemon=True).start()

    def serve(self, peer, target):
        name, _, number = target.rpartition(':')
        relay, account = self.home._relay, next(iter(self.home._relay.accounts.values()), None) if self.home._relay else None
        with peer, suppress(OSError):
            if account is None:
                return
            with socket.create_connection((LOCAL, relay.port), 5) as line:
                secret = account.password.encode()
                place = b'\1' + socket.inet_aton(name) if name == LOCAL else bytes([3, len(name)]) + name.encode()
                line.sendall(b'\5\1\2\1' + bytes([len(account.id)]) + account.id.encode() + bytes([len(secret)]) + secret
                             + b'\5\1\0' + place + int(number).to_bytes(2, 'big'))
                if self.exactly(line, 14)[5]:               # 2 for the way to log in, 2 for the login, 10 for the answer.
                    return
                back = threading.Thread(target=self.pipe, args=(line, peer), daemon=True)
                back.start()
                self.pipe(peer, line)
                back.join()

    @staticmethod
    def exactly(line, size):
        data = b''
        while len(data) < size:
            if not (more := line.recv(size - len(data))):
                raise OSError
            data += more
        return data

    @staticmethod
    def pipe(source, target):
        with suppress(OSError):
            while data := source.recv(65536):
                target.sendall(data)
        with suppress(OSError):
            target.shutdown(socket.SHUT_WR)

    def alive(self):
        return self.live

    def close(self):
        self.live = False
        while self.socks:
            sock = self.socks.pop()
            with suppress(OSError):                 # Linux keeps the port while a thread waits in `accept`.
                sock.shutdown(socket.SHUT_RDWR)
            sock.close()


class Guest(Pretended):
    def setUp(self):
        super().setUp()
        self.game = Site()
        self.addCleanup(self.game.close)
        self.at_home = self.home(tick=.05)

    def visit(self, code, **options):
        visit = door_guest.Visit(self.data, code, core=lambda data: Wire(self.at_home), clock=lambda: self.now[0], **options)
        self.addCleanup(visit.close)
        # No packet of a test goes to the real network card.
        self.patch(portmap, 'local_address', lambda target: None)
        return visit.open()

    @staticmethod
    def dial(visit):
        line = socket.create_connection((LOCAL, visit.view()['ports'][0]['here']), 5)
        line.settimeout(5)
        return line

    def test_the_whole_way_until_the_named_hour(self):
        visit = self.visit(self.admit(self.at_home, port=self.game.port, seconds=600)['code'])
        self.assertEqual((visit.view()['reached'], visit.view()['until']), (True, int(NOW) + 600))
        with self.dial(visit) as line:
            line.sendall(b'hello')
            self.assertEqual(line.recv(10), b'hello')
            shown = until(lambda: (view := self.at_home.view())['connected'] and view)
            self.assertEqual((shown['guests'][0]['name'], shown['guests'][0]['lines']), ('Anna', 1))
            self.now[0] += 601
            self.assertEqual(line.recv(10), b'')            # An open line ends too.
        until(lambda: not self.at_home.view()['running'])
        until(lambda: not visit.running)

    def test_the_owner_closes_it_and_open_lines_end(self):
        visit = self.visit(self.admit(self.at_home, port=self.game.port)['code'], pause=.05)
        with self.dial(visit) as line:
            line.sendall(b'hello')
            self.assertEqual(line.recv(10), b'hello')
            self.at_home.stop()
            self.assertEqual(line.recv(10), b'')
        until(lambda: visit.view()['reached'] is False)
        self.assertTrue(visit.running)                      # He may open it again, and then it goes on by itself.
        self.at_home.again()
        until(lambda: visit.view()['reached'])
        with self.dial(visit) as line:
            line.sendall(b'again')
            self.assertEqual(line.recv(10), b'again')

    def test_the_next_invitation_does_not_keep_the_line_of_a_guest_whose_time_is_over(self):
        """It takes his name out of the list before the relay has looked at the clock, and then nobody would end him."""
        visit = self.visit(self.admit(self.at_home, port=self.game.port, seconds=600)['code'])
        with self.dial(visit) as line:
            line.sendall(b'hello')
            self.assertEqual(line.recv(10), b'hello')
            with self.at_home._lock:                        # The watch waits, and the relay looks twice a second.
                self.now[0] += 601
                self.admit(self.at_home, 'Boris', 'desktop')
            with suppress(ConnectionError):
                self.assertEqual(line.recv(10), b'')
        self.assertEqual([row['name'] for row in self.at_home.view()['guests']], ['Boris'])

    def test_a_world_that_cannot_be_shown_does_not_stop_the_rest(self):
        visit = self.visit(self.admit(self.at_home, port=self.game.port)['code'], pause=.05)
        with patch.object(portmap, 'local_address', lambda target: '192.0.2.9'), \
                patch.object(door_guest, 'Doorstep', side_effect=UnblockError('port_busy')):
            until(lambda: visit.view()['listed'] is False)
            self.at_home.stop()
            until(lambda: visit.view()['reached'] is False)

    def test_a_core_that_does_not_come_back_at_once_is_tried_again(self):
        cores, refuse = [], [False]

        class Moody(Wire):
            def load(self, payload):
                if refuse[0]:
                    refuse[0] = False
                    raise UnblockError('core_timeout')
                super().load(payload)

        def core(data):
            cores.append(Moody(self.at_home))
            return cores[-1]
        visit = door_guest.Visit(self.data, self.admit(self.at_home, port=self.game.port)['code'], core=core,
                                 clock=lambda: self.now[0], pause=.05)
        self.addCleanup(visit.close)
        self.patch(portmap, 'local_address', lambda target: None)
        self.assertTrue(visit.open().view()['reached'])
        refuse[0] = True
        cores[0].close()                                    # The core at the guest has crashed.
        until(lambda: len(cores) > 2 and visit.view()['reached'])
        self.assertFalse(cores[1].live)                     # The one that has refused does not stay.

    def test_the_guest_never_hangs_up_before_the_home(self):
        home = self.admit(self.at_home, port=self.game.port, seconds=600)
        self.now[0] += .7                                   # Rounded down twice, it was two seconds too early.
        self.assertGreaterEqual(self.visit(home['code']).until, home['expires'])

    def test_a_clock_that_is_wrong_here_does_not_matter(self):
        code = self.admit(self.at_home, port=self.game.port, seconds=600)['code']
        visit = door_guest.Visit(self.data, code, core=lambda data: Wire(self.at_home), clock=lambda: NOW + 300)
        self.addCleanup(visit.close)
        self.patch(portmap, 'local_address', lambda target: None)
        self.assertEqual(visit.open().view()['until'], int(NOW) + 900)

    def test_the_document_of_the_core(self):
        code = self.admit(self.at_home, kind='other', port=7777)['code']
        found = door_invite.read(code, now=NOW)
        document = door_guest.core_config(found, {('tcp', 7777): 7777, ('udp', 7777): 7777}, 5555)
        self.assertEqual([(row['network'], row['address'], row['target'], row['proxy']) for row in document['tunnels']], [
            (['tcp'], '127.0.0.1:7777', '127.0.0.1:7777', 'tcp'), (['udp'], '127.0.0.1:7777', '127.0.0.1:7777', 'udp'),
            (['tcp'], '127.0.0.1:5555', 'door.invalid:80', 'tcp')])
        self.assertEqual([row['proxies'] for row in document['proxy-groups']], [['vless', 'hysteria2'], ['hysteria2', 'vless']])
        self.assertEqual((document['rules'], document['allow-lan']), (['MATCH,REJECT'], False))

    def test_the_number_stays_the_same_where_it_can(self):
        busy = set()
        self.patch(portmap, 'is_free', lambda protocol, number: number not in busy)
        choose = door_guest.local_port
        self.assertEqual([choose(n, ('tcp',)) for n in (25565, 22, 445, 3389)], [25565, 10022, 10445, 13389])
        busy.add(25565)
        self.assertEqual(choose(25565, ('tcp',)), 45565)
        self.fails('port_busy', choose, 25565, ('tcp',), fixed=True)

    def test_the_doorstep_is_only_for_this_computer(self):
        """The address of the network card is reached from the Wi-Fi as well."""
        target = socket.create_server((LOCAL, 0))
        self.addCleanup(target.close)
        step = door_guest.Doorstep(LOCAL, 0)                # Any number here. Really it is the one of the world.
        self.addCleanup(step.close)
        step.port = target.getsockname()[1]
        with socket.create_connection((LOCAL, step.listens), 5) as line:
            there, _ = target.accept()
            with there:
                line.sendall(b'hi')
                self.assertEqual(there.recv(10), b'hi')
        step.address = '192.0.2.9'
        with patch.object(door_guest, 'LOOPBACK', '192.0.2.10'), socket.create_connection((LOCAL, step.listens), 5) as line:
            line.settimeout(5)
            with suppress(ConnectionError):
                self.assertEqual(line.recv(10), b'')
        target.settimeout(.2)
        self.assertRaises(TimeoutError, target.accept)


    def test_the_page_hears_nothing_about_the_list_before_it_was_tried(self):
        visit = self.visit(self.admit(self.at_home, port=self.game.port)['code'])
        self.assertIsNone(visit.view()['listed'])
        with patch.object(portmap, 'local_address', lambda target: '192.0.2.9'), \
                patch.object(door_guest, 'Doorstep', side_effect=UnblockError('port_busy')), suppress(UnblockError):
            visit._world()
        self.assertIs(visit.view()['listed'], False)

    def test_a_refused_announcement_is_told(self):
        """macOS asks the person about the local network, and a no looks like a network without a way."""
        with patch.object(door_guest.socket, 'socket', side_effect=OSError(65, 'No route to host')):
            self.assertFalse(door_guest.announce(LOCAL, 25565, 'x'))


class Actions(fixture.Case):
    def setUp(self):
        super().setUp()
        for name, value in dict(own_networks=lambda outside: (), _ORDINARY=(), tunnelled=lambda local: False,
                                local_address=lambda target: None).items():
            self.enterContext(patch.object(portmap, name, value))
        self.ports, self.game = FakePorts(), Site()
        self.addCleanup(self.game.close)
        self.home = self.service._home_door = door.HomeDoor(self.data, ports=self.ports, core=lambda data: FakeCore(), tick=.05)
        self.enterContext(patch.object(friend, '_start_core', lambda data: Wire(self.home)))

    def open(self, **wish):
        return self.act('door.open', **{**dict(kind='minecraft_java', name='Anna', hours=2, port=self.game.port, agree=True), **wish})

    def shown(self, side='door'):
        return self.ok('state')['tools']['homepc'][side]

    def test_nothing_is_open_and_nothing_is_written_until_somebody_presses(self):
        del self.service._home_door
        self.assertEqual((self.shown()['running'], self.shown()['guests'], self.shown('visit')['running']), (False, [], False))
        self.assertFalse((self.data / 'unblock' / 'home-door').exists())
        self.ok('door.stop')
        self.assertFalse((self.data / 'unblock' / 'home-door').exists())
        self.service._home_door = self.home
        self.assertEqual(self.open(agree=False)['code'], 'consent_required')
        self.assertEqual(self.ports.log, [])

    def test_the_whole_way_for_both(self):
        made = self.open()['invite']
        self.assertTrue(self.service.marks.get('door'))
        state = self.ok('state')
        self.assertNotIn('PWDOOR1', json.dumps(state))
        self.assertTrue(state['tools']['homepc']['running'])        # The page goes on asking.
        self.assertEqual(self.ok('visit.read', code=made['code'])['ports'], [dict(protocol='tcp', port=self.game.port)])
        visit = self.ok('visit.open', code=made['code'], agree=True)
        self.assertTrue(visit['reached'])
        with socket.create_connection((LOCAL, visit['ports'][0]['here']), 5) as line:
            line.settimeout(5)
            line.sendall(b'hello')
            self.assertEqual(line.recv(10), b'hello')
            self.assertEqual([(row['name'], row['connected']) for row in self.shown()['guests']], [('Anna', True)])
            self.assertEqual(self.ok('door.code', guest=made['guest'])['invite']['code'], made['code'])
            self.ok('door.stop')
            self.assertEqual(line.recv(10), b'')
        self.assertIsNone(self.service.marks.get('door'))
        self.assertEqual((self.shown()['running'], self.shown()['again'], self.ports.mappings), (False, True, []))
        self.ok('door.again', agree=True)
        self.assertTrue(self.shown()['running'])
        self.ok('visit.stop')
        self.assertEqual((self.shown('visit')['running'], self.shown('visit')['again']), (False, True))
        self.assertTrue(self.ok('visit.open', agree=True)['reached'])
        self.ok('visit.stop', forget=True)
        self.assertFalse(self.shown('visit')['again'])
        self.ok('door.remove', guest=made['guest'])
        until(lambda: 'door' not in self.service.tools)             # Nobody is left who could come in.

    def test_a_wish_to_stay_hidden_wins_on_both_sides(self):
        made = self.open()['invite']
        visit = self.ok('visit.open', code=made['code'], agree=True)
        with socket.create_connection((LOCAL, visit['ports'][0]['here']), 5) as line:
            line.settimeout(5)
            line.sendall(b'hello')
            self.assertEqual(line.recv(10), b'hello')
            self.ok('save_options', hide_address=True)
            with suppress(ConnectionError):
                self.assertEqual(line.recv(10), b'')
        until(lambda: not self.home.view()['running'])
        self.assertEqual((self.shown()['stopped_by_protection'], self.shown('visit')['stopped_by_protection']), (True, True))
        for name, more in (('door.again', {}), ('visit.open', dict(code=made['code']))):
            self.assertEqual(self.act(name, agree=True, **more)['code'], 'blocked_by_protection')
        self.assertEqual(self.open()['code'], 'blocked_by_protection')
        self.ok('save_options', hide_address=False)
        self.assertFalse(self.shown()['running'])                   # It never comes back by itself.

    def test_a_home_that_cannot_be_reached_is_said_and_nothing_stays(self):
        self.ports.error = 'carrier_nat'
        self.assertEqual(self.open()['code'], 'carrier_nat')
        self.assertEqual((self.service.marks.get('door'), self.shown()['guests'], self.service.tools), (None, [], {}))

    def test_a_vpn_of_the_whole_computer_is_in_the_way(self):
        whole = patch.object(self.service.connection, 'view', lambda: dict(device=True, phase='connected'))
        with whole:
            self.assertEqual(self.open()['code'], 'vpn_is_on')
        self.assertEqual(self.ports.log, [])
        self.open()
        self.assertFalse(door_actions.door_view(self.service)['vpn'])
        with whole:                                                 # Turned on later: the page says why nobody gets in.
            self.assertTrue(door_actions.door_view(self.service)['vpn'])

    def test_removing_everything_closes_it_and_a_crash_leaves_no_port(self):
        self.open()
        self.assertEqual(undo._sharing_now(self.service)[0], 'on')
        self.service.loop.run(undo._sharing(self.service))
        self.assertEqual((undo._sharing_now(self.service), self.home.view()['running']), (('off', None), False))
        self.service.marks.set(door=True)                           # The process has ended without a word.
        self.assertTrue(self.service.left_behind())
        self.service.loop.run(self.service.close_ports())
        self.assertEqual((self.ports.log[-1], self.service.marks.get('door')), ('recover', None))

    def test_the_cleaning_after_a_crash_does_not_forget_a_door_that_opens_meanwhile(self):
        """Otherwise a second crash would leave its port open on the router."""
        admit = self.home.admit

        def while_cleaning(*args, **options):
            made = admit(*args, **options)
            door_actions.recover(self.service)
            return made
        with patch.object(self.home, 'admit', while_cleaning):
            self.open()
        self.assertTrue(self.service.marks.get('door'))
        self.ok('door.stop')
        self.assertIsNone(self.service.marks.get('door'))

    def test_another_computer_is_told_what_stays_here(self):
        self.assertEqual(self.ok('moving.look')['left'], ['results'])
        self.open()
        shown = self.ok('homepc.preview', preset='desktop', ttl_seconds=3600)
        self.ok('homepc.enable', confirm=shown['confirm'])
        left = self.ok('moving.look')['left']
        self.assertEqual(left, ['results', 'home_door', 'home_devices'])
        names = (Path(__file__).parents[3] / 'proxy_workbench/ui/leave.js').read_text('utf-8')
        from proxy_workbench.unblock.terminal import leave
        for name in (*left, 'home_exit'):                           # Each of them has a line on the page and in the terminal.
            self.assertIn(f"'{name}'", names)
            self.assertIn(name, leave._LEFT)

    def test_an_expired_or_foreign_text(self):
        self.assertEqual(self.act('visit.open', code='hello', agree=True)['code'], 'invalid_invite')
        self.assertEqual(self.act('visit.open', agree=True)['code'], 'invalid_invite')
        self.assertNotIn('visit', self.service.tools)


@unittest.skipUnless(CORE, 'PROXY_WORKBENCH_TEST_CORE_DATA is not set')
class Live(Case):
    """Game -> pinned core of the guest -> Reality or Hysteria 2 -> pinned core at home -> relay -> the chosen port."""

    cover, steady = friends.Live.cover, staticmethod(friends.Live.steady)

    def test_one_port_over_both_ways_until_it_is_closed(self):
        game, other, cover, real = Site(), Site(), self.cover(), server.render_server
        for site in (game, other):
            self.addCleanup(site.close)
        self.patch(portmap, 'own_networks', lambda outside: ())
        self.patch(portmap, '_ORDINARY', ())
        self.patch(door_invite, '_reachable', lambda node: True)

        def render(plan):
            files = real(plan)
            document = json.loads(files['config.yaml'])
            for listener in document['listeners']:
                listener['listen'] = '0.0.0.0' if listener['type'] == 'hysteria2' and os.name == 'nt' else LOCAL
                if 'reality-config' in listener:
                    listener['reality-config']['dest'] = f'{LOCAL}:{cover}'
            return dict(files, **{'config.yaml': json.dumps(document).encode()})
        self.patch(server, 'render_server', render)
        ports, forward, now = FakePorts(LOCAL), FakePorts.open, [0.0]
        ports.open = lambda wanted: forward(ports, [(protocol, inside, inside) for protocol, inside, _ in wanted])
        clock = lambda: time.time() + now[0]                # noqa: E731
        core = lambda data: self.steady(lambda: friend._start_core(CORE))       # noqa: E731
        home = door.HomeDoor(self.folder(), ports=ports, tick=.05, core=core, clock=clock)
        self.addCleanup(home.close)
        wanted = (('tcp', game.port), ('udp', game.udp_port))
        made = home.admit('Anna', 'other', wanted, 3600, cover='cover.example')
        found = door_invite.read(made['code'])
        for kinds in (('vless', 'hysteria2'), ('vless',), ('hysteria2',)):
            with self.subTest(kinds):
                code = door_invite.write('minecraft_java' if len(kinds) == 2 else 'other', wanted, found.until, [
                    links.to_link(node) for node in found.nodes if node.kind in kinds])
                visit = door_guest.Visit(self.folder(), code, core=core, clock=clock, pause=.3)
                self.addCleanup(visit.close)
                self.steady(visit.open)
                until(lambda: visit.view()['reached'])
                here = {row['protocol']: row['here'] for row in visit.view()['ports']}
                with socket.create_connection((LOCAL, here['tcp']), 10) as line:
                    line.settimeout(10)
                    line.sendall(b'hello')
                    self.assertEqual(line.recv(10), b'hello')
                    self.assertTrue(until(lambda: home.view()['guests'][0]['connected']))
                with socket.socket(type=socket.SOCK_DGRAM) as sock:
                    sock.settimeout(1)
                    for _ in range(10):                     # A datagram may be lost, ten are not.
                        sock.sendto(b'abc', (LOCAL, here['udp']))
                        with suppress(TimeoutError):
                            self.assertEqual(sock.recv(100), b'cba')
                            break
                    else:
                        self.fail('no datagram came back')
                self.closed(visit, core, other)
                if len(kinds) < 2:
                    visit.close()
                    continue
                if os.environ.get('GITHUB_ACTIONS'):        # Elsewhere the system may ask the person about the local network.
                    self.world(visit)
                keep = visit
        with socket.create_connection((LOCAL, keep.view()['ports'][0]['here']), 10) as line:
            line.settimeout(10)
            line.sendall(b'one')
            self.assertEqual(line.recv(10), b'one')
            home.stop()
            with suppress(ConnectionError):
                self.assertEqual(line.recv(10), b'')
        until(lambda: keep.view()['reached'] is False)
        self.steady(home.again)
        until(lambda: keep.view()['reached'])               # The same invitation fits again.
        with socket.create_connection((LOCAL, keep.view()['ports'][0]['here']), 10) as line:
            line.settimeout(10)
            line.sendall(b'two')
            self.assertEqual(line.recv(10), b'two')
            now[0] = 3601.0                                 # The named hour.
            with suppress(ConnectionError):
                self.assertEqual(line.recv(10), b'')
        until(lambda: not home.view()['running'])
        until(lambda: not keep.running)

    def closed(self, visit, core, other):
        """The guest's own core asked for another port, for the home network and for the internet gets nothing."""
        document = door_guest.core_config(visit.invitation, visit.ports, visit._hello)
        targets = [f'{LOCAL}:{other.port}', f'192.168.0.1:{other.port}', 'site.example:80']
        numbers = []
        for target in targets:
            with socket.socket() as probe:
                probe.bind((LOCAL, 0))
                numbers.append(probe.getsockname()[1])
        document['tunnels'] = [dict(network=['tcp'], address=f'{LOCAL}:{number}', target=target, proxy='tcp')
                               for number, target in zip(numbers, targets)]
        liar = core(None)
        try:
            liar.load(json.dumps(document).encode())
            for number, target in zip(numbers, targets):
                with self.subTest(target), suppress(ConnectionError), socket.create_connection((LOCAL, number), 10) as line:
                    line.settimeout(10)
                    line.sendall(b'hello')
                    self.assertEqual(line.recv(10), b'')
        finally:
            liar.close()
        self.assertEqual(other.accepted, 0)

    def world(self, visit):
        """The game of this computer hears about the world and gets in by the address that has announced it."""
        if sys.platform == 'darwin' and os.getuid():            # Nobody can press Allow there. Root needs no permission.
            time.sleep(3)
            return self.assertIs(visit.view()['listed'], False)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:      # As Minecraft does it.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(('', door_guest.GAMES[1]))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(door_guest.GAMES[0]) + bytes(4))
            sock.settimeout(20)
            data, (address, _) = sock.recvfrom(1024)
        self.assertIn('[MOTD]Proxy Workbench[/MOTD]', data.decode())
        number = int(data.decode().partition('[AD]')[2].partition('[/AD]')[0])
        self.assertNotEqual(address, LOCAL)
        with socket.create_connection((address, number), 10) as line:
            line.settimeout(10)
            line.sendall(b'world')
            self.assertEqual(line.recv(10), b'world')


if __name__ == '__main__':
    unittest.main()
