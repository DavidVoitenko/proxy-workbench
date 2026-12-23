"""Acceptance probe for two disposable Linux guests sharing one virtual USB disk.

See docs/program/portable.md (N32). This never formats or mounts a device. The guest
harness supplies synthetic inputs, an empty HOME, an X display and the mount.
"""
import ctypes
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest


STEP = os.getenv('PWB_TEST_USB215')
LAB = Path('/lab')


@unittest.skipUnless(sys.platform == 'linux' and STEP in ('A', 'B'), 'needs isolated Linux USB guests')
class PortableUSB(unittest.TestCase):
    def command(self, *args):
        return json.loads(subprocess.check_output([self.image, *args], timeout=30))

    def test_move(self):
        self.assertNotEqual(os.geteuid(), 0)
        self.assertEqual(os.listdir('/sys/class/net'), ['lo'])
        mount = Path(os.environ['PWB_TEST_MOUNT215'])
        self.assertTrue(mount.is_mount())
        self.assertRegex(str(Path('/sys/block/sda').resolve()), '/usb[0-9]+/')
        self.assertEqual(mount.stat().st_dev, Path('/dev/sda').stat().st_rdev)
        self.assertEqual(list(Path.home().iterdir()), [])
        # Catch even writes removed before --quit.
        libc = ctypes.CDLL(None)
        fd = libc.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
        self.assertGreaterEqual(fd, 0)
        self.addCleanup(os.close, fd)
        self.assertGreaterEqual(libc.inotify_add_watch(fd, os.fsencode(Path.home()), 0x3ce), 0)
        self.image = mount / 'Kit' / 'Proxy Workbench.AppImage'
        data = Path(str(self.image) + '.profile') / 'data'
        if STEP == 'A':
            self.assertFalse(self.image.exists())
            shutil.copyfile(LAB / 'image', self.image)
            self.image.chmod(0o700)
        else:
            self.assertFalse((LAB / 'image').exists())
            self.assertTrue((data / 'personal.pwv').is_file())
        self.assertFalse(self.image.is_symlink())
        with self.image.open('rb') as stream:
            checksum = hashlib.file_digest(stream, 'sha256').hexdigest()
        self.assertEqual(checksum, os.environ['PWB_TEST_IMAGE_SHA256'])
        print('IMAGE', checksum)
        report = self.command('--print-paths')
        self.assertTrue(report['frozen'] and report['writable'])
        layout = report['layout']
        self.assertEqual(layout['mode'], 'portable')
        for key, path in [('data', data), ('cache', data / 'cache'), ('logs', data / 'logs')]:
            self.assertEqual(layout[key], str(path))
        print('LAYOUT', layout)
        if STEP == 'A':
            self.assertEqual(self.command('profile', 'list', '--json'), [])
            gallery = LAB / 'service-basic.json'
            digest = hashlib.sha256(gallery.read_bytes()).hexdigest()
            self.command('profile-gallery', 'install', gallery, '--db', data, '--confirm-sha256', digest, '--json')
        profiles = self.command('profile', 'list', '--json')
        self.assertEqual(len(profiles), 1)
        receipt = self.image.parent / 'expected.json'
        machine = Path('/etc/machine-id').read_text().strip()
        if STEP == 'A':
            with receipt.open('x') as out:
                json.dump(dict(profiles=profiles, machine=machine, mount=str(mount)), out)
        else:
            expected = json.loads(receipt.read_text())
            self.assertNotEqual(expected['machine'], machine)
            self.assertNotEqual(expected['mount'], str(mount))
            self.assertFalse(Path(expected['mount']).exists())
            self.assertEqual(profiles, expected['profiles'])
        print('PROFILE', profiles[0]['profile_id'], profiles[0]['digest'])
        key = (LAB / 'key').read_text()
        secret = hashlib.sha256(key.encode()).hexdigest()
        for attempt in range(2):
            self.desktop(key, secret, create=STEP == 'A' and attempt == 0)
            self.assertEqual(self.command('profile', 'list', '--json'), profiles)
            for path in data.rglob('*'):
                if path.is_file():
                    raw = path.read_bytes()
                    self.assertFalse(key.encode() in raw or secret.encode() in raw)
            self.assertEqual(list(Path.home().iterdir()), [])
            with self.assertRaises(BlockingIOError):
                os.read(fd, 4096)
            print('RESTART_OK', STEP, attempt, 'HOME_CLEAN VAULT_OK')

    def request(self, route, **payload):
        connection = http.client.HTTPConnection('127.0.0.1', self.port, timeout=15)
        try:
            connection.request('POST' if route else 'GET', '/' + route,
                               json.dumps(payload) if route else None, self.headers)
            reply = connection.getresponse()
            self.assertEqual(reply.status, 200, route)
            body = reply.read()
            return json.loads(body) if route else body
        finally:
            connection.close()

    def desktop(self, key, secret, *, create):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        opened = folder / 'opened'
        opened.write_text('')
        browser = folder / 'record'
        browser.write_text('#!/bin/sh\necho "$1" > "${0%/*}/opened"\n')
        browser.chmod(0o700)
        with subprocess.Popen([self.image], env=dict(os.environ, BROWSER=str(browser))) as app:
            try:
                deadline = time.monotonic() + 30
                while not opened.stat().st_size:
                    self.assertIsNone(app.poll())
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.05)
                url = opened.read_text().strip()
                self.assertRegex(url, r'^http://127\.0\.0\.1:[0-9]+/$')
                self.port = int(url.split(':')[-1].strip('/'))
                mounts = Path('/proc/self/mountinfo').read_text()
                self.assertRegex(mounts, rf' ro,.* - fuse\.Proxy.*user_id={os.geteuid()},')
                print('FUSE', next(line for line in mounts.splitlines() if ' - fuse.Proxy' in line))
                self.headers = {'Content-Type': 'application/json', 'Origin': url[:-1],
                                'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'same-origin',
                                'Sec-Fetch-Dest': 'empty', 'X-Workbench-Request': 'gui'}
                self.assertTrue(b'<title>Proxy Workbench</title>' in self.request(''))
                self.headers['X-Workbench-Session'] = self.request('api/session')['session']
                if create:
                    self.request('api/personal/vault-create', password=key, confirm=True)
                    plan = self.request('api/personal/preview', text=f'fixture.invalid:8080:fixture:{secret}')
                    self.request('api/personal/import', ticket=plan['ticket'], storage='file')
                else:
                    self.assertFalse(self.request('api/personal/list')['items'])
                    self.request('api/personal/vault-unlock', password=key)
                item, = self.request('api/personal/list')['items']
                self.assertEqual(item['storage'], 'file')
                result = self.request('api/personal/export', ids=[item['id']], include_credentials=True, confirm=True)
                self.assertTrue(secret in result['content'])
                self.request('api/personal/vault-lock')
            finally:
                try:
                    if app.poll() is None:
                        subprocess.run([self.image, '--quit'], check=True, timeout=30)
                    self.assertEqual(app.wait(timeout=15), 0)
                finally:
                    if app.poll() is None:
                        app.kill()
        deadline = time.monotonic() + 10
        while ' - fuse.Proxy' in Path('/proc/self/mountinfo').read_text():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.05)


if __name__ == '__main__':
    unittest.main()
