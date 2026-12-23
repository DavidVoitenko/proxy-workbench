"""Authenticated desktop acceptance with synthetic batches and a non-forwarding 407 fixture."""
import base64
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.web.test_personal_ui import HARNESS, SCRIPT
from tests.support.web_support import ServerFixture, node_ok, panel_script


LOGIN = 'synthetic-batch-login-'
PASSWORD = 'synthetic-batch-secret-'
PHRASE = 'synthetic-batch-file-phrase'
FORMATS = ('fields', 'userinfo', 'http', 'https', 'socks5', 'socks5h')


def batch(fmt):
    """Two logins share a host and port. Other rows mix names and documentation IPs."""
    lines, expected = [], {}
    for i in range(100):
        host = 'shared.invalid' if i < 2 else f'edge-{i}.invalid' if i % 2 else f'192.0.2.{i}'
        port = 8000 if i < 2 else 8000 + i
        user, password = f'{LOGIN}{fmt}-{i}', f'{PASSWORD}{fmt}-{i}'
        if fmt == 'fields':
            line = f'{host}:{port}:{user}:{password}'
        else:
            prefix = '' if fmt == 'userinfo' else fmt + '://'
            line = f'{prefix}{user}:{password}%40%23%3A@{host}:{port}'
            password += '@#:'
        lines.append(line)
        expected[user] = (host, port, password)
    return '\n'.join(lines), expected


class BatchAcceptance(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = self.enterContext(closing(ServerFixture(self.home)))
        self.desk = self.server.app.personal
        self.desk._factory = lambda: None
        self.desk.schedule.background = False

    def masked(self, data):
        for marker in (LOGIN, PASSWORD, PHRASE):
            self.assertFalse(marker.encode() in data, 'credential marker outside a confirmed export')

    def api(self, action, status=200, **body):
        response = self.server.client.post('/api/personal/' + action, json=body)
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.masked(str(response.headers).encode())
        if not (action == 'export' and status == 200 and body.get('include_credentials') is True
                and body.get('confirm') is True):
            self.masked(response.content)
        return response.json()

    def import_batches(self, storage):
        batches = {}
        for fmt in FORMATS:
            with self.subTest(format=fmt, storage=storage):
                lines, expected = batch(fmt)
                preview = self.api('preview', text=lines)
                self.assertFalse(preview['system_available'])
                self.assertEqual([preview[k] for k in ('valid', 'authenticated', 'duplicates', 'rejected')],
                                 [100, 100, 0, 0])
                # One commit of the entire preview, no per-line fallback.
                added = self.api('import', ticket=preview['ticket'], storage=storage, provider=fmt)
                self.assertEqual((added['added'], added['skipped']), (100, 0))
                items = [x for x in added['items'] if x['provider'] == fmt]
                self.assertEqual(len(items), 100)
                self.assertTrue(all(x['auth'] and x['storage'] == storage for x in items))
                self.assertEqual(len({x['proxy'] for x in items}), 99)
                ids = [x['id'] for x in items]
                self.assertEqual(len(set(ids)), 100)
                batches[fmt] = (ids, expected)
        self.assertEqual(len(batches), len(FORMATS))
        if storage == 'file':
            self.api('vault-lock')
            self.assertEqual(self.api('list')['items'], [])
            self.masked((self.home / file_vault.FILENAME).read_bytes())
            self.api('vault-unlock', password=PHRASE)
        items = self.api('list')['items']
        self.assertEqual(len(items), 600)
        self.assertEqual({x['id'] for x in items}, {key for ids, _ in batches.values() for key in ids})
        self.assertFalse(self.desk.path.exists())
        for fmt, (ids, expected) in batches.items():
            with self.subTest(format=fmt, storage=storage):
                self.check_exports(fmt, ids, expected)

    def check_exports(self, fmt, ids, expected):
        for export in ('txt', 'clash', 'sing-box'):
            result = self.api('export', ids=ids, format=export)
            self.assertEqual(result['skipped'], 0)
            path = self.home / ('plain-' + result['filename'])
            path.write_bytes(result['content'].encode())
            self.masked(path.read_bytes())
            if export == 'txt':
                self.assertEqual(len(result['content'].splitlines()), 100)
            else:
                records = json.loads(result['content'])['proxies' if export == 'clash' else 'outbounds']
                self.assertEqual(len(records), 100)
                self.assertTrue(all('username' not in x and 'password' not in x for x in records))
        reply = self.api('export', ids=ids, format='clash', include_credentials=True, confirm=True)
        self.assertEqual(reply['filename'], 'my-proxies.yaml')
        records = json.loads(reply['content'])['proxies']
        self.assertEqual((len(records), len({r['name'] for r in records})), (100, 100))
        self.assertTrue({r['username'] for r in records} == set(expected))
        for record in records:
            host, port, password = expected[record['username']]
            self.assertEqual((record['server'], record['port']), (host, port))
            self.assertTrue(record['password'] == password)
            self.assertEqual(record['type'], 'socks5' if fmt.startswith('socks') else 'http')
            self.assertIs(record.get('tls', False), fmt == 'https')

    def test_six_session_batches_and_default_exports(self):
        self.import_batches('session')
        self.assertFalse((self.home / file_vault.FILENAME).exists())

    @unittest.skipUnless(file_vault.supported(), 'encrypted file requires cryptography and SQLite serialization')
    def test_six_encrypted_batches_and_exports_after_reopening(self):
        self.api('vault-create', password=PHRASE, confirm=True)
        self.import_batches('file')

    def rejected_login(self):
        seen = []
        expected = 'Basic ' + base64.b64encode(f'{LOGIN}:{PASSWORD}'.encode()).decode()

        class Reject(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_CONNECT(self):
                seen.append((self.path, self.headers.get('Proxy-Authorization') == expected,
                             'Authorization' in self.headers))
                self.send_response(407)
                self.send_header('Proxy-Authenticate', 'Basic realm="synthetic"')
                self.send_header('Content-Length', '0')
                self.end_headers()

        stub = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Reject))
        thread = threading.Thread(target=stub.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(stub.shutdown)
        raw = f'http://{LOGIN}:{PASSWORD}@owned.invalid:{stub.server_port}'
        preview = self.api('preview', text=raw + '\n' + raw + '\n' + raw.replace('http:', 'ftp:'))
        self.assertEqual((preview['valid'], preview['duplicates'], preview['rejected']), (1, 1, 1))
        self.assertTrue(any(x['line'] == 3 and x['code'] for x in preview['issues']))
        item, = self.api('import', ticket=preview['ticket'], storage='session')['items']
        ids = [item['id']]
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'):
            self.api('check', ids=ids, target='https://service.invalid/ok')
            self.desk.worker.join(5)
        listing = self.api('list')
        self.assertFalse(listing['running'])
        self.assertEqual(seen, [('service.invalid:443', True, False)])
        self.assertEqual(listing['items'][0]['status'], 'auth_failed')
        self.assertEqual(listing['items'][0]['history']['sites'][0]['status'], 'auth_failed')
        return ids, listing

    def test_407_and_clash_confirmation_through_desktop(self):
        ids, _ = self.rejected_login()
        self.assertEqual(self.api('connect', 400, ids=ids, confirm=True)['code'], 'check_first')
        self.api('export', ids=ids, format='clash', confirm=True)
        for changes in ({}, {'confirm':False}, {'confirm':1}, {'confirm':'true'}):
            refused = self.api('export', 400, ids=ids, format='clash', include_credentials=True, **changes)
            self.assertEqual(refused['code'], 'confirmation_required')
        self.api('export', 400, ids=ids, format='clash', include_credentials=1, confirm=True)
        self.api('export', 400, ids=ids + ['missing'], format='clash', include_credentials=True, confirm=True)
        self.api('export', ids=ids, format='clash')
        self.api('compare')

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_desktop_russian_407_and_explicit_clash_download_only(self):
        ids, listing = self.rejected_login()
        ordinary = self.api('export', ids=ids, format='clash')
        confirmed = self.api('export', ids=ids, format='clash', include_credentials=True, confirm=True)
        payload = dict(listing=listing, ordinary=ordinary, confirmed=confirmed)
        script = HARNESS + 'const t = key => key;\n' + panel_script(SCRIPT)
        script += '\nconst payload = ' + json.dumps(payload) + ';\n'
        requests = json.loads(node_ok(script + r"""
(async () => {
  lang = 'ru';
  document.events['pwb:language']();
  answer(payload.listing);
  await click('Мои прокси');
  assert.ok(root.textContent.includes('Неверный логин или пароль'));
  assert.ok(root.textContent.includes('••••'));
  select(byTag('tbody')[0].tree.find(el => el.type === 'checkbox'));
  await click('Экспорт');
  const format = byTag('select').find(s => s.children.some(o => o.value === 'clash'));
  format.value = 'clash';
  format.events.change();
  const include = byTag('label').find(l => l.textContent === 'Включить пароли').children[0];
  assert.ok(!include.checked);
  answer(payload.ordinary);
  await click('Скачать файл');
  assert.ok((await downloads[0].text()) === payload.ordinary.content);
  include.checked = true;
  await click('Скачать файл');
  assert.equal(downloads.length, 1);
  assert.equal(calls.length, 2);
  assert.ok(!include.checked);
  include.checked = accepted = true;
  answer(payload.confirmed);
  await click('Скачать файл');
  assert.ok((await downloads[1].text()) === payload.confirmed.content);
  assert.ok(!include.checked && !root.textContent.includes('synthetic-batch-'));
  assert.deepEqual(calls.map(c=>c[0]), ['/api/personal/list','/api/personal/export','/api/personal/export']);
  console.log(JSON.stringify(calls.slice(1).map(c=>c[1])));
})().catch(err=>{console.error(err);process.exitCode=1;});
"""))
        for request, expected, enabled in zip(requests, (ordinary, confirmed), (False, True), strict=True):
            self.assertEqual(request, dict(ids=ids, format='clash', include_credentials=enabled, confirm=enabled))
            self.assertTrue(self.api('export', **request) == expected)
