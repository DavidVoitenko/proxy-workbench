"""The application updates itself: a local imitation of a release, and every way it can go wrong."""
from __future__ import annotations

from contextlib import closing
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop as desktop_updates, self_update, self_install as install
from proxy_workbench.desktop.updates import portable_profile, self_release as release, version_notice
from proxy_workbench.desktop.tray import tray_menu

NEW, OLD = '9.1.0', '9.0.0'


class GitHub:
    """The three answers of GitHub that matter, with a switch for each kind of trouble."""

    def __init__(self, files, version=NEW):
        self.files, self.version = dict(files), version
        self.sums = {name: hashlib.sha256(body).hexdigest() for name, body in self.files.items()}
        self.asked, self.cut, self.limited, self.index = [], 0, False, True
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def reply(self, code, body=b'', **headers):
                self.send_response(code)
                for key, value in dict({'Content-Length': str(len(body))}, **headers).items():
                    self.send_header(key.replace('_', '-'), value)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                owner.asked.append((self.path, self.headers.get('Range')))
                name = self.path.rsplit('/', 1)[1]
                if self.path == '/api':
                    if owner.limited:
                        return self.reply(403)
                    return self.reply(200, json.dumps(dict(tag_name='v' + owner.version, draft=False, prerelease=False,
                                                           body='Notes')).encode())
                if self.path == '/site/releases/latest':
                    return self.reply(302, Location=f'{owner.base}/site/releases/tag/v{owner.version}')
                if name == 'SHA256SUMS' and owner.index:
                    return self.reply(200, ''.join(f'{d}  {n}\n' for n, d in owner.sums.items()).encode())
                if self.path.startswith('/site/releases/download/') and name in owner.files:
                    return self.reply(302, Location=f'{owner.base}/store/{name}')
                if not self.path.startswith('/store/'):
                    return self.reply(404)
                body, start = owner.files[name], int((self.headers.get('Range') or 'bytes=0-')[6:-1])
                headers = {'Content_Range': f'bytes {start}-{len(body) - 1}/{len(body)}'} if start else {}
                if owner.cut:
                    self.send_response(206 if start else 200)
                    self.send_header('Content-Length', str(len(body) - start))
                    for key, value in headers.items():
                        self.send_header(key.replace('_', '-'), value)
                    self.end_headers()
                    self.wfile.write(body[start:start + owner.cut])
                    self.close_connection = True
                    return None
                return self.reply(206 if start else 200, body[start:], **headers)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.server.handle_error = lambda *args: None       # A client that stops in the middle is one of the cases.
        self.base = f'http://127.0.0.1:{self.server.server_port}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def release(self):
        return release.Release(api=self.base + '/api', site=self.base + '/site', scheme='http',
                               hosts={self.base[7:]})

    def close(self):
        self.server.shutdown()
        self.server.server_close()


#: A new version as it should be: it answers on its own address with its version and the token of this update.
COMES = '''import http.server, json, socketserver, sys
data, version, token = sys.argv[1:4]
class Answer(http.server.BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.send_response(200)
        self.send_header('X-Workbench-Version', version)
        self.send_header('X-Workbench-Update', token or json.load(open(data + '/self-update.json'))['installed']['token'])
        self.end_headers()
    log_message = print
server = socketserver.TCPServer(('127.0.0.1', 0), Answer)       # The other one asks for the name of this computer.
json.dump(dict(port=server.server_address[1]), open(data + '/gui-address.json', 'w'))
server.timeout = 20
server.handle_request()'''


def script(version, extra=''):
    return f'#!/bin/sh\nif [ "$1" = --version ]; then echo "Proxy Workbench {version}"; exit 0; fi\n{extra}\n'.encode()


@unittest.skipIf(os.name == 'nt', 'the imitation of a program is a shell script')
class Updates(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data, self.cache = self.home / 'data', self.home / 'cache'
        self.data.mkdir()
        db.migrate(self.data / db.DB_FILENAME)
        (self.data / 'gui-settings.json').write_text('{"a": 1}')
        folder = self.home / 'My programs'
        folder.mkdir()
        self.program = folder / 'Workbench.AppImage'
        self.program.write_bytes(script(OLD))
        self.program.chmod(0o755)
        self.place = install.Installation('appimage', self.program, 'linux-x86_64.AppImage')
        self.name = self.place.file(NEW)
        self.github = GitHub({self.name: script(NEW) + b'#' * 300_000})
        self.addCleanup(self.github.close)
        self.now, self.started = 1_800_000_000, []

    def updater(self, **options):
        options = dict(dict(place=self.place, source=self.github.release(), clock=lambda: self.now, current=OLD,
                            start=lambda *args: self.started.append(args)), **options)
        updater = self_update.SelfUpdate(self.data, self.cache, **options)
        self.addCleanup(updater.close)
        return updater

    def version(self):
        return self.program.read_bytes().split(b'Workbench ')[1][:5].decode()

    def left(self):
        return sorted(item.name for item in self.program.parent.iterdir())

    def quit(self, updater):
        if updater.hold():
            return updater.finish()
        return None

    def test_a_quiet_update_at_the_end_of_the_application(self):
        updater = self.updater()
        updater.look()
        status = updater.status()
        self.assertEqual((status['phase'], status['version'], status['notes'], status['code']), ('ready', NEW, 'Notes', ''))
        self.assertEqual(self.version(), OLD)
        self.assertEqual(self.quit(updater), 0)
        self.assertEqual((self.version(), self.started), (NEW, []))
        self.assertTrue(os.access(self.program, os.X_OK))
        copies = db.list_backups(self.data / 'backups')
        self.assertEqual([item.reason for item in copies], [f'before-update-{OLD}'])
        self.assertTrue(db.verify_backup(copies[0]))
        settings = self.data / 'backups' / f'settings-before-update-{OLD}' / 'gui-settings.json'
        self.assertEqual((settings.read_text(), settings.stat().st_mode & 0o777), ('{"a": 1}', 0o600))
        # The new version says once what happened and clears up after both.
        fresh = self.updater(current=NEW)
        self.assertIsNone(fresh.before_start(quiet=False))
        fresh.confirm()
        self.assertEqual(self.left(), [self.program.name])
        self.assertEqual((fresh.status()['updated'], fresh.status()['phase']), (OLD, 'current'))
        self.assertFalse(list((self.cache / self_update.FOLDER).glob('proxy*')))

    def test_one_press_installs_and_starts_again(self):
        self.publish(self.comes(NEW))
        left = []
        updater = self.updater(leave=lambda: left.append(1) or True, start=self_update.start_program)
        with patch.object(self_update, 'FIRST', 1000):
            updater.action({'action': 'self-install'})          # Nothing is there yet, so it is fetched first.
            end = time.monotonic() + 20
            while not left and time.monotonic() < end:
                time.sleep(.02)
        self.assertEqual((left, updater.status()['phase']), ([1], 'installing'))
        self.assertTrue(updater.hold())
        with patch.object(self_update, 'COMES_UP', 20):
            updater.finish(['--no-browser'])
        self.assertEqual(self.version(), NEW)
        self.assertEqual(json.loads((self.data / 'self-update.json').read_text())['installed']['version'], NEW)

    def comes(self, version, token=''):
        (self.home / 'comes.py').write_text(COMES)
        return f'exec "{sys.executable}" "{self.home}/comes.py" "{self.data}" "{version}" "{token}"'

    def publish(self, extra):
        self.github.files[self.name] = script(NEW, extra)
        self.github.sums[self.name] = hashlib.sha256(self.github.files[self.name]).hexdigest()

    def press(self, seconds):
        """One press. Returns the versions that were started, and the seconds until the end."""
        started = []

        def start(place, arguments, environment):
            started.append((self.version(), install.QUIET in (environment or {})))
            return self_update.start_program(place, arguments, environment)

        updater = self.updater(leave=lambda: True, start=start)
        updater.look()
        updater.install()
        self.assertTrue(updater.hold())
        begun = time.monotonic()
        with patch.object(self_update, 'COMES_UP', seconds):
            updater.finish()
        return started, time.monotonic() - begun, updater

    def test_nothing_is_imported_after_the_exchange(self):
        """The file of a packed program on Windows is its library as well, and it has just been exchanged."""
        import subprocess
        updater = self.updater()
        for name, extra in (('good', self.comes(NEW)), ('bad', 'exit 3')):
            with self.subTest(name):
                self.program.write_bytes(script(OLD))
                self.publish(extra)
                shutil.rmtree(self.cache / self_update.FOLDER, ignore_errors=True)
                (self.data / self_update.STATE).unlink(missing_ok=True)
                updater = self.updater()
                updater.look()
                done = subprocess.run([sys.executable, '-c', """
import sys
from pathlib import Path
from proxy_workbench.desktop.updates import self_update, self_install as install
data, cache, program, old = sys.argv[1:]

class Gone:
    def find_spec(self, name, path=None, target=None):
        print('LATE', name)
        raise ImportError(name)

def apply(self, download, real=install.Exchange.apply, **kwargs):
    real(self, download, **kwargs)
    sys.meta_path.insert(0, Gone())

install.Exchange.apply = apply
updater = self_update.SelfUpdate(data, cache, place=install.Installation('appimage', Path(program), 'linux-x86_64.AppImage'), current=old)
finish = updater.before_start(quiet=True)
self_update.COMES_UP = 20
finish([], None)
""", self.data, self.cache, self.program, OLD], capture_output=True, text=True, timeout=120,
                    cwd=Path(__file__).resolve().parents[3], env={**os.environ, 'PYTHONPATH': os.pathsep.join(map(str, sys.path))})
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, '', ''))
                self.assertEqual(self.version(), NEW if name == 'good' else OLD)

    def test_a_process_that_only_lives_is_no_success(self):
        """On a real Windows a crashed version lived on behind `Unhandled exception in script`, and the old one never came."""
        alive = self.home / 'alive'
        self.publish(f'(sleep 60; echo) & echo $! $$ > "{alive}"; wait')
        started, took, updater = self.press(1.5)
        self.assertEqual((started, self.version()), ([(NEW, True), (OLD, False)], OLD))
        self.assertLess(took, 15)
        self.assertEqual(updater.status()['code'], 'does_not_start')
        for pid in alive.read_text().split():           # With everything that it had started.
            with self.assertRaises(ProcessLookupError):
                for _ in range(100):
                    os.kill(int(pid), 0)
                    time.sleep(.05)
        # And it is not tried again without a person.
        again = self.updater()
        again.look()
        self.assertEqual((again.status()['phase'], again.wanted()), ('ready', False))

    def test_only_the_word_of_this_version_and_this_update_counts(self):
        for version, token in ((OLD, ''), (NEW, 'f' * 32)):
            with self.subTest(version=version, token=token):
                self.publish(self.comes(version, token))
                started, _, _ = self.press(2)
                self.assertEqual((self.version(), len(started)), (OLD, 2))
                (self.data / 'self-update.json').unlink()
                shutil.rmtree(self.cache / self_update.FOLDER, ignore_errors=True)

    def test_a_new_version_says_its_word_when_it_can_read_the_data(self):
        updater = self.updater()
        updater.look()
        self.quit(updater)
        token = json.loads((self.data / 'self-update.json').read_text())['installed']['token']
        new = self.updater(current=NEW)
        self.assertIsNone(new.word())
        with patch.object(desktop, 'data_schema_version', return_value=None), patch.object(self_update.time, 'sleep'):
            new.confirm()
        self.assertIsNone(new.word())
        new.confirm()
        self.assertEqual(new.word(), token)
        self.assertIsNone(self.updater().word())

    def test_a_version_installed_in_silence_returns_the_old_one_after_its_first_crash(self):
        updater = self.updater()
        updater.look()
        self.quit(updater)
        new = self.updater(current=NEW)
        self.assertIsNone(new.before_start(quiet=False))
        self.assertFalse(new.broken(OSError(28, 'full')), 'the computer is at fault, and the advice says so')
        with patch.dict(os.environ, {install.QUIET: '1'}):
            self.assertFalse(new.broken(RuntimeError('mistake')), 'after a press the old program does it')
        self.assertTrue(new.broken(RuntimeError('mistake')))
        self.assertIsNotNone(self.updater(current=NEW).before_start(quiet=False))
        self.assertEqual(self.version(), OLD)
        # A version that has shown its page once stays, whatever happens later.
        done = self.updater(current=NEW)
        done._state['installed'] = dict(version=NEW, before=OLD, backup='', confirmed=True)
        self.assertFalse(done.broken(RuntimeError('mistake')))

    def test_a_new_version_that_does_not_come_up_gives_the_place_back(self):
        self.github.files[self.name] = script(NEW, 'exit 3')
        self.github.sums[self.name] = hashlib.sha256(self.github.files[self.name]).hexdigest()
        started = []

        def start(*args):
            started.append(self.version())
            return self_update.start_program(*args)

        updater = self.updater(leave=lambda: True, start=start)
        updater.look()
        updater.install()
        self.assertTrue(updater.hold())
        with patch.object(self_update, 'COMES_UP', 20):
            updater.finish()
        self.assertEqual((started, self.version(), self.left()), ([NEW, OLD], OLD, [self.program.name]))
        self.assertEqual(updater.status()['code'], 'does_not_start')
        self.assertIsNone(self.updater()._state['installed'])

    def test_a_version_that_was_installed_in_silence_and_crashes_is_replaced_by_the_old_one(self):
        updater = self.updater()
        updater.look()
        self.quit(updater)
        with sqlite3.connect(self.data / db.DB_FILENAME) as conn:
            conn.execute(f'PRAGMA user_version = {db.SCHEMA_VERSION + 1}')
        for _ in range(self_update.STARTS):
            self.assertIsNone(self.updater(current=NEW).before_start(quiet=False))
        with patch.object(db, 'SCHEMA_VERSION', db.SCHEMA_VERSION + 1):     # It reads what it has converted, the old one does not.
            back = self.updater(current=NEW).before_start(quiet=False)
        self.assertIsNotNone(back)
        self.assertEqual(self.version(), OLD)
        self.assertEqual(desktop.data_schema_version(self.data), db.SCHEMA_VERSION)
        self.assertTrue((self.data / (db.DB_FILENAME + '.newer')).is_file())
        # The same version is not tried in silence again, only by a press.
        again = self.updater()
        again.look()
        self.assertEqual((again.status()['phase'], again.wanted()), ('ready', False))

    def test_a_full_disk_on_the_way_back_loses_no_data(self):
        live = self.data / db.DB_FILENAME
        backup = install.copy_data(self.data, OLD)
        with closing(sqlite3.connect(live)) as conn:
            conn.execute(f'PRAGMA user_version = {db.SCHEMA_VERSION + 1}')
        before = live.read_bytes()

        def full(source, target):
            Path(target).write_bytes(b'half')
            raise OSError(28, 'full')

        with patch.object(install.shutil, 'copyfile', side_effect=full) as copied:
            install.give_data_back(self.data, backup)
        copied.assert_called_once()
        self.assertEqual(live.read_bytes(), before)
        self.assertEqual([path.name for path in self.data.glob(f'{db.DB_FILENAME}*')], [db.DB_FILENAME])

    def refused(self, code, **changes):
        updater = self.updater(**changes)
        updater.look()
        self.assertEqual(updater.status()['code'], code)
        self.assertFalse(updater.wanted())
        self.assertIsNone(self.quit(updater))
        self.assertEqual((self.version(), self.left()), (OLD, [self.program.name]))
        return updater

    def test_folders_that_were_moved_to_another_disk(self):
        (self.home / 'other disk').mkdir()
        self.cache.symlink_to(self.home / 'other disk')
        self.data = self.data.rename(self.home / 'other data')
        (self.home / 'data').symlink_to(self.data)
        self.data = self.home / 'data'
        updater = self.updater()
        updater.action({'action': 'self-fallback', 'enabled': True})
        self.assertTrue(updater.status()['fallback_enabled'])
        updater.look()
        self.assertEqual((updater.status()['phase'], updater.status()['code']), ('ready', ''))
        self.quit(updater)
        self.assertEqual(self.version(), NEW)
        self.assertFalse(list((self.cache / self_update.FOLDER).glob('proxy*')))

    def test_an_update_that_cannot_be_written_down_is_taken_back(self):
        write = desktop._write_json

        def held(path, payload):
            if payload.get('installed'):
                raise PermissionError(13, 'held')
            return write(path, payload)

        updater = self.updater()
        updater.look()
        with patch.object(desktop, '_write_json', side_effect=held):
            self.quit(updater)
        self.assertEqual((self.version(), self.left()), (OLD, [self.program.name]))
        again = self.updater()
        self.assertEqual((again.status()['code'], again._state['installed'], again.wanted()), ('in_use', None, False))
        self.now += self_update.DAY + 1
        self.assertTrue(again.wanted())

    def test_a_wrong_checksum_is_thrown_away(self):
        self.github.sums[self.name] = '0' * 64
        self.refused('wrong_checksum')
        self.assertEqual(list((self.cache / self_update.FOLDER).iterdir()), [])

    def test_a_cut_download_goes_on_where_it_stopped(self):
        self.github.cut = 100_000
        updater = self.refused('cut')
        self.assertEqual((self.cache / self_update.FOLDER / (self.name + '.part')).stat().st_size, 100_000)
        self.assertFalse(updater._due(False))
        self.now += self_update.HOUR
        self.assertTrue(updater._due(False))
        self.github.cut = 0
        updater.look()
        self.assertEqual(updater.status()['phase'], 'ready')
        self.assertIn((f'/store/{self.name}', 'bytes=100000-'), self.github.asked)

    def test_no_space_and_a_release_that_is_still_being_built(self):
        with patch.object(release.shutil, 'disk_usage', return_value=SimpleNamespace(free=1000)):
            self.refused('no_space')
        self.github.index = False
        self.refused('not_ready')
        self.github.index = True
        self.github.sums = {'another-file.zip': '0' * 64}
        self.refused('not_ready')

    def test_an_older_version_is_never_offered(self):
        self.github.version = '8.9.9'
        updater = self.refused('')
        self.assertEqual((updater.status()['phase'], updater.status()['version']), ('current', ''))
        self.assertEqual(self.github.asked, [('/api', None)])

    def test_a_version_that_was_taken_back_is_not_installed(self):
        updater = self.updater()
        updater.look()
        self.github.version = OLD
        updater.look()
        self.assertEqual((updater.status()['phase'], updater.wanted()), ('current', False))

    def test_a_file_changed_after_the_check_and_a_program_in_use(self):
        updater = self.updater()
        updater.look()
        with (self.cache / self_update.FOLDER / self.name).open('ab') as stream:
            stream.write(b'x')
        self.quit(updater)
        self.assertEqual((updater.status()['code'], self.version()), ('wrong_checksum', OLD))
        updater = self.updater()
        updater.look()
        self.now += 1
        updater._save(failed=None)
        with patch.object(install.os, 'link', side_effect=PermissionError(13, 'in use')):
            self.quit(updater)
        self.assertEqual((updater.status()['code'], self.version(), self.left()), ('in_use', OLD, [self.program.name]))
        self.assertFalse(updater.wanted())
        self.now += self_update.DAY + 1
        self.assertTrue(updater.wanted())       # The computer of another day may do it.

    def test_a_file_that_is_not_this_program(self):
        self.github.files[self.name] = script('9.1.01')
        self.github.sums[self.name] = hashlib.sha256(self.github.files[self.name]).hexdigest()
        updater = self.updater()
        updater.look()
        self.quit(updater)
        self.assertEqual((updater.status()['code'], self.version(), self.left()), ('does_not_start', OLD, [self.program.name]))

    def test_without_a_copy_of_the_data_nothing_is_installed(self):
        updater = self.updater()
        updater.look()
        (self.data / db.DB_FILENAME).write_bytes(b'not a database')
        self.quit(updater)
        self.assertEqual((updater.status()['code'], self.version()), ('backup_failed', OLD))

    def test_the_key_in_the_address_of_a_list_stops_no_update(self):
        address = 'https://lists.example.com/get?token=0123456789abcdef'
        with sqlite3.connect(self.data / db.DB_FILENAME) as conn:
            conn.execute("INSERT INTO source_state(source_id, endpoint_id, final_url) VALUES ('mine', '', ?)", (address,))
        with self.assertRaises(db.BackupError):     # A copy to be kept or carried away is still refused.
            db.create_backup(self.data / db.DB_FILENAME, self.home / 'elsewhere')
        updater = self.updater()
        updater.look()
        self.quit(updater)
        self.assertEqual((updater.status()['code'], self.version()), ('', NEW))
        copy, = (self.data / 'backups').glob('*.bak')
        self.assertEqual(copy.stat().st_mode & 0o777, 0o600)

    def test_two_copies_of_the_data_are_kept(self):
        for version in ('9.0.1', '9.0.2', '9.0.3'):
            install.copy_data(self.data, version)
            time.sleep(1.05)            # The name of a copy has seconds.
        names = {item.reason for item in db.list_backups(self.data / 'backups')}
        self.assertEqual(names, {'before-update-9.0.2', 'before-update-9.0.3'})
        self.assertFalse((self.data / 'backups' / 'settings-before-update-9.0.1').exists())

    def test_the_copy_of_this_update_stays_when_the_clock_has_gone_back(self):
        with patch.object(time, 'time', side_effect=iter((1_800_000_000, 1_800_000_100, 1_500_000_000)).__next__):
            made = [install.copy_data(self.data, version) for version in ('9.0.1', '9.0.2', '9.0.3')]
        self.assertTrue(db.verify_backup(made[2]))
        self.assertEqual([Path(path).exists() for path in made], [False, True, True])

    def test_the_settings_stay_when_one_version_tries_again_and_again(self):
        (self.data / 'backups').mkdir()
        (self.data / 'backups' / f'{db.DB_FILENAME}.v21.before-update-9-0-0.20270101T000000.bak').write_bytes(b'half of a copy')
        with patch.object(time, 'time', side_effect=iter(range(1_800_000_000, 1_800_001_000, 10)).__next__):
            for _ in range(3):
                install.copy_data(self.data, OLD)
        self.assertEqual(len(db.list_backups(self.data / 'backups')), 2)
        self.assertEqual(len(list((self.data / 'backups').glob('*.bak'))), 2, 'the half copy has gone')
        self.assertTrue((self.data / 'backups' / f'settings-before-update-{OLD}' / 'gui-settings.json').is_file())

    def test_the_limit_of_the_api_and_other_addresses(self):
        self.github.limited = True
        self.assertEqual(self.github.release().latest(), (NEW, ''))
        strange = release.Release(api=self.github.base + '/api', site=self.github.base + '/site', scheme='http', hosts=())
        with self.assertRaises(release.Problem) as caught:
            strange.fetch(NEW, self.name, '0' * 64, self.cache)
        self.assertEqual(caught.exception.code, 'unsafe_address')

    def test_a_folder_that_only_the_administrator_may_change(self):
        self.program.parent.chmod(0o555)
        self.addCleanup(self.program.parent.chmod, 0o755)
        if os.access(self.program.parent, os.W_OK):
            self.skipTest('the user may write everywhere')
        updater = self.updater()
        updater.look()
        self.assertEqual((updater.status()['phase'], updater.wanted()), ('by_hand', False))
        with patch.object(self_update, 'open_file') as opened:
            updater.install()
        opened.assert_called_once_with(self.cache / self_update.FOLDER / self.name)

    def test_the_switch(self):
        updater = self.updater()
        self.assertTrue(updater.auto and updater._due(True))
        updater.action({'action': 'self-configure', 'enabled': False})
        self.assertFalse(updater.auto or updater._due(True))
        updater.look()
        self.assertFalse(updater.wanted())
        self.assertFalse(self.updater().auto)
        for payload in ({'action': 'self-configure', 'enabled': 1}, {'action': 'self-install', 'version': NEW}, {'action': 'self-x'}):
            with self.assertRaises(ValueError):
                updater.action(payload)
        with patch.dict(os.environ, {self_update.SWITCH: 'off'}):
            updater.action({'action': 'self-configure', 'enabled': True})
            self.assertFalse(updater.auto)

    def test_an_earlier_refusal_of_the_daily_question_counts(self):
        path = self.data / version_notice.STATE_NAME
        path.write_text(json.dumps(dict(schema=1, enabled=False, checked_at=None, version='', notes='', skipped_version='')))
        self.assertFalse(self.updater().auto)
        # One check by hand left the same file behind. That was no refusal.
        path.write_text(json.dumps(dict(schema=1, enabled=False, checked_at=self.now, version=OLD, notes='', skipped_version='')))
        self.assertTrue(self.updater().auto)
        self.assertFalse(self.updater(place=install.Installation('source')).auto)
        path.unlink()
        self.assertTrue(self.updater().auto)
        self.assertFalse(self.updater(place=install.Installation('source')).auto)

    def test_the_old_question_does_not_come_back_with_every_start(self):
        path = self.data / version_notice.STATE_NAME
        path.write_text(json.dumps(dict(schema=1, enabled=True, checked_at=None, version='', notes='', skipped_version='')))
        updater = self.updater()
        service = desktop_updates.DesktopUpdates(self.data, current_version=OLD)
        self.addCleanup(service.close)
        with patch.object(updater, 'run'):
            service.bind(updater)
        self.assertFalse(version_notice._load(path)['enabled'])
        self.assertTrue(self.updater().auto)

    def test_how_often_it_asks(self):
        updater = self.updater()
        updater.look()
        self.assertFalse(updater._due(True))
        self.now += self_update.HOUR
        self.assertTrue(updater._due(True))
        self.assertFalse(updater._due(False))
        self.now += self_update.DAY
        self.assertTrue(updater._due(False))
        self.now -= 10 * self_update.DAY
        self.assertFalse(updater._due(False))
        self.now += self_update.DAY
        self.assertTrue(updater._due(False))

    def test_only_the_news_for_a_program_of_another_tool(self):
        for kind, command in (('pip', '-m pip install --upgrade https://github.com/'), ('pipx', 'pipx install --force '),
                              ('docker', 'docker compose pull'), ('scoop', 'scoop update')):
            updater = self.updater(place=install.Installation(kind))
            self.assertTrue(updater.auto)
            updater.look()
            status = updater.status()
            self.assertEqual((status['phase'], status['can_install']), ('available', False))
            self.assertIn(command, status['command'])
            with self.assertRaises(ValueError):
                updater.install()
        self.assertEqual({path for path, _ in self.github.asked}, {'/api'})

    def test_through_the_connection_or_not_at_all(self):
        view = dict(phase='connected', port=12345)
        app = SimpleNamespace(_unblock=SimpleNamespace(service=SimpleNamespace(
            connection=SimpleNamespace(view=lambda: view))))
        self.assertEqual(self_update.connection_port(app), 12345)
        used = []
        source = SimpleNamespace(latest=lambda proxy: used.append(proxy) or (OLD, ''))
        self.updater(source=source, port=lambda: self_update.connection_port(app)).look()
        self.assertEqual(used, ['http://127.0.0.1:12345'])
        view.update(phase='reconnecting')
        updater = self.updater(source=source, port=lambda: self_update.connection_port(app))
        updater.look()
        self.assertEqual((updater.status()['code'], len(used)), ('offline', 1))
        view.update(phase='paused')
        for hidden in (False, True):
            app._unblock.service.promise = SimpleNamespace(hidden_wish=lambda hidden=hidden: hidden)
            if not hidden:
                self.assertEqual(self_update.connection_port(app), 12345, 'the port serves during a pause too')
                continue
            with self.assertRaises(self_update.Problem):        # It leads directly then, and he agreed to that for his sites only.
                self_update.connection_port(app)
        del app._unblock.service.promise
        view.update(phase='stopped')
        self.assertIsNone(self_update.connection_port(app))
        self.assertIsNone(self_update.connection_port(SimpleNamespace()))

    def test_a_quiet_start_installs_what_the_last_end_did_not(self):
        updater = self.updater()
        updater.look()
        self.assertIsNone(self.updater().before_start(quiet=False))
        before = self.updater().before_start(quiet=True)
        with patch.object(self_update.SelfUpdate, '_came_up', return_value=True):
            before(['--background'], {})
        self.assertEqual(self.version(), NEW)
        self.assertEqual([args[1] for args in self.started], [['--background']])

    def test_a_full_disk_does_not_start_the_program_without_an_end(self):
        self.updater().look()
        before = self.updater().before_start(quiet=True)
        with patch.object(install, 'copy_data', side_effect=release.Problem('no_space')), \
                patch.object(desktop, '_write_json', side_effect=OSError(28, 'full')):
            before(['--background'], {})
            self.assertIsNone(self.updater().before_start(quiet=True))
        self.assertEqual((self.version(), len(self.started)), (OLD, 1))
        # Where nothing can be written from the beginning, nothing is tried, and the next one may.
        self.now += self_update.DAY + 1
        updater = self.updater()
        with patch.object(desktop, '_write_json', side_effect=OSError(28, 'full')):
            self.assertIsNone(updater.before_start(quiet=True))
        self.assertFalse(updater.held)
        self.assertIsNotNone(self.updater().before_start(quiet=True))

    def test_an_unexpected_mistake_starts_the_old_program(self):
        updater = self.updater(leave=lambda: True)
        updater.look()
        updater.install()
        self.assertTrue(updater.hold())
        with patch.object(install, 'copy_data', side_effect=RuntimeError('surprise')):
            self.assertEqual(updater.finish(['--no-browser']), 0)
        self.assertEqual((self.version(), len(self.started)), (OLD, 1))

    def test_an_appimage_starts_again_in_the_home_of_the_login(self):
        seen = {}
        before, folder = dict(os.environ), tempfile.gettempdir()
        layout = self.enterContext(patch.object(desktop, 'activate_portable'))
        try:
            os.environ.pop('XDG_CONFIG_HOME', None)
            os.environ.update({'HOME': str(self.home), self_update.SWITCH: 'off', 'PROXY_WORKBENCH_DATA': '/another/copy'})
            portable_profile.prepare(self.home / 'Workbench.AppImage.profile', [], linux=True)
            self.assertNotEqual(os.environ['HOME'], str(self.home))
            self.assertFalse(self.updater().auto)       # The word of an administrator counts here as well.
            with patch.object(self_update.subprocess, 'Popen', side_effect=lambda command, **options: seen.update(options)):
                self_update.start_program(self.place, [], dict(os.environ))
        finally:
            os.environ.clear()
            os.environ.update(before)
            tempfile.tempdir = folder
            portable_profile.login.clear()
        self.assertTrue(layout.called)
        self.assertEqual((seen['env']['HOME'], seen['cwd']), (str(self.home), str(self.home)))
        self.assertNotIn('XDG_CONFIG_HOME', seen['env'])
        self.assertNotIn('PROXY_WORKBENCH_DATA', seen['env'])

    def test_a_leftover_in_use_is_renamed_and_no_reason_to_fail(self):
        """A program that still runs cannot be deleted on Windows. Here the deletion is refused in its place."""
        stage = install.Exchange(self.place, NEW).stage
        (stage / install.OLD).mkdir(parents=True)
        (stage / install.OLD / self.program.name).write_bytes(b'still running')
        updater, real = self.updater(), shutil.rmtree

        def rmtree(path, **options):
            if Path(path) != stage or not list(stage.rglob('*' + self.program.name)):
                real(path, **options)
        updater.look()
        with patch.object(install.shutil, 'rmtree', rmtree):
            self.quit(updater)
        self.assertEqual(self.version(), NEW)
        self.assertEqual([item.read_bytes() for item in (stage / install.LEFT).iterdir()], [b'still running'])
        self.assertIn(OLD.encode(), (stage / install.OLD / self.program.name).read_bytes())

    def test_only_the_old_program_is_ended_and_only_when_it_stays(self):
        old = [[4242, 7, 'C:\\Programs\\gui.exe']]
        with patch.object(install, 'myself', return_value=old):
            updater = self.updater()
            updater.look()
            self.quit(updater)
        new, ended = self.updater(current=NEW), []
        self.assertEqual(new._state['installed']['old'], old)
        with patch.object(self_update, 'LINGER', .1), patch.object(install, 'end_old', side_effect=ended.append):
            new.confirm()
            end = time.monotonic() + 10
            while new._state['installed']['old'] and time.monotonic() < end:
                time.sleep(.02)
        self.assertEqual((ended, new._state['installed']['old'], self.left()), ([old], [], [self.program.name]))
        with patch.object(install, 'sys', SimpleNamespace(platform='win32')), patch.object(install.os, 'kill') as kill:
            for found, count in (((7, 'c:\\programs\\GUI.exe'), 1), ((8, 'C:\\Programs\\gui.exe'), 0), ((7, 'C:\\other.exe'), 0), (None, 0)):
                with self.subTest(found=found), patch.object(install, '_process', return_value=found), \
                        patch.object(install.os.path, 'normcase', str.lower):
                    kill.reset_mock()
                    self.assertEqual((install.end_old(old), kill.call_count), (count, count))

    def test_the_list_of_windows_is_found_under_the_number_of_the_installer(self):
        script = (Path(__file__).resolve().parents[3] / 'packaging/windows-installer.iss').read_text('utf-8')
        number = install.UNINSTALL.rsplit('\\', 1)[1].removesuffix('_is1')
        self.assertIn('AppId={' + number + '\n', script)

    def test_a_sealed_folder_stays_as_it_is(self):
        package = self.home / 'sealed' / 'proxy_workbench'
        package.mkdir(parents=True)
        (package.parent / install.SEAL).write_text('{}')
        with patch.object(desktop, 'PACKAGE', package):
            place = install.detect()
        self.assertEqual((place.kind, place.target, place.command(NEW)), ('other', None, ''))

    def test_a_start_in_the_middle_waits(self):
        layout = SimpleNamespace(cache=self.cache)
        self.assertFalse(self_update.wait_for_install(layout))
        updater = self.updater()
        updater.look()
        self.assertTrue(updater.hold())
        self.assertFalse(self.updater().hold())
        threading.Timer(.5, updater._lock.close).start()
        begin = time.monotonic()
        self.assertTrue(self_update.wait_for_install(layout))
        self.assertGreater(time.monotonic() - begin, .3)
        lock = self.cache / self_update.FOLDER / self_update.LOCK
        lock.chmod(0o400)               # Left behind by an administrator.
        if not os.access(lock, os.W_OK):
            begin = time.monotonic()
            self.assertFalse(self_update.wait_for_install(layout))
            self.assertLess(time.monotonic() - begin, 5)

    def test_the_portable_folder_of_windows(self):
        folder = self.home / 'portable'
        folder.mkdir()
        for name in (install.GUI, install.CLI, install.NOTE):
            (folder / name).write_bytes(b'old ' + name.encode())
        (folder / 'data').mkdir()
        (folder / 'data' / 'mine').write_text('kept')

        def pack(names):
            path = self.home / 'new.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                for name in names:
                    archive.writestr(name, 'new ' + name)
            return path

        place = install.Installation('windows-portable', folder / install.GUI, 'windows-x64-portable.zip')
        good = pack((install.GUI, install.CLI, install.NOTE))
        with patch.object(install, 'answers', return_value=False), self.assertRaises(release.Problem) as caught:
            install.Exchange(place, NEW).apply(good)
        self.assertEqual(caught.exception.code, 'does_not_start')
        rename, calls = os.rename, []

        def third(*args):               # The program runs, so the last file of the three cannot be exchanged.
            calls.append(args)
            if len(calls) == 5:
                raise PermissionError(13, 'in use')
            return rename(*args)

        with patch.object(install, 'answers', return_value=True):
            with patch.object(install.os, 'rename', side_effect=third), self.assertRaises(release.Problem) as caught:
                install.Exchange(place, NEW).apply(good)
            self.assertEqual(caught.exception.code, 'in_use')
            self.assertEqual({item.name: item.read_bytes()[:3] for item in folder.iterdir() if item.is_file()},
                             dict.fromkeys((install.GUI, install.CLI, install.NOTE), b'old'))
            exchange = install.Exchange(place, NEW)
            exchange.apply(good)
            self.assertEqual((folder / install.GUI).read_bytes(), b'new ' + install.GUI.encode())
            with patch.object(install.sys, 'platform', 'win32'):
                self.assertTrue(install.Exchange(place, NEW).restore())
            self.assertEqual((folder / install.GUI).read_bytes(), b'old ' + install.GUI.encode())
            exchange.forget()
            for names in ((install.GUI, install.CLI), (install.GUI, install.CLI, install.NOTE, '../evil')):
                with self.assertRaises(release.Problem) as caught:
                    install.Exchange(place, NEW).apply(pack(names))
                self.assertEqual(caught.exception.code, 'bad_release')
        self.assertEqual((folder / 'data' / 'mine').read_text(), 'kept')
        self.assertEqual(len(list(folder.iterdir())), 4)

    def test_the_network_component_goes_with_the_programs_of_windows(self):
        folder, names = self.home / 'portable', (install.GUI, install.CLI, install.NOTE)
        folder.mkdir()
        texts = ('mihomo-LICENSE.txt', 'mihomo-SOURCE.txt')
        old, new = 'mihomo-windows-amd64-v1.0.0.zip', 'mihomo-windows-amd64-v2.0.0.zip'
        for name in (*names, *texts, old):
            (folder / name).write_bytes(b'old')

        def pack(*names):
            path = self.home / 'new.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                for name in names:
                    archive.writestr(name, 'new')
            return path

        def held():
            return {item.name: item.read_bytes() for item in folder.iterdir() if item.is_file()}

        before, after = held(), dict.fromkeys((*names, *texts, new), b'new')
        place = install.Installation('windows-portable', folder / install.GUI, 'windows-x64-portable.zip')
        with patch.object(install, 'answers', return_value=True):
            exchange = install.Exchange(place, NEW)
            exchange.apply(pack(*names, *texts, new))
            self.assertEqual(held(), after)
            exchange.undo()
            self.assertEqual(held(), before)
            install.Exchange(place, NEW).apply(pack(*names, *texts, new))
            with patch.object(install.sys, 'platform', 'win32'):        # The new version never came up.
                self.assertTrue(install.Exchange(place, NEW).restore())
            self.assertEqual({name: held()[name] for name in before}, before)
            for wrong in ('mihomo.exe', 'core/' + new, 'mihomo-../x.zip'):
                with self.assertRaises(release.Problem) as caught:
                    install.Exchange(place, NEW).apply(pack(*names, *texts, wrong))
                self.assertEqual(caught.exception.code, 'bad_release')

    def test_a_failed_setup_gives_the_old_component_back(self):
        folder = self.home / 'app'
        folder.mkdir()
        before = {install.GUI: b'old', install.CLI: b'old', 'mihomo-windows-amd64-v1.0.0.zip': b'old component'}
        for name, content in before.items():
            (folder / name).write_bytes(content)

        def setup(command, **options):          # The installer deletes the old component before it copies the new one.
            (folder / 'mihomo-windows-amd64-v1.0.0.zip').unlink()
            (folder / install.GUI).write_bytes(b'new')
            return SimpleNamespace(returncode=5, stdout=b'')

        place = install.Installation('windows-setup', folder / install.GUI, 'windows-x64-setup.exe')
        with patch.object(install, '_run', setup), self.assertRaises(release.Problem):
            install.Exchange(place, NEW).apply(self.home / 'setup.exe')
        self.assertEqual({item.name: item.read_bytes() for item in folder.iterdir()}, before)

    def test_the_installer_of_windows(self):
        folder = self.home / 'app'
        folder.mkdir()
        for name in (install.GUI, install.CLI):
            (folder / name).write_bytes(b'old')
        place = install.Installation('windows-setup', folder / install.GUI, 'windows-x64-setup.exe')
        seen = []

        def setup(code, body=b'new'):
            def run(command, **options):
                seen.append((command, (folder / install.GUI).read_bytes()))
                if body:
                    (folder / install.GUI).write_bytes(body)
                    (folder / install.CLI).write_bytes(body)
                return None if code is None else SimpleNamespace(returncode=code, stdout=b'')
            return run

        for code, answer, problem in ((None, True, 'system_refuses'), (5, True, 'in_use'), (0, False, 'does_not_start')):
            with patch.object(install, '_run', setup(code)), patch.object(install, 'answers', return_value=answer):
                with self.assertRaises(release.Problem) as caught:
                    install.Exchange(place, NEW).apply(self.home / 'setup.exe')
            self.assertEqual(caught.exception.code, problem)
            self.assertEqual({item.name: item.read_bytes() for item in folder.iterdir()},
                             {install.GUI: b'old', install.CLI: b'old'})
        with patch.object(install, '_run', setup(0)), patch.object(install, 'answers', return_value=True):
            install.Exchange(place, NEW).apply(self.home / 'setup.exe')
        self.assertEqual((folder / install.GUI).read_bytes(), b'new')
        command, during = seen[-1]
        self.assertEqual(during, b'old')        # The name of the program is there at every moment.
        self.assertIn(f'/DIR={folder}', command)
        self.assertTrue({'/VERYSILENT', '/PWBUPDATE=1', '/NOCLOSEAPPLICATIONS'} <= set(command))

    def test_the_menu_and_the_page(self):
        updater = self.updater()
        service = desktop_updates.DesktopUpdates(self.data, current_version=OLD)
        self.addCleanup(service.close)
        with patch.object(updater, 'run'):
            service.bind(updater)
        updater.look()
        own = service.status()['own']
        self.assertEqual((own['phase'], service.status()['enabled']), ('ready', False))
        service.action({'action': 'self-configure', 'enabled': False})
        self.assertFalse(service.status()['own']['auto'])
        base = dict(headline='', run={}, pool=dict(available=0, in_use=0, expired=0), autostart={}, platform={},
                    vault={}, url='http://127.0.0.1/', available_version=NEW)
        actions = lambda **more: [item.get('action') for item in tray_menu(dict(base, **more))]     # noqa: E731
        self.assertIn('update', actions(update_ready=True))
        self.assertIn('version', actions())


@unittest.skipUnless(sys.platform == 'win32', 'the processes of Windows')
class OldProgram(unittest.TestCase):
    """A copy of Python stands in for an old program that does not end."""

    def test_a_program_that_hangs_is_ended_and_its_file_can_go(self):
        import subprocess
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            stage = Path(folder) / 'stage'
            (stage / install.OLD).mkdir(parents=True)
            program = stage / install.OLD / install.GUI
            shutil.copyfile(Path(os.environ['SystemRoot']) / 'System32/PING.EXE', program)
            hangs, other = [subprocess.Popen([str(program), '-n', '600', '127.0.0.1'], stdout=subprocess.DEVNULL) for _ in range(2)]
            self.addCleanup(lambda: [item.kill() for item in (hangs, other) if item.poll() is None])
            found = install._process(hangs.pid)
            self.assertTrue(os.path.samefile(found[1], program))
            self.assertEqual(install.end_old([[hangs.pid, found[0] + 1, found[1]], [hangs.pid, found[0], found[1] + 'x']]), 0)
            self.assertIsNone(hangs.poll())
            # In use, so it moves aside and the next exchange has its place.
            install._folder(stage.parent, stage.name)
            self.assertFalse(program.exists())
            self.assertEqual(len(list((stage / install.LEFT).iterdir())), 1)
            self.assertEqual(install.end_old([[hangs.pid, *install._process(hangs.pid)]]), 1)
            hangs.wait(20)
            self.assertIsNone(other.poll(), 'the other one was never named')
            self.assertIsNone(install._process(hangs.pid), 'ended, although its handle is still held here')
            other.kill()
            other.wait(20)
            time.sleep(.5)
            install._folder(stage.parent, stage.name)
            self.assertEqual(list(stage.iterdir()), [])

    def test_this_process_knows_itself(self):
        rows = install.myself()
        self.assertEqual(rows[0][0], os.getpid())
        self.assertEqual(install.end_old(rows[:1]), 0, 'never itself')


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('hdiutil'), 'needs the disk images of macOS')
class Mac(unittest.TestCase):
    def app(self, folder, version):
        import plistlib
        bundle = folder / install.APP
        program = bundle / 'Contents/MacOS' / install.PRODUCT_NAME
        program.parent.mkdir(parents=True)
        program.write_bytes(script(version))
        program.chmod(0o755)
        (bundle / 'Contents/Info.plist').write_bytes(plistlib.dumps(dict(
            CFBundleIdentifier='org.proxyworkbench.app', CFBundleShortVersionString=version,
            CFBundleExecutable=install.PRODUCT_NAME)))
        return bundle

    def test_gatekeeper_decides(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder).resolve()
            current = self.app(home / 'Applications', OLD)
            self.app(home / 'image', NEW)
            image = home / 'new.dmg'
            self.assertIsNotNone(install._tool('/usr/bin/hdiutil', 'create', '-quiet', '-srcfolder', home / 'image',
                                               '-volname', 'Update test', image))
            install.quarantine(image)
            self.assertIn(b'0081', install._tool('/usr/bin/xattr', '-p', 'com.apple.quarantine', image).stdout)
            place = install.Installation('macos-app', current, 'macos-arm64.dmg')
            # Nobody has signed this one, so the system refuses, and the person gets the file.
            self.assertFalse(install.mac_ready(image, place, NEW))
            with self.assertRaises(release.Problem) as caught:
                install.Exchange(place, NEW).apply(image)
            self.assertEqual(caught.exception.code, 'system_refuses')
            facts = current / 'Contents/Info.plist'
            self.assertIn(OLD.encode(), facts.read_bytes())
            with patch.object(install, 'mac_accepts', return_value=True):
                self.assertTrue(install.mac_ready(image, place, NEW))
                exchange = install.Exchange(place, NEW)
                exchange.apply(image)
                self.assertIn(NEW.encode(), facts.read_bytes())
                self.assertTrue(install.Exchange(place, NEW).restore())
                self.assertIn(OLD.encode(), facts.read_bytes())
                exchange.forget()
                with self.assertRaises(release.Problem) as caught:
                    install.Exchange(place, '9.2.0').apply(image)
                self.assertEqual(caught.exception.code, 'bad_release')
            self.assertEqual([item.name for item in current.parent.iterdir()], [install.APP])


if __name__ == '__main__':
    unittest.main()
