"""Synthetic provider and personal exports at the SQLite and transfer boundaries."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import secrets
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import quote

from proxy_workbench.base.storage import db
from proxy_workbench.base import file_vault
from proxy_workbench.web import app as gui
from proxy_workbench.workspace import settings_transfer as transfer


MARKER = 'sample-private-729'
URL = 'https://list.invalid/?key=' + MARKER
WRAPPED = 'https://a.invalid/?next=' + quote(quote(URL, safe=''), safe='')
PRIVATE = (
    {'source': 'webshare', 'key': MARKER},
    {'source': 'websharededicated', 'plan_id': 123456},
    {'Webshare Dedicated': {'key': MARKER}},
    {'webshareDedicatedKey': MARKER},
    'webshare-dedicated-key=' + MARKER,
    'https://proxy.webshare.io/api/v2/subscription/plan/123456/',
    'https://proxy.webshare.io/api/v2/proxy/list/?mode=direct&plan_id=123456&page=1',
    'https://proxy.webshare.io/api/v3/proxy/config?plan_id=123456',
    {'storage': 'file', 'key': MARKER},
    {'Proxy-Cheap': {'key': MARKER}},
    {'webshare_key': MARKER},
    {'source': 'decodo', 'key': MARKER},
    {'Decodo': {'key': MARKER}},
    {'decodo_key': MARKER},
    {'provider': json.dumps({'key': MARKER})},
    {'headers': {'X-Client-Access': MARKER}},
    {'headers': {'Accept': 'ok\r\nX-Client-Access: ' + MARKER}},
    {'request_headers': {'X-Api-Secret': MARKER}},
    {'header_refs': {'User-Agent': MARKER}},
    'X-Api-Secret: ' + MARKER,
    'X-Api-Key: ' + MARKER,
    'Token ' + MARKER,
    'https://a.invalid/?next=' + URL,
    WRAPPED,
    'https://a.invalid/?data=' + quote(json.dumps({'password': MARKER})),
    {URL: 1},
    'edge.invalid:8000:user:' + MARKER,
    '[2001:db8::1]:8000:user:' + MARKER,
    'user:' + MARKER + '@edge.invalid:8000',
    json.dumps(json.dumps({'outbounds': [{'password': MARKER}]})),
    '{"password":"' + MARKER + '","password":"***"}',
    {'api%255fkey': MARKER},
)


class PrivateExports(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_backup_rejects_before_copy_and_leaves_source_untouched(self):
        path = self.home / db.DB_FILENAME
        backups = self.home / db.BACKUP_DIRNAME
        db.migrate(path)
        with closing(db.connect(path)) as conn, patch.object(db, '_copy_consistently') as copy:
            for index, value in enumerate(PRIVATE):
                with self.subTest(index=index):
                    raw = json.dumps({'nested': [value]})
                    conn.execute("INSERT OR REPLACE INTO profiles(id, config) VALUES ('p', ?)", (raw,))
                    with self.assertRaises(db.BackupError) as caught:
                        db.create_backup(conn, backups, verify=True)
                    copy.assert_not_called()
                    self.assertNotIn(MARKER, str(caught.exception))
                    self.assertEqual(list(backups.iterdir()), [])
                    self.assertEqual(conn.execute("SELECT config FROM profiles WHERE id='p'").fetchone()[0], raw)

    def test_provider_reference_column_and_json_blob(self):
        path = self.home / db.DB_FILENAME
        backups = self.home / db.BACKUP_DIRNAME
        db.migrate(path)
        with closing(db.connect(path)) as conn:
            conn.execute('CREATE TABLE provider_account(source TEXT PRIMARY KEY, ref TEXT)')
            conn.execute("INSERT INTO provider_account VALUES ('webshare', ?)", (MARKER,))
            with self.assertRaises(db.BackupError):
                db.create_backup(conn, backups)
            conn.execute('UPDATE provider_account SET ref=?', ('sec_' + 'a' * 32,))
            raw = json.dumps({'source': 'proxycheap', 'key': MARKER}).encode('utf-8-sig')
            conn.execute("INSERT INTO profiles(id, config) VALUES ('p', ?)", (raw,))
            with self.assertRaises(db.BackupError):
                db.create_backup(conn, backups)
            self.assertEqual(list(backups.iterdir()), [])
            conn.execute('DELETE FROM profiles')
            db.create_backup(conn, backups, verify=True)

    def test_backup_accepts_public_headers_masking_and_provider_references(self):
        path = self.home / db.DB_FILENAME
        db.migrate(path)
        raw = json.dumps({'webshare': {'key': 'sec_' + 32 * 'a'},
                          'ordinary': {'plan_id': 123456},
                          'websharededicated': {'key': 'sec_' + 32 * 'e', 'plan_id': '***'},
                          'proxycheap': {'key': 'vault://provider/one', 'secret': '***'},
                          'headers': {'Accept': 'application/json', 'X-Request-ID': 'public'},
                          'header_refs': {'X-Api-Secret': 'href-' + 16 * 'b'},
                          'template': '{scheme}://{host}:{port}', 'url': 'https://a.invalid/?next=public'})
        with closing(db.connect(path)) as conn:
            conn.execute("INSERT INTO profiles(id, config) VALUES ('p', ?)", (raw,))
            manifest = db.create_backup(conn, self.home / db.BACKUP_DIRNAME, verify=True)
        with closing(db.connect(manifest.path, read_only=True)) as snapshot:
            self.assertEqual(snapshot.execute('SELECT config FROM profiles').fetchone()[0], raw)

    def view(self, query):
        with closing(gui.App(self.home / 'empty')) as app:
            app.store_view(dict(name='Example', query={'q': query}, columns=['proxy']))
            return app.export_views()

    def test_transfer_rejects_before_password_prompt_without_echoing_input(self):
        source, target = self.home / 'views.json', self.home / 'out.pwsettings'
        views = self.view('demo')
        # A GUI session token split by a JSON escape is visible only after
        # parsing the inner object. A backup can legitimately contain digests.
        escaped = '{"label":"\\u0061' + 'a' * 31 + '"}'
        for index, value in enumerate((*PRIVATE, escaped)):
            with self.subTest(index=index):
                query = value if isinstance(value, str) else json.dumps(value)
                self.assertLessEqual(len(query), 100)
                views['views'][0]['query']['q'] = query
                source.write_text(json.dumps(views), encoding='utf-8')
                out = io.StringIO()
                with patch.object(transfer.getpass, 'getpass') as prompt, redirect_stdout(out), redirect_stderr(out):
                    self.assertEqual(transfer.main(['encrypt', str(source), str(target)]), 1)
                prompt.assert_not_called()
                self.assertEqual(out.getvalue(), transfer.INVALID + '\n')
                self.assertFalse(target.exists())

    def test_authenticated_old_export_cannot_publish_private_text(self):
        source, target = self.home / 'old.pwsettings', self.home / 'restored.json'
        views = self.view(WRAPPED)
        password = 'offline fixture passphrase'
        salt, nonce = secrets.token_bytes(file_vault.SALT), secrets.token_bytes(file_vault.NONCE)
        header = transfer.MAGIC + salt
        payload = file_vault._cipher(password, salt).encrypt(nonce, json.dumps(views).encode(), header)
        source.write_bytes(header + nonce + payload)
        with patch.object(transfer.getpass, 'getpass', return_value=password):
            with redirect_stderr(io.StringIO()) as err:
                self.assertEqual(transfer.main(['decrypt', str(source), str(target)]), 1)
            self.assertEqual(err.getvalue(), transfer.INVALID + '\n')
            self.assertFalse(target.exists())

    def test_public_pattern_and_safe_headers_survive_encrypted_round_trip(self):
        with closing(gui.App(self.home / 'empty')) as app:
            settings = gui.defaults()
            settings['targets'][0].update(headers={'Accept': 'text/plain'}, contains='{scheme}://{host}:{port}')
            exported = app.export_settings(settings)
        with patch.object(transfer.getpass, 'getpass', return_value='offline fixture passphrase'):
            bundle = transfer._encrypt(json.dumps(exported).encode())
            self.assertEqual(json.loads(transfer._decrypt(bundle)), exported)
