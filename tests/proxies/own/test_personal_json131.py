"""Private JSON is an atomic local import, never a provider connection."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import lists as provider_lists
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


ROW = dict(host='inside.invalid', protocol='socks5h', port=1080, username='marker-user', password='marker-%40@,:')
BARE = dict(host='other.invalid', protocol='HTTP', port='3128')


class PlainImport(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def test_import_and_duplicate_summary_through_real_desktop(self):
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        desktop = self.enterContext(closing(ServerFixture(directory)))
        desktop.app.personal._factory = lambda: None

        def post(op, code=200, **body):
            reply = desktop.client.post('/api/personal/' + op, json=body)
            self.assertEqual(reply.status_code, code)
            self.assertEqual(reply.headers['cache-control'], 'no-store')
            self.assertNotIn('marker-', reply.text)
            return reply.json()

        doc = dict(proxies=[ROW, BARE, {**ROW, 'port':'1080'}, {**ROW, 'username':'marker-second'}])
        plan = post('preview', text=json.dumps(doc), format='provider-json')
        self.assertEqual((plan['valid'], plan['duplicates'], plan['authenticated']), (3, 1, 2))
        self.assertNotIn('provider', plan)
        self.assertEqual(post('import', ticket=plan['ticket'], storage='session')['added'], 3)
        post('import', 409, ticket=plan['ticket'], storage='session')
        records = post('list')['items']
        self.assertFalse(any(row.get('managed') for row in records))
        self.assertCountEqual([row['proxy'] for row in records],
                              ['http://other.invalid:3128'] + ['socks5h://inside.invalid:1080'] * 2)
        second = post('preview', text=json.dumps([ROW]))
        post('preview', 400, text=json.dumps([ROW, {**ROW, 'password':'different'}]))
        post('import', 409, ticket=second['ticket'], storage='session')

    def test_reject_ambiguous_malformed_or_conflicting_input_as_a_unit(self):
        for bad in [dict(BARE, username='guess'), dict(BARE, password='oops'), dict(ROW, username=None),
                    dict(ROW, password=''), dict(ROW, protocol=['http']), dict(ROW, username='x\n'),
                    dict(ROW, host='127.0.0.1'), dict(ROW, host='::1'), dict(ROW, host='a.invalid/path'),
                    dict(ROW, protocol='ftp'), dict(ROW, password='\ufffd'), dict(ROW, status='EXPIRED'),
                    dict(ROW, port=0), dict(ROW, port=True), dict(ROW, password='x'*256), None]:
            with self.assertRaisesRegex(personal.PersonalError, '^provider_format$'):
                provider_lists.preview(json.dumps([ROW, bad]))
        for data in ('{"proxies": null}', '{"proxies":{},"id":2}', '[{"host":"marker","host":"again"}]'):
            with self.assertRaises(personal.PersonalError):
                provider_lists.preview(data)
        with patch.object(personal, 'MAX_ROWS', 1), self.assertRaisesRegex(personal.PersonalError, 'provider_limit'):
            provider_lists.preview(json.dumps([ROW, ROW]))

    def test_keep_credentials_literal(self):
        entries, _ = provider_lists.preview(json.dumps([ROW]))
        self.assertEqual(entries[0].password, ROW['password'])
        self.assertNotIn('marker-', repr(entries))
