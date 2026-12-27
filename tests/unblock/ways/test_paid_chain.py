"""Only a proved pair can carry a private third hop. No system proxy or VPN."""
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import subprocess
import unittest
from unittest.mock import patch

from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.nodes import links, paid_exit, profile
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.nodes.store import Store
from proxy_workbench.unblock.ways import chain
from tests.support.offline_guard import offline_network
from tests.unblock.connection import test_unblock_runtime as runtime
from tests.unblock.nodes.test_unblock_profile import send


FIRST = 'socks5://entry.test:1080'
SECOND = 'trojan://secret@second.test:443'
LAST = 'socks5://buyer:private%3Aword@last.test:1080#private%3Aword'


def pair(nodes):
    return ':'.join(node.key[:16] for node in nodes)


class Document(unittest.TestCase):
    def setUp(self):
        self.nodes = [links.parse_link(link) for link in (FIRST, SECOND)]
        self.options = profile.Options(pairs=(pair(self.nodes),), strategy='fallback')
        self.proxy = links.parse_link(LAST)

    def build(self, proxy=None, **settings):
        return paid_exit.build(self.nodes, replace(self.options, **settings), proxy=proxy, mixed_port=18789)

    def test_opt_out_is_byte_identical_even_after_use(self):
        original = profile.encode(profile.build(self.nodes, self.options, mixed_port=18789))
        self.assertEqual(profile.encode(self.build()), original)
        self.build(self.proxy)
        self.assertEqual(profile.encode(self.build()), original)
        self.assertEqual(self.proxy.name, 'private:word')

    def test_order_only_one_exit_and_no_direct_or_datagram_fallback(self):
        for kind in ('http', 'socks5'):
            config = self.build(self.proxy.replace(type=kind))
            entry, second, proxy = config['proxies']
            self.assertNotIn('dialer-proxy', entry)
            self.assertEqual(second['dialer-proxy'], entry['name'])
            self.assertEqual(proxy['dialer-proxy'], second['name'])
            self.assertEqual(proxy['password'], 'private:word')
            self.assertEqual(proxy['username'], 'buyer')
            self.assertEqual(proxy['type'], kind)
            group, = config['proxy-groups']
            self.assertEqual(group['proxies'], [proxy['name'], 'REJECT'])
            self.assertEqual(group['empty-fallback'], 'REJECT')
            self.assertEqual(config['log-level'], 'silent')
            self.assertTrue(all(item.endswith('#Open') for item in config['dns']['nameserver']))
            self.assertFalse(any('DIRECT' in rule for rule in config['rules']))
            self.assertEqual(send(config, 'site.test'), 'Open')
            self.assertEqual(send(config, 'site.test', network='udp', tunnel_udp=False), 'REJECT')
            self.assertEqual(send(config, 'site.test', port=80), 'REJECT')
            self.assertEqual(send(config, 'localhost'), 'REJECT')
            self.assertEqual(config['rules'][-2:], ['MATCH,Open', 'MATCH,REJECT'])

    def test_bad_inputs_do_not_fall_back_to_the_pair(self):
        for bad in (replace(self.proxy, source='public'), self.nodes[-1], self.proxy.replace(password=''),
                    self.proxy.replace(username=''), self.proxy.replace(username='a' * 256),
                    self.proxy.replace(server='127.0.0.1'), self.proxy.replace(server='private.local'),
                    self.proxy.replace(server='second.test'), self.proxy.replace(skip_cert_verify=True)):
            with self.assertRaises(UnblockError):
                self.build(bad)
        for options in (dict(pairs=()), dict(pairs=('a:b',)), dict(mode='except'), dict(guests=('login-test',)),
                        dict(proving='still-testing'), dict(fail_open=True, gateway=True), dict(tun=True),
                        dict(apps=('browser',)), dict(direct_countries=('US',)),
                        dict(site_countries={'site.test': 'US'}), dict(domains=('site.test',)),
                        dict(direct_domains=('site.test',))):
            with self.assertRaises(UnblockError):
                self.build(self.proxy, **options)

    def test_extra_credential_and_case_insensitive_host_checks(self):
        with self.assertRaisesRegex(UnblockError, 'invalid_credentials'):
            self.build(self.proxy.replace(type='http', username='bad:user'))
        with self.assertRaisesRegex(UnblockError, 'invalid_field'):
            self.proxy.replace(password='bad\nword')
        with self.assertRaisesRegex(UnblockError, 'invalid_credentials'):
            self.build(replace(self.proxy, options={**self.proxy.options, 'password': 'bad\nword'}))
        with self.assertRaisesRegex(UnblockError, 'invalid_proxy'):
            self.build(self.proxy.replace(type='http', headers={'X-Test': '1'}))
        with self.assertRaisesRegex(UnblockError, 'chain_repeats'):
            self.build(self.proxy.replace(server='SECOND.TEST.'))
        with self.assertRaisesRegex(UnblockError, 'chain_repeats'):
            self.build(self.proxy.replace(server='Entry.Test'))

    def test_pair_consent_and_encryption_still_apply(self):
        self.nodes[0] = replace(self.nodes[0], source='public')
        with self.assertRaisesRegex(UnblockError, 'public_nodes_need_consent'):
            self.build(self.proxy)
        self.nodes[1] = links.parse_link('socks5://second.test:1080')
        with self.assertRaisesRegex(UnblockError, 'exit_not_encrypted'):
            self.build(self.proxy, pairs=(pair(self.nodes),), allow_public=True)


class Port(runtime.FakeCase):
    def setUp(self):
        super().setUp()
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.store = Store(self.folder)
        self.store.add_text(FIRST + '\n' + SECOND)
        self.pair = pair(self.store.nodes())
        self.status = dict(ok=True, options=dict(checked_only=False, allow_public=False),
                           session=dict(phase='connected', way='double', stopping=False, device=False),
                           shield=dict(level='two', now='two', proving=False, pair=dict(id=self.pair)))
        self.enterContext(patch.object(chain, 'ask', return_value=self.status))
        self.copies = self.enterContext(patch.object(controller, 'Cores', return_value=self.cores))
        self.enterContext(patch('sys.stdin', io.StringIO(LAST + '\n')))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(redirect_stderr(self.out))
        self.args = ['--data', str(self.folder)]

    def test_unproved_or_conflicting_protection_never_starts_a_core(self):
        for key, change in (('shield', dict(proving=True)), ('shield', dict(now='one')), ('shield', dict(level='tor')),
                            ('session', dict(phase='blocked')), ('session', dict(device=True)),
                            ('session', dict(way='chain')), ('options', dict(checked_only=True))):
            with patch.dict(self.status[key], change), self.assertRaisesRegex(UnblockError, 'no_pair'):
                chain.serve(self.folder, links.parse_link(LAST))
        self.copies.assert_not_called()

    def test_command_order_no_secrets_and_closes_when_pair_changes(self):
        self.health(last=10)
        original = subprocess.Popen
        commands = []

        def spawn(args, **kwargs):
            commands.append(args)
            return original(args, **kwargs)

        def changed(_):
            self.number = int(self.out.getvalue().split('127.0.0.1:')[1].split()[0])
            self.assertEqual(runtime.request(self.number), 'Proxy')
            self.status['shield']['now'] = 'tor'

        with patch.object(chain, 'time') as clock, patch.object(subprocess, 'Popen', spawn):
            clock.sleep.side_effect = changed
            self.assertEqual(chain.main(self.args), 1)
            clock.sleep.assert_called_once()
        self.assertIn(self.pair.replace(':', ' → ') + ' → SOCKS5', self.out.getvalue())
        self.assertEqual(self.asked(), ['Open'])
        self.assertTrue(commands)
        for word in ('buyer', 'private:word', 'private%3Aword'):
            self.assertNotIn(word, str(commands) + self.out.getvalue() + str(self.calls()))
        with self.assertRaises(OSError):
            runtime.request(self.number)

    def test_incomplete_chain_never_opens_the_port(self):
        # The fake core normally consults only the last hop. Follow dialer-proxy for each delay test here.
        marker = "value = health(proxy['server']) if proxy else 'error'"
        code = runtime.FAKE_CORE.replace(marker, marker + """
            while proxy and 'dialer-proxy' in proxy:
                proxy = next(p for p in config['proxies'] if p['name'] == proxy['dialer-proxy'])
                if type(health(proxy['server'])) is not int:
                    value = 'timeout'
""")
        (self.folder / 'core.py').write_text(code)
        self.store.add_text(LAST)
        args = [*self.args, '--proxy-id', links.parse_link(LAST).key[:16]]
        with patch.object(controller.Core, 'listen', side_effect=AssertionError):
            for down in ('entry', 'second', 'last'):
                health = dict(entry=10, second=10, last=10)
                health.pop(down)
                self.health(**health)
                self.assertEqual(chain.main(args), 1)
        self.assertEqual(self.asked(), ['Open'] * 3)
        self.assertNotIn('private:word', self.out.getvalue())

    def test_unsupported_pair_with_wireguard_or_public_hostname_never_starts_a_core(self):
        wg = ('wireguard://AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=@wg.test:51820'
              '?publickey=BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB=&ip=10.0.0.2/32')
        store_wg = Store(self.folder / 'wg')
        store_wg.add_text(wg + '\n' + SECOND)
        wg_pair = pair(store_wg.nodes())
        status_wg = dict(ok=True, options=dict(checked_only=False, allow_public=False),
                         session=dict(phase='connected', way='double', stopping=False, device=False),
                         shield=dict(level='two', now='two', proving=False, pair=dict(id=wg_pair)))
        with patch.object(chain, 'ask', return_value=status_wg), \
                self.assertRaisesRegex(UnblockError, 'chain_unsupported'):
            chain.serve(self.folder / 'wg', links.parse_link(LAST))

        store_pub = Store(self.folder / 'pub')
        pub_entry = replace(links.parse_link(FIRST), source='public')
        store_pub.save_public([pub_entry])
        store_pub.add_text(SECOND)
        pub_pair = ':'.join((pub_entry.key[:16], links.parse_link(SECOND).key[:16]))
        status_pub = dict(ok=True, options=dict(checked_only=False, allow_public=True),
                          session=dict(phase='connected', way='double', stopping=False, device=False),
                          shield=dict(level='two', now='two', proving=False, pair=dict(id=pub_pair)))
        with patch.object(chain, 'ask', return_value=status_pub), \
                self.assertRaisesRegex(UnblockError, 'chain_unsupported'):
            chain.serve(self.folder / 'pub', links.parse_link(LAST))
        self.copies.assert_not_called()

    def test_saved_proxy_removed_while_running_closes_the_port(self):
        self.health(last=10)
        self.store.add_text(LAST)
        saved_id = links.parse_link(LAST).key[:16]
        args = [*self.args, '--proxy-id', saved_id]

        def remove_proxy(_):
            self.number = int(self.out.getvalue().split('127.0.0.1:')[1].split()[0])
            self.assertEqual(runtime.request(self.number), 'Proxy')
            self.store.remove(saved_id)

        with patch.object(chain, 'time') as clock:
            clock.sleep.side_effect = remove_proxy
            self.assertEqual(chain.main(args), 1)
            clock.sleep.assert_called_once()
        with self.assertRaises(OSError):
            runtime.request(self.number)
        self.assertNotIn('private:word', self.out.getvalue())

    def test_core_exit_closes_port_without_leaking_credentials(self):
        self.health(last=10)
        with patch.object(controller.Core, 'alive', return_value=False):
            with self.assertRaisesRegex(UnblockError, 'core_crashed'):
                chain.serve(self.folder, links.parse_link(LAST))
        self.assertNotIn('private:word', self.out.getvalue())
