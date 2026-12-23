"""Sealed protection (first server -> Cloudflare WARP -> site) and server identity quality.

Every test runs against loopback stubs or fake sessions. No real registration at Cloudflare and no external servers.
"""
from __future__ import annotations

import asyncio
import base64
from contextlib import nullcontext
from functools import partial
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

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

        def fake_through(svc, cores, nodes, dns, stopped, *, remove_old=None):
            fetch = partial(warp.http_fetch, proxy='http://user:pass@127.0.0.1:49999', timeout=10.0)
            async def _run():
                if remove_old is not None:
                    await warp.remove(remove_old, fetch=fetch)
                account = await warp.register(fetch, accept_terms=True)
                saved = warp.Account(**{**account.__dict__, 'via_server': True})
                warp.save(saved, svc.folder / 'warp.json')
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

        def fake_reg(service, cores, first_nodes, dns, stopped, *, remove_old=None):
            registered.append([n.name for n in first_nodes])
            warp.save(self.account, service.folder / 'warp.json')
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


if __name__ == '__main__':
    unittest.main()
