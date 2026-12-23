"""Lost recovery point after approval. Disposable Desktop data and inert OS calls."""
from contextlib import closing
import errno
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop_database as database, desktop_receipt as receipt
from proxy_workbench.delivery import update_preflight_recovery as recovery
from tests.desktop import test_macos_install177 as apple
from tests.desktop.updates import test_recovery232 as previous
from tests.support.web_support import ServerFixture


class LostPoint(unittest.TestCase):
    restart = previous.ApprovedRetry.restart

    def setUp(self):
        previous.ApprovedRetry.setUp(self)
        previous.ApprovedRetry.interrupted(self)
        self.moved = self.point.rename(self.case.root / 'separate.pwr')
        self.marker, = self.folder.glob('.retry-*')
        self.old = {p: (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes())
                    for p in (self.moved, self.gui, self.file, self.marker)}

    def unchanged(self):
        for path, before in self.old.items():
            self.assertEqual((path.stat().st_ino, path.stat().st_mtime_ns, path.read_bytes()), before)

    def test_cancel_keeps_new_backup_and_previous_receipt(self):
        self.case.prompt.return_value = False
        self.assertEqual(self.restart(), 0, self.case.prompt.call_args_list)
        self.case.launch.assert_not_called()
        self.case.prompt.assert_called_once()
        self.assertTrue(self.case.prompt.call_args.kwargs['confirm'])
        point = self.case.point()
        self.assertNotEqual(point, self.point)
        prompt = self.case.prompt.call_args.args[0]
        self.assertIn(self.point.name, prompt)
        self.assertIn(desktop.sha256_file(point), prompt)
        self.assertNotIn(self.case.password, prompt)
        self.assertEqual(self.record.read_bytes(), self.original)
        self.assertEqual(list(self.folder.glob('.retry-*')), [self.marker])
        self.assertFalse(point.with_suffix('').exists())
        self.unchanged()

    def test_second_interruption_reuses_only_the_replacement_after_new_consent(self):
        with patch.object(receipt, 'save', side_effect=OSError(errno.ENOSPC, 'full')):
            self.assertEqual(self.restart(), 1)
        self.case.launch.assert_not_called()
        self.assertEqual(self.record.read_bytes(), self.original)
        replacement = self.case.point()
        digest = desktop.sha256_file(replacement)
        self.assertNotEqual(self.digest, digest)
        self.assertNotEqual(self.point, replacement)
        self.assertEqual(len(list(self.folder.glob('.retry-*'))), 2)
        with patch.object(recovery, '_seal', side_effect=AssertionError):
            self.assertEqual(self.restart(), 0, self.case.prompt.call_args_list)
        self.case.launch.assert_called_once_with(self.case.package)
        self.case.prompt.assert_called_once()
        self.assertTrue(self.case.prompt.call_args.kwargs['confirm'])
        self.assertIn(digest, self.case.prompt.call_args.args[0])
        saved = json.loads(self.record.read_bytes())
        self.assertEqual(saved['recovery_sha256'], digest)
        self.assertEqual(database.inspect(self.case.home, saved), 'ready')
        self.assertFalse(self.point.exists())
        self.unchanged()

    def test_point_reappears_during_consent(self):
        def returned(text, *, confirm=False):
            if confirm:
                self.point.write_bytes(b'unrelated')
            return True

        self.case.prompt.side_effect = returned
        self.assertEqual(self.restart(), 1)
        self.case.launch.assert_not_called()
        self.assertEqual(self.point.read_bytes(), b'unrelated')
        self.assertEqual(self.record.read_bytes(), self.original)
        self.unchanged()

    def test_access_failure_does_not_mean_missing(self):
        lstat = Path.lstat

        def denied(path):
            if path == self.point:
                raise PermissionError(errno.EACCES, 'denied')
            return lstat(path)

        with patch.object(Path, 'lstat', denied), patch.object(recovery, '_seal') as seal:
            self.assertEqual(self.restart(), 1)
        seal.assert_not_called()
        self.case.launch.assert_not_called()
        self.assertEqual(self.record.read_bytes(), self.original)
        self.unchanged()

    @unittest.skipIf(os.name == 'nt', 'symlinks require privileges')
    def test_dangling_link_is_not_a_missing_file(self):
        self.point.symlink_to(self.case.root / 'absent')
        with patch.object(recovery, '_seal') as seal:
            self.assertEqual(self.restart(), 1)
        seal.assert_not_called()
        self.assertTrue(self.point.is_symlink())
        self.case.launch.assert_not_called()
        self.assertEqual(self.record.read_bytes(), self.original)
        self.unchanged()


@unittest.skipIf(os.name == 'nt', 'POSIX disk image staging')
class LostMacPoint(unittest.TestCase):
    def test_new_approval_and_receipt_after_mac_backup_was_moved(self):
        case = apple.MacHandoff()
        self.addCleanup(lambda: self.assertTrue(case.doCleanups()))
        case.setUp()
        self.enterContext(patch.object(database.records, 'MAX_MANIFEST_BYTES', 10240))
        finish = case.shutdown()
        source = previous.large.populate(case.home)
        with patch.object(receipt, 'save', side_effect=OSError(errno.ENOSPC, 'full')):
            self.assertEqual(finish(), 1)
        self.assertFalse(case.opened())
        old = case.point()
        digest = desktop.sha256_file(old)
        moved = old.rename(case.root / 'separate.pwr')
        case.now += 86400
        case.server = ServerFixture(case.home)
        self.addCleanup(lambda: case.server.close())
        case.service = case.server.app.version_notice
        case.service.catalog._clock = lambda: case.now
        case.service.catalog._transport = httpx.MockTransport(case.metadata)
        case.machine = SimpleNamespace(quit=Mock(return_value=True), app=case.server.app)
        case.service.catalog.bind_installer(case.machine)
        case.prompt.reset_mock()
        finish = case.shutdown()
        with closing(db.connect(source)):
            pass
        self.assertEqual(finish(), 0, case.prompt.call_args_list)
        case.prompt.assert_called_once()
        self.assertIn(old.name, case.prompt.call_args.args[0])
        self.assertTrue(case.prompt.call_args.kwargs['confirm'])
        self.assertTrue(case.opened())
        saved = json.loads((case.home / receipt.DIRECTORY / receipt.FILE).read_bytes())
        self.assertNotEqual(saved['recovery_sha256'], digest)
        self.assertEqual(saved['recovery_sha256'], desktop.sha256_file(case.point()))
        self.assertEqual(desktop.sha256_file(moved), digest)
        self.assertEqual(database.inspect(case.home, saved), 'ready')
