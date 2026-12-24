"""The ways after everything faster and the memory of what passes: imitated filters, a bundle made here, no network."""
from __future__ import annotations

import asyncio
from contextlib import contextmanager, nullcontext
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.ways import desync, tor, tor_bridges, tor_bundle, tor_way, warp
from proxy_workbench.unblock.diagnosis import passing
from proxy_workbench.unblock.service import auto as service_auto, sites as service_sites, ways as service_ways
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.ways.tor_bridges import parse
from tests.unblock.service.test_unblock_auto import Case
from tests.unblock.service.test_unblock_service import until


UUID = 'b831381d-6324-4d53-ad4f-8cda48b30811'
CERT = 'cert=' + 'A' * 70 + ' iat-mode=0'
OBFS4 = [f'obfs4 192.0.2.{number}:443 {number:040X} {CERT}' for number in range(1, 8)]
WEBTUNNEL = [f'webtunnel [2001:db8::{number}]:443 {number + 20:040X} url=https://bridge{number}.example/x' for number in (1, 2)]
SNOWFLAKE = [f'snowflake 192.0.2.3:80 {40:040X} url=https://broker.example/ fronts=one.example,two.example']


def server(shape, number, port=443):
    """A stranger's server of one kind."""
    base = dict(server=f'198.51.{number // 250}.{number % 250 + 1}', port=port)
    options = {
        'reality': dict(type='vless', uuid=UUID, tls=True, servername='a.example', **{
            'client-fingerprint': 'chrome', 'reality-opts': {'public-key': 'A' * 43, 'short-id': ''}}),
        'web': dict(type='vless', uuid=UUID, tls=True, network='ws', servername='b.example'),
        'tls': dict(type='trojan', password='p', sni='c.example'),
        'quic': dict(type='hysteria2', password='p', sni='d.example'),
        'ss': dict(type='ss', cipher='aes-256-gcm', password='p'),
        'vmess': dict(type='vmess', uuid=UUID, alterId=0, cipher='auto'),
        'wireguard': dict(type='wireguard', ip='10.0.0.2', **{'private-key': 'A' * 43 + '=', 'public-key': 'B' * 43 + '='}),
    }[shape]
    return Node.build({**base, **options}, f'{shape} {number}', 'public')


def result(node, ok):
    return controller.Result(node, 20 if ok else None, None if ok else 'timeout')


class Private(dict):
    def set(self, **changes):
        self.update(changes)


class Memory(unittest.TestCase):
    """What passes: `Passing` over a private store in memory."""

    def setUp(self):
        self.here, self.udp = 'one', 'open'
        self.service = SimpleNamespace(private=Private(), place=lambda more='': self.here,
                                       recent=lambda: SimpleNamespace(udp=self.udp))
        self.memory = passing.Passing(self.service)

    def test_a_kind_is_what_a_filter_sees(self):
        for shape in ('reality', 'web', 'tls', 'quic', 'ss', 'vmess', 'wireguard'):
            self.assertEqual(passing.kind(server(shape, 1)), shape)
        hidden = server('ss', 1).replace(plugin='obfs', plugin_opts={'mode': 'tls', 'host': 'a.example'})
        self.assertEqual(passing.kind(hidden), 'tls')
        ss2022 = server('ss', 2).replace(cipher='2022-blake3-aes-128-gcm', password='A' * 22 + '==')
        self.assertEqual(passing.kind(ss2022), 'ss2022')
        self.assertGreater(passing.KINDS['ss2022'], passing.KINDS['ss'])
        amnezia = server('wireguard', 1).replace(amnezia_wg_option={'jc': 4, 'jmin': 40, 'jmax': 70})
        self.assertEqual(passing.kind(amnezia), 'amnezia')

    def test_first_wave_keeps_diverse_kinds_when_history_favours_one(self):
        ss2022 = [server('ss', 500 + n).replace(cipher='2022-blake3-aes-128-gcm', password='A' * 22 + '==')
                  for n in range(10)]
        nodes = [server('web', n) for n in range(80)]
        for offset, shape in ((100, 'reality'), (200, 'quic'), (300, 'tls')):
            nodes += [server(shape, offset + n) for n in range(10)]
        nodes += ss2022
        self.memory.learn([result(node, passing.kind(node) == 'web') for node in nodes[:60]])
        kinds = [passing.kind(node) for node in self.memory.first(nodes)]
        self.assertEqual(len(kinds), passing.FIRST)
        for name in ('reality', 'quic', 'tls', 'web', 'ss2022'):
            self.assertGreaterEqual(kinds.count(name), 3, f'{name} starved in first wave: {kinds}')

    def test_the_first_look_has_a_few_of_every_kind(self):
        # The list has three hundred servers without a disguise first, as many lists do.
        nodes = [server('ss', number) for number in range(300)]
        nodes += [server(shape, 400 + number) for shape in ('quic', 'web', 'reality', 'tls') for number in range(20)]
        first = self.memory.first(nodes)
        kinds = [passing.kind(node) for node in first]
        self.assertEqual({name: kinds.count(name) for name in kinds}, dict.fromkeys(('ss', 'quic', 'web', 'reality', 'tls'), passing.EACH))
        self.assertEqual(kinds[0], 'reality')

    def test_after_the_look_most_tests_go_to_the_kind_that_passes(self):
        nodes = [server(shape, number + 100 * index) for index, shape in enumerate(('ss', 'tls', 'quic', 'reality'))
                 for number in range(60)]
        look = self.memory.first(nodes)
        self.memory.learn([result(node, passing.kind(node) == 'quic') for node in look])
        kinds = [passing.kind(node) for node in self.memory.order([node for node in nodes if node not in look])]
        self.assertGreaterEqual(kinds[:40].count('quic'), 30)
        self.assertLess(set(kinds[:40]), {'ss', 'tls', 'quic', 'reality'} | {'none'})
        self.assertGreater(len(set(kinds)), 1, 'its servers may be dead, so the others are not forgotten')

    def test_the_next_search_begins_with_what_has_passed(self):
        nodes = [server(shape, number + 100 * index) for index, shape in enumerate(('reality', 'web', 'quic'))
                 for number in range(80)]
        self.memory.learn([result(node, passing.kind(node) == 'web') for node in nodes[60:140]])
        again = passing.Passing(self.service)                       # Another start of the application.
        kinds = [passing.kind(node) for node in again.first(nodes)]
        self.assertGreater(kinds.count('web'), 35)
        self.here = 'two'                                           # Another network knows nothing of it.
        self.assertEqual(again.first(nodes)[0].kind, 'vless')
        self.assertLess([passing.kind(node) for node in again.first(nodes)].count('web'), 10)

    def test_servers_without_a_disguise_go_last_where_they_are_recognised(self):
        nodes = [server(shape, number + 100 * index) for index, shape in enumerate(('ss', 'vmess', 'wireguard', 'tls'))
                 for number in range(10)]
        self.assertIsNone(self.memory.recognised(), 'nobody has looked')
        self.memory.learn([result(node, passing.kind(node) == 'tls') for node in nodes])
        self.assertIs(self.memory.recognised(), True)
        self.assertEqual([passing.kind(node) for node in self.memory.order(nodes)[:10]], ['tls'] * 10)
        self.memory.learn([result(server('ss', number + 500), True) for number in range(20)])
        self.assertIs(self.memory.recognised(), False, 'now they pass')

    def test_a_dead_list_is_not_a_filter(self):
        nodes = [server(shape, number) for shape in ('ss', 'tls') for number in range(20)]
        self.memory.learn([result(node, False) for node in nodes])
        self.assertIsNone(self.memory.recognised())

    def test_the_port_counts_too(self):
        nodes = [server('tls', number, port) for number, port in enumerate((8443, 443) * 30)]
        self.memory.learn([result(node, node.port == 443) for node in nodes])
        fresh = [server('tls', 100 + number, port) for number, port in enumerate((8443, 443) * 20)]
        self.assertGreaterEqual([node.port for node in self.memory.order(fresh)[:20]].count(443), 16)

    def test_servers_over_udp_wait_where_udp_is_closed(self):
        self.udp = 'closed'
        nodes = [server(shape, number) for shape in ('quic', 'ss') for number in range(20)]
        self.assertGreaterEqual([passing.kind(node) for node in self.memory.order(nodes)[:20]].count('ss'), 18)

    def test_own_servers_and_broken_ones_teach_nothing(self):
        mine = Node(server('tls', 1).name, server('tls', 1).options, 'personal')
        self.memory.learn([result(mine, True), controller.Result(server('tls', 2), None, 'invalid'),
                           controller.Result(server('tls', 3), None, 'not_checked')])
        self.assertEqual(self.service.private, {})

    def test_the_memory_is_small_and_survives_damage(self):
        for number in range(40):
            self.here = f'network {number}'
            self.memory.note(tor='obfs4')
        self.assertEqual(len(self.service.private['passing']), 20)
        self.assertEqual(self.memory.known('tor'), 'obfs4')
        self.memory.note(tor=None)
        self.assertIsNone(self.memory.known('tor'))
        for broken in (dict(at=time.time(), kinds=[1]), dict(at=time.time(), kinds=dict(tls='x')),
                       dict(at=time.time(), kinds=dict(tls=[5, 1])), 'text'):
            self.service.private['passing'] = {self.here: broken}
            self.assertEqual(len(self.memory.first([server('tls', 1)])), 1)
        for _ in range(30):
            self.memory.learn([result(server('tls', number), True) for number in range(10)])
        self.assertLessEqual(self.memory._counts('kinds')['tls'][1], 70, 'old tests fade')


class Filtered(Case):
    """The real look over a long list, with an imitated core: `passes(node)` says who comes through the filter."""

    def setUp(self):
        super().setUp()
        self.checked, self.seconds, self.passes, self.refusal = [], .01, lambda node: False, None
        self.clock = time.monotonic()                           # Only the checks move it, so a slow machine changes nothing.
        case = self

        def check(data, nodes, *, want=None, cancelled=None, on_result=None, **options):
            rows, good = [], 0
            for start in range(0, len(nodes), 32):              # What the real one tests at the same time.
                if cancelled() or want and good >= want:
                    break
                case.clock += case.seconds
                for node in nodes[start:start + 32]:
                    case.checked.append(node)
                    rows.append(result(node, case.passes(node)))
                    good += rows[-1].ok
                    on_result(rows[-1])
            return rows + [controller.Result(node, None, 'not_checked') for node in nodes[len(rows):]]

        class Scan:
            def __init__(self, cores, sites, *, want, cancelled, on_result, on_site, **options):
                self.sites, self.want, self.cancelled, self.on_result = sites, want, cancelled, on_result
                self.results = {}

            def stopped(self):
                return self.cancelled() or sum(row.ok for row in self.results.values()) >= self.want

            def run(self, nodes):
                for node in nodes:
                    if self.stopped():
                        return
                    self.results[node.key] = service_sites.Seen(node, dict.fromkeys(self.sites, case.refusal))
                    self.on_result(self.results[node.key])
        for patch in (mock.patch.object(service_sites.Sites, '_look', self.real_look),
                      mock.patch.object(service_sites, '_Scan', Scan), mock.patch.object(controller, 'check', check),
                      mock.patch.object(controller, 'Cores', lambda data: nullcontext()),
                      mock.patch.object(service_sites, 'time', SimpleNamespace(**{**vars(time), 'monotonic': lambda: case.clock}))):
            patch.start()
            self.addCleanup(patch.stop)

    def look(self, nodes, budget=2.0):
        settings = {**self.service.options(), 'ladder': True, 'needed': ['a.test'], 'must_open': []}
        return self.service.sites.choose(nodes, settings, None, lambda: False, budget=budget, want=3)

    def test_a_hard_filter_leaves_time_for_the_sites(self):
        # One kind passes, and of its servers one in five lives. Before, all the time went into looking for sixty.
        nodes = [server(shape, number + 200 * index) for index, shape in enumerate(('ss', 'vmess', 'tls', 'quic', 'reality'))
                 for number in range(120)]
        self.passes, self.seconds = lambda node: (
            passing.kind(node) == 'reality' and int(node.server.rpartition('.')[2]) % 5 == 1), .1
        good = self.look(nodes, budget=.9)
        self.assertEqual({passing.kind(node) for node in good}, {'reality'})
        self.assertGreaterEqual(len(good), 1)
        self.assertLess(len(self.checked), 400)
        kinds = [passing.kind(node) for node in self.checked[passing.FIRST:]][:60]
        self.assertGreater(kinds.count('reality') * 2, len(kinds), 'the look must bring the force to the kind that passes')

    def test_every_server_has_its_turn_once_also_after_a_look_that_ended_early(self):
        nodes = [server(shape, number, port) for number in range(90) for shape, port in (('ss', 8388), ('tls', 443))]
        self.passes, self.refusal = lambda node: passing.kind(node) == 'tls', 'throttled'
        with self.assertRaises(UnblockError):
            self.look(nodes, budget=20)
        self.assertEqual((len(self.checked), {node.key for node in self.checked}), (180, {node.key for node in nodes}))

    def test_an_open_network_is_ready_after_the_look(self):
        self.passes = lambda node: True
        nodes = [server(shape, number + 200 * index) for index, shape in enumerate(('ss', 'tls')) for number in range(100)]
        self.assertEqual(len(self.look(nodes)), 3)
        self.assertLessEqual(len(self.checked), passing.FIRST)

    def test_a_server_that_the_person_has_chosen_is_in_the_first_look(self):
        nodes = [server('ss', number) for number in range(300)]
        self.service.private.set(selected=nodes[250].key[:16])
        self.passes = lambda node: node.key == nodes[250].key
        self.assertEqual(self.look(nodes, budget=.2), (nodes[250],))
        self.assertEqual(self.checked[0].key, nodes[250].key)

    def test_approved_addresses_stay_first_under_limits(self):
        nodes = [server(shape, number + 200 * index) for index, shape in enumerate(('ss', 'reality')) for number in range(40)]
        self.service.found(service_auto.SimpleNamespace(active=True, codes=()))
        with mock.patch.object(self.service, 'ranked', lambda nodes, settings: list(nodes)), self.assertRaises(UnblockError):
            self.look(nodes)
        self.assertEqual([node.key for node in self.checked], [node.key for node in nodes])

    def test_the_reserve_keeps_its_order(self):
        nodes = [server(shape, number + 200 * index) for index, shape in enumerate(('ss', 'reality')) for number in range(60)]
        settings = {**self.service.options(), 'ladder': True, 'needed': ['a.test'], 'must_open': [], 'only': 'reserve'}
        with self.assertRaises(UnblockError):
            self.service.sites.choose(nodes, settings, None, lambda: False, budget=2.0, want=3)
        self.assertEqual([node.key for node in self.checked], [node.key for node in nodes])

    def test_more_time_only_when_somebody_answers(self):
        nodes, self.seconds = [server('tls', number) for number in range(249)], .1
        begun = self.clock
        with self.assertRaises(UnblockError):
            self.look(nodes, budget=.15)
        self.assertLess(self.clock - begun, .3)
        quiet = len(self.checked)
        self.checked.clear()
        self.service.sites.clear()
        self.passes = lambda node: node.key == nodes[200].key or node.key == nodes[2].key
        self.look(nodes, budget=.15)
        self.assertGreater(len(self.checked), quiet)

    def test_the_form_of_the_first_bytes_belongs_to_the_network(self):
        names, here = [item for item in desync.DEFAULTS[1:3]], ['one']
        with mock.patch.object(self.service, 'network', lambda: here[0]):
            self.service.keep_strategy(names[0])
            here[0] = 'two'
            self.assertEqual(self.service.strategy(), names[0], 'the last one anywhere, when nothing is known here')
            self.service.keep_strategy(names[1])
            here[0] = 'one'
            self.assertEqual(self.service.strategy(), names[0])


# Tor -----------------------------------------------------------------------------------------------

def archive(files, **links):
    """A gzip archive like the Expert Bundle, as bytes."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode='w:gz') as package:
        for name, body in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(body), 0o700 if name.startswith('tor/') else 0o600
            package.addfile(info, io.BytesIO(body))
        for name, target in links.items():
            info = tarfile.TarInfo(name.replace('__', '/'))
            info.type, info.linkname = tarfile.SYMTYPE, target
            package.addfile(info)
    return raw.getvalue()


PROGRAM = 'tor.exe' if os.name == 'nt' else 'tor'
FILES = {f'tor/{PROGRAM}': b'#!/bin/false', 'tor/libevent-2.1.so.7': b'library', 'tor/pluggable_transports/lyrebird': b'bridges',
         'tor/pluggable_transports/conjure-client': b'not asked for', 'debug/tor': b'symbols', 'data/geoip': b'countries',
         'tor/pluggable_transports/pt_config.json': json.dumps(dict(bridges=dict(
             snowflake=SNOWFLAKE, obfs4=OBFS4, unknown=['new 192.0.2.1:1']))).encode()}


class Bundle(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.pin(archive(FILES, tor__passwd='/etc/passwd'))

    def pin(self, raw):
        self.raw = raw
        target = vpn_distribution._target()
        name = tor_bundle.PINS[target][0]
        self.enterContext(mock.patch.dict(tor_bundle.PINS, {target: (name, len(raw), hashlib.sha256(raw).hexdigest())}))

    def install(self, *hosts):
        """`hosts`: what each address does, in the order in which they are asked: a number of bytes, or None for silence."""
        plan, self.asked, case = list(hosts), [], self

        @contextmanager
        def response(host, path, deadline, *, offset=0, **route):
            case.asked.append((host, offset, bool(route.get('proxy'))))
            step = plan.pop(0) if plan else len(case.raw)
            if step is None:
                raise OSError
            if step == 'page':
                yield SimpleNamespace(status=200, getheader=lambda name, default=None: {'Content-Length': '5'}.get(name, default))
                return
            body, total = io.BytesIO(case.raw[offset:offset + step]), len(case.raw)
            head = {'Content-Length': str(total - offset), 'Content-Range': f'bytes {offset}-{total - 1}/{total}'}
            yield SimpleNamespace(status=206 if offset else 200, read=body.read,
                                  getheader=lambda name, default=None: head.get(name, default))
        progress = []
        with mock.patch.object(vpn_distribution, '_response', response), mock.patch.object(vpn_distribution, 'sleep'):
            path = tor_bundle.install(self.data, lambda done, total: progress.append((done, total)), tor_bundle.ways())
        return path, progress

    def test_only_the_needed_files_are_unpacked(self):
        self.assertIsNone(tor_bundle.installed(self.data))
        self.assertEqual(tor_bundle.download_bytes(self.data), len(self.raw))
        path, progress = self.install()
        root = path.parent.parent
        self.assertEqual(sorted(item.relative_to(root).as_posix() for item in root.rglob('*') if item.is_file()), [
            'data/geoip', 'tor/libevent-2.1.so.7', 'tor/pluggable_transports/lyrebird',
            'tor/pluggable_transports/pt_config.json', f'tor/{PROGRAM}'])
        self.assertEqual((tor_bundle.installed(self.data), tor_bundle.current(self.data), tor_bundle.download_bytes(self.data)),
                         (path, True, 0))
        self.assertEqual(progress[-1], (len(self.raw), len(self.raw)))
        self.assertEqual(self.asked, [('dist.torproject.org', 0, False)])
        if os.name == 'posix':
            self.assertEqual((path.stat().st_mode & 0o777, root.stat().st_mode & 0o777), (0o700, 0o700))
        self.assertEqual([(name, len(rows)) for name, rows in tor_bundle.builtin(self.data)], [('obfs4', 7), ('snowflake', 1)])

    def test_a_closed_host_and_a_cut_one_give_way_to_the_next(self):
        path, _ = self.install(None, 100, 'page')
        self.assertTrue(path.is_file())
        hosts = [host for host, _ in tor_bundle.HOSTS]
        self.assertEqual([row[0] for row in self.asked[:2]], hosts[:2])
        self.assertEqual(self.asked[-1][1], 100, 'it goes on where the last one was cut')

    def test_another_file_is_never_unpacked(self):
        right, self.raw = self.raw, bytes(len(self.raw))
        with self.assertRaises(Exception) as caught:
            self.install()
        self.assertIn(caught.exception.code, ('archive_mismatch', 'download_failed'))
        self.assertIsNone(tor_bundle.installed(self.data))
        self.raw = right
        self.assertTrue(self.install()[0].is_file())

    def test_a_new_version_takes_the_place_of_the_old_one(self):
        old = self.data / 'unblock' / 'tor-9.0' / 'tor'
        old.mkdir(parents=True)
        (old / PROGRAM).write_bytes(b'old')
        (self.data / 'unblock' / 'tor').mkdir()                 # The state of a running Tor is no version.
        self.assertEqual(tor_bundle.installed(self.data), old / PROGRAM)
        self.assertFalse(tor_bundle.current(self.data))
        path, _ = self.install()
        self.assertEqual((tor_bundle.installed(self.data), old.exists()), (path, False))
        self.assertTrue((self.data / 'unblock' / 'tor').is_dir())

    def test_every_computer_of_the_application_has_a_pin(self):
        self.assertEqual(set(tor_bundle.PINS), set(vpn_distribution._manifest()['targets']))
        for name, size, sha256 in tor_bundle.PINS.values():
            self.assertRegex(name, r'(macos|linux|windows)-\w+')
            self.assertRegex(sha256, '[0-9a-f]{64}')
            self.assertGreater(size, 100)

    def test_the_release_tool_renews_every_pin_and_refuses_a_wrong_file(self):
        sys.path.insert(0, str(Path(tor_bundle.__file__).resolve().parents[3] / 'packaging'))
        self.addCleanup(sys.path.pop, 0)
        import pin_tor
        names = {name for name, _, _ in tor_bundle.PINS.values()}
        rows = {f'tor-expert-bundle-{name}-99.1.tar.gz': name.encode() for name in names}
        sums = ''.join(f'{hashlib.sha256(body).hexdigest()}  {name}\n' for name, body in rows.items()).encode()
        with mock.patch('builtins.print'):
            found = pin_tor.pins('99.1', lambda url, limit=0: rows.get(url.rpartition('/')[2], sums))
            with self.assertRaises(SystemExit):
                pin_tor.pins('99.1', lambda url, limit=0: sums if url.endswith('.txt') else b'other')
        text = pin_tor.rewrite(pin_tor.SOURCE.read_text('utf-8'), '99.1', found)
        space = {'__package__': pin_tor.tor_bundle.__package__}
        exec(compile(text.partition('\ndef ')[0], 'pins', 'exec'), space)
        self.assertEqual((space['VERSION'], {row[0]: row[1:] for row in space['PINS'].values()}), ('99.1', found))

    @unittest.skipUnless(sys.platform == 'darwin', 'the signature of a Mac')
    def test_a_broken_signature_is_replaced_and_a_good_one_stays(self):
        folder = self.data / 'stage'
        (folder / 'tor').mkdir(parents=True)
        broken, good = folder / 'tor' / 'tor', folder / 'tor' / 'good'
        for path in (broken, good):
            path.write_bytes(Path('/usr/bin/true').read_bytes())
            path.chmod(0o700)
        calls = []

        def run(command, **options):
            calls.append(command[1:])
            return SimpleNamespace(returncode=int(command[1] == '--verify' and command[-1] == str(broken)))
        with mock.patch.object(tor_bundle.subprocess, 'run', run):
            tor_bundle._seal(folder)
        self.assertEqual([call for call in calls if '--force' in call], [['--force', '--sign', '-', str(broken)]])


class Client:
    """What `Climb` uses of `tor.Tor`. `plan` gives the progress of each transport as a list, the last one stays."""

    log = []

    def __init__(self, bridges, plan, up=None):
        self.bridges, self.kind = tuple(bridges), bridges[0].transport if bridges else 'vanilla'
        self.steps, self.up, self.stopped = list(plan.get(self.kind, [0])), up, False

    def start(self):
        Client.log.append((self.kind, len(self.bridges)))

    def state(self):
        progress = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]
        return dict(status='ready' if progress == 100 else 'bootstrapping', progress=progress, reason=None)

    def answering(self):
        return tuple(self.bridges if self.up is None else self.bridges[:self.up])

    def stop(self):
        self.stopped = True


class Climbing(unittest.TestCase):
    def setUp(self):
        Client.log = []
        self.rounds = tor_way.grouped(map(parse, (*WEBTUNNEL, *OBFS4, *SNOWFLAKE)))
        self.open = lambda bridges: bridges

    def climb(self, plan, up=None, **options):
        made = []

        def make(bridges):
            made.append(Client(bridges, plan, up if not made else None))
            return made[-1]
        stall = dict.fromkeys(tor_way.STALL, .1)
        climb = tor_way.Climb(make, self.rounds, knock=self.open, stall=stall, pause=.01, **options)
        self.made = made
        return climb

    def test_the_first_kind_that_comes_through_is_kept(self):
        climb = self.climb(dict(webtunnel=[0, 2, 14], obfs4=[0, 10, 45, 100]))
        self.assertIs(climb.run(), self.made[-1])
        self.assertEqual((Client.log, climb.transport), ([('webtunnel', 2), ('obfs4', 4)], 'obfs4'))
        self.assertTrue(self.made[0].stopped)
        self.assertFalse(self.made[1].stopped)

    def test_silent_bridges_are_left_out_after_the_directory_stops(self):
        with mock.patch.object(tor_way, 'SPLIT', .05):
            self.rounds = self.rounds[1:]
            climb = self.climb(dict(obfs4=[0, 45, 72]), up=2)
            threading.Timer(.4, lambda: self.made[-1].steps.append(100)).start()
            climb.run()
        self.assertEqual(Client.log, [('obfs4', 4), ('obfs4', 2)])

    def test_closed_doors_need_no_start(self):
        self.open = lambda bridges: [bridge for bridge in bridges if bridge.transport == 'snowflake']
        self.climb(dict(snowflake=[100])).run()
        self.assertEqual(Client.log, [('snowflake', 1)])
        self.open = lambda bridges: []
        with self.assertRaises(UnblockError) as caught:
            self.climb({}).run()
        self.assertEqual(caught.exception.code, 'tor_bootstrap_timeout')

    def test_a_cancelled_climb_leaves_nothing(self):
        climb = self.climb(dict(webtunnel=[50]))
        threading.Timer(.05, climb.close).start()
        with self.assertRaises(UnblockError) as caught:
            climb.run()
        self.assertEqual((caught.exception.code, all(client.stopped for client in self.made)), ('cancelled', True))

    def test_knocking_waits_for_no_late_bridge(self):
        bridges = [parse(line) for line in OBFS4[:4]]

        def knock(bridge):
            place = bridges.index(bridge)
            time.sleep((.01, .03, 0, 3)[place])
            return None if place == 2 else (.01, .03, 0, 3)[place]
        begun = time.monotonic()
        with mock.patch.object(tor_way, 'LATE', .2):
            self.assertEqual(tor_way.answering(bridges, knock), bridges[:2])
        self.assertLess(time.monotonic() - begun, 2)

    def test_the_door_of_each_kind(self):
        doors = [tor_way._doors(parse(line)) for line in (OBFS4[0], WEBTUNNEL[0], SNOWFLAKE[0])]
        self.assertEqual(doors, [[('192.0.2.1', 443, None)], [('bridge1.example', 443, 'bridge1.example')],
                                 [('one.example', 443, 'one.example'), ('two.example', 443, 'two.example')]])


class TorStep(Case):
    """Tor as the last step of the search. The program is a mock, the ladder is the real one."""

    def setUp(self):
        super().setUp()
        self.capable, self.downloads, self.closed = False, [], False
        self.advice, self.clients, self.plan = tor_bridges.Advice('xx', ()), [], dict(vanilla=[0, 45, 100])
        self.found = SimpleNamespace(transports=('obfs4', 'webtunnel', 'snowflake'))
        case = self

        async def download(service, progress):
            progress(5, 20)
            case.downloads.append(case.steps())
            await asyncio.sleep(.1)
            if case.closed:
                raise UnblockError('download_failed')
            case.capable = True

        def ask(service, country, proxy, cancel, *, front=False, always=False):
            case.asked.append(('bridges', country, front))
            if case.advice is None:
                raise UnblockError('moat_unavailable')
            return case.advice

        def make(installation, folder, bridges=(), countries=()):
            client = Client(bridges, case.plan)
            client.to_node = lambda: Node.build(dict(type='socks5', server='127.0.0.1', port=9), 'Tor')
            client.new_identity = lambda wait: case.asked.append('identity')
            client.programs = ()
            case.clients.append(client)
            return client
        del self.service.tor_available
        self.service.tor_available = lambda: case.capable
        for patch in (mock.patch.object(service_ways, '_download', download),
                      mock.patch.object(service_ways, '_capable', lambda service: case.capable),
                      mock.patch.object(service_ways, 'ask_bridges', ask),
                      mock.patch.object(service_ways, 'installation', lambda *args, **options: case.found),
                      mock.patch.object(tor_bundle, 'builtin', lambda data, other=None: tor_way.grouped(map(parse, (*OBFS4, *SNOWFLAKE)))),
                      mock.patch.object(tor_way, 'answering', lambda bridges: bridges),
                      mock.patch.object(tor, 'find', return_value=[]), mock.patch.object(tor, 'Tor', make),
                      mock.patch.dict(tor_way.STALL, dict.fromkeys(tor_way.STALL, .3))):
            patch.start()
            self.addCleanup(patch.stop)
        # `Climb` has bound the function already.
        self.enterContext(mock.patch.object(tor_way.Climb.__init__, '__kwdefaults__', {
            **tor_way.Climb.__init__.__kwdefaults__, 'knock': lambda bridges: bridges, 'pause': .01}))

    def tor(self):
        return [(client.kind, len(client.bridges)) for client in self.clients]

    def test_nothing_is_downloaded_without_a_yes(self):
        self.opens.add('Tor')
        self.assertEqual(self.start(allow_public=True)['code'], 'nothing_worked')
        self.assertEqual(self.steps()['tor'], ('skipped', 'tor_not_allowed'))
        self.assertEqual((self.downloads, self.clients), ([], []))
        self.assertFalse([item for item in self.asked if type(item) is tuple and item[0] == 'bridges'])

    def test_with_the_yes_it_comes_by_itself_and_only_after_the_quick_way(self):
        self.opens.add('Tor')
        row = self.start(allow_public=True, use_tor=True)
        self.assertEqual(row['result'], dict(way='tor'), row)
        self.assertEqual(self.downloads[0]['public'][0], 'failed')
        self.assertEqual(self.view()['current']['tool'], 'tor')
        self.assertIn('tor_ready', [event['code'] for event in self.ok('state')['events']])

    def test_a_slow_way_is_remembered_and_the_quick_ones_keep_their_turn(self):
        self.opens.add('Tor')
        self.start(allow_public=True, use_tor=True)
        for opens, way in (({'Tor'}, 'tor'), ({'Tor', 'Public'}, 'public')):
            self.ok('stop')
            self.phase('stopped')
            self.service.sites.clear()
            self.opens.clear()
            self.opens |= opens
            self.assertEqual(self.start(allow_public=True, use_tor=True)['result'], dict(way=way))
            self.assertEqual([row['way'] for row in self.ok('state')['auto']['steps'] if row['state'] in ('failed', 'chosen')],
                             ['public', 'tor'] if way == 'tor' else ['public'], 'nothing long comes before what has worked')

    def test_a_working_server_needs_no_download(self):
        self.opens.add('Public')
        self.assertEqual(self.start(allow_public=True, use_tor=True)['result'], dict(way='public'))
        self.assertEqual(self.downloads, [])

    def test_the_answer_for_the_country_decides_the_kinds(self):
        self.opens.add('Tor')
        self.advice = tor_bridges.Advice('xx', tuple(tor_bridges.Offer(name, 'bridgedb', tuple(rows)) for name, rows in
                                                     tor_way.grouped(map(parse, (*WEBTUNNEL, *SNOWFLAKE)))))
        self.plan = dict(webtunnel=[0, 10], snowflake=[0, 30, 100])
        self.assertEqual(self.start(allow_public=True, use_tor=True)['result'], dict(way='tor'))
        self.assertEqual(self.tor(), [('webtunnel', 2), ('snowflake', 1)])
        self.ok('stop')
        self.phase('stopped')
        self.ok('tor.stop')
        self.clients.clear()
        self.assertEqual(self.start(allow_public=True, use_tor=True)['result'], dict(way='tor'))
        self.assertEqual(self.tor(), [('snowflake', 1)], 'the next search begins with what passed')

    def test_without_an_answer_the_bridges_of_the_bundle_help_and_never_a_plain_tor(self):
        self.advice = None
        self.plan = dict(obfs4=[0], snowflake=[0])
        self.assertEqual(self.start(allow_public=True, use_tor=True)['code'], 'nothing_worked')
        self.assertEqual(self.steps()['tor'], ('failed', 'tor_bootstrap_timeout'))
        self.assertEqual([name for name, _ in self.tor()], ['obfs4', 'snowflake'])
        self.assertIn(('bridges', None, True), self.asked, 'Tor Browser asks through a front, and so do we')

    def test_a_download_that_fails_says_so(self):
        self.closed = True
        self.assertEqual(self.start(allow_public=True, use_tor=True)['code'], 'nothing_worked')
        self.assertEqual(self.steps()['tor'], ('failed', 'download_failed'))

    def test_the_page_counts_the_bytes_and_the_percent(self):
        self.opens.add('Tor')
        self.plan = dict(vanilla=[45])
        self.ok('auto.start', allow_public=True, use_tor=True, system_proxy=False)
        row = until(lambda: next((row for row in self.ok('state')['auto']['steps'] if row.get('stage') == 'connect'
                                  and row['done']), None))
        self.assertEqual((row['way'], row['done'], row['total']), ('tor', 45, 100))
        auto = self.service.auto
        with mock.patch.dict(self.service.tools, clear=True):
            auto._tor_bytes = 5, 20
            self.assertEqual(auto.about('tor'), dict(stage='download', done=5, total=20))
        self.clients[-1].steps.append(100)
        until(lambda: self.view()['phase'] == 'connected')

    def test_a_refused_exit_is_changed(self):
        tries = []

        def look(found, nodes, sites, options, stopped, want, in_order=False):
            tor_now = [node for node in nodes if node.name == 'Tor']
            tries.extend(tor_now)
            good = len(tries) == 2
            for node in nodes:
                found.keep(node, dict.fromkeys(sites, None if node in tor_now and good else 'site_refused'))
            return tor_now if good else []
        self.opens.add('Tor')
        with mock.patch.object(service_sites.Sites, '_look', look):
            self.assertEqual(self.start(allow_public=True, use_tor=True)['result'], dict(way='tor'))
        self.assertEqual((len(tries), self.asked.count('identity')), (2, 1))

    def test_lists_that_come_late_have_their_turn_before_the_long_ways(self):
        self.opens |= {'Public', 'Tor'}
        self.slow = .5
        with mock.patch.object(service_auto.Auto, '_wait', autospec=True, side_effect=service_auto.Auto._wait) as wait:
            real = service_auto.Steps._wait

            async def short(auto, way, seconds):
                return await real(auto, way, .05 if way == 'public' and not wait.call_count > 1 else seconds)
            wait.side_effect = short
            self.assertEqual(self.start(allow_public=True, use_tor=True)['result'], dict(way='public'))
        self.assertEqual(self.clients, [])

    def test_in_advance_while_the_network_is_open(self):
        self.assertEqual(service_ways.wanted(self.service), [])
        self.ok('save_options', use_tor=True)
        self.assertEqual(service_ways.wanted(self.service), ['tor'])
        self.service.loop.run(service_ways.ready(self.service, ['tor']))
        self.assertEqual((len(self.downloads), self.clients), (1, []), 'it must not connect to Tor')
        self.assertEqual(self.service.private.get('tor_advice', {}).get('offers'), [])
        self.assertEqual(service_ways.wanted(self.service), [])


class Rounds(Case):
    """Which bridges have a try, without a start."""

    def rounds(self, advice=None, mine=None, transports=('obfs4', 'webtunnel', 'snowflake'), builtin=(*OBFS4, *SNOWFLAKE)):
        self.service.private.set(tor_advice=advice, bridges=mine)
        with mock.patch.object(tor_bundle, 'builtin', lambda data, other=None: tor_way.grouped(map(parse, builtin))):
            return [(name, len(rows)) for name, rows in service_ways.tor_rounds(self.service, SimpleNamespace(transports=transports))]

    def test_a_plain_tor_only_where_it_is_known_to_work_or_nothing_else_can(self):
        now, here = int(time.time()), self.service.place()
        self.assertEqual(self.rounds(dict(at=now, place=here, offers=[]))[0], ('vanilla', 0))
        # The computer has moved: at home nobody closes Tor, and here it may be dangerous to show it.
        moved = dict(at=now, place='home', country='xx', offers=[])
        self.assertEqual(self.rounds(moved), [('obfs4', 7), ('snowflake', 1)])
        with mock.patch.object(service_ways, '_country', lambda service: 'xx'):
            self.assertEqual(self.rounds(moved)[0], ('vanilla', 0))
        self.assertEqual(self.rounds(dict(at=now, offers=[WEBTUNNEL])), [('webtunnel', 2), ('obfs4', 7), ('snowflake', 1)])
        self.assertEqual(self.rounds(), [('obfs4', 7), ('snowflake', 1)])
        self.assertEqual(self.rounds(dict(at=now - 90 * 86400, place=here, offers=[])), [('obfs4', 7), ('snowflake', 1)], 'too old')
        self.assertEqual(self.rounds(transports=()), [('vanilla', 0)], 'a Tor of the person without a program for bridges')

    def test_bridges_of_the_person_come_first(self):
        self.assertEqual(self.rounds(dict(at=int(time.time()), offers=[]), mine=WEBTUNNEL[:1])[0], ('webtunnel', 1))


# WARP ----------------------------------------------------------------------------------------------

class WarpStep(Case):
    def setUp(self):
        super().setUp()
        key = warp._text(b'\1' * 32)
        self.account = warp.Account('device', 'token', key, key, '172.16.0.2', '', servers=('162.159.192.1',))
        self.registered, self.probes, self.answers = [], [], lambda endpoint, shape: True
        case = self

        async def register(fetch, *, accept_terms=False):
            case.registered.append((accept_terms, fetch.keywords['proxy']))
            return case.account

        async def find(account, *, wanted=3, endpoints=None, amnezia=None, progress=None, **options):
            shape = 'plain' if amnezia is None else 'junk' if amnezia is True else 'quic'
            rows = [warp.Endpoint.parse(row) for row in endpoints] if endpoints else [
                warp.Endpoint('162.159.192.7', 854 if options.get('extended') else 2408), warp.Endpoint('162.159.193.9', 500)]
            case.probes.append((shape, [str(row) for row in rows]))
            if not (found := [row for row in rows if case.answers(row, shape)]):
                raise UnblockError('warp_no_endpoint')
            return found[:wanted]
        for patch in (mock.patch.object(warp, 'register', register), mock.patch.object(warp, 'find_endpoints', find)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_terms_are_never_accepted_by_the_application(self):
        self.opens.add('WARP')
        self.assertEqual(self.start(allow_public=True)['code'], 'nothing_worked')
        self.assertEqual(self.steps()['warp'], ('skipped', 'warp_not_allowed'))
        self.assertEqual((self.registered, self.probes), ([], []))
        with self.assertRaises(UnblockError) as caught:
            self.service.loop.run(service_ways.warp_account(self.service))
        self.assertEqual(caught.exception.code, 'terms_required')

    def test_after_the_yes_it_is_a_step_before_the_long_ones(self):
        self.opens.add('WARP')
        row = self.start(allow_public=True, use_warp=True)
        self.assertEqual(row['result'], dict(way='warp'), row)
        self.assertEqual(self.registered, [(True, None)])
        self.assertEqual((self.steps()['public'][0], self.steps()['proxies'][0]), ('failed', 'skipped'))
        self.assertIsNone(self.view()['address_hidden'], 'Cloudflare knows who asks')
        self.assertNotIn('WARP', [node['name'] for node in self.ok('state')['nodes']], 'it is no key of the list')
        self.assertEqual(self.service.passing.known('warp'), ['162.159.192.7', 2408, 'junk'])

    def test_disguises_and_ports_in_turn_and_the_next_time_at_once(self):
        self.opens.add('WARP')
        self.answers = lambda endpoint, shape: shape == 'quic' and endpoint.port == 854
        self.assertEqual(self.start(allow_public=True, use_warp=True)['result'], dict(way='warp'))
        self.assertEqual([shape for shape, _ in self.probes], ['junk', 'quic', 'plain', 'junk', 'quic'])
        node = self.service.warp
        self.assertTrue(node.options['amnezia-wg-option']['i1'].startswith('<b 0x'))
        self.ok('stop')
        self.phase('stopped')
        self.probes.clear()
        self.assertEqual(self.start(allow_public=True, use_warp=True)['result'], dict(way='warp'))
        self.assertEqual((self.probes, len(self.registered)), ([('quic', ['162.159.192.7:854'])], 1))

    def test_a_handshake_is_not_a_connection(self):
        tried = []

        def look(found, nodes, sites, options, stopped, want, in_order=False):
            tried.extend(node.server for node in nodes if node.name == 'WARP')
            good = [node for node in nodes if node.server == '162.159.193.9']
            for node in nodes:
                found.keep(node, dict.fromkeys(sites, None if node in good else 'throttled'))
            return good
        self.opens.add('WARP')
        with mock.patch.object(service_sites.Sites, '_look', look):
            self.assertEqual(self.start(allow_public=True, use_warp=True)['result'], dict(way='warp'))
        self.assertEqual(tried, ['162.159.192.7', '162.159.193.9'])

    def test_it_never_stands_in_for_a_hidden_address(self):
        self.opens.add('WARP')
        self.start(allow_public=True, use_warp=True, hide_address=True)
        self.assertEqual((self.steps()['warp'], self.registered), (('skipped', 'address_visible'), []))

    def test_a_search_that_ends_meanwhile_keeps_the_registration(self):
        real, begun = warp.register, asyncio.Event()

        async def slow(fetch, **options):
            begun.set()
            await asyncio.sleep(.2)
            return await real(fetch, **options)

        async def two():
            first, second = (asyncio.ensure_future(service_ways.warp_account(self.service)) for _ in range(2))
            await begun.wait()
            first.cancel()
            await second
        self.ok('save_options', use_warp=True)
        with mock.patch.object(warp, 'register', slow):
            self.service.loop.run(two())
        self.assertEqual((len(self.registered), warp.load(self.service.folder / 'warp.json')), (1, self.account))

    def test_silence_everywhere_ends_the_step(self):
        self.answers = lambda endpoint, shape: False
        self.assertEqual(self.start(allow_public=True, use_warp=True)['code'], 'nothing_worked')
        self.assertEqual(self.steps()['warp'], ('failed', 'warp_no_endpoint'))
        self.assertEqual(len(self.probes), 6)
        self.assertIsNone(self.service.warp)

    def test_the_disguises_fit_the_core(self):
        for disguise in service_ways.DISGUISES:
            node = warp.node(self.account, amnezia=service_ways._shape(disguise))
            self.assertEqual(passing.kind(node), 'wireguard' if disguise == 'plain' else 'amnezia')


if __name__ == '__main__':
    unittest.main()
