"""Profiles in the words of the version that reads them, and the job that asks the newest sing-box every day."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.unblock.nodes import profile, profile_singbox
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.sharing import share, share_home
from .test_unblock_share_home import HERE, Case

APPS = Path(__file__).resolve().parents[3] / 'packaging/client_apps'
SFI = 'SFI/1.15.0 (Build 812; sing-box 1.15.0-beta.7; language en_US)'


def load(name):
    with patch.object(sys, 'path', [str(APPS), *sys.path]):
        return __import__(name)


def wireguard(*networks):
    return Node.build({'type': 'wireguard', 'server': '203.0.113.5', 'port': 443, 'ip': '10.9.0.2', 'udp': True,
                       'private-key': 'eCtXsJZ27+4PbhDkHnB923tkUn2Gj59wZw5wFA75MnU=', 'public-key': 'Cr8hWlKvtDt7nrvf+f0brNQQzabAqrjfBvas9pmowjo=',
                       'allowed-ips': list(networks)}, 'wide')


class Words(unittest.TestCase):
    """sing-box 1.15 says these two things in another way, and 1.17 no longer reads the old one."""

    def fragment(self, method, version):
        config = profile_singbox.build([], profile.Options(mode='blocked', fragment=method, desync_port=1), version=version).config
        return [{key: value for key, value in rule.items() if 'fragment' in key} for rule in config['route']['rules'] if any('fragment' in key for key in rule)]

    def test_the_handshake_is_divided_in_the_words_of_the_version(self):
        for version in (None, '1.12.25', '1.14.12'):
            self.assertEqual(self.fragment('tcp', version), [{'tls_fragment': True}])
            self.assertEqual(self.fragment('record', version), [{'tls_record_fragment': True}])
        for version in ('1.15.0-beta.7', '1.15.3', '1.17.0', '2.0.0'):
            self.assertEqual(self.fragment('tcp', version), [{'tls_fragment': 'segment'}])
            self.assertEqual(self.fragment('record', version), [{'tls_fragment': 'record'}])

    def test_the_same_inside_a_server(self):
        node = Node.build(dict(type='trojan', server='a.example', port=443, password='x'), 'one')
        options = profile.Options(fragment='record', desync_port=1)
        old, new = (profile_singbox.build([node], options, version=version).config for version in ('1.14.0', '1.15.0'))
        tls = [next(item['tls'] for item in config['outbounds'] if item['type'] == 'trojan') for config in (old, new)]
        self.assertEqual((tls[0]['record_fragment'], 'fragment' in tls[0]), (True, False))
        self.assertEqual((tls[1]['fragment'], 'record_fragment' in tls[1]), ('record', False))

    def test_networks_behind_wireguard(self):
        def peer(node, version):
            return profile_singbox.build([node], profile.Options(), version=version).config['endpoints'][0]['peers'][0].get('allowed_ips')
        everything, some = wireguard('0.0.0.0/0', '::/0'), wireguard('10.0.0.0/8')
        self.assertEqual([peer(everything, version) for version in (None, '1.14.9', '1.15.0', '1.17.0')],
                         [['0.0.0.0/0', '::/0'], ['0.0.0.0/0', '::/0'], None, None])
        self.assertEqual([peer(some, version) for version in (None, '1.15.0')], [['10.0.0.0/8']] * 2)
        # Without the old word nothing would keep the other networks away from this server.
        with self.assertRaisesRegex(UnblockError, 'unsupported_field'):
            peer(some, '1.17.0')

    def test_the_version_is_in_the_request(self):
        for agent, version in ((SFI, '1.15.0'), ('SFA/1.14.12 (662; sing-box 1.14.12; language ru)', '1.14.12'),
                               ('Karing/1.2.29 sing-box/1.12.8', '1.12.8'), ('Mozilla/5.0', None), ('', None), (None, None)):
            self.assertEqual(profile_singbox.version_of(agent), version)


class Renewed(Case):
    async def test_the_list_that_renews_itself_answers_in_these_words(self):
        asked = []

        def make(client, group, version=None):
            asked.append(version)
            return share.export([Node(node.name, node.options, 'public') for node in (wireguard('0.0.0.0/0', '::/0'),)], client,
                                allow_public=True, version=version)
        feed = await share_home.Feed(make, **HERE).start()
        self.addAsyncCleanup(feed.close)
        path = feed.url('sing-box').removeprefix(feed.address)
        peers = []
        for agent in (SFI, 'curl/8'):
            answer = await self.say(feed.port, f'GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{feed.port}\r\nUser-Agent: {agent}\r\n\r\n'.encode())
            peers.append(json.loads(answer.partition(b'\r\n\r\n')[2])['endpoints'][0]['peers'][0])
        self.assertEqual(asked, ['1.15.0', None])
        self.assertEqual(['allowed_ips' in peer for peer in peers], [False, True])


class Daily(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.job = load('iphone')

    @staticmethod
    def row(version, prerelease=False, digest='sha256:' + 'ab' * 32, **more):
        return dict(tag_name='v' + version, prerelease=prerelease, assets=[dict(name=f'sing-box-{version}-linux-amd64.tar.gz', digest=digest)], **more)

    def test_the_newest_stable_and_the_newest_trial(self):
        rows = [self.row('1.14.9'), self.row('1.15.0-beta.7', True), self.row('1.14.12'), self.row('1.15.0-alpha.30', True), self.row('1.13.21'),
                self.row('1.15.0-rc.1', True, digest=None), self.row('1.16.0', draft=True), dict(tag_name='nightly', prerelease=True)]
        found = self.job.newest(rows)
        self.assertEqual({kind: row[0] for kind, row in found.items()}, {'stable': '1.14.12', 'next': '1.15.0-beta.7'})
        self.assertEqual(found['stable'][1], 'ab' * 32)
        self.assertEqual(set(self.job.newest([*rows, self.row('1.15.0')])), {'stable'})     # The trial is no longer the next one.
        with self.assertRaises(SystemExit):
            self.job.newest(rows[1:2])

    def test_a_warning_counts_like_a_refusal(self):
        said = 'WARN[0000] legacy TLS fragmentation configuration is deprecated in sing-box 1.15.0 and will be removed in sing-box 1.17.0'
        with tempfile.TemporaryDirectory() as folder:
            def answer(code, text):
                with patch.object(self.job.subprocess, 'run', return_value=subprocess.CompletedProcess([], code, '', text)):
                    return self.job.check(Path('sing-box'), {}, Path(folder))
            self.assertEqual(answer(0, ''), '')
            self.assertEqual(answer(0, 'INFO nothing to see'), '')
            self.assertEqual(answer(0, said), said)
            self.assertIn('unknown field', answer(1, 'FATAL[0000] decode config: unknown field "x"'))
            self.assertEqual(answer(1, ''), 'ended with 1')

    def test_the_profiles_with_groups_are_for_newer_versions(self):
        self.assertFalse(self.job.reads('servers/iphone.ru.json', '1.12.25'))
        self.assertFalse(self.job.reads('servers/iphone.json', '1.12.25'))
        self.assertTrue(self.job.reads('servers/iphone.zh-CN.json', '1.15.0-beta.7'))
        self.assertTrue(self.job.reads('servers/DE.json', '1.12.25') and self.job.reads('iphone.json', '1.12.25'))

    def test_every_kind_of_server_is_in_its_profile(self):
        for version in (None, '1.12.25', '1.15.0-beta.7', '1.17.0'):
            for name, rendered in self.job.built(version).items():
                self.assertEqual(rendered.skipped, (), (version, name))


if __name__ == '__main__':
    unittest.main()
