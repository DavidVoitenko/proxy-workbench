"""Loopback Desktop and CLI use the same synthetic evidence and decision log."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
import os
import socket
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web import http as gui_http
from proxy_workbench.proxies.providers import replacement as provider_replacement
from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.base import secrets
from tests.proxies.own import test_provider_sync as fixture
from tests.support import web_support
from tests.support.offline_guard import offline_network


ROUTE = '/api/personal/provider-replacement'
TARGET = 'https://owned.invalid/private-path'


def seed(case):
    account = fixture.ProviderTests()
    account.desk = case.server.app.personal
    account.requests, account.pages = [], []
    vault = secrets.MemoryVault()
    account.desk._factory = lambda: vault
    account.desk.sync.transport = httpx.MockTransport(account.response)
    account.connect(*(fixture.row(i, host=f'11.22.33.{i}') for i in range(1, 5)))
    case.addCleanup(lambda: case.assertEqual(len(account.requests), 1))
    case.enterContext(patch.object(vault, 'get', side_effect=AssertionError('vault read')))
    case.conn = account.desk._db['system']
    rows = sorted(account.listing(), key=lambda row: row['proxy'])
    stamp = int(time.time()) - 10
    for age in (1200, 600, 0):
        for i, row in enumerate(rows):
            case.assertTrue(personal_history.record(case.conn, row['id'], row['revision'], TARGET,
                            'passed' if i == 3 else 'proxy_timeout', 15, stamp - age))
    entries = [dict(id=row['id'], revision=row['revision']) for row in rows]
    day = datetime.now(timezone.utc).date()
    return dict(schema='provider-replacement-policy/1', source='webshare', static=entries[:3],
                controls=entries[3:], owned_profiles=[personal_history.profile_id(TARGET)],
                limit=2, already_submitted=[], prior_used=0, period_start=str(day - timedelta(days=1)),
                period_end=str(day + timedelta(days=3)))


class RefusedBodyTests(unittest.TestCase):
    def test_refusal_shuts_down_writes_first_and_bounds_volume_and_time(self):
        from unittest.mock import Mock, call

        connection = Mock()
        connection.recv.side_effect = lambda size: b'x' * size
        with patch.object(gui_http.time, 'monotonic', return_value=1.0):
            gui_http._finish_refusal(connection)
        self.assertEqual(connection.method_calls[0], call.shutdown(socket.SHUT_WR))
        self.assertEqual(connection.recv.call_count, 64)
        self.assertEqual(connection.recv.call_args, call(65536))
        self.assertEqual(sum(args.args[0] for args in connection.recv.call_args_list), 4 * 1024 * 1024)

        connection.reset_mock()
        remaining = [2 * 1024 * 1024]

        def drain(size):
            if not remaining[0]:
                return b''
            chunk = min(size, remaining[0])
            remaining[0] -= chunk
            return b'x' * chunk

        connection.recv.side_effect = drain
        with patch.object(gui_http.time, 'monotonic', return_value=1.0):
            gui_http._finish_refusal(connection)
        self.assertEqual(connection.method_calls[0], call.shutdown(socket.SHUT_WR))
        self.assertEqual(remaining[0], 0)
        self.assertEqual(connection.recv.call_count, 33)

        connection.reset_mock()
        connection.recv.side_effect = lambda size: b'x' * size
        with patch.object(gui_http.time, 'monotonic', side_effect=[1.0, 1.5, 2.5]):
            gui_http._finish_refusal(connection)
        connection.recv.assert_called_once_with(65536)
        self.assertAlmostEqual(connection.settimeout.call_args.args[0], 1.0)

        connection.reset_mock()
        connection.recv.side_effect = ConnectionResetError(10054, 'reset')
        with patch.object(gui_http.time, 'monotonic', return_value=1.0):
            gui_http._finish_refusal(connection)
        self.assertEqual(connection.method_calls[0], call.shutdown(socket.SHUT_WR))

    def test_respond_finishes_refusal_only_on_windows_when_closing_rejection(self):
        from io import BytesIO
        from unittest.mock import Mock

        def run(platform, code, close_connection):
            handler = object.__new__(gui_http.BrowserSessionMixin)
            handler.headers = {}
            handler.wfile = BytesIO()
            handler.connection = Mock()
            handler.close_connection = close_connection
            handler.send_response = Mock()
            handler.send_header = Mock()
            handler.end_headers = Mock()
            with patch.object(gui_http.sys, 'platform', platform), \
                    patch.object(gui_http, '_finish_refusal') as finish:
                handler.respond(code, {'code': 'invalid_request'})
            return finish

        run('win32', 413, True).assert_called_once()
        for platform, code, closing in (
            ('linux', 413, True),
            ('darwin', 413, True),
            ('win32', 200, True),
            ('win32', 413, False),
        ):
            with self.subTest(platform=platform, code=code, closing=closing):
                run(platform, code, closing).assert_not_called()


class ProviderUI(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.client = self.server.client
        self.policy = seed(self)
        self.preview = dict(action='preview', policy=self.policy)

    def post(self, payload, error=None):
        response = self.client.post(ROUTE, json=payload)
        self.assertEqual(response.status_code, 400 if error else 200, response.text)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        for marker in ('acc_', '11.22.', 'owned.invalid', 'private-path', str(self.home), fixture.PASSWORD,
                       fixture.TOKEN, fixture.USER, personal_history.profile_id(TARGET)):
            self.assertNotIn(marker, response.text)
        result = response.json()
        self.assertEqual(result.get('code'), error)
        return result

    def test_owner_only_no_files_paths_or_extra_fields(self):
        page = self.client.get('/').text
        self.assertLess(page.index('/provider-replacement.js'), page.index('/personal.js'))
        self.assertIn(ROUTE, self.client.get('/provider-replacement.js').text)
        self.assertEqual(self.client.post(ROUTE, json={}, headers={'X-Workbench-Token':'wrong'}).status_code, 403)
        self.assertEqual(self.client.post(ROUTE + '?file=private', json=self.preview).status_code, 400)
        headers = {'Content-Type':'application/json'}
        self.assertEqual(self.client.post(ROUTE, content=b'{"action":1,"action":2}', headers=headers).status_code, 400)
        refused = self.client.post(ROUTE, content=b' ' * 131073, headers=headers)
        self.assertEqual(refused.status_code, 413)
        self.assertEqual(refused.headers['connection'], 'close')
        self.assertEqual(refused.json()['code'], 'invalid_request')
        for changes in (dict(path=str(self.home)), dict(action='apply'), dict(confirm=True), dict(file='a')):
            self.post(dict(self.preview, **changes), 'invalid_request')
        for policy in ('/private', dict(self.policy, address='11.22.33.1'), dict(self.policy, prior_used=True),
                       dict(self.policy, static=[dict(self.policy['static'][0], secret='private')])):
            self.post(dict(self.preview, policy=policy), 'invalid_policy')

    def test_decisions_reread_and_cli_interoperate(self):
        result = self.post(self.preview)
        self.assertEqual(result['planned'], 2)
        self.assertIsNone(self.conn.execute("SELECT 1 FROM sqlite_master WHERE name='provider_replacement'").fetchone())
        record = dict(action='record', policy=self.policy, decision='submitted', item=1,
                      revision=result['revision'], confirm=True)
        for changes in (dict(item=True), dict(decision='submit'), dict(confirm=1), dict(revision='wrong')):
            self.post(dict(record, **changes), 'invalid_request')
        self.post(dict(record, item=3), 'not_eligible')
        self.post(dict(record, policy=dict(self.policy, limit=4)), 'revision_conflict')
        saved = self.post(record)
        self.assertEqual(saved['remaining'], 1)
        self.post(record, 'revision_conflict')
        self.post(dict(record, revision=saved['revision']), 'not_eligible')
        file = self.home / 'policy.json'
        file.write_text(json.dumps(self.policy), encoding='utf-8')
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(provider_replacement.main(['--data', str(self.home), '--policy', str(file),
                              '--record', 'kept', '--revision', saved['revision'], '--item', '2']), 0)
        reread = self.post(self.preview)
        self.assertEqual(reread['revision'], json.loads(out.getvalue())['revision'])
        self.assertEqual([row['state'] for row in reread['rows']], ['already_submitted','kept','review'])
        self.assertEqual(reread['remaining'], 1)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM provider_replacement').fetchone()[0], 2)

    def test_only_one_concurrent_decision_can_use_the_preview(self):
        plan = self.post(self.preview)
        record = dict(action='record', policy=self.policy, decision='submitted', confirm=True,
                      revision=plan['revision'])
        with ThreadPoolExecutor(max_workers=2) as workers:
            futures = [workers.submit(self.client.post, ROUTE, json=dict(record, item=i)) for i in (1, 2)]
            replies = [future.result() for future in futures]
        self.assertCountEqual([reply.status_code for reply in replies], [200, 400])
        self.assertCountEqual([reply.json().get('code') for reply in replies], [None, 'revision_conflict'])
        self.assertEqual(self.post(self.preview)['remaining'], 1)

    def test_new_success_after_preview_invalidates_decision(self):
        report = self.post(self.preview)
        entry = self.policy['static'][0]
        self.assertTrue(personal_history.record(self.conn, entry['id'], entry['revision'], TARGET,
                                                'passed', 15, time.time() - 1))
        self.post(dict(action='record', decision='kept', confirm=True, item=1, policy=self.policy,
                       revision=report['revision']), 'revision_conflict')
        self.assertEqual(self.post(self.preview)['rows'][0]['state'], 'recovered')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class ReplacementBrowser(unittest.TestCase):
    def test_review_confirm_cancel_edit_and_reread(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        policy = seed(self)
        area = self.page.locator('#personal-proxies')

        def button(name):
            return area.get_by_role('button', name=name, exact=True)

        button('Review replacements').click()
        for i in range(1, 5):
            area.get_by_label(f'http://11.22.33.{i}:8500').select_option('fixed' if i < 4 else 'control')
        area.get_by_role('checkbox').check()
        area.get_by_label('First day (UTC)').fill(policy['period_start'])
        area.get_by_label('End date, excluded (UTC)').fill(policy['period_end'])
        limit = area.get_by_label('Replacement limit')
        limit.fill('2')
        review = button('Review saved checks')
        with self.page.expect_response('**' + ROUTE) as reply:
            review.click()
        payload = reply.value.request.post_data_json
        self.assertEqual(payload['action'], 'preview')
        self.assertCountEqual(payload['policy']['static'], policy['static'])
        self.assertEqual(payload['policy'], dict(policy, static=payload['policy']['static']))
        expect(area).to_contain_text('Ready for review 2')
        expect(area).to_contain_text('No slot left')
        limit.fill('1')
        expect(area.locator('table')).to_have_count(0)
        with self.page.expect_response('**' + ROUTE) as refresh:
            review.click()
        record = button('Record an existing request')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        record.click()
        expect(record).to_be_visible()
        self.page.once('dialog', lambda dialog: dialog.accept())
        with self.page.expect_response('**' + ROUTE) as saved:
            record.click()
        self.assertEqual(saved.value.request.post_data_json,
            dict(action='record', policy=dict(payload['policy'], limit=1), item=1, decision='submitted',
                 revision=refresh.value.json()['revision'], confirm=True))
        expect(area).to_contain_text('Decision recorded locally')
        expect(record).to_have_count(0)
        with self.page.expect_response('**' + ROUTE) as reread:
            review.click()
        self.assertEqual(reread.value.json()['revision'], saved.value.json()['revision'])
        expect(area).to_contain_text('Request already counted')
        expect(area).to_contain_text('Remaining 0')
        for marker in ('acc_', 'private-path', fixture.PASSWORD, saved.value.json()['revision']):
            self.assertNotIn(marker, area.inner_html())
        button('Close').click()
        expect(area).not_to_contain_text('11.22.')
