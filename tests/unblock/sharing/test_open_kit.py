"""One place for a file from a USB stick: the file of the project and the travel kit. Real, whole, fresh, and for which systems."""
from __future__ import annotations

import asyncio
import errno
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.delivery import fallback_sources, offline_pack as pack, release_provenance as origin, rollout, spare_note
from proxy_workbench.desktop.updates import self_install as install, self_update
from proxy_workbench.unblock.nodes import signed_list
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import files as service_files
from proxy_workbench.unblock.sharing import handoff, open_kit, trip_kit
from tests.delivery.test_sign_update import VERSION as NEWER, dmg, pe
from tests.support.offline_guard import offline_network
from tests.unblock.service import test_unblock_service as service_base

NOW = 1_800_000_000
DAY = 86400
FIXTURES = Path(__file__).resolve().parents[2] / 'fixtures/spare'
PHONE_LIST_KEY = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))      # of no use anywhere else
PHONE_SPARE_KEY = Ed25519PrivateKey.from_private_bytes(bytes(range(32, 64)))  # separate key for .pwpack head
COUNTRY = 'DE'
SERVERS = ''.join(f'trojan://pw{n}@s{n}.example.org:443?sni=s{n}.example.org#{COUNTRY}%20{n}\n' for n in range(3)).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class Kits:
    """Makes both kinds of files with a key of its own in the place of that of the project."""

    def keys(self):
        self.key = Ed25519PrivateKey.generate()
        self.list_key = Ed25519PrivateKey.generate()
        self.enterContext(patch.object(spare_note, 'KEYS', (self.key.public_key().public_bytes_raw().hex(),)))
        self.enterContext(patch.object(signed_list, 'KEYS', (self.list_key.public_key().public_bytes_raw().hex(),)))

    def fresh(self, stamp, path='fresh.txt', body=SERVERS, key=None):
        date = datetime.fromtimestamp(stamp, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        return signed_list.head(path, body, date, (key or self.list_key).sign) + body

    def apps(self, version):
        return {f'proxy-workbench-{version}-windows-x64-setup.exe': pe(), f'proxy-workbench-{version}-macos-arm64.dmg': dmg(),
                f'proxy-workbench-{version}-macos-x86_64.dmg': dmg() + b'i', origin.appimage_name(version, 'x86_64'): b'\x7fELF' + bytes(60),
                origin.appimage_name(version, 'arm64'): b'\x7fELF' + bytes(61), f'workbench-vpn-{version}-android-arm64.apk': b'PK\x03\x04' + bytes(60)}

    def pack(self, name='one.pwpack', *, version=NEWER, stamp=NOW - 60, key=None, purpose=pack.DOMAIN, fresh=None):
        apps, servers = self.apps(version), fresh or self.fresh(stamp)
        files = {item: dict(size=len(raw), sha256=sha(raw)) for item, raw in (*apps.items(), ('fresh.txt', servers))}
        line, _ = pack._inventory(dict(version=version, expires=stamp + signed_list.FRESH, files=files), oldest='0.0.0')
        path = self.home / name
        path.write_bytes(line + (key or self.key).sign(purpose + line) + servers + b''.join(apps[item] for item in sorted(apps)))
        return path

    def trip(self, name='kit.zip', *, stamp=NOW - 60, note=None, output='zip', clock=None, own=()):
        name_exe = f'proxy-workbench-{PRODUCT_VERSION}-windows-x64-setup.exe'
        pages = {f'servers/{COUNTRY}.txt': self.fresh(stamp, f'servers/{COUNTRY}.txt'), '/fresh.txt': self.fresh(stamp), name_exe: pe(),
                 '/SHA256SUMS': origin.checksum_bytes({name_exe: sha(pe())}), **({fallback_sources.GITHUB_RAW_UPDATES + '/updates.json': note} if note else {})}

        def fetch(url):
            return next((raw for end, raw in pages.items() if url.endswith(end)), None)
        with patch.dict(handoff._listed, clear=True):
            return asyncio.run(trip_kit.build(COUNTRY, self.home / name, platforms=('windows-x64',), output_format=output, fetch=fetch,
                                              sources=handoff.mirrors(PRODUCT_VERSION), clock=clock or (lambda: stamp + 60), own_nodes=own))

    def note(self, files=None):
        rows = files or self.apps(PRODUCT_VERSION)
        return spare_note.write(version=PRODUCT_VERSION, made=NOW, withdrawn=[], places=dict(github_raw='c' * 40), sign=self.key.sign, files={
            name: dict(size=len(raw), sha256=sha(raw), pieces=[[len(raw), sha(raw)]]) for name, raw in rows.items()})


class OpenKit(Kits, unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data, self.out = self.home / 'data', self.home / 'data/unblock/received'
        self.out.mkdir(parents=True, mode=0o700)
        self.keys()
        self.enterContext(patch.object(pack, '_now', return_value=NOW))
        self.enterContext(patch.dict(handoff._listed, clear=True))

    def look(self, path, now=NOW, **more):
        return open_kit.look(path, self.data, now=now, **more)

    def take(self, path, *names, now=NOW, **more):
        return open_kit.take(path, self.data, self.out, names=names, now=now, **more)

    def refused(self, code, run, *args, **more):
        with self.assertRaises(UnblockError) as caught:
            run(*args, **more)
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(sorted(self.out.iterdir()), [])

    # The file of the project

    def test_the_file_of_the_project_says_what_it_is(self):
        told = []
        report = self.look(self.pack(), tell=told.append)
        self.assertEqual((report['kind'], report['version'], report['relation'], report['made'], report['servers'], report['apps'], report['list']),
                         ('pack', NEWER, 'newer', NOW - 60, 3, '', ''))
        self.assertEqual({row['system'] for row in report['files']},
                         {'windows-x64', 'macos-arm64', 'macos-x86_64', 'linux-x86_64', 'linux-arm64', 'android-arm64'})
        self.assertTrue(all(row['genuine'] for row in report['files']))
        self.assertGreater(len(told), 3)
        self.assertEqual(sorted(self.out.iterdir()), [])            # A look keeps nothing, not even that it was there.
        self.assertFalse((self.data / 'offline-pack/history.json').exists())

    def test_the_installer_for_this_computer(self):
        names = list(self.apps(NEWER))
        for system, machine, wanted in (('win32', 'x86_64', 'windows-x64-setup.exe'), ('win32', 'arm64', 'windows-x64-setup.exe'), ('darwin', 'arm64', 'macos-arm64.dmg'),
                                        ('darwin', 'x86_64', 'macos-x86_64.dmg'), ('linux', 'arm64', 'linux-arm64.AppImage'), ('freebsd', 'x86_64', None)):
            with patch.object(open_kit.sys, 'platform', system), patch.object(open_kit, '_machine', return_value=machine):
                self.assertEqual(open_kit._for_here(names), wanted and f'proxy-workbench-{NEWER}-{wanted}', (system, machine))
        with patch.object(open_kit.sys, 'platform', 'win32'), patch.object(open_kit, '_machine', return_value='arm64'):
            own = f'proxy-workbench-{NEWER}-windows-arm64-setup.exe'
            self.assertEqual(open_kit._for_here([*names, own]), own)

    def test_what_was_chosen_is_kept_and_the_rest_is_not(self):
        path, apps = self.pack(), self.apps(NEWER)
        exe, apk = f'proxy-workbench-{NEWER}-windows-x64-setup.exe', f'workbench-vpn-{NEWER}-android-arm64.apk'
        report, saved, nodes = self.take(path, exe, apk)
        self.assertEqual(saved, [str(self.out / exe), str(self.out / apk)])
        self.assertEqual({item.name: item.read_bytes() for item in self.out.iterdir() if item.suffix != '.signed'}, {exe: apps[exe], apk: apps[apk]})
        self.assertEqual(nodes, [])
        self.assertEqual(self.take(path, exe)[1], [str(self.out / exe)])           # Once more is no error.
        report, saved, nodes = self.take(path, servers=True)
        self.assertEqual((saved, [node.source for node in nodes]), ([], ['public'] * 3))
        self.assertRaises(UnblockError, self.take, path, '../evil.exe')
        self.assertRaises(UnblockError, self.take, path)

    def test_a_file_of_somebody_else_a_changed_one_and_half_of_one(self):
        good = self.pack()
        raw = good.read_bytes()
        self.refused('invalid_pack_signature', self.look, self.pack('them.pwpack', key=Ed25519PrivateKey.generate()))
        # A signature of the project over another purpose: a list of servers or a note must not pass for installers.
        self.refused('invalid_pack_signature', self.look, self.pack('purpose.pwpack', purpose=b''))
        self.refused('invalid_pack_signature', self.look, self.pack('note.pwpack', purpose=spare_note.PURPOSE))
        # The list inside has a signature of its own.
        foreign = self.pack('list.pwpack', fresh=self.fresh(NOW - 60, key=Ed25519PrivateKey.generate()))
        self.refused('invalid_pack_signature', self.look, foreign)
        line = raw.index(b'\n') + 1
        for name, changed, code in (('head', raw.replace(NEWER.encode(), b'9.9.9', 1), 'invalid_pack_signature'),
                                    ('last', raw[:-1] + bytes([raw[-1] ^ 1]), 'incomplete_pack'), ('half', raw[:-30], 'incomplete_pack'),
                                    ('more', raw + b'x', 'incomplete_pack'), ('start', raw[:40], 'incomplete_pack'), ('signature', raw[:line + 20], 'invalid_pack_signature'),
                                    ('empty', b'', 'invalid_kit'), ('text', b'<html>not found</html>', 'invalid_kit'), ('zip', b'PK\x03\x04' + bytes(200), 'invalid_kit')):
            path = self.home / name
            path.write_bytes(changed)
            with self.subTest(name):
                self.refused(code, self.look, path)
                self.refused(code, self.take, path, f'proxy-workbench-{NEWER}-windows-x64-setup.exe')
        self.refused('file_unreadable', self.look, self.home / 'nothing')

    def test_old_servers_are_not_taken_and_the_installers_still_are(self):
        path, later = self.pack(), NOW + 5 * DAY
        with patch.object(pack, '_now', return_value=later):
            report = self.look(path, now=later)
            self.assertEqual((report['list'], report['apps'], report['servers']), ('expired', '', 3))
            self.refused('invalid_kit', self.take, path, servers=True, now=later)
            name = f'proxy-workbench-{NEWER}-macos-arm64.dmg'
            self.assertEqual(self.take(path, name, now=later)[1], [str(self.out / name)])

    def test_an_older_version_is_never_taken(self):
        path, name = self.pack(version='3.9.0'), 'proxy-workbench-3.9.0-macos-arm64.dmg'
        report = self.look(path)
        self.assertEqual((report['relation'], report['apps'], report['list']), ('older', 'older', ''))
        self.refused('untrusted_version', self.take, path, name)
        self.assertEqual(len(self.take(path, servers=True)[2]), 3)
        # A newer file was here. The one from before does not go back behind it.
        newest = self.pack('newest.pwpack', version='99.0.0', stamp=NOW - 30)
        self.take(newest, 'proxy-workbench-99.0.0-macos-arm64.dmg')
        report = self.look(self.pack())
        self.assertEqual((report['relation'], report['apps'], report['list']), ('newer', 'older', 'older'))

    def test_a_version_that_was_taken_back(self):
        path = self.pack()
        rollout.withdraw(self.data, (NEWER,))
        self.assertEqual(self.look(path)['apps'], 'withdrawn')
        self.refused('withdrawn', self.take, path, f'proxy-workbench-{NEWER}-macos-arm64.dmg')

    def test_a_computer_with_a_clock_that_is_behind_says_so(self):
        """An old laptop without internet often is. Its owner heard that a genuine file was none of ours."""
        self.trip()
        past = NOW - 400 * DAY
        with patch.object(pack, '_now', return_value=past):
            self.refused('clock_wrong', self.look, self.pack(), now=past)
            self.refused('clock_wrong', self.look, self.home / 'kit.zip', now=past)
        self.refused('invalid_pack_signature', self.look, self.pack('them.pwpack', key=Ed25519PrivateKey.generate()), now=past)

    def test_a_full_disk_says_so(self):
        with patch.object(open_kit.shutil, 'disk_usage', return_value=SimpleNamespace(free=1000)):
            self.refused('disk_full', self.take, self.pack(), f'proxy-workbench-{NEWER}-macos-arm64.dmg')

    # The travel kit

    def test_a_travel_kit_as_a_file_and_as_a_folder(self):
        exe = f'proxy-workbench-{PRODUCT_VERSION}-windows-x64-setup.exe'
        for output, name in (('zip', 'kit.zip'), ('folder', 'kit')):
            with self.subTest(output):
                self.trip(name, output=output)
                report = self.look(self.home / name)
                self.assertEqual((report['kind'], report['country'], report['servers'], report['relation'], report['list']), ('trip', COUNTRY, 3, 'same', ''))
                self.assertEqual([(row['name'], row['genuine']) for row in report['files']], [(exe, False)])
                self.assertRaises(UnblockError, self.take, self.home / name, exe)
                self.assertEqual(self.take(self.home / name, exe, allow_unverified=True)[1], [str(self.out / exe)])
                self.assertEqual(len(self.take(self.home / name, servers=True)[2]), 3)
                (self.out / exe).unlink()

    def test_what_a_file_manager_leaves_in_a_folder_is_not_a_changed_kit(self):
        self.trip('kit', output='folder')
        exe = f'installers/proxy-workbench-{PRODUCT_VERSION}-windows-x64-setup.exe'
        for name in ('.DS_Store', 'installers/.DS_Store', exe.replace('/', '/._'), '._TRIP-KIT.json', 'servers/Thumbs.db', 'desktop.ini'):
            (self.home / 'kit' / name).write_bytes(b'x')
        self.assertEqual(self.look(self.home / 'kit')['kind'], 'trip')
        (self.home / 'kit/installers/evil.exe').write_bytes(b'x')
        self.refused('incomplete_pack', self.look, self.home / 'kit')

    def test_the_own_servers_of_a_kit_come_with_its_password(self):
        from tests.unblock.service.test_unblock_auto import stranger
        mine = stranger('Mine', 444)
        made = self.trip(own=[type(mine)(mine.name, mine.options, 'personal')])
        path, secret = self.home / 'kit.zip', made['password']
        self.assertEqual({node.source for node in self.take(path, servers=True)[2]}, {'public'})
        self.assertEqual(self.look(path, password=secret)['servers'], 4)
        self.assertEqual([node.source for node in self.take(path, servers=True, password=secret)[2]].count('personal'), 1)
        self.refused('wrong_password', self.look, path, password=secret + 'x')

    def test_the_signed_note_inside_proves_the_installers_of_a_kit(self):
        exe = f'proxy-workbench-{PRODUCT_VERSION}-windows-x64-setup.exe'
        self.trip(note=self.note())
        self.assertIn('updates.json', zipfile.ZipFile(self.home / 'kit.zip').namelist())
        self.assertTrue(self.look(self.home / 'kit.zip')['files'][0]['genuine'])
        self.assertEqual(self.take(self.home / 'kit.zip', exe)[1], [str(self.out / exe)])
        # A note about other bytes, and one of a stranger, do not get into a kit.
        self.trip('other.zip', note=self.note({exe: pe() + b'x'}))
        self.trip('them.zip', note=self.note().replace(b'"signature": "', b'"signature": "AAAA'))
        for name in ('other.zip', 'them.zip'):
            self.assertNotIn('updates.json', zipfile.ZipFile(self.home / name).namelist())

    def test_a_changed_kit_and_an_old_one(self):
        self.trip()
        with zipfile.ZipFile(self.home / 'kit.zip') as archive:
            files = {name: archive.read(name) for name in archive.namelist()}

        def again(name, **changed):
            with zipfile.ZipFile(self.home / name, 'w') as archive:
                for item, raw in {**files, **changed}.items():
                    archive.writestr(item, raw)
            return self.home / name
        exe = f'installers/proxy-workbench-{PRODUCT_VERSION}-windows-x64-setup.exe'
        self.refused('incomplete_pack', self.look, again('one.zip', **{exe: pe() + b'evil'}))
        self.refused('incomplete_pack', self.look, again('sums.zip', **{'SHA256SUMS.txt': files['SHA256SUMS.txt'] + b'0' * 64 + b'  x\n'}))
        raw = (self.home / 'kit.zip').read_bytes()
        (self.home / 'half.zip').write_bytes(raw[:-200])
        self.refused('invalid_kit', self.look, self.home / 'half.zip')
        report = self.look(self.home / 'kit.zip', now=NOW + 9 * DAY)
        self.assertEqual((report['list'], report['apps']), ('expired', ''))

    def test_a_list_of_a_stranger_in_a_kit_that_fits_otherwise(self):
        # Whoever makes a kit by hand can write every checksum, and not the signature of the lists.
        other = Ed25519PrivateKey.generate()
        mine, self.key = self.key, other
        with patch.object(signed_list, 'KEYS', (other.public_key().public_bytes_raw().hex(),)):
            self.list_key = other
            self.trip()
        self.key = mine
        self.refused('invalid_pack_signature', self.look, self.home / 'kit.zip')

    # The same files on the phone

    def test_the_phone_reads_the_same_files(self):
        """native/android-vpn/tests/unit/servers/KitFileTest.java opens these two with the same keys."""
        self.key, self.list_key = PHONE_SPARE_KEY, PHONE_LIST_KEY
        with patch.object(spare_note, 'KEYS', (PHONE_SPARE_KEY.public_key().public_bytes_raw().hex(),)), \
                patch.object(signed_list, 'KEYS', (PHONE_LIST_KEY.public_key().public_bytes_raw().hex(),)):
            self.assertEqual(self.pack(version='99.0.0').read_bytes(), (FIXTURES / 'one.pwpack').read_bytes())
            report = self.look(FIXTURES / 'kit.zip')
        self.assertEqual((report['version'], report['made'], report['servers'], [row['system'] for row in report['files']]),
                         ('99.0.0', NOW - 60, 3, ['windows-x64', 'android-arm64']))

    # The program updates itself with it

    def updater(self, kind='macos-app', suffix='macos-arm64.dmg', target=True):
        place = install.Installation(kind, self.home / 'app/Proxy Workbench.app' if target else None, suffix)
        (self.home / 'app').mkdir(exist_ok=True)
        # Hidden from the real system: no quarantine mark, no mounted image.
        self.enterContext(patch.object(install, 'quarantine'))
        self.enterContext(patch.object(install, 'mac_ready', return_value=True))
        left = []
        made = self_update.SelfUpdate(self.data, self.home / 'cache', place=place, current=PRODUCT_VERSION, leave=lambda: left.append(1) or True)
        self.addCleanup(made.close)
        return made, left

    def test_the_program_takes_its_new_version_out_of_the_file(self):
        updater, left = self.updater()
        name = f'proxy-workbench-{NEWER}-macos-arm64.dmg'
        self.take(self.pack(), name)
        updater.action({'action': 'self-kit', 'version': NEWER})
        status = updater.status()
        self.assertEqual((status['phase'], status['version'], status['file']), ('ready', NEWER, name))
        self.assertEqual((updater.folder / name).read_bytes(), dmg())
        self.assertEqual(left, [])                                 # Nothing is replaced before the press.
        updater.action({'action': 'self-install'})
        self.assertEqual(left, [1])

    def test_a_program_that_knows_the_rollout_needs_no_github_for_the_file(self):
        """The finished program is this class. After an earlier word of GitHub about the version it asked there once more."""
        rollout._remember(self.data, restricted=NEWER)
        name = f'proxy-workbench-{NEWER}-macos-arm64.dmg'
        with patch.object(self_update, 'SelfUpdate', rollout._packaged(self_update)):
            updater, left = self.updater()
        self.take(self.pack(), name)
        updater.action({'action': 'self-kit', 'version': NEWER})
        updater.action({'action': 'self-install'})
        self.assertEqual((left, updater.status()['phase'], updater.status()['code']), ([1], 'installing', ''))

    def test_half_of_a_copy_does_not_stay(self):
        updater, _ = self.updater()
        name = f'proxy-workbench-{NEWER}-macos-arm64.dmg'
        self.take(self.pack(), name)

        real_fdopen = self_update.os.fdopen

        class FullFile:
            def __init__(self, inner):
                self._inner = inner

            def write(self, data):
                self._inner.write(b'half')
                raise OSError(errno.ENOSPC, 'full')

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return self._inner.__exit__(*exc)

        def fdopen(fd, mode, *args, **kwargs):
            handle = real_fdopen(fd, mode, *args, **kwargs)
            return FullFile(handle) if 'w' in mode else handle

        with patch.object(self_update.os, 'fdopen', side_effect=fdopen):
            self.assertRaises(ValueError, updater.action, {'action': 'self-kit', 'version': NEWER})
        self.assertEqual((updater.status()['code'], (updater.folder / name).exists()), ('no_space', False))
        self.assertEqual([p.name for p in updater.folder.iterdir() if '.bring-' in p.name], [])

    def test_the_program_believes_only_the_signature(self):
        updater, _ = self.updater()
        name = f'proxy-workbench-{NEWER}-macos-arm64.dmg'

        def refused(version=NEWER):
            self.assertRaises(ValueError, updater.action, {'action': 'self-kit', 'version': version})
            self.assertEqual(updater.status()['file'], '')
            self.assertFalse((updater.folder / name).exists())
        refused()                                                   # Nothing was taken.
        self.take(self.pack(), name)
        (self.out / name).write_bytes(dmg() + b'evil')
        refused()
        (self.out / name).write_bytes(dmg())
        seal = self.out / open_kit.SEAL.format(NEWER)
        raw = seal.read_bytes()
        seal.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        refused()
        seal.write_bytes(raw)
        refused(PRODUCT_VERSION)
        refused('../../x')
        rollout.withdraw(self.data, (NEWER,))
        refused()

    def test_a_copy_that_another_tool_owns_is_not_touched(self):
        updater, _ = self.updater('pip', '', target=False)
        self.take(self.pack(), f'proxy-workbench-{NEWER}-macos-arm64.dmg')
        self.assertRaises(ValueError, updater.action, {'action': 'self-kit', 'version': NEWER})


class Service(Kits, service_base.Case):
    def setUp(self):
        super().setUp()
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.keys()

    def upload(self, path):
        import base64
        raw = path.read_bytes()
        ident = self.act('upload.begin', name=path.name, size=len(raw))['upload']
        self.act('upload.part', upload=ident, offset=0, data=base64.b64encode(raw).decode())
        return ident

    def test_look_then_servers_then_installers_with_one_upload(self):
        stamp = int(time.time()) - 60
        ident = self.upload(self.pack(stamp=stamp))
        report = self.act('kit.look', upload=ident)
        self.assertTrue(report['ok'], report)
        self.assertEqual((report['version'], report['servers'], report['list']), (NEWER, 3, ''))
        kept = self.act('kit.take', upload=ident, servers=True)
        self.assertEqual((kept['ok'], kept['reserve'], kept['saved']), (True, 3, []))
        self.assertEqual(len(self.service.reserve.nodes()), 3)
        self.assertEqual(self.service.reserve.view()['checked_at'], stamp)      # The robots have tested them, and not today here.
        self.assertFalse(self.service.store.nodes())            # Strangers stay strangers, nothing is switched on.
        name = f'workbench-vpn-{NEWER}-android-arm64.apk'
        saved = self.act('kit.take', upload=ident, files=[name])['saved']
        self.assertEqual(Path(saved[0]).read_bytes(), self.apps(NEWER)[name])
        with patch.object(service_files, '_reveal') as shown:
            self.assertTrue(self.act('handoff.reveal', path=saved[0])['ok'])
            shown.assert_called_once()

    def test_a_refusal_has_a_code_that_the_page_knows(self):
        path = self.pack(key=Ed25519PrivateKey.generate(), stamp=int(time.time()) - 60)
        self.assertEqual(self.act('kit.look', path=str(path))['code'], 'invalid_pack_signature')
        self.assertEqual(self.act('kit.look')['code'], 'invalid_request')
        self.assertEqual(self.act('kit.take', path=str(path), files=[7])['code'], 'invalid_request')
        page = (Path(__file__).resolve().parents[3] / 'frontend/app/open-kit.js').read_text(encoding='utf-8')
        for code in ('invalid_pack_signature', 'incomplete_pack', 'invalid_kit', 'untrusted_version', 'withdrawn', 'file_unreadable', 'storage_failed'):
            self.assertIn(f'{code}: ', page)

    def test_new_servers_of_a_file_go_before_a_full_reserve(self):
        from proxy_workbench.unblock.service import reserve
        from proxy_workbench.unblock.nodes import public_nodes
        old = public_nodes._usable(''.join(f'trojan://x@old{n}.example.org:443?sni=old{n}.example.org\n' for n in range(4)).encode(), False)[0]
        new = public_nodes._usable(SERVERS, False)[0]
        with patch.object(reserve, 'RESERVE_SIZE', 4):
            self.service.reserve.save(old, 1)
            self.assertEqual(self.service.reserve.merge(old, 2), 0)
            self.assertEqual(self.service.reserve.merge(new, 2), 0)             # Full. Nobody is told that they were added.
            self.assertEqual(self.service.reserve.merge(new, 2, first=True), 3)
            self.assertLessEqual({node.key for node in new}, {node.key for node in self.service.reserve.nodes()})
            # The reserve was tested here after the list of the file was made. Nobody untested takes the place of those.
            self.service.reserve.save(old, 10)
            self.assertEqual(self.service.reserve.merge(new, 9, first=True), 0)
            self.assertEqual({node.key for node in old}, {node.key for node in self.service.reserve.nodes()})


if __name__ == '__main__':
    unittest.main()
