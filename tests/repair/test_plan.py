"""All operating systems here are fixtures. No real commands, settings or network."""
import base64
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.network.dns.system import Done
from proxy_workbench.repair import plan, windows
from proxy_workbench.repair.host import Host, LIMIT, run
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.network.test_system_proxy_windows136 import SyntheticDLLs, encode


def _try_symlink(link: Path, target: Path) -> bool:
    try:
        link.symlink_to(target)
        return True
    except OSError as exc:
        if os.name == 'nt' and getattr(exc, 'winerror', None) == 1314:
            return False
        raise


class Fixture(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent))).resolve()
        self.calls = []
        self.changes = []
        self.env = {}
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected system command')))

    def host(self, **kwargs):
        return Host(self.platform, self.reply, home=self.home, environ=self.env, **kwargs)

    def reply(self, argv, timeout):
        self.assertGreater(timeout, 0)
        self.assertLessEqual(timeout, 16)
        self.calls.append(argv)
        return Done(0, self.fake(Path(argv[0]).name, *argv[1:]), '')

    def review(self):
        return plan.review(self.host())

    def choose(self, *kinds, undo=False):
        result, preview = self.review()
        self.assertFalse(result['blocked'])
        ids = [next(r['id'] for r in result['rows'] if r['kind'] == k and r.get('change') in
                    (('undo', 'clear') if undo else ('apply',))) for k in kinds]
        return preview, ids

    def apply(self, *kinds, undo=False):
        plan.change(self.host(), *self.choose(*kinds, undo=undo), undo=undo, confirmed=True)


class Windows(Fixture):
    platform = 'win32'

    def setUp(self):
        super().setUp()
        self.native = SyntheticDLLs()
        self.enterContext(patch.object(windows.win, '_Native', return_value=self.native))
        self.native.values.update(ProxyEnable=encode(1), ProxyServer=encode('127.0.0.1:8123'))
        self.nic = dict(name='Ethernet', guid='{00000000-0000-0000-0000-000000000000}', hardware=True,
                        static='127.0.0.1', ips=['127.0.0.1'])
        self.data = dict(managed=False, ports=dict(items=[]), resolver=False, nrpt=0,
                         proxy=dict(server='127.0.0.1:8123', scope=self.native.scope, pac=False, detect=False),
                         winhttp='127.0.0.1:9999', dns=dict(items=[self.nic]), build=22621, wsl=True,
                         startup=dict(items=[dict(name='Launch client', writes=False, brand='Hiddify')]),
                         task=dict(items=[dict(name='Reset proxy', writes=True, brand='Clash')]),
                         adapter=dict(items=[dict(name='WireGuard', on=False)]),
                         route=dict(items=[dict(name='Ethernet', on=True)]),
                         service=dict(items=[dict(name='OpenVPN', on=True)]))

    def fake(self, executable, *args):
        self.assertTrue(executable.endswith('powershell.exe'))
        self.assertIn('-NoProfile', args)
        script = base64.b64decode(args[-1]).decode('utf-16-le')
        if script.endswith(windows._DNS):
            self.assertNotIn(self.nic['guid'], script)
            body = json.loads(base64.b64decode(re.search(r"FromBase64String\('([^']+)'", script)[1]))
            self.assertEqual(body['before'], self.nic['static'])
            self.changes.append(body['after'])
            self.nic.update(static=body['after'], ips=[body['after'] or '192.0.2.1'])
            return ''
        self.assertTrue(script.endswith(windows._SCAN))
        self.data['proxy']['on'] = self.native.values['ProxyEnable'] == encode(1)
        return json.dumps(self.data)

    def test_read_only_inventory_and_source_of_repeated_change(self):
        self.env.update(HTTPS_PROXY='http://person:private@127.0.0.1:8123/path', NO_PROXY='private.invalid')
        result, _ = self.review()
        self.assertEqual([], list(self.home.iterdir()))
        self.assertEqual((self.native.events, self.changes), ([], []))
        self.assertNotIn('private', json.dumps(result))
        rows = {r['kind']: r for r in result['rows']}
        self.assertEqual({'pac', 'proxy', 'winhttp', 'nrpt', 'dns', 'adapter', 'route', 'service', 'startup',
                          'task', 'env', 'docker', 'wsl'}, set(rows))
        self.assertEqual('missing', rows['winhttp']['state'])
        self.assertEqual('missing', rows['dns']['state'])
        self.assertEqual('off', rows['adapter']['state'])
        self.assertEqual('Hiddify', rows['startup']['owner'])
        self.assertEqual('suspect', rows['startup']['state'])
        self.assertEqual(('writer', 'Reset proxy'), (rows['task']['state'], rows['task']['detail']))

    def test_wininet_exact_transaction_undo_and_no_repeat(self):
        before = self.native.values.copy()
        preview, selected = self.choose('proxy')
        plan.change(self.host(), preview, selected, undo=False, confirmed=True)
        self.assertEqual(dict(before, ProxyEnable=encode(0)), self.native.values)
        with self.assertRaises(UnblockError):
            plan.change(self.host(), preview, selected, undo=False, confirmed=True)
        self.assertEqual(['commit', 39, 37], self.native.events)
        self.assertFalse(self.changes)
        self.apply('proxy', undo=True)
        self.assertEqual(before, self.native.values)
        self.assertFalse((self.host().directory / 'undo.json').exists())

    def test_dns_consent_and_reverse(self):
        preview, ids = self.choose('dns')
        for selected, agreed in ((ids, False), ([], True), (ids * 2, True), (['bogus'], True)):
            with self.assertRaises(UnblockError):
                plan.change(self.host(), preview, selected, undo=False, confirmed=agreed)
        self.assertFalse(self.changes)
        self.apply('dns')
        self.apply('dns', undo=True)
        self.assertEqual(['', '127.0.0.1'], self.changes)

    def test_protection_started_while_opening_the_proxy_transaction(self):
        preview, ids = self.choose('proxy')
        views, busy = windows.win._views, False

        def read(tx, **kwargs):
            nonlocal busy
            busy = True
            return views(tx, **kwargs)

        with patch.object(windows.win, '_views', read), self.assertRaisesRegex(UnblockError, 'settings_changed'):
            plan.change(self.host(), preview, ids, undo=False, confirmed=True, busy=lambda: busy)
        self.assertTrue(busy)
        self.assertEqual(self.native.values['ProxyEnable'], encode(1))
        self.assertNotIn('commit', self.native.events)

    def test_no_static_override_no_change(self):
        self.nic['static'] = ''
        self.assertFalse(any('change' in r for r in self.review()[0]['rows'] if r['kind'] == 'dns'))

    def test_pac_and_managed_profiles_are_read_only(self):
        self.data['proxy']['pac'] = True
        self.assertFalse(any('change' in r for r in self.review()[0]['rows'] if r['kind'] == 'proxy'))
        for change in (dict(managed=True), dict(managed=None), dict(managed=False, nrpt=1), dict(nrpt=None)):
            self.data.update(change)
            result, (_, choices) = self.review()
            self.assertTrue(result['blocked'])
            self.assertFalse(choices)
        self.assertEqual([], list(self.home.iterdir()))

    def test_app_journal_and_change_since_preview(self):
        preview, selected = self.choose('proxy')
        for name in ('system-dns', 'system-proxy'):
            root = self.host().directory.parent / name
            root.mkdir(parents=True, exist_ok=True)
            journal = root / (name + '-recovery.json')
            journal.write_text('kept', encoding='utf-8')
            self.assertEqual('protected', self.review()[0]['blocked'])
            with self.assertRaises(UnblockError):
                plan.change(self.host(), preview, selected, undo=False, confirmed=True)
            self.assertEqual('kept', journal.read_text(encoding='utf-8'))
            journal.unlink()
        self.data['proxy']['server'] = '127.0.0.1:8124'
        with self.assertRaises(UnblockError):
            plan.change(self.host(), preview, selected, undo=False, confirmed=True)
        self.assertFalse(self.native.events)

    def test_reopen_after_interrupted_commit(self):
        self.native.fail_notify = True
        with self.assertRaises(UnblockError):
            self.apply('proxy', 'dns')
        self.assertFalse(self.changes)
        self.assertEqual(encode(0), self.native.values['ProxyEnable'])
        self.apply('proxy', undo=True)
        self.assertEqual(encode(1), self.native.values['ProxyEnable'])

    def test_refused_before_commit_can_clear_and_retry(self):
        self.native.policy = True
        with self.assertRaises(UnblockError):
            self.apply('proxy')
        self.assertIn('clear', [r.get('change') for r in self.review()[0]['rows']])
        self.apply('proxy', undo=True)
        self.assertFalse(self.native.events)
        self.native.policy = False
        self.apply('proxy')

    def test_wsl_exact_restore_no_other_lines_in_journal(self):
        path = self.home / '.wslconfig'
        for original in (None, b'', b'[wsl2]\r\nmemory=2GB', b'\xef\xbb\xbf[wsl2]\nkey=private\nAutoProxy = FALSE # keep\n[user]\nx=1',
                         b'[wsl2]\ndnsTunneling=false\nautoProxy=false', b'[other]\nkey=private'):
            with self.subTest(original=original):
                if original is not None:
                    path.write_bytes(original)
                self.apply('wsl')
                raw = path.read_text(encoding='utf-8').lower().replace(' ', '')
                self.assertIn('dnstunneling=true', raw)
                self.assertIn('autoproxy=true', raw)
                self.assertNotIn('private', (self.host().directory / 'undo.json').read_text(encoding='utf-8'))
                self.apply('wsl', undo=True)
                self.assertEqual(original, path.read_bytes() if path.exists() else None)

    def test_wsl_cannot_offer_a_change_that_would_be_too_large_to_undo(self):
        path = self.home / '.wslconfig'
        original = '#' + 'x' * 32767
        path.write_text(original, encoding='utf-8')
        rows = self.review()[0]['rows']
        self.assertFalse(any(row.get('change') for row in rows if row['kind'] == 'wsl'))
        self.assertEqual(path.read_text(encoding='utf-8'), original)
        self.assertFalse((self.host().directory / 'undo.json').exists())

    def test_external_edit_wins_and_journal_is_preserved(self):
        self.apply('wsl')
        path = self.home / '.wslconfig'
        preview, selected = self.choose('wsl', undo=True)
        path.write_text('[wsl2]\nmemory=4GB', encoding='utf-8', newline='\n')
        self.assertEqual(1, self.review()[0]['conflicts'])
        with self.assertRaises(UnblockError):
            plan.change(self.host(), preview, selected, undo=True, confirmed=True)
        self.assertEqual('[wsl2]\nmemory=4GB', path.read_text(encoding='utf-8'))

    def test_docker_setting_is_separate_and_reversible(self):
        (self.home / '.docker').mkdir()
        self.apply('docker')
        path = self.host().directory / 'docker-proxy.list'
        self.assertIn('HTTPS_PROXY=http://host.docker.internal:8899\n', path.read_text(encoding='utf-8'))
        self.assertEqual([], list((self.home / '.docker').iterdir()))
        self.apply('docker', undo=True)
        self.assertFalse(path.exists())
        self.env['DOCKER_CONTEXT'] = 'custom'
        self.assertFalse(any('change' in r for r in self.review()[0]['rows'] if r['kind'] == 'docker'))

    def test_bad_records_and_links_fail_closed(self):
        target = self.home / 'other'
        target.write_text('preserve', encoding='utf-8')
        if _try_symlink(self.home / '.wslconfig', target):
            self.assertFalse(any('change' in r for r in self.review()[0]['rows'] if r['kind'] == 'wsl'))
        self.host().directory.mkdir(parents=True)
        (self.host().directory / 'undo.json').write_text('{"wrong": []}', encoding='utf-8')
        result, (_, choices) = self.review()
        self.assertEqual('storage', result['blocked'])
        self.assertEqual({}, choices)
        self.assertEqual('preserve', target.read_text(encoding='utf-8'))

    def test_cancel_limits_and_stale_policy(self):
        with self.assertRaisesRegex(UnblockError, 'cancelled'):
            plan.review(self.host(stopped=lambda: True))
        for raw in ('x' * (LIMIT + 1), '[]', '{', '{"managed":true}'):
            with patch.object(self, 'fake', return_value=raw):
                self.assertFalse(self.review()[1][1])
        preview, selected = self.choose('dns')
        self.data['managed'] = True
        with self.assertRaises(UnblockError):
            plan.change(self.host(), preview, selected, undo=False, confirmed=True)
        self.assertFalse(self.changes)

    def test_powershell_tolerates_missing_tcpip6_and_detects_reg_add(self):
        self.assertIn("Tcpip6')) -ErrorAction SilentlyContinue).NameServer", windows._SCAN)
        self.assertIn("Get-ItemProperty -LiteralPath $path -ErrorAction SilentlyContinue).NameServer", windows._SCAN)
        self.assertIn("Tcpip6')) -ErrorAction SilentlyContinue).NameServer", windows._DNS)
        writes_pattern = re.search(r"\$writes = '([^']+)'", windows._SCAN)[1]
        self.assertRegex(r'reg.exe add HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings /v ProxyEnable', writes_pattern)

    def test_docker_undo_succeeds_after_docker_dir_removed_or_custom_env(self):
        docker_dir = self.home / '.docker'
        docker_dir.mkdir()
        self.apply('docker')
        path = self.host().directory / 'docker-proxy.list'
        undo_path = self.host().directory / 'undo.json'
        self.assertTrue(path.exists())
        docker_dir.rmdir()
        self.env['DOCKER_CONTEXT'] = 'custom'
        self.apply('docker', undo=True)
        self.assertFalse(path.exists())
        self.assertFalse(undo_path.exists())

    def test_wsl_does_not_split_unicode_separators_in_comment(self):
        path = self.home / '.wslconfig'
        original = '[wsl2]\n# note\u2028dnsTunneling=false\n'.encode('utf-8')
        path.write_bytes(original)
        self.apply('wsl')
        patched = path.read_bytes()
        self.assertIn('# note\u2028dnsTunneling=false\n'.encode('utf-8'), patched)
        self.apply('wsl', undo=True)
        self.assertEqual(original, path.read_bytes())

    def test_corrupt_wsl_patch_blocks_as_storage(self):
        from proxy_workbench.repair.findings import digest
        key = digest(['wsl', '', None])
        self.host().directory.mkdir(parents=True)
        record = {key: dict(kind='wsl', scope=key, before=digest(None), after=digest('[wsl2]\n'), patch=['bad'])}
        undo_path = self.host().directory / 'undo.json'
        undo_path.write_text(json.dumps(record, sort_keys=True), encoding='utf-8')
        if os.name == 'posix':
            undo_path.chmod(0o600)
        result, (_, choices) = self.review()
        self.assertEqual('storage', result['blocked'])
        self.assertEqual({}, choices)


class RunnerLimits(unittest.TestCase):
    def test_real_runner_timeout_and_output_limit(self):
        with self.assertRaisesRegex(UnblockError, 'system_timeout'):
            run([sys.executable, '-c', 'import time; time.sleep(5)'], 0.15)
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            host = Host('linux', runner=run, home=Path(tmp), environ={})
            with self.assertRaisesRegex(UnblockError, 'read_failed'):
                host.execute([sys.executable, '-c', f'import sys; sys.stdout.write("a" * {LIMIT + 10})'], timeout=5)
