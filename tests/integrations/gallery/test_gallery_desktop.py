"""Use the authenticated desktop route, with only bundled profiles and an empty data folder."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.integrations.gallery import profiles as profile_gallery
from proxy_workbench.proxies.checks import profiles
from proxy_workbench.base.maintenance import exclusive_lock
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


class DesktopGallery(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.client = self.server.client
        self.route = '/api/profile-gallery'

    def post(self, payload, expected=200):
        reply = self.client.post(self.route, json=payload)
        self.assertEqual(reply.status_code, expected, reply.text[:130])
        self.assertNotIn(str(self.home), reply.text)
        return reply.json()

    def choice(self):
        choices = self.post({'action': 'list'})['items']
        self.assertEqual(len(choices), 4)
        item = next(row for row in choices if row['id'] == 'demo-status-page')
        return dict(action='install', id=item['id'], sha256=item['sha256'], confirm=True)

    def test_explicit_import_is_idempotent_and_does_not_run_or_change_the_selected_profile(self):
        database = self.home / db.DB_FILENAME
        action = self.choice()
        self.assertFalse(database.exists())
        created = self.post(action)
        self.assertEqual(created['action'], 'create')
        again = self.post(action)
        self.assertEqual(again, dict(created, action='reuse'))
        conn = db.connect(database, read_only=True)
        try:
            store = profiles.ProfileStore(conn)
            self.assertEqual(len(store.list()), 1)
            record = store.get(created['profile_id'])
            self.assertEqual(record.digest, profile_gallery.read_install_source('demo-status-page').entry.digest)
            self.assertEqual(conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)
        finally:
            conn.close()
        self.assertFalse((self.home / 'last-profile.txt').exists())

    def test_identical_reuse_does_not_compete_with_an_active_writer(self):
        request = self.choice()
        created = self.post(request)
        other = profile_gallery.read_install_source('demo-public-api')
        with exclusive_lock(self.home / 'workbench.lock'):
            self.assertEqual(self.post(request), dict(created, action='reuse'))
            # A different profile still needs the ordinary write lock.
            change = dict(request, id=other.entry.entry_id, sha256=other.sha256)
            self.assertEqual(self.post(change, 409)['code'], 'unavailable')
            self.assertEqual(self.post(dict(request, sha256='0'*64), 409)['code'], 'changed')
        self.assertEqual(self.post(change)['action'], 'create')

    def test_rejects_replaced_source_and_busy_folder(self):
        action = self.choice()
        self.assertEqual(self.post(dict(action, sha256='0'*64), 409)['code'], 'changed')
        with exclusive_lock(self.home / 'workbench.lock'):
            self.assertEqual(self.post(action, 409)['code'], 'unavailable')
        for mutation in (dict(id='../demo-status-page'), dict(db='/tmp/other'), dict(confirm=1), dict(confirm=False)):
            self.post(dict(action, **mutation), 400)
        self.assertFalse((self.home / db.DB_FILENAME).exists())
        self.assertEqual(self.client.post(self.route, headers={'X-Workbench-Token': ''}, json=action).status_code, 403)
        self.assertEqual(self.client.post(self.route, content=b'{"action":"list","action":"list"}',
                                        headers={'Content-Type':'application/json'}).status_code, 400)

    def test_changed_profile_cannot_replace_a_previously_imported_profile(self):
        request = self.choice()
        created = self.post(request)
        source = profile_gallery.read_install_source(request['id'])
        alternative = profile_gallery.read_install_source('demo-public-api')
        doc = alternative.entry.as_dict()
        doc['profile']['name'] = source.entry.name
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = directory / (alternative.entry.entry_id + '.json')
        path.write_text(json.dumps(doc), encoding='utf-8')
        with patch.object(profile_gallery, 'DEFAULT_GALLERY', directory):
            entry = self.post({'action':'list'})['items'][0]
            refused = self.post(dict(request, id=entry['id'], sha256=entry['sha256']), 409)
            self.assertEqual(refused['code'], 'conflict')
        self.assertEqual(self.post(request), dict(created, action='reuse'))
