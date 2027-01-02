"""Certificate check CLI flags passed by the web worker."""
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from proxy_workbench.base.storage import db as schema
from proxy_workbench.web import app as gui
from proxy_workbench.web import worker as gui_worker


class WorkerCertificateFlagTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home)
        self.app = gui.App(self.home)
        self.addCleanup(self.app.close)
        conn, _ = schema.open_db(self.home / schema.DB_FILENAME)
        try:
            conn.execute(
                'INSERT OR IGNORE INTO collections(id, name, kind, created_at) VALUES (?, ?, ?, ?)',
                ('private-list', 'Private List', 'private', 1.0),
            )
            conn.commit()
        finally:
            conn.close()

    def _start_and_capture(self, *, collection, check_certificates):
        settings = dict(
            self.app.settings(),
            collection=collection,
            proxies='http://198.51.100.10:8080',
            use_sources=False,
            check_certificates=check_certificates,
        )
        fake_proc = MagicMock()
        fake_proc.poll.return_value = 0
        fake_proc.wait.return_value = 0
        with patch.object(gui_worker.subprocess, 'Popen', return_value=fake_proc) as popen:
            self.app.start({'action': 'run', 'settings': settings})
            thread = self.app._wait_thread
            if thread is not None:
                thread.join(timeout=5)
        return popen.call_args.args[0]

    def test_private_collection_passes_check_certificates_when_enabled(self):
        command = self._start_and_capture(collection='private-list', check_certificates=True)
        self.assertIn('--check-certificates', command)
        self.assertNotIn('--no-check-certificates', command)

    def test_private_collection_passes_no_check_certificates_when_disabled(self):
        command = self._start_and_capture(collection='private-list', check_certificates=False)
        self.assertIn('--no-check-certificates', command)
        self.assertNotIn('--check-certificates', command)

    def test_public_collection_omits_explicit_check_certificates_flag(self):
        command = self._start_and_capture(collection=schema.PUBLIC_COLLECTION_ID, check_certificates=True)
        self.assertNotIn('--check-certificates', command)
        self.assertNotIn('--no-check-certificates', command)

    def test_certificate_hint_matches_private_collection_behavior(self):
        root = Path(__file__).resolve().parents[2]
        en = (root / 'frontend/app/en.mjs').read_text(encoding='utf-8')
        ru = (root / 'frontend/app/ru.mjs').read_text(encoding='utf-8')
        scan_html = (root / 'frontend/index/scan.html').read_text(encoding='utf-8')
        self.assertNotIn('Your own lists are left out', en)
        self.assertNotIn('Your own lists are left out', scan_html)
        self.assertNotIn('Ваши собственные списки не трогаем', ru)
        self.assertIn('My proxies', en)
        self.assertIn('Моих прокси', ru)


if __name__ == '__main__':
    unittest.main()
