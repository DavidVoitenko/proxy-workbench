"""Owner-approved Desktop mirrors and fetch-only platform selection."""
from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.delivery.catalog import mirrors
from proxy_workbench.desktop import host as desktop
from tests.delivery.catalog import test_mirror217 as dns
from tests.desktop.updates import test_readiness203 as controls
from tests.delivery import test_update_mirrors170 as fixtures

ROOT = 'https://mirror.team.example/releases/main'
BACKUP = 'https://backup.team.example/dist'


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class Release(unittest.TestCase):
    def setUp(self):
        self.fx = fixtures.UpdateMirrors()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()

    def fetch(self, *sources, target='windows-x64', cache=None):
        fx = self.fx
        return fx.cli('--fetch-version', fx.version, '--cache', cache or fx.cache, '--fetch-target', target,
                      '--publisher-key', fx.public, '--confirm-sha256', fixtures.digest(fx.catalog),
                      *(arg for item in sources for arg in ('--mirror', item)))

    def test_explicit_target_is_fetch_only_and_separate_from_desktop_cache(self):
        fx = self.fx
        for path in ('.proxy-workbench-desktop-updates', '.PROXY-WORKBENCH-DESKTOP-UPDATES/subdir'):
            self.assertEqual(self.fetch(ROOT, cache=fx.home / path)['code'], 'separate_cache_required')
        for args in (['--stage-version', fx.version, '--cache', 'cache', '--data', 'data', '--confirm-sha256',
                      fixtures.digest(fx.catalog)], ['--catalog', 'updates.json', '--release-dir', '.', '--data', '.']):
            with self.assertRaises(SystemExit) as exc, redirect_stderr(io.StringIO()):
                entry.main(['update-preflight', '--fetch-target', 'windows-x64', *args])
            self.assertEqual(exc.exception.code, 2)
        name = f'proxy-workbench-{fx.version}-windows-x64-setup.exe'
        with patch.object(mirrors, '_https', side_effect=[
                fixtures.Reply(fx.catalog), fixtures.Reply(fx.assets[name])]) as request:
            self.assertEqual(self.fetch(ROOT)['artifact'], name)
            self.assertEqual(request.call_args.args[1], f'/releases/main/proxy-workbench/desktop/v{fx.version}/{name}')
        self.assertEqual({p.name for p in fx.target.iterdir()}, {'updates.json', name})
        self.assertFalse((fx.target / fx.name).exists())
        fx.transport.assert_not_called()

    def test_all_sources_checked_before_dns_and_unsafe_dns_blocks_mixed_fallback(self):
        with patch('socket.getaddrinfo') as lookup:
            for bad in (ROOT, 'http://example.org/r', ROOT + '?token=PRIVATE', ROOT + '/..',
                        'https://127.0.0.1/dist', 'https://user@mirror.team.example/dist'):
                self.assertEqual(self.fetch(ROOT, bad)['code'], 'invalid_mirrors')
            lookup.assert_not_called()
            self.assertFalse(self.fx.cache.exists())
            lookup.return_value = [dns._row('93.184.216.34'), dns._row('10.0.0.1')]
            for pair in ((ROOT, 's3:backup-bucket'), ('gcs:my-bucket', ROOT)):
                self.assertEqual(self.fetch(*pair)['code'], 'download_refused')
            self.assertEqual([call.args[0] for call in lookup.call_args_list],
                             ['mirror.team.example.', 'storage.googleapis.com.'])
        self.fx.transport.assert_not_called()

    def test_refusal_is_terminal_even_with_an_approved_backup(self):
        fx = self.fx
        for body, code in ((fixtures.Reply(status=302), 'download_refused'),
                           (fixtures.Reply(fx.catalog + b' '), 'catalog_mismatch')):
            with patch.object(mirrors, '_https', return_value=body) as request:
                self.assertEqual(self.fetch(ROOT, BACKUP)['code'], code)
                request.assert_called_once()
            self.assertFalse(fx.target.exists())


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DesktopRelease(unittest.TestCase):
    def test_desktop_approval_mixed_failover_and_resume(self):
        app = controls.DesktopDownload()
        self.addCleanup(app.doCleanups)
        app.setUp()
        app.plan['mirrors'] = [ROOT, 'gcs:test-first']
        app.file.write_text(json.dumps(app.plan))
        fx = app.fx
        raw = fx.assets[fx.name]
        split = 32003
        answers = [fixtures.Reply(fx.catalog), fixtures.Reply(raw[:split], **{'Content-Length': str(len(raw))}),
                   fixtures.Reply(status=503), fixtures.Reply(fx.catalog), fixtures.Reply(raw[split:], status=206,
                   **{'Content-Range': f'bytes {split}-{len(raw)-1}/{len(raw)}'})]
        with patch.object(mirrors, '_https', side_effect=answers) as request:
            approval = app.review()
            request.assert_not_called()
            self.assertEqual(app.post(approval)['code'], 'download_failed')
            app.post(approval, 400)
            self.assertEqual(app.buckets.partial().read_bytes(), raw[:split])
            report = app.post(app.review())
            self.assertTrue(report['publisher_verified'] and report['package_verified'] and report['stage_token'])
            self.assertEqual((fx.target / fx.name).read_bytes(), raw)
            self.assertEqual([(c.args[0], c.args[3]) for c in request.call_args_list],
                             [('mirror.team.example', 0), ('mirror.team.example', 0),
                              ('storage.googleapis.com', split), ('mirror.team.example', 0),
                              ('mirror.team.example', split)])
            self.assertEqual(request.call_args_list[2].args[1],
                             f'/test-first/proxy-workbench/desktop/v{fx.version}/{fx.name}')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1' and sys.platform == 'darwin',
                     'opt-in macOS browser check')
class ReviewBrowser(unittest.TestCase):
    def test_owner_reviews_cancels_and_cannot_approve_a_changed_root(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        PersonalBrowser.setUp(self)
        home = self.home.resolve()
        layout = desktop.Layout(home, home / 'cache', home / 'logs', 'environment', home, 'test')
        with patch.object(desktop, 'network_fingerprint', return_value=()):
            host = desktop.DesktopHost(layout, tray=False)
        host.adopt(self.server.server)
        host.app.version_notice.catalog.bind_installer(host)
        profile = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(Path, 'home', return_value=profile))
        (home / 'update-publisher.pub').write_text('12' * 32)
        plan = dict(version=fixtures.VERSION, catalog_sha256='23' * 32, mirrors=[ROOT, BACKUP])
        path = home / 'update-mirrors.json'
        path.write_text(json.dumps(plan))
        self.page.goto(host.url + '?notice=version#help')
        area = self.page.locator('#version-settings')
        PersonalBrowser.button(area, 'Review mirror download').click()
        expect(area).to_contain_text(ROOT)
        download = PersonalBrowser.button(area, 'Download or resume from mirrors')
        dialogs = []

        def cancel(dialog):
            dialogs.append(dialog.message)
            dialog.dismiss()

        self.page.once('dialog', cancel)
        download.click()
        self.assertIn(ROOT + '\n' + BACKUP, dialogs[0])
        self.assertIn(plan['catalog_sha256'], dialogs[0])
        path.write_text(json.dumps(dict(plan, mirrors=[BACKUP])))
        self.page.once('dialog', lambda dialog: dialog.accept())
        download.click()
        expect(area).to_contain_text('changed_during_check')
        self.assertFalse((profile / '.proxy-workbench-desktop-updates').exists())
