"""Independent B25 control: grant revocation races, data locks, and neighbor isolation."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io, os, socket, socketserver, sqlite3, tempfile, threading, time, unittest
from pathlib import Path
from unittest.mock import patch
import httpx
from proxy_workbench.vpn.sharing import usage as device_usage, grants as vpn_grants
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture

PASSED = ('passed', 4, None, 'passed', 12, None)
CONNECT_REQ = b'CONNECT service.invalid:443 HTTP/1.1\r\nHost: service.invalid:443\r\n\r\n'


class _EchoUpstream(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(4)
        try:
            head = self.rfile.readline()
            while self.rfile.readline() not in (b'', b'\r\n'): pass
            if head.startswith(b'CONNECT '):
                self.wfile.write(b'HTTP/1.1 200 OK\r\n\r\n')
                while block := self.rfile.read1(1024): self.wfile.write(block)
        except OSError: pass


class ListenerGrantLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.sink = self.enterContext(socketserver.ThreadingTCPServer(('127.0.0.1', 0), _EchoUpstream))
        worker = threading.Thread(target=self.sink.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        worker.start(); self.addCleanup(worker.join, 2); self.addCleanup(self.sink.shutdown)
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        with patch.dict(os.environ, {'PROXY_WORKBENCH_VPN_PREVIEW': '1'}):
            self.server = ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.desk = self.server.app.personal
        self.desk._factory = lambda: None

    def _api(self, route, /, *, code=200, client=None, **body):
        resp = (client or self.server.client).post('/api/personal/' + route, json=body)
        if code is not None: self.assertEqual(resp.status_code, code, resp.text[:160])
        return resp.status_code, resp.json()

    def _cli(self, mod, *args):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            try: rc = mod.main(['--data', str(self.home), *args])
            except SystemExit as exc: rc = exc.code
        return rc, buf.getvalue()

    def _client(self):
        return self.enterContext(httpx.Client(base_url=self.server.client.base_url,
                                             headers=self.server.client.headers, trust_env=False, timeout=10))

    def _prepare(self, desk=None, *, storage='session'):
        entry = f'http://alice:private-pass@private.invalid:{self.sink.server_address[1]}'
        call = desk.handle if desk else (lambda a, b: self._api(a, **b)[1])
        item = call('import', dict(ticket=call('preview', dict(text=entry))['ticket'],
                                   storage=storage, provider='Synthetic', limit_mb=1))['items'][0]
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            call('check', dict(ids=[item['id']], target='https://service.invalid/ready'))
            (desk or self.desk).worker.join(3)
        return item

    def _issue(self, item):
        sel = [{'id': item['id'], 'revision': item['revision'], 'storage': item['storage']}]
        gid = self._api('vpn-preview', action='issue', selection=sel, confirm=True, format='links',
                        minutes=15, include_credentials=False, confirm_credentials=False)[1]['grant']['id']
        self.assertEqual(self._cli(device_usage, '--json', 'set-limit', '--device', gid, '--limit-bytes', '65536', '--confirm')[0], 0)
        return gid

    def _echo(self, sock, payload):
        sock.sendall(payload); buf = bytearray()
        while len(buf) < len(payload) and (chunk := sock.recv(len(payload) - len(buf))): buf.extend(chunk)
        return bytes(buf) == payload

    def _tunnel(self, port, payload, *, timeout=3.0, keep=True):
        try:
            sock = socket.create_connection(('127.0.0.1', port), timeout=timeout)
            sock.settimeout(timeout); sock.sendall(CONNECT_REQ); head = b''
            while b'\r\n\r\n' not in head and (chunk := sock.recv(1024)): head += chunk
            ok = b' 200 ' in head and self._echo(sock, payload)
        except OSError:
            if keep: raise
            return False
        if not keep: sock.close(); return ok
        self.enterContext(sock); self.assertTrue(ok); return sock

    def _assert_cut_within(self, sock, port, deadline):
        sock.settimeout(max(0.1, deadline - time.monotonic()))
        try: self.assertEqual(sock.recv(16), b'', 'active tunnel continued passing bytes after revoke')
        except TimeoutError: self.fail('active TCP tunnel stayed open past 3s after revoke without status calls')
        except OSError: pass
        while time.monotonic() < deadline and self._tunnel(port, b'probe', timeout=0.6, keep=False): time.sleep(0.05)
        self.assertFalse(self._tunnel(port, b'probe', timeout=0.6, keep=False), 'new TCP connection still passed')

    def test_api_revoke_race_with_grant_change_keeps_unmetered_neighbor_alive(self):
        item = self._prepare(); g1 = self._issue(item)
        port = int(self._api('connect', ids=[item['id']], confirm=True, device_id=g1)[1]['listener']['url'].rsplit(':', 1)[1])
        neighbor = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(neighbor.close)
        n_port = int(neighbor.handle('connect', dict(ids=[self._prepare(neighbor)['id']], confirm=True))['listener']['url'].rsplit(':', 1)[1])
        tun_m, tun_n = self._tunnel(port, b'before-m'), self._tunnel(n_port, b'before-n')
        barrier, results, c1, c2 = threading.Barrier(3), {}, self._client(), self._client()
        def do_revoke():
            barrier.wait(timeout=3)
            for _ in range(20):
                st, _ = self._api('vpn-preview', code=None, client=c1, action='revoke', id=g1, confirm=True)
                if st == 200: return results.__setitem__('rev', st)
                time.sleep(0.02)
            results['rev'] = st
        threads = [threading.Thread(target=do_revoke),
                   threading.Thread(target=lambda: (barrier.wait(timeout=3), results.__setitem__('ren', self._api(
                       'vpn-preview', code=None, client=c2, action='renew', id=g1, minutes=30, confirm=True)[0]))),
                   threading.Thread(target=lambda: (barrier.wait(timeout=3), results.__setitem__('cli', self._cli(
                       device_usage, '--json', 'renew', '--device', g1, '--ttl', '3600', '--confirm')[0])))]
        for t in threads: t.start()
        for t in threads: t.join(5)
        self.assertEqual(results.get('rev'), 200)
        self.assertIn(results.get('ren'), (200, 400, 409))
        self.assertIn(results.get('cli'), (0, 1))
        self._assert_cut_within(tun_m, port, time.monotonic() + 3.0)
        self.assertTrue(self._echo(tun_n, b'still-up') and self._tunnel(n_port, b'probe', timeout=0.6, keep=False))
        self._issue(item)  # Replacement grant for same access must not revive old listener.
        self.assertFalse(self._tunnel(port, b'probe', timeout=0.6, keep=False))
        self.assertEqual(self._cli(device_usage, '--json', 'set-limit', '--device', g1, '--limit-bytes', '9999', '--confirm')[0], 1)
        _, disc = self._api('disconnect'); self.assertIsNone(disc['listener'])
        row, = device_usage.DeviceUsageStore(self.home).sessions(device_id=g1)
        self.assertEqual((row['state'], row['total_bytes'] >= 2 * len(b'before-m'),
                          row['total_bytes']), ('settled', True, sum(i['traffic_bytes'] for i in disc['items'])))
        self.assertEqual(self._api('connect', code=400, ids=[item['id']], confirm=True, device_id=g1)[1]['code'], 'device_denied')

    def test_cli_revoke_race_with_db_lock_and_vault_lock(self):
        storage = 'file' if file_vault.supported() else 'session'
        if storage == 'file': self._api('vault-create', password='synthetic-only-passphrase', confirm=True)
        item = self._prepare(storage=storage); g1 = self._issue(item)
        port = int(self._api('connect', ids=[item['id']], confirm=True, device_id=g1)[1]['listener']['url'].rsplit(':', 1)[1])
        tun, locked = self._tunnel(port, b'before-lock'), threading.Event()
        def hold_lock():
            with closing(sqlite3.connect(self.home / 'vpn-grants' / 'grants.sqlite3', timeout=5)) as conn:
                conn.execute('BEGIN EXCLUSIVE'); locked.set(); time.sleep(0.25); conn.rollback()
        t = threading.Thread(target=hold_lock); t.start(); self.assertTrue(locked.wait(2))
        rc, out = self._cli(vpn_grants, 'revoke', g1); t.join(3)
        self.assertEqual(rc, 0, out)
        self._assert_cut_within(tun, port, time.monotonic() + 3.0)
        self._api('disconnect')
        row, = device_usage.DeviceUsageStore(self.home).sessions(device_id=g1)
        self.assertEqual((row['state'], row['total_bytes'] >= 2 * len(b'before-lock')), ('settled', True))
        if storage == 'file':
            self._api('vault-lock'); self._api('vault-unlock', password='synthetic-only-passphrase')
            self.assertEqual(self._api('connect', code=400, ids=[item['id']], confirm=True, device_id=g1)[1]['code'], 'device_denied')

    def test_connect_vs_cli_revoke_race_never_leaves_live_listener(self):
        item, barrier, outcome, c1 = self._prepare(), threading.Barrier(2), {}, self._client()
        g1 = self._issue(item)
        t1 = threading.Thread(target=lambda: (barrier.wait(timeout=3), outcome.__setitem__(
            'conn', self._api('connect', code=None, client=c1, ids=[item['id']], confirm=True, device_id=g1))))
        t2 = threading.Thread(target=lambda: (barrier.wait(timeout=3), outcome.__setitem__('rev', self._cli(vpn_grants, 'revoke', g1))))
        t1.start(); t2.start(); t1.join(5); t2.join(5)
        self.assertEqual(outcome['rev'][0], 0)
        status, payload = outcome['conn']
        if status == 200:
            port, deadline = int(payload['listener']['url'].rsplit(':', 1)[1]), time.monotonic() + 3.0
            while time.monotonic() < deadline and self._tunnel(port, b'probe', timeout=0.6, keep=False): time.sleep(0.05)
            self.assertFalse(self._tunnel(port, b'probe', timeout=0.6, keep=False)); self._api('disconnect')
        else:
            self.assertEqual((status, payload['code']), (400, 'device_denied'))
        self.assertEqual(device_usage.DeviceUsageStore(self.home).sessions(device_id=g1, state='open'), [])
        self.assertEqual(self._api('connect', code=400, ids=[item['id']], confirm=True, device_id=g1)[1]['code'], 'device_denied')
