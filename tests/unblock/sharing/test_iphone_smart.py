# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the published profiles with isolated, local sing-box peers."""
from __future__ import annotations

import contextlib
import http.client
import json
from pathlib import Path
import socket
import socketserver
import struct
import subprocess
import tempfile
import threading
import time
import unittest
from urllib.parse import quote

from .test_iphone_profiles import MIHOMO, SING_BOX, UUID, _node, fresh_iphone, iphone_profiles as ip

LOCAL = '127.0.0.1'
WORDS = fresh_iphone.LABELS['en']
NAMES = fresh_iphone.COUNTRY_NAMES['en']


def _nodes():
    return [
        _node('ss', 1, server='45.1.1.1', name='🇩🇪 A'),
        _node('ss', 2, server='45.2.1.1', name='🇩🇪 B'),
        _node('vless', 3, server='45.3.1.1', name='🇪🇸 C'),
        _node('vless', 4, server='45.4.1.1', name='🇪🇸 D'),
        _node('trojan', 5, server='46.1.1.1', name='🇫🇷 E', password='exit', sni='exit.example'),
    ]


def _port():
    with socket.socket() as sock:
        sock.bind((LOCAL, 0))
        return sock.getsockname()[1]


def _http(port, path, method='GET', value=None):
    with contextlib.closing(http.client.HTTPConnection(LOCAL, port, timeout=4)) as conn:
        conn.request(method, path, json.dumps(value) if value else None, {'Connection': 'close'})
        with conn.getresponse() as response:
            return response.status, response.read(2 << 20)


class Origin(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(4)
        line = self.rfile.readline(4096)
        if not line:
            return
        while self.rfile.readline(4096).strip():
            pass
        self.server.queries.append(line)
        body = self.server.body
        with contextlib.suppress(ConnectionError):  # Probes may close after sending HEAD.
            self.wfile.write(b'HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: %d\r\n\r\n' % len(body) + body)


class Resolver(socketserver.StreamRequestHandler):
    """Reply with loopback. A direct site can only open if its DNS went through a peer."""
    def handle(self):
        self.connection.settimeout(4)
        while length := self.rfile.read(2):
            data = self.rfile.read(int.from_bytes(length, 'big'))
            end = data.index(b'\0', 12) + 5
            question = data[12:end]
            answer = (data[:2] + bytes.fromhex('81800001000100000000') + question
                      + bytes.fromhex('c00c000100010000000100047f000001'))
            self.server.queries.append(question)
            self.wfile.write(struct.pack('!H', len(answer)) + answer)


class Loopback(unittest.TestCase):
    def serve(self, body=b'', handler=Origin):
        server = self.enterContext(socketserver.ThreadingTCPServer((LOCAL, 0), handler))
        server.daemon_threads = True
        server.body, server.queries = body, []
        thread = threading.Thread(target=server.serve_forever, args=(.03,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server

    def start(self, cfg, api, name, *, clash=False):
        path = self.folder / (name + '.json')
        path.write_text(json.dumps(cfg, ensure_ascii=False))
        log = self.enterContext((self.folder / (name + '.log')).open('w+'))
        command = ([MIHOMO, '-d', str(self.folder), '-f', str(path)] if clash else
                   [SING_BOX, 'run', '-c', str(path)])
        proc = subprocess.Popen(command, cwd=self.folder, stdout=log, stderr=log)
        self.addCleanup(self.stop, proc)
        deadline = time.monotonic() + 10
        while proc.poll() is None and time.monotonic() < deadline:
            try:
                if _http(api, '/version')[0] == 200:
                    if not clash or json.loads(_http(api, '/providers/rules')[1])['providers']['ads']['ruleCount']:
                        return proc
            except (OSError, KeyError, json.JSONDecodeError):
                pass
            threading.Event().wait(.025)
        log.seek(0)
        self.fail(log.read(3000))

    @staticmethod
    def stop(proc):
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=3)

    def launch(self, pool, *, clash=False, names=NAMES):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.plain = self.serve(b'direct')
        self.direct = self.plain.server_address[1]
        self.resolver = self.serve(handler=Resolver)
        dns, second = _port(), _port()  # No listener. Only a peer can reach the real ports below.
        source = self.serve(fresh_iphone.ad_files()['iphone.mrs' if clash else 'iphone.srs'])
        ads = _port()
        health = self.serve(b'probe').server_address[1]
        self.api, self.mixed, peer_api = _port(), _port(), _port()
        peers, ports, destinations = [], {}, []
        for label in ('DE', 'ES', 'pair'):
            port = _port()
            ports[label] = port
            dest = self.serve(label.encode()).server_address[1]
            destinations.append(dict(inbound=label, outbound='local', override_address=LOCAL, override_port=dest))
            if label == 'DE':
                peer = dict(type='shadowsocks', method='aes-128-gcm', password='pw')
            elif label == 'ES':
                peer = dict(type='vless', users=[dict(uuid=UUID)])
            elif clash:
                peer = dict(type='shadowsocks', method='aes-128-gcm', password='exit')
            else:
                peer = dict(type='trojan', users=[dict(password='exit')])
            peers.append(dict(peer, tag=label, listen=LOCAL, listen_port=port))
        service = dict(log=dict(level='info'), inbounds=peers,
                       outbounds=[dict(type='direct', tag='local'), dict(type='block', tag='closed')],
                       route=dict(final='closed', rules=[
                           dict(ip_cidr='127.0.0.1/32', port=health, outbound='local'),
                           dict(ip_cidr='127.0.0.1/32', port=ads, outbound='local',
                                override_port=source.server_address[1]),
                           dict(ip_cidr='127.0.0.1/32', port=dns, outbound='local',
                                override_port=self.resolver.server_address[1]),
                           dict(inbound='DE', ip_cidr='127.0.0.1/32', port=second, outbound='local',
                                override_port=ports['pair']),
                           *destinations]),
                       experimental=dict(clash_api=dict(external_controller=f'{LOCAL}:{peer_api}')))
        self.peers = self.start(service, peer_api, 'peers')
        if clash:
            cfg = json.loads(ip.smart_profile(pool, WORDS, country_names=NAMES, sing_box=False).split(b'\n', 1)[1])
            cfg['external-controller'] = f'{LOCAL}:{self.api}'
            cfg['mixed-port'] = self.mixed
            # Make the test upstream, like the real public DNS, subject to the final rules.
            cfg['rule-providers']['loopback-networks']['payload'] = ['127.0.0.2/32']
            cfg['dns']['nameserver'] = [f'tcp://{LOCAL}:{dns}']
            cfg['dns']['proxy-server-nameserver'] = [f'tcp://{LOCAL}:{dns}']
            cfg['rule-providers']['ads']['url'] = f'http://{LOCAL}:{ads}/iphone.mrs'
            for group in cfg['proxy-groups']:
                if 'url' in group:
                    group['url'] = f'http://{LOCAL}:{health}/probe'
            for proxy in cfg['proxies']:
                if 'dialer-proxy' in proxy:
                    proxy.update(type='ss', server=LOCAL, port=second, cipher='aes-128-gcm')
                else:
                    proxy.update(server=LOCAL, port=ports['DE' if proxy['type'] == 'ss' else 'ES'])
                    for field in ('tls', 'flow', 'servername', 'reality-opts', 'client-fingerprint'):
                        proxy.pop(field, None)
        else:
            cfg = json.loads(ip.smart_profile(pool, WORDS, country_names=names, sing_box=True))
            cfg['inbounds'] = [dict(type='mixed', listen=LOCAL, listen_port=self.mixed)]
            cfg['experimental']['clash_api']['external_controller'] = f'{LOCAL}:{self.api}'
            cfg['route']['rule_set'][0]['url'] = f'http://{LOCAL}:{ads}/iphone.srs'
            for i, server in enumerate(cfg['dns']['servers']):
                if server['tag'] in ('dns-open', 'dns-double'):
                    cfg['dns']['servers'][i] = dict(type='tcp', tag=server['tag'], server=LOCAL,
                                                    server_port=dns, detour=server['detour'])
            for outbound in cfg['outbounds']:
                if outbound['type'] == 'urltest':
                    outbound['url'] = f'http://{LOCAL}:{health}/probe'
                if 'server' in outbound:
                    label = {'shadowsocks': 'DE', 'vless': 'ES', 'trojan': 'pair'}[outbound['type']]
                    outbound.update(server=LOCAL, server_port=second if label == 'pair' else ports[label])
                    # Isolate transport and routing from certificate trust on this host.
                    outbound.pop('tls', None)
                    outbound.pop('flow', None)
        return self.start(cfg, self.api, 'client', clash=clash)

    def choose(self, group, choice):
        status, response = _http(self.api, '/proxies/' + quote(group, safe=''), 'PUT', dict(name=choice))
        self.assertEqual(status, 204, (group, choice, response))

    def mode(self, label):
        mode = WORDS['double'] + ' · ' + WORDS[label]
        status, body = _http(self.api, '/configs', 'PATCH', dict(mode=mode))
        self.assertEqual(status, 204, body)
        self.assertEqual(json.loads(_http(self.api, '/configs')[1])['mode'], mode)

    def visit(self, domain):
        try:
            status, body = _http(self.mixed, f'http://{domain}:{self.direct}/')
        except (ConnectionError, http.client.HTTPException):
            return b'closed'
        return body if status == 200 else b'closed'

    @unittest.skipUnless(SING_BOX, 'needs sing-box 1.14')
    def test_select_and_restore_on_loopback(self):
        self.exercise(False)

    @unittest.skipUnless(SING_BOX and MIHOMO, 'needs sing-box and Mihomo')
    def test_clash_select_and_restore_on_loopback(self):
        self.exercise(True)

    @unittest.skipUnless(SING_BOX, 'needs sing-box 1.14')
    def test_fastest_recovers_during_use_when_the_selected_peer_goes_away(self):
        pool = ip.smart_pool(_nodes(), sing_box=True, limit=4)
        client = self.launch(pool)
        self.stop(client)
        cfg = json.loads((self.folder / 'client.json').read_text())
        for group in cfg['outbounds']:
            if group['type'] == 'urltest':
                # Scale the generated timers together, keeping the probe/idle ratio.
                for field in ('interval', 'idle_timeout'):
                    group[field] = f"{int(group[field][:-1]) * 10}ms"
        self.start(cfg, self.api, 'active')
        first = self.visit('example.org')
        self.assertIn(first, (b'DE', b'ES'))
        service = json.loads((self.folder / 'peers.json').read_text())
        self.stop(self.peers)
        service['inbounds'] = [peer for peer in service['inbounds'] if peer['tag'] != first.decode()]
        controller = service['experimental']['clash_api']['external_controller']
        self.start(service, int(controller.rsplit(':', 1)[1]), 'survivors')
        deadline = time.monotonic() + 8
        other = b'ES' if first == b'DE' else b'DE'
        while time.monotonic() < deadline:
            reply = self.visit('example.org')
            if reply == other:
                break
            self.assertIn(reply, (first, b'closed'))
            threading.Event().wait(.05)
        self.assertEqual(reply, other)
        self.assertFalse(self.plain.queries)

    @unittest.skipUnless(SING_BOX, 'needs sing-box 1.14')
    def test_country_rename_with_existing_cache(self):
        pool = ip.smart_pool(_nodes(), sing_box=True, limit=4)
        client = self.launch(pool, names={})
        self.choose('Country', '🇩🇪 DE')
        self.choose('YouTube', '🇪🇸 ES')
        self.choose(WORDS['ads'], WORDS['hide'])
        self.assertEqual(self.visit('example.org'), b'DE')
        self.assertEqual(self.visit('i.ytimg.com'), b'ES')
        self.stop(client)

        # Keep the same cache and locally redirected endpoints, change only group names.
        cfg = json.loads((self.folder / 'client.json').read_text())
        updated = json.loads(ip.smart_profile(pool, WORDS, country_names=NAMES, sing_box=True))
        for old, new in zip(cfg['outbounds'], updated['outbounds'], strict=True):
            for key in ('tag', 'outbounds', 'default'):
                if key in new:
                    old[key] = new[key]
        client = self.start(cfg, self.api, 'localized')
        for group, default in [('Country', 'Fastest'), ('YouTube', 'Same as all')]:
            self.assertEqual(json.loads(_http(self.api, '/proxies/' + group)[1])['now'], default)
        self.assertIn(self.visit('example.org'), (b'DE', b'ES'))
        self.assertEqual(self.visit('ad.doubleclick.net'), b'closed')
        self.choose('Country', '🇪🇸 Spain')
        self.stop(client)
        self.start(cfg, self.api, 'updated')
        self.assertEqual(self.visit('example.org'), b'ES')

    def exercise(self, clash):
        pool = ip.smart_pool(_nodes(), sing_box=not clash, limit=4)
        client = self.launch(pool, clash=clash)
        self.choose('Country', '🇩🇪 Germany')
        self.assertEqual(self.visit('example.org'), b'DE')
        self.choose('Country', '🇪🇸 Spain')
        self.assertEqual(self.visit('example.org'), b'ES')
        self.choose('Country', '🇩🇪 Germany')
        for group, domain in [('YouTube', 'i.ytimg.com'), ('Instagram + Facebook', 'instagram.com'),
                              ('TikTok', 'www.tiktok.com'), ('X', 'x.com'), ('Telegram', 't.me'),
                              (WORDS['ai'], 'chatgpt.com'), (WORDS['video'], 'netflix.com'),
                              (WORDS['music'], 'spotify.com'), (WORDS['games'], 'steampowered.com')]:
            with self.subTest(group=group):
                self.choose(group, '🇪🇸 Spain')
                self.assertEqual(self.visit(domain), b'ES')
                self.assertEqual(self.visit('example.org'), b'DE')
                self.choose(group, WORDS['direct'])
                self.assertEqual(self.visit(domain), b'direct')
                self.choose(group, WORDS['same'])
                self.assertEqual(self.visit(domain), b'DE')
        self.assertTrue(self.resolver.queries)
        self.assertEqual(self.visit('ad.doubleclick.net'), b'DE')
        self.choose(WORDS['ads'], WORDS['hide'])
        self.assertEqual(self.visit('ad.doubleclick.net'), b'closed')
        self.choose(WORDS['ads'], WORDS['show'])
        self.assertEqual(self.visit('ad.doubleclick.net'), b'DE')
        self.choose(WORDS['banks'], WORDS['direct'])
        self.assertEqual(self.visit('www.paypal.com'), b'direct')
        self.assertEqual(self.visit('notpaypal.com'), b'DE')
        change = (lambda label: self.choose(WORDS['double'], WORDS[label])) if clash else self.mode
        change('on')
        self.assertEqual(self.visit('www.paypal.com'), b'pair')
        self.assertEqual(self.visit('example.org'), b'pair')
        self.assertEqual(self.visit('ad.doubleclick.net'), b'pair')
        self.stop(client)
        self.start(json.loads((self.folder / 'client.json').read_text()), self.api, 'again', clash=clash)
        self.assertEqual(self.visit('www.paypal.com'), b'pair')
        change('off')
        self.assertEqual(self.visit('www.paypal.com'), b'direct')
        self.choose(WORDS['banks'], WORDS['vpn'])
        self.assertEqual(self.visit('www.paypal.com'), b'DE')
        self.choose('Country', WORDS['fastest'])
        self.assertIn(self.visit('example.org'), (b'DE', b'ES'))
        sent = len(self.plain.queries)
        self.stop(self.peers)
        for domain in ('www.paypal.com', 'example.org'):
            with contextlib.suppress(TimeoutError):  # A disconnected client may wait for a server.
                self.assertEqual(self.visit(domain), b'closed')
        self.assertEqual(len(self.plain.queries), sent)

    @unittest.skipUnless(SING_BOX and MIHOMO, 'requires both clients')
    def test_no_pair_never_exposes_a_direct_exception(self):
        for clash in (False, True):
            with self.subTest(clash=clash):
                pool = ip.smart_pool(_nodes()[:4], sing_box=not clash, limit=4)
                self.assertIsNone(pool.pair)
                self.launch(pool, clash=clash)
                self.choose(WORDS['banks'], WORDS['direct'])
                self.assertEqual(self.visit('paypal.com'), b'direct')
                if clash:
                    self.choose(WORDS['double'], WORDS['on'])
                else:
                    self.mode('on')
                self.assertEqual(self.visit('paypal.com'), b'closed')
                self.assertEqual(self.visit('example.org'), b'closed')
                self.doCleanups()


def _fixture(directory):
    from urllib.parse import quote

    lines = []
    for i, flag in enumerate(('🇩🇪', '🇪🇸', '🇩🇪', '🇪🇸', '🇫🇷'), start=1):
        lines.append(f'trojan://test{i}@45.{i}.1.1:443?sni=node{i}.example#{quote(flag)}')
    (directory / 'fresh.txt').write_text('\n'.join(lines) + '\n')
    (directory / 'reliable.txt').write_text(lines[1] + '\n')


class SmartProfiles(unittest.TestCase):
    def test_default_paths_and_exits_equal_legacy(self):
        for sb in (True, False):
            with self.subTest(sing_box=sb):
                nodes = _nodes()
                pool = ip.smart_pool(nodes, sing_box=sb, limit=2)
                self.assertEqual(set(pool.countries), {'DE', 'ES'})
                # The country supplements are never added to Fastest.
                body = ip.smart_profile(pool, WORDS, country_names=NAMES, sing_box=sb)
                if sb:
                    old = ip.build_singbox_profile(nodes, limit=2).config
                    cfg = json.loads(body)
                    groups = {g['tag']: g for g in cfg['outbounds']}
                    auto = next(g for g in old['outbounds'] if g['tag'] == 'Auto')
                    exits = {g['tag']: g for g in old['outbounds']}
                    members = 'outbounds'
                    self.assertEqual(cfg['route']['final'], old['route']['final'])
                    before = old['route']['rules']
                    self.assertEqual(cfg['route']['rules'][:len(before)], before)
                    self.assertEqual(cfg['dns']['rules'][:-1], old['dns']['rules'])
                    self.assertEqual(cfg['dns']['servers'][:-1], old['dns']['servers'])
                    self.assertEqual(cfg['experimental']['clash_api'], {'default_mode': 'Double protection · Off'})
                    self.assertEqual(cfg['route']['rule_set'][0]['http_client']['detour'], 'Open')
                    self.assertEqual(groups[WORDS['direct']]['domain_resolver'], 'dns-open')
                else:
                    old = ip.build_clash_profile(nodes, limit=2).config
                    cfg = json.loads(body.split(b'\n', 1)[1])
                    groups = {g['name']: g for g in cfg['proxy-groups'] + cfg['proxies']}
                    auto = next(g for g in old['proxy-groups'] if g['name'] == 'Auto')
                    exits = {g['name']: g for g in old['proxies']}
                    members = 'proxies'
                    self.assertEqual(cfg['rules'][:len(old['rules']) - 2], old['rules'][:-2])
                    self.assertEqual(cfg['rules'][-2:], old['rules'][-2:])
                    self.assertEqual(groups['Double protection']['proxies'][0], 'Off')
                    self.assertEqual(groups['Off']['proxies'], ['PASS'])
                    self.assertEqual(groups['Show']['proxies'], ['PASS'])
                    self.assertTrue(cfg['dns']['respect-rules'])
                    self.assertEqual(cfg['dns']['nameserver'], [ns.split('#')[0] for ns in old['dns']['nameserver']])
                    self.assertEqual(cfg['rule-providers']['ads']['proxy'], 'Open')
                fast = groups[WORDS['fastest']]
                self.assertEqual([groups[tag]['server'] for tag in fast[members]],
                                 [exits[tag]['server'] for tag in auto[members]])
                self.assertEqual(fast['interval'], auto['interval'])
                self.assertEqual(groups['Country'][members][0], 'Fastest')
                for group in ('Open', 'Country', WORDS['same'], WORDS['vpn'], WORDS['ads'],
                              *(WORDS.get(key, key) for key in ip._site_sets())):
                    target = group
                    for _ in range(8):
                        if target in ('Fastest', 'PASS'):
                            break
                        target = groups[target]['default'] if sb else groups[target][members][0]
                    self.assertIn(target, ('Fastest', 'PASS'), group)
                for key in ip._site_sets():
                    choices = groups[WORDS.get(key, key)][members]
                    self.assertEqual(choices[-1], WORDS['direct'])
                    self.assertNotIn(WORDS['direct'], choices[:-1])

    def test_idle_without_slower_failover(self):
        for size in (2, 48, 60):
            nodes = [_node('ss', i, name=f'🇩🇪 {i}') for i in range(1, size + 1)]
            period = max(60, 3 * size)
            for sb in (True, False):
                pool = ip.smart_pool(nodes, sing_box=sb, limit=size)
                smart = ip.smart_profile(pool, WORDS, country_names=NAMES, sing_box=sb)
                builder = ip.build_singbox_profile if sb else ip.build_clash_profile
                for cfg in [builder(nodes, limit=size).config, json.loads(smart.removeprefix(ip.YAML_UPDATE_HEADER))]:
                    for group in cfg['outbounds' if sb else 'proxy-groups']:
                        if group['type'] == 'urltest':
                            self.assertEqual(group['interval'], f'{period}s')
                            self.assertEqual(group['idle_timeout'], f'{period * 2}s')
                            self.assertEqual(group['tolerance'], 50)
                            self.assertEqual(len(group['outbounds']), size)
                        elif group['type'] in ('url-test', 'fallback'):
                            self.assertTrue(group['lazy'])
                            self.assertEqual(group['interval'], 180)
                            self.assertEqual(group['max-failed-times'], 2)

    def test_pair_requires_an_independent_unused_exit(self):
        nodes = _nodes()
        first, second = ip.smart_pool(nodes, sing_box=True, limit=4).pair
        self.assertNotEqual(ip._place(first), ip._place(second))
        for bad in [nodes[-1].replace(password='pw'), nodes[-1].replace(server='45.1.1.2'),
                    nodes[-1].replace(skip_cert_verify=True), nodes[-1].replace(name='Unverified')]:
            pool = ip.smart_pool([*nodes[:-1], bad], sing_box=True, limit=4)
            self.assertIsNone(pool.pair)
            cfg = json.loads(ip.smart_profile(pool, WORDS, country_names=NAMES, sing_box=True))
            self.assertIn({'type': 'block', 'tag': 'On'}, cfg['outbounds'])
        shared = [nodes[0].replace(name='🇩🇪 @sameowner'), *nodes[1:-1], nodes[-1].replace(name='🇫🇷 @sameowner')]
        self.assertIsNone(ip.smart_pool(shared, sing_box=True, limit=4).pair)
        same = [nodes[0], nodes[1].replace(server=nodes[0].server, port=444)]
        self.assertEqual(ip.smart_pool(same, sing_box=True).countries, {})

    def test_languages_stale_files_limits_and_no_implicit_upgrade(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _fixture(path)
            ip.build_branch_profiles(path, all_limit=2)
            before = {name: (path / name).read_bytes() for name in ('iphone.json', 'iphone.yaml')}
            info = fresh_iphone.build(path, all_limit=2)
            self.assertEqual(before, {name: (path / name).read_bytes() for name in before})
            self.assertEqual(len(fresh_iphone.LABELS), 24)
            names = fresh_iphone.COUNTRY_NAMES
            self.assertEqual(names['ru']['DE'], 'Германия')
            self.assertEqual(names['de']['DE'], 'Deutschland')
            self.assertEqual(names['zh-CN']['DE'], '德国')
            for table in names.values():
                self.assertEqual(set(table), set(names['en']))
                self.assertEqual(len(table), 249)
            folder = path / 'servers'
            for ext in ('json', 'yaml'):
                self.assertEqual(info['smart'][ext], dict(countries=['DE', 'ES'], double=True))
                self.assertEqual((folder / f'iphone.en.{ext}').read_bytes(), (folder / f'iphone.{ext}').read_bytes())
                for lang, words in fresh_iphone.LABELS.items():
                    data = (folder / f'iphone.{lang}.{ext}').read_bytes()
                    self.assertLessEqual(len(data), ip.MAX_PROFILE_BYTES)
                    config = json.loads(data.removeprefix(ip.YAML_UPDATE_HEADER))
                    for code, flag in [('DE', '🇩🇪'), ('ES', '🇪🇸')]:
                        country = fresh_iphone.COUNTRY_NAMES[lang][code]
                        self.assertNotEqual(country, code)
                        self.assertIn(flag + ' ' + country, data.decode())
                        self.assertNotIn(flag + ' ' + code + '"', data.decode())
                    for word in words.values():
                        self.assertIn(word, data.decode())
                    if ext == 'json':
                        self.assertEqual(config['route']['final'], 'Open')
                        self.assertNotIn('external_controller', config['experimental']['clash_api'])
            for ext in ('srs', 'mrs'):
                self.assertLessEqual((folder / f'iphone.{ext}').stat().st_size, fresh_iphone.MAX_RULE_BYTES)
            self.assertTrue((folder / 'iphone.LICENSE').is_file())
            self.assertIn('UNICODE LICENSE V3', (folder / 'iphone.LICENSE').read_text())
            self.assertEqual(info['total_bytes'], sum(f.stat().st_size for f in path.rglob('iphone.*')))
            (path / 'reliable.txt').write_text('')
            (path / 'fresh.txt').write_text('trojan://test@45.10.1.1:443?sni=changed.example#New\n')
            fresh_iphone.build(path)
            for ext in ('json', 'yaml'):
                for file in folder.glob(f'iphone.*{ext}'):
                    self.assertNotIn(b'45.2.1.1', file.read_bytes())
            small = fresh_iphone.build(path, max_total_bytes=50_000)
            self.assertFalse(small['smart'])
            self.assertLessEqual(small['total_bytes'], 50_000)
            self.assertFalse(list(folder.glob('iphone.*')))
            self.assertTrue((path / 'iphone.json').exists())

    @unittest.skipUnless(SING_BOX and MIHOMO, 'requires both profile validators')
    def test_every_language_with_real_parsers(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            _fixture(folder)
            fresh_iphone.build(folder, all_limit=2)
            for ext, cmd in [('json', [SING_BOX, 'check', '-c']), ('yaml', [MIHOMO, '-t', '-d', temp, '-f'])]:
                profiles = list((folder / 'servers').glob('iphone.*.' + ext))
                self.assertEqual(len(profiles), 24)
                for path in profiles:
                    with self.subTest(profile=path.name):
                        check = subprocess.run([*cmd, str(path)], cwd=temp, capture_output=True, timeout=15)
                        self.assertEqual(check.returncode, 0, path.name)
