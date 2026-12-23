"""The missing part of the application from a real local server that cuts, across presses and restarts."""
import errno
import gzip
import hashlib
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import distribution as dist
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network


TARGET, CORE = 'linux-amd64', os.urandom(60_000)
ASSET = '/github-production-release-asset/1/abc'

#: The same download in a process of its own, which the test kills.
CHILD = '''
import sys
from tests.vpn import test_core_download as here
here.point_to(int(sys.argv[1]), here.Path(sys.argv[2]))
here.dist.install(here.Path(sys.argv[3]), download=True, progress=lambda done, total: print(done, flush=True))
'''


class Server(ThreadingHTTPServer):
    """GitHub: a redirect, then the file. `cuts` are the bytes that each answer sends before the line breaks."""
    daemon_threads = True

    def __init__(self, body):
        super().__init__(('127.0.0.1', 0), Handler)
        self.body, self.cuts, self.asked, self.ranges, self.pause, self.other = body, [], [], True, 0, None
        threading.Thread(target=self.serve_forever, kwargs=dict(poll_interval=.02), daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *_):
        pass

    def do_GET(self):
        server, asked = self.server, self.headers.get('Range')
        if self.path.startswith('/MetaCubeX/'):
            self.send_response(302)
            self.send_header('Location', 'https://objects.githubusercontent.com' + ASSET)
            self.send_header('Content-Length', '0')
            return self.end_headers()
        server.asked.append(asked)
        body, total = server.other or server.body, len(server.body)
        begin = int(re.fullmatch(r'bytes=(\d+)-', asked)[1]) if asked and server.ranges else 0
        if begin >= total:
            self.send_response(416)
            self.send_header('Content-Length', '0')
            return self.end_headers()
        self.send_response(206 if begin else 200)
        if begin:
            self.send_header('Content-Range', f'bytes {begin}-{total - 1}/{total}')
        self.send_header('Content-Length', str(total - begin))
        self.end_headers()
        end = begin + server.cuts.pop(0) if server.cuts else total
        for start in range(begin, min(end, total), 1000):
            self.wfile.write(body[start:min(start + 1000, end)])
            self.wfile.flush()
            time.sleep(server.pause)
        if end < total:
            self.close_connection = True
            self.connection.shutdown(2)


def point_to(port, manifest):
    """Every host of the download is the local server, and the archive is the one that this server has."""
    class Local(HTTPConnection):
        def __init__(self, host, port_=None, timeout=None):
            super().__init__('127.0.0.1', port, timeout=timeout)
    dist.HTTPSConnection, dist._MANIFEST, dist._CHUNK, dist.sleep = Local, manifest, 1000, lambda seconds: None
    dist._target = lambda: TARGET


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private Windows mkdir support')
class AcrossPresses(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data, self.manifest = home / 'data', home / 'pins.json'
        for name in ('HTTPSConnection', '_MANIFEST', '_CHUNK', 'sleep', '_target'):
            self.enterContext(patch.object(dist, name, getattr(dist, name)))
        self.server = Server(gzip.compress(CORE))
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.size, self.seen = len(self.server.body), []
        self.release()
        point_to(self.server.server_port, self.manifest)

    def release(self, version='v1.0.0'):
        body = self.server.body
        info = dict(archive=f'mihomo-{TARGET}-{version}.gz', archive_size=len(body), archive_sha256=hashlib.sha256(body).hexdigest(),
                    size=len(CORE), sha256=hashlib.sha256(CORE).hexdigest(), member=None)
        self.manifest.write_text(json.dumps(dict(version=version, targets={TARGET: info}, previous=None)), 'utf-8')

    def press(self, stop=None, **more):
        """One press. `stop(done)` ends it as a cancelled job does."""
        self.seen, self.server.asked = [], []

        def progress(done, total):
            self.assertEqual(total, self.size)
            self.seen.append(done)
            if stop and stop(done):
                raise VpnError('cancelled')
        return dist.install(self.data, download=True, progress=progress, **more)

    def broken(self, *cuts, code='download_failed'):
        self.server.cuts = [*cuts, 0, 0, 0]
        with self.assertRaisesRegex(VpnError, code):
            self.press()

    def parts(self):
        return {path.name.split('-')[0]: path.stat().st_size for path in (self.data / 'vpn-core').glob('.part-*')}

    def installed(self):
        self.assertEqual((dist.resolve(self.data).read_bytes(), self.parts()), (CORE, {}))

    def test_the_next_press_goes_on_where_the_last_one_was_cut(self):
        self.broken(20_000, 5000)
        self.assertEqual((self.server.asked[:3], self.parts()), ([None, 'bytes=20000-', 'bytes=25000-'], {'.part': 25_000}))
        self.broken(10_000)
        self.assertEqual((self.server.asked[0], self.seen[0], self.parts()), ('bytes=25000-', 25_000, {'.part': 35_000}))
        self.press()
        self.assertEqual((self.server.asked, self.seen[0], self.seen[-1]), (['bytes=35000-'], 35_000, self.size))
        self.installed()

    def test_it_goes_on_after_the_application_was_killed(self):
        self.server.pause = .02
        child = subprocess.Popen([sys.executable, '-c', CHILD, str(self.server.server_port), self.manifest, self.data],
                                 cwd=Path(__file__).parents[2], stdout=subprocess.PIPE, text=True)
        try:
            while int(child.stdout.readline()) < 15_000:
                pass
        finally:
            child.kill()
            child.communicate()
        kept = self.parts()['.part']
        self.assertGreaterEqual(kept, 15_000)
        self.server.pause = 0
        self.press()
        self.assertEqual((self.server.asked, self.seen[0]), ([f'bytes={kept}-'], kept))
        self.installed()

    def test_a_cancelled_press_keeps_its_bytes(self):
        with self.assertRaisesRegex(VpnError, 'cancelled'):
            self.press(stop=lambda done: done >= 12_000)
        self.assertEqual(self.parts(), {'.part': 12_000})
        self.press()
        self.assertEqual(self.server.asked, ['bytes=12000-'])
        self.installed()

    def test_a_press_while_the_cancelled_one_still_ends(self):
        """Its thread may wait for a silent server. The new one reads what is there and takes the file over later."""
        waiting, go = threading.Event(), threading.Event()

        def hold(done, total):
            if done >= 9000:
                waiting.set()
                go.wait(10)
                raise VpnError('cancelled')
        old = threading.Thread(target=lambda: self.assertRaises(VpnError, dist.install, self.data, download=True, progress=hold))
        old.start()
        self.assertTrue(waiting.wait(10))

        def stop(done):
            if done == 15_000:
                go.set()
                old.join(10)
            return done >= 20_000
        with self.assertRaisesRegex(VpnError, 'cancelled'):
            self.press(stop=stop)
        self.assertEqual((self.seen[0], self.server.asked, self.parts()), (9000, ['bytes=9000-'], {'.part': 20_000}))
        self.press()
        self.assertEqual(self.server.asked, ['bytes=20000-'])
        self.installed()

    def test_a_server_that_cannot_continue_begins_again(self):
        self.broken(20_000)
        self.server.ranges = False
        self.server.cuts = [30_000]
        self.press()
        self.assertEqual(self.server.asked, ['bytes=20000-', 'bytes=30000-'])
        self.assertEqual(self.seen[:2], [20_000, 1000])
        self.installed()

    def test_wrong_bytes_of_an_earlier_press_are_not_a_dead_end(self):
        self.broken(20_000)
        part, = (self.data / 'vpn-core').glob('.part-*')
        part.write_bytes(bytes(20_000))
        self.press()
        self.assertEqual(self.server.asked, ['bytes=20000-', None])
        self.assertIn(0, self.seen)
        self.installed()

    def test_a_wrong_file_of_the_server_is_refused_and_not_kept(self):
        self.server.other = bytes(self.size)
        with self.assertRaisesRegex(VpnError, 'archive_mismatch'):
            self.press()
        self.assertEqual((self.server.asked, self.parts()), ([None], {}))
        self.server.other = None
        self.press()
        self.assertEqual(self.server.asked, [None])
        self.installed()

    def test_everything_was_here_and_only_the_last_step_missing(self):
        with patch.object(dist, '_unpack', side_effect=OSError(errno.ENOSPC, 'full')), self.assertRaisesRegex(VpnError, 'storage_error'):
            self.press()
        self.assertEqual(self.parts(), {'.part': self.size})
        self.press()
        self.assertEqual((self.server.asked, self.seen), ([], [self.size]))
        self.installed()

    def test_a_full_disk_and_a_strange_file_do_not_stop_the_download(self):
        self.broken(20_000)
        part, = (self.data / 'vpn-core').glob('.part-*')
        with patch.object(dist._Kept, '_reach', side_effect=OSError(errno.ENOSPC, 'full')):
            self.press()
        self.assertEqual(self.server.asked, [None])
        self.installed()
        if os.name == 'posix':
            strange = self.data.parent / 'mine'
            strange.write_bytes(b'mine')
            part.symlink_to(strange)
            self.press()
            self.assertEqual((self.server.asked, strange.read_bytes()), ([None], b'mine'))
            self.installed()

    def test_the_beginning_of_another_version_is_removed(self):
        self.broken(20_000)
        self.server.body = gzip.compress(CORE, 1)
        self.size = len(self.server.body)
        self.release('v1.0.1')
        self.broken(5000)
        self.assertEqual((self.server.asked[0], len(self.parts()), self.parts()), (None, 1, {'.part': 5000}))
        self.press()
        self.installed()


if __name__ == '__main__':
    unittest.main()
