"""Network diagnosis: the reasoning on scripted probes, the probes on local sockets.

The live QUIC test needs an installed Mihomo core: set PROXY_WORKBENCH_TEST_CORE_DATA
to its data folder. Without the variable it is skipped. Only 127.0.0.1 is contacted.
"""
import asyncio
import base64
from collections import Counter
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import gc
import ipaddress
import json
import logging
import os
from pathlib import Path
from random import Random
import socket
import ssl
import struct
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock
import warnings

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from proxy_workbench.unblock.diagnosis import diagnose as d, diagnose_net as net
from proxy_workbench.unblock.diagnosis.diagnose_net import DNS, HTTP, Certificate, Visit
from proxy_workbench.unblock.nodes.model import Node, UnblockError


HOST = 'site.example.org'
A, B, STUB = '104.20.1.1', '104.20.1.2', '95.167.13.50'
OPEN = Visit('ok', 'ok', HTTP(200, 50000, 'sample'))
CUT = Visit('ok', 'reset')
PLAIN = Visit('ok', None, HTTP(301, 600))
PAGE = Visit('ok', None, HTTP(302, 500, block_page=True))
DEAD = Visit('timeout')


def run(operation):
    return asyncio.run(operation)


class QuestionTests(unittest.TestCase):
    """How a site is asked. Wikipedia tells nameless programs and the cipher list of a Linux distribution apart."""

    def test_the_same_list_of_ciphers_on_every_system(self):
        names = [row['name'] for row in net._context('system').get_ciphers()]
        # Python's own list, 17 with those of TLS 1.3. The one of Ubuntu has 60.
        self.assertEqual(len(names), 17, names)
        self.assertFalse([name for name in names if 'CCM' in name or name.endswith('-SHA') or 'RSA-AES' in name and 'DHE' not in name], names)

    def test_wikipedia_is_told_who_asks_and_no_other_site(self):
        self.assertIn(b'User-Agent: ProxyWorkbench (https://github.com/', net._request('GET', 'www.wikipedia.org'))
        for site in ('www.youtube.com', 'wikipedia.org.example', 'bank.example'):
            self.assertIn(b'User-Agent: Mozilla/5.0\r\n', net._request('GET', site))


class Fake(net.Network):
    """Scripted answers. A list is consumed one item per call and its last item repeats."""

    def __init__(self, visits=(), *, system=DNS('ok', (A,)), doh=DNS('ok', (A,)), certificates=(), quic=(),
                 names=()):
        self.visits, self.certificates, self.udp = dict(visits), dict(certificates), dict(quic)
        self.names = {HOST: system, d.NEUTRAL: DNS('ok', ('104.20.9.9',)), **dict(names)}
        self.answers = doh if isinstance(doh, dict) else {'1.1.1.1': doh, '8.8.8.8': doh}
        self.opened = Counter()
        self.sent = []
        self.routes = 4

    def _route(self, ip):
        return (6 if ':' in ip else 4) == self.routes

    def _next(self, table, key, default):
        value = table.get(key, default)
        if isinstance(value, list):
            return value.pop(0) if len(value) > 1 else value[0]
        return value

    async def system_dns(self, host, *, timeout):
        return self._next(self.names, host, DNS('not_found'))

    async def doh(self, host, resolver, *, timeout):
        self.opened['tcp'] += 1
        return self.answers[resolver]

    async def visit(self, ip, port, name, *, secure=True, fetch=True, trust='public', timeout):
        self.opened['tcp'] += 1
        self.sent.append((ip, port, name))
        key = (ip, port, name) if trust == 'public' else (ip, port, name, trust)
        return self._next(self.visits, key, DEAD)

    async def certificate(self, ip, port, name, *, timeout):
        self.opened['tcp'] += 1
        return self.certificates.get(name)

    async def quic(self, ip, port=443, name=None, *, timeout):
        self.opened['udp'] += 1
        return self.udp.get((ip, name), 'answered')

    def diagnose(self, host=HOST, **options):
        report = run(d.diagnose(host, network=self, **options))
        total = sum(self.opened.values())
        assert total <= d.MAX_CONNECTIONS, f'{total} connections'
        json.dumps(report.public())
        return report


def verdict(report):
    return report.code, report.confidence, report.also


class Dns(unittest.TestCase):
    def test_open_site(self):
        fake = Fake({(A, 443, HOST): OPEN})
        report = fake.diagnose()
        self.assertEqual((verdict(report), report.udp), (('ok', 'high', ()), 'open'))
        # Agreeing resolvers need one visit, and QUIC is not judged when the site never offered it.
        self.assertEqual(fake.opened, {'tcp': 3, 'udp': 2})

    def test_substituted_answers(self):
        for system, probe in ((DNS('ok', ('10.10.34.35',)), 'system_dns'), (DNS('ok', ('127.0.0.1',)), 'system_dns'),
                              (DNS('not_found'), 'system_dns'), (DNS('dns_error'), 'system_dns')):
            with self.subTest(system):
                fake = Fake({(A, 443, HOST): OPEN}, system=system)
                report = fake.diagnose()
                self.assertEqual(verdict(report), ('dns_poisoned', 'high', ()))
                self.assertTrue(report.saw(probe, system.outcome))
                self.assertEqual({ip for ip, _, _ in fake.sent}, {A})       # a substitute is never contacted

    def test_a_resolver_that_fails_for_every_name_is_not_called_poisoned_with_certainty(self):
        fake = Fake({(A, 443, HOST): OPEN}, system=DNS('timeout'), names={d.NEUTRAL: DNS('timeout')})
        self.assertEqual(verdict(fake.diagnose()), ('dns_poisoned', 'low', ()))

    def test_one_lost_answer_is_asked_again(self):
        fake = Fake({(A, 443, HOST): OPEN}, system=[DNS('timeout'), DNS('ok', (A,))])
        report = fake.diagnose()
        self.assertEqual(verdict(report), ('ok', 'high', ()))
        self.assertTrue(report.saw('system_dns', 'timeout') and report.saw('system_dns_repeat', 'ok'))
        twice = Fake({(A, 443, HOST): OPEN}, system=DNS('timeout'))
        self.assertEqual(verdict(twice.diagnose()), ('dns_poisoned', 'high', ()))

    def test_known_substitute_is_recognized_when_encrypted_dns_is_blocked(self):
        github = {('140.82.121.3', 443, 'github.com'): Visit('ok', 'ok')}
        for addresses in (('10.10.34.35',), ('d0::11', '10.10.34.34'),
                          ('0.0.0.0',), ('::',), ('127.0.0.1',), ('::1',), ('127.0.0.2',)):
            fake = Fake(github, system=DNS('ok', addresses), doh=DNS('timeout'), names=Isolation.NAMES)
            report = fake.diagnose()
            self.assertEqual(verdict(report), ('dns_poisoned', 'medium', ()))
            self.assertFalse({ip for ip, _, _ in fake.sent} & set(addresses))
            # The public encrypted resolvers did not answer, so they are not the first thing to try.
            advice = d.advise(report, has_nodes=True, has_own_server=True, has_domain=True)
            self.assertEqual([item.action for item in advice], ['use_node', 'encrypted_dns'])
        private = Fake(github, system=DNS('ok', ('10.0.0.5',)), doh=DNS('timeout'), names=Isolation.NAMES)
        self.assertEqual(verdict(private.diagnose()), ('unknown', 'low', ()))        # may be an office service
        self.assertEqual(Fake().diagnose('10.10.34.35').code, 'unknown')

    def test_a_name_that_does_not_exist_is_not_blocked(self):
        for outcome in ('nxdomain', 'no_data'):
            fake = Fake(system=DNS('ok', (STUB,)), doh=DNS(outcome))        # the provider answers for any name
            report = fake.diagnose()
            self.assertEqual(verdict(report), ('unknown', 'low', ()))
            self.assertEqual(d.advise(report, has_nodes=True, has_own_server=True, has_domain=True), ())

    def test_different_public_answers_are_judged_by_what_they_serve(self):
        system = DNS('ok', (STUB,))
        both = Fake({(A, 443, HOST): OPEN, (STUB, 443, HOST): OPEN}, system=system)
        self.assertEqual(verdict(both.diagnose()), ('ok', 'high', ()))      # an ordinary CDN
        stub = Fake({(A, 443, HOST): OPEN, (STUB, 443, HOST): Visit('ok', 'mismatch')}, system=system)
        self.assertEqual(verdict(stub.diagnose()), ('dns_poisoned', 'high', ()))
        silent = Fake({(A, 443, HOST): OPEN}, system=system)        # or one blocked address of a CDN
        self.assertEqual(verdict(silent.diagnose()), ('dns_poisoned', 'medium', ()))
        dead = Fake(system=system)
        self.assertEqual(verdict(dead.diagnose()), ('ip_blocked', 'medium', ()))        # nothing proves poisoning
        page = Fake({(STUB, 80, HOST): PAGE}, system=system)
        self.assertEqual(verdict(page.diagnose()), ('ip_blocked', 'medium', ('dns_poisoned',)))

    def test_poisoning_does_not_hide_a_deeper_block(self):
        fake = Fake({(A, 443, HOST): CUT, (A, 443, d.NEUTRAL): Visit('ok', 'mismatch'), (A, 80, HOST): PLAIN},
                    system=DNS('ok', ('0.0.0.0',)))
        report = fake.diagnose()
        self.assertEqual(verdict(report), ('sni_blocked', 'high', ('dns_poisoned',)))
        actions = [item.action for item in d.advise(report, has_nodes=True, has_own_server=False, has_domain=False)]
        self.assertEqual(actions[:3], ['encrypted_dns', 'desync', 'use_node'])

    def test_unknown_name_local_service_and_local_vpn(self):
        missing = Fake(system=DNS('not_found'), doh=DNS('nxdomain')).diagnose()
        self.assertEqual(verdict(missing), ('unknown', 'low', ()))
        self.assertEqual(d.advise(missing, has_nodes=True, has_own_server=True, has_domain=True), ())
        local = Fake(system=DNS('ok', ('192.168.1.10',)), doh=DNS('nxdomain'))
        self.assertEqual(verdict(local.diagnose()), ('unknown', 'low', ()))
        self.assertEqual(len(local.sent), 1)
        tunnel = Fake({('198.18.0.7', 443, HOST): OPEN}, system=DNS('ok', ('198.18.0.7',))).diagnose()
        self.assertEqual((verdict(tunnel), tunnel.via_tunnel), (('ok', 'high', ()), True))
        for ip in ('198.18.0.7', 'fdfe:dcba:9876::7', 'fc00::7'):       # Mihomo, our own IPv6 range, sing-box
            closed = Fake({(ip, 443, HOST): CUT, (ip, 443, d.NEUTRAL): CUT}, system=DNS('ok', (ip,))).diagnose()
            self.assertEqual((verdict(closed), closed.via_tunnel), (('ip_blocked', 'low', ()), True))
            named = Fake({(ip, 443, HOST): CUT, (ip, 443, d.NEUTRAL): Visit('ok', 'ok')}, system=DNS('ok', (ip,)))
            self.assertEqual(verdict(named.diagnose()), ('sni_blocked', 'low', ()))

    def test_one_resolver_is_enough(self):
        fake = Fake({(A, 443, HOST): OPEN}, doh={'1.1.1.1': DNS('timeout'), '8.8.8.8': DNS('ok', (A,))},
                    quic={('8.8.8.8', 'dns.google'): 'silent'})
        report = fake.diagnose()
        self.assertEqual((report.code, report.udp), ('ok', 'filtered'))     # QUIC was asked from the live one


class Blocks(unittest.TestCase):
    def test_name_block_is_told_from_address_block(self):
        for outcome in ('reset', 'timeout', 'not_tls'):
            for neutral in ('mismatch', 'ok', 'alert'):
                fake = Fake({(A, 443, HOST): Visit('ok', outcome), (A, 443, d.NEUTRAL): Visit('ok', neutral),
                             (A, 80, HOST): PLAIN})
                self.assertEqual(verdict(fake.diagnose()), ('sni_blocked', 'high', ()))
        silent = Fake({(A, 443, HOST): Visit('ok', 'timeout'), (A, 443, d.NEUTRAL): Visit('ok', 'timeout')})
        self.assertEqual(verdict(silent.diagnose()), ('ip_blocked', 'medium', ()))

    def test_one_broken_handshake_proves_nothing(self):
        fake = Fake({(A, 443, HOST): [CUT, OPEN], (A, 443, d.NEUTRAL): Visit('ok', 'mismatch'), (A, 80, HOST): PLAIN})
        self.assertEqual(verdict(fake.diagnose()), ('unknown', 'low', ()))
        other = Fake({(A, 443, HOST): [CUT, Visit('ok', 'expired')], (A, 443, d.NEUTRAL): Visit('ok', 'mismatch')})
        self.assertEqual(verdict(other.diagnose()), ('unknown', 'low', ()))         # the second time it answered
        refused = Fake({(A, 443, HOST): Visit('ok', 'alert'), (A, 80, HOST): PLAIN})
        self.assertEqual(verdict(refused.diagnose()), ('unknown', 'low', ()))       # the server itself said no

    def test_an_alert_in_reply_to_the_name(self):
        refused, wrong = Visit('ok', 'alert', early=True), Visit('ok', 'mismatch')
        base = {(A, 443, HOST): refused, (A, 443, d.NEUTRAL): wrong, (A, 80, HOST): PLAIN}
        fake = Fake(base)
        report = fake.diagnose()
        self.assertEqual(verdict(report), ('sni_blocked', 'medium', ()))
        self.assertTrue(report.saw('site_neutral_name', 'mismatch') and report.saw('site_repeat', 'alert'))
        self.assertEqual(verdict(Fake({**base, (A, 80, HOST): PAGE}).diagnose()), ('sni_blocked', 'high', ('block_page',)))
        # Nothing confirms that the address belongs to the site, so its server may well not know the name.
        unsure = Fake({**base, ('140.82.121.3', 443, 'github.com'): Visit('ok', 'ok')}, doh=DNS('timeout'),
                      names=Isolation.NAMES)
        self.assertEqual(verdict(unsure.diagnose()), ('sni_blocked', 'low', ()))
        for change in ({(A, 443, d.NEUTRAL): refused},                      # it refuses every name
                       {(A, 443, d.NEUTRAL): CUT}, {(A, 443, d.NEUTRAL): DEAD},     # nothing to compare with
                       {(A, 443, HOST): [refused, OPEN]},                   # one time only
                       {(A, 443, HOST): Visit('ok', 'alert')}):             # after a ServerHello, so from the server
            with self.subTest(change):
                report = Fake({**base, **change}).diagnose()
                self.assertEqual(verdict(report), ('unknown', 'low', ()))
        self.assertNotIn('site_neutral_name', {item.probe for item in report.evidence})     # The last one needs no question.

    def test_lasting_punishment_of_an_address_is_not_an_address_block(self):
        both = DNS('ok', (A, B))
        fake = Fake({(A, 443, HOST): CUT, (A, 443, d.NEUTRAL): DEAD, (B, 443, d.NEUTRAL): Visit('ok', 'mismatch'),
                     (B, 443, HOST): CUT}, system=both, doh=both)
        self.assertEqual(verdict(fake.diagnose()), ('sni_blocked', 'medium', ()))
        self.assertLess(fake.sent.index((B, 443, d.NEUTRAL)), fake.sent.index((B, 443, HOST)))

    def test_punishment_of_the_only_address(self):
        for tcp in ('timeout', 'reset', 'refused'):
            visits = {(A, 443, HOST): CUT, (A, 443, d.NEUTRAL): Visit(tcp)}
            self.assertEqual(verdict(Fake({**visits, (A, 80, HOST): PLAIN}).diagnose()), ('sni_blocked', 'medium', ()))
            self.assertEqual(verdict(Fake(visits).diagnose()), ('sni_blocked', 'low', ()))
        every = Fake({(A, 443, HOST): CUT, (A, 443, d.NEUTRAL): CUT})
        self.assertEqual(verdict(every.diagnose()), ('ip_blocked', 'medium', ()))
        literal = Fake({(A, 443, A): CUT, (A, 443, d.NEUTRAL): DEAD})       # no name was sent there at all
        self.assertEqual(literal.diagnose(A).code, 'ip_blocked')

    def test_address_block(self):
        self.assertEqual(verdict(Fake().diagnose()), ('ip_blocked', 'medium', ()))
        refused = Fake({(A, 443, HOST): Visit('refused'), (A, 80, HOST): Visit('refused')})
        self.assertEqual(verdict(refused.diagnose()), ('ip_blocked', 'low', ()))
        closed = Fake({(A, 443, HOST): Visit('refused'), (A, 80, HOST): PLAIN})
        self.assertEqual(verdict(closed.diagnose()), ('unknown', 'low', ()))        # a site without HTTPS
        rejected = Fake({(A, 443, HOST): Visit('unreachable'), (A, 80, HOST): Visit('unreachable')})
        self.assertEqual(verdict(rejected.diagnose()), ('ip_blocked', 'low', ()))   # a blackhole route on the way
        six = DNS('ok', ('2606:4700::1',))
        no_route = Fake({('2606:4700::1', port, HOST): Visit('unreachable') for port in (80, 443)}, system=six, doh=six)
        self.assertEqual(verdict(no_route.diagnose()), ('unknown', 'low', ()))      # IPv6 is simply absent here
        both = DNS('ok', (A, B))
        second = Fake({(B, 443, HOST): OPEN}, system=both, doh=both)
        self.assertEqual(verdict(second.diagnose()), ('ok', 'medium', ()))

    def test_literal_address(self):
        fake = Fake({(A, 443, A): Visit('ok', 'mismatch')})
        self.assertEqual(verdict(fake.diagnose(A)), ('ok', 'medium', ()))
        self.assertEqual(verdict(Fake().diagnose(A)), ('ip_blocked', 'medium', ()))
        picky = Fake({(A, 443, A): CUT, (A, 443, d.NEUTRAL): Visit('ok', 'mismatch')})
        self.assertEqual(verdict(picky.diagnose(A)), ('ok', 'low', ()))
        self.assertEqual(verdict(Fake().diagnose('192.168.1.1')), ('unknown', 'low', ()))

    def test_name_block_found_on_the_second_address(self):
        both = DNS('ok', (A, B))
        fake = Fake({(B, 443, HOST): CUT, (B, 443, d.NEUTRAL): Visit('ok', 'mismatch')}, system=both, doh=both)
        self.assertEqual(verdict(fake.diagnose()), ('sni_blocked', 'high', ()))

    def test_block_page(self):
        names = {(A, 443, HOST): CUT, (A, 443, d.NEUTRAL): Visit('ok', 'mismatch'), (A, 80, HOST): PAGE}
        self.assertEqual(verdict(Fake(names).diagnose()), ('sni_blocked', 'high', ('block_page',)))
        self.assertEqual(verdict(Fake({(A, 80, HOST): PAGE}).diagnose()), ('block_page', 'high', ()))
        self.assertEqual(verdict(Fake({(A, 80, HOST): PAGE}).diagnose(port=80)), ('block_page', 'high', ()))
        own = Visit('ok', 'ok', HTTP(200, 50000, 'sample', block_page=True))
        # The site proved its name, so a text about blocking is its own page.
        self.assertEqual(verdict(Fake({(A, 443, HOST): own}).diagnose()), ('ok', 'high', ()))

    def test_plain_http_name_block(self):
        cut = Visit('ok', None, HTTP(0, 90, 'reset'))
        fake = Fake({(A, 80, HOST): cut, (A, 80, d.NEUTRAL): PLAIN})
        self.assertEqual(fake.diagnose(port=80).code, 'sni_blocked')

    def test_freeze_after_sixteen_kilobytes(self):
        frozen = Visit('ok', 'ok', HTTP(200, 17000, 'stalled'))
        padded = Visit('ok', 'ok', HTTP(301, 17000, 'stalled', padded=True))
        self.assertEqual(verdict(Fake({(A, 443, HOST): frozen}).diagnose()), ('throttled', 'high', ()))
        self.assertEqual(verdict(Fake({(A, 443, HOST): padded}).diagnose()), ('throttled', 'medium', ()))
        headless = Visit('ok', 'ok', HTTP(0, 17000, 'stalled'))     # frozen inside the first TLS record
        self.assertEqual(verdict(Fake({(A, 443, HOST): headless}).diagnose()), ('throttled', 'high', ()))
        self.assertEqual(verdict(Fake({(A, 443, HOST): [frozen, OPEN]}).diagnose()), ('ok', 'medium', ()))
        whole = Visit('ok', 'ok', HTTP(200, 9000, 'stalled', padded=True))      # only our extra requests hung
        self.assertEqual(verdict(Fake({(A, 443, HOST): whole}).diagnose()), ('ok', 'medium', ()))
        for http in (HTTP(200, 3000, 'stalled'), HTTP(200, 17000, 'slow'), HTTP(0, 90, 'stalled')):
            self.assertEqual(verdict(Fake({(A, 443, HOST): Visit('ok', 'ok', http)}).diagnose()),
                             ('unknown', 'low', ()))

    def test_refusal_of_the_site_is_not_the_network(self):
        for http, expected in ((HTTP(403), ('site_refused', 'medium', ())), (HTTP(451), ('site_refused', 'high', ())),
                               (HTTP(200, captcha=True), ('site_refused', 'medium', ())),
                               (HTTP(429, retry_after=90), ('site_rate_limited', 'high', ())),
                               (HTTP(503), ('unknown', 'low', ())), (HTTP(404), ('ok', 'high', ()))):
            with self.subTest(http):
                report = Fake({(A, 443, HOST): Visit('ok', 'ok', http)}).diagnose()
                self.assertEqual(verdict(report), expected)
                self.assertEqual(report.retry_after, http.retry_after)

    def test_foreign_certificate(self):
        def fake(own, neutral, **options):
            return Fake({(A, 443, HOST): Visit('ok', 'untrusted'), (A, 80, HOST): PLAIN, **options.pop('visits', {})},
                        certificates={HOST: own, d.NEUTRAL: neutral}, **options)

        own = Certificate('CN=Box', 'leaf1', True)
        cases = (
            (fake(own, Certificate('CN=Box', 'leaf2', True)), 'high'),              # forged for any name
            (fake(own, Certificate('CN=Box', 'leaf2', False)), 'low'),              # another site of one owner
            (fake(own, own), 'low'), (fake(None, None), 'low'),
            # A root installed here: a filter, or a site under a national authority that the DoH answers speak for.
            (fake(own, own, visits={(A, 443, HOST, 'system'): Visit('ok', 'ok')}), 'low'),
            (fake(own, own, visits={(A, 443, HOST, 'system'): Visit('ok', 'ok')}, doh=DNS('timeout')), 'medium'),
            (fake(own, own, doh={'1.1.1.1': DNS('untrusted'), '8.8.8.8': DNS('ok', (A,))}), 'high'),
        )
        for network, confidence in cases:
            report = network.diagnose()
            self.assertEqual(verdict(report), ('tls_intercepted', confidence, ()))
        self.assertIn('CN=Box', [item.detail for item in report.evidence if item.probe == 'certificate'])
        everywhere = fake(own, own, doh=DNS('untrusted'))
        self.assertEqual(verdict(everywhere.diagnose()), ('tls_intercepted', 'high', ()))
        stub = fake(own, own, visits={(A, 80, HOST): PAGE})
        self.assertEqual(stub.diagnose().code, 'block_page')
        literal = Fake({(A, 443, A): Visit('ok', 'untrusted')}, doh=DNS('untrusted'))
        self.assertEqual(verdict(literal.diagnose(A)), ('tls_intercepted', 'high', ()))

    def test_quic(self):
        offered = Visit('ok', 'ok', HTTP(200, 50000, 'sample', h3=True))
        control, version, site = ('1.1.1.1', 'one.one.one.one'), ('1.1.1.1', None), (A, HOST)
        for silent, code, confidence, also, udp in (
                ({site}, 'quic_blocked', 'medium', (), 'open'),
                ({site, control}, 'quic_blocked', 'high', (), 'filtered'),
                ({site, control, version}, 'quic_blocked', 'high', (), 'closed'),
                ({control, version}, 'ok', 'high', ('quic_blocked',), 'closed'),
                (set(), 'ok', 'high', (), 'open')):
            with self.subTest(silent):
                report = Fake({(A, 443, HOST): offered}, quic=dict.fromkeys(silent, 'silent')).diagnose()
                self.assertEqual((*verdict(report), report.udp), (code, confidence, also, udp))
        rejected = Fake({(A, 443, HOST): offered}, quic={control: 'refused', version: 'refused'}).diagnose()
        self.assertEqual((verdict(rejected), rejected.udp), (('ok', 'high', ('quic_blocked',)), 'closed'))
        for outcome in ('unreachable', 'error'):
            unclear = Fake({(A, 443, HOST): offered}, quic={control: outcome, version: outcome, site: outcome}).diagnose()
            self.assertEqual((unclear.code, unclear.udp), ('ok', 'unknown'))


class Redirects(unittest.TestCase):
    OTHER = 'www.example.net'

    def fake(self, visits=(), *, port=443, first=A, **options):
        moved = Visit('ok', 'ok', HTTP(301, 50000, 'sample', h3=True, target=(self.OTHER, port)))
        options.setdefault('names', {self.OTHER: DNS('ok', (B,))})
        options.setdefault('doh', DNS('ok', (A, B)))
        return Fake({(first, 443, HOST): moved, **dict(visits)}, **options)

    def test_the_host_behind_the_redirect_is_judged(self):
        cut = {(B, 443, self.OTHER): CUT, (B, 443, d.NEUTRAL): Visit('ok', 'mismatch'), (B, 80, self.OTHER): PLAIN}
        for visits, port, expected in (
                (cut, 443, ('sni_blocked', 'high', ())), ({}, 443, ('ip_blocked', 'medium', ())),
                ({(B, 443, self.OTHER): OPEN}, 443, ('ok', 'high', ())),
                ({(B, 443, self.OTHER): Visit('ok', 'ok', HTTP(403))}, 443, ('site_refused', 'medium', ())),
                ({(B, 80, self.OTHER): PAGE}, 80, ('block_page', 'high', ()))):
            with self.subTest(expected):
                fake = self.fake(visits, port=port)
                report = fake.diagnose()
                self.assertEqual(verdict(report), expected)
                self.assertEqual((report.host, report.port, report.redirect, report.addresses),
                                 (HOST, 443, self.OTHER, (A, B)))
                self.assertEqual(report.public()['redirect'], self.OTHER)
                self.assertTrue(report.saw('redirect_site', 'ok'))
                self.assertEqual(fake.opened['udp'], 2)         # The network was measured once, for the first host.
        # The whole answer is only as sure as its weaker half.
        padded = Visit('ok', 'ok', HTTP(301, 9000, 'stalled', padded=True, target=(self.OTHER, 443)))
        unsure = self.fake({(A, 443, HOST): padded, (B, 443, self.OTHER): OPEN})
        self.assertEqual(verdict(unsure.diagnose()), ('ok', 'medium', ()))
        advice = d.advise(self.fake(cut).diagnose(), has_nodes=True, has_own_server=False, has_domain=False)
        self.assertEqual(advice[0].action, 'desync')

    def test_a_site_that_opened_only_at_its_second_address_leads_on_too(self):
        cut = {(B, 443, self.OTHER): CUT, (B, 443, d.NEUTRAL): Visit('ok', 'mismatch'), (B, 80, self.OTHER): PLAIN}
        report = self.fake(cut, first=B).diagnose()         # The first address is dead, a browser takes the next one.
        self.assertTrue(report.saw('redirect_site', 'timeout') and report.saw('redirect_site_other_address', 'ok'))
        self.assertEqual((verdict(report), report.redirect), (('sni_blocked', 'high', ()), self.OTHER))

    def test_a_refusal_of_the_second_name_with_different_answers_fits_the_budget(self):
        cdn = {(ip, 443, name): visit for ip in (B, STUB)
               for name, visit in ((self.OTHER, CUT), (d.NEUTRAL, Visit('ok', 'mismatch')))}
        fake = self.fake(cdn, names={self.OTHER: DNS('ok', (STUB,))}, doh=DNS('ok', (B,)), system=DNS('ok', (B,)), first=B)
        self.assertEqual(verdict(fake.diagnose()), ('sni_blocked', 'high', ()))

    def test_only_an_open_site_leads_anywhere_and_only_once(self):
        again = Visit('ok', 'ok', HTTP(302, 900, target=('third.example.org', 443)))
        fake = self.fake({(B, 443, self.OTHER): again})
        self.assertEqual((fake.diagnose().redirect, {name for _, _, name in fake.sent}), (self.OTHER, {HOST, self.OTHER}))
        for target in ((HOST, 443), ('192.168.1.1', 443), ('127.0.0.1', 80), None):
            same = Fake({(A, 443, HOST): Visit('ok', 'ok', HTTP(301, 900, target=target))})
            self.assertEqual((verdict(same.diagnose()), same.diagnose().redirect), (('ok', 'high', ()), None))
        refused = Fake({(A, 443, HOST): Visit('ok', 'ok', HTTP(503, 900, target=(self.OTHER, 443)))})
        self.assertIsNone(refused.diagnose().redirect)
        poisoned = self.fake(system=DNS('ok', ('10.10.34.35',)))
        self.assertEqual((poisoned.diagnose().code, poisoned.diagnose().redirect), ('dns_poisoned', None))

    def test_a_site_cannot_point_the_probes_at_the_local_network(self):
        for doh in (DNS('ok', ('192.168.1.1',)), DNS('timeout')):
            fake = self.fake(names={self.OTHER: DNS('ok', ('192.168.1.1', '10.0.0.1'))}, doh=doh)
            report = fake.diagnose()
            self.assertEqual({ip for ip, _, name in fake.sent if name == self.OTHER}, set())
            self.assertEqual((report.code, report.redirect), ('unknown', self.OTHER))

    def test_the_second_host_shows_an_allowed_list(self):
        # An approved site opens and leads to one that is not approved.
        home = {**Isolation.HOME, ('5.255.255.242', 443, 'ya.ru'): Visit('ok', 'ok', HTTP(
            302, 50000, 'sample', target=(self.OTHER, 443)))}
        fake = Fake(home, doh=DNS('timeout'), names={**Isolation.NAMES, self.OTHER: DNS('ok', (B,))})
        report = fake.diagnose('ya.ru')
        self.assertEqual((report.code, report.confidence, report.redirect), ('whitelist_only', 'medium', self.OTHER))
        silent = Fake({('5.255.255.242', 443, 'ya.ru'): home[('5.255.255.242', 443, 'ya.ru')]}, doh=DNS('timeout'),
                      names={'ya.ru': Isolation.NAMES['ya.ru'], self.OTHER: DNS('ok', (B,))})
        self.assertNotEqual(silent.diagnose('ya.ru', allowed=['vk.com']).code, 'offline')      # The first one answered.


class OnlyIPv6(unittest.TestCase):
    SIX, MAPPED = '2606:4700::6810:101', '64:ff9b::6814:101'       # the second one is A behind NAT64
    DOH = [ip for ip, _ in net.RESOLVERS6]

    def fake(self, visits=(), *, doh, **options):
        fake = Fake(visits, doh=dict.fromkeys(self.DOH, doh), quic={
            (self.DOH[0], 'one.one.one.one'): 'silent'}, **options)
        fake.routes = 6
        return fake

    def test_dns_and_udp_are_measured(self):
        fake = self.fake({(self.SIX, 443, HOST): OPEN}, system=DNS('not_found'), doh=DNS('ok', (self.SIX,)))
        report = fake.diagnose()
        self.assertEqual((verdict(report), report.udp), (('dns_poisoned', 'high', ('quic_blocked',)), 'filtered'))
        self.assertEqual({item.target for item in report.evidence if item.probe == 'doh'}, set(self.DOH))
        rejected = {(self.SIX, port, HOST): Visit('unreachable') for port in (80, 443)}
        fake = self.fake(rejected, system=DNS('ok', (self.SIX,)), doh=DNS('ok', (self.SIX,)))
        self.assertEqual(fake.diagnose().code, 'ip_blocked')        # IPv6 works, so this address is rejected on the way

    def test_an_address_made_by_nat64_is_the_same_address(self):
        fake = self.fake({(self.MAPPED, 443, HOST): CUT, (self.MAPPED, 443, d.NEUTRAL): Visit('ok', 'mismatch')},
                         system=DNS('ok', (self.MAPPED,)), doh=DNS('ok', (A,)))
        report = fake.diagnose()
        self.assertEqual((report.code, report.confidence), ('sni_blocked', 'high'))
        self.assertEqual({ip for ip, _, _ in fake.sent}, {self.MAPPED})
        closed = self.fake(system=DNS('ok', (self.MAPPED,)), doh=DNS('ok', (A,)))
        self.assertEqual((closed.diagnose().code, {ip for ip, _, _ in closed.sent}), ('ip_blocked', {self.MAPPED}))
        other = self.fake({(self.SIX, 443, HOST): OPEN}, system=DNS('ok', (self.MAPPED,)), doh=DNS('ok', (self.SIX,)))
        self.assertEqual(other.diagnose().code, 'dns_poisoned')

    def test_the_control_addresses_have_a_route(self):
        fake = self.fake(Isolation.HOME, doh=DNS('timeout'), names=Isolation.NAMES)
        report = run(d.whitelist(fake))
        self.assertEqual((report.active, [ip for ip in report.blocked if ':' in ip]), (True, self.DOH))
        fake.visits[(self.DOH[1], 443, self.DOH[1])] = Visit('ok', 'ok')
        self.assertIs(run(d.whitelist(fake)).active, True)         # That one is approved by some lists itself.
        fake.visits[(self.DOH[0], 443, self.DOH[0])] = Visit('ok', 'ok')
        self.assertIs(run(d.whitelist(fake)).active, False)

    def test_a_dual_network_keeps_ipv4(self):
        for routes in ((4, 6), (4,), ()):
            fake = Fake()
            fake._route = lambda ip: (6 if ':' in ip else 4) in routes
            self.assertEqual(fake.resolvers(), net.RESOLVERS)


class Isolation(unittest.TestCase):
    NAMES = {'ya.ru': DNS('ok', ('5.255.255.242',)), 'vk.com': DNS('ok', ('87.240.137.164',)),
             'max.ru': DNS('ok', ('155.212.204.5',)), 'github.com': DNS('ok', ('140.82.121.3',)),
             'www.wikipedia.org': DNS('ok', ('185.15.59.224',))}
    HOME = {('5.255.255.242', 443, 'ya.ru'): Visit('ok', 'ok'), ('87.240.137.164', 443, 'vk.com'): Visit('ok', 'ok'),
            ('155.212.204.5', 443, 'max.ru'): Visit('ok', 'ok')}

    def test_allowed_sites_only(self):
        fake = Fake({**self.HOME, ('1.1.1.1', 443, 'ya.ru'): Visit('ok', 'mismatch')}, doh=DNS('timeout'),
                    names=self.NAMES)
        report = fake.diagnose()
        self.assertEqual(verdict(report), ('whitelist_only', 'high', ()))
        self.assertEqual((report.whitelist.names, report.whitelist.name_passes, report.whitelist.address_passes),
                         (('ya.ru', 'vk.com', 'max.ru'), True, False))
        self.assertEqual(report.udp, 'unknown')

    def test_offline(self):
        nothing = Fake(system=DNS('not_found'), doh=DNS('unreachable'), names={d.NEUTRAL: DNS('not_found')})
        report = nothing.diagnose()
        self.assertEqual(verdict(report), ('offline', 'high', ()))
        self.assertEqual(d.advise(report, has_nodes=True, has_own_server=True, has_domain=True), ())
        report = Fake(doh=DNS('timeout'), names=self.NAMES).diagnose()
        self.assertEqual(verdict(report), ('offline', 'medium', ()))
        advice = d.advise(report, has_nodes=True, has_own_server=True, has_domain=True)
        self.assertEqual([item.action for item in advice], ['dns_tunnel'])

    def test_nothing_is_claimed_for_a_country_without_its_own_list(self):
        visits = {**self.HOME, ('1.1.1.1', 443, 'ya.ru'): Visit('ok', 'mismatch')}

        def fake(more=(), **options):
            return Fake({**visits, **dict(more)}, doh=DNS('timeout'), names={**self.NAMES, **options})

        for country, code, confidence in (('RU', 'whitelist_only', 'high'), ('ru', 'whitelist_only', 'high'),
                                          ('TM', 'offline', 'low'), ('kz', 'offline', 'low')):
            network = fake()
            report = network.diagnose(country=country)
            self.assertEqual((report.code, report.confidence), (code, confidence), country)
            self.assertEqual({'ya.ru', 'vk.com'} <= {name for _, _, name in network.sent}, country in ('RU', 'ru'))
            self.assertIs(run(d.whitelist(fake(), country=country)).active, True if code == 'whitelist_only' else None)
        dead = fake(**{name: DNS('not_found') for name in (HOST, d.NEUTRAL, *self.NAMES)})
        self.assertEqual(verdict(dead.diagnose(country='TM')), ('offline', 'medium', ()))
        # That there is no such mode can be seen anywhere, and a list may be given.
        abroad = {('185.15.59.224', 443, 'www.wikipedia.org'): Visit('ok', 'ok')}
        self.assertIs(run(d.whitelist(fake(abroad), country='TM')).active, False)
        self.assertIs(run(d.whitelist(fake(), ['ya.ru', 'vk.com'], country='TM')).active, True)
        for bad in ('RUS', 'р', 7, ''):
            with self.assertRaisesRegex(UnblockError, 'invalid_country'):
                run(d.diagnose(HOST, network=Fake(), country=bad))
        self.assertEqual((d.approved('ru'), d.approved('TM')), (d.ALLOWED, ()))

    def test_the_clock_chooses_the_list_and_asks_nobody(self):
        for zone, first in (('/var/db/timezone/zoneinfo/Asia/Tehran', 'aparat.com'), ('/usr/share/zoneinfo/Etc/UTC', 'ya.ru'),
                            ('/usr/share/zoneinfo/Asia/Yangon', 'kbzbank.com'), ('/etc/localtime', 'ya.ru')):
            with mock.patch.object(d.sys, 'platform', 'linux'), mock.patch.object(d.os.path, 'realpath', lambda _: zone):
                self.assertEqual(d.approved()[0], first, zone)
        self.assertTrue(all(2 <= len(names) <= 5 for names in d.ALLOWED_IN.values()))

    def test_a_large_service_that_such_networks_approve_proves_no_open_network(self):
        names = {**self.NAMES, 'aparat.com': DNS('ok', ('185.147.179.11',)), 'www.iana.org': DNS('ok', ('192.0.33.8',)),
                 'www.debian.org': DNS('ok', ('151.101.2.132',)), 'www.openstreetmap.org': DNS('ok', ('151.101.1.91',))}
        github = {('140.82.121.3', 443, 'github.com'): Visit('ok', 'ok'), ('8.8.8.8', 443, '8.8.8.8'): Visit('ok', 'ok')}
        near = {('185.147.179.11', 443, 'aparat.com'): Visit('ok', 'ok')}
        for visits, active, confidence in (({**github, **near}, True, 'medium'),
                                           (github, True, 'low'),           # A country without any list.
                                           ({**github, ('9.9.9.9', 443, '9.9.9.9'): Visit('ok', 'ok')}, False, 'high'),
                                           ({**github, ('192.0.33.8', 443, 'www.iana.org'): Visit('ok', 'untrusted')}, None, 'low')):
            report = run(d.whitelist(Fake(visits, names=names), country='IR'))
            self.assertEqual((report.active, report.confidence, report.opened), (active, confidence, ('github.com', '8.8.8.8')))
        # A network where the famous ones open is not asked any further.
        usual = Fake({**github, ('1.1.1.1', 443, '1.1.1.1'): Visit('ok', 'ok')}, names=names)
        self.assertIs(run(d.whitelist(usual)).active, False)
        self.assertNotIn('www.iana.org', [name for _, _, name in usual.sent])

    def test_udp_is_measured_and_only_changes_the_order(self):
        def nodes():
            return [Node.build({'type': 'hysteria2', 'server': 'a.example', 'port': 443, 'password': 'x'}, 'udp', 'public'),
                    Node.build({'type': 'trojan', 'server': 'b.example', 'port': 443, 'password': 'x'}, 'tcp', 'public')]
        for quic, udp, order in ({}, 'open', ['udp', 'tcp']), (dict.fromkeys(
                [(ip, name) for ip, host in net.RESOLVERS for name in (host, None)], 'silent'), 'closed', ['tcp', 'udp']):
            abroad = {('1.1.1.1', 443, '1.1.1.1'): Visit('ok', 'ok')}
            report = run(d.whitelist(Fake(abroad, names=self.NAMES, quic=quic)))
            self.assertEqual((report.udp, [node.name for node in d.rank_nodes(nodes(), report)]), (udp, order))

    def test_a_page_of_the_network_instead_of_the_one_that_was_asked(self):
        pages = ((HTTP(200, 900, found='Example Domain'), False), (HTTP(200, 900), True), (HTTP(511, 90), True),
                 (HTTP(302, 90, target=('login.hotel.example', 443)), True), (HTTP(301, 90, target=(d.NEUTRAL, 443)), False),
                 (HTTP(302, 90, block_page=True, target=('blocked.example', 80)), False), (HTTP(503, 90), False), (None, False))

        class Page(net.Network):
            async def visit(self, ip, port, name, **options):
                assert (port, options['secure']) == (80, False)
                return Visit('ok' if self.page else 'timeout', None, self.page)
        for page, wanted in pages:
            network = Page()
            network.page = page
            self.assertIs(run(d.portal(network)), wanted, page)

    def test_a_fresh_name_shows_that_the_resolver_reaches_the_world(self):
        asked = []

        class Names(net.Network):
            async def system_dns(self, host, *, timeout):
                asked.append(host)
                return self.answer
        for answer, wanted in ((DNS('ok', ('185.199.108.153',)), True), (DNS('ok', ('10.10.34.34',)), False),
                               (DNS('ok', ('198.18.0.4',)), False), (DNS('timeout'), False)):
            network = Names()
            network.answer = answer
            self.assertIs(run(d.names_answer(network)), wanted)
        self.assertEqual(len(set(asked)), 4)

    def test_blocked_doh_is_not_an_allowed_list(self):
        github = {('140.82.121.3', 443, 'github.com'): Visit('ok', 'ok')}
        fake = Fake({**self.HOME, **github, (A, 443, HOST): CUT, (A, 443, d.NEUTRAL): Visit('ok', 'mismatch'),
                     (A, 80, HOST): PLAIN}, doh=DNS('timeout'), names=self.NAMES)
        self.assertEqual(verdict(fake.diagnose()), ('sni_blocked', 'high', ()))
        open_site = Fake({(A, 443, HOST): OPEN}, doh=DNS('timeout'))
        self.assertEqual(verdict(open_site.diagnose()), ('ok', 'high', ()))

    def test_a_country_that_blocks_popular_sites_has_no_allowed_list(self):
        plain = ('104.20.9.9', 443, d.NEUTRAL)          # everything famous is closed, an unknown site is open
        fake = Fake({**self.HOME, plain: Visit('ok', 'ok')}, doh=DNS('timeout'), names=self.NAMES)
        report = fake.diagnose()
        # Nothing confirmed the address either, so it may be a substitute.
        self.assertEqual(verdict(report), ('ip_blocked', 'low', ()))
        fake = Fake({**self.HOME, plain: Visit('ok', 'ok')}, names=self.NAMES)
        self.assertIs(run(d.whitelist(fake)).active, False)

    def test_a_busy_router_is_not_a_missing_network(self):
        """It refuses every new connection for a moment, the approved sites and the others alike."""
        places = [(ip, 443, name) for name, answer in self.NAMES.items() for ip in answer.addresses]
        fake = Fake({place: [Visit('refused'), Visit('ok', 'ok')] for place in places}, names=self.NAMES)
        with mock.patch.object(d, 'BUSY', 0):
            report = run(d.whitelist(fake))
        self.assertEqual((report.active, report.confidence), (False, 'high'))
        self.assertTrue(report.names)
        # The first connections passed and the rest did not: that is no list of approved sites either.
        abroad = [('104.20.9.9', 443, d.NEUTRAL), *((ip, 443, ip) for ip in ('1.1.1.1', '8.8.8.8')),
                  ('140.82.121.3', 443, 'github.com'), ('185.15.59.224', 443, 'www.wikipedia.org')]
        partly = Fake({**self.HOME, **{place: [Visit('refused'), Visit('ok', 'ok')] for place in abroad}}, names=self.NAMES)
        with mock.patch.object(d, 'BUSY', 0):
            self.assertIs(run(d.whitelist(partly)).active, False)
            closed = Fake({**self.HOME, **dict.fromkeys(abroad, Visit('refused'))}, names=self.NAMES)
            self.assertIs(run(d.whitelist(closed)).active, True)
        silent = Fake(names=self.NAMES)             # Without a refusal there is nothing to wait for.
        self.assertIsNone(run(d.whitelist(silent)).active)
        self.assertEqual(len(silent.sent), len(set(silent.sent)))

    def test_portal_is_not_an_allowed_list(self):
        wrong = Visit('ok', 'untrusted')
        fake = Fake({(ip, 443, name): wrong for name, answer in self.NAMES.items() for ip in answer.addresses},
                    doh=DNS('untrusted'), names=self.NAMES)
        self.assertEqual(fake.diagnose().code, 'unknown')

    def test_whitelist_report(self):
        def report(visits, **options):
            fake = Fake(visits, names=self.NAMES)
            result = run(d.whitelist(fake, **options))
            self.assertLessEqual((fake.opened['tcp'], fake.opened['udp']), (d.MAX_CONNECTIONS, 4))
            json.dumps(result.public())
            return result

        active = report({**self.HOME, ('5.255.255.242', 443, d.NEUTRAL): Visit('ok', 'mismatch')})
        self.assertEqual((active.active, active.confidence, active.name_passes, active.address_passes),
                         (True, 'high', False, True))
        self.assertEqual((active.public()['passed'], active.public()['blocked']),
                         (['ya.ru', 'vk.com', 'max.ru'], list(d.CONTROL)))
        self.assertEqual({item.probe for item in active.evidence},
                         {'allowed_dns', 'control_dns', 'allowed', 'control', 'allowed_name_foreign_address',
                          'foreign_name_allowed_address'})
        self.assertEqual(report(self.HOME, control=['github.com']).confidence, 'low')
        self.assertIs(report({**self.HOME, ('1.1.1.1', 443, '1.1.1.1'): Visit('ok', 'ok')}).active, False)
        self.assertIsNone(report({**self.HOME, ('8.8.8.8', 443, '8.8.8.8'): Visit('ok', 'untrusted')}).active)
        self.assertIsNone(report({}).active)
        many = report(self.HOME, allowed=[*self.NAMES, 'a.example', 'b.example'],
                      control=[f'9.9.9.{n}' for n in range(9)])
        self.assertTrue(many.active)
        for bad in ([], 'ya.ru', ['bad host']):
            with self.assertRaises(UnblockError):
                run(d.whitelist(Fake(), bad))

    def test_any_mixture_of_answers_stays_within_the_budget(self):
        random = Random(20261222)
        addresses = (A, B, STUB, '10.0.0.1', '2606:4700::1', '198.18.0.9')
        failures = ('timeout', 'reset', 'refused', 'unreachable', 'error')

        def dns():
            outcome = random.choice(('ok', 'ok', 'ok', 'not_found', 'nxdomain', 'no_data', 'timeout', 'untrusted'))
            return DNS(outcome, tuple(random.sample(addresses, random.randint(1, 3))) if outcome == 'ok' else ())

        class Chaos(Fake):
            async def visit(self, ip, port, name, *, secure=True, fetch=True, trust='public', timeout):
                self.opened['tcp'] += 1
                tls = random.choice((*sorted(net.ANSWERED), 'ok', 'reset', 'timeout', 'not_tls')) if secure else None
                if random.random() < 0.3:
                    return Visit(random.choice(failures))
                if not fetch or secure and tls != 'ok':
                    return Visit('ok', tls)
                return Visit('ok', tls, HTTP(
                    random.choice((0, 200, 200, 200, 302, 403, 429, 451, 503)), random.randrange(50000),
                    random.choice(('complete', 'sample', 'stalled', 'slow', 'reset', 'invalid')),
                    random.random() < 0.2, random.random() < 0.2, random.random() < 0.5))

            async def quic(self, *args, **options):
                self.opened['udp'] += 1
                return random.choice(('answered', 'silent', 'refused', 'error'))

        refusals = []
        take = d._Run._take

        def counted(self):
            allowed = take(self)
            if not allowed:
                refusals.append(self)
            return allowed

        async def scenarios():
            for _ in range(200):
                fake = Chaos(system=dns(), doh={'1.1.1.1': dns(), '8.8.8.8': dns()},
                             names={name: dns() for name in (*self.NAMES, d.NEUTRAL)})
                yield fake, await d.diagnose(HOST, network=fake, port=random.choice((443, 443, 80, 8443)))

        async def check():
            seen, most = set(), 0
            async for fake, report in scenarios():
                most = max(most, sum(fake.opened.values()))
                seen.add(report.code)
                self.assertNotIn(report.code, report.also)
                d.advise(report, has_nodes=False, has_own_server=True, has_domain=False)
                self.assertEqual(len(d.rank_nodes([REALITY, HYSTERIA, FRONT], report)), 3)
            return seen, most

        with mock.patch.object(d._Run, '_take', counted):
            seen, most = run(check())
        self.assertEqual(refusals, [])          # every path fits, so no conclusion is cut short
        self.assertGreaterEqual(len(seen), 8, seen)     # the mixture really leads to different conclusions
        self.assertTrue(10 <= most <= d.MAX_CONNECTIONS, most)

    def test_the_longest_path_fits_the_budget(self):
        # Different answers, nothing at the first real address, and a middlebox at the second one.
        fake = Fake({(STUB, 443, HOST): CUT, (B, 443, HOST): Visit('ok', 'untrusted')}, system=DNS('ok', (STUB,)),
                    doh=DNS('ok', (A, B)), certificates={
                        HOST: Certificate('CN=Box', 'leaf1', True), d.NEUTRAL: Certificate('CN=Box', 'leaf2', True)})
        with mock.patch.object(d, 'MAX_CONNECTIONS', 99):
            report = fake.diagnose()
        self.assertEqual(sum(fake.opened.values()), 12)         # and nothing was cut short by the limit
        self.assertEqual(verdict(report), ('tls_intercepted', 'high', ()))

    def test_the_connection_limit_is_enforced(self):
        for limit in range(1, 9):
            fake = Fake({(A, 443, HOST): Visit('ok', 'untrusted')}, system=DNS('ok', (STUB,)))
            with mock.patch.object(d, 'MAX_CONNECTIONS', limit):
                report = run(d.diagnose(HOST, network=fake))
            self.assertLessEqual(sum(fake.opened.values()), limit)
            self.assertNotIn('skipped', [item.outcome for item in report.evidence])

    def test_bad_input(self):
        for call, code in ((lambda: d.diagnose('no such host'), 'invalid_server'),
                           (lambda: d.diagnose(HOST, port=0), 'invalid_port'),
                           (lambda: d.diagnose(HOST, timeout=0), 'invalid_timeout'),
                           (lambda: d.diagnose(HOST, timeout=float('nan')), 'invalid_timeout')):
            with self.assertRaises(UnblockError) as caught:
                run(call())
            self.assertEqual(caught.exception.code, code)
        with self.assertRaises(ValueError):
            d.Report(HOST, 443, 'censored', 'high')


class Advice(unittest.TestCase):
    def actions(self, report, nodes=True, server=True, domain=True):
        advice = d.advise(report, has_nodes=nodes, has_own_server=server, has_domain=domain)
        self.assertLessEqual({item.action for item in advice}, set(d.ACTIONS))
        json.dumps([item.public() for item in advice])
        return [item.action for item in advice]

    def report(self, code, **options):
        return d.Report(HOST, 443, code, 'high', **options)

    def test_order(self):
        for code, expected in (
                ('ok', []), ('sni_blocked', ['desync', 'use_node', 'use_reality', 'cdn_front']),
                ('ip_blocked', ['use_node', 'use_reality', 'cdn_front', 'chain']),
                ('dns_poisoned', ['encrypted_dns', 'use_node']), ('site_refused', ['change_exit_ip']),
                ('tls_intercepted', ['use_node', 'use_reality'])):
            self.assertEqual(self.actions(self.report(code)), expected, code)
        self.assertNotIn('desync', self.actions(self.report('throttled')))
        self.assertNotIn('desync', self.actions(self.report('tls_intercepted', also=('block_page', 'dns_poisoned'))))

    def test_missing_means_come_last_and_are_named(self):
        advice = d.advise(self.report('sni_blocked'), has_nodes=False, has_own_server=True, has_domain=False)
        self.assertEqual([(item.action, item.needs) for item in advice],
                         [('desync', ()), ('use_reality', ()), ('use_node', ('node',)), ('cdn_front', ('domain',))])

    def test_closed_udp_changes_the_node(self):
        for udp in ('closed', 'filtered'):
            self.assertEqual(self.actions(self.report('ip_blocked', udp=udp))[0], 'use_tcp_node')
        self.assertEqual(self.actions(self.report('quic_blocked', udp='closed')), ['use_tcp_node'])
        self.assertEqual(self.actions(self.report('quic_blocked', udp='open')), [])

    def test_waiting(self):
        advice = d.advise(self.report('site_rate_limited', retry_after=90), has_nodes=True, has_own_server=False,
                          has_domain=False)
        self.assertEqual([(item.action, item.seconds) for item in advice],
                         [('wait_retry_after', 90), ('change_exit_ip', None)])

    def test_allowed_sites_only(self):
        rules = d.WhitelistReport(True, 'high', ('ya.ru',), ('5.255.255.242',), False, False)
        plain = ['use_node', 'cdn_front', 'turn_relay', 'dns_tunnel']
        self.assertEqual(self.actions(rules), plain)
        self.assertEqual(self.actions(self.report('whitelist_only', whitelist=rules)), plain)
        by_name = d.WhitelistReport(True, 'high', ('ya.ru',), (), True, False)
        self.assertEqual(self.actions(by_name), ['use_node', 'use_reality', *plain[1:]])
        self.assertEqual(self.actions(d.WhitelistReport(None, 'low')), [])


def node(name, kind, server='203.0.114.9', **options):
    base = {'type': kind, 'server': server, 'port': 443}
    return Node.build({**base, **{key.replace('_', '-'): value for key, value in options.items()}}, name)


REALITY = node('reality', 'vless', uuid='u', tls=True, servername='www.apple.com', reality_opts={'public-key': 'k'})
FRONT = node('front', 'vless', uuid='u', tls=True, servername='my.example.net', network='ws')
TLS = node('tls', 'trojan', password='p', sni='my.example.net')
OPEN_TEXT = node('open', 'vless', uuid='u')
HYSTERIA = node('hy2', 'hysteria2', password='p', sni='my.example.net')
OBFUSCATED = node('obfs', 'hysteria2', password='p', obfs='salamander', obfs_password='q')
TUIC = node('tuic', 'tuic', uuid='u', password='p')
WIREGUARD = node('wg', 'wireguard', private_key='a', public_key='b')
XHTTP3 = node('xhttp3', 'vless', uuid='u', tls=True, servername='my.example.net', network='xhttp', alpn=['h3'])


class Order(unittest.TestCase):
    def names(self, nodes, report):
        return [item.name for item in d.rank_nodes(nodes, report)]

    def test_closed_and_filtered_udp(self):
        nodes = [HYSTERIA, XHTTP3, WIREGUARD, TUIC, OBFUSCATED, TLS, REALITY]
        closed = d.Report(HOST, 443, 'ip_blocked', 'high', udp='closed')
        self.assertEqual(self.names(nodes, closed), ['tls', 'reality', 'hy2', 'xhttp3', 'wg', 'tuic', 'obfs'])
        filtered = d.Report(HOST, 443, 'ip_blocked', 'high', udp='filtered')
        self.assertEqual(self.names(nodes, filtered), ['tls', 'reality', 'wg', 'obfs', 'hy2', 'xhttp3', 'tuic'])
        for udp in ('open', 'unknown'):
            self.assertEqual(self.names(nodes, d.Report(HOST, 443, 'ok', 'high', udp=udp)), [n.name for n in nodes])

    def test_name_block(self):
        report = d.Report(HOST, 443, 'sni_blocked', 'high')
        self.assertEqual(self.names([OPEN_TEXT, TLS, FRONT, REALITY], report), ['front', 'reality', 'tls', 'open'])

    def test_interception(self):
        weak = node('weak', 'trojan', password='p', sni='my.example.net', skip_cert_verify=True)
        report = d.Report(HOST, 443, 'tls_intercepted', 'high')
        self.assertEqual(self.names([weak, TLS, REALITY], report), ['reality', 'tls', 'weak'])

    def test_node_at_the_blocked_address(self):
        near = node('near', 'trojan', server=A, password='p')
        report = d.Report(HOST, 443, 'ip_blocked', 'medium', addresses=(A,))
        self.assertEqual(self.names([near, TLS], report), ['tls', 'near'])

    def test_allowed_names_and_addresses(self):
        named = REALITY.replace('named', servername='ya.ru')
        subdomain = REALITY.replace('subdomain', servername='cdn.ya.ru')
        lookalike = REALITY.replace('lookalike', servername='notya.ru')
        address = node('address', 'ss', server='5.255.255.242', cipher='aes-128-gcm', password='p')
        nodes = [HYSTERIA, lookalike, FRONT, address, subdomain, named]
        by_name = d.WhitelistReport(True, 'high', ('ya.ru',), ('5.255.255.242',), True, False)
        expected = ['subdomain', 'named', 'address', 'front', 'lookalike', 'hy2']
        self.assertEqual(self.names(nodes, by_name), expected)
        self.assertEqual(self.names(nodes, d.Report(HOST, 443, 'whitelist_only', 'high', whitelist=by_name)), expected)
        by_address = d.WhitelistReport(True, 'high', ('ya.ru',), ('5.255.255.242',), False, True)
        self.assertEqual(self.names(nodes, by_address)[0], 'address')
        self.assertEqual(self.names(nodes, d.WhitelistReport(False, 'high', ('ya.ru',))), [n.name for n in nodes])


# Local sockets ----------------------------------------------------------------

def _issue(folder, names, issuer=None, days=1, unknown=()):
    """A certificate for `names`. Without an issuer it is a new root. `unknown` adds extensions by number."""
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, names[0][:60])])
    now = datetime.now(timezone.utc)
    parent, signer = issuer or (None, key)
    alt = [x509.IPAddress(ipaddress.ip_address(item)) if item[0].isdigit() else x509.DNSName(item) for item in names]
    builder = (x509.CertificateBuilder().subject_name(subject).issuer_name(parent.subject if parent else subject)
               .public_key(key.public_key()).serial_number(x509.random_serial_number())
               .not_valid_before(now - timedelta(days=10)).not_valid_after(now + timedelta(days=days))
               .add_extension(x509.BasicConstraints(ca=issuer is None, path_length=None), True)
               .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False)
               .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), False)
               .add_extension(x509.SubjectAlternativeName(alt), False))
    if issuer is None:
        builder = builder.add_extension(
            x509.KeyUsage(False, False, False, False, False, True, True, False, False), True)
    for number in unknown:
        builder = builder.add_extension(x509.UnrecognizedExtension(x509.ObjectIdentifier(number), b'\x05\0'), False)
    certificate = builder.sign(signer, hashes.SHA256())
    path = Path(folder) / f'{names[0]}-{certificate.serial_number}.pem'
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption())
                     + certificate.public_bytes(serialization.Encoding.PEM))
    return certificate, key, path


def _server_context(path):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(path)
    return context


@lru_cache
def _client_context(root):
    return ssl.create_default_context(cafile=root)


class Local(net.Network):
    """Public addresses are mapped to loopback ports, and the test root replaces the public ones."""

    def __init__(self, root, ports=(), names=()):
        self.ports, self.names, self.root = dict(ports), dict(names), root

    def _address(self, ip, port):
        return '127.0.0.1', self.ports.get((ip, port), 1)

    def _context(self, trust):
        if trust == 'none':
            return super()._context(trust)
        return _client_context(self.root if trust == 'public' else None)

    def _route(self, ip):
        return ':' not in ip

    async def system_dns(self, host, *, timeout=5.0):
        return DNS('ok', self.names[host]) if host in self.names else DNS('not_found')


def _dns_reply(query, addresses):
    kind = struct.unpack('!H', query[-4:-2])[0]
    found = [ipaddress.ip_address(ip).packed for ip in addresses if (28 if ':' in ip else 1) == kind]
    return (query[:2] + b'\x81\x80' + struct.pack('!4H', 1, len(found), 0, 0) + query[12:]
            + b''.join(b'\xc0\x0c' + struct.pack('!HHIH', kind, 1, 60, len(raw)) + raw for raw in found))


class Sockets(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        # The servers here meet broken handshakes on purpose, and asyncio logs each of them.
        logger = logging.getLogger('asyncio')
        cls.addClassCleanup(logger.setLevel, logger.level)
        logger.setLevel(logging.CRITICAL)
        cls.folder = tempfile.TemporaryDirectory()
        root = _issue(cls.folder.name, ['root.test'])
        cls.root = root[2]
        resolvers = [ip for ip, _ in (*net.RESOLVERS, *net.RESOLVERS6)]
        cls.site = _server_context(_issue(cls.folder.name, [HOST, *resolvers], root[:2])[2])
        cls.expired = _server_context(_issue(cls.folder.name, [HOST], root[:2], days=-1)[2])
        cls.foreign = _server_context(_issue(cls.folder.name, [HOST], _issue(cls.folder.name, ['box.test'])[:2])[2])

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    @asynccontextmanager
    async def serve(self, handler, context=None):
        writers, finished = [], []
        # Under load a local handshake is slow, so tests wait for these lists and not for a fixed time.

        async def handle(reader, writer):
            writers.append(writer)
            try:
                await handler(reader, writer)
            except (OSError, asyncio.IncompleteReadError):
                pass
            finally:
                finished.append(True)
                writer.transport.abort()

        server = await asyncio.start_server(handle, '127.0.0.1', 0, ssl=context)
        server.accepted, server.finished = writers, finished
        try:
            yield server, server.sockets[0].getsockname()[1]
        finally:
            server.close()
            for writer in writers:
                writer.transport.abort()

    @staticmethod
    def http(response, requests=None, repeat=False):
        async def handler(reader, writer):
            while True:
                request = await reader.readuntil(b'\r\n\r\n')
                if requests is not None:
                    requests.append(request)
                head = request.startswith(b'HEAD')
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 9\r\n\r\n' if head else response)
                await writer.drain()
                if not repeat:
                    await reader.read()
                    return
        return handler

    @staticmethod
    def dpi(backend, blocked=None, limit=None, drop=False):
        """A middlebox: cut the connection by the name in its first packet, or freeze it by volume."""
        async def handler(reader, writer):
            first = await reader.read(65536)
            if blocked and blocked in first:
                if drop:
                    await reader.read()
                writer.get_extra_info('socket').setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
                writer.transport.abort()
                return
            up, down = await asyncio.open_connection('127.0.0.1', backend)
            down.write(first)
            passed = len(first)

            async def copy(source, target):
                nonlocal passed
                while data := await source.read(1024):
                    passed += len(data)
                    if limit and passed > limit:
                        await asyncio.Event().wait()
                    target.write(data)
                    await target.drain()
            tasks = [asyncio.ensure_future(copy(reader, down)), asyncio.ensure_future(copy(up, writer))]
            try:
                await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            finally:
                down.transport.abort()          # first: the loop may cancel this handler once more
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
        return handler

    @staticmethod
    def resolver(addresses, asked=None):
        async def handler(reader, writer):
            while True:
                head = await reader.readuntil(b'\r\n\r\n')
                size = int(head.lower().partition(b'content-length:')[2].split(b'\r\n')[0])
                query = await reader.readexactly(size)
                if asked is not None:
                    asked.append((head, query))
                body = _dns_reply(query, addresses)
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: application/dns-message\r\nContent-Length: '
                             + str(len(body)).encode() + b'\r\n\r\n' + body)
                await writer.drain()
        return handler

    def local(self, *ports, names=None):
        return Local(self.root, dict(ports), names if names is not None else {HOST: (A,)})

    async def visit(self, handler, context=None, *, timeout=3, **options):
        async with self.serve(handler, context) as (_, port):
            secure = options.pop('secure', context is not None)
            return await self.local(((A, 443 if secure else 80), port)).visit(
                A, 443 if secure else 80, HOST, secure=secure, timeout=timeout, **options)

    async def test_request_and_verified_response(self):
        requests = []
        body = b'x' * 60000
        response = (b'HTTP/1.1 200 OK\r\nAlt-Svc: h2=":443", h3=":443"; ma=86400\r\nContent-Length: 60000\r\n\r\n'
                    + body)
        visit = await self.visit(self.http(response, requests), self.site)
        self.assertEqual((visit.tcp, visit.tls, visit.http.status, visit.http.outcome, visit.http.h3),
                         ('ok', 'ok', 200, 'sample', True))
        self.assertTrue(net.SAMPLE <= visit.http.size < net.SAMPLE + 2 * 65536)
        self.assertEqual(len(requests), 1)
        self.assertTrue(requests[0].startswith(b'GET / HTTP/1.1\r\nHost: site.example.org\r\n'))
        self.assertNotIn(b'Cookie', requests[0])

    async def test_short_response_is_filled_by_harmless_requests(self):
        requests = []
        handler = self.http(b'HTTP/1.1 301 Moved\r\nContent-Length: 2\r\n\r\nok', requests, True)
        visit = await self.visit(handler, self.site)
        self.assertEqual((visit.http.status, visit.http.outcome, visit.http.padded), (301, 'complete', False))
        self.assertGreaterEqual(visit.http.size, net.SAMPLE)
        self.assertEqual({item.split(b' ')[0] for item in requests[1:]}, {b'HEAD'})
        self.assertLess(max(map(len, requests)), 8000)          # common servers accept 8 KiB of headers

    async def test_a_server_that_closes_after_one_answer_is_not_throttled(self):
        async def leave(reader, writer):
            writer.close()
            await writer.wait_closed()

        async def hang_up(reader, writer):      # without close_notify, and only when the answer has certainly arrived
            await reader.read(1)
            writer.transport.abort()
        for end in (leave, hang_up):
            async def once(reader, writer):
                await reader.readuntil(b'\r\n\r\n')
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok')
                await writer.drain()            # On Windows the answer can still be here, and `abort` would drop it.
                await end(reader, writer)
            with self.subTest(end.__name__):
                visit = await self.visit(once, self.site)
                self.assertEqual((visit.http.outcome, visit.http.padded), ('complete', False))

    async def test_framing(self):
        for response, outcome in (
                (b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n'
                 b'3\r\nabc\r\n0\r\nX: y\r\n\r\n', 'complete'),
                (b'HTTP/1.1 103 Early\r\n\r\nHTTP/1.1 204 No\r\nConnection: close\r\n\r\n', 'complete'),
                (b'HTTP/1.1 200 OK\r\nContent-Length: 5\r\nContent-Length: 6\r\n\r\nabcdef', 'invalid'),
                (b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nzz\r\n', 'invalid'),
                (b'SSH-2.0-x\r\n\r\n', 'invalid'), (b'HTTP/1.1 200 OK\r\nX: ' + b'a' * 70000 + b'\r\n\r\n', 'invalid'),
                # The page of gemini.google.com comes with 27 KiB of headers.
                (b'HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: 0\r\nX: ' + b'a' * 28000 + b'\r\n\r\n', 'complete'),
                (b'HTTP/1.1 200 OK\r\nContent-Length: 50\r\n\r\nabc', 'stalled')):
            with self.subTest(response[:60]):
                visit = await self.visit(self.http(response), timeout=1 if outcome == 'stalled' else 3)
                self.assertEqual(visit.http.outcome, outcome)

    async def test_block_pages_and_captcha(self):
        def page(text, extra=b'', status=b'200 OK'):
            body = text if isinstance(text, bytes) else text.encode()
            return (b'HTTP/1.1 ' + status + b'\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\n'
                    + extra + b'Content-Length: ' + str(len(body)).encode() + b'\r\n\r\n' + body)
        for response, blocked, captcha in (
                (page('', b'Location: http://warning.rt.ru/?id=1\r\n', b'302 Found'), True, False),
                (page('', b'Location: https://vk.com/blank.php?rkn=32274252\r\n', b'302 Found'), True, False),
                (page('', b'Location: https://site.example.org/?from=warning.rt.ru\r\n', b'302 Found'), False, False),
                (page('<h1>Доступ к запрашиваемому\n ресурсу закрыт.</h1>'), True, False),
                (page('Данный ресурс включён в ЕДИНЫЙ РЕЕСТР доменных имён'), True, False),
                (page('<html><iframe src="http://10.10.34.36:80"></iframe></html>'), True, False),
                (page('<h1>Доступ к сайту заблокирован</h1>'.encode('cp1251')), True, False),
                (page('<h1>Bu siteye erişim engellenmiştir</h1>'.encode('cp1254')), True, False),
                (page('<h1>Добро пожаловать</h1>'.encode('cp1251')), False, False),
                (page('<title>Just a moment...</title>', status=b'403 Forbidden'), False, True),
                (page('', b'cf-mitigated: challenge\r\n', b'403 Forbidden'), False, True),
                (page('<h1>Welcome</h1>'), False, False)):
            with self.subTest(response[:140]):
                visit = await self.visit(self.http(response))
                self.assertEqual((visit.http.block_page, visit.http.captcha), (blocked, captcha))

    async def test_redirect(self):
        for location, target in (
                (b'https://www.example.net/a?token=1', ('www.example.net', 443)),
                (b' HTTPS://WWW.Example.net.:8443/', ('www.example.net', 8443)), (b'//www.example.net', ('www.example.net', 80)),
                (b'http://www.example.net/x', ('www.example.net', 80)), (b'https://[2606:4700::1]/', ('2606:4700::1', 443)),
                (b'/login', None), (b'login', None), (b'http://www.example.net:8080/', None), (b'https://a.example:80/', None),
                (b'tg://resolve', None), (b'https://', None), (b'https://a b/', None), (b'https://a.example:x/', None),
                (b'https://\xd0\xb0.example/', ('xn--80a.example', 443)), (b'https://\xd0.example/', None)):
            head = b'HTTP/1.1 302 Found\r\nContent-Length: 0\r\nConnection: close\r\nLocation: '
            visit = await self.visit(self.http(head + location + b'\r\n\r\n'))
            self.assertEqual((visit.http.status, visit.http.target), (302, target), location)
        visit = await self.visit(self.http(b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\nLocation: https://a.example/\r\n\r\n'))
        self.assertIsNone(visit.http.target)

    async def test_the_second_host_is_reached_through_a_real_answer(self):
        async def alert(reader, writer):
            await reader.read(10)
            writer.write(b'\x15\x03\x03\x00\x02\x02\x70')
            await writer.drain()
            await reader.read()
        moved = self.http(b'HTTP/1.1 301 X\r\nContent-Length: 0\r\nConnection: close\r\n'
                          b'Location: https://www.example.net/\r\n\r\n')
        async with self.serve(moved, self.site) as (_, site), self.serve(self.resolver((A,)), self.site) as (_, doh), \
                self.serve(alert) as (_, other):
            network = self.local(((A, 443), site), ((B, 443), other), (('1.1.1.1', 443), doh), (('8.8.8.8', 443), doh),
                                 names={HOST: (A,), 'www.example.net': (B,)})
            report = await d.diagnose(HOST, network=network, timeout=3)
        self.assertEqual((report.code, report.redirect), ('unknown', 'www.example.net'), report.evidence)
        self.assertTrue(report.saw('redirect_site', 'ok') and report.saw('site', 'alert'))

    async def test_retry_after(self):
        when = (datetime.now(timezone.utc) + timedelta(seconds=120)).strftime('%a, %d %b %Y %H:%M:%S GMT')
        for value, low, high in ((' 90 ', 90, 90), (when, 110, 120), ('soon', None, None), ('-5', None, None)):
            found = net._retry_after(value)
            self.assertTrue(found is None if low is None else low <= found <= high, value)

    async def test_transport_outcomes(self):
        async def hold(reader, writer):
            await reader.read()

        async def reset(reader, writer):
            await reader.read(10)
            writer.get_extra_info('socket').setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))

        async def end(reader, writer):
            await reader.read(10)

        async def text(reader, writer):
            await reader.read(10)
            writer.write(b'HTTP/1.1 302 Found\r\nLocation: http://warning.rt.ru\r\n\r\n')
            await writer.drain()
            await reader.read()

        async def alert(reader, writer):
            await reader.read(10)
            writer.write(b'\x15\x03\x03\x00\x02\x02\x70')        # fatal unrecognized_name
            await writer.drain()
            await reader.read()

        async def old(reader, writer):          # a ServerHello of TLS 1.0, byte by byte
            await reader.read(10)
            hello = b'\x03\x01' + bytes(32) + b'\0\x00\x2f\0'
            for byte in b'\x16\x03\x01\0\x2a\x02\0\0\x26' + hello:
                writer.write(bytes([byte]))
                await writer.drain()
            await reader.read()

        for handler, outcome in ((hold, 'timeout'), (reset, 'reset'), (end, 'reset'), (text, 'not_tls'),
                                 (alert, 'alert'), (old, 'alert')):
            visit = await self.visit(handler, secure=True, timeout=1 if outcome == 'timeout' else 3)
            self.assertEqual(visit, Visit('ok', outcome), handler.__name__)
            self.assertIs(visit.early, handler is alert)        # The old server has spoken before it was refused.
        for context, outcome in ((self.foreign, 'untrusted'), (self.expired, 'expired')):
            self.assertEqual(await self.visit(hold, context), Visit('ok', outcome))
        async with self.serve(hold, self.site) as (_, port):
            visit = await self.local(((A, 443), port)).visit(A, 443, 'other.example.org', timeout=5)
            self.assertEqual(visit, Visit('ok', 'mismatch'))
        self.assertEqual(await self.local().visit(A, 443, HOST, timeout=5), Visit('refused'))

    async def test_public_roots_are_required_whatever_the_environment_says(self):
        class Direct(net.Network):
            def _address(self, ip, port):
                return '127.0.0.1', target

        async def hold(reader, writer):
            await reader.read()
        net._context.cache_clear()
        self.addCleanup(net._context.cache_clear)
        async with self.serve(hold, self.site) as (_, target):
            with mock.patch.dict(os.environ, SSL_CERT_FILE=str(self.root), HTTPS_PROXY='http://127.0.0.1:1'):
                self.assertEqual(await Direct().visit(A, 443, HOST, timeout=5), Visit('ok', 'untrusted'))
                self.assertEqual(await Direct().doh(HOST, timeout=5), DNS('untrusted'))

    async def test_certificate_of_a_middlebox(self):
        async def hold(reader, writer):
            await reader.read()
        async with self.serve(hold, self.foreign) as (_, port):
            network = self.local(((A, 443), port))
            own = await network.certificate(A, 443, HOST, timeout=5)
            self.assertEqual((own.issuer, own.covers, len(own.leaf)), ('CN=box.test', True, 64))
            self.assertFalse((await network.certificate(A, 443, d.NEUTRAL, timeout=5)).covers)
        self.assertIsNone(await self.local().certificate(A, 443, HOST, timeout=5))

    async def test_a_malformed_certificate_does_not_break_the_diagnosis(self):
        async def hold(reader, writer):
            await reader.read()
        raw = _issue(self.folder.name, [HOST], unknown=('1.2.3.4', '1.2.3.5'))[2].read_bytes()
        key, mark, body = raw.partition(b'-----BEGIN CERTIFICATE-----')
        der = base64.b64decode(body.partition(b'-----END')[0])
        twice = der.replace(b'\x06\x03\x2a\x03\x05', b'\x06\x03\x2a\x03\x04')      # one extension two times
        self.assertNotEqual(der, twice)
        path = Path(self.folder.name) / 'malformed.pem'
        path.write_bytes(key + mark + b'\n' + base64.encodebytes(twice) + b'-----END CERTIFICATE-----\n')
        async with self.serve(hold, _server_context(path)) as (_, port), \
                self.serve(self.resolver((A,)), self.site) as (_, doh):
            network = self.local(((A, 443), port), (('1.1.1.1', 443), doh), (('8.8.8.8', 443), doh))
            self.assertFalse((await network.certificate(A, 443, HOST, timeout=3)).covers)
            report = await d.diagnose(HOST, network=network, timeout=3)
            self.assertEqual((report.code, report.confidence), ('tls_intercepted', 'low'), report.evidence)

    async def test_damaged_answers_never_raise(self):
        random = Random(20261222)
        dns = _dns_reply(net._dns_packet(HOST, 1), (A,))
        whole = (b'HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nTransfer-Encoding: chunked\r\nRetry-After: 3\r\n'
                 b'Alt-Svc: h3=":443"\r\nLocation: http://a/\r\n\r\n5\r\nabcde\r\n0\r\n\r\n',
                 b'HTTP/1.1 200 OK\r\nContent-Type: application/dns-message\r\nContent-Length: '
                 + str(len(dns)).encode() + b'\r\n\r\n' + dns)

        async def damaged(reader, writer):
            await reader.read(100)
            data = bytearray(random.choice(whole))
            for _ in range(random.randint(1, 5)):
                index = random.randrange(len(data))
                data[index:index + random.randrange(4)] = random.randbytes(random.randrange(4))
            writer.write(data)
            await writer.drain()
        async with self.serve(damaged, self.site) as (_, secure), self.serve(damaged) as (_, plain):
            network = self.local(((A, 443), secure), ((A, 80), plain), (('1.1.1.1', 443), secure))
            for _ in range(8):
                results = await asyncio.gather(
                    network.visit(A, 443, HOST, timeout=3), network.visit(A, 80, HOST, secure=False, timeout=3),
                    network.doh(HOST, timeout=3))
                self.assertEqual([type(item) for item in results], [Visit, Visit, DNS])

    async def test_a_write_after_a_fatal_alert_ends_the_probe(self):
        stream = net._Stream(None, None)
        stream.tls = mock.Mock(write=mock.Mock(side_effect=ssl.SSLError(1, 'closed')))
        with self.assertRaises(net._Stop) as caught:
            await stream.send(b'x')
        self.assertEqual(caught.exception.outcome, 'reset')

    def test_windows_event_loop_errors(self):
        class Raw(OSError):
            winerror = 0
        for code, outcome in ((121, 'timeout'), (1231, 'unreachable'), (1232, 'unreachable'), (1234, 'refused'),
                              (64, 'reset'), (5, 'error')):
            error = Raw(22, 'x')
            error.winerror = code
            self.assertEqual(net._socket_outcome(error), outcome)

    async def test_doh(self):
        asked = []
        async with self.serve(self.resolver((A, B), asked), self.site) as (_, port):
            network = self.local((('1.1.1.1', 443), port))
            self.assertEqual(await network.doh(HOST, timeout=5), DNS('ok', (A, B)))
        head, query = asked[0]
        self.assertTrue(head.startswith(b'POST /dns-query HTTP/1.1\r\nHost: 1.1.1.1\r\n'))
        self.assertEqual(query, b'\0\0\1\0\0\1' + bytes(6) + b'\x04site\x07example\x03org\0\0\1\0\1')
        self.assertEqual(len(asked), 1)
        asked.clear()
        async with self.serve(self.resolver(('2606:4700::1',), asked), self.site) as (server, port):
            network = self.local((('1.1.1.1', 443), port))
            self.assertEqual(await network.doh(HOST, timeout=5), DNS('ok', ('2606:4700::1',)))
            self.assertEqual([query[-3] for _, query in asked], [1, 28])        # both over one connection
        asked.clear()
        async with self.serve(self.resolver((A, '2606:4700::1'), asked), self.site) as (_, port):
            six = net.RESOLVERS6[0][0]
            network = self.local(((six, 443), port))
            self.assertEqual(await network.doh(HOST, six, timeout=5), DNS('ok', ('2606:4700::1',)))
            self.assertIn(b'\r\nHost: [2606:4700:4700::1111]\r\n', asked[0][0])
        async with self.serve(self.resolver((A,)), self.foreign) as (_, port):
            self.assertEqual(await self.local((('1.1.1.1', 443), port)).doh(HOST, timeout=5), DNS('untrusted'))
        async with self.serve(self.http(b'HTTP/1.1 403 No\r\nContent-Length: 0\r\n\r\n'), self.site) as (_, port):
            self.assertEqual(await self.local((('1.1.1.1', 443), port)).doh(HOST, timeout=5), DNS('http_error'))

    async def test_dns_messages(self):
        query = net._dns_packet(HOST, 1)
        name = query[12:-4]
        answer = b'\xc0\x0c' + struct.pack('!HHIH', 1, 1, 60, 4) + b'\x68\x14\x01\x01'
        good = b'\0\0\x81\x80' + struct.pack('!4H', 1, 1, 0, 0) + query[12:]
        self.assertEqual(net._dns_result(good + answer, HOST, 1), DNS('ok', (A,)))
        self.assertEqual(net._dns_result(b'\0\0\x81\x83' + good[4:] + answer, HOST, 1), DNS('nxdomain'))
        self.assertEqual(net._dns_result(b'\0\0\x81\x82' + good[4:] + answer, HOST, 1), DNS('dns_error'))
        for broken in (b'', good, good + answer[:-1], b'\0\0\x01\0' + good[4:] + answer, b'\0\1' + good[2:] + answer,
                       b'\0\0\x83\x80' + good[4:] + answer):
            self.assertEqual(net._dns_result(broken, HOST, 1), DNS('invalid'))
        self.assertEqual(net._dns_result(good + answer, 'other.example.org', 1), DNS('invalid'))
        other = b'\x01x\0' + struct.pack('!HHIH', 1, 1, 60, 4) + b'\x01\x02\x03\x04'
        self.assertEqual(net._dns_result(good + other, HOST, 1), DNS('no_data'))        # an unrelated record
        loop = name + struct.pack('!HHIH', 5, 1, 60, 2) + b'\xc0\x0c'
        self.assertEqual(net._dns_result(good + loop, HOST, 1), DNS('invalid'))
        alias = b'\xc0\x0c' + struct.pack('!HHIH', 5, 1, 60, 3) + b'\x01x\0'
        two = b'\0\0\x81\x80' + struct.pack('!4H', 1, 2, 0, 0) + query[12:]
        self.assertEqual(net._dns_result(two + alias + other, HOST, 1), DNS('ok', ('1.2.3.4',)))

    async def test_system_dns(self):
        self.assertIn('127.0.0.1', (await net.Network().system_dns('localhost', timeout=2)).addresses)
        for error, outcome in ((socket.gaierror(socket.EAI_NONAME, 'x'), 'not_found'),
                               (socket.gaierror(socket.EAI_AGAIN, 'x'), 'dns_error')):
            with mock.patch.object(socket, 'getaddrinfo', side_effect=error):
                self.assertEqual(await net.Network().system_dns(HOST, timeout=2), DNS(outcome))
        self.assertTrue(net._routed('127.0.0.1'))
        both = [(family, 1, 6, '', (ip, 0)) for family, ip in ((2, A), (30, '2606:4700::1'))]
        for routed, expected in (((A,), (A,)), (('2606:4700::1',), ('2606:4700::1',)), ((), (A, '2606:4700::1'))):
            with (mock.patch.object(socket, 'getaddrinfo', return_value=both),
                  mock.patch.object(net, '_routed', routed.__contains__)):
                self.assertEqual(await net.Network().system_dns(HOST, timeout=2), DNS('ok', expected))
        release = threading.Event()
        with mock.patch.object(socket, 'getaddrinfo', side_effect=lambda *a, **k: release.wait(5) and []):
            self.assertEqual(await net.Network().system_dns(HOST, timeout=0.05), DNS('timeout'))
            self.assertTrue(all(thread.daemon for thread in threading.enumerate() if thread.name == 'unblock-dns'))
            release.set()

    async def test_diagnosis_through_a_middlebox(self):
        big = self.http(b'HTTP/1.1 200 OK\r\nContent-Length: 90000\r\n\r\n' + b'x' * 90000)
        plain = self.http(b'HTTP/1.1 301 Moved\r\nLocation: https://site.example.org/\r\nContent-Length: 0\r\n\r\n')
        async with (self.serve(big, self.site) as (_, site), self.serve(plain) as (_, plain_port),
                    self.serve(self.resolver((A,)), self.site) as (_, doh)):
            async def case(options, timeout):
                async with self.serve(self.dpi(site, **options)) as (_, port):
                    network = self.local(((A, 443), port), ((A, 80), plain_port),
                                         (('1.1.1.1', 443), doh), (('8.8.8.8', 443), doh))
                    return await d.diagnose(HOST, network=network, timeout=timeout)

            cases = ((dict(blocked=HOST.encode()), 5, 'sni_blocked', 'reset'),
                     (dict(blocked=HOST.encode(), drop=True), 1.2, 'sni_blocked', 'timeout'),
                     (dict(limit=20000), 1.2, 'throttled', 'stalled'), ({}, 5, 'ok', 'ok'))
            reports = await asyncio.gather(*(case(options, timeout) for options, timeout, _, _ in cases))
            for (options, _, code, stage), report in zip(cases, reports):
                with self.subTest(options):
                    self.assertEqual((report.code, report.confidence), (code, 'high'), report.evidence)
                    self.assertTrue(report.saw('site', stage), report.evidence)
                    self.assertEqual(report.addresses, (A,))

    async def test_an_address_punished_after_the_name(self):
        front = []

        async def punish(reader, writer):
            self.assertIn(HOST.encode(), await reader.read(65536))
            front[0].close()                    # from now on nobody answers at this address
            writer.get_extra_info('socket').setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
        plain = self.http(b'HTTP/1.1 301 Moved\r\nContent-Length: 0\r\n\r\n')
        async with (self.serve(punish) as (server, port), self.serve(plain) as (_, plain_port),
                    self.serve(self.resolver((A,)), self.site) as (_, doh)):
            front.append(server)
            network = self.local(((A, 443), port), ((A, 80), plain_port), (('1.1.1.1', 443), doh),
                                 (('8.8.8.8', 443), doh))
            report = await d.diagnose(HOST, network=network, timeout=5)
        self.assertEqual((report.code, report.confidence), ('sni_blocked', 'medium'), report.evidence)
        self.assertTrue(report.saw('site_neutral_name', 'refused'), report.evidence)

    async def test_cancellation_closes_every_connection(self):
        async def hold(reader, writer):
            await reader.read()

        async def until(condition):
            async with asyncio.timeout(5):
                while not condition():
                    await asyncio.sleep(0.01)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always', ResourceWarning)
            async with self.serve(hold) as (server, port):
                idle = len(asyncio.all_tasks())     # On Windows a listening server has a task of its own.
                network = self.local(((A, 443), port), (('1.1.1.1', 443), port), (('8.8.8.8', 443), port))
                task = asyncio.create_task(d.diagnose(HOST, network=network, timeout=5))
                await until(lambda: len(server.accepted) == 2)      # both DoH handshakes are waiting
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                await until(lambda: len(server.finished) == 2 and len(asyncio.all_tasks()) == idle)
            gc.collect()
        self.assertEqual([str(item.message) for item in caught if 'transport' in str(item.message)], [])


class _Datagram(asyncio.DatagramProtocol):
    def __init__(self, reply):
        self.reply, self.received = reply, []

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, address):
        self.received.append(data)
        for item in self.reply(data, len(self.received)) or ():
            self.transport.sendto(item, address)


class Quic(unittest.IsolatedAsyncioTestCase):
    async def ask(self, reply, name=HOST, timeout=1.5):
        transport, protocol = await asyncio.get_running_loop().create_datagram_endpoint(
            lambda: _Datagram(reply), ('127.0.0.1', 0))
        try:
            network = Local(None, {(A, 443): transport.get_extra_info('sockname')[1]})
            return await network.quic(A, 443, name, timeout=timeout), protocol.received
        finally:
            transport.close()

    def test_client_initial_matches_rfc_9001(self):
        """Appendix A.2: the same connection ID, packet number and payload give the published packet."""
        payload = bytes.fromhex(
            '060040f1010000ed0303ebf8fa56f12939b9584a3896472ec40bb863cfd3e86804fe3a47f06a2b69484c000004130113'
            '02010000c000000010000e00000b6578616d706c652e636f6dff01000100000a00080006001d00170018001000070005'
            '04616c706e000500050100000000003300260024001d00209370b2c9caa47fbabaf4559fedba753de171fa71f50f1ce1'
            '5d43e994ec74d748002b0003020304000d0010000e0403050306030203080408050806002d00020101001c0002400100'
            '3900320408ffffffffffffffff05048000ffff07048000ffff0801100104800075300901100f088394c8f03e51570806'
            '048000ffff')
        packet = net._seal(bytes.fromhex('8394c8f03e515708'), b'', payload, 2)
        self.assertEqual(len(packet), 1200)
        self.assertEqual(packet[:48].hex(), 'c000000001088394c8f03e5157080000449e7b9aec34d1b1c98dd7689fb8ec11'
                                            'd242b123dc9bd8bab936b47d92ec356c')
        self.assertEqual(packet[-16:].hex(), 'e221af44860018ab0856972e194cd934')

    def test_client_hello_carries_the_name(self):
        hello = net._client_hello(HOST, b'12345678')
        self.assertEqual(int.from_bytes(hello[1:4]), len(hello) - 4)
        name = HOST.encode()
        self.assertIn(b'\0\0' + struct.pack('!HHBH', len(name) + 5, len(name) + 3, 0, len(name)) + name, hello)
        self.assertTrue(hello.endswith(b'\x0f\x0812345678'))
        self.assertNotIn(b'1.1.1.1', net._client_hello('', b''))

    async def test_any_reply_to_our_connection_counts(self):
        def initial(data, _):
            self.assertEqual((len(data), data[1:6]), (1200, b'\0\0\0\1\x08'))
            scid = data[15:23]
            return [b'\xc0\0\0\0\1\x08' + scid + b'\0' + b'x' * 30]
        self.assertEqual((await self.ask(initial))[0], 'answered')

    async def test_unrelated_datagrams_are_ignored(self):
        def noise(data, _):
            return [b'', b'\xc0\0\0\0\1\x08' + b'z' * 40, b'\x40' + data[15:23] + b'x' * 30]
        outcome, received = await self.ask(noise, timeout=0.3)
        self.assertEqual((outcome, len(received)), ('silent', 3))
        self.assertEqual(len(set(received)), 1)

    async def test_a_lost_datagram_is_sent_again(self):
        def second(data, number):
            if number == 2:
                return [b'\xc0\0\0\0\0\x08' + data[15:23] + b'\x08' + data[6:14] + b'\0\0\0\1']
        outcome, received = await self.ask(second, name=None)
        self.assertEqual((outcome, len(received)), ('answered', 2))
        self.assertEqual(received[0][1:5], b'\x0a\x1a\x2a\x3a')

    async def test_version_negotiation_must_echo_both_ids(self):
        def wrong(data, _):
            return [b'\xc0\0\0\0\0\x08' + data[15:23] + b'\x08' + b'z' * 8 + b'\0\0\0\1',
                    b'\xc0\0\0\0\0\x08' + data[15:23] + b'\x08' + data[6:14]]
        self.assertEqual((await self.ask(wrong, None, 0.3))[0], 'silent')

    async def test_closed_port(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        self.assertEqual(await Local(None, {(A, 443): port}).quic(A, 443, HOST, timeout=0.3), 'refused')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA'), 'no Mihomo core')
class LiveCore(unittest.TestCase):
    def test_a_real_quic_server_answers_both_probes(self):
        """Mihomo's Hysteria 2 listener runs quic-go: it decrypts our Initial or drops it silently."""
        from proxy_workbench.vpn.distribution import resolve_pinned

        binary = resolve_pinned(Path(os.environ['PROXY_WORKBENCH_TEST_CORE_DATA']))[0]
        with tempfile.TemporaryDirectory() as folder:
            pem = _issue(folder, [HOST])[2].read_text()
            key, _, certificate = pem.partition('-----BEGIN CERTIFICATE-----')
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.bind(('127.0.0.1', 0))
                port = sock.getsockname()[1]
            config = {'mode': 'direct', 'log-level': 'warning', 'ipv6': False, 'dns': {'enable': False}, 'listeners': [
                {'name': 'hy2', 'type': 'hysteria2', 'listen': '127.0.0.1', 'port': port, 'users': {'u': 'p'},
                 'certificate': '-----BEGIN CERTIFICATE-----' + certificate, 'private-key': key}]}
            path = Path(folder) / 'config.json'
            path.write_text(json.dumps(config))
            process = subprocess.Popen([str(binary), '-d', folder, '-f', str(path)], stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL)
            try:
                network = Local(None, {(A, 443): port})

                async def probe():
                    deadline = time.monotonic() + 8
                    while (first := await network.quic(A, 443, HOST, timeout=0.6)) != 'answered':
                        self.assertIsNone(process.poll())
                        self.assertLess(time.monotonic(), deadline)
                        await asyncio.sleep(0.1)
                    # The same bytes with one flipped bit no longer authenticate, so the answer above was earned.
                    seal = net._seal
                    with mock.patch.object(net, '_seal', lambda *a: seal(*a)[:-1] + bytes([seal(*a)[-1] ^ 1])):
                        damaged = await network.quic(A, 443, HOST, timeout=0.6)
                    return first, damaged, await network.quic(A, 443, timeout=3)

                self.assertEqual(run(probe()), ('answered', 'silent', 'answered'))
            finally:
                process.terminate()
                process.wait(5)


if __name__ == '__main__':
    unittest.main()
