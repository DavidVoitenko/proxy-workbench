"""Approved local Git objects through the real Desktop route, with optional Chrome."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.integrations.gallery import profiles as profile_gallery
from proxy_workbench.proxies.checks import profiles
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture

ENTRY = 'community-test'
FILE = f'examples/gallery/{ENTRY}.json'
ROUTE = '/api/profile-gallery'
PREFIX = 'PROXY_WORKBENCH_GALLERY_'


class CommunityDesktop(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = self.root / 'data'
        self.home.mkdir()
        self.clone = self.root / 'private-clone'
        self.clone.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
        self.env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL='',
                        GIT_AUTHOR_NAME='Test', GIT_COMMITTER_NAME='Test',
                        GIT_AUTHOR_EMAIL='test@example.invalid', GIT_COMMITTER_EMAIL='test@example.invalid')
        self.git('init', '--template=', '--initial-branch=main')
        bundle = os.environ.get('PROXY_WORKBENCH_TEST_COMMUNITY_BUNDLE')
        if bundle:
            approval = json.loads(Path(bundle).with_name('approval.json').read_text())
            self.first, self.second = approval['commits']
            self.digests = approval['digests']
            self.git('bundle', 'unbundle', bundle)
        else:
            self.digests = []
            self.first = self.commit(2)
            self.second = self.commit(3, self.first)
        self.git('update-ref', 'refs/heads/main', self.first)
        # Dirty source and a checker from the external project must be ignored.
        bad = self.clone / 'packaging/check_gallery.py'
        bad.parent.mkdir()
        bad.write_text("raise SystemExit('untrusted')", encoding='utf-8')
        target = self.clone / FILE
        target.parent.mkdir(parents=True)
        target.write_text('Bearer PRIVATE_MARKER', encoding='utf-8')
        self.enterContext(patch.dict(os.environ, {
            PREFIX + 'REPOSITORY': str(self.clone),
            PREFIX + 'APPROVED_COMMIT': self.first, PREFIX + 'FROM_COMMIT': ''}))

    def git(self, *args):
        return subprocess.check_output(['git', *args], env=self.env, cwd=self.clone).decode().strip()

    def commit(self, attempts, parent=None):
        data = profile_gallery.read_install_source('service-basic').entry
        document = data.as_dict()
        spec = data.spec.copy_of(attempts=attempts)
        document.update(id=ENTRY, title='Delivery check')
        document['profile'].update(config=spec.as_dict(), digest=spec.digest, name='Community delivery')
        file = self.root / 'entry.json'
        file.write_bytes(profile_gallery._dumps(document).encode())
        self.digests.append(hashlib.sha256(file.read_bytes()).hexdigest())
        blob = self.git('hash-object', '-w', str(file))
        self.git('update-index', '--add', '--cacheinfo', '100644', blob, FILE)
        return self.git('commit-tree', self.git('write-tree'), '-m', 'approved',
                        *(['-p', parent] if parent else []))

    def advance(self):
        self.git('update-ref', 'refs/heads/main', self.second, self.first)
        os.environ[PREFIX + 'APPROVED_COMMIT'] = self.second
        os.environ[PREFIX + 'FROM_COMMIT'] = self.first

    def test_exact_choice_and_conflicts(self):
        server = self.enterContext(closing(ServerFixture(self.home)))

        def post(body, status=200):
            response = server.client.post(ROUTE, json=body)
            self.assertEqual(response.status_code, status)
            for marker in (str(self.root), 'PRIVATE_MARKER', 'private-clone'):
                self.assertNotIn(marker, response.text)
            return response.json()

        def item():
            return next(i for i in post({'action':'list'})['community']['items'] if i['id'] == ENTRY)

        choice = item()
        request = dict(action='community', id=ENTRY, confirm=True, confirm_sha256=choice['confirm_sha256'])
        for mutation in (dict(id='../test'), dict(confirm=1), dict(repository='other'), dict(commit=self.second)):
            post(dict(request, **mutation), 400)
        post(dict(request, confirm_sha256='0'*64), 409)
        self.assertFalse((self.home / db.DB_FILENAME).exists())
        created = post(request)
        request.update(confirm_sha256=item()['confirm_sha256'])
        self.assertEqual(post(request), dict(created, action='reuse'))
        self.advance()
        self.assertEqual(post(request, 409)['code'], 'changed')
        request.update(confirm_sha256=item()['confirm_sha256'])
        with closing(profiles.open_store(self.home)) as store:
            row = store.head(created['profile_id'])
            store.update(row.profile_id, row.spec.copy_of(attempts=4))
            self.assertEqual(post(request, 409)['code'], 'changed')
            conflict = item()
            self.assertEqual(conflict['action'], 'conflict')
            self.assertNotIn('confirm_sha256', conflict)
            self.assertEqual(store.head(row.profile_id).spec.attempts, 4)
        os.environ[PREFIX + 'APPROVED_COMMIT'] = self.first
        listing = post({'action':'list'})
        self.assertTrue(listing['items'])
        self.assertEqual(listing['community'], dict(unavailable=True))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome is opt-in')
    def test_chrome_main_change_import_update_and_search(self):
        from playwright.sync_api import expect, sync_playwright
        from proxy_workbench.proxies.jobs import runner as jobrunner
        from tests.support.workbench_support import add_candidate
        browser = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True,
            args=['--disable-background-networking', '--disable-sync', '--disable-component-update',
                  '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(browser.close)
        for n, commit in enumerate((self.first, self.second), 1):
            if n == 2:
                self.advance()
                # A reserved, non-listening loopback port cannot relay any traffic.
                port = self.enterContext(socket.socket())
                port.bind(('127.0.0.1', 0))
                with closing(db.connect(self.home / db.DB_FILENAME)) as conn:
                    group = db.create_collection(conn, 'Local', kind='private')
                    add_candidate(conn, f'http://127.0.0.1:{port.getsockname()[1]}',
                                  collection_id=group, origin='manual')
            with closing(ServerFixture(self.home)) as server, closing(browser.new_context(
                    locale='en-US', service_workers='block')) as context:
                if n == 2 and server.app._job_runner is None:
                    server.app._job_runner = jobrunner.runner_for(self.home).start()
                url = f'http://127.0.0.1:{server.server.server_port}/'
                context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
                page = context.new_page()
                page.set_default_timeout(12000)
                page.goto(url + '#sources')
                area = page.locator('#profile-gallery')
                area.get_by_role('button', name='Browse profiles').click()
                select = area.get_by_label('Community profile from approved main')
                expect(select).to_have_value('')
                select.select_option(ENTRY)
                panel = select.locator('../..')
                expect(panel).to_contain_text(commit)
                expect(panel).to_contain_text(self.digests[n - 1])
                expect(panel).not_to_contain_text('private-clone')
                button = panel.get_by_role('button', name='Import profile' if n == 1
                                           else 'Update this profile and keep its ID', exact=True)
                if n == 1:
                    self.git('update-ref', 'refs/heads/main', self.second, self.first)
                    button.click()
                    expect(panel).to_contain_text('The profile changed since the preview')
                    if (self.home / db.DB_FILENAME).exists():
                        with closing(db.connect(self.home / db.DB_FILENAME, read_only=True)) as conn:
                            self.assertFalse(profiles.ProfileStore(conn).list(include_archived=True))
                    self.git('update-ref', 'refs/heads/main', self.first, self.second)
                    area.get_by_role('button', name='Refresh', exact=True).click()
                    select.select_option(ENTRY)
                button.click()
                status = panel.get_by_role('status')
                expect(status).to_contain_text('Profile saved' if n == 1 else 'Profile updated')
                if n == 1:
                    pid = status.locator('code').inner_text().split('@')[0]
                expect(status.locator('code')).to_have_text(f'{pid}@{n}')
                status.get_by_role('button', name='Use in collection search').click()
                chosen = page.locator('#find-desk-profile option:checked')
                expect(chosen).to_have_text(f'Community delivery · revision {n}')
                self.assertEqual(json.loads(chosen.get_attribute('data-ref')), [pid, n])
                expect(page.locator('#find-desk-permission')).not_to_be_checked()
                expect(page.locator('#find-desk-start')).to_be_disabled()
                with closing(db.connect(self.home / db.DB_FILENAME, read_only=True)) as conn:
                    self.assertEqual(conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)
                if n == 2:
                    page.locator('#find-desk-want').fill('1')
                    page.locator('#find-desk-maxItems').fill('1')
                    page.locator('#find-desk-permission').check()
                    with page.expect_response(lambda r: r.url.endswith('/api/collection-find')
                                              and r.request.post_data_json['action'] == 'result') as result:
                        page.locator('#find-desk-start').click()
                    report = result.value.json()
                    self.assertTrue(report['ok'], report)
                    self.assertEqual(report['state'], 'succeeded', report)
                    if os.environ.get('PROXY_WORKBENCH_TEST_COMMUNITY_BUNDLE'):
                        fields = ('profile_id', 'profile_revision', 'state', 'checked', 'found', 'requests')
                        print('Chrome', browser.version, 'collection search',
                              {field: report.get(field) for field in fields})
                    self.assertEqual((report['profile_id'], report['profile_revision']), (pid, n))
                    self.assertEqual((report['checked'], report['found']), (1, 0), report)
        with closing(db.connect(self.home / db.DB_FILENAME, read_only=True)) as conn:
            self.assertEqual([r.spec.attempts for r in profiles.ProfileStore(conn).history(pid)], [2,3])
            self.assertEqual(tuple(conn.execute('SELECT profile_id,profile_revision FROM job').fetchone()), (pid, 2))
