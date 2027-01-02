"""Desktop intake of synthetic CLI bundles without giving the server a path or launching a checker."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle, bundle_panel as device_bundle_panel
from proxy_workbench.desktop.updates import version_notice
from tests.web import test_gui_session
from tests.proxies.checks import test_personal_browser
from tests.support.offline_guard import offline_network


ROUTE = '/api/device-bundle-review'
BINARY = b'SYNTHETIC-CLIENT-PRIVATE'
POLICY = b'{"schema":1,"serverVersion":"1.19.35","minClientVer":{"sing-box":"1.11.0","mihomo":"1.19.35"}}'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(raw):
    return base64.b64encode(raw).decode('ascii')


def selection(version, *, mixed=False, credentials=False):
    uri = b'http://' + (b'PRIVATE:PRIVATE@' if credentials else b'') + b'private.invalid:8080\n'
    pool, tags, policy = bundle._profile(uri, 'links')
    files = {'server.json': POLICY}
    clients = []
    for kind, requested in [('sing-box', version)] + ([('clash', None)] if mixed else []):
        name = bundle._filename(kind, requested)
        files[name] = bundle._render(kind, requested, pool, tags, policy, credentials)
        clients.append(dict(client=kind, filename=name, ready=True,
                            client_check=dict(installed_version=requested or '1.19.35')))
    files['bundle.json'] = bundle._manifest(dict(clients=clients, server_source='snapshot',
                                                  client_matrix_required=mixed), files)
    return dict(sha256=digest(files['bundle.json']), files={k: encode(v) for k, v in files.items()}, unexpected=False)


def save(path, item):
    path.mkdir(mode=0o700)
    for name, value in item['files'].items():
        (path / name).write_bytes(base64.b64decode(value))
        (path / name).chmod(0o600)
    return sorted(path.iterdir())


def server(raw=POLICY):
    return dict(content=encode(raw), sha256=digest(raw))


def request():
    return dict(confirm_owner=True, confirm_credentials=True, server=server(),
                client=dict(program='sing-box', version='1.13.5', minimum='1.11.0',
                            sha256=digest(BINARY), observed_sha256=digest(BINARY)),
                bundles=[selection('1.13.5', credentials=True), selection('1.14.0', mixed=True)])


class Review(unittest.TestCase):
    session = test_gui_session.GuiSessionTests.session

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        test_gui_session.GuiSessionTests.setUp(self)
        self.headers['X-Workbench-Session'] = self.session()
        self.body = request()

    def post(self, code=200):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            response = self.browser.post(ROUTE, json=self.body, headers=self.headers)
        self.assertEqual(response.status_code, code, response.text)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        for marker in ('PRIVATE', 'private.invalid', digest(POLICY), digest(BINARY), self.body['bundles'][0]['sha256']):
            self.assertNotIn(marker, response.text)
        return response.json()

    def test_selected_client_and_saved_floors(self):
        report = self.post()
        self.assertTrue(report['files_ok'])
        self.assertEqual(report['compatibility'], 'unverified')
        self.assertEqual(report['client_check'], 'not_run')
        self.assertEqual(report['within_limits'], 1)
        first, second = report['bundles']
        self.assertTrue(second['additional_checks'])
        self.assertEqual(first['clients'][0]['status'], 'within_limits')
        self.assertEqual([c['status'] for c in second['clients']], ['wrong_program', 'version_too_old'])
        self.assertEqual(second['clients'][1]['minimum_version'], '1.14.0')
        self.body['client']['minimum'] = '1.14.0'
        self.assertEqual(self.post()['within_limits'], 0)
        self.body['client']['version'] = '1.15.1'
        self.assertEqual(self.post()['bundles'][0]['clients'][0]['status'], 'version_unverified')
        self.body['client'].update(program='mihomo', version='1.19.35', minimum='1.19.35')
        self.assertEqual(self.post()['bundles'][1]['clients'][0]['status'], 'within_limits')

    def test_current_policy_and_downgrade(self):
        for raw, status in [(POLICY.replace(b'1.11.0', b'1.13.6'), 'version_too_old'),
                            (POLICY.replace(b'1.19.35', b'1.19.34'), 'server_downgrade'),
                            (POLICY.replace(b'"sing-box":"1.11.0",', b''), 'missing_server_minimum')]:
            self.body['server'] = server(raw)
            row = self.post()['bundles'][0]
            self.assertFalse(row['same_snapshot'])
            self.assertEqual(row['clients'][0]['status'], status)
        self.body['server'] = server(POLICY.replace(b'"schema":1', b'"schema":1,"schema":1'))
        self.assertEqual(self.post(409)['code'], 'invalid_server_requirements')

    def test_bad_second_selection_cannot_hide_or_approve_other_profiles(self):
        self.body['client']['version'] = '1.14.0'
        for name, code in [('server.json', 'snapshot_mismatch'), ('bundle.json', 'manifest_mismatch'),
                           ('personal-device.yaml', 'profile_mismatch')]:
            item = selection('1.14.0', mixed=True)
            self.body['bundles'][1] = item
            item['files'][name] = encode(base64.b64decode(item['files'][name]) + b' ')
            report = self.post()
            self.assertFalse(report['files_ok'])
            self.assertEqual(report['within_limits'], 1)
            self.assertEqual(report['bundles'][1]['code'], code)
            if code == 'manifest_mismatch':
                self.assertEqual(report['bundles'][1]['clients'], [])
        del item['files']['personal-device.yaml']
        self.assertEqual(self.post()['bundles'][1]['code'], 'missing_file')
        item['unexpected'] = True
        self.assertEqual(self.post()['bundles'][1]['code'], 'unexpected_file')

    def test_fingerprints_and_confirmations(self):
        self.body['confirm_credentials'] = False
        self.assertEqual(self.post()['bundles'][0]['code'], 'credential_confirmation_required')
        self.body['client']['observed_sha256'] = 'a' * 64
        self.assertEqual(self.post(409)['code'], 'client_mismatch')
        self.body['client']['observed_sha256'] = digest(BINARY)
        self.body['server']['sha256'] = 'a' * 64
        self.assertEqual(self.post(409)['code'], 'server_mismatch')
        self.body['confirm_owner'] = 1
        self.assertEqual(self.post(409)['code'], 'confirmation_required')

    def test_hash_alone_cannot_bypass_profile_structure(self):
        item = self.body['bundles'][0]
        files = item['files']
        data = b'{"PRIVATE":"invalid configuration"}'
        files['sing-box-1.13.5.json'] = encode(data)
        manifest = json.loads(base64.b64decode(files['bundle.json']))
        manifest['profiles']['sing-box@1.13.5']['sha256'] = digest(data)
        raw = json.dumps(manifest).encode()
        item['sha256'] = digest(raw)
        files['bundle.json'] = encode(raw)
        result = self.post()
        self.assertEqual(result['bundles'][0]['code'], 'invalid_profile')
        self.assertEqual(result['within_limits'], 0)

    def test_plain_uri_requires_the_exact_hiddify_release(self):
        policy = POLICY.replace(b'"mihomo":"1.19.35"', b'"hiddify-core":"6.1.0"')
        links = b'http://private.invalid:8080\n'
        raw = json.dumps(dict(schema='device-bundle-check/1', server_source='snapshot', server_sha256=digest(policy),
                              profiles=dict(hiddify=dict(installed='6.1.0', sha256=digest(links))))).encode()
        files = {'bundle.json': encode(raw), 'server.json': encode(policy), 'hiddify.txt': encode(links)}
        self.body.update(server=server(policy), bundles=[dict(files=files, sha256=digest(raw), unexpected=False)])
        self.body['client'].update(program='hiddify-core', version='6.1.0', minimum='6.1.0')
        self.assertEqual(self.post()['within_limits'], 1)
        self.body['client']['version'] = '6.1.1'
        self.assertEqual(self.post()['bundles'][0]['clients'][0]['status'], 'version_unverified')

    def test_session_and_limits(self):
        self.assertEqual(self.browser.post(ROUTE, json=self.body).status_code, 403)
        self.assertEqual(self.browser.post(ROUTE, json=self.body,
                                           headers={'X-Workbench-Token': self.app.token}).status_code, 403)
        self.assertEqual(self.browser.post(ROUTE, headers={**self.headers, 'Content-Type': 'application/json'},
                                           content=b'{"client":1,"client":2}').status_code, 400)
        for obj in [self.body, self.body['client'], self.body['server'], self.body['bundles'][0]['files']]:
            obj['/PRIVATE'] = 'x'
            self.assertEqual(self.post(400)['code'], 'invalid_request')
            del obj['/PRIVATE']
        self.body['bundles'] = [self.body['bundles'][1]] * 9
        self.assertEqual(self.post()['bundles'][-1]['code'], 'too_many_profiles')
        self.body['bundles'] *= 2
        self.assertEqual(self.post(400)['code'], 'invalid_request')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
class Desktop(unittest.TestCase):
    def test_review_copy_and_reject_changes(self):
        from playwright.sync_api import expect

        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        test_personal_browser.PersonalBrowser.setUp(self)
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        policy, binary = home / 'PRIVATE-server', home / 'PRIVATE-core'
        binary.write_bytes(BINARY)
        policy.write_bytes(POLICY)
        body = request()
        sets = [save(home / f'PRIVATE-{i}', item) for i, item in enumerate(body['bundles'])]
        if sys.platform in ('darwin', 'linux'):
            args = ['device-bundle', '--verify-files', '--confirm-owner', '--confirm-credentials']
            for files, item in zip(sets, body['bundles']):
                args.extend(['--recheck-bundle', str(files[0].parent), item['sha256']])
            proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *args], capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertTrue(json.loads(proc.stdout)['ok'])

        page = self.page
        nav = page.locator('.nav[data-tab=mobile]')
        if not nav.is_visible():
            page.locator('#workspace-mode').click()
        nav.click()
        panel = page.locator('#device-bundle-review')
        expect(panel).to_be_visible()
        panel.locator('summary').click()
        expect(panel.locator('details')).to_have_attribute('open', '')
        button = test_personal_browser.PersonalBrowser.button
        add_bundle = button(panel, 'Add bundle')
        expect(add_bundle).to_be_visible()
        add_bundle.click()
        files = panel.locator('input[type=file]')
        for i, value in enumerate([policy, binary, *sets]):
            files.nth(i).set_input_files(value)
        hashes = panel.get_by_placeholder('SHA-256')
        for i, digest_value in enumerate([digest(POLICY), digest(BINARY), *(s['sha256'] for s in body['bundles'])]):
            hashes.nth(i).fill(digest_value)
        versions = panel.get_by_placeholder('X.Y.Z')
        versions.first.fill('1.13.5')
        versions.last.fill('1.11.0')
        run = button(panel, 'Verify and preview')
        expect(run).to_be_disabled()
        for checkbox in panel.get_by_role('checkbox').all():
            checkbox.check()
        output = panel.get_by_role('status')
        with page.expect_request('**' + ROUTE) as request_info:
            run.click()
        posted = request_info.value
        self.assertNotIn('PRIVATE', posted.post_data)
        self.assertNotIn(encode(BINARY), posted.post_data)
        self.assertEqual(posted.post_data_json, body)
        expect(output).to_contain_text('Profiles within version limits · 1')
        expect(output).to_contain_text('Version below the minimum')
        expect(output).to_contain_text('Import and connectivity are unverified')
        copy = save(home / 'PRIVATE-copy', body['bundles'][1])
        (home / 'PRIVATE-copy' / 'personal-device.yaml').write_bytes(b'PRIVATE')
        files.nth(3).set_input_files(copy)
        expect(output).to_be_empty()
        expect(run).to_be_disabled()
        for checkbox in panel.get_by_role('checkbox').all():
            checkbox.check()
        run.click()
        expect(output).to_contain_text('SHA-256 mismatch')
        expect(output).to_contain_text('Profiles within version limits · 1')
        files.nth(3).set_input_files(sets[1])
        versions.first.fill('1.14.0')
        expect(output).to_be_empty()
        expect(run).to_be_disabled()
        for checkbox in panel.get_by_role('checkbox').all():
            checkbox.check()

        handler = device_bundle_panel.handler

        def change_during_review(app, payload):
            response = handler(app, payload)
            policy.write_bytes(POLICY + b' ')
            return response

        with patch.object(device_bundle_panel, 'handler', side_effect=change_during_review):
            run.click()
            expect(output).to_contain_text('Selection changed')
        expect(output).not_to_contain_text('Profiles within version limits')
        button(panel, 'Close and clear').click()
        panel.locator('summary').click()
        expect(files.first).to_have_value('')
