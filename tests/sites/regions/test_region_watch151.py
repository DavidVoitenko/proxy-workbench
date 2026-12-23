"""Real HTTPS watch through two non-forwarding loopback groups and Chrome."""
import base64
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from functools import partial
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
import socket
import ssl
import threading
import time
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from proxy_workbench import __main__ as entry
from proxy_workbench.sites.regions import run as region_run
from proxy_workbench.base.browser_origin import confirmed_origin
from tests.sites.regions import test_region_run as fixtures
from tests.network.corporate.test_corporate_ca import issue, pem, private_key


START, STORE, ECHO = 'start.watch.invalid', 'store.watch.invalid', 'echo.watch.invalid'
# These strings are only CONNECT labels. The listeners have no upstream sockets.
PINS = {START: '5.9.10.11', STORE: '5.9.10.12', ECHO: '5.9.10.13'}
EXITS = {'DE': '5.9.10.1', 'FR': '5.9.10.2'}
LINK = '/begin?source=StartCanary'
CART = '/cart?variant=FirstCanary'
OTHER = '/cart?variant=NextCanary'


def _tls(folder):
    root, signer = issue('Temporary watch CA')
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, START)]))
            .issuer_name(root.subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(name) for name in PINS]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), critical=False)
            .sign(signer, hashes.SHA256()))
    ca, chain, secret = folder / 'ca.pem', folder / 'leaf.pem', folder / 'key.pem'
    ca.write_bytes(pem((root, signer)))
    chain.write_bytes(pem((cert, key)))
    with os.fdopen(os.open(secret, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as stream:
        stream.write(private_key((cert, key)))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(chain, secret)
    spki = key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return context, ca, base64.b64encode(hashlib.sha256(spki).digest()).decode('ascii')


class Group(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_CONNECT(self):
        self.server.tunnels.append(self.path)
        if self.path not in {f'{ip}:443' for ip in PINS.values()}:
            self.send_error(403)
            return
        self.send_response_only(200)
        self.end_headers()
        with self.server.tls.wrap_socket(self.connection, server_side=True) as tls:
            Site(tls, self.client_address, self.server)


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        group = self.server
        host = self.headers['Host']
        group.visits.append((host, self.path, self.headers.get('Referer'), self.headers.get('Cookie')))
        body = b''
        if host == ECHO and self.path == '/ip':
            group.cycle += 1
            self.send_response(200)
            body = EXITS[group.country].encode()
        elif host == START and self.path == LINK:
            self.send_response(302)
            path = OTHER if group.cycle == 2 and group.country == 'DE' else CART
            self.send_header('Location', f'https://{STORE}{path}')
            self.send_header('Set-Cookie', 'seen=CookieCanary; Domain=watch.invalid; Secure; Path=/')
        elif host == STORE and self.path in (CART, OTHER):
            if group.cycle == 2 and group.country == 'FR':
                self.send_response(307)
                self.send_header('Location', 'https://unlisted.invalid/hidden-landing?q=BlockedCanary')
            else:
                self.send_response(200)
                self.send_header('Content-Type', 'text/html')
                body = (b'<meta name="proxy-workbench-owner" content="site-owner-check-42">'
                        b'<div id="ready"></div><script>document.getElementById("ready").textContent="OK"</script>')
        else:
            self.send_error(404)
            return
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ListenerShutdown(fixtures.BaseCase):
    def test_connections_arriving_at_shutdown_are_closed(self):
        # Race a pending accept against teardown, as happens with Chrome's
        # speculative connections during a switch to the next origin.
        with socket.socket() as group:
            group.bind(('127.0.0.1', 0))
            for _ in range(20):
                with confirmed_origin(group.getsockname()[1], START, 443, time.monotonic() + 5) as port:
                    client = socket.create_connection(('127.0.0.1', port), timeout=1)
                with client:
                    try:
                        self.assertEqual(client.recv(1), b'')
                    except ConnectionResetError:
                        pass  # The socket was still in the listener backlog.


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class RegionWatch(fixtures.BaseCase):
    def group(self, country, tls):
        group = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Group))
        group.country, group.tls, group.cycle = country, tls, 0
        group.visits, group.tunnels = [], []
        thread = threading.Thread(target=group.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(group.shutdown)
        return group

    def test_watch_approved_hops_change_and_unlisted_stop(self):
        from playwright.sync_api import BrowserType

        tls, cafile, pin = _tls(self.tmp)
        groups = [self.group(country, tls) for country in EXITS]
        entries = [(g.country.lower(), g.server_port, g.country) for g in groups]
        self.write_json('group-ports.json', dict(schema=1, groups=[
            dict(id=f'{i:016x}', name=name, port=port, protocol='all', country=country,
                 max_latency=0, tag='', pool_id='', selection=[f'{i+10:016x}'],
                 limit_bytes=None, period='total', used_bytes=0, period_start=None)
            for i, (name, port, country) in enumerate(entries, 1)]))
        db = self.write_country_db('geo.csv', EXITS.items(), compressed=False)
        plan = fixtures._make_plan_doc(entries, domain=START, url=f'https://{START}{LINK}',
                                       echo_url=f'https://{ECHO}/ip', ready_selector='#ready',
                                       ready_text='OK', limits=dict(delay_ms=0, slow_ms=60000))
        plan['owned_chain'] = dict(targets=[f'https://{STORE}{p}' for p in (CART, OTHER)], pins=PINS)
        path = self.write_json('plan.json', plan)
        folder = self.tmp / 'watch'
        args = ['region-run', '--plan', str(path), '--country-db', str(db), '--cafile', str(cafile),
                '--data', str(self.tmp), '--watch', str(folder), '--interval-minutes', '15', '--runs', '3',
                '--confirm-owner', START, '--confirm-echo-owner', ECHO, '--confirm-own-exits']
        for name in (START, ECHO):
            args.extend(['--confirm-chain', f'{name}={PINS[name]}'])

        # A missing destination confirmation must fail before even the echo.
        with redirect_stderr(io.StringIO()) as refused:
            self.assertEqual(entry.main(args), 2)
        self.assertEqual(json.loads(refused.getvalue())['error'], 'chain_confirmation')
        self.assertFalse(folder.exists())
        self.assertFalse(any(g.tunnels for g in groups))

        args.extend(['--confirm-chain', f'{STORE}={PINS[STORE]}'])
        launch = BrowserType.launch

        def local_chrome(browser, **options):
            options['args'].append('--ignore-certificate-errors-spki-list=' + pin)
            return launch(browser, **options)

        waits = []
        with patch.object(BrowserType, 'launch', local_chrome), \
                patch.object(region_run, 'main', partial(region_run.main, sleep=waits.append)), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = entry.main(args)
        self.assertEqual(status, 1, (err.getvalue(), out.getvalue(), [g.visits for g in groups]))
        self.assertEqual(err.getvalue(), '')
        events = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([(e['cycle'], e['stop'], e['review_required']) for e in events],
                         [(1, None, False), (2, 'policy', True)], events)
        self.assertEqual(sum(waits), 900)
        for group in groups:
            final = OTHER if group.country == 'DE' else CART
            expected = [(ECHO, '/ip'), (START, LINK), (STORE, CART),
                        (ECHO, '/ip'), (START, LINK), (STORE, final)]
            self.assertEqual(group.visits, [(host, path, None, None) for host, path in expected])
            self.assertEqual(group.tunnels, [f'{PINS[host]}:443' for host, _ in expected])

        files = [folder / name for name in ('run-000001.json', 'run-000002.json', 'changes-000002.json')]
        self.assertCountEqual(folder.iterdir(), files)
        raw = [f.read_text() for f in files]
        first, second, delta = map(json.loads, raw)
        self.assertNotEqual(first['run_id'], second['run_id'])
        self.assertEqual(first['page_id'], second['page_id'])
        self.assertEqual(first['totals']['open'], 2)
        for row in first['ports']:
            self.assertEqual(row['browser']['redirects'], [
                dict(page='h1.p1', path='/begin', status=302, next_page='h2.p2', location='/cart')])
        de, fr = [p['browser'] for p in second['ports']]
        self.assertEqual(de['chain_final'], dict(page='h2.p3', path='/cart', code='ok',
                                                http_status=200, break_step=None))
        self.assertEqual(fr['chain_final'], dict(page='h2.p2', path='/cart', code='unapproved_redirect',
                                                http_status=307, break_step=2))
        self.assertIsNone(fr['redirects'][-1]['next_page'])
        self.assertIsNone(fr['redirects'][-1]['location'])
        self.assertEqual([(c['country'], c['change'], c['first_different_step']) for c in events[1]['countries']],
                         [('DE', 'different', 1), ('FR', 'different', 2)])
        self.assertEqual(delta['page_binding'], 'linked')
        self.assertEqual(delta['countries'][0]['changes'][0]['steps'][0], dict(step=1, fields=['next_page']))
        with redirect_stdout(io.StringIO()) as replay:
            self.assertEqual(entry.main(['region-report', '--compare', *map(str, files[:2])]), 1)
        self.assertEqual(json.loads(replay.getvalue()), delta)
        for marker in ('https://', '.invalid', 'Canary', 'hidden-landing', *PINS.values(), *EXITS.values()):
            self.assertNotIn(marker, out.getvalue() + replay.getvalue() + ''.join(raw))
