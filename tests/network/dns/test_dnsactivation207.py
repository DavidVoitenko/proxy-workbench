"""Simulate Win32 handles and no-replace moves only. Use the real Desktop/CLI and TLS lab."""
from contextlib import contextmanager
import hashlib
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.network.dns import lab as dns_lab, lab_profile as dns_lab_profile, lab_windows as win
from proxy_workbench.base import file_vault
from tests.network.dns import test_desktopdns204 as desktop, test_region_dns185 as cli


_SID = 'S-1-5-21-1-2-3-1001'
_ACL = f'O:{_SID}D:AI(A;OICIID;FA;;;{_SID})(A;OICIID;FA;;;SY)(A;OICIID;FA;;;BA)'


class SimulatedWindows(unittest.TestCase):
    free_port = staticmethod(cli.RegionalDesktopPair.free_port)
    serve = cli.RegionalDesktopPair.serve
    answers = staticmethod(cli.RegionalDesktopPair.answers)
    select_dns = cli.RegionalDesktopPair.select_dns
    post = cli.RegionalDesktopPair.post

    def simulate(self):
        self.denied = None
        self.enterContext(patch.object(dns_lab_profile, '_WINDOWS', True))
        self.enterContext(patch.object(win, '_pin', self.pin))
        self.enterContext(patch.object(win, '_move', self.move))

    @contextmanager
    def pin(self, path, *, directory=True):
        if (path == self.denied or path.is_symlink() or not path.exists()
                or path.is_dir() != directory):
            raise dns_lab.LabInputError('unsafe_storage')
        yield _ACL

    @staticmethod
    def move(source, target):
        if os.path.lexists(target):
            raise FileExistsError
        source.rename(target)


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class WindowsDesktop(SimulatedWindows):
    prepare = desktop.DesktopRegionalDNS.prepare
    approved = desktop.DesktopRegionalDNS.approved

    def setUp(self):
        desktop.DesktopRegionalDNS.setUp(self)
        self.simulate()

    def refresh(self):
        saved = self.post(self.approved())
        self.assertEqual(saved['report']['profile']['status'], 'written')
        self.original = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        self.prepare(8, 'doh', previous_revision=7, previous_binding_sha256=saved['region']['binding_sha256'])

    def test_refuse_permissions_and_changed_files_before_queries(self):
        self.assertTrue(win._private(_ACL, _SID))
        for acl in ('', f'O:{_SID}D:NO_ACCESS_CONTROL', _ACL.replace(';;;SY', ';;;WD'),
                    _ACL.replace(';;;BA', ';;;BU'), _ACL.replace(f'O:{_SID}', 'O:BA')):
            self.assertFalse(win._private(acl, _SID))
        for path in (self.data, self.data / 'region-presets', self.stage, self.approval):
            self.denied = path
            self.post(self.preview, 400)
        self.denied = None
        body = self.approved()
        self.denied = self.approval
        self.post(body, 400)
        self.denied = None
        self.post(body, 400)
        self.post(dict(self.approved(), confirm=False), 400)
        self.assertEqual(self.server.received, [])
        self.refresh()
        self.denied = self.folder / 'mihomo.json'
        self.post(self.preview, 400)
        self.denied = None
        (self.folder / 'mihomo.json').write_bytes(b'changed')
        self.post(self.preview, 400)
        self.assertEqual(self.server.received, [])

    def test_restore_when_second_move_fails(self):
        self.refresh()

        def fail_stage(source, target):
            if target == self.folder and not source.name.startswith(win._PENDING):
                raise PermissionError
            self.move(source, target)

        with patch.object(win, '_move', fail_stage):
            self.post(self.approved(), 400)
        self.assertEqual({p.name: p.read_bytes() for p in self.folder.iterdir()}, self.original)
        self.assertFalse(list(self.data.glob('.pwb-dns-*')))
        result = self.post(self.approved())
        self.assertEqual(result['report']['profile']['status'], 'updated')
        self.assertEqual(json.loads((self.folder / 'gateway.json').read_bytes())['transport'], 'doh')
        self.assertEqual(json.loads((self.folder / 'mihomo.json').read_bytes())['dns']['nameserver'],
                         ['https://' + self.server.address + '/dns-query'])

    def test_interruption_after_move_and_fresh_consent_for_recovery(self):
        self.refresh()

        def interrupted(source, target):
            self.move(source, target)
            raise OSError

        body = self.approved()
        with patch.object(win, '_move', interrupted):
            self.post(body, 400)
        self.assertFalse(self.folder.exists())
        backup = win.pending(self.folder)
        self.assertEqual(self.original, {p.name: p.read_bytes() for p in backup.iterdir()})
        self.post(body, 400)
        (backup / 'mihomo.json').write_bytes(b'bad')
        self.post(self.preview, 400)
        (backup / 'mihomo.json').write_bytes(self.original['mihomo.json'])
        with patch.object(self.server, 'zone', self.answers(A=[])):
            self.assertEqual(self.post(self.approved())['report']['profile']['status'], 'refused')
        self.assertFalse(self.folder.exists())
        self.assertTrue(backup.exists())
        result = self.post(self.approved())
        self.assertEqual(result['report']['profile']['status'], 'updated')
        self.assertFalse(backup.exists())
        self.assertIsNone(self.post({}, route='listener-status')['listener'])

    def test_retry_after_commit_before_backup_cleanup(self):
        self.refresh()

        def busy(source, target):
            if source.name.startswith(win._PENDING):
                raise OSError
            self.move(source, target)

        with patch.object(win, '_move', busy):
            result = self.post(self.approved())
        self.assertEqual(result['report']['profile']['warnings'], ['previous_pair_retained'])
        original = self.folder.stat().st_ino
        self.assertTrue(win.pending(self.folder))
        self.assertEqual(self.post(self.approved())['report']['profile']['status'], 'unchanged')
        self.assertIsNone(win.pending(self.folder))
        self.assertEqual(self.folder.stat().st_ino, original)


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class WindowsCLI(SimulatedWindows):
    prepare = cli.RegionalDesktopPair.prepare
    install = cli.RegionalDesktopPair.install
    cli = cli.RegionalDesktopPair.cli

    def setUp(self):
        cli.RegionalDesktopPair.setUp(self)
        self.simulate()

    def test_credentialed_refresh_needs_exact_digest_and_previous_binding(self):
        command = cli.RegionalDesktopPair.refresh_args(self)
        self.assertEqual(self.cli(command, 2)['reason'], 'invalid_previous_pair')
        digest = hashlib.sha256((self.data / 'package.json').read_bytes()).hexdigest()
        pinned = command + ['--region-sha256', digest]
        self.assertEqual(self.cli(pinned[:-1] + ['0' * 64], 2)['reason'], 'release_digest_mismatch')
        self.assertEqual(self.cli(['0' * 64 if a == self.old_binding else a for a in pinned], 2)['reason'],
                         'lab_binding_mismatch')
        self.assertEqual(self.server.received, [])
        self.assertEqual(self.cli(pinned)['profile']['status'], 'updated')
        self.assertEqual(self.cli(pinned)['profile']['status'], 'unchanged')
        self.assertIn(b'local-test-secret', (self.folder / 'mihomo.json').read_bytes())
        self.assertNotIn(b'local-test-secret', (self.folder / 'device.yaml').read_bytes())
