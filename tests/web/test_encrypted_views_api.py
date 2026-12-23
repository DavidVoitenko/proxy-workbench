"""Authenticated, loopback-only GUI import of real AES-GCM saved-view files."""
import base64
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web import app as gui
from proxy_workbench.workspace import settings_transfer as transfer
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


PREVIEW = '/api/views/encrypted-preview'
IMPORT = '/api/views/encrypted-import'
PASSWORD = 'synthetic-import-fixture'
PRIVATE = 'private-fixture-marker'
EXISTING = dict(name='Local', query={'view': 'fresh'}, columns=['proxy'])
COLLISION = dict(name='Pinned', query={'country': 'NL'}, columns=['age'])
DOCUMENT = dict(kind=gui.VIEWS_KIND, version=1, views=[
    EXISTING, dict(name='Other', query={'country': 'FR'}, columns=['proxy']),
    dict(COLLISION, query={'country': 'DE'}),
])


def encrypted_file(document, password=PASSWORD):
    """Use the same validator, password derivation, header and tag as the CLI."""
    with patch.object(transfer.getpass, 'getpass', side_effect=[password, password]):
        return transfer._encrypt(json.dumps(document, ensure_ascii=False).encode('utf-8'))


def encode(data):
    return base64.b64encode(data).decode('ascii')


class EncryptedViewsAPI(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        server = ServerFixture(self.home)
        self.addCleanup(server.close)
        self.app = server.app
        self.settings = self.home / 'gui-settings.json'
        self.settings.write_text(json.dumps(dict(gui.defaults(), attempts=7, sources=[])), encoding='utf-8')
        original = self.settings.read_bytes()
        self.addCleanup(lambda: self.assertEqual(self.settings.read_bytes(), original))
        self.app.store_view(EXISTING)
        self.app.store_view(COLLISION)
        self.initial = self.app.views.path.read_bytes()

        origin = f'http://127.0.0.1:{server.server.server_port}'
        headers = {'Origin': origin, 'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'same-origin',
                   'Sec-Fetch-Dest': 'empty', 'X-Workbench-Request': 'gui'}
        self.client = self.enterContext(httpx.Client(base_url=origin, trust_env=False, headers=headers, timeout=15))
        grant = self.client.post('/api/session')
        self.assertEqual(grant.status_code, 200)
        self.session = grant.json()['session']
        self.client.headers['X-Workbench-Session'] = self.session
        self.ciphertext = encrypted_file(DOCUMENT)
        self.payload = dict(encrypted=encode(self.ciphertext), password=PASSWORD, selected=None)
        self.forbidden = [PASSWORD, PRIVATE, self.payload['encrypted'], self.session, str(self.home),
                          self.app.token, self.app.gateway_token, 'gui-views.json', 'gui-settings.json',
                          '"columns"', '"query"', '"country"', '"created_at"', '"encrypted"', '"password"']

    def post(self, url, status=200, **kwargs):
        response = self.client.post(url, **kwargs)
        self.assertEqual(response.status_code, status)
        self.assertIn('no-store', response.headers['cache-control'])
        for marker in self.forbidden:
            self.assertNotIn(marker, response.text)
        return response.json()

    def test_selected_merge_preserves_local_data_and_repeated_merge_skips(self):
        selection = dict(self.payload, selected=[3, 1])
        with patch.object(self.app, 'views_import', wraps=self.app.views_import) as merge, \
                patch.object(self.app.views, 'write', wraps=self.app.views.write) as write:
            plan = self.post(PREVIEW, json=selection)
            self.assertEqual(set(plan), {'total', 'added', 'skipped', 'entries', 'preview_token'})
            self.assertEqual(plan['total'], 3)
            self.assertEqual(plan['entries'], [
                dict(index=1, name='Local', final_name='Local', action='skip'),
                dict(index=3, name='Pinned', final_name='Pinned (2)', action='add')])
            self.assertEqual((plan['added'], plan['skipped']), (['Pinned (2)'], ['Local']))
            self.assertRegex(plan['preview_token'], '^[a-f0-9]{64}$')
            self.assertEqual(self.app.views.path.read_bytes(), self.initial)
            write.assert_not_called()
            self.assertFalse(any(call.kwargs.get('apply') for call in merge.call_args_list))
            request = dict(selection, confirm=True, preview_token=plan['preview_token'])
            result = self.post(IMPORT, json=request)
            self.assertEqual(result, dict(added=['Pinned (2)'], skipped=['Local']))
            self.assertEqual(sum(bool(call.kwargs.get('apply')) for call in merge.call_args_list), 1)
            write.assert_called_once()
            self.assertEqual(self.app.export_views()['views'], [
                EXISTING, COLLISION, dict(DOCUMENT['views'][2], name='Pinned (2)')])
            saved = self.app.views.path.read_bytes()
            self.assertEqual(json.loads(saved)['views'][:2], json.loads(self.initial)['views'])
            repeated = self.post(PREVIEW, json=selection)
            request['preview_token'] = repeated['preview_token']
            self.assertEqual(self.post(IMPORT, json=request), dict(added=[], skipped=['Local', 'Pinned (2)']))
            self.assertEqual(self.app.views.path.read_bytes(), saved)
            write.assert_called_once()
        self.assertFalse(self.app.views.path.with_name(gui.VIEWS_FILE + '.tmp').exists())

    def test_confirmation_is_bound_to_ciphertext_selection_and_current_views(self):
        preview = self.post(PREVIEW, json=self.payload)
        self.assertEqual([entry['index'] for entry in preview['entries']], [1, 2, 3])
        request = dict(self.payload, confirm=True, preview_token=preview['preview_token'])
        self.forbidden.append(preview['preview_token'])
        other = encode(encrypted_file(DOCUMENT))
        self.assertNotEqual(other, self.payload['encrypted'])
        for change in (dict(selected=[1, 3]), dict(encrypted=other), dict(preview_token='0' * 64)):
            self.post(IMPORT, 409, json=dict(request, **change))
            self.assertEqual(self.app.views.path.read_bytes(), self.initial)
        self.app.store_view(dict(EXISTING, name='Changed locally'))
        changed = self.app.views.path.read_bytes()
        self.post(IMPORT, 409, json=request)
        self.assertEqual(self.app.views.path.read_bytes(), changed)

    def test_password_ciphertext_and_document_failures_never_echo_raw_data(self):
        settings = self.app.export_settings(dict(gui.defaults(), attempts=5))
        tampered = self.ciphertext[:-1] + bytes([self.ciphertext[-1] ^ 1])
        private = dict(DOCUMENT, views=[dict(EXISTING, query={'q': PRIVATE})])
        for overrides in (dict(password=PRIVATE), dict(password='a' * 11), dict(password='b' * 1025),
                          dict(password=' ' * 12), dict(password=None), dict(encrypted='%%%'),
                          dict(encrypted=encode(tampered)), dict(encrypted=encode(encrypted_file(settings))),
                          dict(encrypted=encode(encrypted_file(private))), dict(extra=PRIVATE)):
            self.post(PREVIEW, 400, json=dict(self.payload, **overrides))
        self.assertEqual(self.app.views.path.read_bytes(), self.initial)

    def test_strict_json_session_and_confirmation_boundaries(self):
        token = self.post(PREVIEW, json=self.payload)['preview_token']
        request = dict(self.payload, confirm=True, preview_token=token)
        for route, body in ((PREVIEW, self.payload), (IMPORT, request)):
            self.post(route, 403, json=body, headers={'X-Workbench-Session': 'foreign-session'})
            self.post(route + '?extra=1', 400, json=body)
            self.post(route, 400, json=dict(body, extra=PRIVATE))
            self.post(route, 400, content='{"selected":[1],' + json.dumps(body)[1:],
                      headers={'Content-Type': 'application/json'})
        for selected in ([], [0], [1, 1], [True], [1.0], [4], ['2'], 1):
            self.post(PREVIEW, 400, json=dict(self.payload, selected=selected))
        for confirm in (False, 1, 'true', None):
            self.post(IMPORT, 400, json=dict(request, confirm=confirm))
        self.assertEqual(self.app.views.path.read_bytes(), self.initial)
