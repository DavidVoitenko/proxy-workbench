"""Private exit contract and deterministic provider/config serialization, offline."""
from dataclasses import FrozenInstanceError, replace
import json
import socket
import unittest

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.vpn.core import Bindings, render_config, render_provider, reserve_ports
from proxy_workbench.vpn.exits import Exit, Source, Trust, VpnError, from_personal, parse_exit
from tests.support.offline_guard import offline_network


OWN = Source.OWNER_APPROVED
URI = 'https://PRIVATE-login:PRIVATE-password%3A%40%23@PRIVATE-host.invalid:8443'
CANARIES = ('PRIVATE-', 'private-host', '8443')


class ExitTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def test_existing_private_parser_canonical_id_and_credentials(self):
        original = parse_exit(URI, source=OWN)
        self.assertIs(original.trust, Trust.OWN)
        self.assertRegex(original.id, '^[a-f0-9]{64}$')
        self.assertEqual(original, from_personal(personal.parse_entry(URI), source=OWN))
        self.assertEqual(original.entry.password, 'PRIVATE-password:@#')
        self.assertEqual(original.id, parse_exit(URI.replace('password', 'different'), source=Source.IMPORT).id)
        self.assertNotEqual(original.id, parse_exit(URI.replace('login', 'different'), source=OWN).id)
        for marker in CANARIES:
            self.assertNotIn(marker, repr(original))
            self.assertNotIn(marker, json.dumps(original.public()))
        with self.assertRaises(FrozenInstanceError):
            original.source = Source.IMPORT

    def test_bulk_synthetic_format_variants_and_rejections(self):
        for index in range(100):
            host = f'node-{index}.invalid'
            forms = [f'{host}:1080:login:pass', f'login:pass@{host}:1080', f'http://login:pass@{host}:1080']
            self.assertEqual(len({parse_exit(form, source=OWN).id for form in forms}), 1)
            for form in (f'socks4://{host}:1080', f'http://{host}:0', f'http://{host}:99999',
                         f'socks5://{host}:1080/?token=PRIVATE-key'):
                with self.assertRaises(VpnError) as caught:
                    parse_exit(form, source=OWN)
                self.assertEqual(caught.exception.code, 'invalid_exit')
                self.assertNotIn(host, repr(caught.exception))

    def test_no_trust_from_labels_urls_or_constructed_entries(self):
        self.assertEqual({value.value for value in Trust}, {'own', 'verified', 'untrusted'})
        imported = parse_exit('http://owner-approved.invalid:8080', source=Source.IMPORT)
        self.assertIs(imported.trust, Trust.UNTRUSTED)
        for source in (True, 'owner_approved', {'trust':'own'}, Trust.OWN, Source.ADMITTED_NODE):
            with self.assertRaises(VpnError):
                from_personal(imported.entry, source=source)
        for raw in (None, {'scheme':'https','owner':True,'udp':True}, URI + '#trust=own',
                    URI + '?key=PRIVATE-token', 'http://user:pass@broken@PRIVATE-host.invalid:8080'):
            with self.assertRaises(VpnError) as caught:
                parse_exit(raw, source=OWN)
            self.assertNotIn('PRIVATE', str(caught.exception))
        for forged in (replace(imported.entry, username='owner'),
                       replace(imported.entry, endpoint=replace(imported.entry.endpoint, host='PRIVATE@host')),
                       replace(imported.entry, endpoint=replace(imported.entry.endpoint, scheme='ftp'))):
            with self.assertRaises(VpnError):
                Exit(forged, OWN)

    def test_ipv6_literal_and_protocol_do_not_imply_capabilities(self):
        item = parse_exit('socks5h://[2001:0db8::1]:1080', source=OWN)
        self.assertEqual(item.entry.endpoint.host, '2001:db8::1')
        self.assertEqual(item.public()['capabilities'], {})
        measured = item.confirmed(udp=False, ipv6=True)
        self.assertEqual(measured.public()['capabilities'], {'udp':False, 'ipv6':True})
        self.assertEqual(item.id, measured.id)
        self.assertEqual(replace(measured, entry=item.entry).public()['capabilities'], {})
        with self.assertRaises(VpnError):
            measured.confirmed(ipv6=1)
        with self.assertRaises(VpnError):
            parse_exit(URI, source=OWN).confirmed(udp=True)

    def test_config_uses_only_the_approved_pool_and_no_direct_route(self):
        exits = [parse_exit(text, source=OWN) for text in
                 [URI, 'http://192.0.2.1:8080', 'socks5://demo.invalid:1080', 'socks5h://[2001:db8::1]:1080']]
        bindings = Bindings(31895, 31896)
        rendered = render_config(exits, bindings)
        self.assertEqual(rendered.to_bytes(), render_config(exits[::-1], bindings).to_bytes())
        config = json.loads(rendered.to_bytes())
        provider = render_provider(exits)
        self.assertEqual(json.loads(provider.to_bytes()), {'proxies':config['proxies']})
        self.assertEqual(config['rules'], ['NETWORK,UDP,REJECT', 'MATCH,Personal'])
        self.assertNotIn('DIRECT', rendered.to_bytes().decode())
        self.assertFalse(config['allow-lan'] or config['tun']['enable'] or config['ipv6'] or config['dns']['enable'])
        self.assertEqual((config['mixed-port'], config['bind-address']), (31895, '127.0.0.1'))
        self.assertEqual(config['external-controller'], '127.0.0.1:31896')
        self.assertEqual(config['authentication'], ['workbench:' + bindings.password])
        self.assertEqual(config['secret'], bindings.secret)
        self.assertNotEqual(bindings.secret, bindings.password)
        self.assertNotEqual(bindings.secret, Bindings(31895, 31896).secret)
        self.assertNotEqual(bindings.password, Bindings(31895, 31896).password)
        for marker in (*CANARIES, bindings.secret, bindings.password):
            self.assertNotIn(marker, repr((rendered, bindings, provider, exits)))
        group, = config['proxy-groups']
        self.assertEqual(group, dict(name='Personal', type='select', proxies=sorted('exit-' + x.id for x in exits)))
        proxies = {item['name']:item for item in config['proxies']}
        https, http, socks, socks_h = [proxies['exit-' + x.id] for x in exits]
        self.assertEqual((https['type'], https['tls'], https['skip-cert-verify']), ('http', True, False))
        self.assertEqual((https['username'], https['password']), ('PRIVATE-login', 'PRIVATE-password:@#'))
        self.assertFalse(http['tls'])
        self.assertNotIn('username', http)
        for entry in (socks, socks_h):
            self.assertEqual((entry['type'], entry['udp']), ('socks5', False))

    def test_empty_mixed_or_duplicate_pools_are_refused_in_full(self):
        approved = parse_exit(URI, source=OWN)
        imported = parse_exit('socks5://example.invalid:1080', source=Source.IMPORT)
        for exits in ([], [approved, imported], [approved, {'trust':'own'}],
                      [approved, parse_exit(URI.replace('password', 'rotated'), source=OWN)]):
            for render in (render_provider, lambda pool: render_config(pool, Bindings(23500, 23501))):
                with self.assertRaises(VpnError):
                    render(exits)

    def test_reservations_are_distinct_loopback_only_and_released(self):
        for ports in [(0, 9000), (999, 3000), (8000, 8000), (8000, 65536), (8000, True)]:
            with self.assertRaises(VpnError):
                Bindings(*ports)
        with reserve_ports() as bindings:
            ports = (bindings.control_port, bindings.mixed_port)
            self.assertNotEqual(*ports)
            for port in ports:
                with socket.socket() as test, self.assertRaises(OSError):
                    test.bind(('127.0.0.1', port))
        for port in ports:
            with socket.socket() as test:
                test.bind(('127.0.0.1', port))
