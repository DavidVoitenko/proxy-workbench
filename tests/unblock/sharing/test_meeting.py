"""A home without an open port: the meeting point, the network and the question about the address. Loopback only."""
from contextlib import suppress
import http.server
import ipaddress
import json
from pathlib import Path
import re
import secrets
import shutil
import socket
import ssl
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import tls
from proxy_workbench.unblock.nodes import links
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.servers import portmap, server
from proxy_workbench.unblock.sharing import family_links, friend, home_exit, home_exit_actions, meeting, meeting_actions
from proxy_workbench.unblock.sharing.friend import Settings
from proxy_workbench.unblock.ways import stun
from tests.unblock.service import test_unblock_service as fixture
from tests.support import web_support
from tests.unblock.sharing.test_home_exit import stage
from tests.unblock.sharing.test_unblock_friend import LOCAL, PUBLIC, Case, FakeCore, FakePorts, until


OTHER = '9.9.9.10'


class Stun:
    """Two STUN servers. `shift` is what the router adds to the port for the second one."""

    def __init__(self, shift=0, silent=False, address=PUBLIC, second=None):
        self.shift, self.silent, self.addresses = shift, silent, (address, second or address)
        self.socks = [socket.socket(type=socket.SOCK_DGRAM) for _ in range(2)]
        for at, sock in enumerate(self.socks):
            sock.bind((LOCAL, 0))
            threading.Thread(target=self.run, args=(sock, at), daemon=True).start()
        self.names = tuple(f'{LOCAL}:{sock.getsockname()[1]}' for sock in self.socks)

    def run(self, sock, at):
        with suppress(OSError):
            while True:
                data, peer = sock.recvfrom(1500)
                if data and not self.silent:
                    ident = data[8:20]
                    sock.sendto(stun.encode(stun.BINDING, stun.SUCCESS, [(stun.ATTR_MAPPED_ADDRESS, (
                        self.addresses[at], 40000 + at * self.shift))], transaction=ident), peer)

    def close(self):
        for sock in self.socks:
            sock.close()


class Meet:
    """The interface of a meeting point, https://github.com/apernet/hysteria-realm-server, as far as this program uses it."""

    def __init__(self, folder, token='public'):
        self.token, self.homes, self.log, self.full, self.broken = token, {}, [], False, False
        for name, text in zip(('cert', 'key'), server._certificate('localhost', time.time())):
            (folder / name).write_text(text)
        self.cert = folder / 'cert'
        meet = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def answer(self, status, **fields):
                body = json.dumps(fields).encode() if fields else b''
                self.send_response(status)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def handle_any(self):
                size = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(size) or b'null')
                _, _, name, *rest = self.path.split('/')
                login = self.headers.get('Authorization', '').removeprefix('Bearer ')
                meet.log.append((self.command, '/'.join(rest), name, body))
                if meet.broken:
                    return self.answer(502, error='broken')
                if self.command == 'DELETE':
                    meet.homes = {key: value for key, value in meet.homes.items() if value != login}
                    return self.answer(204)
                if login != meet.token:
                    return self.answer(401, error='invalid_token')
                if rest == ['connect']:
                    if not (len(body['nonce']) == 32 and len(body['obfs']) == 64 and body['addresses']):
                        return self.answer(400, error='bad_request')
                    return self.answer(200, addresses=[PUBLIC + ':1']) if name in meet.homes else self.answer(404, error='realm_not_found')
                if name in meet.homes:
                    return self.answer(409, error='realm_taken')
                if meet.full:
                    return self.answer(429, error='ip_limit_reached')
                meet.homes[name] = secrets.token_hex(8)
                return self.answer(200, session_id=meet.homes[name], ttl=60)
            do_POST = do_DELETE = handle_any

            def log_message(self, *args):
                pass
        self.server = http.server.ThreadingHTTPServer((LOCAL, 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(folder / 'cert', folder / 'key')
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        self.url = f'https://localhost:{self.server.server_port}'
        threading.Thread(target=self.server.serve_forever, args=(.05,), daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class MeetCase(Case):
    def setUp(self):
        self.patch(portmap, 'ipv6_address', lambda: None)
        self.patch(portmap, 'tunnelled', lambda local: False)
        self.meet = Meet(self.folder())
        self.addCleanup(self.meet.close)
        trusted = tls.default_context
        self.patch(tls, 'default_context', lambda: trusted(self.meet.cert))

    def stun(self, **more):
        made = Stun(**more)
        self.addCleanup(made.close)
        return made

    def point(self, token='public', **more):
        return meeting.Point(self.meet.url, token, stun=self.stun(**more).names)


class Choice(Case):
    def test_without_an_address_it_is_the_public_one_with_a_name_that_nobody_guesses(self):
        one, two = meeting.choose(), meeting.choose()
        self.assertEqual((one.url, one.token, one.own, one.place), ('https://realm.hy2.io', 'public', False, ('realm.hy2.io', 443)))
        self.assertNotEqual(one.name, two.name)
        self.assertRegex(one.name, r'\Ah[0-9a-f]{32}\Z')
        for secret in (one.name, one.token):
            self.assertNotIn(repr(secret), repr(one))
        self.assertGreaterEqual(len(one.stun), 2)           # One answer cannot show another port for every server.

    def test_an_own_meeting_point_in_every_way_that_people_write_it(self):
        for text, token, url in (('meet.example.org', 'key', 'https://meet.example.org'),
                                 (' https://Meet.example.org:8443/ ', 'key', 'https://meet.example.org:8443'),
                                 ('realm://key@meet.example.org:443/old-name', '', 'https://meet.example.org')):
            with self.subTest(text):
                found = meeting.choose(text, token)
                self.assertEqual((found.url, found.token, found.own), (url, 'key', True))
        for text, code in (('http://meet.example.org', 'https_required'), ('realm+http://k@meet.example.org/x', 'https_required'),
                           ('192.168.1.5', 'public_address_required'), ('nas', 'public_address_required'),
                           ('meet.example.org/v1?x=1', 'invalid_meeting'), ('meet.example.org:0', 'invalid_port'),
                           ('meet.example.org:x', 'invalid_meeting')):
            with self.subTest(text):
                self.fails(code, meeting.choose, text, 'key')
        self.fails('meeting_denied', meeting.choose, 'meet.example.org')

    def test_the_same_point_keeps_its_name_and_its_token(self):
        first = meeting.choose('meet.example.org', 'key')
        self.assertEqual(meeting.choose('https://meet.example.org', '', first), first)
        self.assertEqual(meeting.choose('meet.example.org', 'new', first).name, first.name)
        self.assertNotEqual(meeting.choose('', '', first).name, first.name)
        self.assertNotEqual(meeting.renamed(first).name, first.name)


class Core(Case):
    def test_the_only_listener_waits_at_the_meeting_point_past_the_rules_for_guests(self):
        plan, point = server.create_plan('203.0.113.1', cover='cover.example', users=['g1', 'g2']), meeting.Point()
        document = json.loads(friend.core_config(plan, [friend.Account('g1', friend.Limits())], 1080, {'udp': 5000}, point))
        listener, = document['listeners']
        self.assertEqual((listener['type'], listener['port'], sorted(listener['users'])), ('hysteria2', 5000, ['g1', 'g2']))
        self.assertEqual(listener['realm-opts'], dict(point.options(), proxy='DIRECT'))
        self.assertNotIn('masquerade', listener)
        self.assertIn(listener['listen'], ('::', '0.0.0.0'))
        self.assertEqual(document['rules'][-2:], ['IN-USER,g1,g1', 'MATCH,REJECT'])

    def test_the_code_of_a_device_is_one_link_that_every_program_of_ours_reads(self):
        plan, point = server.create_plan('203.0.113.1', cover='cover.example', users=['g1', 'g2']), meeting.Point()
        node = meeting.node(point, plan, 'g2')
        read = links.parse_link(links.to_link(node))
        self.assertEqual((read.server, read.options['password'], read.options['fingerprint'], read.options['realm-opts']), (
            'realm.hy2.io', plan.users[1].password, plan.fingerprint, point.options()))
        self.assertNotIn('203.0.113.1', links.to_link(node))        # The address of the home is not in it.
        self.assertTrue(links.to_link(node).startswith('hysteria2+realm://public@realm.hy2.io/h'))


class Look(MeetCase):
    def test_an_ordinary_router_is_told_from_one_with_another_port_for_everybody(self):
        self.assertEqual(meeting.network(self.stun().names), meeting.Network(PUBLIC, None, False))
        self.assertIsNone(meeting.network(self.stun(shift=2).names).refusal)        # The core guesses ports in a row.
        for made in (self.stun(shift=900), self.stun(second=OTHER)):
            self.assertEqual(meeting.network(made.names).refusal, 'meeting_random')
        self.patch(meeting, '_seen', lambda servers, family: {})
        self.assertEqual(meeting.network().refusal, 'meeting_udp')

    def test_ipv6_needs_no_luck_with_ports(self):
        self.patch(portmap, 'ipv6_address', lambda: '2606:4700::5')
        four, six = {'a': (PUBLIC, 1), 'b': (PUBLIC, 900)}, {'a': ('2606:4700::5', 7)}
        self.patch(meeting, '_seen', lambda servers, family: six if family == socket.AF_INET6 else four)
        found = meeting.network()
        self.assertEqual((found.refusal, found.usable), (None, '2606:4700::5'))

    def test_a_silent_server_takes_a_moment_and_not_for_ever(self):
        begun = time.monotonic()
        self.assertEqual(meeting._seen(self.stun(silent=True).names, socket.AF_INET, timeout=.4), {})
        self.assertLess(time.monotonic() - begun, 5)

    def test_every_answer_of_the_check(self):
        self.assertEqual(meeting.look(self.point()), dict(state='ready', host='localhost', own=True, only_ipv6=False))
        self.assertEqual(self.meet.homes, {})                       # The check does not enter this home anywhere.
        self.assertEqual({row[:2] for row in self.meet.log}, {('POST', 'connect')})
        self.assertNotIn(PUBLIC, json.dumps(self.meet.log))
        self.assertEqual(meeting.look(self.point(shift=900))['state'], 'meeting_random')
        self.assertEqual(meeting.look(self.point(token='wrong'))['state'], 'meeting_denied')
        self.meet.broken = True
        self.assertEqual(meeting.look(self.point())['state'], 'meeting_silent')

    def test_without_internet_nobody_blames_udp(self):
        self.patch(meeting, '_seen', lambda servers, family: {})
        point = self.point()
        node = meeting.node(point, server.create_plan('203.0.113.1', cover='cover.example', users=['g1']), 'g1')
        self.patch(portmap, 'default_gateways', lambda: {})
        for self.meet.broken in (False, True):
            for found in (meeting.look(point), meeting.why(node)):
                self.assertEqual(found['state'], 'meeting_udp')     # Something answers, so only the datagrams are missing.
            self.fails('meeting_udp', meeting.Door(point).open, [('udp', 5000, 5000)])
        self.meet.close()
        for found in (meeting.look(point), meeting.why(node)):
            self.assertEqual(found['state'], 'offline')
        self.fails('offline', meeting.Door(point).open, [('udp', 5000, 5000)])

    def test_the_name_is_tried_and_given_back(self):
        point = self.point()
        self.assertTrue(meeting.try_name(point, [PUBLIC + ':9']))
        self.assertEqual(self.meet.homes, {})
        self.meet.homes[point.name] = 'from before a crash'
        self.assertFalse(meeting.try_name(point, [PUBLIC + ':9']))
        self.meet.homes.clear()
        self.meet.full = True
        self.fails('meeting_full', meeting.try_name, point, [PUBLIC + ':9'])
        self.fails('meeting_silent', meeting.ask, meeting.Point('https://localhost:1'), 'POST', '')


class Why(MeetCase):
    def setUp(self):
        super().setUp()
        self.patch(meeting, '_AGAIN', 0)

    def test_a_home_that_signs_in_again_at_this_moment_is_not_away(self):
        plan, answers = server.create_plan('203.0.113.1', cover='cover.example', users=['g1']), [('gone', []), ('here', [OTHER])]
        node = meeting.node(self.point(), plan, 'g1')
        self.patch(meeting, '_call', lambda point: answers.pop(0))
        self.assertEqual(meeting.why(node)['state'], 'ready')
        answers += [('gone', [])] * 2
        self.assertEqual((meeting.why(node)['state'], answers), ('home_away', []))

    def test_the_other_side_learns_why_a_home_does_not_answer(self):
        plan = server.create_plan('203.0.113.1', cover='cover.example', users=['g1'])

        def why(**more):
            self.at = self.point(**more)
            return meeting.why(links.parse_link(links.to_link(meeting.node(self.at, plan, 'g1'))))
        self.assertEqual(why(), dict(state='home_away', host='localhost'))
        self.assertNotIn(PUBLIC, json.dumps(self.meet.log))         # The address of this network is not in the question.
        self.assertEqual(why(shift=900)['state'], 'home_away')      # The home comes first: without it no network helps.
        self.patch(meeting, '_call', lambda point: ('here', [OTHER]))
        self.assertEqual([why()['state'], why(shift=900)['state']], ['ready', 'meeting_random'])
        self.patch(meeting, '_seen', lambda servers, family: {})
        self.assertEqual(why()['state'], 'meeting_udp')

    def test_nobody_is_sent_in_circles_who_sits_behind_the_router_of_the_home(self):
        plan = server.create_plan('203.0.113.1', cover='cover.example', users=['g1'])
        point = self.point()
        self.meet.homes[point.name] = 'core'                        # It stands at PUBLIC, and so do the STUN servers see this network.
        node = meeting.node(point, plan, 'g1')
        self.assertEqual(meeting.why(node)['state'], 'same_address')
        six = '2606:4700::5'
        self.patch(meeting, 'network', lambda servers: meeting.Network(PUBLIC, six))
        self.assertEqual(meeting.why(node)['state'], 'same_address')
        self.patch(meeting, '_call', lambda point: ('here', [PUBLIC, six]))     # Over IPv6 no router has to turn anybody around.
        self.assertEqual(meeting.why(node)['state'], 'ready')

    def test_only_homes_with_a_meeting_point_that_we_understand_are_asked(self):
        plan = server.create_plan('203.0.113.1', cover='cover.example', users=['g1'])
        node = meeting.node(meeting.Point(), plan, 'g1')
        self.assertEqual(meeting.met(node).url, 'https://realm.hy2.io')
        realm = node.options['realm-opts']
        for change in ({'enable': False}, {'server-url': 'http://meet.example.org'}, {'sni': 'x.example'}):
            with self.subTest(change):
                other = node.replace(realm_opts={**realm, **change})
                self.assertIsNone(meeting.met(other))
                self.fails('unsupported_link', meeting.why, other)


class DoorTests(MeetCase):
    def door(self, **more):
        self.patch(portmap, 'default_gateways', lambda: {4: LOCAL})
        self.patch(portmap, 'local_address', lambda target: LOCAL)
        point = self.point(**more)
        return meeting.Door(point), point

    def test_open_prove_and_look(self):
        door, point = self.door()
        found = door.open([('udp', 5000, 5000)])
        self.assertEqual((found.address, [rule.protocol for rule in found.mappings]), (PUBLIC, ['udp']))
        threading.Timer(.3, self.meet.homes.update, [{point.name: 'core'}]).start()
        door.prove()
        self.assertFalse(door.moved())
        self.meet.broken = True                         # Devices that are inside go on without the meeting point.
        self.assertFalse(door.moved())
        self.assertTrue(door.silent)
        self.meet.broken = False
        self.meet.homes.clear()                         # The core was forgotten. One look proves nothing.
        self.assertEqual((door.moved(), door.silent, door.pace), (False, False, 15))
        self.assertTrue(door.moved())
        self.assertEqual((door.close(), door.mappings, door.moved()), ((), [], True))

    def test_a_home_that_arrives_late_is_looked_at_soon_and_counts_then(self):
        self.patch(meeting, '_PROOF', .1)
        door, point = self.door()
        door.open([('udp', 5000, 5000)])
        self.fails('core_timeout', door.prove)
        self.assertEqual((door.met, door.pace), (False, 15))
        self.meet.homes[point.name] = 'core'
        self.assertFalse(door.moved())
        self.assertEqual((door.met, door.pace), (True, 120))

    def test_another_network_of_the_computer_is_a_reason_to_begin_again_and_no_network_is_not(self):
        door, _ = self.door()
        door.open([('udp', 5000, 5000)])
        with patch.object(meeting.Door, '_local', lambda door: '10.0.0.9'):
            self.assertTrue(door.moved())
        with patch.object(meeting.Door, '_local', lambda door: None):
            self.assertFalse(door.moved())
        self.patch(portmap, 'tunnelled', lambda local: True)
        self.assertFalse(door.moved())
        self.fails('vpn_is_on', meeting.Door(door.point).open, [('udp', 5000, 5000)])

    def test_a_network_that_cannot_do_it_is_refused_before_anybody_hears_of_the_home(self):
        door, _ = self.door(shift=900)
        self.fails('meeting_random', door.open, [('udp', 5000, 5000)])
        self.assertEqual((self.meet.log, door.mappings), ([], []))

    def test_a_home_that_does_not_arrive_is_not_called_open(self):
        self.patch(meeting, '_PROOF', .1)
        door, point = self.door()
        door.open([('udp', 5000, 5000)])
        self.fails('core_timeout', door.prove)
        self.patch(meeting, '_TTL', .1)
        self.meet.homes[point.name] = 'somebody else'
        door.open([('udp', 5000, 5000)])
        self.patch(meeting, 'knock', lambda point: 'deaf')
        self.fails('meeting_taken', door.prove)
        threading.Timer(.2, door.cancel).start()
        self.patch(meeting, '_PROOF', 60)
        self.fails('cancelled', door.prove)


class FakeDoor(FakePorts):
    pace = 120

    def __init__(self, point):
        super().__init__()
        self.point, self.silent, self.proved, self.met = point, False, 0, False

    def prove(self):
        self.proved += 1
        if self.error:
            raise UnblockError(self.error)
        self.met = True


class HomeCase(Case):
    def setUp(self):
        self.patch(portmap, 'own_networks', lambda outside: (ipaddress.ip_network(outside),))
        self.patch(portmap, 'tunnelled', lambda local: False)
        self.patch(portmap, '_ORDINARY', ())
        self.data, self.now, self.ports, self.cores, self.doors, self.broken = self.folder(), [1_800_000_000.0], FakePorts(), [], [], None
        self.home = self.make()

    def make(self):
        def core(data):
            self.cores.append(FakeCore())
            return self.cores[-1]

        def door(point):
            self.doors.append(FakeDoor(point))
            self.doors[-1].error = self.broken
            return self.doors[-1]
        home = home_exit.HomeExit(self.data, ports=self.ports, core=core, door=door, clock=lambda: self.now[0], tick=3600)
        self.addCleanup(home.close)
        return home

    def start(self, **terms):
        return self.home.start(self.home.terms(**{'name': 'Phone', 'point': meeting.choose('', '', self.home.point), **terms})['confirm'])


class Home(HomeCase):
    def test_the_way_through_a_meeting_point_asks_nothing_of_the_router(self):
        shown = self.home.terms(name='Phone', point=meeting.choose())
        self.assertEqual({(row['where'], row['protocol']) for row in shown['ports']}, {('this_computer', 'udp')})
        self.assertIn(dict(who='meeting_point', sees=['your_ip', 'guest_ip', 'time_online'], name='realm.hy2.io'), shown['sees'])
        self.assertNotIn('router_rule', shown['warnings'])
        self.assertIsNone(self.home.point)                      # Nothing has changed yet.
        invite, = self.home.start(shown['confirm'])['invites']
        self.assertEqual(self.ports.log, ['recover'])           # Only a rule from an earlier time is taken back.
        node, = map(links.parse_link, invite['links'])
        self.assertEqual((node.kind, node.server, node.name), ('hysteria2', 'realm.hy2.io', 'Home'))
        self.assertEqual(node.options['realm-opts']['realm-id'], self.home.point.name)
        self.assertEqual([row['type'] for row in self.cores[-1].documents[-1]['listeners']], ['hysteria2'])
        self.assertEqual(self.home.view()['meeting'], dict(host='realm.hy2.io', own=False, silent=False))
        self.assertNotIn(self.home.point.name, json.dumps(self.home.view()))
        self.assertEqual(self.doors[-1].proved, 1)

    def test_another_address_needs_no_new_code(self):
        invite, = self.start()['invites']
        self.doors[-1].address, self.doors[-1].away = OTHER, True
        self.home._look = 0
        self.home.check()
        self.assertEqual((len(self.doors), self.doors[-1].proved), (2, 1))
        self.assertFalse(self.home.view()['devices'][0]['outdated'])
        self.assertEqual(self.home.invite(invite['guest'])['link'], invite['link'])
        # Unchanged, the listener would not begin again, so there was a moment without one.
        self.assertEqual([len(row['listeners']) for row in self.cores[-1].documents], [1, 0, 1])
        self.fails('nothing_to_share', self.home.address_message)

    def test_a_home_that_is_found_later_than_expected_is_open_again(self):
        self.start()
        self.doors[-1].away, self.broken, self.home._look = True, 'meeting_silent', 0
        self.fails('meeting_silent', self.home.check)
        self.home._look = 0
        self.home.check()                                       # Nobody has seen the home there yet.
        self.assertEqual(self.home.view()['phase'], 'reconnecting')
        self.doors[-1].met, self.home._look = True, 0           # What `Door.moved` notes when the home answers after all.
        self.home.check()
        self.assertEqual((self.home.view()['phase'], len(self.doors)), ('running', 2))

    def test_a_name_that_somebody_else_has_is_replaced_by_the_next_attempt_of_the_person(self):
        invite, = self.start(autostart=True)['invites']
        name = self.home.point.name
        self.home.close()
        self.broken = 'meeting_taken'
        self.fails('meeting_taken', self.home.resume)           # By itself the program keeps the codes.
        self.assertEqual(self.home.point.name, name)
        self.fails('meeting_taken', self.start)
        self.assertNotEqual(self.home.point.name, name)
        self.assertNotIn(name, self.home.path.with_name('meeting.json').read_text(encoding='utf-8'))
        self.broken, name = None, self.home.point.name
        self.start()
        self.assertEqual((self.home.point.name, self.doors[-1].point.name), (name, name))
        self.assertTrue(self.home.view()['devices'][0]['outdated'])
        self.assertNotEqual(self.home.invite(invite['guest'])['link'], invite['link'])

    def test_any_other_failure_keeps_the_name(self):
        self.start()
        name = self.home.point.name
        self.home.stop()
        self.broken = 'meeting_silent'
        self.fails('meeting_silent', self.start)
        self.assertEqual(self.home.point.name, name)

    def test_the_end_tells_the_meeting_point(self):
        self.start()
        core = self.cores[-1]
        self.home.stop()
        self.assertEqual((core.documents[-1]['listeners'], core.live), ([], False))

    def test_codes_of_both_ways_stay_good(self):
        by_port, = self.start(point=None)['invites']
        self.assertEqual([links.parse_link(text).kind for text in by_port['links']], ['vless', 'hysteria2'])
        self.home.stop()
        self.start()
        ident = by_port['guest']
        self.assertTrue(self.home.view()['devices'][0]['outdated'])
        met = self.home.invite(ident)
        name = self.home.point.name
        self.home.stop()
        self.start(point=None)
        self.assertEqual(self.home.invite(ident)['links'], by_port['links'])
        self.assertFalse(self.home.meets)
        self.home.stop()
        self.start()
        self.assertEqual((self.home.invite(ident)['links'], self.home.point.name), (met['links'], name))

    def test_a_removed_device_loses_its_key_and_the_last_one_takes_the_name_along(self):
        first, = self.start()['invites']
        second = self.home.add_guest('Laptop')
        name = self.home.point.name
        self.home.revoke(first['guest'])
        listener, = self.cores[-1].documents[-1]['listeners']
        self.assertNotIn(first['guest'], listener['users'])
        self.assertEqual((listener['realm-opts']['realm-id'], self.home.point.name), (name, name))
        self.home.revoke(second)
        listener, = self.cores[-1].documents[-1]['listeners']
        self.assertNotEqual(listener['realm-opts']['realm-id'], name)
        self.assertEqual(self.doors[-1].point.name, listener['realm-opts']['realm-id'])

    def test_a_failed_start_changes_nothing(self):
        self.start(point=None)
        self.home.stop()
        self.broken = 'meeting_random'
        self.fails('meeting_random', self.start)
        self.assertEqual((self.home.point, self.home.meets, self.home.enabled), (None, False, False))
        self.assertFalse(self.home.path.with_name('meeting.json').exists())

    def test_it_comes_back_the_same_way_and_an_earlier_version_can_read_its_file(self):
        self.start(autostart=True)
        saved = json.loads(self.home.path.read_text(encoding='utf-8'))
        self.assertEqual(set(saved), {'schema', 'enabled', 'settings', 'plan', 'internal', 'guests'})
        self.assertNotIn('forwarded', saved['settings'])
        name = self.home.point.name
        self.home.close()
        self.home = self.make()
        self.assertTrue(self.home.resume())
        self.assertEqual((self.home.point.name, self.home.meets, self.doors[-1].point.name), (name, True, name))

    def test_a_damaged_name_is_an_error_and_not_another_home(self):
        self.start()
        self.home.stop()
        self.home.path.with_name('meeting.json').write_text('{"schema":1,"on":true,"url":"http://x","token":"","name":"","stun":[]}')
        self.fails('storage_failed', self.make)


class Actions(fixture.Case):
    def setUp(self):
        super().setUp()
        for name, value in dict(own_networks=lambda outside: (ipaddress.ip_network(outside),), _ORDINARY=(),
                                tunnelled=lambda local: False).items():
            self.enterContext(patch.object(portmap, name, value))
        self.ports = FakePorts()
        more = dict(ports=self.ports, core=lambda data: FakeCore(), door=FakeDoor, tick=3600)
        self.service._home_exit = self.home = home_exit.HomeExit(self.data, **more)
        self.service._friend = self.friend = friend.Sharing(self.data, **more)
        self.state = 'ready'
        self.enterContext(patch.object(meeting, 'look', lambda point: dict(
            state=self.state, host=point.place[0], own=point.own, only_ipv6=False)))

    def tool(self, name='homeexit'):
        return self.ok('state')['tools'][name]

    def codes(self):
        return [row['code'] for row in self.ok('state')['events']]

    def begin(self, agree=False, **terms):
        shown = self.ok('homeexit.preview', **{'name': 'Phone', 'meeting': True, **terms})
        return shown, self.ok('homeexit.start', confirm=shown['confirm'], **(dict(agree=True) if agree else {}))

    def test_the_whole_way_without_a_port(self):
        self.assertEqual(self.ok('homeexit.meeting')['state'], 'ready')
        self.assertEqual((self.home.point, self.ports.log), (None, []))
        shown, reply = self.begin()
        self.assertEqual((shown['meeting'], shown['router'], len(shown['computer']), shown['open']), ('realm.hy2.io', [], 1, False))
        self.assertTrue(reply['code']['link'].startswith('hysteria2+realm://'))
        self.assertEqual(self.tool()['meeting'], dict(host='realm.hy2.io', own=False, silent=False))
        self.assertEqual(self.ok('homeexit.saved')['meeting'], dict(on=True, own=''))

    def test_an_own_meeting_point_is_remembered_without_showing_its_token(self):
        self.begin(address='meet.example.org:8443', token='sekret')
        saved = self.ok('homeexit.saved')
        self.assertEqual(saved['meeting'], dict(on=True, own='meet.example.org:8443'))
        self.assertNotIn('sekret', json.dumps([saved, self.ok('state')]))
        name = self.home.point.name
        self.ok('homeexit.stop')
        self.ok('homeexit.preview', name='Phone', meeting=True, address='meet.example.org:8443')
        self.assertEqual((self.home.next_point.name, self.home.next_point.token), (name, 'sekret'))

    def test_a_hidden_address_is_a_question_before_anything_opens(self):
        self.service.save_options(dict(hide_address=True))
        self.assertEqual(self.act('homeexit.meeting')['code'], 'shows_address')
        self.assertEqual(self.ok('homeexit.meeting', agree=True)['state'], 'ready')
        shown = self.ok('homeexit.preview', name='Phone')
        self.assertTrue(shown['open'])
        self.assertEqual(self.act('homeexit.start', confirm=shown['confirm'])['code'], 'shows_address')
        self.assertEqual((self.ports.log, self.tool()['running']), ([], False))
        self.ok('homeexit.start', confirm=shown['confirm'], agree=True)     # The same confirmation is still good.
        self.assertEqual((self.tool()['running'], self.tool()['asks'], self.tool()['hidden']), (True, False, True))

    def test_a_wish_to_stay_offline_without_a_server_asks_before_the_check_too(self):
        self.service.save_options(dict(kill_switch=True))
        for name in ('homeexit.meeting', 'sharing.meeting'):
            self.assertEqual(self.act(name)['code'], 'shows_address')
            self.assertEqual(self.ok(name, agree=True)['state'], 'ready')

    def test_the_answer_lasts_over_a_power_cut(self):
        self.service.save_options(dict(hide_address=True))
        self.begin(agree=True, autostart=True)
        self.service.loop.run(self.service.drop('homeexit'))
        with patch.object(home_exit_actions, '_AGAIN', (0, 0)):
            self.service.loop.run(home_exit_actions.come_back(self.service))
        self.assertTrue(self.tool()['running'])

    def test_a_protection_that_came_later_is_told_and_waits_for_an_answer_after_a_restart(self):
        self.begin(autostart=True)
        self.assertNotIn('door_open', self.codes())
        self.service.save_options(dict(shield='two'))
        self.assertTrue(self.tool()['running'])
        self.assertEqual((self.tool()['asks'], self.tool()['closes'], self.codes()[-1]), (True, True, 'door_open'))
        self.service.save_options(dict(country='DE'))           # Another choice is no reason to say it again.
        self.assertEqual([row['name'] for row in self.ok('state')['events'] if row['code'] == 'door_open'], [None])
        self.service.loop.run(self.service.drop('homeexit'))
        with patch.object(home_exit_actions, '_AGAIN', (0, 0)):
            back = self.service.loop.submit(home_exit_actions.come_back(self.service))
            until(lambda: getattr(self.service, '_wake_waiters', None))
            self.assertEqual((self.tool()['running'], self.ok('homeexit.saved')['asks']), (False, True))
            self.ok('homeexit.answer', open=True)
            back.result(20)
        self.assertEqual((self.tool()['running'], self.ok('homeexit.saved')['asks']), (True, False))

    def test_a_protection_that_is_off_again_opens_the_way_too(self):
        self.begin(autostart=True)
        self.service.save_options(dict(hide_address=True))
        self.service.loop.run(self.service.drop('homeexit'))
        with patch.object(home_exit_actions, '_AGAIN', (0, 0)):
            back = self.service.loop.submit(home_exit_actions.come_back(self.service))
            until(lambda: getattr(self.service, '_wake_waiters', None))
            self.service.save_options(dict(hide_address=False))
            back.result(20)
        self.assertTrue(self.tool()['running'])

    def test_an_exit_from_before_the_question_comes_back_as_it_did(self):
        self.begin(autostart=True)
        self.service.private.set(homeexit_visible=None)
        self.service.save_options(dict(hide_address=True))
        self.service.loop.run(self.service.drop('homeexit'))
        with patch.object(home_exit_actions, '_AGAIN', (0, 0)):
            self.service.loop.run(home_exit_actions.come_back(self.service))
        # It would open again after the next restart too, so the window must not promise that it stays closed.
        self.assertEqual((self.tool()['running'], self.tool()['asks'], self.tool()['closes']), (True, True, False))

    def test_sharing_takes_the_same_way_after_the_check(self):
        self.assertEqual(self.ok('sharing.way'), dict(ok=True, on=False, own='', next=None, open=False))
        self.state = 'meeting_random'
        self.assertEqual(self.ok('sharing.meeting')['state'], 'meeting_random')
        self.assertIsNone(self.friend.next_point)
        self.state = 'ready'
        self.ok('sharing.meeting')
        self.assertEqual(self.ok('sharing.way')['next'], dict(host='realm.hy2.io', own=False))
        shown = self.ok('sharing.preview')
        self.assertEqual((shown['router'], [row.rpartition('/')[2] for row in shown['computer']], shown['meeting']), ([], ['udp'], 'realm.hy2.io'))
        reply = self.ok('sharing.start', confirm=shown['confirm'])
        self.assertTrue(reply['invite'].startswith('hysteria2+realm://'))
        self.assertEqual(self.tool('sharing')['meeting'], dict(host='realm.hy2.io', own=False, silent=False))
        self.ok('sharing.stop')
        self.assertEqual(self.ok('sharing.preview')['meeting'], 'realm.hy2.io')     # The same way as the last time, and the review says so.
        self.ok('sharing.router')
        shown = self.ok('sharing.preview')
        self.assertEqual((shown['router'], shown['meeting']), (['443/tcp', '443/udp'], None))

    def test_sharing_asks_too_and_says_so_in_its_review(self):
        self.service.save_options(dict(hide_address=True))
        shown = self.ok('sharing.preview')
        self.assertIn('guests_see_address', shown['warnings'])
        self.assertEqual(self.act('sharing.start', confirm=shown['confirm'])['code'], 'shows_address')
        self.assertEqual(self.ports.log, [])
        self.ok('sharing.start', confirm=shown['confirm'], agree=True)
        self.assertTrue(self.tool('sharing')['running'])
        self.service.save_options(dict(country='DE'))
        self.assertNotIn('door_open', self.codes())             # He knows it already.
        self.service.save_options(dict(hide_address=False))
        self.service.save_options(dict(hide_address=True))
        self.assertEqual(self.codes().count('door_open'), 1)

    def test_a_saved_home_can_be_asked_about(self):
        plan = server.create_plan('203.0.113.1', cover='cover.example', users=['g1'])
        node = meeting.node(meeting.Point(), plan, 'g1')
        self.ok('add', text='\n'.join([links.to_link(node), 'vless://a8f5f167-44f4-4d8c-8b0e-8f5f167f44f4@b.example.org:443?security=tls#Other']))
        ident, = self.ok('family.homes')['homes']
        self.enterContext(patch.object(meeting, 'why', lambda node: dict(state='home_away', host=node.server)))
        self.assertEqual(self.ok('family.why', id=ident)['state'], 'home_away')
        self.assertEqual(self.act('family.why', id='0' * 16)['code'], 'unknown_node')
        self.service.save_options(dict(hide_address=True))
        self.assertEqual(self.act('family.why', id=ident)['code'], 'shows_address')
        self.assertEqual(self.ok('family.why', id=ident, agree=True)['state'], 'home_away')
        self.enterContext(patch.object(self.service.connection, 'view', lambda: dict(device=True, phase='connected')))
        self.assertEqual(self.act('family.why', id=ident, agree=True)['code'], 'vpn_is_on')


class Words(unittest.TestCase):
    def test_the_warning_about_guests_is_not_the_reason_of_another_failure(self):
        # After a failed connection the page looks for the reason among the newest events that have a text for an error.
        source = (Path(__file__).resolve().parents[3] / 'proxy_workbench' / 'ui' / 'unblock.js').read_text(encoding='utf-8')
        code, = re.findall(r"\['(\w+)', 'help\.addressOpen'\]", source)
        events = re.search(r'const eventKeys = new Map\(Object\.entries\(\{(.*?)\}\)', source, re.S)[1]
        self.assertIn('address_open', re.findall(r'\w+', events))
        self.assertNotIn(code, re.findall(r'\w+', events))
        self.assertEqual(code, 'guests_see_address')


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class Window(unittest.TestCase):
    def test_the_way_without_a_port_in_the_window(self):
        web_support.node_ok(stage() + r"""
(async () => {
  const panel = el('homeexit'), box = part('meeting');
  const named = type => box.children.flatMap(function walk(item) { return [...(item.type === type ? [item] : []), ...item.children.flatMap(walk)]; })[0];
  const place = named('text'), key = named('password');
  answers['homeexit.saved'] = {devices: [], forwarded: false, autostart: false, host: null, meeting: {on: false, own: ''}, asks: false};
  panel.open = true;
  await panel.fire('toggle');
  assert.equal(box.hidden, true);
  // The port of the router is the first choice: where it opens, nobody hears of a meeting point.
  answers['homeexit.check'] = {state: 'ready', why: null, ipv6: false, port: 8443, computer: '192.168.7.5', address: '9.9.9.7'};
  await part('check').fire('click');
  assert.equal(box.hidden, true);

  // Behind the address of a provider it is offered, with who sees what, and nobody is asked yet.
  answers['homeexit.check'] = {state: 'no', why: 'shared', ipv6: false, port: 8443, computer: '192.168.7.5', address: '9.9.9.7'};
  await part('check').fire('click');
  assert.deepEqual([box.hidden, part('form').hidden, calls.some(([action]) => action === 'homeexit.meeting')], [false, true, false]);
  for (const word of ['how', 'sees', 'public', 'needs', 'checkHint']) assert.ok(box.words().includes('meeting.' + word), word);

  // A network that cannot do it says so, and there is no switch.
  answers['homeexit.meeting'] = {state: 'meeting_random', host: 'realm.hy2.io', own: false, only_ipv6: false};
  await press(box, 'meeting.check');
  assert.deepEqual([box.words().includes('err.meetingRandom'), part('form').hidden], [true, true]);

  // An own meeting point is another question.
  place.value = ' meet.example.org ';
  key.value = 'sekret';
  await place.fire('input');
  assert.equal(box.words().includes('err.meetingRandom'), false);
  answers['homeexit.meeting'] = {state: 'ready', host: 'meet.example.org', own: true, only_ipv6: false};
  await press(box, 'meeting.check');
  assert.deepEqual(calls.at(-1), ['homeexit.meeting', {address: 'meet.example.org', token: 'sekret'}]);
  assert.deepEqual([part('form').hidden, part('host-box').hidden, part('myself-box').hidden, part('myself').required], [false, true, true, false]);

  // The review is about this way. Somebody who hides his address sees who will see it, and can leave it closed.
  answers['homeexit.preview'] = {confirm: 'one', router: [], computer: ['50000/udp'], devices: ['Phone'], meeting: 'meet.example.org', open: true};
  part('name').value = 'Phone';
  await part('form').fire('submit');
  assert.deepEqual(calls.at(-1), ['homeexit.preview', {name: 'Phone', title: 'homeexit.place', forwarded: false, autostart: false, host: '',
    meeting: true, address: 'meet.example.org', token: 'sekret'}]);
  assert.ok(part('ports').textContent.startsWith('homeexit.meetingPorts'));
  const seen = part('open').words();
  assert.ok(seen.includes('homeexit.openDevices') && seen.includes('homeexit.openSites') && seen.includes('homeexit.openMeeting:{"host":"meet.example.org"}'));
  assert.deepEqual([part('open').hidden, part('leave').hidden, part('start').textContent], [false, false, 'homeexit.openAnyway']);
  await part('leave').fire('click');
  assert.deepEqual([part('review').hidden, calls.some(([action]) => action === 'homeexit.start')], [true, false]);
  await part('form').fire('submit');
  answers['homeexit.start'] = {code: {device: 'g1', name: 'Phone', link: 'hysteria2+realm://k@meet.example.org/h1', invite: 'x', qr_svg: '<svg>'}};
  await part('start').fire('click');
  assert.deepEqual(calls.at(-1), ['homeexit.start', {confirm: 'one', agree: true}]);
  assert.ok(part('code').words().includes('homeexit.codeMet'));

  // Without a hidden address there is no such question.
  answers['homeexit.preview'] = {...answers['homeexit.preview'], open: false};
  await part('form').fire('submit');
  assert.deepEqual([part('open').hidden, part('leave').hidden, part('start').textContent], [true, true, 'turnOn']);
  await part('start').fire('click');
  assert.deepEqual(calls.at(-1), ['homeexit.start', {confirm: 'one'}]);

  // On: where the home waits. The name at the meeting point goes with the last device, and the window says what stays.
  const phone = {id: 'g1', name: 'Phone', online: false, used: 0, seen: null, away: false, outdated: false}, laptop = {...phone, id: 'g2', name: 'Laptop'};
  home = {running: true, phase: 'running', online: 0, vpn: false, only_ipv6: false, away: false, asks: false, hidden: true,
    meeting: {host: 'meet.example.org', own: true, silent: false}, devices: [phone, laptop]};
  page.render();
  assert.deepEqual(part('notes').words(), ['homeexit.meetingOn:{"host":"meet.example.org"}', 'homeexit.notAway', 'homeexit.notMet', 'homeexit.openKnown']);
  await press(part('list'), 'devices.remove');
  assert.ok(questions.at(-1).endsWith('homeexit.removeMet'));
  home = {...home, meeting: {...home.meeting, silent: true}, devices: [phone]};
  page.render();
  assert.ok(part('notes').words().includes('homeexit.meetingSilent:{"host":"meet.example.org"}'));
  await press(part('list'), 'devices.remove');
  assert.ok(questions.at(-1).endsWith('homeexit.removeLast'));

  // A wish that came later: the door is open, the window says so and can close it.
  assert.equal(part('question').hidden, true);
  home = {...home, asks: true, closes: false};
  page.render();
  assert.deepEqual(part('question').words(), ['homeexit.openLater', 'homeexit.leaveOpen', 'turnOff']);
  home = {...home, closes: true};
  page.render();
  assert.deepEqual(part('question').words(), ['homeexit.openLater homeexit.openCloses', 'homeexit.leaveOpen', 'turnOff']);
  await press(part('question'), 'homeexit.leaveOpen');
  assert.ok(calls.some(([action, fields]) => action === 'homeexit.answer' && fields.open === true));
  await press(part('question'), 'turnOff');
  assert.ok(calls.some(([action]) => action === 'homeexit.stop'));

  // After a restart it waits for the answer, and not for the network.
  answers['homeexit.saved'] = {devices: ['Phone'], forwarded: false, autostart: true, host: null, meeting: {on: true, own: 'meet.example.org'}, asks: true};
  home = {running: false, waiting: true};
  panel.open = false;
  await panel.fire('toggle');
  panel.open = true;
  await panel.fire('toggle');
  assert.deepEqual([part('question').words(), part('now').textContent], [['homeexit.openWaits', 'homeexit.openAnyway', 'homeexit.leaveClosed'], '']);

  // A home that has gone this way before keeps it without a new check.
  home = {running: false, waiting: false};
  page.render();
  assert.deepEqual([box.hidden, part('form').hidden, part('host-box').hidden], [false, false, true]);
  assert.equal(part('known').textContent, 'homeexit.devices:{"names":"Phone"}');
  key.value = '';
  await part('form').fire('submit');
  assert.deepEqual(calls.at(-1)[1].meeting, true);
  assert.deepEqual([calls.at(-1)[1].address, calls.at(-1)[1].token], ['meet.example.org', '']);
  assert.deepEqual(failed, []);

  // A port after all: the codes for the meeting point do not open it, and nobody says that they stay good.
  answers['homeexit.check'] = {state: 'ready', why: null, ipv6: false, port: 8443, computer: '192.168.7.5', address: '9.9.9.7'};
  await part('check').fire('click');
  assert.deepEqual([box.hidden, part('known').textContent], [true, 'Phone: help.outdated']);

  // The router has promised a port and has no public address. The way without one is offered although the check says "ready" again.
  answers['homeexit.preview'] = {confirm: 'two', router: ['443/tcp'], computer: ['50000/tcp'], devices: ['Phone'], meeting: null, open: false};
  await part('form').fire('submit');
  answers['homeexit.start'] = Object.assign(new Error(), {code: 'carrier_nat'});
  await part('start').fire('click');
  assert.deepEqual([failed, box.hidden], [['carrier_nat'], false]);
  assert.ok(part('verdict').words().includes('homeexit.s.no') && part('verdict').words().includes('homeexit.why.behind'));
  answers['homeexit.start'] = Object.assign(new Error(), {code: 'port_map_failed'});
  await part('check').fire('click');
  assert.equal(box.hidden, true);
  await part('form').fire('submit');
  await part('start').fire('click');
  assert.deepEqual([box.hidden, part('verdict').words().includes('homeexit.s.by_hand')], [false, true]);
})().catch(error => { console.error(error); process.exit(1); });
""")


class Family(Case):
    def test_a_code_through_a_meeting_point_can_be_handed_over(self):
        plan = server.create_plan('203.0.113.1', cover='cover.example', users=['g1'])
        node = meeting.node(meeting.Point(), plan, 'g1')
        text = family_links.encode(node)
        self.assertEqual(family_links.decode(text).key, links.parse_link(text).key)
        self.assertEqual(family_links.decode(text).options['realm-opts'], node.options['realm-opts'])
        shown = family_links.delivery(node)
        self.assertEqual((shown['server'], shown['link']), ('realm.hy2.io', text))
        for change in (dict(stun=(LOCAL + ':3478', 'stun.example.org:3478')), dict(url='https://nas:8443')):
            with self.subTest(change):
                self.fails('local_server', family_links.encode, meeting.node(meeting.Point(**change), plan, 'g1'))


if __name__ == '__main__':
    unittest.main()
