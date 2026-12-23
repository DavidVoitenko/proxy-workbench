"""Offline route decisions, stopped profile edits and in-memory gateway requests."""
import asyncio
import ipaddress
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from proxy_workbench.gateway import server as gateway, group_ports
from proxy_workbench.base import maintenance, route_policy as routes
from tests.support.gateway_support import ScriptedClient
from tests.support.offline_guard import offline_network


RULES = dict(schema=1, rules=[
    dict(match='private.example.test', action='block'),
    dict(match='*.example.test', action='allow'),
    dict(match='example.test', action='allow'),
    dict(match='192.0.2.1', action='block'),
    dict(match='192.0.2.0/24', action='allow'),
    dict(match='2001:db8::/32', action='allow'),
])


class PolicyTests(unittest.TestCase):
    def test_exact_names_subdomains_boundary_and_cidr_follow_original_order(self):
        policy = routes.Policy(RULES)
        for target, action, rule in (
            ('PrIvAtE.Example.test.', 'block', 1),
            ('https://news.live.example.test:8443/path', 'allow', 2),
            ('example.test', 'allow', 3), ('notexample.test', 'block', None),
            ('example.test.other', 'block', None), ('192.0.2.1', 'block', 4),
            ('192.0.2.222:443', 'allow', 5), ('192.0.3.2', 'block', None),
            ('[2001:db8::1]:80', 'allow', 6), ('2001:db9::1', 'block', None),
        ):
            with self.subTest(target=target):
                decision = routes.dry_run(policy, target)
                self.assertEqual((decision['action'], decision['rule']), (action, rule))
                self.assertEqual(decision['reason'], 'matched' if rule else 'default_block')
        self.assertEqual(routes.dry_run(None, 'example.test')['reason'], 'unrestricted')
        self.assertFalse(routes.Policy(dict(schema=1, rules=[])).allows('example.test', 80))

    def test_ambiguous_destinations_are_never_permitted(self):
        policy = routes.Policy(RULES)
        for host in ('', 'a..example.test', 'u:p@example.test', '0xC0000201', '127.1',
                     '0300.0.2.1', '192.0.2.001', '::ffff:192.0.2.2', '2001:db8::1%1',
                     'a%2eexample.test', '-api.example.test', 'example.test\n', 'x' * 64 + '.example.test'):
            with self.subTest(host=host):
                self.assertFalse(policy.allows(host, 443))
                with self.assertRaisesRegex(ValueError, 'invalid_target'):
                    routes.dry_run(policy, host)

    def test_invalid_or_executable_rules_are_refused_in_full(self):
        for value in (None, {}, {'schema':True, 'rules':[]}, {'schema':1, 'rules':'*'},
                      dict(RULES, token='fixture'), dict(schema=1, rules=[RULES['rules'][0]] * 257),
                      '{"schema":1,"rules":[],"rules":[]}', 'function FindProxyForURL() { return "DIRECT"; }',
                      dict(schema=1, rules=[dict(match='example.test', action='direct')]),
                      dict(schema=1, rules=[dict(match='example.test', action='allow', pool='other')])):
            with self.subTest(value=type(value)), self.assertRaisesRegex(ValueError, 'invalid_policy'):
                routes.Policy(value)
        for pattern in ('*', '*.test', '*.192.0.2.1', '*example.test', 'a.*.test', 'bad test',
                        'example.test:443', 'https://u:fixture@example.test/', '192.0.2.1/24',
                        '192.0.2.0/255.255.255.0', '2001:db8::/130', 'file:///tmp/x', 'a.test?token=x'):
            with self.subTest(pattern=pattern), self.assertRaisesRegex(ValueError, 'invalid_policy'):
                routes.Policy(dict(schema=1, rules=[dict(match=pattern, action='allow')]))


class GroupPolicyTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.manager = group_ports.GroupPorts(self.home)
        self.addCleanup(self.manager.close)
        self.enterContext(patch.object(gateway, 'Background', side_effect=AssertionError('unexpected start')))
        saved = self.manager.action(dict(action='save', name='Local', port=8981))
        self.identifier = saved['groups'][0]['id']

    def tearDown(self):
        self.guard.collect_children()
        self.assertEqual(self.guard, [])

    def action(self, action, **values):
        return self.manager.action(dict(action=action, id=self.identifier, **values))

    def test_preview_configure_edit_get_and_clear_stay_offline_and_stopped(self):
        before = self.manager.path.read_bytes()
        self.assertIsNone(self.action('policy-get')['policy'])
        self.assertEqual(self.action('policy-test', target='example.test', policy=RULES)['rule'], 3)
        self.assertEqual(self.manager.path.read_bytes(), before)
        self.action('policy-set', policy=json.dumps(RULES))
        edited = self.action('save', name='Renamed')['groups'][0]
        self.assertEqual(edited['rule_count'], 6)
        self.assertFalse(edited['running'])
        self.assertEqual(self.action('policy-test', target='private.example.test')['action'], 'block')
        self.assertEqual(self.action('policy-get')['policy'], RULES)
        self.action('policy-clear')
        self.assertEqual(self.action('policy-test', target='private.example.test')['reason'], 'unrestricted')

    def test_invalid_replacement_never_erases_an_existing_policy(self):
        self.action('policy-set', policy=RULES)
        before = self.manager.path.read_bytes()
        for bad in (None, [], '{"schema":1,"rules":[],"rules":[]}', dict(RULES, password='fixture')):
            with self.assertRaisesRegex(group_ports.GroupPortError, 'invalid_policy'):
                self.action('policy-set', policy=bad)
        with patch.dict(self.manager._listeners, {self.identifier: object()}):
            for action, args in [('policy-set', {'policy':RULES}), ('policy-clear', {})]:
                with self.assertRaisesRegex(group_ports.GroupPortError, 'stop_first'):
                    self.action(action, **args)
        self.assertEqual(self.manager.path.read_bytes(), before)

    def test_corrupt_persisted_policy_prevents_start_and_rewrite(self):
        self.action('policy-set', policy=RULES)
        doc = json.loads(self.manager.path.read_text())
        doc['groups'][0]['route_policy']['rules'][0]['action'] = 'other'
        damaged = json.dumps(doc)
        self.manager.path.write_text(damaged)
        reopened = group_ports.GroupPorts(self.home)
        self.addCleanup(reopened.close)
        for manager in (self.manager, reopened):
            for operation in ('start', 'policy-clear'):
                with self.assertRaisesRegex(group_ports.GroupPortError, 'invalid_config'):
                    manager.action(dict(action=operation, id=self.identifier))
        self.assertEqual(self.manager.path.read_text(), damaged)

    def cli(self, *args, error=False):
        result = subprocess.run([sys.executable, '-m', 'proxy_workbench.route_policy', *map(str, args)],
                                cwd=Path(__file__).resolve().parents[2], text=True,
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        return json.loads(result.stderr if error else result.stdout)

    def test_cli_validates_dry_runs_imports_and_exports_only_rules(self):
        source, target = self.home / 'rules.json', self.home / 'out.json'
        source.write_text(json.dumps(RULES))
        group = ('--data', self.home, '--group', self.identifier)
        self.assertEqual(self.cli('list', '--data', self.home)[0]['id'], self.identifier)
        self.assertEqual(self.cli('validate', source)['rule_count'], 6)
        self.assertEqual(self.cli('dry-run', 'example.test', '--file', source)['rule'], 3)
        with maintenance.exclusive_lock(self.home / 'gui-instance.lock'):
            self.assertEqual(self.cli('import', source, *group, error=True)['error'], 'gui_or_manager_busy')
        self.assertTrue(self.cli('import', source, *group)['saved'])
        self.assertEqual(self.cli('dry-run', 'private.example.test', *group)['rule'], 1)
        self.assertTrue(self.cli('export', target, *group)['exported'])
        self.assertEqual(json.loads(target.read_text()), RULES)
        self.cli('export', target, *group, error=True)
        self.assertEqual(json.loads(target.read_text()), RULES)
        self.assertTrue(self.cli('clear', *group)['saved'])
        self.assertEqual(self.cli('dry-run', 'private.example.test', *group)['reason'], 'unrestricted')

    def test_cli_does_not_echo_userinfo_or_execute_input(self):
        source = self.home / 'rules.json'
        source.write_text(json.dumps(RULES))
        self.assertEqual(self.cli('dry-run', 'https://user:fixture@example.test', '--file', source, error=True),
                         {'error':'invalid_target'})
        source.write_text('function FindProxyForURL(url, host) { return "DIRECT"; }')
        self.assertEqual(self.cli('validate', source, error=True), {'error':'invalid_policy'})


class WireTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        manager = group_ports.GroupPorts(home)
        self.addCleanup(manager.close)
        identity = manager.action(dict(action='save', name='Local', port=8901))['groups'][0]['id']
        manager.action(dict(action='policy-set', id=identity, policy=RULES))
        manager = group_ports.GroupPorts(home)
        self.addCleanup(manager.close)
        self.relay = gateway.Gateway(manager._pool(manager._groups[identity]))
        self.relay.connect = AsyncMock(side_effect=gateway.UpstreamError('NO_PROXIES'))

    def tearDown(self):
        self.assertEqual(self.guard, [])

    async def send(self, raw):
        client = ScriptedClient(raw)
        await asyncio.wait_for(self.relay.handle(client, client), timeout=1)
        return client.buf

    async def test_forward_and_connect_block_before_upstream_selection(self):
        for line in (b'GET http://private.example.test/ HTTP/1.1\r\nHost: private.example.test',
                     b'CONNECT other.test:443 HTTP/1.1\r\nHost: other.test:443',
                     b'GET http://example.test/ HTTP/1.1\r\nHost: other.test',
                     b'GET http://example.test/ HTTP/1.1\r\nHost: example.test\r\nHost: example.test',
                     b'CONNECT [example.test]:443 HTTP/1.1\r\nHost: example.test:443',
                     b'CONNECT 192.0.2.1:443 HTTP/1.1\r\nHost: 192.0.2.1:443'):
            with self.subTest(line=line):
                self.assertIn(b'403 Forbidden', await self.send(line + b'\r\n\r\n'))
        self.relay.connect.assert_not_awaited()
        for line in (b'GET http://example.test/page HTTP/1.1\r\nHost: example.test',
                     b'CONNECT live.example.test:443 HTTP/1.1\r\nHost: live.example.test:443'):
            self.assertIn(b'502 Bad Gateway', await self.send(line + b'\r\n\r\n'))
        self.assertEqual(self.relay.connect.await_count, 2)

    async def test_socks_hosts_ipv4_ipv6_block_before_upstream_selection(self):
        intro = b'\x05\x01\x00\x05\x01\x00'
        for address in (b'\x03\x0aother.test', b'\x01' + ipaddress.ip_address('192.0.2.1').packed,
                        b'\x04' + ipaddress.ip_address('2001:db9::1').packed):
            reply = await self.send(intro + address + b'\x01\xbb')
            self.assertEqual(reply[:4], b'\x05\x00\x05\x02')
        self.relay.connect.assert_not_awaited()
        allowed = await self.send(intro + b'\x03\x0cexample.test\x01\xbb')
        self.assertEqual(allowed[:4], b'\x05\x00\x05\x01')
        self.relay.connect.assert_awaited_once()
