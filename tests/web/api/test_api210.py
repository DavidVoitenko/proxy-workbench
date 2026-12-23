"""Collection reads and revision conflicts through the loopback /v1 server."""
from tests.web.api.test_api_audit_regressions import LiveServerCase


class CollectionAccessTests(LiveServerCase):
    def create(self, name):
        reply = self.call('POST', '/v1/collections', {'name': name, 'kind': 'own'})
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.json()['kind'], 'private')
        return reply.json()['id']

    def test_scoped_reader_can_resume_members_but_cannot_write_or_read_another_collection(self):
        own = self.create('Reader')
        other = self.create('Other')
        path = f'/v1/collections/{own}/members'
        for port in (8082, 8081):
            added = self.call('POST', path, {'endpoint': f'http://192.0.2.10:{port}'})
            self.assertEqual(added.status_code, 200, added.text)

        key = self.key(['collections.read'], collections=[own])
        visible = self.call('GET', '/v1/collections', token=key).json()['items']
        self.assertEqual([row['id'] for row in visible], [own])
        first = self.call('GET', path, token=key, params={'limit': 1}).json()
        self.assertTrue(first['next_cursor'])
        second = self.call('GET', path, token=key,
                           params={'limit': 1, 'cursor': first['next_cursor']}).json()
        self.assertEqual([row['canonical'] for row in first['items'] + second['items']],
                         ['http://192.0.2.10:8081', 'http://192.0.2.10:8082'])
        self.assertFalse(second.get('next_cursor'))

        for identifier in (other, 'missing'):
            reply = self.call('GET', f'/v1/collections/{identifier}/members', token=key)
            self.assertEqual(reply.status_code, 404, reply.text)
            self.assertEqual(reply.json()['error']['code'], 'E_STATE_NOT_FOUND')
        refused = self.call('DELETE', f"{path}/{first['items'][0]['endpoint_id']}", token=key)
        self.assertEqual(refused.status_code, 403, refused.text)
        self.assertEqual(refused.json()['error']['code'], 'E_AUTH_PERMISSION')
        self.assertEqual(len(self.call('GET', path, token=key).json()['items']), 2)

    def test_archive_rejects_stale_revision_and_preserves_members_after_restore(self):
        path = '/v1/collections/' + self.create('Archive')
        imported = self.call('POST', path + '/imports', {
            'content': 'http://192.0.2.11:8080', 'allow_private_endpoints': True})
        self.assertEqual(imported.status_code, 202, imported.text)
        original = self.call('GET', path).json()['revision']
        renamed = self.call('PATCH', path, {'name': 'Renamed', 'revision': original})
        self.assertEqual(renamed.status_code, 200, renamed.text)
        stale = self.call('DELETE', path, headers={'If-Match': str(original)})
        self.assertEqual(stale.status_code, 409, stale.text)
        self.assertEqual(stale.json()['error']['code'], 'E_CONFLICT_REVISION')
        current = self.call('GET', path).json()
        self.assertIsNone(current['archived_at'])
        self.assertEqual(current['revision'], original + 1)
        archived = self.call('DELETE', path, headers={'If-Match': str(current['revision'])})
        self.assertEqual(archived.status_code, 200, archived.text)
        self.assertTrue(archived.json()['archived'])
        restored = self.call('PATCH', path, {'archived': False, 'revision': archived.json()['revision']})
        self.assertEqual(restored.status_code, 200, restored.text)
        self.assertFalse(restored.json()['archived'])
        members = self.call('GET', path + '/members').json()['items']
        self.assertEqual([row['canonical'] for row in members], ['http://192.0.2.11:8080'])
