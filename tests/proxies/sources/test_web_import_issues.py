"""Large-file import review through the authenticated, local desktop API."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.sources import importer
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws


class ImportIssueTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.path = home/'proxies.sqlite3'
        with closing(proxytool.open_db(self.path)) as conn, conn:
            self.group = db.create_collection(conn, 'Example')
            self.old = 'http://192.0.2.10:8111'
            db.add_member(conn, self.group, db.upsert_endpoint(conn, self.old))
        self.server = ws.ServerFixture(home)
        self.addCleanup(self.server.close)
        self.client = self.server.client

    def members(self):
        with closing(self.server.app.read_connection()) as conn:
            return [r[1] for r in self.server.app.collection_member_rows(conn, self.group)]

    def post(self, method, data, status=200):
        response = self.client.post('/api/import/' + method, json=data)
        self.assertEqual(response.status_code, status, response.text[:300])
        self.assertNotIn('PRIVATE-MARKER', response.text)
        return response.json()

    def preview(self, text, **opts):
        return self.post('preview', dict(text=text, collection=self.group, compact=True, **opts))

    def ticket(self, plan, **opts):
        return dict(batch_id=plan['batch_id'], preview_token=plan['preview_token'], **opts)

    def test_issue_pages_are_private_filterable_and_do_not_serialize_other_rows(self):
        content = '\n'.join(['bad']*252 + ['http://name:PRIVATE-MARKER@host.invalid:8080', self.old,
                                           '192.0.2.4:8000', '192.0.2.4:8000'])
        with patch.object(importer.ImportRow, 'to_dict', side_effect=AssertionError('serialized every row')):
            plan = self.preview(content, format='txt', name='PRIVATE-MARKER.txt')
            self.assertFalse({'rows','added','unchanged','removed'} & plan.keys())
            self.assertLess(len(json.dumps(plan)), 2500)
            self.assertEqual(plan['counts']['rejected'], 253)
            self.assertEqual(plan['counts']['duplicates'], 2)
            query = self.ticket(plan, state='rejected', offset=200, limit=50)
            page = self.post('issues', query)
            self.assertEqual([r['line'] for r in page['rows']], list(range(201,251)))
            last = self.post('issues', dict(query, offset=10**30))
            self.assertEqual((last['matched'],last['offset'],len(last['rows'])), (253,250,3))
            only = self.post('issues', dict(query,reason=importer.ROW_CREDENTIALS))
            self.assertEqual(only['rows'], [dict(line=253,reason=importer.ROW_CREDENTIALS,
                                                 state='rejected',duplicate_of=None)])
            duplicates = self.post('issues',dict(query,state='duplicate'))['rows']
            self.assertEqual([r['reason'] for r in duplicates],
                             [importer.ROW_ALREADY_MEMBER,importer.ROW_DUPLICATE_IN_SOURCE])
            self.assertEqual(duplicates[1]['duplicate_of'],255)
        self.assertEqual(self.members(),[self.old])

    def test_bad_parameters_and_missing_session_are_rejected(self):
        plan = self.preview('bad')
        query = self.ticket(plan,state='rejected')
        for change in (dict(state='valid'),dict(offset=-1),dict(limit=0),dict(limit=201),
                       dict(limit=True),dict(offset=False),dict(reason=2),dict(unexpected='field')):
            with self.subTest(change=change):
                self.post('issues',dict(query,**change),400)
        for route in ('preview','issues','commit'):
            response = self.client.post('/api/import/'+route,json=query,headers={'X-Workbench-Token':''})
            self.assertEqual(response.status_code,403)
        self.assertEqual(self.members(),[self.old])

    def test_corrected_preview_rechecks_duplicates_and_commits_only_confirmed_rows(self):
        content = '\n# comment\nbad\n192.0.2.1:8000\nwrong\ninvalid'
        first = self.preview(content, format='txt')
        new = self.preview(content,format='txt',corrections=[
            dict(line=3,replacement='192.0.2.1:8000'),dict(line=5,replacement='192.0.2.5:8000')])
        self.assertEqual((new['corrected_count'],new['counts']['rejected'],new['counts']['added']), (2,1,2))
        self.assertEqual(first['source'],new['source'])
        self.assertNotEqual(first['batch_id'],new['batch_id'])
        duplicate,=self.post('issues',self.ticket(new,state='duplicate'))['rows']
        self.assertEqual((duplicate['line'],duplicate['duplicate_of']),(4,3))
        self.post('commit',dict(batch_id=new['batch_id'],allow_partial=True),409)
        self.post('commit',self.ticket(new,allow_partial='false'),400)
        self.post('commit',self.ticket(new,allow_partial=1),400)
        self.assertEqual(self.members(),[self.old])
        applied=self.post('commit',self.ticket(new,allow_partial=True))
        self.assertEqual(applied['rejected_lines'],[6])
        self.assertFalse({'rows','added','removed','rejected','members','preview_token'} & applied.keys())
        self.assertEqual(set(self.members()),{self.old,'http://192.0.2.1:8000','http://192.0.2.5:8000'})
        self.assertTrue(self.post('commit',self.ticket(new,allow_partial=True))['replayed'])

    def test_replace_requires_exact_confirmation_and_refuses_a_stale_plan(self):
        plan = self.preview('192.0.2.3:8000',mode='replace')
        for options in ({}, {'confirm_removed':0}, {'confirm_removed':True},{'confirm_removed':2}):
            self.post('commit',self.ticket(plan,**options),400)
        self.assertEqual(self.members(),[self.old])
        self.client.post('/api/collections/members',json={
            'collection':self.group,'proxies':'192.0.2.4:8000'}).raise_for_status()
        self.post('commit',self.ticket(plan,confirm_removed=1),409)
        self.assertEqual(set(self.members()),{self.old,'http://192.0.2.4:8000'})
        refreshed=self.preview('192.0.2.3:8000',mode='replace')
        self.post('commit',self.ticket(refreshed,confirm_removed=2))
        self.assertEqual(self.members(),['http://192.0.2.3:8000'])

    def test_previous_token_cannot_confirm_a_replacement_or_a_legacy_preview(self):
        text = '192.0.2.8:8000'
        initial = self.preview(text)
        second = self.preview(text)
        self.assertNotEqual(initial['preview_token'],second['preview_token'])
        self.post('issues',self.ticket(initial,state='duplicate'),409)
        self.post('commit',self.ticket(initial),409)
        plain = self.post('preview',dict(collection=self.group,text=text))
        self.assertEqual(plain['batch_id'],second['batch_id'])
        self.assertIn('rows',plain)
        self.post('commit',self.ticket(second),409)
        self.assertEqual(self.members(),[self.old])
        report=self.post('commit',dict(batch_id=plain['batch_id']))
        self.assertEqual(report['members']['total'],2)
        for i in range(gui.IMPORT_PLANS):
            self.preview('192.0.2.1:'+str(9000+i))
        self.post('commit',dict(batch_id=plain['batch_id']),409)

    def test_repair_refuses_credentials_and_leaves_prior_plan_intact(self):
        plan=self.preview('broken')
        body=dict(collection=self.group,compact=True,text='broken',
                  corrections=[dict(line=1,replacement='http://name:PRIVATE-MARKER@host.invalid:8080')])
        refusal=self.post('preview',body,400)
        self.assertEqual(refusal['line'],1)
        self.assertEqual(self.post('issues',self.ticket(plan,state='rejected'))['matched'],1)
        self.assertEqual(self.members(),[self.old])

    def test_partial_report_keeps_bounded_line_numbers(self):
        plan=self.preview('192.0.2.1:8080\n'+'bad\n'*115)
        report=self.post('commit',self.ticket(plan,allow_partial=True))
        self.assertEqual(report['counts']['rejected'],115)
        self.assertEqual(report['rejected_lines'],list(range(2,52)))

    def test_valid_edit_drops_previous_preview_only_when_explicitly_superseded(self):
        plan = self.preview('bad')
        other = self.preview('different')
        corrected = self.preview('bad', corrections=[dict(line=1, replacement='192.0.2.1:8080')],
                                 previous_token=plan['preview_token'])
        self.post('commit', self.ticket(plan, allow_partial=True), 409)
        self.assertEqual(self.post('issues', self.ticket(other, state='rejected'))['matched'], 1)
        self.assertEqual(self.post('commit', self.ticket(corrected))['counts']['added'], 1)

    def test_manual_changes_or_archival_block_the_confirmed_plan(self):
        address = 'http://192.0.2.1:8000'
        original = self.preview(address)
        self.client.post('/api/collections/members', json={
            'collection':self.group,'proxies':address}).raise_for_status()
        self.post('commit',self.ticket(original),409)
        other = self.preview('192.0.2.2:8000')
        with closing(proxytool.open_db(self.path)) as conn, conn:
            db.archive_collection(conn, self.group)
        self.post('commit',self.ticket(other),409)
        self.assertEqual(set(self.members()), {self.old, address})
