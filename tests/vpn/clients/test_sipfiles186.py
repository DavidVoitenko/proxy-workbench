"""Private SIP008 JSON, loopback HTTPS publisher, simulated node checks and offline client checks."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from uuid import UUID

from proxy_workbench.vpn.clients import nodes as vpn_nodes
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.clients import test_desktopnode209 as desktop, test_node217 as ss, test_node_results202 as results
from tests.vpn.clients import test_nodes201 as nodes, test_resumeprofile213 as resume
from tests.network.corporate import test_subdesktop225 as panel
from tests.network.corporate import test_subscriptionhost214 as feed


_LABEL = 'Private entry · 雪'
_METHODS = ('aes-128-gcm', 'aes-256-gcm', 'chacha20-ietf-poly1305')
_LINKS = [ss.sip002(method) for method in _METHODS] + [ss.ss2022(bits)[0] for bits in (128, 256)]
_ROWS = [dict(id=str(UUID(int=i)), remarks=_LABEL, server=nodes._SERVER,
              server_port=18443, method=method, password=ss._PASSWORD)
         for i, method in enumerate(_METHODS, 1)]
_ROWS.extend(dict(_ROWS[0], id=str(UUID(int=bits)), remarks='', method=f'2022-blake3-aes-{bits}-gcm',
                  password=ss.ss2022(bits)[1], plugin='', plugin_opts='') for bits in (128, 256))
_SING = 'PROXY_WORKBENCH_TEST_SING_BOX'


def document(rows=_ROWS, **changes):
    return json.dumps(dict(version=1, servers=rows) | changes, ensure_ascii=False).encode()


class Documents(unittest.TestCase):
    def test_same_nodes_as_links_and_no_metadata_in_profiles(self):
        links = '\n'.join(_LINKS).encode()
        expected = vpn_nodes.parse(links)
        for counters in ({}, dict(bytes_used=0), dict(bytes_used=2**40, bytes_remaining=0)):
            raw = b'\xef\xbb\xbf\n' + document(**counters)
            self.assertEqual(vpn_nodes.parse(raw), expected)
        with self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
            vpn_nodes.combine([raw, links])
        combined, origins = vpn_nodes.combine([raw, '\n'.join(_LINKS[:3]).encode()])
        self.assertEqual(combined, expected)
        for i, origin in enumerate(origins[:3], 1):
            self.assertEqual(origin['duplicates'], [dict(source=2, source_row=i)])
        for client in ('mihomo', 'sing-box'):
            for node, reference in zip(combined, expected, strict=True):
                args = ('owner.invalid', 15432, client, 'temporary-local')
                actual = vpn_nodes.client_profile(node, *args).to_bytes()
                self.assertTrue(actual == vpn_nodes.client_profile(reference, *args).to_bytes())

    def test_bounds_and_top_level_schema(self):
        rows = [dict(_ROWS[0], id=str(UUID(int=i)), server_port=i) for i in range(1, 10)]
        self.assertEqual(len(vpn_nodes.parse(document(rows[:8]).ljust(16384))), 8)
        raw = document()
        invalid = [
            raw.ljust(16385), raw + raw, document(rows), document([]), document({}), document([None]),
            raw.replace(b'"version": 1,', b''), b'{"version":1}', document(bytes_remaining=0),
            raw.replace(b'"version":', br'"version": 1, "versi\u006fn":'),
            raw.replace(b'"servers":', b'"servers": [], "servers":'),
            raw.replace(b'"id":', br'"id": null, "i\u0064":'),
            document(outbounds=[]), document(proxies=[]), document(plugin=''), document(routes=[]),
        ]
        for value in (True, False, None, '1', 1.0, -1, [], {}, float('nan'), float('inf')):
            invalid.extend((document(version=value), document(bytes_used=value),
                            document(bytes_used=1, bytes_remaining=value)))
        invalid.extend((document(version=2), document(version=0)))
        for i, data in enumerate(invalid):
            with self.subTest(i=i), self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse(data)

    def test_one_invalid_row_rejects_the_whole_list(self):
        first = dict(_ROWS[0], id=nodes._KEY)
        row = _ROWS[1]
        invalid = [None, [], 'ss', dict(first, id=row['id'], remarks='Other')]
        invalid.extend({k: v for k, v in row.items() if k != field} for field in row)
        for key, values in {
            'id': [None, True, 1, 'abc', str(UUID(int=0)), nodes._KEY.upper(), nodes._KEY.replace('-', '')],
            'remarks': [None, False, [], 'a\nb', 'x' * 129],
            'server': ['localhost', 'node.invalid', '127.0.0.1', '10.0.0.1', '::1', 1],
            'server_port': [0, 65536, '443', True, 443.0],
            'method': ['none', 'aes-256-cfb', '2022-blake3-aes-128-gcm', [], 1],
            'password': [None, 'short', 'x' * 129, 'space in password', 123456789012],
            'plugin': ['obfs', ' ', None, False], 'plugin_opts': ['obfs=http', {}, None, False],
            'network': ['tcp'], 'udp': [False], 'tls': [{}], 'bytes_used': [0], 'plugin_args': [''],
        }.items():
            invalid.extend(row | {key: value} for value in values)
        invalid.append(dict(_ROWS[-1], password=_ROWS[-2]['password']))
        for i, value in enumerate(invalid):
            with self.subTest(i=i), self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse(document([first, value]))


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class OwnerImport(unittest.TestCase):
    attach = nodes.Commands.attach
    approve = panel.Subscriptions.approve
    finish = panel.Subscriptions.finish
    download = desktop.DesktopDownload.download

    def setUp(self):
        resume.Resume.setUp(self)
        self.body = document(bytes_used=987654321, bytes_remaining=0)
        self.conf.write_bytes(self.body)
        results.Results.launch(self)

    def redacted(self, reply):
        text = json.dumps(reply, ensure_ascii=False)
        for marker in (_LABEL, '987654321', feed._PATH, *(r[k] for r in _ROWS for k in ('id', 'password'))):
            self.assertFalse(marker in text)
        return reply

    def cli(self, *args, expected=0):
        return self.redacted(nodes.Commands.cli(self, *args, expected=expected))

    def request(self, action, **data):
        reply = desktop.DesktopDownload.request(self, action, **data)
        return reply if 'profile' in reply else self.redacted(reply)

    def export_row(self, i):
        out = self.home / f'client-{i}'
        flags = ['--export-port', str(i), '--client', 'sing-box', '--port', '15432', '--output', str(out)]
        plan = self.cli(*flags)
        self.assertEqual(plan['rows'], [dict(row=i, protocol='ss')])
        consent = ['--confirm-owner', '--confirm', plan['confirm']]
        self.assertEqual(self.cli(*flags, *consent, expected=2)['code'], 'confirmation_required')
        self.assertFalse(out.exists())
        report = self.cli(*flags, *consent, '--confirm-credentials')
        self.assertEqual(report['state'], 'exported')
        path = out / report['filename']
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        profile = json.loads(path.read_bytes())
        local = profile['inbounds'][0]['users'][0]['password']
        reference, = vpn_nodes.parse(_LINKS[i-1].encode())
        expected = vpn_nodes.client_profile(reference, 'owner.invalid', 15432, 'sing-box', local)
        self.assertTrue(path.read_bytes() == expected.to_bytes())
        return path

    def test_local_cli_export_and_stale_review(self):
        plan = self.cli()
        self.assertEqual(self.request('preview', **self.spec)['rows'], plan['rows'])
        self.conf.write_bytes(document(bytes_used=987654322, bytes_remaining=0))
        changed = self.cli('--confirm-owner', '--confirm', plan['confirm'], expected=2)
        self.assertEqual(changed['code'], 'review_changed')
        self.conf.chmod(0o644)
        self.assertEqual(self.cli(expected=2)['code'], 'private_conf_required')
        self.conf.chmod(0o600)
        self.conf.write_bytes(document([_ROWS[0], dict(_ROWS[1], plugin='obfs')]))
        for failed in (self.cli(expected=2), self.request('preview', **self.spec)):
            self.assertEqual(failed['code'], 'invalid_node_list')
        self.start.assert_not_called()
        self.conf.write_bytes(self.body)
        self.export_row(5)
        self.assertEqual(self.probe.call_count, 1)

    @unittest.skipUnless(os.environ.get(_SING) and os.environ.get(_SING + '_SHA256'), 'requires pinned sing-box')
    def test_offline_client_accepts_all_five_cli_exports(self):
        binary = Path(os.environ[_SING]).resolve()
        self.assertEqual(hashlib.sha256(binary.read_bytes()).hexdigest(), os.environ[_SING + '_SHA256'])
        for i in range(1, 6):
            with self.subTest(row=i):
                path = self.export_row(i)
                subprocess.run([binary, 'check', '-c', path], cwd=self.home, capture_output=True,
                               timeout=10, check=True)

    def publisher(self, *bodies):
        self.conf.write_text('https://' + feed._HOST + feed._PATH)
        self.spec.update(subscription_host=feed._HOST, fetch_sha256=hashlib.sha256(bodies[0]).hexdigest())
        server = feed.PrivateSubscription.publisher(self)
        server.answers = [(200, data) for data in bodies]
        return server

    def test_cli_pinned_rejects_changed_metadata_and_invalid_snapshot(self):
        changed = document(bytes_used=987654322, bytes_remaining=0)
        bad = document([_ROWS[0], dict(_ROWS[1], plugin_opts='option')])
        server = self.publisher(self.body, changed, bad)
        flags = ['--subscription-host', feed._HOST, '--resumable', '--fetch-sha256', self.spec['fetch_sha256']]
        consent = ['--confirm-owner', '--confirm-credentials', '--confirm']
        first = self.cli(*flags)
        self.assertFalse(server.requests)
        plan = self.cli(*flags, *consent, first['confirm'])
        self.assertEqual([r['protocol'] for r in plan['rows']], ['ss'] * 5)
        self.assertEqual(self.cli(*flags, *consent, plan['confirm'], expected=2)['code'], 'subscription_changed')
        flags[-1] = hashlib.sha256(bad).hexdigest()
        first = self.cli(*flags)
        self.assertEqual(self.cli(*flags, *consent, first['confirm'], expected=2)['code'], 'invalid_node_list')
        self.assertEqual(len(server.requests), 3)
        self.start.assert_not_called()

    def test_desktop_two_approvals_then_separate_selected_profile(self):
        server = self.publisher(*([self.body] * 4))

        def fetch(action, fields):
            plan = self.request(action, **fields)
            self.assertTrue(plan['fetch_only'])
            start = self.approve(plan)
            self.finish()
            return self.request('status', claim=start['claim'])

        first = self.request('subscription_preview', **self.spec)
        self.assertFalse(self.approve(first, confirm_credentials=False)['ok'])
        self.assertFalse(server.requests)
        review = fetch('subscription_preview', self.spec)
        self.assertEqual(review['rows'], [dict(row=i, protocol='ss') for i in range(1, 6)])
        self.start.assert_not_called()
        self.assertEqual(self.approve(review, 'subscription_check')['state'], 'checking')
        self.finish()
        saved = self.request('results')['results']
        self.assertEqual([r['http_status'] for r in saved['rows']], [204] * 5)
        choice = {k: v for k, v in self.spec.items() if k not in ('serve', 'seconds')}
        choice.update(batch=saved['batch'], row=2, route_ip=desktop.ADDRESS, platform='linux')
        review = fetch('tun_preview', choice)
        self.assertEqual(len(server.requests), 3)
        profile = self.download(review)['profile']
        node, = vpn_nodes.parse(_LINKS[1].encode())
        expected = vpn_nodes.render(node, 'owner.invalid', None, None, address=desktop.ADDRESS, platform='linux')
        self.assertTrue(profile.encode() == expected.to_bytes())
        self.assertEqual(len(server.requests), 4)
        self.assertEqual(self.probe.call_count, 6)
        self.assertFalse(self.download(review)['ok'])
        self.assertNotIn('profile', self.request('status'))
