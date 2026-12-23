"""The only executable here is a local synthetic process. No real core or exits."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.core import CheckStatus, Mihomo
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.support import offline_guard


STUB = r'''
import json, os, runpy, stat, sys, time
from pathlib import Path
def unexpected(operation):
    raise AssertionError('unexpected network operation')
guard = runpy.run_path(GUARD)['guard_sockets'](unexpected)
guard.__enter__()
work = Path.cwd()
mode = lambda path: stat.S_IMODE(path.stat().st_mode)
assert mode(work) == 0o700 and mode(Path(sys.argv[0])) == 0o500
assert Path(sys.argv[0]).resolve().parent == work
assert 'PRIVATE_CREDENTIAL' not in os.environ
assert not any('PRIVATE-' in arg for arg in sys.argv)
for key in ('HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'TMPDIR'):
    assert Path(os.environ[key]).resolve() == work
print('PRIVATE-stderr', file=sys.stderr)
if sys.argv[1:] == ['-v']:
    assert not (work / 'config.yaml').exists()
    if CASE == 'slow':
        time.sleep(20)
    if CASE == 'unknown':
        print('PRIVATE-version')
        sys.exit(0)
    if CASE == 'flood':
        print('Mihomo Meta v1.2.3 ' + 'x'*5000)
        sys.exit(0)
    if CASE == 'tamper':
        path = Path(sys.argv[0])
        path.chmod(0o600)
        path.write_text('changed')
        path.chmod(0o500)
    print('Mihomo Meta v1.2.3 PRIVATE-version')
    sys.exit(1 if CASE == 'version_error' else 0)
assert len(sys.argv) == 6 and sys.argv[1:3] == ['-t', '-d'] and sys.argv[4] == '-f'
assert Path(sys.argv[3]).resolve() == work
assert sys.argv[5] == '-'
assert not (work / 'config.yaml').exists()
body = json.load(sys.stdin)
assert body['rules'][-1] == 'MATCH,Personal' and not body['allow-lan'] and not body['tun']['enable']
assert body['external-controller'].startswith('127.0.0.1:')
assert len(body['secret']) > 32 and body['secret'] not in body['authentication'][0]
proxy, = body['proxies']
assert proxy['username'] == 'PRIVATE-login' and proxy['password'] == 'PRIVATE-password'
assert proxy['server'] == 'private-host.invalid'
print(json.dumps(body))
if CASE == 'slow_config':
    time.sleep(20)
sys.exit(1 if CASE == 'bad_config' else 0)
'''


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'requires POSIX private modes')
class CoreTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_guard.offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / 'PRIVATE-fake-executable'
        self.pool = [parse_exit('https://PRIVATE-login:PRIVATE-password@private-host.invalid:8443',
                                source=Source.OWNER_APPROVED)]
        self.enterContext(patch.dict(os.environ, PRIVATE_CREDENTIAL='PRIVATE-inherited'))
        # Keep the check's temporary directories under this test only.
        original = tempfile.TemporaryDirectory
        self.enterContext(patch.object(vpn_core.tempfile, 'TemporaryDirectory',
                                       side_effect=lambda **kw: original(dir=self.home, **kw)))

    def adapter(self, case='success', **options):
        guard = Path(offline_guard.__file__).resolve()
        source = f'#!{sys.executable} -I\nGUARD = {str(guard)!r}\nCASE = {case!r}\n' + STUB
        self.path.write_text(source)
        self.path.chmod(0o700)
        return Mihomo(self.path, db.sha256_file(self.path), **options)

    def test_isolated_version_and_config_without_secret_output(self):
        adapter = self.adapter()
        status = adapter.check(self.pool)
        self.assertIs(status, CheckStatus.OK)
        self.assertEqual(status.public(), dict(operation='core_check', ok=True, code='ok', running=False))
        for marker in ('PRIVATE-', 'private-host', '8443', str(self.home), adapter.sha256):
            self.assertNotIn(marker, repr((adapter, status)))
            self.assertNotIn(marker, json.dumps(status.public()))
        self.assertEqual(list(self.home.iterdir()), [self.path])

    def test_no_execution_until_binary_and_pool_both_pass(self):
        valid = self.adapter()
        with patch.object(vpn_core.subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            for pin in ('', None, 'a'*63, 'Z'*64):
                self.assertIs(Mihomo(self.path, pin).check(self.pool), CheckStatus.INVALID_PIN)
            for value in (0, True, 31, float('nan'), float('inf')):
                self.assertIs(Mihomo(self.path, valid.sha256, timeout=value).check(self.pool),
                              CheckStatus.CHECK_UNAVAILABLE)
            self.assertIs(valid.check([]), CheckStatus.INVALID_POOL)
            imported = parse_exit('http://demo.invalid:8080', source=Source.IMPORT)
            self.assertIs(valid.check([*self.pool, imported]), CheckStatus.INVALID_POOL)
            link = self.home / 'symlink'
            link.symlink_to(self.path)
            self.assertIs(Mihomo(link, valid.sha256).check(self.pool), CheckStatus.INVALID_BINARY)
            link.unlink()
            self.path.write_text('tampered')
            self.assertIs(valid.check(self.pool), CheckStatus.WRONG_HASH)
            self.assertEqual(list(self.home.iterdir()), [self.path])

    def test_version_must_match_the_release_pinned_for_this_hash(self):
        stub = self.adapter()
        self.assertIs(Mihomo(self.path, stub.sha256, expected_version='v9.8.7').check(self.pool),
                      CheckStatus.INVALID_VERSION)
        self.assertIs(Mihomo(self.path, stub.sha256, expected_version='v1.2.3').check(self.pool), CheckStatus.OK)

    def test_changed_staged_binary_cannot_run_config_check(self):
        self.assertIs(self.adapter('tamper').check(self.pool), CheckStatus.WRONG_HASH)
        self.assertEqual(list(self.home.iterdir()), [self.path])

    def test_failed_or_excessive_output_is_private_and_files_removed(self):
        for case in ('unknown', 'version_error', 'flood', 'bad_config'):
            with self.subTest(case=case):
                result = self.adapter(case).check(self.pool)
                self.assertIs(result, CheckStatus.INVALID_CONFIG if case == 'bad_config' else CheckStatus.INVALID_VERSION)
                self.assertFalse(result.ok)
                self.assertNotIn('PRIVATE', json.dumps(result.public()))
                self.assertEqual(list(self.home.iterdir()), [self.path])

    def test_timeout_of_either_check_kills_child_and_removes_private_files(self):
        for case in ('slow', 'slow_config'):
            with self.subTest(case=case):
                self.assertIs(self.adapter(case, timeout=1).check(self.pool), CheckStatus.TIMEOUT)
                self.assertEqual(list(self.home.iterdir()), [self.path])
