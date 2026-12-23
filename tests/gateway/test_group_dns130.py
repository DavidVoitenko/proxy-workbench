"""Per-listener destination totals in the authenticated group table, loopback only."""
from contextlib import closing
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import server as gateway
from proxy_workbench.desktop.updates import version_notice
from tests.project import test_group_keyboard as keyboard
from tests.gateway import test_group_ports as ports
from tests.support.gateway_support import export_row
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture, node_ok


ROUTE = '/api/group-ports'
ZERO = dict(hostname=0, ipv4=0, ipv6=0)


class GroupTargetCounts(unittest.TestCase):
    upstream = ports.GroupPortTests.upstream
    publish = ports.GroupPortTests.publish
    request = ports.GroupPortTests.request

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def test_isolated_counts_restarted_listener_and_same_port_reused(self):
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        resolver = self.enterContext(patch.object(gateway, 'resolve', side_effect=AssertionError))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.exports = home / 'exports'
        self.exports.mkdir()
        upstream = self.upstream(b'fixture')
        self.publish([export_row(upstream)])
        server = self.enterContext(closing(ServerFixture(home)))

        def groups(**payload):
            reply = server.client.post(ROUTE, json=payload) if payload else server.client.get(ROUTE)
            self.assertEqual(reply.status_code, 200, reply.text[:200])
            self.assertEqual(reply.headers['cache-control'], 'no-store')
            for marker in ('hidden.invalid', '192.0.2.123', '2001:db8::23', 'private-marker', upstream):
                self.assertNotIn(marker, reply.text)
            return {row['name']: row for row in reply.json()['groups']}

        first = groups(action='save', name='A', port=ports.free_port())['A']
        self.assertNotIn('dns_diagnostics', first)
        self.assertEqual(groups(action='start', id=first['id'])['A']['dns_diagnostics'], ZERO)
        second = groups(action='save', name='B', port=ports.free_port())['B']
        groups(action='start', id=second['id'])
        for group, target in ((first, 'hidden.invalid'), (second, '192.0.2.123'), (second, '[2001:db8::23]')):
            self.assertTrue(self.request(group['port'], f'http://{target}/private-marker').endswith(b'fixture'))
        self.assertIn(b' 400 ', self.request(first['port'], '/not-a-proxy-request'))
        for target in ('/status', '/metrics'):
            self.assertNotIn(b'dns_diagnostics', self.request(second['port'], target))
        denied = server.client.get(ROUTE, headers={'X-Workbench-Token': ''})
        self.assertEqual(denied.status_code, 403)
        self.assertNotIn('dns_diagnostics', denied.text)
        rows = groups()
        self.assertEqual(rows['A']['dns_diagnostics'], dict(ZERO, hostname=1))
        second_total = dict(ZERO, ipv4=1, ipv6=1)
        self.assertEqual(rows['B']['dns_diagnostics'], second_total)
        self.assertNotIn('dns_diagnostics', json.dumps(server.app.groups().status()))
        self.assertNotIn('dns_diagnostics', (home / 'group-ports.json').read_text(encoding='utf-8'))

        stopped = groups(action='stop', id=first['id'])
        self.assertNotIn('dns_diagnostics', stopped['A'])
        self.assertEqual(stopped['B']['dns_diagnostics'], second_total)
        self.assertEqual(groups(action='start', id=first['id'])['A']['dns_diagnostics'], ZERO)
        groups(action='stop', id=second['id'])
        groups(action='delete', id=second['id'])
        replacement = groups(action='save', name='C', port=second['port'])['C']
        self.assertNotEqual(second['id'], replacement['id'])
        self.assertEqual(groups(action='start', id=replacement['id'])['C']['dns_diagnostics'], ZERO)
        resolver.assert_not_called()

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_summary_is_scoped_to_the_running_row_and_current_response(self):
        node_ok(keyboard.NODE + keyboard.script() + r"""
(async () => {
  await tick();
  const row = i => root.tree.filter(el => el.tag === 'tr')[i+1].tree.map(el => el.text).join(' ');
  data.groups[0].dns_diagnostics = {hostname:0, ipv4:99, ipv6:0};
  data.groups[1].dns_diagnostics = {hostname:2, ipv4:0, ipv6:3, advice:'private-marker'};
  await refresh();
  assert.doesNotMatch(row(0), /IPv4|socks5h/);
  assert.match(row(1), /Hostnames 2.*IPv4 0.*IPv6 3/);
  assert.match(row(1), /does not prove a DNS leak.*socks5h/);
  assert.doesNotMatch(row(1), /private-marker/);
  currentTab = 'results';
  document.events['pwb:tab']();
  assert.doesNotMatch(row(1), /Hostnames|socks5h/);
  currentTab = 'gateway';
  document.events['pwb:tab']();
  assert.doesNotMatch(row(1), /Hostnames|socks5h/);
  await tick();
  assert.match(row(1), /Hostnames 2/);
  rejectNext = true;
  await refresh();
  assert.doesNotMatch(row(1), /Hostnames|socks5h/);
  data.groups[1].dns_diagnostics = {hostname:1, ipv4:0, ipv6:0};
  await refresh();
  assert.match(row(1), /Hostnames 1.*IPv4 0.*IPv6 0/);
  assert.doesNotMatch(row(1), /socks5h/);
  data.groups[1].dns_diagnostics.ipv4 = 'private-marker';
  await refresh();
  assert.doesNotMatch(row(1), /private-marker|Hostnames|socks5h/);
})().catch(err => { console.error(err); process.exitCode = 1; });
""")
