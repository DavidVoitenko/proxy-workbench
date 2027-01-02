"""Desktop additions to a private schema 2 snapshot, on disposable loopback listeners only."""
import base64
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import omega_profile
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.own import test_omegadesk207 as desk
from tests.proxies.checks import test_personal_browser as browser
from tests.support import web_support
from tests.support.offline_guard import offline_network


def snapshot():
    options = json.loads(omega_profile.render(8899, confirm_local=True))
    options['+Workbench 2'] = {**options['+Workbench'], 'name': 'Workbench 2'}
    options['+Personal routes'] = dict(
        name='Personal routes', profileType='SwitchProfile', defaultProfileName='direct',
        rules=[dict(profileName='Workbench', condition=dict(
            conditionType='HostWildcardCondition', pattern='*.original.invalid'))])
    options['-startupProfileName'] = 'Personal routes'
    options['-quickSwitchProfiles'] = ['direct', 'Workbench']
    return json.dumps(options).encode()


def encoded(raw):
    return base64.b64encode(raw).decode('ascii')


class MergeDesktop(unittest.TestCase):
    add = desk.OmegaDesktop.add
    check = desk.OmegaDesktop.check
    connect = desk.OmegaDesktop.connect
    disconnect = desk.OmegaDesktop.disconnect
    start_gateway = desk.OmegaDesktop.start_gateway
    post = desk.OmegaDesktop.post

    def setUp(self):
        if self._testMethodName.startswith('test_chrome'):
            browser.PersonalBrowser.setUp(self)
        else:
            guard = self.enterContext(offline_network())
            self.addCleanup(self.assertEqual, guard, [])
            self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
            self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
            self.server = self.enterContext(closing(web_support.ServerFixture(self.home)))
            self.server.app.personal._factory = lambda: None
        self.start_gateway()
        self.source = snapshot()
        self.fields = dict(name='workbench', backup=encoded(self.source))

    def preview(self):
        plan = self.post('omega-merge-plan', **self.fields)
        self.assertEqual(set(plan), {'preserved', 'revision', 'sha256', 'port', 'suffix'})
        self.assertEqual((plan['preserved'], plan['suffix'], plan['port']), (3, 3, self.listener.port))
        for marker in ('Personal routes', 'original.invalid', 'workbench', self.fields['backup']):
            self.assertNotIn(marker, repr(self.server.app._omega_plan[-1]))
        self.assertEqual(len(self.server.app._omega_plan[-1]), 32)
        return dict(**self.fields, confirm=True, revision=plan['revision'], suffix=plan['suffix'])

    def test_exact_input_limit_and_cli_equivalence(self):
        raw = self.source.ljust(1024 * 1024)
        self.fields.update(backup=encoded(raw), name='Локальный')
        plan = self.post('omega-merge-plan', **self.fields)
        self.assertIsNone(plan['suffix'])
        reply = self.post('omega-merge-download', confirm=True, revision=plan['revision'], suffix=None, **self.fields)
        data = reply['content'].encode()
        self.assertEqual(hashlib.sha256(data).hexdigest(), plan['sha256'])
        original = self.home / 'before.bak'
        original.write_bytes(raw)
        output = self.home / 'after.bak'
        self.assertEqual(omega_profile.main(['--port', str(self.listener.port), '--confirm-local',
            '--profile-name', self.fields['name'], '--base-backup', str(original), '--output', str(output)]), 0)
        self.assertEqual(data, output.read_bytes())
        self.assertEqual(original.read_bytes(), raw)

    def test_binding_confirmation_expiry_replay_and_listener(self):
        for update in (dict(backup=encoded(self.source + b' ')), dict(name='workbench 3'),
                       dict(suffix=2), dict(suffix=3.0), dict(suffix=None)):
            request = self.preview()
            self.post('omega-merge-download', 409, **{**request, **update})
            self.post('omega-merge-download', 409, **request)
        request = self.preview()
        for update in (dict(confirm=1), dict(port=8899), dict(host='127.0.0.1'), dict(on_conflict='replace')):
            self.post('omega-merge-download', 400, **{**request, **update})
        self.post('omega-download', 409, confirm=True, revision=request['revision'])
        request = self.preview()
        self.server.app._omega_plan = (request['revision'], 0, *self.server.app._omega_plan[2:])
        self.post('omega-merge-download', 409, **request)
        request = self.preview()
        self.disconnect()
        self.connect()
        self.post('omega-merge-download', 409, **request)
        request = self.preview()
        result = self.post('omega-merge-download', **request)
        merged = json.loads(result['content'])
        self.assertEqual(merged.pop('+workbench 3')['fallbackProxy']['port'], self.listener.port)
        self.assertEqual(merged, json.loads(self.source))
        self.post('omega-merge-download', 409, **request)

    def test_no_paths_credentials_scripts_silent_drops_or_duplicate_keys(self):
        original = json.loads(self.source)
        old = original['+Workbench']
        for field in ('path', 'filename', 'gateway', 'port', 'content'):
            self.post('omega-merge-plan', 400, **self.fields, **{field: 'private-password.bak'})
        for name in ('', 'direct', 'sYSTEM', 'Bearer private-password', 'x' * 65, 'bad\nname', 'foo@bar'):
            reply = self.post('omega-merge-plan', 400, name=name, backup=self.fields['backup'])
            self.assertEqual(reply, {'code': 'invalid_profile_name'})
        for raw in (b'/private-password.bak', b'\xff', b'[' * 5000, self.source.ljust(1024 * 1024 + 1),
                    b'{"schemaVersion":1,"schemaVersion":2,"-downloadInterval":0}',
                    b'{"schemaVersion":2,"-downloadInterval":NaN}',
                    *[json.dumps({**original, **change}).encode() for change in (
                        {'-unknown': 'private-password'}, {'-quickSwitchProfiles': ['missing']},
                        {'+Workbench': {**old, 'auth': {'password': 'private-password'}}},
                        {'+Workbench': {**old, 'pacScript': 'alert(1)'}},
                        {'+Workbench': {**old, 'ruleListUrl': 'https://private.invalid/'}},
                        {'+Workbench': {**old, 'revision': []}}, {'-startupProfileName': 'New'},
                        {'+Workbench': {**old, 'fallbackProxy': {**old['fallbackProxy'], 'port': True}}})]):
            reply = self.post('omega-merge-plan', 400, name='New', backup=encoded(raw))
            self.assertEqual(reply, {'code': 'invalid_or_unsupported_backup'})

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_reviews_cancels_and_downloads_only_the_verified_file(self):
        from playwright.sync_api import expect

        page = self.page
        page.locator('.nav[data-tab="gateway"]').click()
        area = page.locator('#developer-export')
        tools = area.locator('#developer-export-tool')
        tools.select_option('zeroomega')
        area.get_by_role('checkbox', name='Keep settings from my ZeroOmega backup').check()
        expect(area.locator('#developer-export-download')).to_be_hidden()
        file = area.locator('#developer-export-omega-file')
        name = area.locator('#developer-export-omega-name')
        preview = area.get_by_role('button', name='Preview changes')
        download = area.locator('#developer-export-omega-download')
        summary = area.locator('#developer-export-omega-summary')
        source = self.home / 'private-original.bak'
        source.write_bytes(self.source)
        requests = []
        page.on('request', lambda r: requests.append(r.post_data_json) if r.url.endswith('/api/developer-export') else None)
        file.set_input_files(source)
        preview.click()
        expect(summary).to_contain_text('Name taken')
        expect(summary).to_contain_text('Workbench 3')
        expect(summary).to_contain_text('127.0.0.1:' + str(self.listener.port))
        self.assertNotIn('original.invalid', area.inner_text())
        self.assertNotIn('Personal routes', area.inner_text())
        self.assertNotIn(source.name, repr(requests))
        page.once('dialog', lambda d: d.dismiss())
        download.click()
        self.assertEqual([r['action'] for r in requests], ['omega-merge-plan'])
        name.fill('Different')
        expect(download).to_be_hidden()
        expect(summary).to_be_empty()
        name.fill('workbench')
        preview.click()
        expect(summary).to_contain_text('workbench 3')
        prompts = []
        page.once('dialog', lambda d: (prompts.append(d.message), d.accept()))
        with page.expect_download() as downloaded:
            download.click()
        self.assertIn('workbench 3', prompts[0])
        self.assertEqual(requests[-1]['suffix'], 3)
        self.assertEqual(downloaded.value.suggested_filename, 'workbench-zeroomega-merged.bak')
        options = json.loads(downloaded.value.path().read_bytes())
        new = options.pop('+workbench 3')
        self.assertEqual(new['fallbackProxy'], dict(scheme='http', host='127.0.0.1', port=self.listener.port))
        self.assertEqual(options, json.loads(self.source))
        self.assertEqual(source.read_bytes(), self.source)
        expect(file).to_have_value('')
        expect(download).to_be_hidden()
        file.set_input_files(source)
        preview.click()
        expect(download).to_be_visible()
        downloads = []
        page.on('download', lambda d: downloads.append(d.suggested_filename))

        def alter_response(route):
            raw, _, _ = omega_profile.merge_backup(self.source, 'Workbench', self.listener.port)
            changed = json.loads(raw)
            changed['-startupProfileName'] = 'direct'
            route.fulfill(json=dict(filename='workbench-zeroomega-merged.bak', port=self.listener.port,
                                    content=json.dumps(changed)))

        page.route('**/api/developer-export', alter_response, times=1)
        page.once('dialog', lambda d: d.accept())
        download.click()
        expect(area.locator('#developer-export-status')).to_contain_text('The settings could not be prepared.')
        self.assertEqual(downloads, [])
        tools.select_option('curl')
        expect(file).to_have_value('')
        expect(summary).to_be_empty()
