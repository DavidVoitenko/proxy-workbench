"""Sharing the internet with a guest, the router port and the Snowflake bridge. Loopback only.

`Live` runs the pinned core on both sides of the connection when
PROXY_WORKBENCH_TEST_CORE_DATA names a data folder that contains it.
"""
import asyncio
from contextlib import suppress
import ctypes
from datetime import datetime
import errno
import http.server
import ipaddress
import json
import os
from pathlib import Path
import socket
import ssl
import stat
import struct
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.unblock.sharing import friend
from proxy_workbench.unblock.nodes import links
from proxy_workbench.unblock.servers import portmap, server
from proxy_workbench.unblock.ways import stun, volunteer
from proxy_workbench.unblock.sharing.friend import Limits, Settings
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.servers.portmap import Mapping, Opened, PortMap


LOCAL = '127.0.0.1'
PUBLIC = '198.51.100.7' if ipaddress.ip_address('198.51.100.7').is_global else '9.9.9.7'
CORE = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')


def until(check, seconds=60.0):     # Only a failure takes long. A busy machine is not one.
    deadline = time.monotonic() + seconds
    while not (value := check()):
        if time.monotonic() >= deadline:
            raise AssertionError('condition was not reached')
        time.sleep(.01)
    return value


class Case(unittest.TestCase):
    def folder(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        return Path(holder.name).resolve()

    def patch(self, target, name, value):
        change = patch.object(target, name, value)
        change.start()
        self.addCleanup(change.stop)

    def fails(self, code, call, *args, **kwargs):
        with self.assertRaises(UnblockError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception


class Router:
    """One UDP port with PCP and NAT-PMP. `packets` keeps what it received."""

    def __init__(self, mode='pcp', address=PUBLIC, shift=0, refuse=0, lose=0):
        self.mode, self.address, self.shift, self.refuse, self.lose = mode, address, shift, refuse, lose
        self.packets, self.rules = [], {}
        self.sock = socket.socket(type=socket.SOCK_DGRAM)
        self.sock.bind((LOCAL, 0))
        self.port = self.sock.getsockname()[1]
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def close(self):
        with socket.socket(type=socket.SOCK_DGRAM) as sock:
            sock.sendto(b'', (LOCAL, self.port))
        self.thread.join(5)
        self.sock.close()

    def run(self):
        while data := self.sock.recvfrom(2000):
            packet, peer = data
            if not packet:
                return
            self.packets.append(packet)
            if self.mode == 'silent' or len(self.packets) <= self.lose:
                continue
            for answer in self.pcp(packet) if packet[0] == 2 else [self.pmp(packet)]:
                self.sock.sendto(answer, peer)

    def pcp(self, data):
        if self.mode == 'pmp':              # RFC 6886 section 3.5.
            return [struct.pack('!BBHI', 0, 0, 1, 7)]
        lifetime, = struct.unpack_from('!I', data, 4)
        nonce, protocol = data[24:36], data[36]
        internal, wanted = struct.unpack_from('!HH', data, 40)
        head = struct.pack('!BBBBII', 2, 0x81, 0, self.refuse, lifetime, 7) + bytes(12)
        port = wanted + self.shift if lifetime else 0
        if not self.refuse:
            self.rules.pop((protocol, internal), None)
            if lifetime:
                self.rules[protocol, internal] = port, nonce
        def answer(nonce, port):
            return (head + nonce + struct.pack('!B3xHH', protocol, internal, port)
                    + portmap._packed(self.address))
        # A late answer to somebody else's request comes first.
        return [answer(bytes(12), 7), answer(nonce, port)]

    def pmp(self, data):
        if data[1] == 0:
            return struct.pack('!BBHI', 0, 128, self.refuse, 7) + socket.inet_aton(self.address)
        _, operation, _, internal, wanted, lifetime = struct.unpack('!BBHHHI', data)
        if lifetime:
            self.rules[operation, internal] = wanted + self.shift
        else:
            self.rules.pop((operation, internal), None)
        return struct.pack('!BBHIHHI', 0, 128 + operation, self.refuse, 7, internal,
                           wanted + self.shift if lifetime else 0, lifetime)


DEVICE = '''<?xml version="1.0"?>
<root xmlns="urn:schemas-upnp-org:device-1-0"><device><deviceList><device><serviceList><service>
<serviceType>urn:schemas-upnp-org:service:WANIPConnection:1</serviceType><controlURL>{ctl}</controlURL></service>
{extra}</serviceList></device></deviceList></device></root>'''
PINHOLE = ('<service><serviceType>urn:schemas-upnp-org:service:WANIPv6FirewallControl:1</serviceType>'
           '<controlURL>/six</controlURL></service>')


class Igd:
    """An SSDP responder and the HTTP side of an Internet Gateway Device."""

    def __init__(self, address=PUBLIC, permanent=False, control='/ctl', extra='', body=None, location=None,
                 six=False, lost=0):
        self.address, self.permanent, self.rules, self.actions = address, permanent, {}, []
        self.holes, self.lost = {}, lost
        igd = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                igd.actions.append('GET ' + self.path)
                self.reply(200, body or DEVICE.format(ctl=control, extra=extra))

            def do_POST(self):
                text = self.rfile.read(int(self.headers['Content-Length'])).decode()
                service, _, action = self.headers['SOAPAction'].strip('"').rpartition('#')
                root = portmap._xml(text.encode())
                call = root[0][0]
                assert call.tag == '{%s}%s' % (service, action)
                igd.actions.append(action)
                igd.peer, igd.host = self.client_address[0], self.headers['Host']
                values = igd.act(action, {item.tag: item.text or '' for item in call})
                if type(values) is int:
                    return self.reply(500, f'<e><UPnPError><errorCode>{values}</errorCode></UPnPError></e>')
                self.reply(200, '<e>' + ''.join(f'<{k}>{v}</{k}>' for k, v in values.items()) + '</e>')

            def reply(self, status, text):
                self.send_response(status)
                self.send_header('Content-Length', str(len(text)))
                self.end_headers()
                self.wfile.write(text.encode())

            def log_message(self, *args):
                pass

        self.http = http.server.ThreadingHTTPServer((LOCAL, 0), Handler)
        control = control.replace('PORT', str(self.http.server_port))
        self.servers = [self.http]
        if six:                             # The same port over IPv6, as on a real router.
            kind = type('Six', (http.server.ThreadingHTTPServer,), dict(address_family=socket.AF_INET6))
            self.servers.append(kind(('::1', self.http.server_port), Handler))
        self.udp = socket.socket(type=socket.SOCK_DGRAM)
        self.udp.bind((LOCAL, 0))
        self.ssdp = self.udp.getsockname()
        self.location = location or f'http://{LOCAL}:{self.http.server_port}/desc.xml'
        self.threads = [threading.Thread(target=self.search, daemon=True), *(
            threading.Thread(target=server.serve_forever, args=(.02,), daemon=True) for server in self.servers)]
        for thread in self.threads:
            thread.start()

    def close(self):
        for server in self.servers:
            server.shutdown()
        with socket.socket(type=socket.SOCK_DGRAM) as sock:
            sock.sendto(b'', self.ssdp)
        for thread in self.threads:
            thread.join(5)
        for server in self.servers:
            server.server_close()
        self.udp.close()

    def search(self):
        while True:
            data, peer = self.udp.recvfrom(2000)
            if not data:
                return
            self.lost -= 1
            if self.lost >= 0:
                continue
            if data.startswith(b'M-SEARCH * HTTP/1.1\r\n') and b'MAN: "ssdp:discover"\r\n' in data:
                self.udp.sendto(f'HTTP/1.1 200 OK\r\nLocation: {self.location}\r\n\r\n'.encode(), peer)

    def act(self, action, values):
        key = values.get('NewProtocol'), values.get('NewExternalPort')
        if action == 'GetExternalIPAddress':
            return dict(NewExternalIPAddress=self.address)
        if action == 'GetSpecificPortMappingEntry':
            return self.rules.get(key, 714)
        if action == 'AddPortMapping':
            if self.permanent and values['NewLeaseDuration'] != '0':
                return 725
            self.rules[key] = {name: values[name] for name in (
                'NewInternalClient', 'NewInternalPort', 'NewPortMappingDescription', 'NewLeaseDuration')}
            return {}
        if action == 'DeletePortMapping':
            return {} if self.rules.pop(key, None) else 714
        if action == 'AddPinhole':
            self.holes['7'] = values
            return dict(UniqueID='7')
        if action == 'UpdatePinhole':
            return {} if values['UniqueID'] in self.holes else 704
        if action == 'DeletePinhole':
            return {} if self.holes.pop(values['UniqueID'], None) else 704
        return 401


class Ports(Case):
    def setUp(self):
        self.patch(portmap, 'ipv6_address', lambda: None)

    def start(self, thing):
        self.addCleanup(thing.close)
        return thing

    def ports(self, router=None, igd=None, **options):
        options = dict(dict(gateways={4: LOCAL}, timeout=.4), **options)
        return PortMap(pmp_port=router.port if router else self.closed(), ssdp=igd.ssdp if igd else (LOCAL, 9),
                       **options)

    def closed(self):
        with socket.socket(type=socket.SOCK_DGRAM) as sock:
            sock.bind((LOCAL, 0))
            return sock.getsockname()[1]

    def test_pcp_uses_the_assigned_port_ignores_strays_and_deletes_with_the_same_nonce(self):
        router = self.start(Router(shift=1000, lose=1))
        ports = self.ports(router, timeout=2)
        opened = ports.open([('tcp', 8443, 443), ('udp', 8443, 443)])
        self.assertEqual(opened.address, PUBLIC)
        self.assertEqual([(m.protocol, m.external_port, m.method) for m in opened.mappings],
                         [('tcp', 1443, 'pcp'), ('udp', 1443, 'pcp')])
        # The first datagram was lost, so the same request went out again.
        first = router.packets[0]
        self.assertEqual(router.packets[1], first)
        self.assertEqual(first[:24], b'\2\1\0\0' + (3600).to_bytes(4, 'big') + bytes(10) + b'\xff\xff\x7f\0\0\1')
        self.assertEqual((first[36], first[37:40], first[40:44]), (6, bytes(3), struct.pack('!HH', 8443, 443)))
        self.assertEqual((len(first), len(router.rules)), (60, 2))
        self.assertEqual(ports.close(), ())
        self.assertEqual(router.rules, {})
        removal = router.packets[-2]
        self.assertEqual((removal[4:8], removal[24:36]), (bytes(4), first[24:36]))

    def test_old_router_answers_nat_pmp_and_the_rule_is_renewed_and_removed(self):
        router = self.start(Router('pmp'))
        now = [0.0]
        ports = self.ports(router, clock=lambda: now[0])
        opened = ports.open([('tcp', 8443, 443)])
        self.assertEqual((opened.mappings[0].method, opened.mappings[0].external_port), ('nat-pmp', 443))
        self.assertEqual(router.packets[1:], [b'\0\0', b'\0\2\0\0' + struct.pack('!HHI', 8443, 443, 3600)])
        self.assertFalse(ports.renewal_due)
        now[0] = 1801
        self.assertTrue(ports.renewal_due)
        router.address = '9.9.9.8'
        (old, new), = ports.renew()
        self.assertEqual((old.address, new.address, new.external_port), (PUBLIC, '9.9.9.8', 443))
        self.assertFalse(ports.renewal_due)
        now[0] = 5                                      # The clock was set back.
        self.assertTrue(ports.renewal_due)
        self.assertEqual(ports.close(), ())
        self.assertEqual(router.packets[-1], b'\0\2\0\0' + struct.pack('!HHI', 8443, 0, 0))
        self.assertEqual(router.rules, {})

    def test_an_address_behind_the_provider_is_reported_and_leaves_no_rule(self):
        for address, kind in (('100.72.1.2', 'shared'), ('192.168.7.2', 'private')):
            with self.subTest(address):
                router = self.start(Router(address=address))
                error = self.fails('carrier_nat', self.ports(router).open, [('tcp', 8443, 443)])
                self.assertEqual((error.detail, router.rules), (kind, {}))
                igd = self.start(Igd(address=address))              # miniupnpd refuses any rule then.
                error = self.fails('carrier_nat', self.ports(igd=igd).open, [('tcp', 8443, 443)])
                self.assertEqual((error.detail, 'AddPortMapping' in igd.actions), (kind, False))
        router = self.start(Router('pmp', refuse=3))                # RFC 6886: no address from the provider.
        self.assertEqual(self.fails('carrier_nat', self.ports(router).open, [('tcp', 8443, 443)]).detail, 'none')
        igd = self.start(Igd(address='0.0.0.0'))        # DS-Lite: the router itself has no IPv4 address.
        self.assertEqual(self.fails('carrier_nat', self.ports(igd=igd).open, [('tcp', 8443, 443)]).detail, 'none')

    def test_a_second_translation_is_found_with_an_outside_look(self):
        router = self.start(Router())
        with patch.object(portmap, 'stun_address', lambda server: '9.9.9.10'):
            error = self.fails('carrier_nat', self.ports(router, stun=('x', 1)).open, [('tcp', 8443, 443)])
        self.assertEqual((error.detail, router.rules), ('translated', {}))

    def test_upnp_never_replaces_a_foreign_rule_and_accepts_permanent_only(self):
        igd = self.start(Igd(permanent=True))
        foreign = dict(NewInternalClient=LOCAL, NewInternalPort='8443', NewPortMappingDescription='Game')
        igd.rules['TCP', '443'] = foreign
        ports = self.ports(igd=igd)
        rule = ports.open([('tcp', 8443, 443)]).mappings[0]
        self.assertEqual((rule.method, rule.lifetime, rule.address), ('upnp', 0, PUBLIC))
        self.assertIn(rule.external_port, portmap._ORDINARY)        # Another port where HTTPS is ordinary.
        self.assertEqual(igd.rules['TCP', str(rule.external_port)], {
            'NewInternalClient': LOCAL, 'NewInternalPort': '8443', 'NewPortMappingDescription': 'Proxy Workbench',
            'NewLeaseDuration': '0'})
        self.assertEqual(ports.renew(), [])             # Our own rule keeps its port.
        self.assertEqual(ports.close(), ())
        self.assertEqual(igd.rules, {('TCP', '443'): foreign})

    def test_a_lost_question_is_repeated(self):
        igd = self.start(Igd(lost=len(portmap._SEARCH)))
        self.assertTrue(self.ports(igd=igd).open([('tcp', 8443, 443)]).mappings)

    def test_a_router_may_rewrite_the_description(self):
        igd = self.start(Igd())
        ports = self.ports(igd=igd)
        ports.open([('tcp', 8443, 443)])
        igd.rules['TCP', '443']['NewPortMappingDescription'] = 'upnp'
        self.assertEqual((ports.renew(), list(igd.rules)), ([], [('TCP', '443')]))
        igd.rules['TCP', '443']['NewPortMappingDescription'] = 'upnp'
        self.assertEqual((ports.close(), igd.rules), ((), {}))

    def test_a_port_that_the_router_does_not_allow_is_replaced_by_another(self):
        for code in (606, 501, 718):                    # miniupnpd answers 606 for a port below 1024.
            with self.subTest(code):
                igd = self.start(Igd())
                real = igd.act
                igd.act = lambda action, values: code if (
                    action == 'AddPortMapping' and int(values['NewExternalPort']) < 1024) else real(action, values)
                rule = self.ports(igd=igd).open([('tcp', 8443, 443)]).mappings[0]
                self.assertGreaterEqual(rule.external_port, 1024)
                self.assertEqual(list(igd.rules), [('TCP', str(rule.external_port))])
        igd.act = lambda action, values: 606 if action == 'AddPortMapping' else real(action, values)
        self.fails('router_refused', self.ports(igd=igd).open, [('tcp', 8443, 443)])

    def test_a_restarted_router_gets_the_same_rule_at_its_new_control_address(self):
        now = [0.0]
        first = self.start(Igd())
        ports = self.ports(igd=first, clock=lambda: now[0])
        ports.open([('tcp', 8443, 443), ('udp', 8443, 443)])
        second = self.start(Igd())                      # The same router after a restart: no rules, another URL.
        first.http.shutdown()
        first.http.server_close()
        ports.ssdp = second.ssdp
        now[0] = 301
        self.assertTrue(ports.renewal_due)              # Not only after half of the lease.
        self.assertEqual(ports.renew(), [])
        self.assertEqual(sorted(second.rules), [('TCP', '443'), ('UDP', '443')])
        self.assertFalse(ports.renewal_due)
        self.assertEqual((ports.close(), second.rules), ((), {}))

    def test_a_rule_that_cannot_be_written_again_keeps_its_port(self):
        igd = self.start(Igd())
        ports = self.ports(igd=igd)
        ports.open([('tcp', 8443, 443)])
        real = igd.act
        igd.act = lambda action, values: 718 if action == 'AddPortMapping' and (
            values['NewProtocol'], values['NewExternalPort']) in igd.rules else real(action, values)
        self.assertEqual((ports.renew(), list(igd.rules)), ([], [('TCP', '443')]))
        igd.address = '100.72.1.2'                      # The provider moved the home behind its own address.
        (_, new), = ports.renew()
        self.assertEqual((new.address, new.external_port), ('100.72.1.2', 443))
        permanent = self.start(Igd(permanent=True))
        ports = self.ports(igd=permanent)
        ports.open([('tcp', 8443, 443)])
        permanent.actions.clear()
        self.assertEqual(ports.renew(), [])
        self.assertNotIn('AddPortMapping', permanent.actions)       # Routers write a permanent rule to flash.

    def test_a_rule_that_ran_out_asks_for_a_new_start(self):
        now, router = [0.0], self.start(Router())
        ports = self.ports(router, clock=lambda: now[0])
        ports.open([('tcp', 8443, 443)])
        router.mode, now[0] = 'silent', 1900.0
        self.assertEqual((ports.renew(), ports.moved(), ports.renewal_due), ([], False, False))
        now[0] = 1961
        self.assertTrue(ports.renewal_due)              # A failed attempt is repeated sooner.
        now[0] = 3601
        self.assertEqual((ports.renew(), ports.moved()), ([], True))
        router.mode = 'pcp'
        self.assertEqual((ports.renew(), ports.moved()), ([], False))

    @unittest.skipUnless(socket.has_ipv6 and portmap.local_address('::1'), 'no IPv6 loopback')
    def test_a_pinhole_is_asked_for_from_its_own_ipv6_address(self):
        igd = self.start(Igd(address='100.72.1.2', extra=PINHOLE, six=True))
        real = igd.act
        # miniupnpd 2.3.9 compares the address that asks with the one in the request.
        igd.act = lambda action, values: 606 if action == 'AddPinhole' and igd.peer != values[
            'InternalClient'] else real(action, values)
        sources, real_connection = [], portmap.http.client.HTTPConnection

        def connection(host, *args, **options):
            if host == '::1':
                sources.append(options['source_address'])
            return real_connection(host, *args, **options)
        with patch.object(portmap, 'ipv6_address', lambda: '::1'), \
                patch.object(portmap.http.client, 'HTTPConnection', connection):
            ports = self.ports(igd=igd, gateways={4: LOCAL, 6: '::1'})
            rule = ports.open([('tcp', 8443, 443)]).mappings[0]
            self.assertEqual((rule.method, rule.confirmed), ('pinhole', True))
            self.assertEqual(igd.host, f'[::1]:{igd.http.server_port}')
            igd.peer = None
            self.assertEqual((ports.renew(), igd.peer), ([], '::1'))
            self.assertEqual((ports.close(), igd.holes, igd.peer), ((), {}, '::1'))
        # Not left to the system: towards a link-local router it would take another address.
        self.assertEqual(sources, [('::1', 0)] * 3)

    def test_a_pinhole_that_the_router_forgot_is_made_again(self):
        igd = self.start(Igd(address='0.0.0.0', extra=PINHOLE))
        with patch.object(portmap, 'ipv6_address', lambda: '2606:4700::7'):
            ports = self.ports(igd=igd)
            ports.open([('tcp', 8443, 443)])
            igd.holes.clear()
            self.assertEqual((ports.renew(), list(igd.holes)), ([], ['7']))

    def test_a_rule_taken_over_by_another_device_is_not_deleted(self):
        igd = self.start(Igd())
        ports = self.ports(igd=igd)
        ports.open([('tcp', 8443, 443)])
        igd.rules['TCP', '443']['NewInternalClient'] = '192.168.0.9'
        ports.close()
        self.assertIn(('TCP', '443'), igd.rules)

    def test_hostile_device_descriptions_are_not_followed(self):
        good = DEVICE.format(ctl='/ctl', extra='')
        evil = good.replace('<root', '<!DOCTYPE root [<!ENTITY b "c">]><root')
        # 'localhost' leads to the same server, but it is not the address that answered.
        for options in (dict(control='http://localhost:PORT/ctl'), dict(body=evil), dict(body=good + ' ' * 300_000),
                        dict(location='http://192.0.2.1/desc.xml'), dict(location='file:///etc/passwd')):
            with self.subTest(str(options)[:50]):
                igd = self.start(Igd(**options))
                self.fails('no_port_control', self.ports(igd=igd).open, [('tcp', 8443, 443)])
                self.assertLessEqual(set(igd.actions), {'GET /desc.xml'})

    def test_only_the_router_itself_is_believed(self):
        igd = self.start(Igd())
        self.assertEqual(self.ports(igd=igd)._discover('192.168.0.1', LOCAL), {})
        self.assertEqual(igd.actions, [])
        self.assertTrue(self.ports(igd=igd)._discover(LOCAL, LOCAL))

    def test_a_refusal_and_a_silent_network_have_different_codes(self):
        router = self.start(Router(refuse=2))
        self.fails('router_refused', self.ports(router).open, [('tcp', 8443, 443)])
        self.fails('no_port_control', self.ports().open, [('tcp', 8443, 443)])
        self.fails('no_router', self.ports(gateways={}).open, [('tcp', 8443, 443)])
        self.fails('invalid_port', self.ports().open, [('tcp', 0, 443)])

    def test_the_second_port_is_optional(self):
        igd = self.start(Igd())
        real = igd.act
        igd.act = lambda action, values: 606 if values.get('NewProtocol') == 'UDP' else real(action, values)
        opened = self.ports(igd=igd).open([('tcp', 8443, 443), ('udp', 8443, 443)])
        self.assertEqual(([m.protocol for m in opened.mappings], opened.notes), (['tcp'], ('udp_not_opened',)))

    def test_cancel_ends_the_wait(self):
        router = self.start(Router('silent'))
        ports = self.ports(router, timeout=30)
        codes = []

        def work():
            with suppress(UnblockError):
                try:
                    ports.open([('tcp', 8443, 443)])
                except UnblockError as exc:
                    codes.append(exc.code)
                    raise
        thread = threading.Thread(target=work)
        thread.start()
        until(lambda: router.packets)
        started = time.monotonic()
        ports.cancel()
        thread.join(5)
        self.assertEqual(codes, ['cancelled'])
        self.assertLess(time.monotonic() - started, 2)

    def test_a_late_cancel_interrupts_neither_the_removal_nor_the_renewal(self):
        router = self.start(Router())
        ports = self.ports(router)
        ports.open([('tcp', 8443, 443)])
        ports.cancel()
        asked = len(router.packets)
        self.assertEqual(ports.renew(), [])
        self.assertEqual(len(router.packets), asked + 1)
        self.assertFalse(ports.renewal_due)
        ports.cancel()
        self.assertEqual((ports.close(), router.rules), ((), {}))
        ports.open([('tcp', 8443, 443)])                # And it is usable again.
        self.assertEqual(len(router.rules), 1)
        router.refuse = 8                               # miniupnpd: the rule to remove is not there any more.
        self.assertEqual(ports.close(), ())

    def test_the_journal_removes_a_rule_after_a_crash(self):
        journal = self.folder() / 'unblock' / 'ports.json'
        igd = self.start(Igd())
        ports = self.ports(igd=igd, journal=journal)
        ports.open([('tcp', 8443, 443)])
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(journal.stat().st_mode), 0o600)
        del ports                                       # No close: the application was killed.
        self.assertEqual(self.ports(igd=igd, journal=journal).recover(), 1)
        self.assertEqual((igd.rules, json.loads(journal.read_text())), ({}, []))
        journal.write_text('{"broken"')
        self.fails('storage_failed', self.ports(igd=igd, journal=journal).recover)

    def test_a_permanent_rule_stays_in_the_journal_until_the_router_confirms(self):
        journal = self.folder() / 'ports.json'
        igd = self.start(Igd(permanent=True))
        ports = self.ports(igd=igd, journal=journal)
        ports.open([('tcp', 8443, 443)])
        real, igd.act = igd.act, lambda *args: 501
        self.assertEqual(len(ports.close()), 1)
        self.assertEqual(self.ports(igd=igd, journal=journal).recover(), 0)
        # Another session with other rules must not forget it.
        ports = self.ports(self.start(Router()), journal=journal)
        ports.recover()
        ports.open([('tcp', 9443, 443)])
        self.assertEqual([row['method'] for row in json.loads(journal.read_text())], ['upnp', 'pcp'])
        ports.close()
        igd.act = real
        self.assertEqual(self.ports(igd=igd, journal=journal).recover(), 1)
        self.assertEqual((igd.rules, json.loads(journal.read_text())), ({}, []))

    def test_every_storage_failure_is_the_closed_code(self):
        folder = self.folder()
        (folder / 'file').write_text('')
        error = self.fails('storage_failed', portmap.save_private, folder / 'file' / 'x' / 'ports.json', [])
        self.assertNotIn(str(folder), str(error))
        with patch.object(portmap.os, 'replace', side_effect=OSError):
            self.fails('storage_failed', portmap.save_private, folder / 'ports.json', [])
        self.assertEqual([item.name for item in folder.iterdir()], ['file'])

    def test_ipv6_is_the_way_out_of_carrier_nat(self):
        address = '2606:4700::7'
        igd = self.start(Igd(address='100.72.1.2', extra=PINHOLE))
        with patch.object(portmap, 'ipv6_address', lambda: address):
            ports = self.ports(igd=igd)
            opened = ports.open([('tcp', 8443, 443)])
            rule = opened.mappings[0]
            self.assertEqual((opened.address, rule.method, rule.external_port, opened.notes),
                             (address, 'pinhole', 8443, ('carrier_nat',)))
            self.assertEqual({key: igd.holes['7'][key] for key in ('InternalClient', 'InternalPort', 'Protocol')},
                             dict(InternalClient=address, InternalPort='8443', Protocol='6'))
            self.assertEqual(igd.rules, {})
            self.assertFalse(ports.moved())
            self.assertEqual((ports.renew(), ports.close(), igd.holes), ([], (), {}))
            # Without firewall control the port is honest about being unconfirmed.
            plain = self.ports(self.start(Router(address='100.72.1.2'))).open([('tcp', 8443, 443)])
            self.assertEqual((plain.mappings[0].method, plain.mappings[0].confirmed), ('direct', False))
        self.assertTrue(ports.moved())

    def test_stun_answer(self):
        sock = socket.socket(type=socket.SOCK_DGRAM)
        self.addCleanup(sock.close)
        sock.bind((LOCAL, 0))

        def answer():
            data, peer = sock.recvfrom(1500)
            value = stun.encode_address('9.9.9.1', 7, data[8:20])
            for transaction in (bytes(12), data[8:20]):     # The first one answers another request.
                host = value if transaction != bytes(12) else stun.encode_address('9.9.9.2', 7, transaction)
                sock.sendto(stun.encode(stun.BINDING, stun.SUCCESS, [(stun.ATTR_MAPPED_ADDRESS, host)],
                                        transaction=transaction), peer)
        threading.Thread(target=answer, daemon=True).start()
        self.assertEqual(portmap.stun_address(sock.getsockname()), '9.9.9.1')

    def test_linux_routing_table(self):
        root = self.folder()
        order = (lambda text: ''.join(reversed([text[i:i + 2] for i in range(0, 8, 2)]))) \
            if sys.byteorder == 'little' else str
        (root / 'route').write_text(
            'Iface Destination Gateway Flags RefCnt Use Metric Mask MTU Window IRTT\n'
            f'wlan0 00000000 {order("C0A80202")} 0003 0 0 600 00000000 0 0 0\n'
            f'eth0 00000000 {order("C0A80101")} 0003 0 0 100 00000000 0 0 0\n'
            f'eth0 {order("C0A80100")} 00000000 0001 0 0 100 {order("FFFFFF00")} 0 0 0\n')
        zero = '0' * 32
        (root / 'ipv6_route').write_text(
            f'{zero} 00 {zero} 00 fe80{"0" * 27}1 00000064 00000001 00000000 00000003 eth0\n'
            f'{zero} 00 {zero} 00 {zero} ffffffff 00000001 00000000 00200200 lo\n')
        self.assertEqual(portmap._linux_gateways(root), {4: '192.168.1.1', 6: 'fe80::1%eth0'})
        (root / 'ipv6_route').write_text(
            f'{zero} 00 {zero} 00 26064700{"0" * 23}1 00000064 00000001 00000000 00000003 eth0\n')
        # Only a link-local address may have a zone: getaddrinfo on Linux refuses any other one.
        self.assertEqual(portmap._linux_gateways(root)[6], '2606:4700::1')

    def test_windows_addresses_that_change_every_day_are_left_out(self):
        def row(address, suffix, state):
            # MIB_UNICASTIPADDRESS_ROW of netioapi.h, 80 bytes.
            return (struct.pack('<HHI', 23, 0, 0) + ipaddress.ip_address(address).packed + bytes(8)
                    + struct.pack('<QIIIIIBBxxIIQ', 6 << 48, 9, 4, suffix, 600, 600, 64, 0, state, 0, 0))
        rows = [row('2606:4700::1', 4, 4), row('2606:4700::2', 5, 4), row('2606:4700::3', 3, 3), row('fe80::1', 4, 4)]
        self.assertEqual({len(item) for item in rows}, {80})
        table = struct.pack('<II', len(rows), 0) + b''.join(rows)
        self.assertEqual(portmap._windows_ipv6(table), ['2606:4700::1', 'fe80::1'])


class FreePorts(unittest.TestCase):
    def test_a_listener_for_ipv6_takes_the_port_too(self):
        """The core has one socket for both. Windows let us have the same port for IPv4, and sharing never started there."""
        for protocol, kind in (('tcp', socket.SOCK_STREAM), ('udp', socket.SOCK_DGRAM)):
            for family, address in ((socket.AF_INET, LOCAL), (socket.AF_INET6, '::1')):
                with self.subTest(protocol, address=address), socket.socket(family, kind) as listener:
                    try:
                        listener.bind((address, 0))
                    except OSError:
                        self.skipTest('no IPv6 here')
                    if protocol == 'tcp':
                        listener.listen()
                    number = listener.getsockname()[1]
                    self.assertFalse(portmap.is_free(protocol, number))
                    listener.close()
                    self.assertTrue(portmap.is_free(protocol, number))


    def test_windows_names_the_process_that_has_a_port(self):
        def table(buf, size, order, family, kind, reserved):
            row, rows = ((portmap._UDP4, ((443, 7), (5353, 8))) if family == 2 else (portmap._UDP6, ((443, 9), (443, 7))))
            data = struct.pack('<I', len(rows)) + b''.join(row.pack(port.to_bytes(2, 'big'), pid) for port, pid in rows)
            self.assertEqual((order, kind, reserved, row.size), (0, 1, 0, 12 if family == 2 else 28))
            ctypes.memmove(buf, data, len(data))
            size._obj.value = len(data)
            return 0
        self.assertEqual([portmap.udp_holders(number, table) for number in (443, 5353, 80)], [{7, 9}, {8}, set()])
        if sys.platform == 'win32':
            with socket.socket(type=socket.SOCK_DGRAM) as listener:
                listener.bind((LOCAL, 0))
                self.assertEqual(portmap.udp_holders(listener.getsockname()[1]), {os.getpid()})

    def test_sharing_on_windows_asks_whose_port_it_is(self):
        sharing = SimpleNamespace(plan=SimpleNamespace(hysteria_port=443), internal=dict(tcp=0, udp=50443), _core=SimpleNamespace(pid=7), meets=False)
        with socket.create_server((LOCAL, 0)) as listener, patch.object(friend, 'sys', SimpleNamespace(platform='win32')):
            sharing.internal['tcp'] = listener.getsockname()[1]
            for holders, found in (({7}, True), ({8}, False), (set(), False)):
                with patch.object(portmap, 'udp_holders', return_value=holders):
                    self.assertIs(friend.Sharing._listening(sharing), found)
            with patch.object(portmap, 'udp_holders', side_effect=friend.VpnError('not_owned')), \
                    patch.object(portmap, 'is_free', return_value=False):
                self.assertTrue(friend.Sharing._listening(sharing))


class Policy(Case):
    def test_home_and_special_addresses_are_closed(self):
        own = (ipaddress.ip_network('9.9.9.7/32'), ipaddress.ip_network('2a02:a317:1200::/56'))
        closed = ('127.0.0.1', '10.0.0.1', '172.16.0.1', '192.168.0.1', '169.254.169.254', '100.64.0.1', '0.0.0.0',
                  '224.0.0.1', '255.255.255.255', '9.9.9.7', '::1', '::', 'fe80::1', 'fd00::1', 'fec0::1', 'ff02::1',
                  '::ffff:8.8.8.8', '::ffff:192.168.0.1', '64:ff9b::c0a8:1', '2002:c0a8:1::1',
                  '64:ff9b::909:907', '2a02:a317:1200:7::5', '64:ff9b:1::c0a8:1', '168.63.129.16')
        for address in closed:
            with self.subTest(address):
                self.assertFalse(friend.allowed(address, own))
        for address in ('8.8.8.8', '9.9.9.8', '2606:4700::1', '64:ff9b::808:808', '2a02:a317:1300::1'):
            with self.subTest(address):
                self.assertTrue(friend.allowed(address, own))

    def test_the_router_and_the_ipv6_prefix_count_as_home(self):
        self.patch(portmap, 'local_address', lambda target: None if ':' in target else '192.168.0.5')
        self.patch(portmap, 'ipv6_address', lambda: '2a02:a317:1200:34::5')
        found = {str(network) for network in portmap.own_networks('9.9.9.7')}
        self.assertEqual(found, {'9.9.9.7/32', '192.168.0.0/24', '2a02:a317:1200::/56'})

    def test_this_computer_is_read_without_errors(self):
        # Only reads. On each system this runs the real calls of that system.
        for family, address in portmap.default_gateways().items():
            self.assertEqual(ipaddress.ip_address(address.partition('%')[0]).version, family)
        for value in portmap._stable_ipv6():
            self.assertEqual(ipaddress.ip_address(value).version, 6)
        self.assertIn(volunteer.metered(), (True, False, None))
        self.assertIn(volunteer.on_battery(), (True, False, None))

    def test_limits_and_settings_reject_wrong_values(self):
        for values in (dict(mb_per_day=0), dict(mbit=float('nan')), dict(days=1.5), dict(devices=True),
                       dict(devices='2')):
            with self.subTest(values):
                self.fails('invalid_limits', Limits, **values)
        self.fails('invalid_settings', Settings, guests=())
        self.fails('invalid_name', Settings, guests=('\n',))
        self.fails('invalid_server', Settings, public_host='a b')
        self.fails('invalid_cover', Settings, cover='192.168.0.1')
        for limit in ('mb_per_day', 'days', 'devices'):
            self.fails('invalid_limits', Limits, **{limit: 2.0})

    def test_covers_are_not_the_names_that_draw_attention(self):
        # Xray-core, infra/conf/transport_security.go: these get the address of a server blocked sooner.
        for name in friend.COVERS:
            self.assertNotRegex(name, r'apple|icloud|microsoft|\.(ru|ir|cn)$')
        self.assertIn(Settings().cover, friend.COVERS)

    def test_pace_spreads_traffic_and_drops_late_packets(self):
        now = [100.0]
        account = SimpleNamespace(limits=Limits(mbit=8))                # One megabyte per second.
        pace = friend.Pace(account, clock=lambda: now[0])
        self.assertEqual(pace.delay(250_000), 0)
        self.assertAlmostEqual(pace.delay(500_000), .5)
        self.assertIsNone(pace.delay(1000, drop=True))
        self.assertAlmostEqual(pace.delay(0), .5)                       # A dropped packet costs nothing.
        now[0] += .5
        self.assertAlmostEqual(pace.delay(1000, drop=True), .001)
        account.limits = Limits(mbit=None)                              # New limits apply at once.
        self.assertEqual(pace.delay(10**9), 0)


class Site:
    """An echo server on TCP and UDP that notes when a connection ends."""

    def __init__(self):
        self.tcp, self.udp = socket.create_server((LOCAL, 0)), socket.socket(type=socket.SOCK_DGRAM)
        self.udp.bind((LOCAL, 0))
        self.port, self.udp_port = self.tcp.getsockname()[1], self.udp.getsockname()[1]
        self.accepted = self.ended = self.bytes = 0
        for work in (self.listen, self.echo):
            threading.Thread(target=work, daemon=True).start()

    def close(self):
        self.tcp.close()
        self.udp.close()

    def listen(self):
        with suppress(OSError):
            while True:
                peer, _ = self.tcp.accept()
                self.accepted += 1
                threading.Thread(target=self.serve, args=(peer,), daemon=True).start()

    def serve(self, peer):
        with peer, suppress(OSError):
            while data := peer.recv(65536):
                self.bytes += len(data)
                peer.sendall(data)
            peer.sendall(b'bye')
        self.ended += 1

    def echo(self):
        with suppress(OSError):
            while True:
                data, peer = self.udp.recvfrom(65536)
                self.udp.sendto(data[::-1], peer)


def names(site):
    async def resolver(name, number):
        if name == 'missing.test':
            raise socket.gaierror
        return {'site.test': [LOCAL], 'home.test': ['192.168.0.1'], 'mixed.test': ['10.0.0.1', LOCAL]}[name]
    return resolver


def only_loopback(address, own):
    """The tests' internet is 127.0.0.1. Everything else follows the real rule."""
    return address == LOCAL or friend.allowed(address, own)


def login(case, relay, name, password):
    """A SOCKS5 client after its password was sent, and the answer to it."""
    sock = socket.create_connection((LOCAL, relay.port), timeout=5)
    case.addCleanup(sock.close)
    sock.sendall(b'\5\1\2')
    case.assertEqual(sock.recv(2), b'\5\2')
    sock.sendall(bytes([1, len(name)]) + name.encode() + bytes([len(password)]) + password.encode())
    return sock, sock.recv(2)


class RelayTests(Case):
    def setUp(self):
        self.site = Site()
        self.addCleanup(self.site.close)
        self.relay = friend.Relay(resolver=names(self.site), permit=only_loopback)
        self.relay.start()
        self.addCleanup(self.relay.close)
        self.account = self.add('g1', Limits(mbit=None))

    def add(self, ident, limits):
        account = self.relay.accounts[ident] = friend.Account(ident, limits)
        return account

    def login(self, name='g1', password=None):
        return login(self, self.relay, name, password or self.account.password)

    def connect(self, host='site.test', port=None, command=1):
        sock, answer = self.login()
        self.assertEqual(answer, b'\1\0')
        try:
            packed = ipaddress.ip_address(host).packed
            target = (b'\1' if len(packed) == 4 else b'\4') + packed
        except ValueError:
            target = b'\3' + bytes([len(host)]) + host.encode()
        sock.sendall(bytes([5, command, 0]) + target + (port or self.site.port).to_bytes(2, 'big'))
        reply = sock.recv(10)
        return sock, reply

    def test_a_connection_that_the_system_has_given_up_does_not_hold_the_others(self):
        async def given_up():
            reader = asyncio.StreamReader()
            reader.set_exception(TimeoutError(errno.ETIMEDOUT, 'x'))
            began = time.monotonic()
            with self.assertRaises(TimeoutError):
                await friend.Relay._pump(reader, None, None, None, [began])
            return time.monotonic() - began
        with patch.object(friend, '_IDLE', 3.0):
            self.assertLess(asyncio.run(given_up()), 2)

    def test_bytes_pass_both_ways_are_counted_and_half_close_is_kept(self):
        sock, reply = self.connect()
        self.assertEqual(reply, b'\5\0\0\1' + bytes(6))
        data = os.urandom(300_000)
        threading.Thread(target=lambda: (sock.sendall(data), sock.shutdown(socket.SHUT_WR)), daemon=True).start()
        received = b''
        while block := sock.recv(65536):
            received += block
        self.assertEqual(received, data + b'bye')
        self.assertEqual((self.account.used, self.account.total), (600_003, 600_003))
        until(lambda: not self.account.tasks)

    def test_wrong_password_unknown_guest_and_no_password_are_refused(self):
        for name, password in (('g1', 'wrong'), ('nobody', None)):
            with self.subTest(name):
                sock, answer = self.login(name, password)
                self.assertEqual((answer, sock.recv(1)), (b'\1\1', b''))
        with socket.create_connection((LOCAL, self.relay.port), timeout=5) as sock:
            sock.sendall(b'\5\1\0')
            self.assertEqual(sock.recv(2), b'')

    def test_home_mail_and_unknown_destinations_are_refused(self):
        for host, port, code in (('192.168.0.1', 80, 2), ('home.test', 80, 2), ('site.test', 25, 2),
                                 ('fd00::1', 80, 2), ('missing.test', 80, 4)):
            with self.subTest(host=host, port=port):
                sock, reply = self.connect(host, port)
                self.assertEqual(reply, bytes([5, code, 0, 1]) + bytes(6))
        self.assertEqual(self.connect('mixed.test')[1][1], 0)           # The private answer is skipped.
        self.assertEqual(self.connect(command=2)[1][1], 7)
        self.assertEqual(self.account.used, 0)

    def test_the_daily_limit_is_never_exceeded(self):
        self.account.limits = Limits(mb_per_day=1, mbit=None)
        sock, _ = self.connect()
        received, stop = 0, threading.Event()

        def send():
            with suppress(OSError):
                while not stop.is_set():
                    sock.sendall(bytes(10_000))
        threading.Thread(target=send, daemon=True).start()
        with suppress(OSError):
            while block := sock.recv(65536):
                received += len(block)
        stop.set()
        until(lambda: self.site.ended)
        self.assertLessEqual(received + self.site.bytes, 1_000_000)
        # Not much earlier either: only the block that did not fit is missing.
        self.assertGreater(self.account.total, 1_000_000 - 65536)
        self.assertLessEqual(self.account.total, 1_000_000)
        self.assertEqual(self.account.refusal, 'daily_limit')
        self.assertEqual(self.connect()[1][1], 2)

    def test_a_site_that_takes_nothing_does_not_keep_a_connection_that_was_ended(self):
        """It waited for a reader for ever, and nobody counted its descriptor any more."""
        ended, listener = [], socket.create_server((LOCAL, 0))
        self.addCleanup(listener.close)

        def flood():
            peer, _ = listener.accept()
            with peer:
                peer.settimeout(12)
                try:
                    while True:
                        peer.sendall(bytes(100_000))                    # It never reads.
                except OSError as exc:
                    ended.append(exc)
        threading.Thread(target=flood, daemon=True).start()
        sock, _ = self.connect(port=listener.getsockname()[1])
        sock.settimeout(1)
        with suppress(OSError):                                         # Until every buffer on the way is full.
            while True:
                sock.sendall(bytes(100_000))
        self.assertEqual(ended, [])
        self.relay.drop(self.account)
        until(lambda: ended)
        self.assertNotIsInstance(ended[0], TimeoutError)

    def test_drop_ends_open_connections_of_one_guest(self):
        other = self.add('g2', Limits())
        sock, _ = self.connect()
        first, self.account = self.account, other
        kept, answer = self.login('g2')
        kept.sendall(b'\5\1\0\3\x09site.test' + self.site.port.to_bytes(2, 'big'))
        kept.recv(10)
        first.closed = 'revoked'
        self.relay.drop(first)
        with suppress(ConnectionError):
            self.assertEqual(sock.recv(1), b'')
        until(lambda: self.site.ended == 1)
        kept.sendall(b'still here')
        self.assertEqual(kept.recv(20), b'still here')

    def test_a_download_longer_than_the_idle_time_goes_on(self):
        self.patch(friend, '_IDLE', 1.0)
        listener = socket.create_server((LOCAL, 0))
        self.addCleanup(listener.close)

        def drip():
            peer, _ = listener.accept()
            with peer, suppress(OSError):
                for _ in range(30):                                     # The guest sends nothing all this time.
                    peer.sendall(b'x')
                    time.sleep(.05)
                peer.recv(1)
        threading.Thread(target=drip, daemon=True).start()
        sock, _ = self.connect(port=listener.getsockname()[1])
        received = b''
        while len(received) < 30 and (block := sock.recv(100)):
            received += block
        self.assertEqual(received, b'x' * 30)
        with suppress(ConnectionError):
            self.assertEqual(sock.recv(1), b'')                         # Silence on both sides ends it.
        until(lambda: not self.account.tasks)

    def test_a_dead_address_does_not_delay_the_next_one(self):
        real, tried, opened, both = asyncio.open_connection, [], [], asyncio.Event()

        async def connect(address, number, **options):
            tried.append(address)
            if address == '2606:4700::1':
                await asyncio.sleep(30)                                 # A network whose IPv6 leads nowhere.
            if address == '9.9.9.1':
                raise OSError
            mine = await real(LOCAL, self.site.port, **options)
            opened.append(mine)
            if len(opened) == 2:
                both.set()
            await both.wait()                                           # The last two open at the same moment.
            return mine

        async def resolver(name, number):
            return ['2606:4700::1', '9.9.9.1', '9.9.9.2', '9.9.9.3']
        self.relay._resolve = resolver
        with patch.object(friend.asyncio, 'open_connection', connect):
            started = time.monotonic()
            sock, reply = self.connect()
        self.assertEqual(reply[1], 0)
        self.assertLess(time.monotonic() - started, 4)                  # The core waits five seconds.
        self.assertEqual(tried, ['2606:4700::1', '9.9.9.1', '9.9.9.2', '9.9.9.3'])
        sock.sendall(b'hello')
        self.assertEqual(sock.recv(10), b'hello')
        sock.close()
        until(lambda: self.site.accepted == self.site.ended == 2)       # Nothing is left open.

    def test_descriptors_are_counted_for_all_guests(self):
        with patch.object(friend, '_MAX_FILES', 7):
            replies = [self.connect('0.0.0.0', 1, command=3), self.connect(), self.connect()]
        self.assertEqual([reply[1] for _, reply in replies], [0, 0, 2])

    def test_a_new_day_is_not_lost_when_traffic_arrives_at_the_same_moment(self):
        def midnight():
            with self.account.lock:
                self.account.used = 0
        self.account.used = 900
        thread = threading.Thread(target=midnight)

        def clock():                                                    # Called in the middle of `take`.
            if not thread.ident:
                thread.start()
                thread.join(.1)
            return 1.0
        with patch.object(friend, 'time', SimpleNamespace(time=clock, monotonic=time.monotonic)):
            self.account.take(100)
        thread.join(5)
        self.assertEqual(self.account.used, 0)

    def test_one_guest_cannot_take_every_connection(self):
        with patch.object(friend, '_MAX_STREAMS', 2):
            held = [self.connect() for _ in range(3)]
        self.assertEqual([reply[1] for _, reply in held], [0, 0, 2])

    def test_udp_reaches_only_public_hosts_and_answers_come_from_contacts(self):
        control, reply = self.connect('0.0.0.0', 1, command=3)
        self.assertEqual(reply[:8], b'\5\0\0\1' + socket.inet_aton(LOCAL))
        relay = LOCAL, int.from_bytes(reply[8:], 'big')
        sock = socket.socket(type=socket.SOCK_DGRAM)
        self.addCleanup(sock.close)
        sock.settimeout(5)
        port = self.site.udp_port.to_bytes(2, 'big')
        sock.sendto(b'\0\0\1\3\x09site.test' + port + b'fragment', relay)
        sock.sendto(b'\0\0\0\3\x09home.test' + port + b'home', relay)
        sock.sendto(b'\0\0\0\3\x09site.test' + port + b'abc', relay)
        self.assertEqual(sock.recv(1500), b'\0\0\0\1' + socket.inet_aton(LOCAL) + port + b'cba')
        self.assertEqual(self.account.used, 6)
        with socket.socket(type=socket.SOCK_DGRAM) as stranger:         # Another local program.
            stranger.sendto(b'\0\0\0\3\x09site.test' + port + b'xyz', relay)
            sock.sendto(b'\0\0\0\1' + socket.inet_aton(LOCAL) + port + b'12', relay)
            self.assertEqual(sock.recv(1500)[-2:], b'21')
        control.close()
        until(lambda: not self.account.tasks)
        self.assertEqual(self.account.used, 10)
        session, sent = friend._Datagrams(self.relay, self.account), []
        session.core, session.peer = SimpleNamespace(sendto=lambda *args: sent.append(args)), 'core'
        session._incoming(b'hi', ('2606:4700::1', 53))
        self.assertEqual(sent, [])
        session.contacts.add('2606:4700::1')
        session._incoming(b'hi', ('2606:4700::1', 53))
        self.assertEqual(sent, [(b'\0\0\0\4' + ipaddress.ip_address('2606:4700::1').packed + b'\0\x35hi', 'core')])


class FakeCore:
    """Opens the listeners of the document it is given, as the real core does."""

    pid = os.getpid()                           # Windows names this process as the one that has the port.

    def __init__(self):
        self.documents, self.dropped, self.live, self.table, self.socks = [], [], True, [], []

    def load(self, payload):
        document = json.loads(payload)
        self.documents.append(document)
        self.end()
        for listener in document['listeners']:
            udp = listener['type'] == 'hysteria2'
            sock = socket.socket(type=socket.SOCK_DGRAM if udp else socket.SOCK_STREAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1) if not udp and os.name != 'nt' else None
            # Windows lets a second program take every address of a port that is open on one address.
            sock.bind(('0.0.0.0' if udp and os.name == 'nt' else LOCAL, listener['port']))
            if not udp:
                sock.listen()
            self.socks.append(sock)

    def end(self):
        while self.socks:
            self.socks.pop().close()

    def alive(self):
        return self.live

    def rows(self):
        return self.table

    def drop(self, ident):
        self.dropped.append(ident)
        self.table = [row for row in self.table if row['id'] != ident]

    def close(self):
        self.live = False
        self.end()


class FakePorts:
    def __init__(self, address=PUBLIC, udp=True):
        self.address, self.udp, self.log, self.mappings = address, udp, [], []
        self.renewal_due, self.change, self.away, self.error = False, None, False, None

    def recover(self):
        self.log.append('recover')

    def open(self, wanted):
        self.log.append(wanted)
        if self.error:
            raise UnblockError(self.error)
        self.mappings = [Mapping(p, i, e, self.address, 'upnp') for p, i, e in wanted if p == 'tcp' or self.udp]
        return Opened(self.address, tuple(self.mappings), () if self.udp else ('udp_not_opened',))

    def renew(self):
        self.renewal_due = False
        if self.change:
            self.address = self.change
            self.mappings = [friend.replace(rule, address=self.change) for rule in self.mappings]
        return [1] if self.change else []

    def moved(self):
        return self.away

    def cancel(self):
        self.log.append('cancel')

    def close(self):
        self.log.append('close')
        self.mappings = []
        return ()


class SharingTests(Case):
    def setUp(self):
        self.patch(portmap, 'own_networks', lambda outside: (ipaddress.ip_network(outside),))
        self.patch(portmap, '_ORDINARY', ())            # Another test process would take the same numbers.
        self.data, self.now, self.ports, self.cores = self.folder(), [1_800_000_000.0], FakePorts(), []
        self.sharing = self.make()

    def make(self, relay=None):
        def core(data):
            self.cores.append(FakeCore())
            return self.cores[-1]
        sharing = friend.Sharing(self.data, ports=self.ports, core=core, relay=relay, clock=lambda: self.now[0],
                                 tick=3600)
        self.addCleanup(sharing.close)
        return sharing

    def start(self, **settings):
        return self.sharing.start(self.sharing.preview(Settings(**settings))['confirm'])

    @property
    def core(self):
        return self.cores[-1]

    def test_nothing_starts_without_the_token_of_the_last_preview(self):
        first = self.sharing.preview()
        second = self.sharing.preview(Settings(hysteria=False))
        for token in (None, '', first['confirm']):
            self.fails('confirmation_required', self.sharing.start, token)
            second = self.sharing.preview(Settings(hysteria=False))
        self.assertEqual((self.ports.log, self.cores, (self.data / 'unblock').exists()), ([], [], False))
        self.assertEqual([(p['where'], p['protocol']) for p in second['ports']],
                         [('router', 'tcp'), ('this_computer', 'tcp')])
        self.assertTrue(all(1 <= port['port'] <= 65535 for port in second['ports']))
        self.assertIn('home_network', second['blocked'])
        self.assertIn(dict(who='websites', sees=['your_ip', 'guest_looks_like_you']), second['sees'])
        self.sharing.start(second['confirm'])
        self.fails('confirmation_required', self.sharing.start, second['confirm'])
        self.assertFalse(self.sharing.resume())

    def test_an_invite_is_a_link_our_parser_understands_with_the_outside_port(self):
        result = self.start(guests=('Anna',), title='Home of Ivan', port=8443)
        invite, = result['invites']
        nodes = [links.parse_link(text) for text in invite['links']]
        self.assertEqual([(n.kind, n.server, n.port, n.name) for n in nodes],
                         [('vless', PUBLIC, 8443, 'Home of Ivan'), ('hysteria2', PUBLIC, 8443, 'Home of Ivan UDP')])
        document = self.core.documents[-1]
        account, = [u for u in document['listeners'][0]['users'] if u['username'] == invite['guest']]
        self.assertEqual(account['uuid'], nodes[0].options['uuid'])
        self.assertEqual([listener['port'] for listener in document['listeners']],
                         [rule.internal_port for rule in self.ports.mappings])

    def test_the_core_sends_guests_only_to_the_relay_and_everything_else_nowhere(self):
        self.start(guests=('A', 'B'))
        document, relay = self.core.documents[-1], self.sharing._relay
        ids = list(self.sharing.guests)
        self.assertEqual([(p['type'], p['server'], p['port'], p['username'], p['password'])
                          for p in document['proxies']],
                         [('socks5', LOCAL, relay.port, i, relay.accounts[i].password) for i in ids])
        rules = document['rules']
        self.assertEqual((rules[0], rules[-1]), ('DST-PORT,25,REJECT', 'MATCH,REJECT'))
        self.assertEqual(rules[-3:-1], [f'IN-USER,{i},{i}' for i in ids])
        self.assertIn('IP-CIDR,192.168.0.0/16,REJECT,no-resolve', rules)
        self.assertFalse([rule for rule in rules if 'DIRECT' in rule])

    def test_state_and_preview_hold_no_secrets_and_the_file_is_private(self):
        invite, = self.start()['invites']
        plan = self.sharing.plan
        shown = json.dumps([self.sharing.state(), self.sharing.preview()]) + repr(self.sharing.plan)
        for user in plan.users:
            for secret in (user.uuid, user.password, user.short_id):
                self.assertNotIn(secret, shown)
        for secret in (plan.private_key, plan.obfs_password, invite['link'],
                       self.sharing._relay.accounts[invite['guest']].password):
            self.assertNotIn(secret, shown)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE((self.data / 'unblock' / 'friend.json').stat().st_mode), 0o600)

    def test_keys_never_repeat_and_guests_have_a_ceiling(self):
        first = self.start()['invites'][0]['guest']
        self.sharing.revoke(first)
        idents = [self.sharing.add_guest(f'N{number}') for number in range(friend.MAX_GUESTS)]
        self.assertEqual((len(set(idents)), first in idents), (friend.MAX_GUESTS, False))
        self.assertEqual(len({self.sharing.invite(ident)['link'] for ident in idents}), friend.MAX_GUESTS)
        self.fails('too_many_guests', self.sharing.add_guest, 'One more')
        # New accounts are made a few at a time, and only that interrupts Hysteria 2 of the others.
        lists = [json.dumps(document['listeners']) for document in self.cores[0].documents]
        self.assertLessEqual(len(set(lists)), 3 + friend.MAX_GUESTS // friend._RESERVE)

    def test_revoke_removes_the_key_and_keeps_others(self):
        site = Site()
        self.addCleanup(site.close)
        self.sharing = self.make(lambda: friend.Relay(resolver=names(site), permit=only_loopback))
        first, second = (i['guest'] for i in self.start(guests=('A', 'B'))['invites'])
        relay, account = self.sharing._relay, self.sharing._relay.accounts[first]
        sock, _ = login(self, relay, first, account.password)
        sock.sendall(b'\5\1\0\3\x09site.test' + site.port.to_bytes(2, 'big') + b'hello')
        until(lambda: site.bytes == 5)
        self.sharing.revoke(first)
        until(lambda: site.ended == 1)                                  # The open connection is cut.
        self.assertEqual(login(self, relay, first, account.password)[1], b'\1\1')
        self.assertEqual((account.closed, list(relay.accounts)), ('revoked', [second]))
        document = self.core.documents[-1]
        self.assertNotIn(first, json.dumps(document))
        self.assertIn(second, [user['username'] for user in document['listeners'][0]['users']])
        self.assertEqual(list(self.make().guests), [second])            # Also in the saved file.
        self.fails('guest_not_found', self.sharing.revoke, first)

    def test_a_removal_is_saved_even_when_the_core_fails(self):
        first = self.start(guests=('A', 'B'))['invites'][0]['guest']
        with patch.object(self.core, 'load', side_effect=UnblockError('controller_unavailable')):
            self.fails('controller_unavailable', self.sharing.revoke, first)
        self.assertNotIn(first, self.make().guests)
        self.assertNotIn(first, self.sharing._relay.accounts)

    def test_a_new_guest_and_new_limits_apply_without_losing_the_counters(self):
        first = self.start()['invites'][0]['guest']
        account = self.sharing._relay.accounts[first]
        account.take(700_000)
        listeners = self.core.documents[-1]['listeners']
        second = self.sharing.add_guest('Late', Limits(days=None))
        # An unchanged listener keeps the Hysteria 2 sessions of the others.
        self.assertEqual(self.core.documents[-1]['listeners'], listeners)
        self.assertIn(f'IN-USER,{second},{second}', self.core.documents[-1]['rules'])
        self.assertIs(self.sharing._relay.accounts[first], account)
        self.sharing.set_limits(first, Limits(mb_per_day=1, days=2))
        self.assertEqual(account.limits.mb_per_day, 1)
        with self.assertRaises(friend._Denied):
            account.take(700_000)
        rows = {row['id']: row for row in self.sharing.state()['guests']}
        self.assertEqual((rows[first]['status'], rows[first]['expires']), ('daily_limit', 1_800_000_000 + 2 * 86400))
        self.assertEqual((rows[second]['status'], rows[second]['expires']), ('active', None))

    def test_the_day_and_the_term_end(self):
        ident = self.start(limits=Limits(mb_per_day=1, days=2))['invites'][0]['guest']
        account = self.sharing._relay.accounts[ident]
        account.take(1_000_000)
        self.sharing.check()
        self.assertEqual(self.sharing.state()['guests'][0]['status'], 'daily_limit')
        self.now[0] += 86400
        self.sharing.check()
        self.assertEqual((account.refusal, account.used, account.total), (None, 0, 1_000_000))
        self.now[0] += 86400
        self.sharing.check()
        self.assertEqual((account.refusal, self.sharing.state()['events'][-1]['code']), ('expired', 'expired'))

    def test_counters_and_keys_survive_a_restart(self):
        invite, = self.start()['invites']
        self.sharing._relay.accounts[invite['guest']].take(123)
        self.sharing.stop()
        self.assertEqual((self.ports.log[-1], self.core.live, self.sharing.state()['running']), ('close', False, False))
        self.sharing = self.make()
        self.assertIsNone(self.sharing.resume())
        result = self.start()
        self.assertEqual(result['invites'], [])                         # The old link still works.
        self.assertEqual((result['guests'][0]['used_today'], result['guests'][0]['invite_outdated']), (123, False))
        self.assertEqual(self.sharing.invite(invite['guest'])['links'], invite['links'])

    def test_autostart_continues_only_after_consent_and_not_after_stop(self):
        self.start(autostart=True)
        self.sharing.close()
        again = self.make()
        self.assertTrue(again.resume()['running'])
        again.stop()
        self.assertIsNone(self.make().resume())

    def test_two_processes_cannot_share_at_once(self):
        self.start()
        other = self.make()
        self.fails('already_running', other.start, other.preview()['confirm'])
        self.fails('already_running', self.sharing.start, self.sharing.preview()['confirm'])

    def test_a_failed_start_closes_everything(self):
        self.ports.error = 'carrier_nat'
        self.fails('carrier_nat', self.start)
        self.assertEqual((self.ports.log[-1], self.sharing.state()['phase'], self.cores), ('close', 'stopped', []))
        self.ports.error = None
        with patch.object(FakeCore, 'load', side_effect=UnblockError('invalid_core_config')):
            self.fails('invalid_core_config', self.start)
        self.assertEqual((self.ports.log[-1], self.core.live), ('close', False))
        self.assertEqual(len(self.start()['invites']), 1)

    def test_a_failed_attempt_changes_neither_the_keys_nor_the_wish(self):
        invite, = self.start()['invites']
        self.sharing.stop()
        self.ports.error = 'no_router'
        for _ in range(2):
            self.fails('no_router', self.start, cover='www.example.com', port=8443, guests=('X',))
        self.ports.error = None
        again = self.start(port=8443)
        self.assertEqual(self.ports.mappings[0].external_port, 8443)    # The new port was asked for, so it is used.
        self.assertTrue(again['guests'][0]['invite_outdated'])
        self.assertEqual([row['name'] for row in again['guests']], ['Guest 1'])
        self.sharing.stop()
        self.start(port=443)
        self.assertEqual(self.sharing.invite(invite['guest'])['links'], invite['links'])

    def test_a_full_disk_neither_keeps_the_port_open_nor_starts_sharing(self):
        broken = patch.object(portmap, 'save_private', side_effect=UnblockError('storage_failed'))
        with broken:
            self.fails('storage_failed', self.start)
            self.assertEqual((self.ports.log[-1], self.core.live, self.sharing.state()['phase']),
                             ('close', False, 'stopped'))
            self.fails('storage_failed', self.sharing.stop)
        first = self.start()['invites'][0]['guest']
        with broken:
            self.fails('storage_failed', self.sharing.revoke, first)
            self.fails('storage_failed', self.sharing.add_guest, 'B')
            self.assertNotIn(first, json.dumps(self.core.documents[-1]))
            self.sharing.check()                                        # The watch still works.
            self.fails('storage_failed', self.sharing.stop)
        self.assertEqual((self.ports.log[-1], self.core.live, self.sharing.state()['running']),
                         ('close', False, False))

    def test_a_cancel_holds_at_every_step_of_a_start(self):
        confirm = self.sharing.preview()['confirm']
        self.sharing.cancel()                                           # Before the start got its thread.
        self.fails('cancelled', self.sharing.start, confirm)
        self.assertNotIn('close', self.ports.log)                       # No port was asked for.
        real = self.ports.open
        self.ports.open = lambda wanted: (self.sharing.cancel(), real(wanted))[1]
        self.fails('cancelled', self.start)
        self.assertEqual((self.ports.log[-1], self.cores), ('close', []))
        self.ports.open = real
        with patch.object(FakeCore, 'load', lambda core, payload: self.sharing.cancel()), \
                patch.object(friend.Sharing, '_listening', lambda sharing: True):
            self.fails('cancelled', self.start)
        self.assertEqual((self.ports.log[-1], self.core.live), ('close', False))
        self.assertTrue(self.start()['running'])

    def test_a_core_that_lost_its_port_is_replaced(self):
        self.start()
        first = self.core
        with patch.object(first, 'load', side_effect=UnblockError('listener_unverified')):
            self.fails('listener_unverified', self.sharing.add_guest, 'B')
        self.assertEqual((first.live, self.sharing.state()['phase']), (False, 'restarting'))
        self.sharing.check()
        self.assertEqual((self.sharing.state()['phase'], len(self.cores)), ('running', 2))
        self.assertEqual(len(self.sharing._relay.accounts), 2)
        # The same while the computer moves to another network.
        self.ports.away, self.sharing._look, self.ports.address = True, 0, '9.9.9.9'
        with patch.object(self.core, 'load', side_effect=UnblockError('controller_failed')):
            self.fails('controller_failed', self.sharing.check)
        self.ports.away = False
        self.sharing.check()
        self.assertEqual((self.sharing.state()['phase'], self.sharing.state()['address']), ('running', '9.9.9.9'))

    def test_a_listener_that_did_not_open_is_not_called_running(self):
        self.patch(friend, '_PROOF', .2)
        load = FakeCore.load
        for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
            def half(core, payload):                                    # The core only writes this to its log.
                load(core, payload)
                for sock in [sock for sock in core.socks if sock.type == kind]:
                    sock.close()
            with self.subTest(kind), patch.object(FakeCore, 'load', half):
                self.fails('listener_unverified', self.start)
                self.assertEqual((self.ports.log[-1], self.core.live), ('close', False))

    def test_the_watch_survives_every_error(self):
        self.sharing._tick = .01
        ident = self.start(limits=Limits(days=1))['invites'][0]['guest']
        with patch.object(self.core, 'rows', side_effect=RuntimeError):
            until(lambda: self.sharing.state()['events'][-1]['code'] == 'internal_error')
        self.now[0] += 86400
        until(lambda: self.sharing.state()['guests'][0]['status'] == 'expired')
        until(lambda: self.sharing._relay.accounts[ident].refusal == 'expired')

    def test_a_busy_core_does_not_delay_the_router_rule(self):
        self.start()
        self.ports.renewal_due = True
        with patch.object(self.core, 'rows', side_effect=UnblockError('controller_unavailable')):
            self.sharing.check()
        self.assertFalse(self.ports.renewal_due)

    def test_a_removal_does_not_wait_for_the_router(self):
        ident = self.start()['invites'][0]['guest']
        account = self.sharing._relay.accounts[ident]
        with self.sharing._lock:                                        # The watch is asking the router.
            thread = threading.Thread(target=self.sharing.revoke, args=(ident,))
            thread.start()
            until(lambda: account.refusal == 'revoked')
            self.sharing._load()
            self.assertEqual(account.refusal, 'revoked')
        thread.join(5)
        self.assertEqual(self.sharing.guests, {})

    def test_an_address_behind_the_provider_after_a_renewal_opens_the_ports_again(self):
        self.start()
        self.ports.renewal_due, self.ports.change = True, '100.72.1.2'
        self.ports.error = 'carrier_nat'
        self.fails('carrier_nat', self.sharing.check)
        self.assertEqual((self.ports.log[-2], self.sharing.state()['phase']), ('close', 'reconnecting'))
        self.ports.error, self.ports.address, self.sharing._look = None, '2606:4700::7', 0
        self.ports.away = True
        self.sharing.check()
        self.assertEqual((self.sharing.state()['phase'], self.sharing.state()['address']), ('running', '2606:4700::7'))
        self.assertEqual({row['listen'] for row in self.core.documents[-1]['listeners']}, {'::'})

    def test_a_router_without_udp_leaves_one_link(self):
        self.ports.udp = False
        result = self.start()
        self.assertEqual((len(result['invites'][0]['links']), result['notes']), (1, ['udp_not_opened']))
        self.assertEqual([row['type'] for row in self.core.documents[-1]['listeners']], ['vless'])

    def test_a_new_home_address_marks_old_links(self):
        invite, = self.start()['invites']
        self.ports.renewal_due, self.ports.change = True, '9.9.9.8'
        self.sharing.check()
        state = self.sharing.state()
        self.assertEqual((state['address'], state['guests'][0]['invite_outdated'], state['events'][-1]['code']),
                         ('9.9.9.8', True, 'address_changed'))
        self.assertEqual([str(network) for network in self.sharing._relay.own], ['9.9.9.8/32'])
        self.assertIn('9.9.9.8', self.sharing.invite(invite['guest'])['link'])
        self.assertFalse(self.sharing.state()['guests'][0]['invite_outdated'])

    def test_a_name_keeps_links_valid_when_the_address_changes(self):
        invite, = self.start(public_host='home.example.net')['invites']
        self.assertEqual(links.parse_link(invite['link']).server, 'home.example.net')
        self.ports.renewal_due, self.ports.change = True, '9.9.9.8'
        self.sharing.check()
        self.assertFalse(self.sharing.state()['guests'][0]['invite_outdated'])

    def test_another_network_opens_the_ports_again(self):
        self.start()
        self.ports.away, self.sharing._look = True, 0
        self.ports.error = 'no_router'
        with self.assertRaises(UnblockError):
            self.sharing.check()
        self.assertEqual(self.sharing.state()['phase'], 'reconnecting')
        self.ports.error, self.ports.address = None, '9.9.9.9'
        self.sharing.check()
        self.assertEqual(self.sharing.state()['phase'], 'reconnecting')     # Not at every tick,
        self.now[0] += 3600
        self.sharing.check()                                                # but at once after a sleep.
        self.assertEqual((self.sharing.state()['phase'], self.sharing.state()['address']), ('running', '9.9.9.9'))

    def test_a_dead_core_is_started_again_after_a_pause(self):
        self.start()
        self.core.live = False
        self.sharing.check()
        self.assertEqual((self.sharing.state()['phase'], len(self.cores)), ('restarting', 1))
        self.sharing.check()
        self.assertEqual(len(self.cores), 1)                            # Not before the pause ends.
        self.sharing._retry = 0
        self.sharing.check()
        self.assertEqual((self.sharing.state()['phase'], len(self.cores)), ('running', 2))
        self.assertEqual(self.core.documents[-1], self.cores[0].documents[-1])

    def test_extra_devices_are_disconnected_and_a_silent_one_frees_its_place(self):
        ident = self.start(limits=Limits(devices=1))['invites'][0]['guest']

        def row(number, address, amount=0):
            return dict(id=number, upload=amount, download=0, metadata=dict(inboundUser=ident, sourceIP=address))
        clock = [1000.0]
        with patch.object(friend.time, 'monotonic', lambda: clock[0]):
            self.sharing._limit_devices([row('a', '9.1.1.1')])
            self.sharing._limit_devices([row('a', '9.1.1.1'), row('b', '9.2.2.2')])
            self.assertEqual(self.core.dropped, ['b'])
            clock[0] += 29
            self.sharing._limit_devices([row('a', '9.1.1.1', 5), row('c', '9.2.2.2')])
            self.assertEqual(self.core.dropped, ['b', 'c'])
            clock[0] += 31                                              # The first phone went to another network.
            self.sharing._limit_devices([row('a', '9.1.1.1', 5), row('d', '9.2.2.2')])
            self.assertEqual(self.core.dropped, ['b', 'c'])
            self.sharing._limit_devices([row('e', '2606:4700::1'), row('f', '2606:4700::2')])
        self.assertEqual(self.core.dropped, ['b', 'c'])                 # One /64 is one device.
        self.assertEqual(self.sharing.state()['guests'][0]['devices'], 1)

    def test_a_damaged_file_is_an_error_and_state_does_not_wait_for_start(self):
        self.start()
        with self.sharing._lock:
            answers = []
            thread = threading.Thread(target=lambda: answers.append(self.sharing.state()))
            thread.start()
            thread.join(3)
        self.assertEqual(answers[0]['phase'], 'running')
        self.sharing.stop()
        path = self.data / 'unblock' / 'friend.json'
        for text in ('{', '{"schema": 2}', '[]', path.read_text().replace('"cover":"', '"cover":"-')):
            path.write_text(text)
            with self.subTest(text[:20]):
                self.fails('storage_failed', self.make)


FAKE_PROXY = '''#!{python} -I
import json, os, sys, time
if sys.argv[1:] == ['-version']:
    print('snowflake-proxy 2.15.5 (2a60d8d2)', file=sys.stderr)
    raise SystemExit
with open({log!r}, 'a') as log:
    log.write(json.dumps([sys.argv[1:], sorted(os.environ), os.getpid()]) + '\\n')
if os.path.exists({log!r} + '.crash'):
    raise SystemExit(1)
print('2026/12/22 10:00:00 NAT type: moderate', file=sys.stderr)
print('2026/12/22 10:01:00 In the last 1m0s, there were 3 completed successful connections. '
      'Traffic Relayed \\u2193 1200 KB (20.00 KB/s), \\u2191 300 KB (5.00 KB/s).', file=sys.stderr, flush=True)
time.sleep(60)
'''


class VolunteerRules(Case):
    def test_log_lines_of_known_releases(self):
        for text, numbers in (
                ('In the last 1h0m0s, there were 12 completed successful connections. Traffic Relayed \u2193 81 KB '
                 '(0.02 KB/s), \u2191 7 KB (0.00 KB/s).', ('12', '81', '7')),
                ('In the last 1h0m0s, there were 2 connections. Traffic Relayed \u2193 5 KB, \u2191 6 KB.',
                 ('2', '5', '6'))):
            self.assertEqual(volunteer._STATS.search(text).groups(), numbers)

    def test_nat_types_of_known_releases(self):
        for name in ('open', 'moderate', 'strict', 'restricted', 'unrestricted', 'unknown'):
            self.assertEqual(volunteer._NAT.search(f'2026/12/22 10:00:00 NAT type: {name}\n')[1], name)

    def test_hours_may_cross_midnight(self):
        night = volunteer.Settings(hours='22:00-06:30')
        self.assertEqual([night.open_at(datetime(2026, 12, 22, *at)) for at in ((21, 59), (22, 0), (6, 29), (6, 30))],
                         [False, True, True, False])
        for values in (dict(hours='25:00-01:00'), dict(capacity=0), dict(capacity=True), dict(daily_mb=0)):
            self.fails('invalid_settings', volunteer.Settings, **values)

    def test_paid_connection_on_each_system(self):
        def mac(flags):
            return lambda *args: '  interface: en0\n' if 'get' in args else f'en0: flags=8863<UP>\n\teflags={flags}\n'
        self.assertIs(volunteer.metered('darwin', mac('4c0<TXSTART,EXPENSIVE,ARPLL>')), True)
        self.assertIs(volunteer.metered('darwin', mac('4c0<TXSTART,ARPLL>')), False)
        self.assertIsNone(volunteer.metered('darwin', lambda *args: ''))
        for answer, result in (('u 1\n', True), ('u 3', True), ('u 4', False), ('u 0', None), ('', None)):
            self.assertIs(volunteer.metered('linux', lambda *args: answer), result)
        for answer, result in (('Variable\r\n', True), ('Unrestricted\r\n', False), ('Unknown', None)):
            self.assertIs(volunteer.metered('win32', lambda *args: answer), result)


class VolunteerCopyTests(Case):
    def test_the_copy_of_the_last_run_can_be_removed_on_windows(self):
        # Without the write bit os.chmod marks a file read-only there, and DeleteFile refuses it. The folder
        # has a fixed name, so the bridge would never start a second time.
        folder, source = self.folder(), self.folder() / 'snowflake-proxy'
        source.write_bytes(b'program')
        with patch.object(volunteer, 'os', SimpleNamespace(**dict(vars(os), name='nt'))):
            copy, _ = volunteer.stage(source, folder)
        self.assertEqual((copy.name, copy.read_bytes()), ('program.exe', b'program'))
        self.assertTrue(copy.stat().st_mode & stat.S_IWRITE)
        copy.unlink()
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(volunteer.stage(source, folder)[0].stat().st_mode), 0o500)

    def test_the_question_about_the_connection_opens_no_window(self):
        # The Windows application has no console, so every PowerShell would show its own for a moment.
        answer = SimpleNamespace(stdout='Fixed', returncode=0)
        with (patch.object(volunteer.subprocess, 'CREATE_NO_WINDOW', 0x08000000, create=True),
              patch.object(volunteer.subprocess, 'run', return_value=answer) as run):
            self.assertIs(volunteer.metered('win32'), True)
        self.assertEqual(run.call_args.kwargs['creationflags'], 0x08000000)


@unittest.skipIf(os.name == 'nt', 'the stand-in program is a script')
class VolunteerTests(Case):
    def setUp(self):
        self.data, self.now, self.flags = self.folder(), [1_800_000_000.0], dict(battery=False, paid=False)
        self.log = self.data / 'log'
        self.program = self.data / 'snowflake-proxy'
        self.program.write_text(FAKE_PROXY.format(python=sys.executable, log=str(self.log)))
        self.bridge = self.make()

    def make(self):
        bridge = volunteer.Volunteer(self.data, clock=lambda: self.now[0], battery=lambda: self.flags['battery'],
                                     paid=lambda: self.flags['paid'])
        # The tests call `tick` themselves.
        bridge.start = lambda: None
        self.addCleanup(bridge.close)
        return bridge

    def agree(self, **settings):
        self.bridge.connect(self.program)
        self.bridge.enable(self.bridge.preview(volunteer.Settings(**settings))['confirm'])

    def starts(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def test_off_until_the_shown_preview_is_confirmed(self):
        self.assertEqual(self.bridge.tick()['phase'], 'off')
        self.fails('program_not_connected', self.bridge.preview)
        found = self.bridge.connect(self.program)
        self.assertEqual(found['version'], '2.15.5')
        offer = self.bridge.preview()
        self.assertEqual((offer['ports'], offer['settings']['capacity']), ([], 5))
        self.fails('confirmation_required', self.bridge.enable, 'yes')
        self.fails('confirmation_required', self.bridge.enable, offer['confirm'])       # Used up by the attempt.
        self.assertEqual((self.bridge.tick()['phase'], self.starts()), ('off', []))

    def test_runs_a_pinned_copy_with_a_clean_environment_and_counts_help(self):
        with patch.dict(os.environ, HTTPS_PROXY='http://user:secret@127.0.0.1:1'):
            self.agree(capacity=7)
            self.assertEqual(self.bridge.tick()['phase'], 'running')
            (arguments, environment, pid), = until(self.starts)
        self.assertEqual(arguments, ['-capacity', '7', '-summary-interval', '1m'])
        self.assertNotIn('HTTPS_PROXY', environment)
        state = until(lambda: (s := self.bridge.state())['people'] and s)
        # Every relayed byte passes the volunteer's line twice.
        self.assertEqual([state[key] for key in ('people', 'traffic_mb', 'today_mb', 'nat')], [3, 3, 3, 'moderate'])
        folder = self.bridge._folder
        self.bridge.disable()
        self.assertFalse(folder.exists())
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        self.assertEqual(self.make().state()['people'], 3)

    def test_pauses_on_battery_paid_traffic_hours_and_the_daily_limit(self):
        self.agree(daily_mb=3)
        self.flags['battery'] = True
        self.assertEqual((self.bridge.tick()['phase'], self.starts()), ('battery', []))
        self.flags.update(battery=False, paid=True)
        self.assertEqual(self.bridge.tick()['phase'], 'metered')
        self.flags['paid'], self.bridge._cost = False, (None, -1000)
        self.assertEqual(self.bridge.tick()['phase'], 'running')
        until(lambda: self.bridge.state()['today_mb'])
        self.assertEqual((self.bridge.tick()['phase'], self.bridge._child), ('daily_limit', None))
        self.now[0] += 86400
        self.assertEqual(self.bridge.tick()['phase'], 'running')
        hour = datetime.fromtimestamp(self.now[0]).hour
        self.agree(hours=f'{(hour + 2) % 24:02}:00-{(hour + 3) % 24:02}:00')
        self.assertEqual(self.bridge.tick()['phase'], 'schedule')

    def test_a_changed_program_never_runs(self):
        self.agree()
        self.program.write_text(self.program.read_text() + '# changed\n')
        self.assertEqual((self.bridge.tick()['phase'], self.starts()), ('program_changed', []))
        self.fails('stop_first', self.bridge.connect, self.program)
        self.fails('program_changed', self.make().connect, self.program, '0' * 64)
        other = self.data / 'other'
        other.write_text(f'#!{sys.executable} -I\nprint("hello")\n')
        self.fails('not_a_snowflake_proxy', self.make().connect, other)
        self.fails('program_not_found', self.make().connect, self.data / 'none')

    @staticmethod
    def full_disk():
        return patch.object(volunteer, 'save_private', side_effect=UnblockError('storage_failed'))

    def test_a_program_that_prints_without_end_is_stopped(self):
        endless = self.data / 'endless'
        endless.write_text(f'#!{sys.executable} -I\nimport os\nwhile True:\n    os.write(1, bytes(65536))\n')
        endless.chmod(0o700)
        children, spawn = [], volunteer.spawn

        def start(*args, **options):
            children.append(spawn(*args, **options))
            return children[-1]
        self.patch(volunteer, 'spawn', start)
        started = time.monotonic()
        self.fails('not_a_snowflake_proxy', self.bridge.connect, endless)
        self.assertLess(time.monotonic() - started, 14)                 # Without waiting for the time limit.
        self.assertIsNotNone(children[0].poll())
        silent = self.data / 'silent'
        silent.write_text(f'#!{sys.executable} -I\nimport time\ntime.sleep(60)\n')
        child = spawn([sys.executable, '-I', str(silent)], str(self.data), stdin=volunteer.subprocess.DEVNULL,
                      stdout=volunteer.subprocess.PIPE)
        self.assertEqual(volunteer.ask(child, timeout=.1), b'')
        self.assertIsNotNone(child.poll())

    def test_a_full_disk_neither_starts_the_bridge_nor_keeps_it_running(self):
        self.bridge.connect(self.program)
        offer = self.bridge.preview()
        with self.full_disk():
            self.fails('storage_failed', self.bridge.enable, offer['confirm'])
        self.assertEqual((self.bridge.state()['enabled'], self.bridge.tick()['phase']), (False, 'off'))
        self.agree()
        self.bridge.tick()
        child = self.bridge._child
        with self.full_disk():
            self.fails('storage_failed', self.bridge.disable)
        self.assertIsNotNone(child.poll())
        self.assertEqual(self.bridge.tick()['phase'], 'off')

    def test_a_crash_of_the_application_leaves_no_second_copy(self):
        self.agree()
        self.bridge.tick()
        folder = self.bridge._folder
        other = self.make()                                             # The first one was killed.
        self.assertEqual((other.tick()['phase'], other._folder), ('running', folder))
        self.assertEqual([item.name for item in folder.iterdir()], ['program'])
        self.assertEqual(sum(item.is_dir() for item in folder.parent.iterdir()), 1)

    def test_a_crash_is_repeated_with_a_growing_pause(self):
        self.agree()
        crash = Path(str(self.log) + '.crash')
        crash.touch()
        for number, pause in ((1, 30), (2, 60)):
            self.assertEqual(self.bridge.tick()['phase'], 'running')
            until(lambda: self.bridge._child.poll() is not None)
            self.assertEqual(self.bridge.tick()['phase'], 'waiting')
            self.now[0] += pause - 1
            self.assertEqual(self.bridge.tick()['phase'], 'waiting')
            self.assertEqual(len(self.starts()), number)
            self.now[0] += 2

    def test_the_background_thread_starts_and_stops_the_program(self):
        self.agree()
        del self.bridge.start
        self.bridge.start()
        until(lambda: self.bridge.state()['phase'] == 'running')
        self.bridge.close()
        self.assertEqual((self.bridge.state()['phase'], self.bridge.state()['enabled']), ('off', True))
        self.assertIsNone(self.bridge._child)
        self.bridge.start()                                             # The same object can be used again.
        until(lambda: self.bridge.state()['phase'] == 'running')
        thread = self.bridge._thread
        self.bridge.disable()
        self.bridge._wake.set()
        thread.join(5)
        self.assertEqual((thread.is_alive(), self.bridge._thread), (False, None))


@unittest.skipUnless(CORE, 'no data folder with a verified core')
class Live(Case):
    """Guest application -> pinned core -> Reality or Hysteria 2 -> pinned core -> relay -> site."""

    def cover(self):
        """A TLS 1.3 site for Reality to stand behind."""
        folder = self.folder()
        for name, text in zip(('cert', 'key'), server._certificate('cover.example', time.time())):
            (folder / name).write_text(text)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_3
        context.load_cert_chain(folder / 'cert', folder / 'key')
        context.set_alpn_protocols(['h2', 'http/1.1'])
        listener = socket.create_server((LOCAL, 0))
        self.addCleanup(listener.close)

        def serve(peer):
            with suppress(OSError), context.wrap_socket(peer, server_side=True) as secure:
                while secure.recv(4096):
                    pass

        def listen():
            with suppress(OSError):
                while True:
                    threading.Thread(target=serve, args=(listener.accept()[0],), daemon=True).start()
        threading.Thread(target=listen, daemon=True).start()
        return listener.getsockname()[1]

    @staticmethod
    def steady(start):
        """The proofs of a core have a few seconds, which a busy computer may exceed."""
        for attempt in range(4):
            try:
                return start()
            except UnblockError as exc:
                if exc.code not in ('listener_unverified', 'core_timeout') or attempt == 3:
                    raise

    def client(self, link):
        from proxy_workbench.unblock.connection.controller import Core, Cores
        cores = Cores(CORE)
        opened = cores.__enter__()
        core = self.steady(lambda: Core(opened))
        self.addCleanup(cores.__exit__)
        self.addCleanup(core.close)
        core.controller.load(json.dumps({
            'mode': 'rule', 'log-level': 'silent', 'bind-address': LOCAL, 'allow-lan': False,
            'proxies': [links.parse_link(link).outbound('Friend')], 'rules': ['MATCH,Friend']}).encode())

        def listen():
            with suppress(UnblockError), socket.create_server((LOCAL, 0)) as probe:
                port = probe.getsockname()[1]
                probe.close()
                core.listen(port)               # Checks that this very core holds the port.
                return port
        return until(listen)

    @staticmethod
    def dial(port, name, number, command=1):
        sock = socket.create_connection((LOCAL, port), timeout=10)
        sock.sendall(b'\5\1\0')
        sock.recv(2)
        sock.sendall(bytes([5, command, 0, 3, len(name)]) + name.encode() + number.to_bytes(2, 'big'))
        return sock, sock.recv(10)

    def echo(self, port, name, number, wait=10):
        """What comes back, b'' when the way is closed."""
        sock, _ = self.dial(port, name, number)
        with sock, suppress(OSError):
            sock.settimeout(wait)
            sock.sendall(b'hello')
            return sock.recv(100)
        return b''

    def test_both_protocols_limits_and_the_cover_site(self):
        site, cover, real = Site(), self.cover(), server.render_server
        self.addCleanup(site.close)
        self.patch(portmap, 'own_networks', lambda outside: ())
        self.patch(portmap, '_ORDINARY', ())

        def render(plan):
            files = real(plan)
            document = json.loads(files['config.yaml'])
            for listener in document['listeners']:
                listener['listen'] = '0.0.0.0' if listener['type'] == 'hysteria2' and os.name == 'nt' else LOCAL
                if 'reality-config' in listener:
                    listener['reality-config']['dest'] = f'{LOCAL}:{cover}'
            return dict(files, **{'config.yaml': json.dumps(document).encode()})
        self.patch(server, 'render_server', render)
        ports, forward = FakePorts(LOCAL), FakePorts.open
        # There is no router in between, so the outside port is the inside port.
        ports.open = lambda wanted: forward(ports, [(protocol, inside, inside) for protocol, inside, _ in wanted])
        sharing = friend.Sharing(self.folder(), ports=ports, tick=.05,
                                 core=lambda data: self.steady(lambda: friend._start_core(CORE)),
                                 relay=lambda: friend.Relay(resolver=names(site), permit=only_loopback))
        self.addCleanup(sharing.close)
        # UDP names are resolved by the guest's own core, so this test uses a literal address.
        find = friend.Relay._addresses

        async def addresses(relay, name, number):
            return [LOCAL] if name == '9.9.9.200' else await find(relay, name, number)
        self.patch(friend.Relay, '_addresses', addresses)
        invite, = sharing.start(sharing.preview(Settings(cover='cover.example', limits=Limits(devices=1)))
                                ['confirm'])['invites']
        for link in invite['links']:
            kind = links.parse_link(link).kind
            with self.subTest(kind):
                port = self.client(link)
                self.assertEqual(self.echo(port, 'site.test', site.port), b'hello')
                for name, number in (('home.test', 80), ('site.test', 25), ('192.168.0.1', 80), (LOCAL, site.port)):
                    self.assertEqual(self.echo(port, name, number), b'')
                control, reply = self.dial(port, '0.0.0.0', 1, command=3)
                with control, socket.socket(type=socket.SOCK_DGRAM) as sock:
                    sock.settimeout(5)
                    sock.sendto(b'\0\0\0\1\x09\x09\x09\xc8' + site.udp_port.to_bytes(2, 'big') + b'abc',
                                (LOCAL, int.from_bytes(reply[8:], 'big')))
                    self.assertEqual(sock.recv(1500)[-3:], b'cba')
        held, _ = self.dial(port, 'site.test', site.port)
        with held:
            held.sendall(b'one')
            self.assertEqual(held.recv(10), b'one')
            state = until(lambda: (s := sharing.state())['online'] and s)
            self.assertEqual((state['guests'][0]['devices'], state['used'] > 20), (1, True))
            other = sharing.add_guest('Second')                         # A reload keeps open connections.
            held.sendall(b'two')
            self.assertEqual(held.recv(10), b'two')
            second = self.client(sharing.invite(other)['link'])
            self.assertEqual(self.echo(second, 'site.test', site.port), b'hello')
            sharing.revoke(invite['guest'])
            with suppress(ConnectionError):
                self.assertEqual(held.recv(10), b'')
        accepted = site.accepted
        self.assertEqual(self.echo(port, 'site.test', site.port, wait=1), b'')
        self.assertEqual(site.accepted, accepted)
        self.assertEqual(self.echo(second, 'site.test', site.port), b'hello')
        # A stranger who probes the port sees the certificate of the cover site.
        self.assertEqual(asyncio.run(server.tls_answer(LOCAL, sharing.internal['tcp'], 'cover.example')),
                         asyncio.run(server.tls_answer(LOCAL, cover, 'cover.example')))
        sharing.stop()
        with self.assertRaises(ConnectionRefusedError):
            # Windows asks a closed port three times, half a second apart, before it says so.
            socket.create_connection((LOCAL, sharing.internal['tcp']), timeout=10).close()


if __name__ == '__main__':
    unittest.main()
