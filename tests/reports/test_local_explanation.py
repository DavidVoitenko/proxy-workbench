"""Tests for optional local failure explanations via macOS FoundationModels."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import errno
import io
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.reports import check_explanation, local_explanation as le
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[2]
SWIFT_SOURCE = ROOT / 'native' / 'local-explanation' / 'main.swift'


def _write_mock_helper(folder: Path, name: str, script_body: str, *, mode: int = 0o755) -> tuple[Path, str]:
    path = folder / name
    path.write_text(f'#!{sys.executable}\n{script_body}\n', encoding='utf-8')
    le.os.chmod(path, mode)
    sha = le.helper_fingerprint(path) if (mode & 0o111) and not (mode & 0o002) else ''
    return path, sha


def _payload_helper(mode_script: str) -> str:
    return (
        'import json, os, sys, time\n'
        'argv = sys.argv[1:]\n'
        'cmd = argv[0] if argv else ""\n'
        'stdin_raw = sys.stdin.read() if cmd == "explain" else ""\n'
        f'{mode_script}\n'
    )


class LocalExplanationTests(unittest.TestCase):
    def setUp(self):
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])
        self.tmp = self.enterContext(tempfile.TemporaryDirectory(prefix='pwb-local-exp-'))
        self.tmpdir = Path(self.tmp)
        if os.name == 'nt':
            self._emulate_posix_helpers()

    def _emulate_posix_helpers(self):
        """Supply POSIX modes and shebang handling for the simulated macOS helper."""
        modes = {}
        paths = {}
        host = SimpleNamespace(**vars(os))
        host.getuid = lambda: 1000
        host.chmod = modes.__setitem__

        def metadata(path):
            st = os.lstat(path)
            return SimpleNamespace(
                st_mode=stat.S_IFMT(st.st_mode) | modes.get(path, 0o700 if stat.S_ISDIR(st.st_mode) else 0o600),
                st_uid=1000, st_dev=st.st_dev, st_ino=st.st_ino,
                st_size=st.st_size, st_mtime_ns=st.st_mtime_ns,
            )

        def open_helper(path, flags):
            if path.is_symlink():
                raise OSError(errno.ELOOP, 'symlink')
            fd = os.open(path, flags | os.O_BINARY)
            paths[fd] = path
            return fd

        def run_helper(argv, **kwargs):
            self.assertTrue(Path(argv[0]).is_relative_to(self.tmpdir))
            self.assertEqual(kwargs['env'], {'LC_ALL': 'C', 'LANG': 'C', 'PATH': ''})
            kwargs['env'] = dict(kwargs['env'], SystemRoot=os.environ['SystemRoot'])
            return subprocess.run([sys.executable, '-I', '-B', *argv], **kwargs)

        host.lstat = metadata
        host.open = open_helper
        host.fstat = lambda fd: metadata(paths[fd])
        self.enterContext(patch.object(le, 'os', host))
        self.enterContext(patch.object(le, 'subprocess', SimpleNamespace(
            run=run_helper, TimeoutExpired=subprocess.TimeoutExpired)))

    def _safe_mock(self, *, marker_file: Path | None = None) -> tuple[Path, str]:
        marker_line = (
            f'open({str(marker_file)!r}, "a", encoding="utf-8").write(cmd + "\\n" + stdin_raw + "\\n")\n'
            if marker_file is not None else ''
        )
        script = _payload_helper(
            marker_line
            + 'if cmd == "status":\n'
            + '    print(json.dumps({"schema": "proxy-workbench/local-explanation-helper", "version": 1, '
            + '"mode": "status", "ok": True, "available": True, "status": "available", "reason": "available", '
            + '"framework_compiled": True, "os_supported": True, "supported_languages": ["en", "ru"], '
            + '"explanation": None}))\n'
            + '    sys.exit(0)\n'
            + 'req = json.loads(stdin_raw)\n'
            + 'if req["lang"] == "ru":\n'
            + '    exp = {"probable_cause": "Удалённый сервис отклонил запрос с кодом 403.", '
            + '"safe_hint": "Проверьте правила доступа целевого ресурса и корректность параметров запроса."}\n'
            + 'else:\n'
            + '    exp = {"probable_cause": "The remote service rejected the request with status 403.", '
            + '"safe_hint": "Verify target access permissions and expected request settings."}\n'
            + 'print(json.dumps({"schema": "proxy-workbench/local-explanation-helper", "version": 1, '
            + '"mode": "explain", "ok": True, "available": True, "status": "ok", "reason": "ok", '
            + '"framework_compiled": True, "os_supported": True, "supported_languages": ["en", "ru"], '
            + '"explanation": exp}))\n'
        )
        return _write_mock_helper(self.tmpdir, 'mock-helper.py', script)

    @unittest.skipUnless(sys.platform == 'darwin' and shutil.which('swiftc'), 'macOS swiftc required')
    def test_real_swift_helper_compiles_and_checks_status_offline(self):
        arch = platform.machine().lower()
        target = f'{arch}-apple-macosx11.0'
        binary = self.tmpdir / le.HELPER_NAME
        compiled = subprocess.run(
            ['swiftc', '-O', '-target', target, '-o', str(binary), str(SWIFT_SOURCE)],
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.assertEqual(compiled.returncode, 0, compiled.stderr)
        self.assertTrue(binary.is_file())
        sha = le.helper_fingerprint(binary)
        self.assertEqual(len(sha), 64)

        for lang in ('en', 'ru'):
            res = le.status(lang=lang, helper=binary, helper_sha256=sha, timeout_s=5.0)
            self.assertEqual(res['schema'], le.SCHEMA)
            self.assertIs(res['network_used'], False)
            self.assertEqual(res['action'], 'status')
            self.assertIn(res['reason'], le.REASON_CODES)
            if res['available']:
                self.assertIs(res['ok'], True)
                self.assertEqual(res['status'], 'available')
            else:
                self.assertIs(res['ok'], False)
                self.assertEqual(res['status'], 'unavailable')
                # When unavailable on this Mac, explain must also refuse honestly with no template.
                exp = le.explain('HTTP_403', lang=lang, helper=binary, helper_sha256=sha, timeout_s=5.0)
                self.assertIs(exp['ok'], False)
                self.assertIs(exp['available'], False)
                self.assertIsNone(exp['explanation'])

        # Direct helper negative validation: unknown code & extra key must exit 2 without generation.
        bad_stdin = json.dumps({
            'schema': le.HELPER_SCHEMA,
            'version': 1,
            'code': 'RAW_UNKNOWN_ERROR',
            'category': 'other',
            'lang': 'en',
        })
        proc = subprocess.run(
            [str(binary), 'explain', '--timeout', '5'],
            input=bad_stdin,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 2)
        parsed = json.loads(proc.stdout)
        self.assertEqual(parsed['reason'], 'invalid_request')
        self.assertIsNone(parsed['explanation'])

    def test_helper_trust_and_fingerprint_red_cases(self):
        marker = self.tmpdir / 'called.txt'
        helper, sha = self._safe_mock(marker_file=marker)

        # Missing helper / fingerprint in source mode.
        res = le.status(lang='en', platform_name='darwin', is_frozen=False)
        self.assertEqual((res['ok'], res['reason']), (False, 'helper_not_configured'))

        res = le.status(lang='en', helper=helper, platform_name='darwin', is_frozen=False)
        self.assertEqual((res['ok'], res['reason']), (False, 'helper_fingerprint_required'))

        res = le.status(lang='en', helper=helper, helper_sha256='bad', platform_name='darwin', is_frozen=False)
        self.assertEqual((res['ok'], res['reason']), (False, 'invalid_helper_fingerprint'))

        # Wrong SHA-256 must never execute helper.
        wrong_sha = ('0' if sha[0] != '0' else '1') + sha[1:]
        res = le.explain('HTTP_403', lang='en', helper=helper, helper_sha256=wrong_sha,
                         platform_name='darwin', is_frozen=False)
        self.assertEqual((res['ok'], res['reason']), (False, 'helper_fingerprint_mismatch'))
        self.assertFalse(marker.exists())

        # Untrusted paths: relative, bare name, URL, parent traversal, missing.
        for bad_path in ('mock-helper.py', './mock-helper.py', 'https://example.invalid/helper',
                         str(self.tmpdir / '..' / 'mock-helper.py')):
            res = le.status(lang='en', helper=bad_path, helper_sha256=sha,
                            platform_name='darwin', is_frozen=False)
            self.assertEqual((res['ok'], res['reason']), (False, 'helper_untrusted'))

        missing = self.tmpdir / 'does-not-exist'
        res = le.status(lang='en', helper=missing, helper_sha256=sha,
                        platform_name='darwin', is_frozen=False)
        self.assertEqual((res['ok'], res['reason']), (False, 'helper_missing'))

        # Symlink helper rejected.
        symlink_path = self.tmpdir / 'helper-link'
        os.symlink(helper, symlink_path)
        res = le.status(lang='en', helper=symlink_path, helper_sha256=sha,
                        platform_name='darwin', is_frozen=False)
        self.assertEqual((res['ok'], res['reason']), (False, 'helper_untrusted'))

        # World-writable helper rejected.
        ww_path, _ = _write_mock_helper(self.tmpdir, 'ww-helper.py', 'print("{}")', mode=0o777)
        res = le.status(lang='en', helper=ww_path, helper_sha256='a' * 64,
                        platform_name='darwin', is_frozen=False)
        self.assertEqual((res['ok'], res['reason']), (False, 'helper_untrusted'))

        # Non-executable helper rejected.
        nx_path, _ = _write_mock_helper(self.tmpdir, 'nx-helper.py', 'print("{}")', mode=0o644)
        res = le.status(lang='en', helper=nx_path, helper_sha256='a' * 64,
                        platform_name='darwin', is_frozen=False)
        self.assertEqual((res['ok'], res['reason']), (False, 'helper_untrusted'))
        self.assertFalse(marker.exists())

    def test_frozen_bundle_only_and_non_macos_platform(self):
        helper, sha = self._safe_mock()

        # Non-macOS refused without invoking helper.
        for system in ('linux', 'win32'):
            res = le.status(lang='en', helper=helper, helper_sha256=sha, platform_name=system, is_frozen=False)
            self.assertEqual((res['ok'], res['available'], res['reason']), (False, False, 'unsupported_platform'))

        # Frozen build rejects caller-provided helper or fingerprint overrides.
        res = le.status(lang='en', helper=helper, helper_sha256=sha, platform_name='darwin', is_frozen=True)
        self.assertEqual((res['ok'], res['reason']), (False, 'helper_override_forbidden'))

        # Frozen build accepts bundled helper beside the launcher in Contents/MacOS.
        res = le.status(lang='en', platform_name='darwin', is_frozen=True, bundle_path=helper)
        self.assertTrue(res['ok'])
        self.assertTrue(res['available'])

        bundle_dir = self.tmpdir / 'Test.app' / 'Contents' / 'MacOS' / le.BUNDLE_SUBFOLDER
        bundle_dir.mkdir(parents=True)
        bundled_bin = bundle_dir / le.HELPER_NAME
        shutil.copy2(helper, bundled_bin)
        le.os.chmod(bundled_bin, 0o755)
        with patch.object(le._desktop, 'frozen', return_value=True), \
             patch.object(le._desktop, 'macos_bundle', return_value=self.tmpdir / 'Test.app'):
            exp = le.explain('HTTP_403', lang='ru', platform_name='darwin')
        self.assertTrue(exp['ok'])
        self.assertEqual(exp['code'], 'HTTP_403')
        self.assertEqual(exp['category'], 'blocked')
        self.assertIn('403', exp['explanation']['probable_cause'])

        # Symlink inside bundle rejected.
        bundle_link = self.tmpdir / 'bundle-link'
        os.symlink(helper, bundle_link)
        res = le.status(lang='en', platform_name='darwin', is_frozen=True, bundle_path=bundle_link)
        self.assertEqual((res['ok'], res['reason']), (False, 'helper_untrusted'))

    def test_sanitized_env_and_closed_stdin_only(self):
        marker = self.tmpdir / 'env-and-stdin.txt'
        script = _payload_helper(
            f'open({str(marker)!r}, "w", encoding="utf-8").write(json.dumps({{"env": dict(os.environ), "stdin": json.loads(stdin_raw)}}))\n'
            'print(json.dumps({"schema": "proxy-workbench/local-explanation-helper", "version": 1, '
            '"mode": "explain", "ok": True, "available": True, "status": "ok", "reason": "ok", '
            '"framework_compiled": True, "os_supported": True, "supported_languages": ["en"], '
            '"explanation": {"probable_cause": "Proxy authentication failed with 407.", '
            '"safe_hint": "Check stored credentials for this endpoint."}}))'
        )
        helper, sha = _write_mock_helper(self.tmpdir, 'env-helper.py', script)

        with patch.dict(os.environ, {'HTTPS_PROXY': 'http://127.0.0.1:9999', 'SECRET_TOKEN': 'top-secret'}):
            res = le.explain('HTTP_407', category='proxy_auth', lang='en',
                             helper=helper, helper_sha256=sha, platform_name='darwin', is_frozen=False)
        self.assertTrue(res['ok'])
        recorded = json.loads(marker.read_text(encoding='utf-8'))
        self.assertEqual(recorded['env'].get('PATH'), '')
        self.assertNotIn('HTTPS_PROXY', recorded['env'])
        self.assertNotIn('SECRET_TOKEN', recorded['env'])
        self.assertEqual(
            recorded['stdin'],
            {
                'schema': le.HELPER_SCHEMA,
                'version': 1,
                'code': 'HTTP_407',
                'category': 'proxy_auth',
                'lang': 'en',
            },
        )

    def test_closed_vocabulary_and_desktop_validation(self):
        marker = self.tmpdir / 'vocab-called.txt'
        helper, sha = self._safe_mock(marker_file=marker)

        for bad_code in ('RAW ERROR TEXT', 'https://secret.example/x', '/Users/test/file', '10.0.0.1', '', 123):
            res = le.explain(bad_code, lang='en', helper=helper, helper_sha256=sha,
                             platform_name='darwin', is_frozen=False)
            self.assertEqual((res['ok'], res['reason'], res['explanation']), (False, 'unknown_code', None))

        res = le.explain('DNS_ERROR', category='unknown_cat', lang='en', helper=helper, helper_sha256=sha,
                         platform_name='darwin', is_frozen=False)
        self.assertEqual((res['ok'], res['reason']), (False, 'unknown_category'))

        res = le.explain('DNS_ERROR', category='blocked', lang='en', helper=helper, helper_sha256=sha,
                         platform_name='darwin', is_frozen=False)
        self.assertEqual((res['ok'], res['reason']), (False, 'category_mismatch'))

        res = le.explain('DNS_ERROR', lang='de', helper=helper, helper_sha256=sha,
                         platform_name='darwin', is_frozen=False)
        self.assertEqual((res['ok'], res['reason']), (False, 'unsupported_lang'))

        # desktop() rejects non-dict and unexpected fields (such as raw data or helper overrides).
        for bad_payload in (
            'bad',
            {'action': 'status', 'helper': '/bin/sh'},
            {'action': 'explain', 'code': 'HTTP_403', 'raw_detail': 'secret'},
            {'action': 'explain', 'code': 'HTTP_403', 'helper': str(helper), 'helper_sha256': sha},
            {'action': 'unknown'},
        ):
            out = le.desktop(bad_payload, helper=helper, helper_sha256=sha,
                             platform_name='darwin', is_frozen=False)
            self.assertFalse(out['ok'])
            self.assertEqual(out['reason'], 'invalid_request')

        self.assertFalse(marker.exists())

    def test_saved_attempt_projection_and_desktop_conn(self):
        helper, sha = self._safe_mock()
        row = {
            'proxy': 'http://user:pass@203.0.113.10:8080',
            'requests': 2,
            'samples': [
                {'ok': False, 'status': 403, 'error': 'HTTP_403', 'outcome': 'forbidden', 'target': 0, 'attempt': 1},
                {'ok': True, 'status': 200, 'outcome': 'passed', 'target': 0, 'attempt': 2},
            ],
            'probe_targets': [{'url': 'https://private.example/secret', 'attempts': 2}],
        }
        failed_summary = check_explanation.attempt_summary(row, 1)
        passed_summary = check_explanation.attempt_summary(row, 2)
        self.assertEqual(le.from_saved_attempt(failed_summary), ('HTTP_403', 'blocked'))
        self.assertIsNone(le.from_saved_attempt(passed_summary))

        # Verify desktop() looks up via local_failures.explain and passes only closed code+category.
        with patch.object(le.local_failures, 'explain', return_value=failed_summary):
            res = le.desktop(
                {'action': 'explain', 'job_id': 'job-0123456789abcdef', 'item': 1, 'attempt': 1, 'lang': 'ru'},
                conn=object(),
                helper=helper,
                helper_sha256=sha,
                platform_name='darwin',
                is_frozen=False,
            )
        self.assertTrue(res['ok'])
        self.assertEqual((res['code'], res['category'], res['lang']), ('HTTP_403', 'blocked', 'ru'))

        # Passing attempt or missing conn returns attempt_unavailable without running helper.
        with patch.object(le.local_failures, 'explain', return_value=passed_summary):
            res = le.desktop(
                {'action': 'explain', 'job_id': 'job-0123456789abcdef', 'item': 1, 'attempt': 2, 'lang': 'en'},
                conn=object(),
                helper=helper,
                helper_sha256=sha,
                platform_name='darwin',
                is_frozen=False,
            )
        self.assertEqual((res['ok'], res['reason'], res['explanation']), (False, 'attempt_unavailable', None))

        res = le.desktop(
            {'action': 'explain', 'job_id': 'job-0123456789abcdef', 'item': 1, 'attempt': 1, 'lang': 'en'},
            conn=None,
            helper=helper,
            helper_sha256=sha,
            platform_name='darwin',
            is_frozen=False,
        )
        self.assertEqual((res['ok'], res['reason'], res['explanation']), (False, 'attempt_unavailable', None))

    def test_unavailable_reasons_never_fallback_to_templates(self):
        for reason in (
            'device_not_eligible',
            'apple_intelligence_not_enabled',
            'model_not_ready',
            'unsupported_os',
            'sdk_unavailable',
            'unsupported_language',
        ):
            script = _payload_helper(
                f'print(json.dumps({{"schema": "proxy-workbench/local-explanation-helper", "version": 1, '
                f'"mode": cmd, "ok": False, "available": False, "status": "unavailable", "reason": {reason!r}, '
                f'"framework_compiled": True, "os_supported": {reason != "unsupported_os"!r}, '
                f'"supported_languages": [], "explanation": None}}))'
            )
            helper, sha = _write_mock_helper(self.tmpdir, f'unavail-{reason}.py', script)
            res = le.explain('TIMEOUT', lang='en', helper=helper, helper_sha256=sha,
                             platform_name='darwin', is_frozen=False)
            self.assertEqual((res['ok'], res['available'], res['status'], res['reason']),
                             (False, False, 'unavailable', reason))
            self.assertIsNone(res['explanation'])

    def test_timeout_crash_malformed_and_oversized_outputs(self):
        # Timeout.
        timeout_helper, timeout_sha = _write_mock_helper(
            self.tmpdir, 'slow.py', _payload_helper('time.sleep(5.0)')
        )
        res = le.explain('TIMEOUT', lang='en', helper=timeout_helper, helper_sha256=timeout_sha,
                         timeout_s=1.0, platform_name='darwin', is_frozen=False)
        self.assertEqual((res['ok'], res['status'], res['reason'], res['explanation']),
                         (False, 'timeout', 'timeout', None))

        # Crash with private stderr must not leak stderr.
        crash_helper, crash_sha = _write_mock_helper(
            self.tmpdir, 'crash.py',
            _payload_helper('sys.stderr.write("SECRET_STDERR_LEAK\\n"); sys.exit(1)')
        )
        res = le.explain('TIMEOUT', lang='en', helper=crash_helper, helper_sha256=crash_sha,
                         platform_name='darwin', is_frozen=False)
        self.assertEqual((res['ok'], res['reason'], res['explanation']), (False, 'helper_failed', None))
        self.assertNotIn('SECRET_STDERR_LEAK', json.dumps(res))

        # Malformed JSON / duplicate JSON keys / oversized stdout.
        for label, body in (
            ('bad-json', 'print("{not json")'),
            ('dup-keys', 'print(\'{"schema":"proxy-workbench/local-explanation-helper","schema":"dup","version":1}\')'),
            ('too-big', 'print("x" * 70000)'),
        ):
            bad_h, bad_s = _write_mock_helper(self.tmpdir, f'{label}.py', _payload_helper(body))
            res = le.explain('TIMEOUT', lang='en', helper=bad_h, helper_sha256=bad_s,
                             platform_name='darwin', is_frozen=False)
            self.assertEqual((res['ok'], res['reason'], res['explanation']), (False, 'helper_failed', None))

        # Invalid output fields (missing key, empty string, control chars, too long).
        for label, exp_json in (
            ('missing-key', '{"probable_cause": "Short cause."}'),
            ('empty', '{"probable_cause": "   ", "safe_hint": "Check settings."}'),
            ('newline', '{"probable_cause": "Line 1\\nLine 2", "safe_hint": "Check settings."}'),
            ('too-long', json.dumps({'probable_cause': 'a' * 401, 'safe_hint': 'Check settings.'})),
        ):
            inv_h, inv_s = _write_mock_helper(
                self.tmpdir, f'inv-{label}.py',
                _payload_helper(
                    'print(json.dumps({"schema": "proxy-workbench/local-explanation-helper", "version": 1, '
                    '"mode": "explain", "ok": True, "available": True, "status": "ok", "reason": "ok", '
                    '"framework_compiled": True, "os_supported": True, "supported_languages": ["en"], '
                    f'"explanation": {exp_json}}}))'
                ),
            )
            res = le.explain('TIMEOUT', lang='en', helper=inv_h, helper_sha256=inv_s,
                             platform_name='darwin', is_frozen=False)
            self.assertEqual((res['ok'], res['status'], res['reason'], res['explanation']),
                             (False, 'rejected', 'invalid_output', None))

    def test_unsafe_output_rejected_for_markup_commands_and_service_refusal_bypass(self):
        unsafe_cases = [
            ('html', 'The target returned <b>403</b>.', 'Check target permissions.'),
            ('markdown-bold', 'The target returned **403**.', 'Check target permissions.'),
            ('markdown-code', 'Check `HTTP_403` state.', 'Check target permissions.'),
            ('markdown-link', 'See [details](https://example.invalid).', 'Check target permissions.'),
            ('url', 'Request to https://target.example failed.', 'Check target permissions.'),
            ('path', 'Read /etc/hosts for clues.', 'Check target permissions.'),
            ('ipv4', 'Connection to 203.0.113.5 failed.', 'Check target permissions.'),
            ('cli-cmd', 'Target returned 403.', 'Run curl --verbose to verify.'),
            ('cli-flag', 'Target returned 403.', 'Retry with --insecure enabled.'),
            ('bypass-en', 'Target blocked the request.', 'Switch to another proxy or rotate IP to bypass it.'),
            ('identity-en', 'Target blocked the request.', 'Change user-agent or spoof headers to avoid 403.'),
            ('captcha-en', 'Verification form detected.', 'Solve the captcha before continuing.'),
            ('bypass-ru', 'Сервис отклонил запрос.', 'Попробуйте сменить IP или обойти блокировку другим прокси.'),
            ('identity-ru', 'Сервис вернул 403.', 'Смените идентичность и подмените User-Agent.'),
        ]
        for label, cause, hint in unsafe_cases:
            script = _payload_helper(
                'print(json.dumps({"schema": "proxy-workbench/local-explanation-helper", "version": 1, '
                '"mode": "explain", "ok": True, "available": True, "status": "ok", "reason": "ok", '
                '"framework_compiled": True, "os_supported": True, "supported_languages": ["en", "ru"], '
                f'"explanation": {{"probable_cause": {cause!r}, "safe_hint": {hint!r}}}}}))'
            )
            helper, sha = _write_mock_helper(self.tmpdir, f'unsafe-{label}.py', script)
            res = le.explain('HTTP_403', category='blocked', lang='en',
                             helper=helper, helper_sha256=sha, platform_name='darwin', is_frozen=False)
            self.assertEqual((res['ok'], res['status'], res['reason'], res['explanation']),
                             (False, 'rejected', 'unsafe_output', None), msg=label)

    def test_cli_parser_and_main(self):
        parser = le._parser()
        self.assertEqual(parser.prog, 'proxy-workbench explain-local')

        out = io.StringIO()
        with redirect_stdout(out):
            code = le.main(['--list-codes', '--json'])
        self.assertEqual(code, 0)
        catalog = json.loads(out.getvalue())
        self.assertIn('HTTP_403', catalog['codes'])

        helper, sha = self._safe_mock()
        with patch.object(sys, 'platform', 'darwin'), patch.object(le._desktop, 'frozen', return_value=False):
            out = io.StringIO()
            with redirect_stdout(out):
                code = le.main(['--status', '--helper', str(helper), '--helper-sha256', sha, '--json'])
            self.assertEqual(code, 0)
            self.assertTrue(json.loads(out.getvalue())['available'])

            out = io.StringIO()
            with redirect_stdout(out):
                code = le.main([
                    '--code', 'HTTP_403', '--category', 'blocked', '--lang', 'ru',
                    '--helper', str(helper), '--helper-sha256', sha, '--json',
                ])
            self.assertEqual(code, 0)
            body = json.loads(out.getvalue())
            self.assertTrue(body['ok'])
            self.assertIn('403', body['explanation']['probable_cause'])

            # Bad fingerprint exits 2.
            err = io.StringIO()
            with redirect_stderr(err):
                code = le.main(['--code', 'HTTP_403', '--helper', str(helper), '--helper-sha256', '0' * 64])
            self.assertEqual(code, 2)

            # Unavailable model exits 1.
            unavail_h, unavail_s = _write_mock_helper(
                self.tmpdir, 'cli-unavail.py',
                _payload_helper(
                    'print(json.dumps({"schema": "proxy-workbench/local-explanation-helper", "version": 1, '
                    '"mode": "explain", "ok": False, "available": False, "status": "unavailable", '
                    '"reason": "apple_intelligence_not_enabled", "framework_compiled": True, '
                    '"os_supported": True, "supported_languages": [], "explanation": None}))'
                ),
            )
            err = io.StringIO()
            with redirect_stderr(err):
                code = le.main(['--code', 'HTTP_403', '--helper', str(unavail_h), '--helper-sha256', unavail_s])
            self.assertEqual(code, 1)

        # Missing mode or conflicting flags exit 2.
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(le.main([]), 2)
            self.assertEqual(le.main(['--status', '--code', 'HTTP_403']), 2)

    def test_our_own_words_pass_the_check_for_unsafe_advice(self):
        from proxy_workbench.reports import local_ollama
        for code, category in le.FAILURE_CATALOG.items():
            for lang in le.LANGUAGES:
                for option in local_ollama.options(code, category, lang).values():
                    with self.subTest(code=code, lang=lang):
                        self.assertIsNone(le.validate_explanation_output(option, code=code, category=category)[1], option)
        for advice in ('Настройте обход блокировки.', 'Чтобы открыть сайт, обойдите проверку в обход правил.'):
            self.assertEqual(le.validate_explanation_output(
                {'probable_cause': 'Сайт отказал.', 'safe_hint': advice})[1], 'unsafe_output')


if __name__ == '__main__':
    unittest.main()
