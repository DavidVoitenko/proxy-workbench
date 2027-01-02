import asyncio
import base64
import contextlib
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import random
import shutil
import ssl
import struct
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest
from unittest import mock
from urllib.parse import urlsplit
import zipfile
import zlib

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from proxy_workbench.delivery import update_preflight
from proxy_workbench.base.branding import PROJECT_URL
from proxy_workbench.unblock.sharing import handoff, handoff_page, ios_profile, share, share_page
from proxy_workbench.unblock.nodes import links
from proxy_workbench.unblock.nodes.model import UnblockError


UUID = '11111111-2222-4333-8444-555555555555'
PASSWORD = 'K7Q2M-9XYZ0-ABCDE-FGH12'
HOME = links.parse_link(f'vless://{UUID}@home.example:443?security=tls&sni=www.example.com&type=ws&path=%2Fx#Дом')
SPARE = links.parse_link('trojan://trojan-secret@192.0.2.7:8443?sni=c.example#Spare')
FREE = links.make({'type': 'ss', 'server': 'free.example', 'port': 8388, 'cipher': 'aes-256-gcm',
                   'password': 'known-to-all'}, 'Free', 'public')
NODES = (HOME, SPARE, FREE)
SECRETS = (UUID, 'trojan-secret', 'known-to-all', PASSWORD, 'home.example', '192.0.2.7', 'Дом', 'Spare')
SETUP = 'proxy-workbench-9.8.7-windows-x64-setup.exe'
REAL_DERIVE = handoff._derive
KEY = base64.b64encode(bytes(range(32))).decode()
TUNNELS = [links.make({'type': 'wireguard', 'server': server, 'port': 51820, 'ip': '10.8.0.2', 'private-key': KEY,
                       'public-key': KEY}, name) for server, name in (('wg.example', 'One'), ('192.0.2.8', 'Two'))]
KINDS = (HOME, SPARE, *TUNNELS, *(
    links.make({'server': 'a.example', 'port': 443, 'password': 'open-sesame', **options}, 'x')
    for options in ({'type': 'ss', 'cipher': 'aes-256-gcm'}, {'type': 'hysteria2'}, {'type': 'tuic', 'uuid': UUID},
                    {'type': 'anytls'}, {'type': 'ssh', 'username': 'root'}, {'type': 'socks5', 'username': 'me'},
                    {'type': 'http', 'username': 'me'}, {'type': 'vmess', 'uuid': UUID, 'cipher': 'auto'})))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file(name, content=b'MZ installer'):
    return share.File(name, 'application/octet-stream', content)


def quick(password, salt):
    """The same shape as the real derivation without 600 000 rounds."""
    return hashlib.sha256(password.encode() + salt).digest()


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.lists = self.folder / 'lists'
        self.lists.mkdir()
        self.enterContext(mock.patch('proxy_workbench.web.assets.DEMO_DIR', self.lists))
        self.enterContext(mock.patch.object(handoff, '_derive', quick))
        self.enterContext(mock.patch.dict(handoff._listed, clear=True))

    def refuses(self, code, function, *args, **options):
        with self.assertRaises(UnblockError) as caught:
            function(*args, **options)
        self.assertEqual(code, caught.exception.code)
        for secret in (*SECRETS, str(self.folder)):
            self.assertNotIn(secret, f'{caught.exception!r} {caught.exception.detail}')
        return caught.exception.detail

    def official(self, version='9.8.7', **contents):
        rows = [f'{sha(content)}  {name}\n' for name, content in contents.items()]
        (self.lists / f'checksums-v{version}.txt').write_text(''.join(rows))


class BundleTests(Case):
    def test_a_bundle_arrives_whole_and_shows_no_keys(self):
        path = self.folder / 'client.apk'
        path.write_bytes(b'PK apk' * 1000)
        raw = handoff.bundle(NODES, [path, file(SETUP)], password=PASSWORD, expires=2000, clock=lambda: 1000)
        for secret in SECRETS:
            self.assertNotIn(secret.encode(), raw)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:           # an ordinary ZIP for any other program
            self.assertIsNone(archive.testzip())
            self.assertEqual(['manifest.json', 'seal.pwb', 'pool.pwb', 'files/client.apk', 'files/' + SETUP],
                             archive.namelist())
            manifest = json.loads(archive.read('manifest.json'))
        self.assertEqual([dict(name='client.apk', size=6000, sha256=sha(path.read_bytes()), version=None),
                          dict(name=SETUP, size=12, sha256=sha(b'MZ installer'), version=None)], manifest['files'])
        self.assertNotIn('created', manifest)                       # when it was made is nobody else's business
        opened = handoff.open_bundle(raw, PASSWORD, clock=lambda: 1500)
        self.assertEqual(NODES, opened.nodes)
        self.assertEqual([(n.name, n.source) for n in NODES], [(n.name, n.source) for n in opened.nodes])
        self.assertEqual([path.read_bytes(), b'MZ installer'], [item.read() for item in opened.files])
        self.assertEqual((True, False, 1000, 2000, 0),
                         (opened.sealed, opened.expired, opened.created, opened.expires, opened.skipped))
        for secret in SECRETS[:4]:
            self.assertNotIn(secret, repr(opened) + json.dumps(opened.public()))
        saved = handoff.save_bundle(raw, self.folder / 'x.pwopen')
        self.assertEqual(opened, handoff.open_bundle(saved, PASSWORD, clock=lambda: 1500))

    def test_keys_never_leave_without_a_good_password(self):
        self.refuses('password_required', handoff.bundle, NODES, [])
        for weak in ('short', 'x' * 129, ' ' * 20, 'a' * 20 + '\n', 1234567890123456, 'я' * 16 + '\ud800'):
            self.refuses('weak_password', handoff.bundle, NODES, [], password=weak)
        self.refuses('nothing_to_share', handoff.bundle, [], [], password=PASSWORD)
        raw = handoff.bundle(NODES, [], password=PASSWORD)
        self.refuses('password_required', handoff.open_bundle, raw)
        for wrong in ('L' * 20, PASSWORD[:-1] + '3', '', 5):
            self.refuses('wrong_password', handoff.open_bundle, raw, wrong)
        # Read out by phone and typed with small letters, spaces and look-alikes.
        self.assertEqual(NODES, handoff.open_bundle(raw, ' k7q2m 9xyzo abcde fghi2').nodes)

    def test_a_readable_list_of_keys_is_not_taken_for_a_file(self):
        happ = share.export([HOME], 'happ')
        for source in (share.export([HOME, SPARE], 'clash-mi').file, happ.file, happ.subscription(),
                       file('a.conf', b'[Interface]\nPrivateKey = AAAA\n'), file('a.json', handoff.pack_nodes([HOME])),
                       file('x.json', b'{"outbounds":[{"uuid": "1"}]}'), file('config.yaml', b'- {password: abc}')):
            self.assertIn(self.refuses('keys_not_encrypted', handoff.bundle, NODES, [source], password=PASSWORD),
                          source.name)
        plain = f'vless://{UUID}@a.example:443?security=tls#ю'.encode()
        for name, content in dict(
                xray=b'{"users": [{"id": "%s", "encryption": "none"}]}' % UUID.encode(),
                xray_wireguard=b'{"settings": {"secretKey": "%s"}}' % KEY.encode(), quoted=b"{password: 'p@ss'}",
                unpadded=base64.b64encode(plain).rstrip(b'='), wrapped=base64.encodebytes(plain * 3),
                in_a_url=base64.urlsafe_b64encode(b'ssr://' + b'\xfb\xef\xbe\xff' * 6),
                notepad=plain.decode().encode('utf-16'),
                long=b'# comment\n' * 200_000 + plain, server=b'-----BEGIN OPENSSH PRIVATE KEY-----\n',
                telegram=b'https://t.me/proxy?server=a&port=1&secret=00', web=b'http://me:pass@a.example:8080').items():
            with self.subTest(name):
                self.refuses('keys_not_encrypted', handoff.bundle, [], [file('a.txt', content)])
        self.refuses('keys_not_encrypted', handoff.bundle, [], [ios_profile.as_file(ios_profile.ikev2_profile(
            'vpn.example', username='me', password='correct horse battery'))])
        sealed = file('pool.pwb', handoff.pack_nodes(NODES, PASSWORD))
        text = file('README.txt', 'Пароль: лично. wss://github.com/ password-free'.encode())
        self.assertEqual(2, len(handoff.open_bundle(handoff.bundle([], [sealed, text])).files))

    def test_no_export_of_any_client_travels_readable(self):
        """The person may add the file that this application has just made for a phone, a ZIP of tunnels included."""
        checked = set()
        for client in share.CLIENTS:
            for nodes in (*([node] for node in KINDS), TUNNELS, KINDS):
                try:
                    made = share.export(nodes, client)
                except UnblockError:
                    continue
                for source in (made.file, made.links and file('a.txt', '\n'.join(made.links).encode()),
                               made.deeplink and file('b.txt', made.deeplink.encode())):
                    if source:
                        with self.subTest(client=client, kinds=[node.kind for node in nodes], name=source.name):
                            self.refuses('keys_not_encrypted', handoff.bundle, [], [source])
                        checked.add(source.name)
        self.assertLessEqual({'tunnels.zip', 'links.txt', 'profile.yaml', 'profile.json', 'a.txt', 'b.txt'}, checked)

    def test_a_large_installer_is_not_a_list_of_keys(self):
        content = b'PK\x03\x04\0' + b'"password": "x" vless://aaaaaaaaaaaa ' + bytes(handoff.MAX_KEYS)
        self.assertEqual(1, len(handoff.open_bundle(handoff.bundle([], [file('new.apk', content)])).files))

    def test_an_older_application_still_gets_the_installer(self):
        future = {'pwbpool': 2, 'nodes': [{'type': 'future', 'server': 'a.example', 'port': 1}] * 2}
        with mock.patch.object(handoff, 'pack_nodes', lambda nodes, password: handoff._seal(
                json.dumps(future).encode(), password)):
            raw = handoff.bundle(NODES, [file('a.apk')], password=PASSWORD)
        opened = handoff.open_bundle(raw, PASSWORD)
        self.assertEqual(((), 2, 1), (opened.nodes, opened.skipped, len(opened.files)))

    def test_new_passwords_are_accepted_and_differ(self):
        words = {handoff.new_password() for _ in range(50)}
        self.assertEqual(50, len(words))
        self.assertTrue(all(map(handoff._valid_password, words)))
        self.assertRegex(' '.join(words), r'\A[0-9A-HJKMNP-TV-Z]{5}([- ][0-9A-HJKMNP-TV-Z]{5}){199}\Z')

    def rebuild(self, raw, change):
        """What somebody on the way can do: a bundle whose sums all agree again."""
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            members = {name: archive.read(name) for name in archive.namelist()}
        manifest = json.loads(members['manifest.json'])
        change(manifest, members)
        members['manifest.json'] = json.dumps(manifest).encode()
        return handoff._archive(members.items())

    def test_a_replaced_installer_is_found_by_the_password(self):
        def replace(manifest, members):
            members['files/' + SETUP] = b'MZ something else'
            manifest['files'][0].update(size=17, sha256=sha(b'MZ something else'))

        self.refuses('bundle_altered', handoff.open_bundle,
                     self.rebuild(handoff.bundle(NODES, [file(SETUP)], password=PASSWORD), replace), PASSWORD)
        plain, = handoff.open_bundle(self.rebuild(handoff.bundle([], [file(SETUP)]), replace)).files
        self.assertEqual('unverified', plain.verdict.code)

        def later(manifest, members):
            manifest['expires'] = None

        self.refuses('bundle_altered', handoff.open_bundle,
                     self.rebuild(handoff.bundle(NODES, [], password=PASSWORD, expires=int(time.time()) + 9), later),
                     PASSWORD)

        def unprotect(manifest, members):
            manifest.update(sealed=False, keys=None)
            del members['seal.pwb'], members['pool.pwb']

        # A person who was given a password must not get an unprotected file without a word.
        self.refuses('not_encrypted', handoff.open_bundle,
                     self.rebuild(handoff.bundle(NODES, [file(SETUP)], password=PASSWORD), unprotect), PASSWORD)

        def swap(manifest, members):
            other = handoff.pack_nodes([SPARE], 'another password 1')
            members['pool.pwb'], manifest['keys'] = other, dict(size=len(other), sha256=sha(other))

        self.refuses('bundle_altered', handoff.open_bundle,
                     self.rebuild(handoff.bundle(NODES, [], password=PASSWORD), swap), PASSWORD)

    def test_a_wrong_sum_is_not_a_broken_stick(self):
        raw = handoff.bundle([], [file('a.bin', b'content-content')])
        at = raw.index(b'content-content')
        self.refuses('bundle_damaged', handoff.open_bundle, raw[:at] + b'C' + raw[at + 1:])      # CRC is wrong
        self.refuses('bundle_altered', handoff.open_bundle, self.rebuild(
            raw, lambda manifest, members: members.update({'files/a.bin': b'Content-content'})))    # CRC is right

    def test_only_the_exact_layout_is_accepted(self):
        raw = handoff.bundle([], [file('a.bin'), file('b.bin', b'second')])
        self.assertEqual(2, len(handoff.open_bundle(raw).files))
        for broken in (b'', b'PK', raw[:-1], raw + b'\0', b'\0' + raw, raw[:200], b'x' * 5000):
            self.refuses('bundle_damaged', handoff.open_bundle, broken)

        def rename(name):
            return lambda m, f: (m['files'][0].update(name=name), f.update({'files/' + name: f.pop('files/a.bin')}))

        changes = dict(
            traversal=rename('../a.bin'), device=rename('NUL.exe'), absolute=rename('/etc/x'), dot=rename('.profile'),
            hidden=lambda m, f: f.update({'files/c.exe': b'not in the manifest'}),
            missing=lambda m, f: f.pop('files/b.bin'),
            size=lambda m, f: m['files'][0].update(size=True),
            digest=lambda m, f: m['files'][0].update(sha256=sha(b'MZ installer').upper()),
            twice=lambda m, f: m['files'].append(m['files'][0]),
            field=lambda m, f: m.update(run='files/a.bin'),
            keys=lambda m, f: (m.update(keys=dict(size=1, sha256='0' * 64)), f.update({'pool.pwb': b'x'})),
            expires=lambda m, f: m.update(expires='never'), past=lambda m, f: m.update(expires=-5),
            endless=lambda m, f: m.update(expires=1 << 70), text=lambda m, f: m.update(files='a.bin'),
        )
        for name, change in changes.items():
            with self.subTest(name):
                self.refuses('bundle_damaged', handoff.open_bundle, self.rebuild(raw, change))
        self.refuses('unsupported_version', handoff.open_bundle,
                     self.rebuild(raw, lambda m, f: m.update(format='proxy-workbench/open/v2')))
        packed = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(raw)) as old, zipfile.ZipFile(packed, 'w', zipfile.ZIP_DEFLATED) as new:
            for name in old.namelist():
                new.writestr(name, old.read(name))
        self.refuses('bundle_damaged', handoff.open_bundle, packed.getvalue())      # no room for a ZIP bomb

    def test_nothing_hides_between_the_entries(self):
        raw = handoff.bundle([], [file('a.bin')])
        start = struct.unpack_from('<L', raw, len(raw) - 6)[0]
        moved = raw[:start] + b'hidden' + raw[start:-6] + struct.pack('<LH', start + 6, 0)
        with zipfile.ZipFile(io.BytesIO(moved)) as archive:
            self.assertIsNone(archive.testzip())                                    # other programs see no problem
        self.refuses('bundle_damaged', handoff.open_bundle, moved)

    def test_old_keys_are_withheld_and_the_installer_stays(self):
        now = 1_800_000_000
        raw = handoff.bundle(NODES, [file('a.apk')], password=PASSWORD, expires=now + 60, clock=lambda: now)
        self.assertEqual(3, len(handoff.open_bundle(raw, PASSWORD, clock=lambda: now + 59).nodes))
        late = handoff.open_bundle(raw, PASSWORD, clock=lambda: now + 60)
        self.assertEqual((True, (), 1), (late.expired, late.nodes, len(late.files)))
        for wrong in (now, now - 1, now + handoff.MAX_LIFETIME + 1, True, 1.5, 'soon'):
            self.refuses('invalid_lifetime', handoff.bundle, [], [file('a.apk')], expires=wrong, clock=lambda: now)

    def test_limits_and_files_that_cannot_be_sent(self):
        self.refuses('too_many_files', handoff.bundle, [], [file(f'{n}.bin') for n in range(13)])
        self.refuses('duplicate_file', handoff.bundle, [], [file('a.bin'), file('A.bin', b'other')])
        self.refuses('empty_file', handoff.bundle, [], [file('a.bin', b'')])
        self.refuses('file_unreadable', handoff.bundle, [], [self.folder / 'absent.apk'])
        self.refuses('file_unreadable', handoff.bundle, [], [self.lists])       # a folder
        self.refuses('file_unreadable', handoff.bundle, [], ['a\0b'])
        self.refuses('file_unreadable', handoff.open_bundle, 'a\0b')
        with mock.patch.object(handoff, 'MAX_FILE', 11):
            self.refuses('file_too_large', handoff.bundle, [], [file('a.bin')])
        with mock.patch.object(handoff, 'MAX_BUNDLE', 2 * handoff.MAX_KEYS + 11):
            self.refuses('bundle_too_large', handoff.bundle, [], [file('a.bin')])
        with mock.patch.object(handoff, 'MAX_BUNDLE', 100):
            self.refuses('bundle_too_large', handoff.open_bundle, b'x' * 101)
        path = self.folder / 'a.bin'
        path.write_bytes(b'first')
        item, = handoff.inspect_files([path])
        path.write_bytes(b'other')
        os.utime(path, ns=(1, 1))
        self.refuses('file_changed', item.read)
        self.refuses('file_changed', handoff.bundle, [], [item])

    def test_names_are_safe_everywhere_and_official_ones_do_not_change(self):
        for given, wanted in (('Мой файл.apk', 'file.apk'), ('../../x/evil name.exe', 'x-evil-name.exe'),
                              ('CON.txt', 'file-CON.txt'), ('a', 'file-a'), ('.bashrc', 'file.bashrc'),
                              ('con', 'file-con'), ('x' * 300 + '.dmg', 'x' * 100 + '.dmg'), ('...', 'file'),
                              (SETUP, SETUP), ('SHA256SUMS-macos-arm64', 'SHA256SUMS-macos-arm64'),
                              ('proxy-workbench-v3.3.0.tar.gz.sha256', 'proxy-workbench-v3.3.0.tar.gz.sha256')):
            self.assertEqual(wanted, handoff._file_name(given))


class KeyTests(Case):
    def test_the_android_application_reads_the_same_file(self):
        """PoolFile.java, version 2, written out: header as associated data, PBKDF2 with 600 000 rounds."""
        with mock.patch.object(handoff, '_derive', REAL_DERIVE):
            data = handoff.pack_nodes([HOME, SPARE], PASSWORD)
        other = handoff.pack_nodes([HOME, SPARE], PASSWORD)
        self.assertNotEqual(data[8:24], other[8:24])
        self.assertNotEqual(data[24:36], other[24:36])
        self.assertEqual(b'PWBPOOL\x02', data[:8])
        key = hashlib.pbkdf2_hmac('sha256', PASSWORD.encode(), data[8:24], 600_000, 32)
        document = json.loads(AESGCM(key).decrypt(data[24:36], data[36:], data[:36]))
        self.assertEqual({'pwbpool': 2, 'nodes': [HOME.outbound(), SPARE.outbound()]}, document)

    def test_a_node_from_a_newer_version_does_not_spoil_the_rest(self):
        document = {'pwbpool': 2, 'nodes': [HOME.outbound(), {'type': 'future', 'server': 'a.example', 'port': 1}, 7,
                                            dict(SPARE.outbound(), password='')]}
        found = handoff.unpack_nodes(json.dumps(document).encode())
        self.assertEqual(((HOME,), 3), (found.nodes, found.skipped))
        self.assertNotIn(UUID, repr(found))

    def test_refusals(self):
        self.refuses('no_nodes', handoff.pack_nodes, [])
        self.refuses('local_only', handoff.pack_nodes, [HOME, HOME.replace(server='127.0.0.1')])
        with mock.patch.object(handoff, 'MAX_NODES', 1):
            self.refuses('too_many_nodes', handoff.pack_nodes, [HOME, SPARE])
        self.refuses('not_encrypted', handoff.unpack_nodes, handoff.pack_nodes([HOME]), PASSWORD)
        for text in ('', '{', '[]', '{"pwbpool":2}', '{"pwbpool":2,"nodes":[]}', '{"pwbpool":2,"nodes":[1],"x":1}',
                     '{"pwbpool":2,"pwbpool":2,"nodes":[1]}', '{"pwbpool":true,"nodes":[1]}', '[' * 100000,
                     '{"pwbpool":2,"nodes":[1],"public":["0"]}'):
            self.refuses('keys_damaged', handoff.unpack_nodes, text.encode())
        self.refuses('unsupported_version', handoff.unpack_nodes, b'{"pwbpool":3,"nodes":[1]}')
        self.refuses('nothing_supported', handoff.unpack_nodes, b'{"pwbpool":2,"nodes":[{"type":"x"}]}')
        sealed = handoff.pack_nodes([HOME], PASSWORD)
        self.refuses('unsupported_version', handoff.unpack_nodes, b'PWBPOOL\x03' + sealed[8:], PASSWORD)
        self.refuses('keys_damaged', handoff.unpack_nodes, sealed[:52], PASSWORD)
        for at in (8, 30, 40, len(sealed) - 1):             # salt, nonce, text and tag
            changed = sealed[:at] + bytes([sealed[at] ^ 1]) + sealed[at + 1:]
            self.refuses('wrong_password', handoff.unpack_nodes, changed, PASSWORD)


class SignedCase(Case):
    def signed(self, contents, version='9.8.7', key=None, **changes):
        key = key or self.key
        public = key.public_key().public_bytes_raw()

        def sign(payload, catalog=False):
            payload = dict(payload, key_id=sha(public))
            text = update_preflight._signed_fields(payload, catalog=catalog)
            return dict(payload, signature=base64.b64encode(key.sign(text)).decode())

        entries = {name: sign(dict(
            product='proxy-workbench', version=version, channel='stable', size=len(content), sha256=sha(content),
            url=f'{PROJECT_URL}/releases/download/v{version}/{name}', min_data_schema=1, max_data_schema=2,
            target_data_schema=2)) for name, content in contents.items()}
        return json.dumps(dict(sign(dict(format=update_preflight.CATALOG, version=version, entries=entries), True),
                               **changes)).encode()

    def setUp(self):
        super().setUp()
        self.key = Ed25519PrivateKey.generate()

    def pin(self):
        self.enterContext(mock.patch.object(update_preflight, '_BUILTIN_PUBLISHER',
                                            self.key.public_key().public_bytes_raw()))


class AuthenticityTests(SignedCase):
    def codes(self, *files):
        return [item.verdict.code for item in handoff.inspect_files(files)]

    def test_only_the_built_in_list_makes_an_installer_official(self):
        self.assertEqual(['unverified'], self.codes(file(SETUP)))
        # A list that travels with the file proves nothing.
        self.assertEqual(['unverified', 'unverified'],
                         self.codes(file(SETUP), file('SHA256SUMS', f'{sha(b"MZ installer")}  {SETUP}\n'.encode())))
        self.official(**{SETUP: b'MZ installer', 'proxy-workbench-gui.exe': b'gui'})
        item, = handoff.inspect_files([file('proxy-workbench setup (1).exe')])
        self.assertEqual((SETUP, 'release', '9.8.7', True),
                         (item.name, item.verdict.code, item.verdict.version, item.public()['verified']))
        self.assertEqual(['altered'], self.codes(file(SETUP, b'MZ trojan')))
        for copy in ('setup (1).exe', 'setup(12).exe', 'setup-1.exe', 'setup copy.exe', 'setup copy 2.exe',
                     'setup 3.exe'):
            self.assertEqual(['altered'], self.codes(file(SETUP.replace('setup.exe', copy), b'MZ trojan')), copy)
        self.assertEqual(['unverified'], self.codes(file(SETUP.replace('9.8.7', '9.8.6'), b'MZ older')))
        # This name is in every release, so other bytes may just be another version.
        self.assertEqual(['unverified'], self.codes(file('proxy-workbench-gui.exe', b'newer')))

    def test_an_altered_installer_is_never_passed_on(self):
        raw = handoff.bundle([], [file(SETUP, b'MZ trojan')])       # this copy does not know the release yet
        self.assertEqual('unverified', handoff.open_bundle(raw).files[0].verdict.code)
        self.official(**{SETUP: b'MZ installer'})
        self.assertEqual(SETUP, self.refuses('file_altered', handoff.bundle, [], [file(SETUP, b'MZ trojan')]))
        self.assertEqual(SETUP, self.refuses('file_altered', handoff.open_bundle, raw))
        self.refuses('file_altered', handoff_page.HandoffPage, [file(SETUP, b'MZ trojan')], host='127.0.0.1')

    def test_a_damaged_list_is_not_used(self):
        self.official(**{SETUP: b'MZ installer'})
        path = self.lists / 'checksums-v9.8.7.txt'
        path.write_text(path.read_text() + 'something else\n')
        self.assertEqual(['unverified'], self.codes(file(SETUP)))

    def test_the_lists_of_the_repository_and_the_pinned_core(self):
        known = handoff._Known()
        archive = known.sums['v1.19.36', 'mihomo-darwin-arm64-v1.19.36.gz']
        self.assertEqual('49ef7ee8877093f645c1c3b233af7846411591fca2c02c95e9626ae558536acb', archive)
        self.assertEqual(('core', True), (known.digests[archive].code, known.digests[archive].verified))
        with mock.patch('proxy_workbench.web.assets.DEMO_DIR', Path(__file__).resolve().parents[3] / 'docs'):
            known = handoff._Known()
        self.assertEqual('3.2.0', known.verdict('x.exe', known.sums['3.2.0', 'proxy-workbench-gui.exe']).version)

    def test_the_signature_of_the_publisher(self):
        catalog = self.signed({SETUP: b'MZ installer'})
        files = file(SETUP), file('updates.json', catalog)
        self.assertEqual(['unverified', 'unverified'], self.codes(*files))      # this build has no publisher
        self.pin()
        self.assertEqual(['signed', 'unverified'], self.codes(*files))
        self.assertEqual(['altered', 'unverified'], self.codes(file(SETUP, b'MZ trojan'), files[1]))
        self.assertEqual('signed', handoff.open_bundle(handoff.bundle([], files)).files[0].verdict.code)
        older = SETUP.replace('9.8.7', '0.0.1')                     # genuine even when it is not an update
        self.assertEqual('signed', self.codes(file(older), file('updates.json', self.signed(
            {older: b'MZ installer'}, version='0.0.1')))[0])
        stranger = self.signed({SETUP: b'MZ trojan'}, key=Ed25519PrivateKey.generate())
        for forged in (stranger, self.signed({SETUP: b'MZ trojan'}, signature='AAAA'),
                       catalog.replace(sha(b'MZ installer').encode(), sha(b'MZ trojan').encode()), b'[]', b'{' * 9000):
            self.assertEqual('unverified', self.codes(file(SETUP, b'MZ trojan'), file('updates.json', forged))[0])

    def test_saving(self):
        self.official(**{SETUP: b'MZ installer'})
        good, other = handoff.inspect_files([file(SETUP), file('tool.exe', b'MZ tool')])
        path = handoff.save(good, self.folder)
        self.assertEqual((self.folder / SETUP, b'MZ installer'), (path, path.read_bytes()))
        self.assertEqual('tool.exe', self.refuses('unverified', handoff.save, other, self.folder))
        self.assertFalse((self.folder / 'tool.exe').exists())
        self.assertEqual(b'MZ tool', handoff.save(other, self.folder, allow_unverified=True).read_bytes())
        before = path.stat()
        self.assertEqual(path, handoff.save(good, self.folder))     # again, after the question about another file
        self.assertEqual((before.st_ino, before.st_mtime_ns), (path.stat().st_ino, path.stat().st_mtime_ns))
        path.write_bytes(b'mine')
        self.refuses('file_exists', handoff.save, good, self.folder)
        self.refuses('file_exists', handoff.save_bundle, b'x', path)
        self.assertEqual(b'mine', path.read_bytes())
        self.refuses('file_unwritable', handoff.save, good, self.folder / 'absent')
        self.assertEqual({'lists', SETUP, 'tool.exe'}, {entry.name for entry in self.folder.iterdir()})
        if os.name == 'posix':
            self.assertEqual(0o600, (self.folder / 'tool.exe').stat().st_mode & 0o777)
            path.unlink()
            (self.folder / 'elsewhere').write_bytes(b'MZ installer')
            path.symlink_to(self.folder / 'elsewhere')
            self.refuses('file_exists', handoff.save, good, self.folder)

    @unittest.skipUnless(sys.platform in ('darwin', 'win32'), 'only macOS and Windows mark downloads')
    def test_the_system_still_checks_a_saved_installer(self):
        path = handoff.save(handoff.inspect_files([file('tool.exe')])[0], self.folder, allow_unverified=True)
        if sys.platform == 'darwin':
            mark = subprocess.check_output(['/usr/bin/xattr', '-p', 'com.apple.quarantine', path])
            self.assertRegex(mark, rb'\A0081;[0-9a-f]{8};Proxy Workbench;\n\Z')
        else:
            self.assertIn('ZoneId=3', Path(f'{path}:Zone.Identifier').read_text())

    @unittest.skipUnless(os.name == 'posix', 'POSIX special files and FIFOs')
    def test_open_bundle_refuses_non_regular_file_without_blocking(self):
        import signal

        self.refuses('file_unreadable', handoff.open_bundle, Path('/dev/null'))
        fifo = self.folder / 'pipe.pwopen'
        os.mkfifo(fifo)

        def _timeout(signum, frame):
            raise TimeoutError('open_bundle blocked on FIFO')

        old = signal.signal(signal.SIGALRM, _timeout)
        signal.alarm(2)
        try:
            self.refuses('file_unreadable', handoff.open_bundle, fifo)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)


class QrTests(Case):
    def test_a_set_of_keys_in_any_order_with_repeats(self):
        data = handoff.pack_nodes([HOME, SPARE], PASSWORD) + random.Random(1).randbytes(2000)
        texts = handoff.qr_chunks(data)
        self.assertTrue(len(texts) > 9 and all(share._choose(len(text))[0] <= 14 for text in texts))
        mixed = texts * 2 + ['https://example.com/', 'WIFI:T:WPA;S:x;;', '']
        random.Random(2).shuffle(mixed)
        self.assertEqual(data, handoff.join_chunks(mixed))
        self.assertEqual(data, handoff.join_chunks('\n'.join(mixed)))                       # pasted as one text
        self.assertEqual(NODES, handoff.unpack_nodes(handoff.join_chunks(handoff.qr_chunks(
            handoff.pack_nodes(NODES)))).nodes)

    def test_every_size(self):
        source = random.Random(3)
        for size in (1, 2, 238, 239, 240, 241, 479, 480, 4096, handoff.MAX_QR):
            for data in (source.randbytes(size), b'a' * size):
                self.assertEqual(data, handoff.join_chunks(handoff.qr_chunks(data)))
        self.refuses('too_large_for_qr', handoff.qr_chunks, b'x' * (handoff.MAX_QR + 1))
        self.refuses('nothing_to_share', handoff.qr_chunks, b'')
        self.assertLess(len(handoff.qr_chunks(b'{"type":"vless"}' * 256)), 2)               # 4 KB of text shrink

    def test_what_is_missing_is_named(self):
        texts = handoff.qr_chunks(random.Random(4).randbytes(1200))
        self.assertEqual('2, 5', self.refuses('chunks_missing', handoff.join_chunks,
                                              [texts[0], texts[2], texts[3], *texts[5:]]))
        self.assertEqual(dict(total=6, have=1, missing=[1, 2, 3, 4, 5], damaged=0),
                         handoff.collect_chunks(texts[-1:]).public())
        self.refuses('no_chunks', handoff.join_chunks, ['https://example.com/'])
        self.refuses('unsupported_version', handoff.join_chunks, ['PWQ2/abc'])

    def test_a_damaged_code_is_ignored_when_a_good_copy_exists(self):
        texts = handoff.qr_chunks(random.Random(5).randbytes(700))
        for at in (6, 22, 24, 30, len(texts[0]) - 1):
            bad = texts[0][:at] + ('0' if texts[0][at] != '0' else '1') + texts[0][at + 1:]
            self.refuses('chunk_damaged', handoff.join_chunks, [bad, *texts[1:]])
            self.assertEqual(700, len(handoff.join_chunks([bad, *texts])))

    def test_two_series_do_not_mix(self):
        first, second = (handoff.qr_chunks(random.Random(seed).randbytes(700)) for seed in (6, 7))
        self.refuses('different_series', handoff.join_chunks, [first[0], *second[1:]])

    def craft(self, body, ident):
        text = base64.urlsafe_b64encode(body).decode().rstrip('=')
        head = f'PWQ1/{ident}/1/1/'
        return f'{head}{zlib.crc32((head + text).encode()):08x}/{text}'

    def test_a_small_code_cannot_fill_the_memory(self):
        bomb = b'0' * (20 << 20)
        code = self.craft(b'z' + zlib.compress(bomb, 9), sha(bomb)[:16])
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        self.refuses('chunk_damaged', handoff.join_chunks, [code])
        self.assertLess(tracemalloc.get_traced_memory()[1], 2 << 20)
        self.refuses('chunk_damaged', handoff.join_chunks, [self.craft(b'rdata', '0' * 16)])
        self.refuses('chunk_damaged', handoff.join_chunks, [self.craft(b'zdata', sha(b'data')[:16])])
        self.assertEqual(b'data', handoff.join_chunks([self.craft(b'rdata', sha(b'data')[:16])]))


class MirrorTests(SignedCase):
    def places(self):
        return handoff.mirrors('9.8.7', gitlab='https://gitlab.example/group/copy/', archive='pwb-9.8.7',
                               own='https://files.example/secret-folder', ipfs=('https://gate.example', 'b' + 'a' * 58))

    def run_download(self, answers, name=SETUP, places=None, **options):
        asked = []

        async def fetch(url):
            asked.append(url)
            answer = answers.get(url, answers.get(urlsplit(url).hostname, OSError('no route to ' + url)))
            if isinstance(answer, Exception):
                raise answer
            return answer

        try:
            return asyncio.run(handoff.download(name, places or self.places(), fetch, **options)), asked
        except UnblockError as exc:
            self.assertNotIn('secret-folder', f'{exc!r} {exc.detail}')
            return (exc.code, exc.detail), asked

    def test_addresses(self):
        places = self.places()
        self.assertEqual([
            'https://github.com/DavidVoitenko/proxy-workbench/releases/download/v9.8.7/a%2Bb.exe',
            'https://gitlab.example/group/copy/-/releases/v9.8.7/downloads/a%2Bb.exe',
            'https://archive.org/download/pwb-9.8.7/a%2Bb.exe', 'https://files.example/secret-folder/a%2Bb.exe',
            'https://gate.example/ipfs/b' + 'a' * 58 + '/a%2Bb.exe'], [place.url('a+b.exe') for place in places])
        self.assertNotIn('secret-folder', repr(places))
        self.assertEqual(['github'], [place.id for place in handoff.mirrors()])         # no other copy is promised
        for wrong in ('http://a.example/', 'ftp://a.example/', 'https://u:p@a.example/', 'https://a.example/?k=1',
                      'https://a.example/../x', 'https:///x', 'https://a.example:99999/', 'https://a b/', ''):
            self.refuses('invalid_url', handoff.mirrors, own=wrong)
            self.refuses('invalid_url', handoff.mirrors, gitlab=wrong)
        self.refuses('invalid_mirror', handoff.mirrors, archive='a/../b')
        self.refuses('invalid_mirror', handoff.mirrors, ipfs=('https://gate.example', '../x'))
        self.refuses('invalid_release', handoff.mirrors, '9.8/../7')
        self.refuses('no_mirrors', handoff.mirrors, github=False)

    def test_the_first_place_with_the_right_bytes_wins(self):
        self.official(**{SETUP: b'MZ installer'})
        found, asked = self.run_download({
            'github.com': UnblockError('source_timeout'), 'gitlab.example': b'MZ trojan',
            'archive.org': b'\n<html>blocked</html>', 'files.example': b'MZ installer',
            'gate.example': b'MZ installer'})
        self.assertEqual(('own-1', b'MZ installer', 'release'),
                         (found.mirror, found.item.read(), found.item.verdict.code))
        self.assertEqual({'github': 'source_timeout', 'gitlab': 'altered', 'archive': 'wrong_answer'}, found.failures)
        self.assertEqual(4, len(asked))
        self.assertEqual(b'MZ installer', handoff.save(found.item, self.folder).read_bytes())

    def test_no_place_has_it(self):
        self.official(**{SETUP: b'MZ installer'})
        (code, detail), _ = self.run_download({'github.com': b'', 'gitlab.example': 'text',
                                               'gate.example': b'MZ trojan'})
        self.assertEqual(('mirrors_failed', 'github: wrong_answer, gitlab: wrong_answer, archive: unreachable, '
                                            'own-1: unreachable, ipfs: altered'), (code, detail))

    def test_without_a_trusted_sum_nothing_is_downloaded(self):
        everywhere = dict.fromkeys(('github.com', 'gitlab.example', 'archive.org', 'files.example', 'gate.example'),
                                   b'MZ installer')
        result, asked = self.run_download(everywhere)
        self.assertEqual(('unverified', SETUP), result)
        self.assertEqual({'updates.json'}, {url.rpartition('/')[2] for url in asked})
        self.official('9.8.6', **{SETUP: b'MZ installer'})          # the list of another release
        self.assertEqual('unverified', self.run_download(everywhere)[0][0])

    def test_a_signed_catalog_from_any_place(self):
        self.pin()
        base = [place.url('updates.json') for place in self.places()]
        answers = {base[0]: b'not json', base[1]: self.signed({SETUP: b'MZ trojan'}, key=Ed25519PrivateKey.generate()),
                   base[2]: self.signed({SETUP: b'MZ installer'}), 'files.example': b'MZ installer'}
        found, asked = self.run_download(answers)
        self.assertEqual(('signed', '9.8.7', 'own-1'),
                         (found.item.verdict.code, found.item.verdict.version, found.mirror))
        self.assertEqual(base[:3], asked[:3])
        old = {base[0]: self.signed({SETUP.replace('9.8.7', '9.8.6'): b'MZ old'}, version='9.8.6')}
        self.assertEqual('unverified', self.run_download(old)[0][0])        # genuine, but another release

    def test_the_release_of_this_copy_is_checked_with_the_list_on_github(self):
        self.enterContext(mock.patch('proxy_workbench.base.branding.PRODUCT_VERSION', '9.8.7'))
        sums, *others = [place.url('SHA256SUMS') for place in self.places()]
        for name in (SETUP, 'proxy-workbench-9.8.7-macos-arm64.dmg', 'workbench-vpn-9.8.7-android-arm64.apk'):
            text = f'{sha(b"other")}  another-9.8.7.zip\n{sha(b"MZ installer")}  {name}\n'.encode()
            found, asked = self.run_download({sums: text, 'github.com': b'MZ installer'}, name=name)
            self.assertEqual(('github', b'MZ installer', 'listed'),
                             (found.mirror, found.item.read(), found.item.verdict.code))
            self.assertEqual([sums, self.places()[0].url(name)], asked[-2:])
        # The page for a phone says that the file is official, because this copy has checked it.
        path = handoff.save(found.item, self.folder)
        self.assertEqual([], handoff_page.HandoffPage([path], host='127.0.0.1').warnings)
        path.write_bytes(b'MZ trojan')
        self.refuses('file_altered', handoff_page.HandoffPage, [path], host='127.0.0.1')

    def test_the_list_of_a_mirror_or_of_another_release_proves_nothing(self):
        sums, *others = [place.url('SHA256SUMS') for place in self.places()]
        good = f'{sha(b"MZ installer")}  {SETUP}\n'.encode()
        everywhere = dict.fromkeys((sums, *others), good)
        result, asked = self.run_download(everywhere)               # This copy is of another version.
        self.assertEqual((('unverified', SETUP), False), (result, sums in asked))
        self.enterContext(mock.patch('proxy_workbench.base.branding.PRODUCT_VERSION', '9.8.7'))
        for answer in (OSError('blocked'), b'<html>blocked</html>', b'', good.replace(b'.exe', b'.msi'),
                       good + b'x' * (64 << 10), sha(b'MZ installer').encode()):
            result, asked = self.run_download({**everywhere, sums: answer})
            self.assertEqual(('unverified', SETUP), result)
            self.assertFalse({*asked} & {*others}, answer[:20] if isinstance(answer, bytes) else answer)
        forged = handoff.Mirror('github', '9.8.7', 'https://files.example/')
        self.assertEqual('unverified', self.run_download({'files.example': good}, places=(forged,))[0][0])
        (code, detail), _ = self.run_download({sums: good, 'github.com': b'MZ trojan'}, places=self.places()[:1])
        self.assertEqual(('mirrors_failed', 'github: altered'), (code, detail))

    def test_a_sum_the_person_brought(self):
        found, asked = self.run_download({'github.com': b'MZ installer'}, sha256=sha(b'MZ installer').upper())
        self.assertEqual(('given', False, 1), (found.item.verdict.code, found.item.verdict.verified, len(asked)))
        self.official(**{SETUP: b'MZ installer'})
        self.assertEqual(('wrong_checksum', SETUP), self.run_download({}, sha256=sha(b'MZ trojan'))[0])
        self.assertEqual('invalid_checksum', self.run_download({}, sha256='12')[0][0])
        self.assertEqual('invalid_file_name', self.run_download({}, name='../x')[0][0])

    def test_a_plain_function_and_a_cancelled_download(self):
        self.official(**{SETUP: b'MZ installer'})
        self.assertEqual('github', asyncio.run(handoff.download(
            SETUP, self.places(), lambda url: b'MZ installer')).mirror)

        async def scenario():
            asked, started = [], asyncio.Event()

            async def fetch(url):
                asked.append(url)
                started.set()
                await asyncio.Event().wait()

            task = asyncio.create_task(handoff.download(SETUP, self.places(), fetch))
            await asyncio.wait_for(started.wait(), 5)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            return asked

        self.assertEqual(1, len(asyncio.run(scenario())))           # the next mirror is not tried


class PageTests(Case):
    RETRY = 'f' * 32

    def page(self, *files, **options):
        page = handoff_page.HandoffPage(files, **{'host': '127.0.0.1', **options}).start()
        self.addCleanup(page.close)
        return page

    @contextlib.contextmanager
    def ask(self, page, method, path, body=None, headers=None):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        parts = urlsplit(page.address)
        client = http.client.HTTPSConnection(parts.hostname, parts.port, timeout=5, context=context)
        with contextlib.closing(client):
            sent = {'Content-Type': 'application/json', **(headers or {})} if body is not None else headers or {}
            client.request(method, path, json.dumps(body) if body is not None else None, sent)
            with contextlib.closing(client.getresponse()) as answer:    # it owns the connection from here
                yield answer

    def call(self, page, *args, running=0, **options):
        with self.ask(page, *args, **options) as answer:
            found = answer.status, answer.headers, answer.read()
        # The page counts a download a moment after its last byte has left.
        self.until(lambda: page.status()['downloading'] <= running)
        return found

    def until(self, ready):
        deadline = time.monotonic() + 5
        while not ready():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.01)

    def open(self, page, code=None, retry=RETRY, running=0):
        status, _, body = self.call(page, 'POST', '/open', {'code': code or page.code, 'retry': retry},
                                    running=running)
        return status, json.loads(body)

    def assertClosed(self, page, state):
        self.assertTrue(page.wait(5))
        self.assertEqual(state, page.status()['state'])
        with self.assertRaises(OSError):
            self.call(page, 'GET', '/')

    def test_a_whole_delivery(self):
        content = random.Random(8).randbytes(300_000)
        path = self.folder / 'workbench-vpn.apk'
        path.write_bytes(content)
        keys = file('pool.pwb', handoff.pack_nodes(NODES, PASSWORD))
        page = self.page(path, keys)
        self.assertEqual(['unverified_file'], page.warnings)
        self.assertTrue(page.qr_svg().startswith('<svg'))
        for address in ('/', '/page.js', '/page.css'):
            status, headers, body = self.call(page, 'GET', address)
            self.assertEqual((200, 'no-store'), (status, headers['Cache-Control']))
            self.assertNotIn(page.code.encode(), body)
        status, answer = self.open(page, page.code.lower().replace('-', ' '))
        self.assertEqual((200, False), (status, answer['last']))
        apk, pool = answer['files']
        self.assertEqual(('android', 'unverified', False, 300_000, sha(content), 'keys'),
                         (apk['system'], apk['status'], apk['verified'], apk['size'], apk['sha256'], pool['system']))
        status, headers, body = self.call(page, 'GET', apk['url'])
        self.assertEqual((200, content), (status, body))
        self.assertEqual(('application/vnd.android.package-archive', 'attachment; filename="workbench-vpn.apk"'),
                         (headers['Content-Type'], headers['Content-Disposition']))
        self.assertEqual('opened', page.status()['state'])          # the keys have not left yet
        self.assertEqual(NODES, handoff.unpack_nodes(self.call(page, 'GET', pool['url'])[2], PASSWORD).nodes)
        self.assertLessEqual(page.status()['seconds'], share_page.GRACE)
        for secret in (page.code, answer['token'], *SECRETS):
            self.assertNotIn(secret, json.dumps(page.status(), ensure_ascii=False) + repr(page))
        self.assertEqual(200, self.call(page, 'POST', '/done', {'token': answer['token']})[0])
        self.assertClosed(page, 'delivered')
        self.assertNotIn(answer['token'], repr([vars(guest) for guest in page._guests]))
        self.assertEqual(([], ''), (page._files, page._code))
        self.assertEqual([dict(device='127.0.0.1', files=2, done=True)], page.status()['guests'])

    def test_keys_for_a_phone_without_a_file(self):
        page = self.page(export=share.export([HOME], 'happ'))
        answer = self.open(page)[1]
        self.assertEqual((1, 'Happ'), (len(answer['links']), answer['client']))
        self.assertIn(UUID, answer['links'][0])
        self.call(page, 'POST', '/done', {'token': answer['token']})
        self.assertClosed(page, 'delivered')

    def test_a_broken_download_continues(self):
        content = random.Random(9).randbytes(200_000)
        page = self.page(file('a.apk', content))
        url = self.open(page)[1]['files'][0]['url']
        status, headers, body = self.call(page, 'HEAD', url)
        self.assertEqual((200, '200000', b'', 'bytes'),
                         (status, headers['Content-Length'], body, headers['Accept-Ranges']))
        tag = headers['ETag']
        first = self.call(page, 'GET', url, headers={'Range': 'bytes=0-99999'})
        rest = self.call(page, 'GET', url, headers={'Range': 'bytes=100000-', 'If-Range': tag})
        self.assertEqual((206, 'bytes 0-99999/200000', 206, 'bytes 100000-199999/200000'),
                         (first[0], first[1]['Content-Range'], rest[0], rest[1]['Content-Range']))
        self.assertEqual(content, first[2] + rest[2])
        self.assertEqual((200, content), self.call(
            page, 'GET', url, headers={'Range': 'bytes=5-', 'If-Range': '"another"'})[::2])
        for wrong in ('bytes=200000-', 'bytes=9-3'):
            self.assertEqual((416, b''), self.call(page, 'GET', url, headers={'Range': wrong})[::2])
        self.assertEqual(content[-1:], self.call(page, 'GET', url, headers={'Range': 'bytes=199999-999999'})[2])

    def test_each_file_leaves_a_limited_number_of_times(self):
        page = self.page(file('a.apk'), file('b.exe'))
        first = self.open(page)[1]['files'][0]['url']
        self.assertEqual([200] * 4 + [429], [self.call(page, 'GET', first)[0] for _ in range(5)])
        page.close()
        self.assertEqual('closed', page.status()['state'])          # one of two files is not a delivery
        page = self.page(file('a.apk'), file('b.exe'))
        for entry in self.open(page)[1]['files']:
            self.assertEqual(200, self.call(page, 'GET', entry['url'])[0])
        page.close()
        self.assertEqual('delivered', page.status()['state'])
        self.refuses('too_many_files', handoff_page.HandoffPage, [file(f'{n}.bin') for n in range(9)])

    def test_the_number_of_people(self):
        page = self.page(file('a.apk'), people=2)
        first = self.open(page)[1]
        self.assertEqual(first, self.open(page)[1])                 # a reload is not another person
        second = self.open(page, retry='0' * 32)[1]
        self.assertNotEqual(first['token'], second['token'])
        self.assertEqual({'code': 'limit_reached'}, self.open(page, retry='1' * 32)[1])
        self.call(page, 'GET', first['files'][0]['url'])
        self.assertGreater(page.status()['seconds'], share_page.GRACE)      # the second person is not finished
        self.call(page, 'GET', second['files'][0]['url'])
        self.assertLessEqual(page.status()['seconds'], share_page.GRACE)
        for people in (0, 21, True, '1'):
            self.refuses('invalid_limit', handoff_page.HandoffPage, [file('a.apk')], people=people)

    def test_nothing_without_the_code(self):
        page = self.page(file('a.apk'))
        self.assertEqual(404, self.call(page, 'GET', '/f/x/0/a.apk')[0])
        for _ in range(5):
            self.assertEqual((403, {'code': 'wrong_code'}), self.open(page, 'AAAAA-AAAAA'))
        self.assertEqual((403, {'code': 'too_many_attempts'}), self.open(page))
        token = page._open(page.code, self.RETRY, '192.0.2.9')['token']     # another device is not blocked
        for path in (f'/f/{token}/0/a.apk', '/f//0/a', f'/f/{token}/9/a', f'/f/{token}/0', f'/s/{token}'):
            self.assertEqual(404, self.call(page, 'GET', path)[0], path)    # and this one gets nothing with its link
        self.assertEqual(403, self.call(page, 'POST', '/done', {'token': token})[0])
        self.assertEqual(421, self.call(page, 'GET', '/', headers={'Host': 'evil.example'})[0])
        self.assertEqual(421, self.call(page, 'POST', '/open', {'code': page.code, 'retry': self.RETRY},
                                        {'Origin': 'https://evil.example'})[0])

    def test_a_file_that_changed_is_not_given(self):
        path = self.folder / 'a.apk'
        path.write_bytes(b'checked')
        page = self.page(path)
        url = self.open(page)[1]['files'][0]['url']
        path.write_bytes(b'another file')
        self.assertEqual((410, b''), self.call(page, 'GET', url)[::2])
        self.assertEqual(0, page.status()['guests'][0]['files'])

    def test_a_browser_agrees_to_continue(self):
        """Chrome keeps a strong ETag and Firefox resumes only when the answer is HTTP/1.1."""
        page = self.page(file('a.apk', bytes(100_000)))
        url = self.open(page)[1]['files'][0]['url']
        for headers in ({}, {'Range': 'bytes=5-'}):
            with self.ask(page, 'GET', url, headers=headers) as answer:
                self.assertEqual((11, 'close', 'bytes'), (
                    answer.version, answer.headers['Connection'], answer.headers['Accept-Ranges']))
                self.assertRegex(answer.headers['ETag'], r'\A"[0-9a-f]{64}"\Z')

    def test_a_part_of_a_file_is_not_a_delivery(self):
        content = random.Random(10).randbytes(200_000)
        page = self.page(file('a.apk', content))
        url = self.open(page)[1]['files'][0]['url']
        self.call(page, 'GET', url, headers={'Range': 'bytes=150000-'})     # Chrome may ask for the end first
        self.call(page, 'GET', url, headers={'Range': 'bytes=0-99999'})
        self.assertEqual(0, page.status()['guests'][0]['files'])
        self.assertGreater(page.status()['seconds'], share_page.GRACE)
        self.call(page, 'GET', url, headers={'Range': 'bytes=100000-149999'})
        self.assertEqual(1, page.status()['guests'][0]['files'])
        self.assertLessEqual(page.status()['seconds'], share_page.GRACE)
        page = self.page(file('a.apk', content))
        self.call(page, 'GET', self.open(page)[1]['files'][0]['url'], headers={'Range': 'bytes=199999-'})
        page.close()
        self.assertEqual('closed', page.status()['state'])

    def test_what_makes_a_whole_file(self):
        for parts, joined in (([(0, 9, 9)], [(0, 9, 9)]), ([(0, 8, 9)], [(0, 8, 9)]), ([], []),
                              ([(5, 9, 9), (0, 5, 5)], [(0, 9, 9)]), ([(5, 9, 9), (0, 4, 4)], [(0, 4, 4), (5, 9, 9)]),
                              ([(0, 4, 6), (5, 9, 9)], [(0, 9, 9)]),    # the phone has a part of the broken block
                              ([(0, 4, 6), (7, 9, 9)], [(0, 4, 6), (7, 9, 9)]), ([(0, 4, 9), (4, 6, 9)], [(0, 6, 9)]),
                              ([(0, 9, 9), (2, 3, 3)], [(0, 9, 9)])):
            self.assertEqual(joined, handoff_page._joined(parts), parts)

    def interrupt(self, page, url, start):
        with self.ask(page, 'GET', url, headers={'Range': f'bytes={start}-'}) as answer:
            self.assertEqual(206 if start else 200, answer.status)
            answer.read(1000)
        self.until(lambda: not page.status()['downloading'])

    def test_a_weak_signal_does_not_use_up_the_limit(self):
        now, content = [1000.0], bytes(24 << 20)
        page = self.page(file('a.apk', content), clock=lambda: now[0], minutes=1, people=2)
        url = self.open(page)[1]['files'][0]['url']
        for attempt in range(8):                    # a whole file is reserved each time, little of it leaves
            self.interrupt(page, url, attempt * 1000)
        self.assertEqual(0, page.status()['guests'][0]['files'])
        now[0] = page._deadline - 1
        self.interrupt(page, url, 8000)
        now[0] += 2
        self.assertEqual({'code': 'expired'}, self.open(page, retry='0' * 32)[1])       # nobody new after the end
        self.assertFalse(page.wait(.2))
        status, _, rest = self.call(page, 'GET', url, headers={'Range': 'bytes=9000-'})
        self.assertEqual((206, len(content) - 9000), (status, len(rest)))
        self.assertEqual(1, page.status()['guests'][0]['files'])
        now[0] += share_page.HOLD
        self.assertClosed(page, 'delivered')
        now[0] = 1000.0
        page = self.page(file('a.apk', content), clock=lambda: now[0], minutes=1)
        url = self.open(page)[1]['files'][0]['url']
        now[0] = page._deadline - 1
        self.interrupt(page, url, 0)
        now[0] += handoff_page.LONGEST              # and the time to continue has an end
        self.assertClosed(page, 'expired')

    def test_a_finished_page_does_not_wait_for_a_broken_download(self):
        now = [1000.0]
        page = self.page(file('a.apk', bytes(24 << 20)), clock=lambda: now[0])
        url = self.open(page)[1]['files'][0]['url']
        self.interrupt(page, url, 0)                # browsers also ask twice and drop one
        self.assertEqual(200, self.call(page, 'GET', url)[0])
        now[0] += share_page.GRACE
        self.assertClosed(page, 'delivered')
        page = self.page(file('a.apk', bytes(24 << 20)), clock=lambda: now[0])
        answer = self.open(page)[1]
        with self.ask(page, 'GET', answer['files'][0]['url']) as download:
            download.read(1000)
            self.call(page, 'POST', '/done', {'token': answer['token']}, running=1)
        self.assertClosed(page, 'delivered')        # the person said that this is all

    def test_a_file_that_changes_on_the_way_never_becomes_whole(self):
        path = self.folder / 'a.apk'
        path.write_bytes(bytes(24 << 20))
        page = self.page(path)
        with self.ask(page, 'GET', self.open(page)[1]['files'][0]['url']) as answer:
            answer.read(1000)
            with path.open('r+b') as stream:
                stream.seek(20 << 20)
                stream.write(b'other')
            os.utime(path, ns=(1, 1))
            with self.assertRaises((http.client.IncompleteRead, OSError)):
                answer.read()
        self.until(lambda: not page.status()['downloading'])
        self.assertEqual(0, page.status()['guests'][0]['files'])

    def test_a_phone_may_think_before_it_saves(self):
        page = self.page(file('a.apk', bytes(24 << 20)))
        with self.ask(page, 'GET', self.open(page)[1]['files'][0]['url']) as answer:
            answer.read(1000)                       # then the question "Download this file?" is on the screen
            self.until(lambda: page.status()['downloading'])
            self.assertEqual([handoff_page._STALL], [stream.gettimeout() for stream in page._server._streams])
        self.assertGreaterEqual(handoff_page._STALL, 60)

    def test_time_is_over_for_new_requests_but_a_running_download_ends(self):
        now, content = [1000.0], bytes(24 << 20)
        page = self.page(file('a.apk', content), clock=lambda: now[0], minutes=1)
        url = self.open(page)[1]['files'][0]['url']
        with self.ask(page, 'GET', url) as answer:
            begin = answer.read(1000)
            now[0] += share_page.HOLD + 1
            self.assertFalse(page.wait(.2))
            self.assertEqual(('opened', 1), (page.status()['state'], page.status()['downloading']))
            self.assertEqual(404, self.call(page, 'GET', url, running=1)[0])
            self.assertEqual({'code': 'expired'}, self.open(page, running=1)[1])
            self.assertEqual(content, begin + answer.read())
        self.assertClosed(page, 'delivered')

    def test_closing_cuts_a_running_download(self):
        page = self.page(file('a.apk', bytes(24 << 20)))
        with self.ask(page, 'GET', self.open(page)[1]['files'][0]['url']) as answer:
            answer.read(1000)
            page.close()
            with self.assertRaises((http.client.IncompleteRead, OSError)):
                answer.read()
        self.assertClosed(page, 'closed')

    def test_nobody_came(self):
        now = [1000.0]
        page = self.page(file('a.apk'), clock=lambda: now[0], minutes=1)
        now[0] += 60
        self.assertClosed(page, 'expired')

    def test_a_public_network_needs_a_decision(self):
        def look(*_):
            return dict(kind='public', reasons=['open_wifi', 'large_network'])

        page = handoff_page.HandoffPage([file('a.pwopen')], host='127.0.0.1', look=look)
        self.assertEqual(['public_network'], page.warnings)
        self.assertEqual('open_wifi, large_network', self.refuses('public_network', page.start))
        self.assertIsNone(page._server)
        page = self.page(file('a.pwopen'), look=look, accept_public=True)
        self.assertEqual(('waiting', ['public_network']), (page.status()['state'], page.status()['warnings']))
        unknown = handoff_page.HandoffPage([file('a')], look=lambda *_: dict(kind='unknown', reasons=[]),
                                           host='192.168.1.5', network='192.168.1.0/24')
        self.assertEqual(['network_unknown', 'unverified_file'], unknown.warnings)  # never "safe" without a reason
        self.refuses('not_a_home_address', handoff_page.HandoffPage, [file('a')], host='8.8.8.8', network='8.8.8.0/24')

    def test_the_network_of_a_named_address_is_checked_too(self):
        """The interface passes a row of `networks()` back. An open Wi-Fi must still stop the page."""
        rows = [dict(host=f'192.168.{n}.5', name=f'wlan{n}', network=f'192.168.{n}.0/24') for n in (1, 2)]
        asked = []

        def look(*args):
            asked.append(args)
            return handoff_page.network_state(*args, signal=lambda address, interface: interface and 'open_wifi')

        with mock.patch.object(share_page, 'addresses', lambda: [dict(row) for row in rows]):
            for place in ({}, dict(host='192.168.2.5'), dict(host='192.168.2.5', network='192.168.2.0/24')):
                page = handoff_page.HandoffPage([file('a.pwb')], look=look, **place)
                self.refuses('public_network', page.start)
        self.assertEqual([('192.168.1.5', '192.168.1.0/24', 'wlan1')]
                         + [('192.168.2.5', '192.168.2.0/24', 'wlan2')] * 2, asked)

    def test_every_file_of_unknown_origin_is_named(self):
        def warnings(*names):
            return handoff_page.HandoffPage([file(name) for name in names], host='127.0.0.1').warnings

        for name in ('a.apk', 'workbench-9.8.7.whl', 'install.sh', 'source.tar.gz', 'x.scr'):
            self.assertEqual(['unverified_file'], warnings(name), name)
        self.assertEqual([], warnings('pool.pwb', 'all.pwopen', 'SHA256SUMS-macos-arm64', 'a.exe.sha256',
                                      'updates.json'))

    @unittest.skipUnless(shutil.which('node'), 'needs Node.js')
    def test_the_script_in_the_browser(self):
        files = [dict(name=name, url='/f/t/' + name, sha256=name[0] * 64, size=2048, verified=verified, version='9.8.7',
                      status='release' if verified else 'unverified', system=handoff_page.system_of(name))
                 for name, verified in (('app.apk', True), ('setup.exe', False), ('disk.dmg', True),
                                        ('pool.pwb', False), ('all.pwopen', False))]
        answer = dict(title='W', client=None, token='t', last=False, files=files, links=[], deeplink=None, install=[])
        cases = [dict(agent=agent, language=language, answer=dict(answer, links=keys)) for agent, language, keys in (
            ('Mozilla/5.0 (Linux; Android 14; Pixel 8)', 'ru-RU', []), ('Mozilla/5.0 (Windows NT 10.0)', 'ru-RU', []),
            ('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0)', 'en-US', ['vless://a', 'vless://b']), ('Unknown', 'de', []))]
        cases.append(dict(cases[0], answer=dict(answer, files=[dict(files[0], name='x.bin', system='other')])))
        source = 'const [cases, dom, page, end] = %s;%s' % (json.dumps(
            [cases, DOM, handoff_page._ASSETS['/page.js'][1].decode(), DOM_END]), RUN)
        done = subprocess.run([shutil.which('node'), '-'], input=source, capture_output=True, text=True, timeout=30,
                              encoding='utf-8')
        self.assertEqual('', done.stderr)
        phone, windows, iphone, other, single = json.loads(done.stdout)
        self.assertEqual(('W', [False, False], [True, False]), (phone['title'], phone['open'], single['open']))
        self.assertEqual([['/open', {'code': 'AB12', 'retry': phone['retry']}]], phone['calls'])
        self.assertRegex(phone['retry'], r'\A[0-9a-f]{32}\Z')
        self.assertEqual(['', '/'], phone['replaced'][1:])          # the code leaves the address bar
        self.assertEqual((['/f/t/app.apk'], ['/f/t/setup.exe']), (phone['main'], windows['main']))
        # The keys this device can open come first, the rest is under "other files".
        self.assertEqual(['/f/t/pool.pwb', '/f/t/all.pwopen'], [phone['hrefs'][1], windows['hrefs'][1]])
        for text in ('Android спросит', 'Совпадает с официальным выпуском 9.8.7', 'Никто не подтвердил',
                     'Пароль спросите лично'):
            self.assertIn(text, phone['text'])
        self.assertEqual([], iphone['main'])
        self.assertIn('only from the App Store', iphone['text'])
        self.assertIn('vless://a\nvless://b', iphone['text'])
        self.assertNotIn('Ask for the password', iphone['text'])
        self.assertIn('/f/t/app.apk', iphone['hrefs'])              # still there for somebody else
        self.assertEqual(([], 5), (other['main'], len(other['hrefs'])))


class NetworkTests(unittest.TestCase):
    def state(self, network, signal=None, address='192.168.1.5'):
        found = handoff_page.network_state(address, network, 'en0', signal=lambda *_: signal)
        return found['kind'], found['reasons']

    def test_what_is_said_about_a_network(self):
        self.assertEqual(('unknown', []), self.state('192.168.1.0/24'))
        self.assertEqual(('unknown', []), self.state('192.168.4.0/22', address='192.168.4.9'))
        self.assertEqual(('public', ['large_network']), self.state('10.4.0.0/21', address='10.4.0.9'))
        self.assertEqual(('public', ['open_wifi', 'large_network']), self.state('10.4.0.0/16', 'open_wifi', '10.4.0.9'))
        self.assertEqual(('hotspot', []), self.state('172.20.10.0/28', address='172.20.10.2'))
        self.assertEqual(('public', ['open_wifi']), self.state('172.20.10.0/28', 'open_wifi', '172.20.10.2'))
        self.assertEqual(('local', []), self.state('127.0.0.0/24', address='127.0.0.1'))

    def test_linux(self):
        for text, wanted in (('*:\n:WPA2\n', 'open_wifi'), (' :\n*:WPA2 802.1X\n', 'managed_network'),
                             (':\n*:WPA2 WPA3\n', None), ('*:OWE\n', 'open_wifi'), (':\n', None), ('', None),
                             (None, None)):
            with mock.patch.object(handoff_page, '_run', return_value=text) as run, \
                    mock.patch('shutil.which', return_value='/usr/bin/nmcli'):
                self.assertEqual(wanted, handoff_page._wifi_linux('wlan0'), text)
            self.assertEqual(['--rescan', 'no'], run.call_args.args[0][-2:])        # reading must not scan
        with mock.patch('shutil.which', return_value=None):
            self.assertIsNone(handoff_page._wifi_linux('wlan0'))

    def test_windows(self):
        # An adapter without a category, such as the hotspot of this computer, prints nothing.
        for text, wanted in (('Public\r\n', 'marked_public'), ('Private\r\n', None), ('\r\n', None), ('', None),
                             ('DomainAuthenticated\r\n', None), (None, None)):
            with mock.patch.object(handoff_page, '_run', return_value=text) as run:
                self.assertEqual(wanted, handoff_page._category_windows('192.168.1.5'))
        self.assertIn("-IPAddress '192.168.1.5'", run.call_args.args[0][-1])
        self.assertNotIn('[int]', run.call_args.args[0][-1])        # [int]$null is 0, the number of "Public"
        with self.assertRaises(ValueError):
            handoff_page._category_windows("1'; calc")

    def test_macos(self):
        reader = mock.Mock(client=1)
        for value, wanted in ((0, 'open_wifi'), (14, 'open_wifi'), (4, None), (11, None), (9, 'managed_network'),
                              (6, 'managed_network'), (2 ** 63 - 1, None)):
            reader._send.side_effect = [1, True, value]
            with mock.patch('proxy_workbench.network.trusted.networks_macos._Reader', return_value=reader):
                self.assertEqual(wanted, handoff_page._wifi_macos('en0'))
        with mock.patch('proxy_workbench.network.trusted.networks_macos._Reader', side_effect=OSError):
            self.assertIsNone(handoff_page._wifi_macos('en0'))

    def test_a_missing_or_failing_tool_is_not_an_answer(self):
        self.assertIsNone(handoff_page._run(['/nonexistent/tool']))
        self.assertEqual('ok', handoff_page._run([sys.executable, '-c', 'print("ok")']).strip())

    def test_the_code_that_joins_a_hotspot(self):
        self.assertEqual(r'WIFI:T:WPA;S:a\;b\\c;P:12\:34\,56\"78;;', handoff_page.wifi_qr('a;b\\c', '12:34,56"78'))
        self.assertEqual('WIFI:T:nopass;S:Cafe;;', handoff_page.wifi_qr('Cafe'))
        for name, password in (('', '12345678'), ('я' * 17, '12345678'), ('a', 'short'), ('a', 'x' * 64),
                               ('a\n', None)):
            with self.assertRaisesRegex(UnblockError, 'invalid_wifi'):
                handoff_page.wifi_qr(name, password)

    def test_whom_a_file_is_for(self):
        names = {'workbench-vpn-3.3.3-android-arm64.apk': 'android', 'proxy-workbench-3.3.3-macos-arm64.dmg': 'macos',
                 'proxy-workbench-3.3.3-windows-x64-portable.zip': 'windows', 'proxy-workbench-gui.exe': 'windows',
                 'proxy-workbench-3.3.3-linux-x86_64.AppImage': 'linux', 'mihomo-darwin-arm64-v1.19.35.gz': 'macos',
                 'keys.pwopen': 'keys', 'pool.pwb': 'keys', 'links.txt': 'keys', 'SHA256SUMS-macos-arm64': 'other',
                 'proxy-workbench-gui.exe.sha256': 'other', 'updates.json': 'other', 'x.bin': 'other',
                 'proxy-workbench-3.3.3-windows-x64.manifest.json': 'other'}
        self.assertEqual(names, {name: handoff_page.system_of(name) for name in names})


DOM = r"""
const made = [], calls = [], replaced = [], store = {}, byId = {};
class El { constructor(tag, id) { Object.assign(this, {tag, id, children: [], hidden: true, textContent: '', value: '',
  className: ''}); made.push(this); }
  append(...items) { this.children.push(...items); } replaceChildren() { this.children = []; }
  addEventListener() {} }
const document = {documentElement: {}, getElementById: id => byId[id] ||= new El('div', id),
  createElement: tag => new El(tag)};
const sessionStorage = {getItem: key => store[key] ?? null, setItem: (key, value) => { store[key] = value; }};
const navigator = {language: one.language, userAgent: one.agent, maxTouchPoints: 5};
const location = {hash: '#AB12', pathname: '/'}, history = {replaceState: (...items) => replaced.push(...items)};
const fetch = async (path, options) => { calls.push([path, JSON.parse(options.body)]);
  return {ok: true, json: async () => one.answer}; };
"""
DOM_END = r"""
const walk = item => [item, ...item.children.flatMap(walk)], shown = walk(byId.result);
JSON.stringify({calls, replaced, retry: store.retry, hrefs: shown.map(item => item.href).filter(Boolean),
  title: byId.title.textContent, open: shown.filter(item => item.tag === 'details').map(item => !!item.open),
  main: shown.filter(item => /\bmain\b/.test(item.className) && item.href).map(item => item.href),
  text: shown.map(item => item.textContent).join('\n')});
"""
RUN = r"""
const vm = require('vm'), out = [];
(async () => {
  for (const one of cases) {
    const context = vm.createContext({one, crypto: globalThis.crypto});
    vm.runInContext(dom + page, context);
    await new Promise(done => setTimeout(done, 20));
    out.push(JSON.parse(vm.runInContext(end, context)));
  }
  process.stdout.write(JSON.stringify(out));
})();
"""
