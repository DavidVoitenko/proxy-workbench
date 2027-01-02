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
        for version in ('1.15-beta.1', '1.15.0-beta.7', '1.15.3', '1.17.0', '2.0.0'):
            self.assertEqual(self.fragment('tcp', version), [{'tls_fragment': 'segment'}])
            self.assertEqual(self.fragment('record', version), [{'tls_fragment': 'record'}])
        self.assertEqual(self.fragment('tcp', 'unknown'), [{'tls_fragment': True}])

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
        with self.assertRaises(UnblockError) as caught:
            peer(some, '1.17.0')
        self.assertEqual((caught.exception.code, caught.exception.detail), ('nothing_supported', 'unsupported_field'))

    def test_narrow_wireguard_is_skipped_in_a_mixed_profile_for_117(self):
        vless_node = Node.build(dict(type='vless', server='a.example', port=443, uuid='11111111-2222-4333-8444-555555555555', tls=True, servername='a.example'), 'one')
        narrow = wireguard('10.0.0.0/8')
        rendered = profile_singbox.build([vless_node, narrow], profile.Options(), version='1.17.0')
        self.assertNotIn('endpoints', rendered.config)
        self.assertEqual([item['tag'] for item in rendered.config['outbounds'] if item['type'] == 'vless'], ['one'])
        self.assertEqual([(item.name, item.kind, item.code) for item in rendered.skipped], [('wide', 'wireguard', 'unsupported_field')])
        exported = share.export([vless_node, narrow], 'sing-box', version='1.17.0')
        self.assertEqual([(item.code,) for item in exported.skipped], [('unsupported_field',)])
        with self.assertRaises(UnblockError) as caught:
            share.export([narrow], 'sing-box', version='1.17.0')
        self.assertEqual((caught.exception.code, caught.exception.detail), ('nothing_supported', 'unsupported_field'))

    def test_wireguard_peer_without_allowed_ips_in_reworded(self):
        config = {'outbounds': [], 'route': {'rules': []}, 'endpoints': [{'peers': [{'public_key': 'k'}]}]}
        self.assertEqual(profile_singbox._reworded(config, '1.15.0')['endpoints'][0]['peers'][0], {'public_key': 'k'})

    def test_the_version_is_in_the_request(self):
        for agent, version in ((SFI, '1.15.0'), ('SFA/1.14.12 (662; sing-box 1.14.12; language ru)', '1.14.12'),
                               ('Sing-box/1.15.0', '1.15.0'),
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
        from pathlib import PureWindowsPath
        self.assertFalse(self.job.reads('servers/iphone.ru.json', '1.12.25'))
        self.assertFalse(self.job.reads('servers/iphone.json', '1.12.25'))
        self.assertFalse(self.job.reads('servers\\iphone.json', '1.12.25'))
        self.assertTrue(self.job.reads('servers/iphone.zh-CN.json', '1.15.0-beta.7'))
        self.assertTrue(self.job.reads('servers/DE.json', '1.12.25') and self.job.reads('iphone.json', '1.12.25'))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'servers').mkdir()
            (root / 'servers/iphone.json').write_text('{"outbounds": []}', 'utf-8')
            real_rel = Path.relative_to
            with patch.object(Path, 'relative_to', lambda self, other: PureWindowsPath(str(real_rel(self, other)).replace('/', '\\'))):
                self.assertEqual(list(self.job.published(root)), ['servers/iphone.json'])

    def test_every_kind_of_server_is_in_its_profile(self):
        for version in (None, '1.12.25', '1.15.0-beta.7', '1.17.0'):
            for name, rendered in self.job.built(version).items():
                self.assertEqual(rendered.skipped, (), (version, name))


class Table(unittest.TestCase):
    """What published programs have opened, and how the window learns it."""

    @classmethod
    def setUpClass(cls):
        cls.table, cls.cores, cls.common = load('table'), load('cores'), load('common')

    @staticmethod
    def row(**more):
        return dict(dict(program='xray', version='26.1.1', system='linux', kind='vless', client='v2rayng', way='link', opens=True,
                         wrong_key_opens=False, key_was_changed=True), **more)

    def test_only_what_opened_is_in_the_table(self):
        rows = [self.row(), self.row(way='picture', same_text=True), self.row(kind='hysteria2', opens=False, said='x'),
                self.row(program='sing-box', kind='hysteria2', way=None, opens=False, refused='unsupported'),
                self.row(program='mihomo', wrong_key_opens=True),
                dict(program='v2rayng', version='2', system='android', kind='vless', client='v2rayng', way='link', opens=True, closed_again=True),
                dict(program='hiddify', version='6', system='android', kind='vless', client='hiddify', way='link', opens=True, closed_again=False)]
        found = self.table.build(rows, '2027-01-02')
        self.assertEqual(found['programs'], {
            'v2rayng': {'android': dict(version='2', opens=['vless'], ways=['link'])},
            'xray': {'linux': dict(version='26.1.1', opens=['vless'], ways=['link', 'picture'])}})
        self.assertEqual(self.table.lost(found, found, {('xray', 'linux')}), [])
        worse = self.table.build(rows[:1], '2027-01-09')
        self.assertEqual(self.table.lost(worse, found, {('xray', 'linux')}),
                         ['xray on linux: picture opened a page with version 26.1.1 and does not now'])

    def test_missing_platforms_fail_strict_and_keep_old_table(self):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        before = dict(schema=1, checked='2027-01-02', programs={
            'xray': {'linux': dict(version='26.1.1', opens=['vless'], ways=['link'])},
            'v2rayng': {'android': dict(version='2.3.15', opens=['vless'], ways=['link'])}})
        self.assertEqual(self.table.missing(before, {('xray', 'linux')}),
                         ['v2rayng on android: missing from this run'])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'linux.json').write_text(json.dumps([self.row()]), 'utf-8')
            table_path = APPS.parents[1] / 'proxy_workbench/unblock/sharing/app_proof_table.py'
            original = table_path.read_text('utf-8')
            stderr = io.StringIO()
            with patch.object(self.table.app_proof, 'table', return_value=before), \
                    redirect_stdout(io.StringIO()), redirect_stderr(stderr):
                code = self.table.main([str(root), '--write', '--strict'])
            self.assertEqual(code, 1)
            self.assertIn('v2rayng on android: missing from this run', stderr.getvalue())
            self.assertEqual(table_path.read_text('utf-8'), original)

    def test_the_window_hears_about_it(self):
        from proxy_workbench.unblock.sharing import app_proof
        table = dict(schema=1, checked='2027-01-02', programs={'hiddify': {'android': dict(version='6', opens=['vless'], ways=['link'])}})
        with patch.object(app_proof, 'TABLE', table):
            self.assertEqual(app_proof.of('hiddify', 'android'), dict(version='6', opens=['vless'], ways=['link'], checked='2027-01-02'))
            self.assertIsNone(app_proof.of('hiddify', 'ios'))
            self.assertIsNone(app_proof.of('karing', 'android'))
            from proxy_workbench.unblock.service import files
            clients = {(row['id'].partition('@')[0], row['platform']): row['proof'] for row in files.share_clients(None)['clients']}
        self.assertEqual({key for key, proof in clients.items() if proof}, {('hiddify', 'android')})

    def test_the_command_prints_it(self):
        done = subprocess.run([sys.executable, '-m', 'proxy_workbench', 'vpn-compat', '--apps'], capture_output=True, text=True, cwd=APPS.parents[1])
        body = json.loads(done.stdout)
        self.assertEqual((done.returncode, body['ok'], body['code']), (0, True, 'applications_checked'))
        self.assertRegex(body['checked'], r'^\d{4}-\d\d-\d\d$')
        for systems in body['programs'].values():
            for row in systems.values():
                self.assertTrue(row['version'] and row['opens'] and row['ways'])

    def test_xray_gets_what_its_applications_read_from_our_links(self):
        from proxy_workbench.unblock.nodes.links import to_link
        from proxy_workbench.unblock.servers import server
        reality, hysteria = map(to_link, server.client_nodes(server.create_plan('203.0.113.7', cover='www.example.com')))
        first, second = self.cores.xray_outbound(reality), self.cores.xray_outbound(hysteria)
        self.assertEqual((first['settings']['flow'], first['streamSettings']['realitySettings']['serverName']), ('xtls-rprx-vision', 'www.example.com'))
        self.assertRegex(second['streamSettings']['tlsSettings']['pinnedPeerCertSha256'], '^[0-9a-f]{64}$')
        self.assertEqual(second['streamSettings']['finalmask']['udp'][0]['type'], 'salamander')
        for link in (reality, hysteria):        # The wrong key is another key, and the rest stays.
            wrong = self.cores.spoiled(link)
            self.assertNotEqual(wrong, link)
            self.assertEqual(wrong.partition('@')[2], link.partition('@')[2])

    def test_every_pinned_file_has_its_sum(self):
        for name, pin in self.common.PINS.items():
            for system in set(pin) - {'version'}:
                url, digest = pin[system]
                self.assertRegex(digest, '^[0-9a-f]{64}$')
                self.assertTrue(url.startswith('https://github.com/') and pin['version'] in url, name)

    def test_this_machine_closes_log_and_allows_existing_server_dir(self):
        opened = []
        real_open = open

        def tracked_open(file, *args, **kwargs):
            handle = real_open(file, *args, **kwargs)
            if str(file).endswith('server.log'):
                opened.append(handle)
            return handle

        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            (work / 'server').mkdir()
            fake_proc = type('P', (), {'kill': lambda self: None, 'wait': lambda self, timeout=None: 0})()
            with patch('builtins.open', tracked_open), \
                    patch.object(self.cores.socket, 'getaddrinfo', return_value=[(0, 0, 0, '', ('203.0.113.7', 0))]), \
                    patch.object(self.cores.subprocess, 'run'), \
                    patch.object(self.cores.subprocess, 'Popen', return_value=fake_proc), \
                    patch.object(self.cores.time, 'sleep'), \
                    patch.object(self.cores, 'program', return_value=work / 'mihomo'), \
                    patch.object(self.cores, 'Owner') as owner:
                owner.return_value.run.return_value = {}
                self.cores.this_machine(work)
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].closed, 'server.log handle must be closed after Popen')

    def test_main_waits_for_killed_processes(self):
        calls = []

        class Proc:
            def __init__(self, name):
                self.name = name

            def kill(self):
                calls.append(('kill', self.name))

            def wait(self, timeout=None):
                calls.append(('wait', self.name))
                return 0

        with tempfile.TemporaryDirectory() as folder:
            work, out = Path(folder) / 'w', Path(folder) / 'out.json'
            owner = type('O', (), {'keys': lambda self: []})()
            with patch.object(self.cores, 'this_machine', return_value=(owner, (Proc('page'), Proc('core')))), \
                    patch.object(self.cores, 'look', return_value=[]), \
                    patch.object(self.cores, 'pictures', return_value=(0, 0)), \
                    patch('sys.argv', ['cores.py', '--system', 'windows', '--work', str(work), '--out', str(out)]):
                self.assertEqual(self.cores.main(), 0)
        self.assertEqual(calls, [('kill', 'page'), ('wait', 'page'), ('kill', 'core'), ('wait', 'core')])

    def test_iphone_opens_closes_server_socket_on_error_and_success(self):
        iphone = load('iphone')
        events = []

        class FakeServer:
            server_port = 12345

            def __init__(self, *args, **kwargs):
                events.append('init')
                self.socket = None

            def serve_forever(self):
                events.append('serve')

            def shutdown(self):
                events.append('shutdown')

            def server_close(self):
                events.append('server_close')

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.object(iphone, '_certificate', return_value=(root / 'c.pem', root / 'k.pem')), \
                    patch.object(iphone.http.server, 'ThreadingHTTPServer', FakeServer), \
                    patch.object(iphone.ssl.SSLContext, 'load_cert_chain', side_effect=RuntimeError('bad cert')), \
                    self.assertRaises(RuntimeError):
                iphone.opens(Path('sing-box'), '1.14.13', root)
        self.assertEqual(events, ['init', 'server_close'])

        events.clear()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fake_proc = type('P', (), {'kill': lambda self: None, 'wait': lambda self, timeout=None: 0})()
            fake_done = subprocess.CompletedProcess([], 0, 'through the server', '')
            with patch.object(iphone, '_certificate', return_value=(root / 'c.pem', root / 'k.pem')), \
                    patch.object(iphone.http.server, 'ThreadingHTTPServer', FakeServer), \
                    patch.object(iphone.ssl.SSLContext, 'load_cert_chain'), \
                    patch.object(iphone.ssl.SSLContext, 'wrap_socket', side_effect=lambda s, **_: s), \
                    patch.object(iphone.subprocess, 'Popen', return_value=fake_proc), \
                    patch.object(iphone.subprocess, 'run', return_value=fake_done):
                self.assertEqual(iphone.opens(Path('sing-box'), '1.14.13', root), '')
        self.assertIn('shutdown', events)
        self.assertEqual(events[-1], 'server_close')

    def test_this_machine_cleans_up_started_processes_on_failure(self):
        calls = []

        def make_proc(name):
            return type('P', (), {
                'kill': lambda self: calls.append(('kill', name)),
                'wait': lambda self, timeout=None: calls.append(('wait', name)) or 0,
            })()

        procs = iter([make_proc('page'), make_proc('core')])
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            with patch.object(self.cores.socket, 'getaddrinfo', return_value=[(0, 0, 0, '', ('203.0.113.7', 0))]), \
                    patch.object(self.cores.subprocess, 'run'), \
                    patch.object(self.cores.subprocess, 'Popen', side_effect=lambda *_, **__: next(procs)), \
                    patch.object(self.cores.time, 'sleep'), \
                    patch.object(self.cores, 'program', return_value=work / 'mihomo'), \
                    patch.object(self.cores, 'Owner') as owner, \
                    self.assertRaises(SystemExit):
                owner.return_value.run.side_effect = SystemExit('add failed')
                self.cores.this_machine(work)
        self.assertEqual(calls, [('kill', 'page'), ('wait', 'page'), ('kill', 'core'), ('wait', 'core')])

    def test_cores_main_cleans_up_when_key_check_fails(self):
        calls = []

        def make_proc(name):
            return type('P', (), {
                'kill': lambda self: calls.append(('kill', name)),
                'wait': lambda self, timeout=None: calls.append(('wait', name)) or 0,
            })()

        with tempfile.TemporaryDirectory() as folder:
            work, out = Path(folder) / 'w', Path(folder) / 'out.json'
            owner = type('O', (), {'keys': lambda self: (_ for _ in ()).throw(RuntimeError('boom'))})()
            with patch.object(self.cores, 'this_machine', return_value=(owner, (make_proc('page'), make_proc('core')))), \
                    patch('sys.argv', ['cores.py', '--system', 'windows', '--work', str(work), '--out', str(out)]), \
                    self.assertRaises(RuntimeError):
                self.cores.main()
        self.assertEqual(calls, [('kill', 'page'), ('wait', 'page'), ('kill', 'core'), ('wait', 'core')])

    def test_phone_serve_and_attempt_cleanup_on_timeout(self):
        phone = load('phone')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            web_dir = root / 'web'
            web_dir.mkdir()
            served = phone.serve(web_dir)
            self.assertIsInstance(served, tuple)
            server, port = served
            try:
                self.assertIsInstance(port, int)
                self.assertGreater(port, 0)
            finally:
                server.shutdown()
                server.server_close()

            commands = []

            class FakePhone:
                def __init__(self):
                    self.answer = ''
                    self.shots = root / 'shots'
                    self.shots.mkdir()

                def shell(self, *words, timeout=60):
                    commands.append(('shell', *words))
                    return ''

                def adb(self, *words, timeout=60, raw=False):
                    commands.append(('adb', *words))
                    return ''

                def opens(self):
                    return False

                def shot(self, name):
                    pass

            with patch.object(phone, 'install'), \
                    patch.object(phone, 'walk', side_effect=subprocess.TimeoutExpired(['adb'], 1)), \
                    self.assertRaises(subprocess.TimeoutExpired):
                phone.attempt(FakePhone(), 'sing-box', {'kind': 'vless'}, {'deeplink': 'sing-box://x'}, 'link', root, 12345)
            self.assertIn(('shell', 'am', 'force-stop', 'io.nekohasekai.sfa'), commands)
            self.assertIn(('adb', 'uninstall', 'io.nekohasekai.sfa'), commands)

    def test_app_proof_handles_missing_target_and_invalid_date(self):
        from tests.support import web_support as web
        script = (APPS.parents[1] / 'frontend/app/app-proof.js').read_text('utf-8')
        web.node_ok(f"""
const assert = require('node:assert/strict');
const lang = 'en';
const els = {{}};
const makeEl = (id = '') => ({{
  id, hidden: false, textContent: '', className: '',
  before(node) {{ els[node.id] = node; }},
}});
const document = {{
  getElementById: id => els[id] || null,
  createElement: () => makeEl(),
  addEventListener() {{}},
}};
const uiLabel = (key, args) => key + ':' + JSON.stringify(args);
""" + script + """
appProof(null, { name: 'v2rayNG', proof: { version: '2.0', opens: ['vless'], checked: '2027-01-02' } });
const anchor = makeEl('phone-store');
appProof(anchor, { name: 'v2rayNG', proof: { version: '2.0', opens: ['vless'], checked: 'not-a-date' } });
assert.equal(document.getElementById('ob-phone-proof').hidden, true);
assert.equal(document.getElementById('ob-phone-proof').textContent, '');
appProof(anchor, { name: 'v2rayNG', proof: { version: '', opens: ['vless'], checked: '2027-01-02' } });
assert.equal(document.getElementById('ob-phone-proof').hidden, true);
appProof(anchor, { name: 'v2rayNG', proof: { version: '2.3.15', opens: ['vless'], checked: '2027-01-02' } });
assert.equal(document.getElementById('ob-phone-proof').hidden, false);
""")


if __name__ == '__main__':
    unittest.main()
