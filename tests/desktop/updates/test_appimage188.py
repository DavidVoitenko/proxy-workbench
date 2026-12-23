"""AppImage maintenance from a frozen helper, with no mutable launch profile."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.desktop.updates import portable_appimage
from tests.base.storage import test_portablelinux211 as lab
from tests.desktop.updates.test_portable_acceptance150 import snapshot
from tests.desktop.updates.test_portableupgrade208 import image


@unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'Requires ordinary POSIX permissions')
class LocalImage(unittest.TestCase):
    launch = lab.AppImageRecovery.launch
    cli = lab.AppImageRecovery.cli

    def setUp(self):
        lab.AppImageRecovery.setUp(self)
        self.tool = self.work / 'Backup utility'
        self.tool.mkdir(mode=0o700)
        self.helper = self.tool / self.image
        image(self.helper, b'trusted helper')

    def frozen(self, args, *, helper=None):
        return self.launch(helper or self.tool, 'appimage', *map(str, args))

    def test_backup_verify_and_restore_without_touching_helper_or_launching_the_target(self):
        before = snapshot(self.first)
        original = ['--current-sha256', self.digest]
        save = ['backup', self.current, *original, '--into', self.vault]
        plan = self.frozen(save, helper=self.first)
        self.assertEqual(self.cli(*self.backup), plan)
        receipt = self.frozen([*save, '--confirm', plan['plan_id']], helper=self.first)
        self.assertEqual(before, snapshot(self.first))
        self.assertEqual(receipt['status'], 'ready')
        self.assertFalse(os.access(self.vault / self.image, os.X_OK))
        self.first.rename(self.work / 'Detached')
        trusted = [*original, '--backup-id', receipt['backup_id']]
        restore = ['restore', self.vault / self.image, *trusted, '--into', self.target]
        review = self.frozen(restore)
        result = self.frozen([*restore, '--confirm', review['plan_id']])
        self.assertEqual(result['status'], 'ready')
        check = ['verify-restored', self.target / self.image, *trusted]
        saved = snapshot(self.target)
        for helper in (self.tool, self.target):
            report = self.frozen(check, helper=helper)
            self.assertEqual(report['status'], 'verified')
            self.assertEqual(report['backup_id'], receipt['backup_id'])
            self.assertNotIn('private-canary', json.dumps(report))
            self.assertEqual(saved, snapshot(self.target))
        self.assertEqual(list(self.tool.iterdir()), [self.helper])

    def test_upgrade_explicit_paths_and_changed_source_refusal(self):
        new = self.work / 'new.AppImage'
        digest = image(new, b'new')
        options = ['upgrade', self.current, '--current-sha256', self.digest, '--image', new,
                   '--sha256', digest, '--into', self.target]
        plan = self.frozen(options)
        (self.data / 'private').write_bytes(b'changed')
        self.command([*options, '--confirm', plan['plan_id']], error='stale_plan')
        self.assertFalse(self.target.exists())
        review = self.command(options)
        self.assertNotEqual(review['plan_id'], plan['plan_id'])
        result = self.command([*options, '--confirm', review['plan_id']])
        self.assertEqual(result['status'], 'ready')
        self.assertEqual((self.target / self.image).read_bytes(), new.read_bytes())
        self.assertEqual((self.target / self.relative / 'private').read_bytes(), b'changed')
        self.assertEqual(list(self.tool.iterdir()), [self.helper])

    def command(self, args, *, error=None):
        command = [sys.executable, '-B', '-m', 'proxy_workbench', 'appimage', *map(str, args)]
        result = subprocess.run(command, env=self.env, cwd=self.cwd, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        self.assertFalse(list(self.home.iterdir()))
        self.assertFalse(list(self.cwd.iterdir()))
        if error:
            self.assertIn(error, result.stderr)
            self.assertEqual(result.stdout, '')
            return
        return json.loads(result.stdout)


class Options(unittest.TestCase):
    def test_refuse_duplicate_options_and_mixed_actions_before_opening_any_path(self):
        base = ['backup', 'old', '--current-sha256', 'a' * 64, '--into', 'new']
        cases = [base + ['--confirm', 'no'], base + ['--confirm', 'c' * 64] * 2, base + ['--into', 'other'],
                 base + ['--backup-id', 'c' * 64], ['verify-restored', *base[1:]], ['restore', *base[1:]],
                 ['upgrade', *base[1:]], ['backup', 'old', '--current-sha256', 'a'*63, '--into', 'new']]
        with (patch.object(portable_appimage, 'recover', side_effect=AssertionError),
              patch.object(portable_appimage, 'verify_restored', side_effect=AssertionError),
              patch.object(portable_appimage.upgrade, 'upgrade', side_effect=AssertionError)):
            for args in cases:
                with (self.subTest(args=args), redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()),
                      self.assertRaises(SystemExit) as error):
                    __main__.main(['appimage', *args])
                self.assertEqual(error.exception.code, 2)
