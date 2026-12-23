"""Tor source: a fake tor with a real control port, fake transport programs and a fake settings service."""
from __future__ import annotations

import gc
import inspect
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import warnings

from proxy_workbench.unblock.ways import tor as tor_module, tor_bridges as bridges_module
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.ways.tor import Installation, Tor, connect
from proxy_workbench.unblock.ways.tor_bridges import Front, digest, encode_arguments, parse, parse_many, probe


FINGERPRINT = '74FAD13168806246602538555B5521A0383A1875'
CERT = 'ssH+9rP8dG2NLDN2XuFw63hIO/9MNNinLmxQDpVa+7kTOa9/m+tGWT1SmSYpQ9uTBGa6Hw'
OBFS4 = f'obfs4 209.148.46.65:443 {FINGERPRINT} cert={CERT} iat-mode=0'
WEBTUNNEL = f'webtunnel [2001:db8::7]:443 {FINGERPRINT} url=https://cdn.example.org/s3cret-path ver=0.0.3'
SNOWFLAKE = (f'snowflake 192.0.2.3:80 {FINGERPRINT} fingerprint={FINGERPRINT} url=https://broker.example.net/ '
             'fronts=www.example.com,www.example.org ice=stun:stun.example.net:3478 utls-imitate=hellorandomizedalpn')
MEEK = 'meek_lite 192.0.2.20:80 url=https://meek.example.net front=www.example.com utls=HelloRandomizedALPN'

# Speaks the control protocol of tor. Its behavior comes from `fake.json` beside it.
FAKE_TOR = r'''
import hmac, json, os, pathlib, secrets, socket, sys, threading, time
here = pathlib.Path(__file__).resolve().parent
plan = json.loads((here / 'fake.json').read_text())
log = open(here / 'commands.log', 'a', buffering=1)
if '--version' in sys.argv:
    print(plan.get('noise', ''), end='', flush=True)
    time.sleep(plan.get('slow', 0))
    print(plan.get('version', 'Tor version 0.4.9.18 (git-5c3821948ec0b73c).\nGNU General Public License'))
    sys.exit(plan.get('version_status', 0))
log.write('PID %d\n' % os.getpid())
log.write('ENV %s\n' % json.dumps(sorted(os.environ)))
(here / 'torrc.seen').write_bytes(pathlib.Path(sys.argv[sys.argv.index('-f') + 1]).read_bytes())
print('\n'.join(plan.get('log', [])), flush=True)
if 'exit' in plan:
    sys.exit(plan['exit'])
if plan.get('silent'):
    time.sleep(30)
socks, control = (socket.create_server(('127.0.0.1', 0)) for _ in range(2))
cookie = secrets.token_bytes(32)
pathlib.Path('control.port').write_text('PORT=127.0.0.1:%d\n' % control.getsockname()[1])
time.sleep(0.08)        # the real program also writes the port before the cookie
pathlib.Path('control.cookie').write_bytes(cookie)
threading.Timer(30, os._exit, (9,)).start()
conn, _ = control.accept()
stream = conn.makefile('rb')
expected, trusted, owned = None, False, False
phases, circuits = list(plan.get('phases', [])), dict(plan.get('circuits', {}))
working = list(plan.get('circuit', '1'))
relaunch, number = plan.get('relaunch', 0), 100

def say(text):
    conn.sendall(text.replace('\n', '\r\n').encode() + b'\r\n')

def value(key):
    global phases
    if key == 'net/listeners/socks':
        return plan.get('listeners', '"127.0.0.1:%d"' % socks.getsockname()[1])
    if key == 'status/bootstrap-phase':
        phase = phases.pop(0) if len(phases) > 1 else phases[0]
        return phase
    if key == 'status/circuit-established':
        return working.pop(0) if len(working) > 1 else working[0]
    if key == 'ip-to-country/ipv4-available':
        return plan.get('geoip', '1')
    if key == 'circuit-status':
        return '\n'.join('%s BUILT $%s PURPOSE=GENERAL%s' % (one, 'A' * 40, ' CONFLUX_ID=' + name if name else '')
                         for one, name in circuits.items())
    if key.startswith('ip-to-country/'):
        return plan['places'][key.partition('/')[2]]
    return plan[key]

while raw := stream.readline():
    line = raw.decode().strip()
    word, _, rest = line.partition(' ')
    log.write(line + '\n')
    if word == 'AUTHCHALLENGE':
        nonce, server = bytes.fromhex(rest.split()[1]), secrets.token_bytes(32)
        proof = lambda name: hmac.digest(b'Tor safe cookie authentication ' + name + b' hash',
                                         cookie + nonce + server, 'sha256').hex()
        expected = proof(b'controller-to-server')
        shown = 'AB' * 32 if plan.get('impostor') else proof(b'server-to-controller')
        say('250 AUTHCHALLENGE SERVERHASH=%s SERVERNONCE=%s' % (shown.upper(), server.hex().upper()))
    elif word == 'AUTHENTICATE':
        trusted = rest == expected
        say('250 OK' if trusted else '515 Authentication failed')
        if not trusted:
            break
    elif not trusted:
        say('514 Authentication required')
        break
    elif word == 'TAKEOWNERSHIP':
        owned = True
        say('250 OK')
    elif line == plan.get('hang_on'):
        time.sleep(30)
    elif word == 'GETINFO':
        for key in rest.split():
            text = value(key)
            if '\n' in text or key in ('ns/all', 'circuit-status'):
                say('250+%s=\n%s\n.' % (key, '\n'.join('.' + x if x[:1] == '.' else x for x in text.split('\n'))))
            else:
                say('250-%s=%s' % (key, text))
        if plan.get('event'):
            say('650 CIRC 1 BUILT')
        say('250 OK')
    elif word == 'CLOSECIRCUIT':
        name = circuits.pop(rest, 0)
        if name and relaunch:
            relaunch, number = relaunch - 1, number + 1
            circuits[str(number)] = name
        say('552 Unknown circuit "%s"' % rest if name == 0 else '250 OK')
    elif word == 'SIGNAL' and rest == 'SHUTDOWN':
        say('250 OK')
        if plan.get('stubborn'):
            time.sleep(30)
        break
    elif line == plan.get('refuse'):
        say('553 Unable to set option')
    elif line == plan.get('die_on'):
        os._exit(1)
    else:
        say('250 OK')
log.write('END owned=%s\n' % owned)
conn.close()
os._exit(0)
'''

# A managed transport program (pt-spec). `meek_lite` answers HTTP through its SOCKS port.
FAKE_TRANSPORT = r'''
import json, os, pathlib, socket, sys, threading
waiting = []
offered, log, refuse = %r, pathlib.Path(%r), %r
assert os.environ['TOR_PT_MANAGED_TRANSPORT_VER'] == '1' and os.environ['TOR_PT_EXIT_ON_STDIN_CLOSE'] == '1'
print('VERSION 1', flush=True)

def serve(server):
    while True:
        conn, _ = server.accept()
        stream = conn.makefile('rb')
        methods = stream.read(stream.read(2)[1])
        conn.sendall(b'\x05\x02' if 2 in methods else b'\x05\xff')
        stream.read(1)
        name = stream.read(stream.read(1)[0])
        word = stream.read(stream.read(1)[0])
        with log.open('a') as out:
            out.write(json.dumps([name.decode(), word.decode()]) + '\n')
        conn.sendall(b'\x01\x00')
        assert stream.read(4) == b'\x05\x01\x00\x03'
        target = stream.read(stream.read(1)[0]).decode() + ':' + str(int.from_bytes(stream.read(2), 'big'))
        if 'cut.example' in name.decode():
            stream.close()
            conn.close()
            continue
        if 'silent.example' in name.decode():
            waiting.append(conn)
            continue
        if refuse and refuse in name.decode():
            conn.sendall(b'\x05\x01\x00\x01' + bytes(6))
            conn.close()
            continue
        conn.sendall(b'\x05\x00\x00\x01' + bytes(6))
        head = b''
        while not head.endswith(b'\r\n\r\n'):
            head += stream.readline()
        size = [int(x.split(b':')[1]) for x in head.split(b'\r\n') if x.lower().startswith(b'content-length')][0]
        with log.open('a') as out:
            out.write(json.dumps([target, head.decode().split('\r\n')[0], stream.read(size).decode()]) + '\n')
        body = b'{"settings":[],"country":"ru"}'
        conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: %%d\r\nConnection: close\r\n\r\n' %% len(body) + body)
        conn.close()

for name in os.environ['TOR_PT_CLIENT_TRANSPORTS'].split(','):
    if name not in offered:
        print('CMETHOD-ERROR %%s no such transport is supported' %% name)
    elif offered[name]:
        print('CMETHOD %%s socks5 %%s' %% (name, offered[name]))
    else:
        server = socket.create_server(('127.0.0.1', 0))
        threading.Thread(target=serve, args=(server,), daemon=True).start()
        print('CMETHOD %%s socks5 127.0.0.1:%%d' %% (name, server.getsockname()[1]))
print('CMETHODS DONE', flush=True)
sys.stdin.read()
'''


def phase(progress, tag, extra=''):
    return f'{"WARN" if extra else "NOTICE"} BOOTSTRAP PROGRESS={progress} TAG={tag} SUMMARY="Next task"{extra}'


DONE = phase(100, 'done')


def code_of(call, *arguments, **options):
    try:
        call(*arguments, **options)
    except UnblockError as exc:
        return exc.code
    return None


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='pwb tor ', ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        # The fakes are Python texts, so the interpreter goes in front of them on every system.
        for module, name in ((tor_module, '_command'), (bridges_module, '_launch')):
            patch = mock.patch.object(module, name, lambda path: [sys.executable, '-I', '-S', str(path)])
            patch.start()
            self.addCleanup(patch.stop)
        path = mock.patch.dict(os.environ, PATH='')
        path.start()
        self.addCleanup(path.stop)

    def program(self, offered, name='lyrebird', folder=None, refuse=''):
        path = (folder or self.root) / (name + ('.exe' if os.name == 'nt' else ''))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(FAKE_TRANSPORT % (offered, str(self.root / 'transport.log'), refuse), encoding='utf-8')
        return path


class Lines(unittest.TestCase):
    def test_each_kind_survives_a_round_trip(self):
        for line in (OBFS4, WEBTUNNEL, SNOWFLAKE, MEEK, f'198.51.100.4:9001 {FINGERPRINT}'):
            with self.subTest(line=line[:12]):
                bridge = parse(f'  Bridge   {line}  ')
                self.assertEqual(bridge.line, line)
                self.assertEqual(parse(bridge.line), bridge)
        self.assertEqual((parse(WEBTUNNEL).address, parse(WEBTUNNEL).port), ('2001:db8::7', 443))
        self.assertEqual(parse('198.51.100.4').line, '198.51.100.4:443')
        groups = ' '.join(re.findall('....', FINGERPRINT.lower()))
        self.assertEqual(parse(f'198.51.100.4:9001 {groups}').fingerprint, FINGERPRINT)

    def test_lines_that_a_transport_would_refuse_later_are_refused_now(self):
        long = 'x' * 500
        for line in ('', 'Bridge', 'obfs4', 'obfs4 bridge.example.org:443 cert=x iat-mode=0', '1.2.3:443', '::1:443',
                     '999.1.1.1:443', '01.2.3.4:443', '[1::2::3]:443',
                     f'198.51.100.4:9001 {FINGERPRINT}00', f'198.51.100.4:0 {FINGERPRINT}', '[1.2.3.4]:443',
                     OBFS4.replace('iat-mode=0', 'iat-mode=3'), OBFS4.replace(' iat-mode=0', ''),
                     OBFS4.replace(CERT, CERT[:-2]), OBFS4 + ' iat-mode=0', OBFS4 + ' stray',
                     WEBTUNNEL.replace('https://', 'http://'), WEBTUNNEL.replace('url=', 'link='),
                     SNOWFLAKE.replace('url=', 'link='), MEEK.replace('url=', 'link='),
                     f'webtunnel 192.0.2.3:1 url=https://a.example/{long}', OBFS4 + ' \u043a=1', OBFS4 + ' k=\x07'):
            with self.subTest(line=line[:60]):
                self.assertEqual(code_of(parse, line), 'invalid_bridge')
        self.assertEqual(code_of(parse, 'conjure 192.0.2.3:1 url=https://a.example'), 'unsupported_transport')

    def test_a_pasted_text_gives_unique_bridges_or_the_number_of_the_bad_line(self):
        found = parse_many(f'# from the bot\n\n{OBFS4}\nBridge {WEBTUNNEL}\n{OBFS4}\n')
        self.assertEqual([bridge.transport for bridge in found], ['obfs4', 'webtunnel'])
        self.assertEqual(parse_many(str([OBFS4, WEBTUNNEL])), found)      # the BridgeDB QR code
        with self.assertRaises(UnblockError) as caught:
            parse_many(f'{OBFS4}\nobfs4 203.0.113.9:443 secret-text')
        self.assertEqual((caught.exception.code, caught.exception.detail), ('invalid_bridge', 'line 2'))
        self.assertNotIn('203.0.113.9', str(caught.exception.__context__) + repr(caught.exception))
        self.assertEqual(code_of(parse_many, '# nothing\n'), 'no_bridges')
        many = '\n'.join(f'198.51.100.4:{number}' for number in range(1, 103))
        self.assertEqual(code_of(parse_many, many), 'too_many_bridges')

    def test_repr_and_public_do_not_name_the_bridge(self):
        for line in (OBFS4, WEBTUNNEL):
            bridge = parse(line)
            text = repr(bridge) + json.dumps(bridge.public())
            for secret in (bridge.address, FINGERPRINT, CERT, 's3cret-path', 'cdn.example.org'):
                self.assertNotIn(secret, text)
        self.assertNotEqual(parse(OBFS4).public()['id'], parse(WEBTUNNEL).public()['id'])

    def test_transport_arguments_are_escaped_and_split_between_two_fields(self):
        self.assertEqual(encode_arguments((('url', 'https://a/?x=1;y\\z'), ('front', 'b'))),
                         ('url=https://a/?x\\=1\\;y\\\\z;front=b', '\0'))
        name, word = encode_arguments((('k', 'v' * 400),))
        self.assertEqual((len(name), name + word), (255, 'k=' + 'v' * 400))
        self.assertEqual(code_of(encode_arguments, (('k', 'v' * 600),)), 'invalid_bridge')


class Settings(unittest.TestCase):
    def service(self, *replies):
        self.calls, replies = [], list(replies)

        def fetch(url, body):
            self.calls.append((url, json.loads(body)))
            reply = replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply if isinstance(reply, bytes) else json.dumps(reply).encode()
        return fetch

    @staticmethod
    def entry(kind, source, *lines):
        return {'bridges': {'type': kind, 'source': source, 'bridge_strings': list(lines)}}

    def test_request_and_order_of_the_answer(self):
        fetch = self.service({'country': 'ru', 'settings': [
            self.entry('snowflake', 'builtin', SNOWFLAKE), self.entry('webtunnel', 'bridgedb', WEBTUNNEL, WEBTUNNEL),
            self.entry('future', 'bridgedb', 'future 192.0.2.9:1 key=1'), self.entry('obfs4', 'bridgedb', OBFS4)]})
        advice = bridges_module.settings(fetch, 'RU', ('obfs4', 'meek_lite'))
        self.assertEqual(self.calls, [('https://bridges.torproject.org/moat/circumvention/settings',
                                       {'transports': ['obfs4', 'meek', 'meek-azure'], 'country': 'ru'})])
        self.assertEqual([(offer.transport, offer.source, len(offer.bridges)) for offer in advice.offers],
                         [('snowflake', 'builtin', 1), ('webtunnel', 'bridgedb', 1), ('obfs4', 'bridgedb', 1)])
        self.assertEqual(advice.country, 'ru')
        self.assertEqual([item.line for item in advice.bridges], [SNOWFLAKE, WEBTUNNEL, OBFS4])
        self.assertNotIn(FINGERPRINT, repr(advice))

    def test_errors_of_the_service_come_with_a_successful_status(self):
        for number, code in ((400, 'moat_rejected'), (404, 'moat_no_transport'), (406, 'moat_country_unknown'),
                             (500, 'moat_failed')):
            fetch = self.service({'errors': [{'code': number, 'detail': 'text'}]})
            self.assertEqual(code_of(bridges_module.settings, fetch), code)
        for reply in (b'<html>', b'[]', b'{"errors":[{}]}', b'{"settings":{}}', b'{"settings":[1]}', b'[' * 5000,
                      b'{"settings":[{"bridges":{"bridge_strings":"x"}}]}', b' ' * (bridges_module.MAX_REPLY + 1)):
            with self.subTest(reply=reply[:30]):
                self.assertEqual(code_of(bridges_module.settings, self.service(reply)), 'moat_invalid_reply')
        only_new = {'settings': [self.entry('future', 'bridgedb', 'future 192.0.2.9:1 key=1')]}
        self.assertEqual(code_of(bridges_module.settings, self.service(only_new)), 'moat_no_transport')

    def test_a_failed_fetch_does_not_repeat_the_address_of_a_proxy(self):
        with self.assertRaises(UnblockError) as caught:
            bridges_module.settings(self.service(OSError('socks5://user:password@203.0.113.5')), 'ru')
        self.assertEqual(caught.exception.code, 'moat_unavailable')
        self.assertTrue(caught.exception.__suppress_context__)
        self.assertNotIn('password', str(caught.exception) + repr(caught.exception.detail))

    def test_recommend_falls_back_to_the_defaults(self):
        spare = {'settings': [self.entry('obfs4', 'builtin', OBFS4)]}
        for first in ({'settings': [], 'country': 'zz'}, {'errors': [{'code': 406}]}, {'errors': [{'code': 404}]}):
            advice = bridges_module.recommend(self.service(first, spare), None, ('obfs4',))
            self.assertEqual([item.line for item in advice.bridges], [OBFS4])
            self.assertEqual([url.rpartition('/')[2] for url, _ in self.calls], ['settings', 'defaults'])
            self.assertEqual(self.calls[1][1], {'transports': ['obfs4']})
        self.assertEqual(code_of(bridges_module.recommend, self.service({'errors': [{'code': 400}]})), 'moat_rejected')
        self.assertEqual(code_of(bridges_module.settings, self.service(), 'russia'), 'invalid_country')

    def test_builtin_bridges_are_grouped_by_their_real_transport(self):
        found = bridges_module.builtin(self.service({'meek': [MEEK], 'meek-azure': [MEEK], 'obfs4': [OBFS4]}))
        self.assertEqual({name: len(items) for name, items in found.items()}, {'meek_lite': 1, 'obfs4': 1})


class Programs(Base):
    def test_probe_believes_only_local_ports_that_the_program_opened(self):
        path = self.program({'obfs4': '127.0.0.1:4001', 'snowflake': '192.0.2.1:4002'})
        checksum, transports = probe(path)
        self.assertEqual((checksum, transports), (bridges_module.digest(path), ('obfs4',)))
        path.write_text('import sys; sys.exit(1)')
        self.assertEqual(probe(path)[1], ())

    def test_a_program_runs_from_its_own_place(self):
        # The temporary folder of many Linux systems is mounted without the right to run programs.
        path, places = self.program({'meek_lite': None}), []
        usual = bridges_module._launch
        with mock.patch.object(bridges_module, '_launch', lambda item: places.append(item) or usual(item)):
            probe(path)
            with Front(path, bridges_module.digest(path)):
                pass
        self.assertEqual(places, [path, path])

    def test_the_first_run_of_a_new_program_may_take_a_minute(self):
        # macOS checked the tor of Tor Browser 16.0.4 for 62 seconds before it printed its version.
        for call in (connect, probe, bridges_module.TransportProgram, Tor.start):
            self.assertGreaterEqual(inspect.signature(call).parameters['timeout'].default, 120)

    def test_programs_come_from_the_absolute_folders_of_path_only(self):
        near, far = self.root / 'near', self.root / 'far'
        for folder in (near, far):
            folder.mkdir()
            (folder / tor_module._EXE).write_text('')
            (folder / tor_module._EXE).chmod(0o700)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(near)
        with mock.patch.dict(os.environ, PATH=os.pathsep.join(('', os.curdir, str(self.root / 'none')))):
            self.assertIsNone(tor_module._which('tor'))
        with mock.patch.dict(os.environ, PATH=os.pathsep.join((os.curdir, str(far)))):
            self.assertEqual(tor_module.find()[0], str(far / tor_module._EXE))

    def test_front_sends_the_reflector_as_arguments_and_tries_the_next_name(self):
        path = self.program({'meek_lite': None}, refuse='blocked.example')
        targets = (('https://reflector.example', 'blocked.example'), ('https://reflector.example', 'open.example'))
        with mock.patch.object(bridges_module, 'MOAT', 'http://bridges.example/moat'):
            with Front(path, bridges_module.digest(path), targets, 20) as front:
                advice = bridges_module.settings(front.fetch, 'ru')
                process, folder = front._program._process, Path(front._folder.name)
        self.assertEqual((advice.country, advice.offers), ('ru', ()))
        seen = [json.loads(line) for line in (self.root / 'transport.log').read_text().splitlines()]
        self.assertEqual(seen, [['url=https://reflector.example;front=blocked.example', '\0'],
                                ['url=https://reflector.example;front=open.example', '\0'],
                                ['bridges.example:80', 'POST /moat/circumvention/settings HTTP/1.1',
                                 '{"country":"ru"}']])
        self.assertIsNotNone(process.poll())
        self.assertFalse(folder.exists())

    def test_front_goes_on_when_the_program_drops_the_connection(self):
        path = self.program({'meek_lite': None})
        targets = (('https://reflector.example', 'cut.example'), ('https://reflector.example', 'open.example'))
        cancel = threading.Event()
        with Front(path, digest(path), targets, 20, cancel) as front:
            self.assertEqual(json.loads(front.fetch('http://bridges.example/moat/x', b''))['country'], 'ru')
            cancel.set()
            self.assertEqual(code_of(front.fetch, 'http://bridges.example/moat/x', b''), 'cancelled')
        with Front(path, bridges_module.digest(path), targets[:1], 20) as front, \
                warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter('always', ResourceWarning)
            self.assertEqual(code_of(front.fetch, 'http://bridges.example/moat/x', b''), 'moat_unavailable')
            gc.collect()
        self.assertEqual([str(item.message) for item in seen], [])     # no socket is left open

    def test_a_program_that_never_answers_cannot_hang_the_request(self):
        path, result = self.program({'meek_lite': None}), []
        targets = (('https://reflector.example', 'silent.example'),)
        with Front(path, bridges_module.digest(path), targets, 0.3) as front:
            thread = threading.Thread(target=lambda: result.append(code_of(front.fetch, 'http://bridges.example/')),
                                      daemon=True)
            thread.start()
            thread.join(15)
            self.assertEqual(result, ['moat_unavailable'])

    def test_a_wrong_proxy_address_is_not_repeated_in_the_error(self):
        with self.assertRaises(UnblockError) as caught:
            bridges_module.fetcher('user:password@192.0.2.1:80')('https://bridges.example/')
        self.assertEqual((caught.exception.code, caught.exception.detail), ('moat_unavailable', None))
        self.assertTrue(caught.exception.__suppress_context__)

    def test_front_refuses_a_program_that_changed_or_has_no_meek(self):
        path = self.program({'obfs4': None})
        self.assertEqual(code_of(Front(path, '0' * 64).__enter__), 'tor_changed')
        self.assertEqual(code_of(Front(path, bridges_module.digest(path)).__enter__), 'tor_transport_missing')


class Process(Base):
    def install(self, offered=None, **plan):
        """A fake Expert Bundle in a folder with a space."""
        self.home = self.root / 'Tor Browser' / 'tor'
        self.home.mkdir(parents=True, exist_ok=True)
        self.binary = self.home / tor_module._EXE
        self.binary.write_text(FAKE_TOR, encoding='utf-8')
        self.plan(**plan)
        if offered is not None:
            self.program(offered, folder=self.home / 'pluggable_transports')
        data = self.home.parent / 'data'
        data.mkdir(exist_ok=True)
        (data / 'geoip').write_text('')
        return connect(self.home.parent)

    def plan(self, **plan):
        (self.home / 'fake.json').write_text(json.dumps({'phases': [DONE], **plan}))

    def tor(self, installation, *arguments, **options):
        tor = Tor(installation, self.root / 'state', *arguments, **options)
        self.addCleanup(tor.stop)
        return tor

    def commands(self):
        path = self.home / 'commands.log'
        lines = path.read_text().splitlines() if path.exists() else []
        return [line for line in lines if not line.startswith(('PID', 'ENV', 'END'))]

    def ended(self):
        """The fake writes this line after the owner's connection is gone."""
        return [line for line in (self.home / 'commands.log').read_text().splitlines() if line.startswith('END')]

    def test_connect_records_programs_and_settings_survive_json(self):
        found = self.install({'obfs4': '127.0.0.1:1', 'webtunnel': '127.0.0.1:2'})
        self.assertEqual((found.version, found.transports), ('0.4.9.18', ('obfs4', 'webtunnel')))
        self.assertEqual(found.sha256, bridges_module.digest(self.binary))
        self.assertEqual((Path(found.geoip).name, found.geoip6), ('geoip', None))
        self.assertEqual(Installation.from_dict(json.loads(json.dumps(found.to_dict()))), found)
        for change in ({'sha256': 'x'}, {'path': ''}, {'plugins': [{}]}, {'libraries': 5}, {'geoip': 1}):
            self.assertEqual(code_of(Installation.from_dict, {**found.to_dict(), **change}), 'invalid_tor_settings')

    def test_connect_refuses_other_programs(self):
        self.assertEqual(code_of(connect, self.root / 'nothing'), 'tor_missing')
        self.install()
        for plan, code in (({'version': 'curl 8.1'}, 'tor_invalid'), ({'version_status': 3}, 'tor_invalid'),
                           ({'version': 'Tor version 0.3.5.7.'}, 'tor_outdated')):
            self.plan(**plan)
            self.assertEqual(code_of(connect, self.binary), code)
        # A program that is still being checked by the system is not a wrong program.
        for noise, seconds, code in (('', 0.3, 'tor_start_timeout'), ('listening on port 80\n', 3, 'tor_invalid')):
            self.plan(slow=30, noise=noise)
            self.assertEqual(code_of(connect, self.binary, timeout=seconds), code)

    def cancelled(self, module, call):
        """`call(cancel)` is told to stop while the program that `module` started is still silent."""
        cancel, started, usual = threading.Event(), [], bridges_module.spawn

        def spawn(*arguments, **options):
            started.append(usual(*arguments, **options))
            threading.Timer(0.1, cancel.set).start()
            return started[-1]

        began = time.monotonic()
        with mock.patch.object(module, 'spawn', spawn):
            self.assertEqual(code_of(call, cancel), 'cancelled')
        self.assertLess(time.monotonic() - began, 20)
        self.assertEqual([process.poll() is None for process in started], [False])

    def test_a_slow_check_can_be_cancelled(self):
        self.install()
        slow = self.root / 'slow'
        slow.write_text('import time; time.sleep(30)')
        self.cancelled(bridges_module, lambda cancel: connect(self.binary, [slow], cancel=cancel))
        self.cancelled(bridges_module, lambda cancel: Front(slow, digest(slow), cancel=cancel).__enter__())
        self.plan(slow=30)
        self.cancelled(tor_module, lambda cancel: connect(self.binary, cancel=cancel))

    def test_a_chosen_transport_program_must_work(self):
        self.install()
        good = self.program({'webtunnel': '127.0.0.1:2'}, 'mine')
        self.assertEqual(connect(self.binary, [good]).transports, ('webtunnel',))
        other = self.root / 'other'
        other.write_text('print("usage: other FILE")')
        with self.assertRaises(UnblockError) as caught:
            connect(self.binary, [good, other])
        self.assertEqual((caught.exception.code, caught.exception.detail), ('transport_failed', 'other'))

    @unittest.skipIf(os.name == 'nt' or hasattr(os, 'geteuid') and not os.geteuid(), 'needs POSIX rights')
    def test_a_folder_without_access_is_not_a_crash(self):
        found = self.install()
        self.home.chmod(0)
        self.addCleanup(self.home.chmod, 0o700)
        self.assertEqual(code_of(connect, self.binary), 'tor_missing')
        self.assertEqual(code_of(self.tor(found).start), 'tor_missing')
        with mock.patch.dict(os.environ, PATH=str(self.home)):
            self.assertNotIn(str(self.binary), tor_module.find())

    @unittest.skipIf(os.name == 'nt', 'POSIX signals')
    def test_a_program_killed_for_its_signature_is_named_on_macos(self):
        self.install()
        self.binary.write_text('import os; os.kill(os.getpid(), 9)')
        with mock.patch.object(tor_module.sys, 'platform', 'darwin'):
            self.assertEqual(code_of(connect, self.binary), 'tor_signature_invalid')

    def test_start_logs_in_owns_the_process_and_does_not_touch_the_configuration(self):
        tor = self.tor(self.install({'obfs4': '127.0.0.1:1'}), parse_many(OBFS4), countries=['DE', 'nl', 'de'])
        self.assertEqual((tor.state()['status'], code_of(tor.to_node)), ('off', 'tor_not_running'))
        tor.start()
        # A SETCONF or RESETCONF here makes the real tor kill a starting transport and then itself.
        self.assertEqual([line.split()[0] for line in self.commands()],
                         ['AUTHCHALLENGE', 'AUTHENTICATE', 'TAKEOWNERSHIP', 'GETINFO', 'GETINFO'])
        node = tor.to_node()
        self.assertEqual((node.kind, node.server, node.options['udp']), ('socks5', '127.0.0.1', False))
        self.assertEqual(code_of(tor.start), 'tor_running')
        run = tor._run
        torrc = (run / 'torrc').read_text()
        for line in ('SocksPort 127.0.0.1:auto IsolateSOCKSAuth', 'ControlPort 127.0.0.1:auto', 'UseBridges 1',
                     'CookieAuthentication 1', 'DataDirectory ../data', 'ExitNodes {de},{nl}', f'Bridge "{OBFS4}"',
                     f'__OwningControllerProcess {os.getpid()}'):
            self.assertIn(line + '\n', torrc)
        # Tor splits this line at spaces and cannot quote it.
        self.assertRegex(torrc, r'(?m)^ClientTransportPlugin obfs4 exec \.[/\\]pt0(\.exe)?$')
        if os.name != 'nt':
            self.assertEqual(stat.S_IMODE((run / 'torrc').stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(tor.folder.stat().st_mode), 0o700)
        environment = next(line for line in (self.home / 'commands.log').read_text().splitlines()
                           if line.startswith('ENV'))
        self.assertNotIn('"PATH"', environment)
        process = tor._process
        tor.stop()
        tor.stop()
        self.assertEqual((process.poll(), tor.state()['status']), (0, 'off'))
        self.assertEqual((self.commands()[-1], self.ended()), ('SIGNAL SHUTDOWN', ['END owned=True']))
        self.assertEqual([item.name for item in tor.folder.iterdir()], ['data'])

    def test_state_follows_the_bootstrap_and_hides_the_bridge(self):
        problem = (' WARNING="Connection refused [203.0.113.9]" REASON=CONNECTREFUSED COUNT=1 RECOMMENDATION=warn '
                   'HOSTID="74FAD131" HOSTADDR="203.0.113.9:443"')
        tor = self.tor(self.install(phases=[phase(0, 'starting'), phase(10, 'conn_done', problem),
                                            phase(10, 'conn_done', problem.replace('CONNECTREFUSED', 'NEWCODE')),
                                            phase(75, 'enough_dirinfo'), DONE], event=True))
        tor.start()
        seen = []
        final = tor.wait_ready(60, seen.append)
        self.assertEqual([(item['status'], item['progress'], item['phase'], item['reason'], item['serious'])
                          for item in seen],
                         [('bootstrapping', 0, 'starting', None, False),
                          ('bootstrapping', 10, 'conn_done', 'connection_refused', True),
                          ('bootstrapping', 10, 'conn_done', 'connection_failed', True),
                          ('bootstrapping', 75, 'enough_dirinfo', None, False), ('ready', 100, 'done', None, False)])
        self.assertNotIn('203.0.113.9', json.dumps(seen))
        self.assertEqual(final['warnings'], [*tor_module.WARNINGS, 'tor_visible_to_provider'])
        self.assertLessEqual({'tor_exit_sees_plain_traffic', 'tor_sites_refuse'}, set(final['warnings']))

    def test_a_lost_circuit_is_not_reported_as_ready(self):
        tor = self.tor(self.install(circuit='0', log=['[warn] Our clock is 3 hours behind the time published']))
        tor.start()
        state = tor.state()
        self.assertEqual((state['status'], state['reason']), ('interrupted', 'clock_skew'))
        self.assertEqual(code_of(tor.wait_ready, 0), 'tor_bootstrap_timeout')
        self.assertEqual(code_of(tor.new_identity), 'tor_not_ready')

    def test_an_old_problem_does_not_explain_a_new_one(self):
        tor = self.tor(self.install(circuit='010', log=['[warn] Our clock is 3 hours behind the time published']))
        tor.start()
        self.assertEqual([(state['status'], state['reason']) for state in (tor.state(), tor.state(), tor.state())],
                         [('interrupted', 'clock_skew'), ('ready', None), ('interrupted', 'no_circuit')])

    def test_the_state_is_true_during_a_start_and_a_stop(self):
        tor, seen = self.tor(self.install()), []
        self.assertEqual(code_of(tor.wait_ready, 5), 'tor_not_running')
        for name in ('verify', 'finish'):
            place = tor.installation.__class__ if name == 'verify' else tor_module
            usual = getattr(place, name)
            patch = mock.patch.object(place, name, lambda *arguments, usual=usual:
                                      seen.append(tor.state()['status']) or usual(*arguments))
            patch.start()
            self.addCleanup(patch.stop)
        tor.start()
        self.assertEqual((seen, tor.state()['status']), (['starting'], 'ready'))
        tor.stop()
        self.assertEqual(seen, ['starting', 'off'])

    def test_a_stop_during_the_cleanup_of_a_start_is_not_forgotten(self):
        tor = self.tor(self.install())
        usual, calls = tor._close, []

        def close():
            if not calls:
                calls.append(tor._cancel.set())     # the first thing that `stop` does
            usual()

        tor._close = close
        self.assertEqual(code_of(tor.start), 'cancelled')
        self.assertEqual((tor.state()['status'], self.commands()), ('off', []))

    def test_a_folder_that_is_still_in_use_is_removed_a_moment_later(self):
        folder = Path(tempfile.mkdtemp())
        busy, real = [True, True], shutil.rmtree

        def rmtree(path, **options):
            if not busy:
                return real(path, **options)
            busy.pop()

        with mock.patch.object(tor_module.shutil, 'rmtree', rmtree):
            tor_module._remove(folder)
        self.assertFalse(folder.exists())

    def test_a_failed_start_has_a_reason_and_leaves_nothing(self):
        installation = self.install()
        logs = (('[warn] Could not bind to 127.0.0.1:0', 'port_unavailable'),
                ('[warn] It looks like another Tor process is running with the same data directory.\n'
                 '[err] Reading config failed--see warnings above.', 'tor_already_running'),
                ('[warn] Failed to parse/validate config: Bridge line did not parse', 'tor_config_rejected'),
                ('nothing useful', 'tor_exited'))
        cases = [(dict(exit=1, log=[text]), code) for text, code in logs]
        cases += [(dict(impostor=True), 'tor_control_refused'), (dict(listeners=''), 'port_unavailable')]
        for plan, code in cases:
            with self.subTest(code=code, plan=list(plan)):
                self.plan(**plan)
                tor = self.tor(installation)
                self.assertEqual(code_of(tor.start), code)
                self.assertEqual((tor.state()['status'], tor.state()['reason']), ('failed', code))
                self.assertIsNone(tor._process)
                self.assertEqual([item.name for item in tor.folder.iterdir()], ['data'])
        # The impostor learned nothing: no AUTHENTICATE followed its wrong proof.
        self.assertEqual(sum(line.startswith('AUTHENTICATE') for line in self.commands()), 1)

    def test_a_silent_program_times_out_and_stop_cancels_a_start(self):
        tor = self.tor(self.install(silent=True))
        self.assertEqual(code_of(tor.start, 0.3), 'tor_start_timeout')
        result = []
        thread = threading.Thread(target=lambda: result.append(code_of(tor.start, 60)))
        thread.start()
        end = time.monotonic() + 30
        while tor._process is None and time.monotonic() < end:
            time.sleep(0.01)
        process, began = tor._process, time.monotonic()
        tor.stop()
        thread.join(30)
        self.assertEqual((result, tor.state()['status']), (['cancelled'], 'off'))
        self.assertLess(time.monotonic() - began, 20)
        self.assertIsNotNone(process.poll())

    def test_a_program_that_ignores_the_signal_is_still_ended(self):
        tor = self.tor(self.install(stubborn=True))
        tor.start()
        process = tor._process
        with mock.patch.object(tor_module, 'finish', lambda item, patience: bridges_module.finish(item, 0.1)):
            tor.stop()
        self.assertIsNotNone(process.poll())

    def test_changed_files_are_not_started(self):
        installation = self.install({'obfs4': '127.0.0.1:1'})
        plugin = Path(installation.plugins[0].path)
        plugin.write_text(plugin.read_text() + '\n#')
        tor = self.tor(installation, parse_many(OBFS4))
        self.assertEqual(code_of(tor.start), 'tor_changed')
        library = self.home / 'version.dll'
        library.write_bytes(b'')
        self.assertEqual(code_of(self.tor(installation).start), 'tor_changed')      # it would be loaded
        library.unlink()
        self.binary.write_text(FAKE_TOR + '\n#')
        self.assertEqual(code_of(self.tor(installation).start), 'tor_changed')
        self.binary.unlink()
        self.assertEqual(code_of(self.tor(installation).start), 'tor_missing')
        self.assertEqual(self.commands(), [])

    def test_bridges_without_a_program_never_turn_into_a_direct_connection(self):
        installation = self.install({'obfs4': '127.0.0.1:1'})
        with self.assertRaises(UnblockError) as caught:
            Tor(installation, self.root / 'state', parse_many(WEBTUNNEL))
        self.assertEqual((caught.exception.code, caught.exception.detail), ('tor_transport_missing', 'webtunnel'))
        tor = self.tor(installation, parse_many(f'{WEBTUNNEL}\n{OBFS4}'))
        state = tor.state()
        self.assertEqual((state['bridges'], state['transports'], state['skipped']), (1, ['obfs4'], ['webtunnel']))
        self.assertNotIn('tor_visible_to_provider', state['warnings'])

    def test_leftovers_of_a_crash_go_after_a_successful_start(self):
        old = self.root / 'state' / 'run-old'
        old.mkdir(parents=True)
        (old / 'torrc').write_text('secret')
        (self.root / 'state' / 'data').mkdir()
        (self.root / 'state' / 'data' / 'state').write_text('guards')
        tor = self.tor(self.install())
        tor.start()
        self.assertFalse(old.exists())
        tor.stop()
        self.assertEqual((self.root / 'state' / 'data' / 'state').read_text(), 'guards')

    def test_new_identity_keeps_the_pause_of_tor(self):
        tor = self.tor(self.install())
        self.assertEqual(code_of(tor.new_identity), 'tor_not_running')
        tor.start()
        tor.new_identity()
        with self.assertRaises(UnblockError) as caught:
            tor.new_identity()
        self.assertEqual((caught.exception.code, caught.exception.detail), ('tor_identity_pause', 10))
        self.assertEqual(self.commands().count('SIGNAL NEWNYM'), 1)
        began = time.monotonic()
        with mock.patch.object(tor_module, 'IDENTITY_PAUSE', 0.2):
            tor.new_identity(wait=True)
        self.assertGreater(time.monotonic() - began, 0.1)
        self.assertEqual(self.commands().count('SIGNAL NEWNYM'), 2)
        result = []
        thread = threading.Thread(target=lambda: result.append(code_of(tor.new_identity, wait=True)))
        thread.start()
        time.sleep(0.05)
        tor.stop()
        thread.join(9)
        self.assertEqual(result, ['cancelled'])

    def test_a_process_that_dies_is_reported(self):
        tor = self.tor(self.install(die_on='SIGNAL NEWNYM'))
        tor.start()
        self.assertEqual(code_of(tor.new_identity), 'tor_not_running')
        tor._process.wait(30)
        self.assertEqual((tor.state()['status'], tor.state()['reason']), ('failed', 'tor_exited'))
        self.assertEqual((tor.running, code_of(tor.to_node)), (False, 'tor_not_running'))
        self.plan()
        tor.start()
        self.assertEqual(tor.state()['status'], 'ready')

    def test_a_program_that_stops_answering_is_given_up(self):
        tor = self.tor(self.install(hang_on='GETINFO status/bootstrap-phase status/circuit-established'))
        tor.start()
        process = tor._process
        tor._control._socket.settimeout(0.2)
        self.assertEqual((tor.state()['status'], tor.state()['reason']), ('failed', 'tor_exited'))
        self.assertEqual((process.poll(), tor.running, code_of(tor.to_node)), (None, False, 'tor_not_running'))
        tor.stop()
        self.assertIsNotNone(process.poll())

    def relays(self):
        rows = [('203.0.113.1', 'Exit Fast Running Valid', 'de'), ('203.0.113.2', 'Exit Running Valid', 'de'),
                ('203.0.113.3', 'Exit Running V2Dir Valid', 'nl'), ('203.0.113.4', 'BadExit Exit Running Valid', 'fr'),
                ('203.0.113.5', 'Fast Running Valid', 'se'), ('203.0.113.6', 'Exit Running Valid', '??')]
        text = '\n'.join(f'r name{number} AAAA BBBB 2038-01-01 00:00:00 {address} 9001 0\ns {flags}\nw Bandwidth=1'
                         for number, (address, flags, _) in enumerate(rows))
        return {'ns/all': text, 'places': {address: country for address, _, country in rows}}

    def test_exits_are_counted_by_country(self):
        tor = self.tor(self.install(**self.relays()))
        tor.start()
        self.assertEqual(list(tor.exit_countries().items()), [('de', 2), ('nl', 1)])

    def test_a_country_needs_a_database_and_an_exit(self):
        installation = self.install(geoip='0')
        self.assertEqual(code_of(self.tor(installation, countries=['de']).start), 'tor_geoip_missing')
        self.plan(phases=[phase(45, 'requesting_descriptors')], **self.relays())
        tor = self.tor(installation, countries=['aq'])
        tor.start()
        self.assertEqual(tor.state()['reason'], 'no_exit_in_country')
        self.assertEqual(code_of(tor.wait_ready, 60), 'no_exit_in_country')
        for bad in ('de', ['germany'], ['d1'], [None], ['}{']):
            self.assertEqual(code_of(Tor, installation, self.root / 'state', countries=bad), 'invalid_country')

    def test_a_new_country_drops_every_old_circuit(self):
        circuits = {'1': '', '2': 'AAA1', '3': 'AAA1'}
        installation = self.install(circuits=circuits, relaunch=3, **self.relays())
        tor = self.tor(installation)
        tor.start()
        self.assertEqual(code_of(tor.set_countries, ['aq']), 'no_exit_in_country')
        self.assertEqual(tor.state()['countries'], [])
        self.assertNotIn('SETCONF', ' '.join(self.commands()))
        tor.set_countries(['NL'])
        self.assertEqual((tor.state()['countries'], tor._circuits()), (['nl'], {}))
        commands = self.commands()
        closed = [line.split()[1] for line in commands if line.startswith('CLOSECIRCUIT')]
        # The two legs of the set came back three times and were closed again.
        self.assertEqual(sorted(closed), ['1', '101', '102', '103', '2', '3'])
        self.assertLess(commands.index('SETCONF ExitNodes="{nl}"'), commands.index('CLOSECIRCUIT 1'))
        tor.set_countries([])
        self.assertIn('RESETCONF ExitNodes', self.commands())
        tor.stop()
        self.plan(circuits=circuits, relaunch=1000, **self.relays())
        tor.start()
        self.assertEqual(code_of(tor.set_countries, ['nl']), 'tor_circuits_remain')

    def test_the_configuration_does_not_change_while_a_transport_starts(self):
        tor = self.tor(self.install(phases=[phase(0, 'starting')], **self.relays()))
        tor.start()
        self.assertEqual(code_of(tor.set_countries, []), 'tor_not_ready')
        self.assertNotIn('RESETCONF', ' '.join(self.commands()))

    def test_nodes_of_a_pool_use_separate_accounts(self):
        tor = self.tor(self.install())
        tor.start()
        nodes = tor.to_nodes(3)
        self.assertEqual((len(set(nodes)), len({node.port for node in nodes})), (3, 1))
        self.assertEqual(nodes[0].outbound('exit'), {'type': 'socks5', 'server': '127.0.0.1', 'port': nodes[0].port,
                                                     'udp': False, 'username': 'pwb', 'password': '1', 'name': 'exit'})
        self.assertEqual(code_of(tor.to_nodes, 0), 'invalid_field')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_TOR'), 'PROXY_WORKBENCH_TEST_TOR names a real tor')
class RealTor(unittest.TestCase):
    """The real program without a network: it must accept every line that this module writes."""

    def test_the_real_tor_accepts_the_configuration(self):
        installation = connect(os.environ['PROXY_WORKBENCH_TEST_TOR'])
        lines = [f'198.51.100.4:9001 {FINGERPRINT}']
        for name, line in (('obfs4', OBFS4), ('webtunnel', WEBTUNNEL), ('snowflake', SNOWFLAKE), ('meek_lite', MEEK)):
            if name in installation.transports:
                lines.append(line)
        original = tor_module.torrc

        def offline(*arguments):
            return original(*arguments) + 'DisableNetwork 1\n'

        with tempfile.TemporaryDirectory(prefix='pwb tor ') as folder, \
                mock.patch.object(tor_module, 'torrc', offline):
            tor = Tor(installation, folder, parse_many('\n'.join(lines)), ['de'] if installation.geoip else [])
            # The network is off, so a complete login ends at the missing local port.
            self.assertEqual(code_of(tor.start), 'port_unavailable')
            self.assertEqual(os.listdir(folder), ['data'])


if __name__ == '__main__':
    unittest.main()
