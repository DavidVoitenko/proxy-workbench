"""Sealed protection (first server -> Cloudflare WARP -> site) and server identity quality.

Every test runs against loopback stubs or fake sessions. No real registration at Cloudflare and no external servers.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import nullcontext
from functools import partial
import hashlib
import hmac
import json
import os
from dataclasses import replace
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

from proxy_workbench.network import line_check
from proxy_workbench.unblock.connection import controller, runtime
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.service import (
    auto as service_auto,
    check as service_check,
    devices as service_devices,
    guard as service_guard,
    programs as service_programs,
    rules as service_rules,
    shield as service_shield,
    sites as service_sites,
    ways as service_ways,
)
REAL_EXIT_ADDRESS = service_auto.exit_address
from proxy_workbench.unblock.service.shield import Pair, Seen
from proxy_workbench.unblock.ways import desync, warp
from tests.support.web_support import ROOT, node_ok
from tests.unblock.service import test_unblock_auto as auto_base
from tests.unblock.service.test_unblock_service import link, until


def _b64(raw):
    return base64.b64encode(raw).decode('ascii')


CLIENT_KEY = _b64(X25519PrivateKey.from_private_bytes(b'\x11' * 32).private_bytes_raw())
SERVER_KEY = _b64(X25519PrivateKey.from_private_bytes(b'\x22' * 32).public_key().public_bytes_raw())


def make_account(**changes):
    values = dict(
        device_id='dev-sealed',
        token='tok-sealed',
        private_key=CLIENT_KEY,
        peer_key=SERVER_KEY,
        ipv4='172.16.0.2',
        ipv6='2606:4700:110:8a36::2',
        reserved=(12, 34, 56),
        servers=('162.159.192.1',),
        accepted='2026-12-23T00:00:00Z',
    )
    return warp.Account(**{**values, **changes})


def udp_node(name, server='198.51.100.7', port=443, source='public', kind='trojan', **options):
    if kind == 'trojan':
        base = dict(type='trojan', server=server, port=port, password=f'pw-{name}', udp=True, sni='s.example.org')
    elif kind == 'hysteria2':
        base = dict(type='hysteria2', server=server, port=port, password=f'pw-{name}', sni='s.example.org')
    elif kind == 'wireguard':
        base = {
            'type': 'wireguard', 'server': server, 'port': port, 'udp': True,
            'ip': '10.0.0.2', 'private-key': CLIENT_KEY, 'public-key': SERVER_KEY,
        }
    elif kind == 'ss':
        base = dict(type='ss', server=server, port=port, cipher='aes-128-gcm', password=f'pw-{name}', udp=True)
    elif kind == 'socks5':
        base = dict(type='socks5', server=server, port=port, udp=True)
    elif kind == 'http':
        base = dict(type='http', server=server, port=port)
    else:
        raise ValueError(kind)
    return Node.build({**base, **options}, name, source)


def addr(text, country=None, is_warp=False):
    found = service_auto.Address(text)
    found.country = country
    found.warp = is_warp
    return found


class WarpAccountAndMtuTests(unittest.TestCase):
    def test_via_server_defaults_false_and_loads_old_file(self):
        old_data = dict(
            version=1, device_id='dev-old', token='tok-old', private_key=CLIENT_KEY, peer_key=SERVER_KEY,
            ipv4='172.16.0.2', ipv6='2606:4700:110:8a36::2', reserved=[1, 2, 3],
            servers=['162.159.192.1'], ports=[2408, 500], kind='free', license='', accepted='2026-12-20T00:00:00Z',
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'warp.json'
            path.write_text(json.dumps(old_data), encoding='utf-8')
            path.chmod(0o600)
            loaded = warp.load(path)
            self.assertFalse(loaded.via_server)
            self.assertIn('via_server', loaded.public())
            self.assertFalse(loaded.public()['via_server'])
            self.assertNotIn(CLIENT_KEY, json.dumps(loaded.public()))

            direct_via_server = make_account(via_server=True)
            warp.save(direct_via_server, path)
            reloaded = warp.load(path)
            self.assertTrue(reloaded.via_server)
            self.assertTrue(reloaded.public()['via_server'])

    def test_via_server_rejects_non_bool(self):
        with self.assertRaises(UnblockError) as caught:
            make_account(via_server='yes')
        self.assertEqual(caught.exception.code, 'warp_invalid_account')

    def test_sealed_mtu_fits_outer_transport(self):
        self.assertEqual(warp.sealed_mtu(udp_node('wg', kind='wireguard')), 1200)
        self.assertEqual(warp.sealed_mtu(udp_node('wg-small', kind='wireguard', mtu=1240)), 1160)
        self.assertEqual(warp.sealed_mtu(udp_node('hy2', kind='hysteria2')), 1120)
        self.assertEqual(warp.sealed_mtu(udp_node('ss', kind='ss')), 1220)
        self.assertEqual(warp.sealed_mtu(udp_node('socks', kind='socks5')), 1220)
        self.assertEqual(warp.sealed_mtu(udp_node('tr', kind='trojan')), 1240)
        self.assertEqual(warp.sealed_mtu(udp_node('ss-uot', kind='ss', **{'udp-over-tcp': True})), 1240)
        mkcp = Node.build(dict(
            type='vmess', server='198.51.100.7', port=443, uuid='00000000-0000-0000-0000-000000000001',
            cipher='auto', network='mkcp', udp=True, **{'mkcp-opts': dict(mtu=1300)},
        ), 'mkcp', 'public')
        self.assertEqual(warp.sealed_mtu(mkcp), 1200)

    def test_sealed_node_has_no_masking_and_keeps_dns_inside(self):
        account = make_account()
        first = udp_node('tr', kind='trojan')
        node = warp.sealed_node(account, '162.159.192.1:2408', first, name='WARP 1')
        self.assertIsNone(node.options.get('amnezia-wg-option'))
        self.assertEqual(node.options.get('reserved'), [12, 34, 56])
        self.assertEqual(node.options.get('mtu'), 1240)
        self.assertIsNone(node.options.get('ipv6'))
        self.assertTrue(node.options.get('remote-dns-resolve'))
        self.assertEqual(node.options.get('dns'), ['1.1.1.1', '1.0.0.1'])


class SealedProfileTests(unittest.TestCase):
    def test_sealed_pair_routes_dns_and_warp_through_first_server(self):
        account = make_account()
        first = udp_node('First', '198.51.100.7', kind='trojan')
        inner = warp.sealed_node(account, '162.159.192.1:2408', first, name='WARP 1')
        ident = f'{first.key[:16]}:{inner.key[:16]}'
        config = profile.build(
            [first, inner],
            profile.Options(allow_public=True, strategy='fallback', pairs=[ident]),
            mixed_port=1, control_port=2, secret='-',
        )
        proxies = {row['name']: row for row in config['proxies']}
        self.assertIsNone(proxies['First'].get('dialer-proxy'))
        self.assertEqual(proxies['WARP 1']['dialer-proxy'], 'First')
        self.assertTrue(proxies['WARP 1']['remote-dns-resolve'])
        for group in config['proxy-groups']:
            self.assertNotIn('First', group['proxies'])
            self.assertNotIn('DIRECT', group['proxies'])
        self.assertFalse(any(rule.startswith('MATCH,DIRECT') for rule in config['rules']))
        self.assertTrue(all('#Open' in ns for ns in config['dns']['nameserver']))

    def test_non_udp_first_server_is_rejected(self):
        account = make_account()
        no_udp = udp_node('NoUdp', '198.51.100.7', kind='socks5', udp=False)
        inner = warp.node(account, '162.159.192.1:2408', mtu=1240, name='WARP 1')
        with self.assertRaises(UnblockError) as caught:
            profile.build(
                [no_udp, inner],
                profile.Options(allow_public=True, strategy='fallback', pairs=[f'{no_udp.key[:16]}:{inner.key[:16]}']),
                mixed_port=1, control_port=2, secret='-',
            )
        self.assertEqual(caught.exception.code, 'chain_needs_udp')

    def test_own_udp_server_and_warp_work_without_public_consent(self):
        account = make_account()
        own = udp_node('Mine', '198.51.100.7', source='personal', kind='trojan')
        inner = warp.sealed_node(account, '162.159.192.1:2408', own, name='WARP 1')
        config = profile.build(
            [own, inner],
            profile.Options(allow_public=False, strategy='fallback', pairs=[f'{own.key[:16]}:{inner.key[:16]}']),
            mixed_port=1, control_port=2, secret='-',
        )
        proxies = {row['name']: row for row in config['proxies']}
        self.assertEqual(proxies['WARP 1']['dialer-proxy'], 'Mine')


class SealedConsentAndRegistrationTests(auto_base.Case):
    def setUp(self):
        super().setUp()
        self.entry_node = udp_node('First', '198.51.100.7', source='public', kind='trojan')
        self.second_first = udp_node('First2', '192.0.2.77', source='public', kind='trojan')
        self.account_direct = make_account(via_server=False)
        self.account_via_server = make_account(device_id='dev-via', via_server=True)
        self.lists = [self.entry_node, self.second_first]
        self.opens |= {'First', 'First2', 'WARP 0', 'WARP 1'}

    def test_saving_sealed_never_ticks_use_warp(self):
        self.ok('save_options', shield='sealed')
        opts = self.ok('state')['options']
        self.assertEqual(opts['shield'], 'sealed')
        self.assertFalse(opts['use_warp'])

    def test_sealed_without_consent_fails_and_never_calls_cloudflare_or_falls_back(self):
        with mock.patch.object(warp, 'register', side_effect=AssertionError('must not register')):
            row = self.start(allow_public=True, shield='sealed', use_warp=False)
        self.assertEqual(row['state'], 'failed')
        self.assertEqual(row['code'], 'terms_required')
        self.assertFalse(self.view()['running'])
        self.assertEqual(self.ok('state')['shield']['level'], 'sealed')
        self.assertIsNone(self.ok('state')['shield']['now'])

    def test_wanted_skips_warp_when_hiding_or_sealed_without_connection(self):
        self.ok('save_options', use_warp=True, hide_address=True)
        self.assertNotIn('warp', service_ways.wanted(self.service))
        self.ok('save_options', hide_address=False, shield='sealed')
        self.assertNotIn('warp', service_ways.wanted(self.service))

    def test_warp_account_refuses_direct_registration_when_hiding_or_sealed(self):
        self.ok('save_options', use_warp=True, shield='sealed')
        with mock.patch.object(warp, 'http_fetch', side_effect=AssertionError('direct fetch forbidden')), \
                mock.patch.object(desync, 'Proxy', side_effect=AssertionError('desync direct forbidden')):
            with self.assertRaises(UnblockError) as caught:
                self.service.loop.run(service_ways.warp_account(self.service))
            self.assertEqual(caught.exception.code, 'shows_address')

    def test_direct_registration_reported_and_reregister_uses_server_proxy(self):
        warp.save(self.account_direct, self.service.folder / 'warp.json')
        state = self.ok('state')
        self.assertTrue(state['shield']['warp']['registered'])
        self.assertTrue(state['shield']['warp']['direct'])
        self.assertFalse(state['shield']['warp']['via_server'])

        # Without terms consent, reregister fails cleanly.
        refused = self.job('warp.reregister', accept_terms=False)
        self.assertEqual(refused['code'], 'terms_required')

        calls = []

        async def fake_remove(account, fetch=None):
            calls.append(('remove', fetch))

        async def fake_register(fetch=None, *, accept_terms=False, **kw):
            calls.append(('register', fetch))
            self.assertTrue(accept_terms)
            return make_account(device_id='dev-new', via_server=False)

        def fake_through(svc, cores, nodes, dns, stopped, *, remove_old=None, path=None):
            fetch = partial(warp.http_fetch, proxy='http://user:pass@127.0.0.1:49999', timeout=10.0)
            async def _run():
                if remove_old is not None:
                    await warp.remove(remove_old, fetch=fetch)
                account = await warp.register(fetch, accept_terms=True)
                saved = warp.Account(**{**account.__dict__, 'via_server': True})
                warp.save(saved, path or svc.folder / 'warp.json')
                return saved
            return asyncio.run(_run())

        self.ok('save_options', allow_public=True, use_warp=True, shield='sealed')
        self.service.store.save_public([self.entry_node, self.second_first])
        with mock.patch.object(warp, 'remove', fake_remove), \
                mock.patch.object(warp, 'register', fake_register), \
                mock.patch.object(service_shield, 'register_through_servers', fake_through), \
                mock.patch.object(controller, 'Cores', lambda data: nullcontext()):
            row = self.job('warp.reregister', accept_terms=True)
        self.assertEqual(row['state'], 'done', row)
        self.assertTrue(row['result']['via_server'])
        self.assertEqual([kind for kind, _ in calls], ['remove', 'register'])
        for _, fetch in calls:
            self.assertIsNotNone(fetch)
            self.assertIn('127.0.0.1:', fetch.keywords.get('proxy', ''))
        loaded = warp.load(self.service.folder / 'warp.json')
        self.assertEqual(loaded.device_id, 'dev-new')
        self.assertTrue(loaded.via_server)
        self.assertFalse(self.ok('state')['shield']['warp']['direct'])


class SealedSearchAndProofTests(auto_base.Case):
    def setUp(self):
        super().setUp()
        self.entry_node = udp_node('First', '198.51.100.7', source='public', kind='trojan')
        self.first2 = udp_node('First2', '192.0.2.77', source='public', kind='trojan')
        self.account = make_account(via_server=True)
        self.warp1 = warp.sealed_node(self.account, '162.159.192.1:2408', self.entry_node, name='WARP 0')
        self.warp2 = warp.sealed_node(self.account, '162.159.193.2:2408', self.first2, name='WARP 1')
        self.pairs = [
            Pair(Seen(self.entry_node, 40, None, '198.51.100.7', 'PL'), Seen(self.warp1, 90, None, '104.28.1.1', 'PL', warp=True)),
            Pair(Seen(self.first2, 60, None, '192.0.2.77', 'NL'), Seen(self.warp2, 110, None, '104.28.2.2', 'NL', warp=True)),
        ]
        self.opens |= {'First', 'First2', 'WARP 0', 'WARP 1'}
        self.exits.update({
            None: addr('192.0.2.50', 'AT', False),
            'WARP 0': addr('104.28.1.1', 'PL', True),
            'WARP 1': addr('104.28.2.2', 'NL', True),
        })
        self.apart = True
        self.lists = [self.entry_node, self.first2]

        def run_sealed(search, firsts, *, account=None, register_through=None, want=4):
            if account is None and register_through is not None:
                account = register_through(None, [Seen(f, 40, None, f.server, 'PL') for f in firsts[:1]])
            found = [p for p in self.pairs if not search.shield.away(p.second.node)]
            if not found:
                raise UnblockError('no_pair')
            return found

        async def live(sites, wanted, port, account=None):
            return dict.fromkeys(wanted, None if self.sessions[-1].now else 'site_unreachable')

        async def separate(auto):
            return self.apart

        async def exit_address(proxy=None, *, allow_warp=False):
            session = self.sessions[-1] if proxy else None
            found = self.exits.get(session.now.name if session else None)
            if found is not None and getattr(found, 'warp', False) and not allow_warp:
                return None
            return found

        for patch in (
            mock.patch.object(service_auto, 'exit_address', exit_address),
            mock.patch.object(service_shield.SealedSearch, 'run', run_sealed),
            mock.patch.object(service_sites.Sites, 'live', live),
            mock.patch.object(service_auto.Auto, '_separate', separate),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def test_exit_address_warp_flag(self):
        class FakeResp:
            status_code = 200
            text = 'ip=104.28.1.1\nloc=DE\nwarp=on\n'

        class FakeClient:
            def __init__(self, **kw):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                pass

            async def get(self, url):
                return FakeResp()

        import httpx
        with mock.patch.object(httpx, 'AsyncClient', FakeClient):
            self.assertIsNone(self.service.loop.run(REAL_EXIT_ADDRESS(allow_warp=False)))
            found = self.service.loop.run(REAL_EXIT_ADDRESS(allow_warp=True))
            self.assertEqual(str(found), '104.28.1.1')
            self.assertEqual(found.country, 'DE')
            self.assertTrue(found.warp)

    def test_sealed_search_rules_allow_same_country_and_require_warp(self):
        search = service_shield.SealedSearch.__new__(service_shield.SealedSearch)
        search.asn, search._signs, search.own_address = None, {}, '192.0.2.50'
        search.service = mock.Mock(options=lambda: dict(avoid_countries=[]), private={})
        search.settings = dict(country='PL', entry_country='')
        first = Seen(self.entry_node, 40, None, '198.51.100.7', 'PL')
        # First server in Cloudflare range is rejected.
        self.assertEqual(search._first(Seen(self.entry_node, 40, None, '104.16.1.1', 'PL')), 'one_owner')
        # Same country as target exit is allowed for first server in sealed mode.
        self.assertIsNone(search._first(first))
        # Second (WARP) in same country is allowed when warp=True.
        self.assertIsNone(search._second(first, Seen(self.warp1, 90, None, '104.28.1.1', 'PL', warp=True)))
        # Without warp=True, rejected.
        self.assertEqual(search._second(first, Seen(self.warp1, 90, None, '104.28.1.1', 'PL', warp=False)), 'address_visible')
        # Same IP as own address or first server rejected.
        self.assertEqual(search._second(first, Seen(self.warp1, 90, None, '192.0.2.50', 'PL', warp=True)), 'address_visible')
        self.assertEqual(search._second(first, Seen(self.warp1, 90, None, '198.51.100.7', 'PL', warp=True)), 'one_owner')

    def test_sealed_registers_through_first_server_and_proves_before_connected(self):
        registered = []

        def fake_reg(service, cores, first_nodes, dns, stopped, *, remove_old=None, path=None):
            registered.append([n.name for n in first_nodes])
            warp.save(self.account, path or service.folder / 'warp.json')
            return self.account

        with mock.patch.object(service_shield, 'register_through_servers', fake_reg):
            row = self.start(allow_public=True, shield='sealed', use_warp=True)
        self.assertEqual(row['result'], dict(way='sealed'), row)
        self.assertEqual(len(registered), 1)
        state = self.ok('state')
        self.assertEqual(state['session']['way'], 'sealed')
        self.assertEqual(state['shield']['now'], 'sealed')
        self.assertTrue(state['shield']['pair']['exit']['warp'])
        self.assertEqual(state['shield']['pair']['entry']['country'], 'PL')
        self.assertEqual(state['shield']['pair']['exit']['country'], 'PL')
        self.assertNotIn('198.51.100', json.dumps(state['shield']))

    def test_sealed_never_falls_back_when_pair_breaks(self):
        warp.save(self.account, self.service.folder / 'warp.json')
        self.assertEqual(self.start(allow_public=True, shield='sealed', use_warp=True)['result'], dict(way='sealed'))
        # Both sealed exits fail: connection must go blocked with kill switch on, never fall back to 'one'.
        self.opens -= {'WARP 0', 'WARP 1'}
        self.sessions[-1].settle()
        until(lambda: self.view()['phase'] == 'blocked' or self.ok('state')['shield']['now'] is None, 10)
        view = self.view()
        self.assertNotEqual(view['way'], 'public')
        self.assertNotEqual(view['way'], 'key')
        self.assertTrue(view['kill_switch'])
        self.assertEqual(self.ok('state')['shield']['level'], 'sealed')

    def test_sealed_features_and_self_check(self):
        warp.save(self.account, self.service.folder / 'warp.json')
        self.ok('save_options', mode='blocked', domains=['a.test'])
        self.assertEqual(self.start(allow_public=True, shield='sealed', use_warp=True)['result'], dict(way='sealed'))
        # Forced to mode='all' and rules report shield.
        self.assertEqual(self.view()['mode'], 'all')
        with mock.patch.object(service_rules, 'told_apart', return_value=True):
            self.assertEqual(self.ok('state')['saved']['rules']['waits'], 'shield')
        # Rotation refuses on sealed.
        self.assertEqual(self.service.many.turn.among(), ([], 'shield'))
        # TV sharing sees connected sealed port once proved.
        self.assertEqual(service_devices._upstream(self.service), (self.view()['port'], True))
        # guard.own treats WARP as a stranger.
        self.assertFalse(self.service.guard.own(self.warp1))
        # Self check treats warp=True under sealed as address='ok' when different from own IP.
        warp_exit = line_check.Seen('104.28.1.1')
        warp_exit.warp = True
        look = service_check._Look(self.service, self.view(), [], 'j1')
        look.exit = mock.AsyncMock(return_value=(warp_exit, 'PL'))
        with mock.patch.object(self.service.auto, 'own_address', mock.AsyncMock(return_value='192.0.2.50')), \
                mock.patch.object(line_check, 'owner', mock.AsyncMock(return_value=(13335, 'Cloudflare'))), \
                mock.patch.object(line_check, 'lookups', mock.AsyncMock(return_value=[])), \
                mock.patch.object(line_check, 'seen', mock.AsyncMock(return_value=(None, None))):
            self.service.loop.run(service_check._leaks(look, None))
        self.assertEqual(look.now['leaks']['rows']['address'], 'ok')


class ServerIdentityQualityTests(auto_base.Case):
    def test_transport_quality_and_proven_classification(self):
        checked_nodes = [
            Node.build(dict(type='vless', server='198.51.100.1', port=443, uuid='00000000-0000-0000-0000-000000000001',
                            tls=True, **{'reality-opts': {'public-key': SERVER_KEY}}), 'reality', 'public'),
            udp_node('tls-ok', kind='trojan', source='public'),
            udp_node('wg', kind='wireguard', source='public'),
            udp_node('ss-own-aead', kind='ss', source='personal', cipher='aes-128-gcm'),
            udp_node('ss-own-2022', kind='ss', source='personal', cipher='2022-blake3-aes-128-gcm', password=CLIENT_KEY),
        ]
        for node in checked_nodes:
            self.assertTrue(profile.proven(node), node.name)
            self.assertEqual(profile.transport_quality(node), 'checked', node.name)

        unverified_nodes = [
            udp_node('tls-skip', kind='trojan', source='public', **{'skip-cert-verify': True}),
            udp_node('ss-public', kind='ss', source='public', cipher='aes-128-gcm'),
            udp_node('ss-own-rc4', kind='ss', source='personal', cipher='rc4-md5'),
        ]
        for node in unverified_nodes:
            self.assertFalse(profile.proven(node), node.name)
            self.assertEqual(profile.transport_quality(node), 'unverified', node.name)

        plain_nodes = [
            udp_node('plain-http', kind='http', source='public'),
            udp_node('plain-socks', kind='socks5', source='public'),
        ]
        for node in plain_nodes:
            self.assertFalse(profile.proven(node), node.name)
            self.assertEqual(profile.transport_quality(node), 'plain', node.name)

    def test_rank_prefers_checked_within_300_ms(self):
        checked = udp_node('Checked', '198.51.100.1', source='public', kind='trojan')
        unchecked = udp_node('Unchecked', '198.51.100.2', source='public', kind='trojan', **{'skip-cert-verify': True})
        rows = [controller.Result(unchecked, 100), controller.Result(checked, 380)]
        self.assertEqual([r.node.name for r in controller.rank(rows)], ['Checked', 'Unchecked'])
        # Exact 300 ms difference still prefers checked.
        rows = [controller.Result(unchecked, 100), controller.Result(checked, 400)]
        self.assertEqual([r.node.name for r in controller.rank(rows)], ['Checked', 'Unchecked'])
        # 301 ms faster lets unchecked win.
        rows = [controller.Result(unchecked, 99), controller.Result(checked, 400)]
        self.assertEqual([r.node.name for r in controller.rank(rows)], ['Unchecked', 'Checked'])

    def test_checked_only_option_defaults_false_and_filters_unchecked(self):
        self.assertFalse(self.ok('state')['options']['checked_only'])
        self.ok('save_options', checked_only=True)
        self.assertTrue(self.ok('state')['options']['checked_only'])
        checked = udp_node('Checked', '198.51.100.1', source='public', kind='trojan')
        unchecked = udp_node('Unchecked', '198.51.100.2', source='public', kind='trojan', **{'skip-cert-verify': True})
        filtered = service_rules.allowed(self.service, [checked, unchecked], self.service.options())
        self.assertEqual([n.name for n in filtered], ['Checked'])

        # Even if only unchecked opens, sites.choose refuses when checked_only=True.
        self.opens = {'Unchecked'}
        with self.assertRaises(UnblockError) as caught:
            self.service.sites.choose([unchecked], {**self.service.options(), 'ladder': True, 'needed': ['a.test']},
                                      profile.Options(allow_public=True), lambda: False)
        self.assertEqual(caught.exception.code, 'sites_not_open')


class TextsStyleTests(unittest.TestCase):
    def _catalog(self, lang):
        uri = json.dumps((ROOT / f'frontend/app/{lang}.mjs').as_uri())
        return json.loads(node_ok(f'import({uri}).then(m => process.stdout.write(JSON.stringify(m.default)));'))

    def test_seal_texts_match_rules_and_languages(self):
        en, ru = self._catalog('en'), self._catalog('ru')
        en_seal = {k: v for k, v in en.items() if k.startswith('workspace.unblock.seal.')}
        ru_seal = {k: v for k, v in ru.items() if k.startswith('workspace.unblock.seal.')}
        self.assertTrue(en_seal)
        self.assertEqual(set(en_seal), set(ru_seal))
        for lang, rows in (('en', en_seal), ('ru', ru_seal)):
            for key, text in rows.items():
                self.assertNotIn('!', text, (lang, key))
                self.assertNotIn('\u2014', text, (lang, key))
        self.assertEqual(ru_seal['workspace.unblock.seal.title'], 'Закрытая')
        self.assertEqual(ru_seal['workspace.unblock.seal.text'],
                         'Бесплатный сервер и за ним сеть Cloudflare. Владелец сервера не видит, какие сайты вы открываете, а Cloudflare не видит ваш адрес.')
        self.assertEqual(en_seal['workspace.unblock.seal.title'], 'Sealed')
        self.assertEqual(en_seal['workspace.unblock.seal.text'],
                         'A free server and the network of Cloudflare behind it. The owner of the server does not see which sites you open, and Cloudflare does not see your address.')


class _SingleEndpointWireGuardPeer:
    """Loopback UDP WireGuard responder that replies only to the last endpoint per client key."""

    def __init__(self):
        self.private = X25519PrivateKey.from_private_bytes(b'\x22' * 32)
        self.public = self.private.public_key().public_bytes_raw()
        self.last_addr = {}
        self.stolen = 0
        self.lock = threading.Lock()
        self.handshakes = []
        self.together = 0           # So many handshakes come before the first answer.
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(('127.0.0.1', 0))
        self.sock.settimeout(0.05)
        self.port = self.sock.getsockname()[1]
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    @staticmethod
    def _h(*parts):
        return hashlib.blake2s(b''.join(parts)).digest()

    @staticmethod
    def _kdf(key, value, count):
        prk = hmac.digest(key, value, 'blake2s')
        first = hmac.digest(prk, b'\x01', 'blake2s')
        second = hmac.digest(prk, first + b'\x02', 'blake2s')
        return (first, second, hmac.digest(prk, second + b'\x03', 'blake2s'))[:count]

    def _mac(self, public, body):
        return hashlib.blake2s(body, key=self._h(b'mac1----', public), digest_size=16).digest()

    def _handle_init(self, packet, addr):
        body = packet[:1] + bytes(3) + packet[4:]
        if len(body) != 148 or body[0] != 1 or body[116:132] != self._mac(self.public, body[:116]) or any(body[132:]):
            return None
        index, ephemeral, sealed, stamp = body[4:8], body[8:40], body[40:88], body[88:116]
        chain = self._h(b'Noise_IKpsk2_25519_ChaChaPoly_BLAKE2s')
        digest = self._h(self._h(self._h(chain, b'WireGuard v1 zx2c4 Jason@zx2c4.com'), self.public), ephemeral)
        chain, = self._kdf(chain, ephemeral, 1)
        chain, key = self._kdf(chain, self.private.exchange(X25519PublicKey.from_public_bytes(ephemeral)), 2)
        static = ChaCha20Poly1305(key).decrypt(bytes(12), sealed, digest)
        digest = self._h(digest, sealed)
        chain, key = self._kdf(chain, self.private.exchange(X25519PublicKey.from_public_bytes(static)), 2)
        ChaCha20Poly1305(key).decrypt(bytes(12), stamp, digest)
        chain, digest = chain, self._h(digest, stamp)
        own = X25519PrivateKey.generate()
        public = own.public_key().public_bytes_raw()
        chain, = self._kdf(chain, public, 1)
        for peer in (ephemeral, static):
            chain, = self._kdf(chain, own.exchange(X25519PublicKey.from_public_bytes(peer)), 1)
        chain, extra, key = self._kdf(chain, bytes(32), 3)
        digest = self._h(self._h(digest, public), extra)
        reply = b'\x02\0\0\0' + b'SRVR' + index + public + ChaCha20Poly1305(key).encrypt(bytes(12), b'', digest)
        reply += self._mac(static, reply) + bytes(16)
        with self.lock:
            self.last_addr[static] = addr
            self.handshakes.append((static, addr))
        return static, reply

    def _serve(self):
        pending = []
        while not self._stop.is_set():
            try:
                data, addr = self.sock.recvfrom(2048)
            except TimeoutError:
                if len(self.handshakes) < self.together:
                    continue            # Both have asked before anybody is answered, on a slow machine too.
                now = time.monotonic()
                due, pending = [p for p in pending if p[0] <= now], [p for p in pending if p[0] > now]
                for _, static, orig_addr, reply in due:
                    with self.lock:
                        target = self.last_addr.get(static, orig_addr)
                        if target != orig_addr:
                            self.stolen += 1
                    self.sock.sendto(reply, target)
                continue
            except OSError:
                return
            try:
                parsed = self._handle_init(data, addr)
            except Exception:
                continue
            if parsed is None:
                continue
            static, reply = parsed
            pending.append((time.monotonic() + 0.08, static, addr, reply))
        for _, static, orig_addr, reply in pending:
            with self.lock:
                target = self.last_addr.get(static, orig_addr)
                if target != orig_addr:
                    self.stolen += 1
            try:
                self.sock.sendto(reply, target)
            except OSError:
                pass

    def close(self):
        self._stop.set()
        self.sock.close()
        self._thread.join(2)


def _udp_handshake(priv_key, peer_key, port, timeout=1.0):
    hs = warp.Handshake(priv_key, peer_key)
    deadline = time.monotonic() + timeout
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(('127.0.0.1', 0))
        s.sendto(hs.packet, ('127.0.0.1', port))
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return False
            s.settimeout(left)
            try:
                data, _ = s.recvfrom(2048)
            except TimeoutError:
                return False
            if hs.accepts(data):
                return True


class _DummyCore:
    def __init__(self, cores):
        self.controller = controller.Controller(1, 's')
        self.secret = 's'

    def listen(self, port):
        pass

    def close(self):
        pass


_SEALED_FAKE_CORE = r'''
import json, os, socket, socketserver, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

folder = sys.argv[1]
idle = json.loads(sys.stdin.buffer.read())
control, secret = int(idle['external-controller'].split(':')[1]), idle['secret']
lock, config, chosen, tested = threading.RLock(), {'proxies': []}, {}, {}
listener, reported = None, 0
log = os.path.join(folder, 'calls.log')
writing = threading.Lock()
last_ep, inflight = {}, {}

def state_of(name):
    try:
        with open(os.path.join(folder, 'health.json')) as stream:
            return json.load(stream).get(name, 10)
    except (OSError, ValueError):
        return 10

def note(text):
    with writing, open(log, 'a') as stream:
        stream.write(text + '\n')

def group(name):
    return next((g for g in config.get('proxy-groups', ()) if g['name'] == name), None)

def now(name):
    found = group(name)
    if not found:
        return name
    if found['type'] == 'select':
        return chosen.get(name, found['proxies'][0])
    return found['proxies'][0]

def leaf(name):
    chain = [name]
    while group(chain[-1]):
        chain.append(now(chain[-1]))
    return chain[::-1]

class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def log_message(self, *args): pass
    def reply(self, status, body=None):
        raw = b'' if body is None else json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def handle_any(self):
        global config, listener, reported
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        if self.headers.get('Authorization') != 'Bearer ' + secret:
            return self.reply(401, {'message': 'Unauthorized'})
        body = json.loads(raw) if raw else None
        parts = urlsplit(self.path)
        path = [unquote(p) for p in parts.path.split('/')[1:]]
        method = self.command
        if path == ['version']:
            return self.reply(200, {'version': 'v0.0.0', 'meta': True})
        if path == ['configs'] and method == 'PUT':
            wanted = json.loads(body['payload'])
            with lock:
                config = wanted
                chosen.clear()
                note('LOAD ' + json.dumps([g['name'] + ':' + g['type'] for g in wanted.get('proxy-groups', ())]))
            return self.listen(wanted['mixed-port'])
        if path == ['configs'] and method == 'PATCH':
            return self.listen(body['mixed-port'])
        if path == ['configs']:
            return self.reply(200, {'mixed-port': reported, 'tun': {'enable': False}})
        if path == ['group']:
            return self.reply(200, {'proxies': [
                dict(name=g['name'], type=g['type'], all=g['proxies'], now=now(g['name']))
                for g in config['proxy-groups']]})
        if path == ['connections']:
            return self.reply(200, {'connections': []})
        if path == ['cache'] or path[0] == 'cache':
            return self.reply(204)
        if path == ['traffic']:
            self.send_response(200)
            self.end_headers()
            while True:
                self.wfile.write(b'{"up":1,"down":1,"upTotal":1,"downTotal":1}\n')
                self.wfile.flush()
                time.sleep(.05)
        if path == ['logs']:
            time.sleep(60)
        name, found = path[1], group(path[1])
        proxy = next((p for p in config['proxies'] if p['name'] == name), None)
        if not found and not proxy:
            return self.reply(404, {'message': 'Resource not found'})
        if path[2:] == ['delay']:
            target = leaf(name)[0]
            px = next((p for p in config['proxies'] if p['name'] == target), None)
            pk = px.get('private-key') if px and px.get('type') == 'wireguard' else None
            note(f'DELAY {name} -> {target}')
            val = state_of(target)
            if pk:
                with lock:
                    inflight[pk] = inflight.get(pk, 0) + 1
                    if inflight[pk] > 1:
                        note(f'OVERLAP {pk[:8]} {target}')
                    last_ep[pk] = target
                time.sleep(0.05)
                with lock:
                    inflight[pk] -= 1
                    if last_ep[pk] != target:
                        note(f'STOLEN {target}')
                        return self.reply(504, {'message': 'Timeout'})
            if type(val) is int:
                tested[name] = val
                return self.reply(200, {'delay': val})
            tested[name] = 0
            return self.reply(504, {'message': 'Timeout'})
        if method == 'PUT':
            if body['name'] not in found['proxies']:
                return self.reply(400, {'message': 'proxy not exist'})
            chosen[name] = body['name']
            note(f'SELECT {name} {body["name"]}')
            return self.reply(204)
        if method == 'DELETE':
            return self.reply(204 if found['type'] != 'select' else 400)
        alive = bool(tested.get(name))
        self.reply(200, dict(dict(all=found['proxies'], now=now(name)) if found else {}, name=name, alive=alive,
                             extra={}))

    do_GET = do_PUT = do_PATCH = do_DELETE = do_POST = handle_any

    def listen(self, port):
        global listener, reported
        if listener and listener.getsockname()[1] != port:
            listener.close()
            listener = None
        reported = port
        if port and not listener:
            sock = socket.socket()
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(('127.0.0.1', port))
            sock.listen(50)
            listener = sock
        self.reply(204)

class Server(ThreadingHTTPServer):
    server_bind = socketserver.TCPServer.server_bind
    daemon_threads = True

Server(('127.0.0.1', control), Handler).serve_forever()
'''


class _FakeCores:
    version = 'v0.0.0'

    def __init__(self, folder):
        self.folder = Path(folder)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def start(self, port, config, reservation):
        import subprocess
        from contextlib import contextmanager

        @contextmanager
        def run():
            reservation.close()
            proc = subprocess.Popen(
                [sys.executable, '-I', '-S', '-c', _SEALED_FAKE_CORE, str(self.folder)],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            try:
                with proc.stdin:
                    proc.stdin.write(config.to_bytes())
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    with socket.socket() as s:
                        s.settimeout(.2)
                        if s.connect_ex(('127.0.0.1', port)) == 0:
                            break
                    time.sleep(.02)
                yield SimpleNamespace(poll=proc.poll, pid=proc.pid, directory=self.folder)
            finally:
                proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(5)
        return run()


class SingleKeyWireGuardPeerTests(unittest.TestCase):
    def test_loopback_peer_steals_replies_for_one_key_but_not_two(self):
        peer = _SingleEndpointWireGuardPeer()
        self.addCleanup(peer.close)
        key2 = _b64(X25519PrivateKey.from_private_bytes(b'\x33' * 32).private_bytes_raw())

        # Same private key from two concurrent sockets: first loses its reply to second.
        peer.together = 2
        results_same = {}
        t1 = threading.Thread(target=lambda: results_same.__setitem__('a', _udp_handshake(CLIENT_KEY, SERVER_KEY, peer.port, 3)))
        t2 = threading.Thread(target=lambda: results_same.__setitem__('b', _udp_handshake(CLIENT_KEY, SERVER_KEY, peer.port, 3)))
        t1.start()
        until(lambda: len(peer.handshakes) == 1)
        t2.start()
        t1.join(9)
        t2.join(9)
        self.assertEqual(results_same['a'], False)
        self.assertEqual(results_same['b'], True)
        self.assertEqual(peer.stolen, 1)

        # Distinct private keys from two concurrent sockets: both receive replies.
        peer.stolen, peer.together = 0, 4
        results_diff = {}
        t1 = threading.Thread(target=lambda: results_diff.__setitem__('a', _udp_handshake(CLIENT_KEY, SERVER_KEY, peer.port, 5)))
        t2 = threading.Thread(target=lambda: results_diff.__setitem__('b', _udp_handshake(key2, SERVER_KEY, peer.port, 5)))
        t1.start()
        time.sleep(0.02)
        t2.start()
        t1.join(9)
        t2.join(9)
        self.assertEqual(results_diff, {'a': True, 'b': True})
        self.assertEqual(peer.stolen, 0)

    def test_controller_check_serializes_same_wireguard_key_and_stops_at_want(self):
        account = make_account()
        nodes = [warp.node(account, f'162.159.192.{i + 1}:2408', name=f'WG {i}') for i in range(3)]
        peer = _SingleEndpointWireGuardPeer()
        self.addCleanup(peer.close)
        lock = threading.Lock()
        calls, inflight, max_inflight = [], 0, 0

        def delay(self_ctrl, name, url, timeout=5.0, expected=None):
            nonlocal inflight, max_inflight
            with lock:
                calls.append(name)
                inflight += 1
                max_inflight = max(max_inflight, inflight)
            try:
                if not _udp_handshake(CLIENT_KEY, SERVER_KEY, peer.port, 0.5):
                    raise UnblockError('timeout')
                return 12
            finally:
                with lock:
                    inflight -= 1

        with mock.patch.object(controller, 'Core', _DummyCore), \
                mock.patch.object(controller.Controller, 'load', lambda *a, **kw: None), \
                mock.patch.object(controller.Controller, 'delay', delay), \
                mock.patch.object(controller, 'Cores', lambda data: nullcontext()), \
                mock.patch.object(controller, 'DialErrors', lambda c: SimpleNamespace(close=lambda: None)), \
                mock.patch.object(controller, '_free_port', lambda: 12345), \
                mock.patch.object(controller, '_explain', lambda *a: 'timeout'):
            results = controller.check('.', nodes, parallel=64, jobs=2, want=None, batch=1)
            self.assertEqual(len(calls), 3)
            self.assertEqual(max_inflight, 1)
            self.assertEqual(peer.stolen, 0)
            self.assertEqual([r.ok for r in results], [True, True, True])

            # With want=1, stop strictly after the first working node.
            calls.clear()
            max_inflight = 0
            results_one = controller.check('.', nodes, parallel=64, jobs=2, want=1, batch=1)
            self.assertEqual(len(calls), 1)
            self.assertEqual(max_inflight, 1)
            self.assertEqual(peer.stolen, 0)
            self.assertEqual([r.ok for r in results_one], [True, False, False])
            self.assertEqual([r.code for r in results_one], [None, 'not_checked', 'not_checked'])

    def test_sealed_search_tests_one_at_a_time_stops_at_first_and_keeps_untested_spares(self):
        account = make_account()
        firsts = [udp_node(f'F{i}', f'198.51.100.{i + 1}', kind='trojan') for i in range(4)]
        peer = _SingleEndpointWireGuardPeer()
        self.addCleanup(peer.close)
        lock = threading.Lock()
        wg_calls, wg_inflight, wg_max = [], 0, 0
        fail_first_pair = [True]
        orig_look_run = service_shield._Look.run

        def wrapped_run(self_look, nodes):
            is_wg = any(n.kind == 'wireguard' for n in nodes)

            def delay(self_ctrl, name, url, timeout=5.0, expected=None):
                nonlocal wg_inflight, wg_max
                if not is_wg:
                    return 10 + 10 * int(name[1:])
                with lock:
                    wg_calls.append(name)
                    wg_inflight += 1
                    wg_max = max(wg_max, wg_inflight)
                try:
                    if not _udp_handshake(CLIENT_KEY, SERVER_KEY, peer.port, 0.5):
                        raise UnblockError('timeout')
                    if fail_first_pair[0] and name == 'n0':
                        fail_first_pair[0] = False
                        raise UnblockError('timeout')
                    return 20
                finally:
                    with lock:
                        wg_inflight -= 1

            with mock.patch.object(controller.Controller, 'delay', delay):
                return orig_look_run(self_look, nodes)

        async def fake_addr(proxy=None, *, allow_warp=False):
            return addr('104.28.1.1' if allow_warp else '198.51.100.1', 'PL', is_warp=allow_warp)

        async def fake_visits(net, sites, timeout):
            return {}

        fake_svc = SimpleNamespace(
            data='.', extra={}, options=lambda: dict(avoid_countries=[]), private={},
            sites=SimpleNamespace(ours=lambda s: (), network=lambda *a: None),
        )
        fake_sh = SimpleNamespace(
            _service=fake_svc, asn=lambda: None, tell=lambda *a: None,
            step=lambda *a: None, met=SimpleNamespace(ask=lambda *a: None),
        )
        with mock.patch.object(controller, 'Core', _DummyCore), \
                mock.patch.object(controller.Controller, 'load', lambda *a, **kw: None), \
                mock.patch.object(controller, 'Cores', lambda data: nullcontext()), \
                mock.patch.object(service_shield._Look, 'run', wrapped_run), \
                mock.patch.object(service_shield.service_sites, 'visits', fake_visits), \
                mock.patch.object(service_shield.service_countries, 'of', lambda *a: 'PL'):
            search = service_shield.SealedSearch(
                fake_sh, dict(country='', entry_country=''),
                dns=None, stopped=lambda: False, address=fake_addr, own_address='192.0.2.50',
            )
            pairs = search.run(firsts, account=account, want=3)

        # First pair failed, second succeeded -> stopped immediately without testing pairs 2 or 3.
        self.assertEqual(len(wg_calls), 2)
        self.assertEqual(wg_max, 1)
        self.assertEqual(peer.stolen, 0)
        self.assertEqual(len(pairs), 3)
        self.assertTrue(pairs[0].second.ok)
        self.assertEqual(pairs[0].first.node.name, 'F1')
        # Spares are untested and skip the failed first server (F0).
        self.assertEqual([p.first.node.name for p in pairs[1:]], ['F2', 'F3'])
        self.assertEqual([p.second.code for p in pairs[1:]], ['not_checked', 'not_checked'])
        # All pair endpoints are distinct.
        endpoints = [(p.second.node.server, p.second.node.port) for p in pairs]
        self.assertEqual(len(endpoints), len(set(endpoints)))

    def test_profile_sealed_pairs_have_select_group_only(self):
        account = make_account()
        entries = [udp_node(f'F{i}', f'198.51.100.{i + 1}', kind='trojan') for i in range(3)]
        exits = [warp.sealed_node(account, f'162.159.192.{i + 1}:2408', entries[i], name=f'WARP {i}') for i in range(3)]
        idents = [f'{e.key[:16]}:{x.key[:16]}' for e, x in zip(entries, exits)]
        for count in (1, 3):
            nodes = entries[:count] + exits[:count]
            cfg = profile.build(
                nodes, profile.Options(allow_public=True, strategy='fallback', pairs=idents[:count]),
                mixed_port=1, control_port=2, secret='-',
            )
            self.assertEqual([(g['name'], g['type']) for g in cfg['proxy-groups']], [('Open', 'select')])
            group = cfg['proxy-groups'][0]
            self.assertEqual(group['proxies'], [x.name for x in exits[:count]])
            for key in ('interval', 'lazy', 'max-failed-times', 'url'):
                self.assertNotIn(key, group)

    def test_session_sealed_start_prove_and_failover_keep_spares_untouched(self):
        account = make_account()
        entries = [udp_node(f'F{i}', f'198.51.100.{i + 1}', kind='trojan') for i in range(3)]
        exits = [warp.sealed_node(account, f'162.159.192.{i + 1}:2408', entries[i], name=f'WARP {i}') for i in range(3)]
        idents = [f'{e.key[:16]}:{x.key[:16]}' for e, x in zip(entries, exits)]
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            health_path = base / 'health.json'
            health_path.write_text(json.dumps({'WARP 0': 10, 'WARP 1': 15, 'WARP 2': 20}), encoding='utf-8')
            session = runtime.Session(
                base, cores=lambda: _FakeCores(base),
                timing=runtime.Timing(tick=.02, probe=.08, retry=.02, timeout=1, failures=3, rescan=(.05,)),
                route=lambda: ('192.0.2.10',),
            )
            self.addCleanup(session.stop)
            options = profile.Options(allow_public=True, strategy='fallback', pairs=idents)
            state = session.start(entries + exits, options)
            self.assertEqual(state['state'], 'on')
            self.assertEqual(state['current']['name'], 'WARP 0')

            log_path = base / 'calls.log'
            lines = log_path.read_text(encoding='utf-8').splitlines()
            self.assertIn('LOAD ["Open:select"]', lines)
            self.assertFalse(any(line.startswith('OVERLAP') or line.startswith('STOLEN') for line in lines), lines)
            self.assertFalse(any('WARP 1' in line or 'WARP 2' in line for line in lines if line.startswith('DELAY')), lines)

            # Prove flow via change(proving=...) still only touches WARP 0.
            session.change(proving='proof-' + 'a' * 24)
            time.sleep(0.15)
            session.change(proving='')
            time.sleep(0.15)
            lines = log_path.read_text(encoding='utf-8').splitlines()
            self.assertFalse(any('WARP 1' in line or 'WARP 2' in line for line in lines if line.startswith('DELAY')), lines)

            # Kill WARP 0 -> after 3 probe failures Session moves to WARP 1 alone, leaving WARP 2 untouched.
            health_path.write_text(json.dumps({'WARP 0': 'timeout', 'WARP 1': 15, 'WARP 2': 20}), encoding='utf-8')
            until(lambda: (session.state()['current'] or {}).get('name') == 'WARP 1', 10)
            lines = log_path.read_text(encoding='utf-8').splitlines()
            self.assertFalse(any(line.startswith('OVERLAP') or line.startswith('STOLEN') for line in lines), lines)
            self.assertFalse(any('WARP 2' in line for line in lines if line.startswith('DELAY')), lines)
            # Health map still has WARP 2 untested (not_checked).
            nodes_by_name = {row['name']: row for row in session.state()['nodes']}
            self.assertEqual(nodes_by_name['WARP 2']['code'], 'not_checked')
            session.stop()                      # Before its folder goes: the core still writes there.


class SecondAccountAndConsentTests(auto_base.Case):
    def setUp(self):
        super().setUp()
        self.key1 = CLIENT_KEY
        self.key2 = _b64(X25519PrivateKey.from_private_bytes(b'\x33' * 32).private_bytes_raw())
        self.account1 = make_account(device_id='dev-1', private_key=self.key1, via_server=True)
        self.account2 = make_account(device_id='dev-2', private_key=self.key2, via_server=True)
        self.f1 = udp_node('First1', '198.51.100.1', source='public', kind='trojan')
        self.f2 = udp_node('First2', '198.51.100.2', source='public', kind='trojan')
        self.f3 = udp_node('First3', '198.51.100.3', source='public', kind='trojan')
        self.lists = [self.f1, self.f2, self.f3]
        self.opens |= {'First1', 'First2', 'First3', 'WARP 0', 'WARP spare 0', 'WARP spare 1'}
        self.exits.update({
            None: addr('192.0.2.50', 'AT', False),
            'WARP 0': addr('104.28.1.1', 'PL', True),
            'WARP spare 0': addr('104.28.2.2', 'NL', True),
            'WARP spare 1': addr('104.28.3.3', 'DE', True),
        })
        self.apart = True
        self.reg_calls = []
        self.search_accounts = []
        self.with_spares = True

        def fake_reg(service, cores, first_nodes, dns, stopped, *, remove_old=None, path=None):
            target = Path(path) if path is not None else service.folder / 'warp.json'
            acct = self.account1 if target.name == 'warp.json' else self.account2
            self.reg_calls.append((target.name, acct.private_key, [n.name for n in first_nodes]))
            warp.save(acct, target)
            return acct

        def run_sealed(search, firsts, *, account=None, register_through=None, want=4):
            if account is None and register_through is not None:
                account = register_through(None, [Seen(f, 40, None, f.server, 'PL') for f in firsts[:1]])
            self.search_accounts.append(account.private_key)
            first = firsts[0]
            winner_node = warp.sealed_node(account, '162.159.192.1:2408', first, name='WARP 0')
            pairs = [Pair(Seen(first, 40, None, first.server, 'PL'), Seen(winner_node, 80, None, '104.28.1.1', 'PL', warp=True))]
            if self.with_spares and len(firsts) > 1:
                for idx, spare_first in enumerate(firsts[1:want]):
                    spare_node = warp.sealed_node(account, f'162.159.192.{idx + 2}:2408', spare_first, name=f'WARP spare {idx}')
                    pairs.append(Pair(Seen(spare_first, 50, None, spare_first.server, 'NL'), Seen(spare_node, code='not_checked')))
            return pairs

        async def live(sites, wanted, port, account=None):
            return dict.fromkeys(wanted, None if self.sessions[-1].now else 'site_unreachable')

        async def separate(auto):
            return self.apart

        async def exit_address(proxy=None, *, allow_warp=False):
            session = self.sessions[-1] if proxy else None
            found = self.exits.get(session.now.name if session else None)
            if found is not None and getattr(found, 'warp', False) and not allow_warp:
                return None
            return found

        for patch in (
            mock.patch.object(service_shield, 'register_through_servers', fake_reg),
            mock.patch.object(service_auto, 'exit_address', exit_address),
            mock.patch.object(service_shield.SealedSearch, 'run', run_sealed),
            mock.patch.object(service_sites.Sites, 'live', live),
            mock.patch.object(service_auto.Auto, '_separate', separate),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def test_cold_start_creates_only_first_account_file(self):
        row = self.start(allow_public=True, shield='sealed', use_warp=True)
        self.assertEqual(row['result'], dict(way='sealed'), row)
        p1, p2 = warp.account_paths(self.service.folder)
        self.assertTrue(p1.exists())
        self.assertFalse(p2.exists())
        self.assertEqual(len(self.reg_calls), 1)
        self.assertEqual(self.reg_calls[0][0], 'warp.json')

    def test_search_beside_running_uses_second_account_and_alternates(self):
        self.with_spares = False
        self.assertEqual(self.start(allow_public=True, shield='sealed', use_warp=True)['result'], dict(way='sealed'))
        p1, p2 = warp.account_paths(self.service.folder)
        self.assertTrue(p1.exists())
        self.assertFalse(p2.exists())
        self.assertEqual(self.service.shield.running_warp_key(), self.key1)

        # _more_pairs beside running key1 registers warp2.json strictly through a first server.
        with mock.patch.object(warp, 'http_fetch', side_effect=AssertionError('direct fetch forbidden')):
            self.service.loop.run(self.service.auto._more_pairs())
        self.assertTrue(p2.exists())
        self.assertEqual(self.reg_calls[-1][0], 'warp2.json')
        self.assertEqual(self.search_accounts[-1], self.key2)

        # Calling _more_pairs again reuses warp2.json without creating a new registration.
        reg_count = len(self.reg_calls)
        self.service.loop.run(self.service.auto._more_pairs())
        self.assertEqual(len(self.reg_calls), reg_count)
        self.assertEqual(self.search_accounts[-1], self.key2)

        # other_pair without spares uses key2 beside running key1 and never calls Cloudflare directly.
        self.service.shield._away.clear()
        with mock.patch.object(warp, 'http_fetch', side_effect=AssertionError('direct fetch forbidden')):
            row = self.job('shield.other')
        self.assertEqual(row['state'], 'done', row)
        self.assertEqual(self.service.shield.running_warp_key(), self.key2)
        self.assertEqual(len(self.reg_calls), reg_count)

        # Now that key2 is running, a search for another country reuses warp.json (key1).
        self.service.shield._away.clear()
        row = self.start(country='PL')
        self.assertEqual(row['result'], dict(way='sealed'), row)
        self.assertEqual(self.search_accounts[-1], self.key1)
        self.assertEqual(len(self.reg_calls), reg_count)

    def test_untested_spares_are_ready_and_proving_populates_exit_info(self):
        self.with_spares = True
        self.assertEqual(self.start(allow_public=True, shield='sealed', use_warp=True)['result'], dict(way='sealed'))
        p1, p2 = warp.account_paths(self.service.folder)
        self.assertFalse(p2.exists())
        ready = self.service.shield.ready()
        self.assertEqual(len(ready), 2)
        self.assertEqual(self.ok('state')['shield']['spare'], 2)

        # other_pair switches to an untested spare without creating warp2.json.
        row = self.job('shield.other')
        self.assertEqual(row['state'], 'done', row)
        self.assertFalse(p2.exists())
        pair_info = self.ok('state')['shield']['pair']
        self.assertEqual(pair_info['exit']['country'], 'NL')
        self.assertTrue(pair_info['exit']['warp'])

    def test_withdrawing_consent_deletes_both_accounts_and_blocks_without_reregister(self):
        self.with_spares = False
        self.assertEqual(self.start(allow_public=True, shield='sealed', use_warp=True)['result'], dict(way='sealed'))
        self.service.loop.run(self.service.auto._more_pairs())
        p1, p2 = warp.account_paths(self.service.folder)
        self.assertTrue(p1.exists() and p2.exists())
        # Both keys accepted while consent stands.
        self.assertEqual(self.service.shield.taken_apart(), [])

        reg_count = len(self.reg_calls)
        self.ok('save_options', use_warp=False)
        self.assertFalse(p1.exists())
        self.assertFalse(p2.exists())
        until(lambda: self.view()['phase'] == 'blocked')
        self.assertEqual(self.ok('state')['shield']['now'], None)
        self.assertFalse(self.service.connection.settings['pairs'])
        self.assertEqual(len(self.reg_calls), reg_count)

    def test_warp_forget_deletes_both_account_files(self):
        p1, p2 = warp.account_paths(self.service.folder)
        warp.save(self.account1, p1)
        warp.save(self.account2, p2)
        removed = []

        async def fake_remove(acct, fetch=None):
            removed.append(acct.device_id)

        with mock.patch.object(warp, 'remove', fake_remove), mock.patch.object(service_ways, '_server_proxy', lambda service: 'http://127.0.0.1:9'):
            row = self.job('warp.forget')
        self.assertEqual(row['state'], 'done', row)
        self.assertEqual(sorted(removed), ['dev-1', 'dev-2'])
        self.assertFalse(p1.exists())
        self.assertFalse(p2.exists())

    def test_an_account_made_through_a_server_never_goes_back_directly(self):
        p1, _ = warp.account_paths(self.service.folder)
        warp.save(replace(self.account1, via_server=True), p1)
        asked = []

        async def fake_remove(acct, fetch=None):
            asked.append(fetch)

        with mock.patch.object(warp, 'remove', fake_remove):
            row = self.job('warp.forget')
        self.assertEqual((row['state'], row['code']), ('failed', 'shows_address'), row)
        self.assertEqual(asked, [])
        self.assertTrue(p1.exists())

    def test_an_account_file_that_windows_holds_for_a_moment_is_deleted_too(self):
        paths = warp.account_paths(self.service.folder)
        for account, path in zip((self.account1, self.account2), paths):
            warp.save(account, path)
        held, unlink = [2], Path.unlink

        def busy(path, missing_ok=False):
            if held[0]:
                held[0] -= 1
                raise PermissionError(13, 'used by another program')
            return unlink(path, missing_ok=missing_ok)

        with mock.patch.object(Path, 'unlink', busy):
            self.assertEqual(warp.delete_accounts(self.service.folder), 2)
        self.assertFalse(any(path.exists() for path in paths))


if __name__ == '__main__':
    unittest.main()
