"""Tests for voice call checks, CapCut/video checks, and per-site pinned servers."""
from __future__ import annotations

import asyncio
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import hashlib
from http.client import HTTPMessage
import io
import json
import socket
import struct
import threading
import time
import unittest
from unittest import mock

from proxy_workbench.unblock.diagnosis import diagnose_net as net
from proxy_workbench.unblock.nodes import profile, profile_singbox
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.service import __main__ as cli, sites
from proxy_workbench.unblock.service.one_site import fit, fit_more
from proxy_workbench.unblock.ways import stun
from tests.unblock.connection.test_unblock_runtime import node as runtime_node
from tests.unblock.service import test_unblock_auto as ladder
from tests.unblock.service.test_unblock_service import link, until


def _make_visit(status, body=b'', location='', *, tcp='ok', tls='ok', outcome='complete', pattern=None):
    headers = HTTPMessage()
    if location:
        headers['Location'] = location
    page = net._inspect(status, headers, body, outcome, len(body), False, True, pattern) if status else None
    return net.Visit(tcp, tls, page)


class FakeSocks5UdpServer:
    """Minimal loopback SOCKS5 TCP+UDP+STUN echo server for testing auth and framing."""

    def __init__(self, *, auth=None, echo=True, send_junk_before=False):
        self.auth = auth
        self.echo = echo
        self.send_junk_before = send_junk_before
        self.stop_event = threading.Event()
        self.seen_auth = []
        self.seen_headers = []
        self._tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._tcp.bind(('127.0.0.1', 0))
        self._tcp.listen(8)
        self._tcp.settimeout(0.2)
        self.port = self._tcp.getsockname()[1]
        self._udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._udp.bind(('127.0.0.1', 0))
        self._udp.settimeout(0.2)
        self.udp_port = self._udp.getsockname()[1]
        self._threads = []

    def __enter__(self):
        t_tcp = threading.Thread(target=self._serve_tcp, daemon=True)
        t_udp = threading.Thread(target=self._serve_udp, daemon=True)
        t_tcp.start()
        t_udp.start()
        self._threads = [t_tcp, t_udp]
        return self

    def __exit__(self, *_):
        self.stop_event.set()
        self._tcp.close()
        self._udp.close()
        for t in self._threads:
            t.join(timeout=2)

    def _serve_tcp(self):
        while not self.stop_event.is_set():
            try:
                conn, _ = self._tcp.accept()
            except OSError:
                continue
            threading.Thread(target=self._handle_client, args=(conn,), daemon=True).start()

    def _handle_client(self, conn):
        with conn:
            conn.settimeout(1.0)
            try:
                head = conn.recv(2)
                if len(head) != 2 or head[0] != 5:
                    return
                methods = conn.recv(head[1])
                self.seen_auth.append(bytes(methods))
                if self.auth is None:
                    if 0 not in methods:
                        conn.sendall(b'\x05\xff')
                        return
                    conn.sendall(b'\x05\x00')
                else:
                    if 2 not in methods:
                        conn.sendall(b'\x05\xff')
                        return
                    conn.sendall(b'\x05\x02')
                    ver = conn.recv(2)
                    if len(ver) != 2 or ver[0] != 1:
                        return
                    user = conn.recv(ver[1]).decode('utf-8')
                    plen = conn.recv(1)[0]
                    pwd = conn.recv(plen).decode('utf-8')
                    if (user, pwd) != self.auth:
                        conn.sendall(b'\x01\x01')
                        return
                    conn.sendall(b'\x01\x00')
                req = conn.recv(10)
                if len(req) >= 4 and req[:3] == b'\x05\x03\x00':
                    conn.sendall(b'\x05\x00\x00\x01' + socket.inet_aton('127.0.0.1') + struct.pack('!H', self.udp_port))
                    # Keep control connection open until client closes.
                    while not self.stop_event.is_set():
                        try:
                            if not conn.recv(16):
                                break
                        except TimeoutError:
                            continue
            except OSError:
                return

    def _serve_udp(self):
        while not self.stop_event.is_set():
            try:
                data, addr = self._udp.recvfrom(2048)
            except OSError:
                continue
            if len(data) < 7 or data[:3] != b'\x00\x00\x00':
                continue
            atyp = data[3]
            if atyp == 1:
                hdr_len = 4 + 4 + 2
            elif atyp == 3:
                hdr_len = 4 + 1 + data[4] + 2
            elif atyp == 4:
                hdr_len = 4 + 16 + 2
            else:
                continue
            self.seen_headers.append(data[:hdr_len])
            if not self.echo:
                continue
            payload = data[hdr_len:]
            try:
                msg = stun.decode(payload)
            except Exception:
                continue
            if self.send_junk_before:
                self._udp.sendto(data[:hdr_len] + b'not-stun', addr)
            reply = stun.encode(
                stun.BINDING, stun.SUCCESS,
                attributes=((stun.ATTR_MAPPED_ADDRESS, ('203.0.113.7', 54321)),),
                transaction=msg.transaction,
            )
            self._udp.sendto(data[:hdr_len] + reply, addr)


class ProfilePinTests(unittest.TestCase):
    def setUp(self):
        self.main = runtime_node('one')
        self.other = runtime_node('two')

    def build(self, options):
        return profile.build([self.main, self.other], options, mixed_port=1234)

    def test_empty_pins_preserve_exact_document_bytes(self):
        for mode, digest in (
                ('all', '61432424bc74afe8d8729bfb88a35eceffcc49b860e5b1425acb7b8876d634b1'),
                ('except', 'f46f7464ad90d93ac07890eb5e564f2698c7cef74e54186c79505526a2e572d7'),
                ('blocked', 'fb09b09503b0258081f415c853331576e925341d69044e779be56187a61d71d9')):
            options = profile.Options(mode=mode, domains=('abc.test',), direct_domains=('out.test',))
            before = profile.encode(self.build(options))
            self.assertEqual(hashlib.sha256(before).hexdigest(), digest)
            changed = replace(options, site_pins={'abc.test': self.other.key[:16]})
            self.assertNotEqual(profile.encode(self.build(changed)), before)
            self.assertEqual(profile.encode(self.build(replace(changed, site_pins={}))), before)

    def test_pin_group_and_missing_exit_fail_closed(self):
        oid = self.other.key[:16]
        opts = profile.Options(
            site_pins={'chatgpt.com': oid, 'b.chatgpt.com': self.main.key[:16]},
            pin_exits=(f'{oid}>!{self.other.key}',),
        )
        doc = self.build(opts)
        self.assertTrue(doc['sniffer']['enable'])
        groups = {g['name']: g['proxies'] for g in doc['proxy-groups']}
        self.assertEqual(groups[f'Pin-{oid}'], ['two'])
        self.assertNotIn('two', groups['Open'])
        self.assertNotIn('two', groups['Auto'])
        rules = doc['rules']
        pos = rules.index(f'DOMAIN-SUFFIX,chatgpt.com,Pin-{oid}')
        self.assertEqual(rules[pos + 1], 'DOMAIN-SUFFIX,chatgpt.com,REJECT')
        self.assertLess(rules.index('DOMAIN-SUFFIX,b.chatgpt.com,REJECT'), pos)

        # Missing pinned node produces REJECT and never falls back to Open or DIRECT.
        missing = profile.build([self.main], opts, mixed_port=1234)
        self.assertIn('DOMAIN-SUFFIX,chatgpt.com,REJECT', missing['rules'])
        self.assertFalse(any('Pin-' in line for line in missing['rules']))

    def test_public_plain_guard_and_group_name_collision(self):
        oid = self.other.key[:16]
        self.main = replace(self.main, name=f'Pin-{oid}')
        self.other = replace(self.other, source='public')
        opts = profile.Options(
            site_pins={'ai.test': oid},
            pin_exits=(f'{oid}>!{self.other.key}',),
            allow_public=True,
        )
        doc = self.build(opts)
        target = next(g['name'] for g in doc['proxy-groups'] if g['proxies'] == ['two'])
        self.assertNotEqual(target, f'Pin-{oid}')
        rules = doc['rules']
        self.assertLess(
            next(i for i, line in enumerate(rules) if 'DST-PORT' in line and 'ai.test' in line),
            rules.index('DOMAIN-SUFFIX,ai.test,' + target),
        )
        with self.assertRaises(UnblockError):
            self.build(replace(opts, allow_public=False))

    def test_protection_modes_and_exceptions_take_priority(self):
        oid = self.other.key[:16]
        opts = profile.Options(mode='blocked', domains=['a.test'], site_pins={'a.test': oid, 'b.test': oid})
        rules = self.build(opts)['rules']
        self.assertLess(rules.index('DOMAIN-SUFFIX,a.test,REJECT'), rules.index('RULE-SET,tunnel-domains,Open'))
        self.assertFalse(any('b.test' in line for line in rules))
        opts = replace(opts, mode='except', direct_domains=['b.test'])
        self.assertFalse(any('b.test' in line for line in self.build(opts)['rules']))
        pair = [self.main.key, self.other.key]
        for stronger in (dict(chain=pair), dict(pairs=[':'.join(pair)]), dict(strategy='manual')):
            locked = replace(opts, **stronger)
            self.assertEqual(self.build(locked), self.build(replace(locked, site_pins={})))

    def test_country_and_pin_must_agree_even_across_parent_domains(self):
        ident = self.other.key[:16]
        for country, pin in [('a.test', 'a.test'), ('a.test', 'b.a.test'), ('b.a.test', 'a.test')]:
            site = max((country, pin), key=len)
            base = profile.Options(site_countries={country: 'DE'}, site_pins={pin: ident},
                                   pin_exits=(f'{ident}>!{self.other.key}',))
            for exit_key in ('', self.main.key, '!' + self.other.key):
                with self.subTest(country=country, pin=pin, exit_key=exit_key):
                    opts = replace(base, country_exits=('DE>' + exit_key,) if exit_key else ())
                    allowed = exit_key == '!' + self.other.key
                    rules = self.build(opts)['rules']
                    target = 'From-DE' if allowed else 'REJECT'
                    self.assertEqual(next(row for row in rules if row.startswith('DOMAIN-SUFFIX,')),
                                     f'DOMAIN-SUFFIX,{site},{target}')
                    rules = profile_singbox.build([self.main, self.other], opts).config['route']['rules']
                    rule = next(row for row in rules if row.get('domain_suffix') in ([country], [pin]))
                    self.assertEqual(rule['domain_suffix'], [site])
                    self.assertEqual(rule.get('outbound') or rule.get('action'), 'From-DE' if allowed else 'reject')

    def test_validation_rejects_hostile_pin_inputs(self):
        oid = self.other.key[:16]
        mid = self.main.key[:16]
        for bad in (
                [], {'a.test': 1}, {'a.test': 'nothex'}, {'a.test': oid.upper()},
                {'a.test,REJECT': oid}, {'localhost': oid}, {'a.local': oid}, {'127.0.0.1': oid},
                {'a.test\n': oid}, {'a' * 254: oid}, {'a.test': oid, 'A.TEST': mid},
                {f'{i}.test': oid for i in range(21)}):
            with self.subTest(bad=bad), self.assertRaises(UnblockError):
                profile.Options(site_pins=bad)
        for bad in (
                [f'{oid}>fake'],
                [f'{oid}>{self.main.key}'],  # id/key mismatch
                [f'{oid}>{self.other.key}', f'{oid}>!{self.other.key}'],  # duplicate
                [f'{mid}>{self.main.key}'],  # id not in site_pins
        ):
            with self.subTest(bad=bad), self.assertRaises(UnblockError):
                profile.Options(site_pins={'a.test': oid}, pin_exits=bad)

    def test_singbox_mirrors_pin_and_rejects_when_missing(self):
        oid = self.other.key[:16]
        opts = profile.Options(
            site_pins={'a.test': oid, 'b.test': self.main.key[:16]},
            pin_exits=(f'{oid}>!{self.other.key}',),
        )
        config = profile_singbox.build([self.main, self.other], opts).config
        self.assertIn({'domain_suffix': ['a.test'], 'outbound': f'Pin-{oid}'}, config['route']['rules'])
        self.assertIn({'domain_suffix': ['b.test'], 'action': 'reject'}, config['route']['rules'])
        self.assertNotIn('two', config['outbounds'][0]['outbounds'])
        missing = profile_singbox.build([self.main], opts).config
        self.assertIn({'domain_suffix': ['a.test'], 'action': 'reject'}, missing['route']['rules'])

    def test_guests_enable_udp_by_default_for_udp_capable_nodes(self):
        guest_ss = Node.build(dict(type='ss', server='198.51.100.10', port=8388,
                                   cipher='aes-128-gcm', password='secret'), 'guest-ss')
        guest_http = Node.build(dict(type='http', server='198.51.100.11', port=8080), 'guest-http')
        login_ss = 'guestlogin01'
        login_http = 'guestlogin02'
        opts = profile.Options(guests=(f'{login_ss}>!{guest_ss.key}', f'{login_http}>!{guest_http.key}'))
        doc = profile.build([self.main, guest_ss, guest_http], opts, mixed_port=1234)
        by_name = {item['name']: item for item in doc['proxies']}
        self.assertTrue(by_name['Guest-0-0'].get('udp'))
        self.assertNotIn('udp', by_name['Guest-1-0'])


class Socks5StunTests(unittest.TestCase):
    def test_no_auth_and_domain_atyp_framing(self):
        with FakeSocks5UdpServer(auth=None, send_junk_before=True) as srv:
            res = fit_more.socks5_stun(srv.port, (('stun.cloudflare.com', 3478),), timeout=2.0)
            self.assertIsNotNone(res)
            self.assertTrue(res['ok'])
            self.assertEqual(res['ports'], [3478])
            self.assertGreaterEqual(res['delay_ms'], 1)
            self.assertEqual(srv.seen_headers[0][3], 3)  # ATYP=3 domain framing
            self.assertEqual(srv.seen_auth[0], b'\x00')

    def test_authenticated_guest_login_and_ipv4_framing(self):
        with FakeSocks5UdpServer(auth=('guest1', 'secret1')) as srv:
            res = fit_more.socks5_stun(srv.port, (('1.1.1.1', 3478),), login=('guest1', 'secret1'), timeout=2.0)
            self.assertIsNotNone(res)
            self.assertTrue(res['ok'])
            self.assertEqual(srv.seen_headers[0][3], 1)  # ATYP=1 IPv4 literal
            self.assertEqual(srv.seen_auth[0], b'\x02')  # Never offers no-auth when login is given

    def test_auth_mismatch_fails_closed(self):
        with FakeSocks5UdpServer(auth=('guest1', 'secret1')) as srv:
            res = fit_more.socks5_stun(srv.port, (('stun.cloudflare.com', 3478),), login=('guest1', 'wrong'), timeout=1.0)
            self.assertIsNone(res)

    def test_silent_udp_returns_ok_false_and_rejects_private_targets(self):
        with FakeSocks5UdpServer(echo=False) as srv:
            res = fit_more.socks5_stun(srv.port, (('127.0.0.1', 3478), ('stun.cloudflare.com', 3478)), timeout=0.4, rounds=1)
            self.assertIsNotNone(res)
            self.assertFalse(res['ok'])
            self.assertEqual(res['sent'], 1)
            self.assertEqual(res['got'], 0)
            self.assertEqual(srv.seen_headers[0][3], 3)  # Loopback target was skipped


class CallsCheckTests(ladder.Case):
    def connected(self, **options):
        self.ok('add', text='\n'.join(link(name, 440 + i) for i, name in enumerate(('A', 'B', 'C'))))
        self.opens.update('ABC')
        self.assertEqual(self.start(**options)['result'], dict(way='own'))
        session = self.sessions[-1]
        self.first = session.now
        self.others = [node for node in session.nodes if node != self.first]
        self.udp_by_login = {}
        self.sig_by_login = {}
        self.visited = []

        def beside(ways, ask, lines=None):
            self.assertTrue(all(len(way) == 1 for way in ways))
            return ask([(way, session.port, way[0].name, 'guest') for way in ways])

        def fake_stun(port, targets, *, login=None, timeout=3.0, **_):
            who = login[0] if login else session.now.name
            self.visited.append(('stun', who))
            val = self.udp_by_login.get(who, (True, 45))
            if val is None:
                return None
            ok, ms = val
            return dict(ok=ok, delay_ms=ms if ok else None, ports=[3478] if ok else [], sent=1, got=int(ok))

        async def fake_signal(network, targets, timeout):
            who = network
            self.visited.append(('sig', who))
            return self.sig_by_login.get(who, (True, None))

        async def fake_ask(network, names, seconds):
            return dict.fromkeys(names, None)

        session.beside = beside
        self.enterContext(mock.patch.object(fit, '_Through', lambda port, login=None: login[0] if login else session.now.name))
        self.enterContext(mock.patch.object(fit, '_ask', fake_ask))
        self.enterContext(mock.patch.object(fit_more, 'socks5_stun', fake_stun))
        self.enterContext(mock.patch.object(fit_more, '_probe_signal', fake_signal))
        self.service.sites.direct = mock.Mock(side_effect=AssertionError('direct'))
        return session

    def test_passing_server_reports_ok_without_switching(self):
        session = self.connected()
        apps = self.ok('calls.apps')
        self.assertEqual([item['id'] for item in apps['services']], ['telegram', 'whatsapp', 'discord', 'zoom'])
        result = self.job('calls.check', app='all')['result']
        self.assertTrue(result['ok'])
        self.assertFalse(result['changed'])
        self.assertIsNone(result['suggested'])
        self.assertEqual(result['scope'], 'transport_and_signaling')
        self.assertTrue(result['needs_device'])
        self.assertEqual(session.now, self.first)
        self.service.sites.direct.assert_not_called()

    def test_failing_server_offers_another_and_switches_only_when_requested(self):
        session = self.connected(hide_address=True, must_open=['mail.test'])
        bad, good = self.others
        self.udp_by_login[self.first.name] = (False, None)
        self.udp_by_login[bad.name] = (False, None)
        self.udp_by_login[good.name] = (True, 22)

        offer = self.job('calls.check', app='telegram')['result']
        self.assertFalse(offer['ok'])
        self.assertFalse(offer['changed'])
        self.assertIsNone(offer['code'])
        self.assertEqual(offer['suggested'], dict(id=good.key[:16], name=good.name, udp_ms=22))
        self.assertEqual(session.now, self.first)

        switched = self.job('calls.check', app='discord', switch=True)['result']
        self.assertTrue(switched['ok'])
        self.assertTrue(switched['changed'])
        self.assertEqual(switched['current'], good.key[:16])
        self.assertEqual(session.now, good)
        self.assertTrue(self.view()['address_hidden'])
        self.service.sites.direct.assert_not_called()

    def test_protection_and_invalid_app_and_unknown_exit(self):
        self.assertEqual(self.job('calls.check', app='telegram')['code'], 'not_running')
        session = self.connected(hide_address=True)
        self.assertEqual(self.job('calls.check', app='unknown_app')['code'], 'unknown_service')

        self.udp_by_login[self.first.name] = (False, None)
        self.service.exits._seen = {
            k: v for k, v in self.service.exits._seen.items() if k[1] == self.first.key
        }
        for node in self.others:
            self.exits[node.name] = None
        self.assertEqual(self.job('calls.check', app='whatsapp', switch=True)['code'], 'address_unknown')
        self.assertEqual(session.now, self.first)

        async def noop(*_):
            pass

        with (mock.patch.object(self.service.connection, 'follow', noop),
              mock.patch.object(self.service.connection, 'tick', noop),
              mock.patch.object(self.service.auto, 'tick', lambda: None),
              mock.patch.dict(self.service.connection.settings, dict(chain=['a', 'b']))):
            self.assertEqual(self.job('calls.check', app='zoom', switch=True)['code'], 'shield_on')
            res = self.job('calls.check', app='zoom', switch=False)['result']
            self.assertEqual((res['ok'], res['suggested'], res['code']), (False, None, 'shield_on'))


class MediaCheckTests(ladder.Case):
    def test_clean_and_row_expand_capcut_and_video(self):
        self.assertEqual(sites.clean(['capcut']), ['www.capcut.com'])
        self.assertEqual(
            sites.clean(['video']),
            ['www.youtube.com', 'www.netflix.com', 'www.disneyplus.com', 'www.primevideo.com', 'www.twitch.tv'],
        )
        self.assertEqual(sites.row('www.capcut.com', True, None)['service'], 'capcut')
        self.assertEqual(sites.row('www.netflix.com', False, 'site_country')['service'], 'netflix')

    def test_capcut_and_video_verdicts_and_private_redirect_block(self):
        capcut = fit_more.media_service('capcut.com')
        youtube = fit_more.media_service('youtube.com')
        netflix = fit_more.media_service('netflix.com')
        cases = [
            (capcut, _make_visit(200, b'Templates', pattern=capcut.pattern().search('Templates') and None), None),
            (capcut, _make_visit(302, b'', 'https://www.capcut.com/unavailable', pattern=capcut.pattern()), 'site_country'),
            (capcut, _make_visit(200, b'CapCut is not available in your region', pattern=capcut.pattern()), 'site_country'),
            (capcut, _make_visit(403, b'Access denied', pattern=capcut.pattern()), 'site_refused'),
            (capcut, _make_visit(404, b'Not found', pattern=capcut.pattern()), 'site_refused'),
            (youtube, _make_visit(200, b"Sign in to confirm you're not a bot", pattern=youtube.pattern()), 'site_captcha'),
            (netflix, _make_visit(200, b'You seem to be using a VPN or proxy', pattern=netflix.pattern()), 'site_refused'),
            (netflix, _make_visit(403, b'Netflix is not available in your country', pattern=netflix.pattern()), 'site_country'),
            (netflix, _make_visit(404, b'Missing title', pattern=netflix.pattern()), 'site_refused'),
        ]
        for spec, visit, expected in cases:
            with self.subTest(service=spec.id, status=visit.http.status, expected=expected):
                class FakeNet:
                    async def visit(self, host, port, name, *, timeout, ask=None):
                        return visit
                self.assertEqual(asyncio.run(fit_more.check_media(FakeNet(), spec, 1.0)), expected)

        # Redirect to loopback/private host must not be followed.
        seen_hosts = []

        class RedirectNet:
            async def visit(self, host, port, name, *, timeout, ask=None):
                seen_hosts.append(host)
                return _make_visit(302, b'', 'https://127.0.0.1/secret', pattern=capcut.pattern())

        self.assertEqual(asyncio.run(fit_more.check_media(RedirectNet(), capcut, 1.0)), 'site_unreachable')
        self.assertEqual(seen_hosts, ['www.capcut.com'])

    def test_media_check_job_sanitizes_url_and_requires_consent_when_hidden(self):
        self.ok('save_options', hide_address=True)
        self.assertEqual(self.job('media.check', targets=['capcut'])['code'], 'shows_address')
        for bad_url in ('http://www.netflix.com/title/1', 'https://127.0.0.1/a',
                        'https://user:pass@www.netflix.com/title/1', 'https://www.netflix.com:8443/title/1'):
            with self.subTest(bad_url=bad_url):
                self.assertEqual(self.job('media.check', targets=[bad_url], agree=True)['code'], 'invalid_domain')

        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        self.assertEqual(self.start()['result'], dict(way='own'))
        seen_paths = []

        class FakeNet:
            async def visit(self, host, port, name, *, timeout, ask=None):
                seen_paths.append((host, ask.path))
                return _make_visit(200, b'ok', pattern=ask.find)

        self.service.sites.network = lambda port, login=None: FakeNet()
        with mock.patch.object(sites, 'exit_country', return_value='NL'):
            res = self.job('media.check', targets=['capcut', 'https://www.netflix.com/title/70143836?token=secret'])['result']
        self.assertTrue(res['through'])
        self.assertEqual(res['country'], 'NL')
        self.assertEqual(len(res['checks']), 2)
        self.assertEqual(res['checks'][0], dict(site='www.capcut.com', ok=True, code=None, part='/templates', service='capcut'))
        self.assertEqual(res['checks'][1], dict(site='www.netflix.com', ok=True, code=None, part='/title/70143836', service='netflix'))
        self.assertNotIn('secret', str(res))
        self.assertIn(('www.netflix.com', '/title/70143836?token=secret'), seen_paths)

    def test_retry_switches_for_capcut_templates(self):
        self.ok('add', text='\n'.join(link(name, 440 + i) for i, name in enumerate(('A', 'B'))))
        self.opens.update('AB')
        self.assertEqual(self.start()['result'], dict(way='own'))
        session = self.sessions[-1]
        first = session.now
        other = next(node for node in session.nodes if node != first)

        def beside(ways, ask, lines=None):
            return ask([(way, session.port, way[0].name, 'guest') for way in ways])

        async def fake_visits(network, names, timeout, found=None):
            who = network
            return {name: ('site_country' if who == first.name and name == 'www.capcut.com' else None) for name in names}

        session.beside = beside
        self.enterContext(mock.patch.object(fit, '_Through', lambda port, login=None: login[0] if login else first.name))
        self.enterContext(mock.patch.object(sites, 'visits', fake_visits))
        res = self.job('sites.retry', site='capcut')['result']
        self.assertTrue(res['changed'])
        self.assertEqual(res['before'], 'site_country')
        self.assertEqual(res['current'], other.key[:16])
        self.assertEqual(session.now, other)


class ServicePinTests(ladder.Case):
    def setUp(self):
        super().setUp()
        self.ok('add', text='\n'.join(link(name, 440 + i) for i, name in enumerate(('A', 'B'))))
        self.opens.update('AB')
        self.a = next(e.node for e, _ in self.service.entries() if e.node.name == 'A')
        self.b = next(e.node for e, _ in self.service.entries() if e.node.name == 'B')

    def test_retry_cannot_send_a_pinned_service_through_a_guest(self):
        self.assertEqual(self.start()['result'], dict(way='own'))
        self.ok('site.pin', site='a.test', id=self.b.key[:16])
        with mock.patch.object(fit, '_ask', return_value={'www.a.test': 'site_unreachable'}), \
                mock.patch.object(fit, '_beside', return_value=[]) as attempt:
            row = self.job('sites.retry', site='www.a.test')
        attempt.assert_not_called()
        self.assertEqual(row['code'], 'shield_on')

    def test_off_by_default_and_corrupt_data_ignored(self):
        self.assertEqual(self.ok('state')['pins'], dict(enabled=False, paused=None, items=[], waiting=[]))
        self.service.private.set(site_pins=['bad'], options={'tell_lost': False})
        self.assertEqual(self.service.pins.saved(), {})
        self.assertFalse(self.service.options()['tell_lost'])

    def test_pin_ai_service_waits_on_reject_when_server_dies_and_recovers(self):
        self.assertEqual(self.start()['result'], dict(way='own'))
        session = self.sessions[-1]
        self.ok('site.pin', site='chatgpt', id=self.b.key[:16])
        self.assertIn('chatgpt.com', session.options.site_pins)
        self.assertIn(f'{self.b.key[:16]}>{self.b.key}', session.options.pin_exits)

        # Simulate B dying: site stays pinned on REJECT, never switches to A silently.
        self.opens.discard('B')
        session.test = lambda names=None: [
            mock.Mock(node=n, code='timeout' if n.key == self.b.key else None, delay=50)
            for n in session.nodes if names is None or n.key[:16] in names
        ]
        with mock.patch.object(self.service.connection, 'health', return_value={
            self.a.key[:16]: dict(code=None, delay=20),
            self.b.key[:16]: dict(code='timeout', delay=None),
        }):
            self.service.loop.run(self.service.pins.tick(), 5)
        pins_view = self.ok('site.pins')
        self.assertEqual(len(pins_view['waiting']), 1)
        self.assertEqual(pins_view['waiting'][0]['site'], 'chatgpt.com')
        self.assertEqual(pins_view['waiting'][0]['server'], self.b.key[:16])
        self.assertEqual(pins_view['waiting'][0]['choices'], ['wait', 'switch', 'unpin'])
        # Site remains in site_pins, while B is removed from pin_exits => REJECT in profile.py.
        self.assertIn('chatgpt.com', session.options.site_pins)
        self.assertEqual(session.options.pin_exits, ())
        doc = profile.build(session.nodes, session.options, mixed_port=1234)
        self.assertIn('DOMAIN-SUFFIX,chatgpt.com,REJECT', doc['rules'])
        self.assertTrue(any(ev['code'] == 'node_unavailable' and ev.get('site') == 'chatgpt.com'
                            for ev in self.ok('state')['events']))

        # Explicit 'wait' keeps it pinned on REJECT.
        waited = self.ok('site.pin.answer', site='chatgpt.com', choice='wait')
        self.assertTrue(waited['waiting'][0]['waiting'])
        self.assertEqual(self.service.pins.saved()['chatgpt.com'], self.b.key[:16])

        # Recovery restores pin_exits and clears waiting.
        self.opens.add('B')
        with mock.patch.object(self.service.connection, 'health', return_value={
            self.a.key[:16]: dict(code=None, delay=20),
            self.b.key[:16]: dict(code=None, delay=30),
        }):
            self.service.loop.run(self.service.pins.tick(), 5)
        self.assertEqual(self.ok('site.pins')['waiting'], [])
        self.assertIn(f'{self.b.key[:16]}>{self.b.key}', session.options.pin_exits)

    def test_switch_and_unpin_and_protection_pause(self):
        self.assertEqual(self.start()['result'], dict(way='own'))
        session = self.sessions[-1]
        self.ok('site.pin', site='claude', id=self.b.key[:16])
        self.assertIn('claude.ai', self.service.pins.saved())

        # Explicit switch moves pin to A.
        self.ok('site.pin.answer', site='claude.ai', choice='switch', id=self.a.key[:16])
        self.assertEqual(self.service.pins.saved()['claude.ai'], self.a.key[:16])
        self.assertIn(f'{self.a.key[:16]}>{self.a.key}', session.options.pin_exits)

        # Unpin removes pin cleanly.
        self.ok('site.unpin', site='claude.ai')
        self.assertFalse(self.ok('site.pins')['enabled'])
        self.assertEqual(session.options.site_pins, {})
        self.assertEqual(session.options.pin_exits, ())

        # Protection modes pause pins without weakening protection.
        self.ok('site.pin', site='chatgpt', id=self.a.key[:16])
        self.assertEqual(self.service.pins.paused_reason(dict(shield='two')), 'shield_on')
        self.assertEqual(self.service.pins.paused_reason(dict(chain=['x', 'y'])), 'shield_on')
        self.assertEqual(self.service.pins.paused_reason(dict(strategy='manual')), 'manual')
        self.assertEqual(self.service.pins.options(dict(shield='two'), [self.a]), {})

    def test_a_server_chosen_for_everything_pauses_the_pins_and_says_so(self):
        """The engine refuses each site with an exit of its own then. So the site would be closed without a word."""
        self.start()
        session = self.sessions[-1]
        self.ok('site.pin', site='shop.example', id=self.b.key[:16])
        self.assertEqual(self.ok('site.pins')['items'][0]['state'], 'active')
        self.ok('select', id=self.a.key[:16])
        until(lambda: session.chosen == self.a.key[:16])
        until(lambda: (session.options.site_pins, session.options.pin_exits) == ({}, ()))
        shown = self.ok('site.pins')
        self.assertEqual((shown['paused'], shown['items'][0]['state'], shown['waiting']), ('manual', 'paused', []))
        self.ok('select', id='auto')
        until(lambda: session.options.site_pins == {'shop.example': self.b.key[:16]})
        self.assertEqual(session.options.pin_exits, (f'{self.b.key[:16]}>{self.b.key}',))
        self.assertEqual(self.ok('site.pins')['items'][0]['state'], 'active')
        changes = session.log.count('change')
        time.sleep(.3)
        self.assertEqual(session.log.count('change'), changes, 'the engine is told again and again')

    def test_a_program_on_this_computer_is_no_server_for_a_site(self):
        """The engine makes no exit for it, and the site would stay closed while the window says that the pin works."""
        self.start()
        self.ok('add', text=link('Helper', 9050, host='127.0.0.1'))
        helper = next(row['id'] for row in self.ok('state')['nodes'] if row['name'] == 'Helper')
        self.assertEqual(self.act('site.pin', site='shop.example', id=helper)['code'], 'local_server')
        self.assertEqual(self.ok('site.pins')['items'], [])
        self.ok('site.pin', site='shop.example', id=self.b.key[:16])
        self.assertEqual(self.act('site.pin.answer', site='shop.example', choice='switch', id=helper)['code'], 'local_server')
        self.assertEqual(self.service.pins.saved(), {'shop.example': self.b.key[:16]})


class FitMoreCliTests(unittest.TestCase):
    def test_calls_media_pin_cli_text_and_json(self):
        class FakeClient:
            def __init__(self, args):
                self.json = args.json

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def job(self, name, **kw):
                if name == 'calls.check':
                    return dict(
                        ok=False, changed=False,
                        suggested=dict(id='bbb', name='Server B', udp_ms=25),
                        apps=[dict(app='telegram', name='Telegram', ok=False, udp_ms=None, code='udp_blocked')],
                    )
                if name == 'media.check':
                    return dict(
                        through=True, country='NL',
                        checks=[dict(site='www.capcut.com', ok=True, code=None, part='/templates', service='capcut')],
                    )
                raise AssertionError(name)

            def act(self, name, **kw):
                if name in ('site.pins', 'site.pin', 'site.unpin', 'site.pin.answer'):
                    return dict(enabled=True, paused=None, waiting=[], items=[
                        dict(site='chatgpt.com', server='aaa', name='Server A', state='active', reason=None),
                    ])
                raise AssertionError(name)

            def show(self, result, *lines):
                if self.json:
                    print(json.dumps({**result, 'ok': result.get('ok', True)}))
                else:
                    for line in lines:
                        print(line)

        with mock.patch.object(cli, 'Client', FakeClient):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main(['calls', 'telegram']), 0)
            self.assertIn('Telegram', out.getvalue())
            self.assertIn('--switch', out.getvalue())

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main(['calls', 'all', '--switch', '--json']), 0)
            self.assertEqual(json.loads(out.getvalue())['suggested']['id'], 'bbb')

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main(['media', 'capcut']), 0)
            self.assertIn('www.capcut.com/templates', out.getvalue())

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main(['pin', 'chatgpt', '--server', 'aaa']), 0)
            self.assertIn('chatgpt.com -> Server A', out.getvalue())

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli.main(['pin', 'chatgpt', '--answer', 'wait', '--json']), 0)
            self.assertTrue(json.loads(out.getvalue())['enabled'])

            err = io.StringIO()
            with redirect_stderr(err):
                with self.assertRaises(SystemExit) as ctx:
                    cli.main(['retry'])
            self.assertEqual(ctx.exception.code, 2)
