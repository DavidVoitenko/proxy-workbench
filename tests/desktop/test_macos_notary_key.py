"""Notarization with an App Store Connect API key on a clean runner. No Apple tools or network."""
import base64
from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import build_macos as build
    import macos_ci
    import release_manifest
from proxy_workbench.desktop import host as desktop

KEY_ID = 'ABCDE12345'
ISSUER = '11111111-2222-3333-4444-555555555555'
IDENTITY = 'Developer ID Application: Example (TEST)'
WORKFLOW = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')


def pem(key):
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption())


def done(code=0, stdout='', stderr=''):
    return subprocess.CompletedProcess([], code, stdout=stdout, stderr=stderr)


def step(name):
    """The shell text of one step of the macOS job."""
    job = WORKFLOW.split('\n  macos-desktop:\n', 1)[1].split('\n  linux-appimage:\n', 1)[0]
    text = job.split(f'      - name: {name}\n', 1)[1].split('\n      - name: ', 1)[0]
    lines = text.partition('        run: |\n')[2].splitlines()
    return text, '\n'.join(line[10:] for line in lines)


@unittest.skipUnless(os.name == 'posix', 'file modes of the macOS runner')
class RunnerIdentity(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.key = pem(ec.generate_private_key(ec.SECP256R1()))
        self.env = dict(MACOS_CERTIFICATE=base64.b64encode(b'certificate fixture').decode(),
                        MACOS_CERTIFICATE_PASSWORD='certificate secret', MACOS_NOTARY_KEY=self.key.decode(),
                        MACOS_NOTARY_KEY_ID=KEY_ID, MACOS_NOTARY_ISSUER=ISSUER,
                        RUNNER_TEMP=str(self.home), PATH='/usr/bin', HOME=str(self.home))
        self.path = self.home / macos_ci.NOTARY_KEY
        self.calls = []
        self.history = done()
        self.enterContext(patch.object(subprocess, 'run', side_effect=self.tool))

    def tool(self, command, **options):
        self.calls.append((command, options))
        if command[:3] == ['xcrun', 'notarytool', 'history']:
            # notarytool must find a complete private file at this very moment.
            self.assertEqual(self.path.read_bytes(), self.key)
            self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
            return self.history
        self.assertEqual(command[0], 'security')
        return done()

    def refused(self, message, **changes):
        self.calls.clear()
        env = {name: value for name, value in {**self.env, **changes}.items() if value is not None}
        with self.assertRaisesRegex(SystemExit, message) as error:
            macos_ci.prepare(env)
        self.assertFalse(self.path.exists())
        for secret in (*self.key.decode().splitlines()[1:-1], 'certificate secret'):
            self.assertNotIn(secret, str(error.exception))
        self.assertFalse([command for command, _ in self.calls if command[0] == 'security'])

    def test_api_key_replaces_the_saved_profile_and_is_checked_before_the_keychain(self):
        self.assertTrue(macos_ci.prepare(self.env))
        commands = [command for command, _ in self.calls]
        self.assertEqual(commands[0], ['xcrun', 'notarytool', 'history', '--key', str(self.path),
                                       '--key-id', KEY_ID, '--issuer', ISSUER])
        self.assertEqual(commands[0][3:], build.NotaryKey(str(self.path), KEY_ID, ISSUER).arguments())
        typed = [options['input'] for command, options in self.calls if command == ['security', '-iq']]
        self.assertEqual([line.split()[0] for line in typed], [
            'create-keychain', 'set-keychain-settings', 'unlock-keychain', 'import', 'set-key-partition-list'])
        # A new keychain locks after five minutes, long before PyInstaller is done.
        self.assertIn(' -u -t 21600 ', typed[1])
        self.assertEqual(commands[-1], ['security', 'list-keychains', '-d', 'user', '-s',
                                        str(self.home / macos_ci.KEYCHAIN), 'login.keychain-db'])
        body = self.key.decode().splitlines()[1]
        for command, options in self.calls:
            self.assertNotIn(body, str(command))
            self.assertNotIn('certificate secret', str(command))
            self.assertLessEqual(options['env'].keys(), {'HOME', 'PATH', 'TMPDIR'})
        self.assertEqual([p.name for p in self.home.iterdir()], [macos_ci.NOTARY_KEY])

    def test_keychain_password_is_random_unless_one_is_configured(self):
        def password():
            self.calls.clear()
            self.assertTrue(macos_ci.prepare(self.env))
            created = next(options['input'] for command, options in self.calls if command == ['security', '-iq'])
            return re.match(r'create-keychain -p "([^"]*)" ', created)[1]

        first, second = password(), password()
        self.assertNotEqual(first, second)
        self.assertGreaterEqual(len(first), 32)
        self.env['MACOS_KEYCHAIN_PASSWORD'] = 'chosen'
        self.assertEqual(password(), 'chosen')

    def test_downloaded_text_and_base64_give_the_same_key_file(self):
        encoded = base64.encodebytes(self.key).decode()
        for value in (self.key.decode(), self.key.decode().replace('\n', '\r\n'), encoded,
                      base64.b64encode(self.key.rstrip()).decode()):
            self.assertTrue(macos_ci.prepare(dict(self.env, MACOS_NOTARY_KEY=value)))

    def test_wrong_material_is_refused_before_any_command(self):
        # Cryptography reports an unknown curve with an exception of its own.
        der = base64.b64decode(b''.join(self.key.splitlines()[1:-1]))
        unknown = base64.encodebytes(der.replace(bytes.fromhex('2a8648ce3d030107'), bytes.fromhex('2a8648ce3d030104')))
        for wrong in (b'-----BEGIN PRIVATE KEY-----\n' + unknown + b'-----END PRIVATE KEY-----\n',
                      pem(ed25519.Ed25519PrivateKey.generate()), pem(ec.generate_private_key(ec.SECP384R1())),
                      self.key[:-60], b'AuthKey_ABCDE12345.p8', b'QUJD', b'\xff\xfe'):
            self.refused('MACOS_NOTARY_KEY ', MACOS_NOTARY_KEY=wrong.decode('latin-1'))
            self.assertFalse(self.calls)
        for name, value in (('MACOS_NOTARY_KEY_ID', '--password'), ('MACOS_NOTARY_KEY_ID', 'short'),
                            ('MACOS_NOTARY_ISSUER', '69a6de7')):
            self.refused(name, **{name: value})
            self.assertFalse(self.calls)

    def test_partial_or_mixed_configuration_names_what_is_missing(self):
        for name in ('MACOS_NOTARY_KEY', 'MACOS_NOTARY_KEY_ID', 'MACOS_NOTARY_ISSUER',
                     'MACOS_CERTIFICATE', 'MACOS_CERTIFICATE_PASSWORD'):
            self.refused(f'Missing {name}$', **{name: None})
        self.refused('Missing MACOS_NOTARY_KEY, MACOS_NOTARY_KEY_ID, MACOS_NOTARY_ISSUER',
                     **dict.fromkeys(macos_ci.API_KEY))
        self.refused('not both', NOTARYTOOL_PROFILE='saved')
        self.assertFalse(self.calls)
        self.assertFalse(macos_ci.prepare(dict(RUNNER_TEMP=str(self.home), MACOS_NOTARY_KEY='')))

    def test_apple_refusal_or_silence_stops_the_build_and_removes_the_key(self):
        self.history = done(1, stderr='Error: HTTP status code: 403. A required agreement is missing.')
        self.refused(r'API key \(HTTP 403\)')
        self.history = done(1, stderr=f'Error: no answer for {KEY_ID}')
        self.refused(r'did not accept the App Store Connect API key\.$')
        with patch.object(subprocess, 'run', side_effect=subprocess.TimeoutExpired(['xcrun', ISSUER], 90)):
            self.refused('notarytool did not answer')

    def test_failed_import_removes_the_key(self):
        def broken(command, **options):
            result = self.tool(command, **options)
            return done(1) if options.get('input', '').startswith('import ') else result
        with (patch.object(subprocess, 'run', side_effect=broken),
              self.assertRaisesRegex(SystemExit, 'failed at import')):
            macos_ci.prepare(self.env)
        self.assertFalse(list(self.home.iterdir()))

    def test_script_reports_the_decision_and_the_key_path_to_the_next_step(self):
        output = self.home / 'github-output'
        for env, lines in ((self.env, ['sign=true', f'notary_key={self.path}']),
                           ({'RUNNER_TEMP': str(self.home)}, ['sign=false'])):
            self.path.unlink(missing_ok=True)
            output.write_text('')
            with patch.dict(os.environ, dict(env, GITHUB_OUTPUT=str(output)), clear=True):
                runpy.run_path(str(ROOT / 'packaging/macos_ci.py'), run_name='__main__')
            self.assertEqual(output.read_text().splitlines(), lines)


@unittest.skipUnless(os.name == 'posix', 'file modes of the macOS runner')
class NotaryKeyBuild(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.file = self.home / 'key.p8'
        self.file.write_bytes(b'private fixture')
        self.file.chmod(0o600)
        self.env = dict(zip(build.NOTARY_KEY_ENV, (str(self.file), KEY_ID, ISSUER), strict=True))
        self.key = build.notary_key(self.env)
        self.enterContext(patch('builtins.print'))
        self.wait = self.enterContext(patch.object(build.time, 'sleep'))
        self.commands = []
        self.answers = {}
        self.enterContext(patch.object(subprocess, 'run', side_effect=self.tool))

    def tool(self, command, **options):
        self.commands.append(command)
        name = command[2] if command[0] == 'xcrun' else command[0]
        answer = self.answers.get(name, done(stdout='{"status": "Accepted", "id": "fixture"}'))
        return answer.pop(0) if isinstance(answer, list) else answer

    def test_environment_must_be_complete_and_the_file_private(self):
        self.assertIsNone(build.notary_key({}))
        self.assertIsNone(build.notary_key(dict(self.env, MACOS_NOTARY_KEY_FILE='')))
        for name in build.NOTARY_KEY_ENV[1:]:
            with self.assertRaisesRegex(build.BuildError, name):
                build.notary_key(dict(self.env, **{name: ' '}))
        self.assertNotIn(ISSUER, repr(self.key))
        self.assertNotIn(KEY_ID, repr(self.key))
        link = self.home / 'link.p8'
        link.symlink_to(self.file)
        for path in (link, self.home, self.home / 'absent.p8'):
            with self.assertRaisesRegex(build.BuildError, 'only its owner'):
                build.notary_key(dict(self.env, MACOS_NOTARY_KEY_FILE=str(path)))
        self.file.chmod(0o640)
        with self.assertRaisesRegex(build.BuildError, 'only its owner'):
            build.notary_key(self.env)

    def test_submission_uses_the_key_file_directly(self):
        disk = self.home / 'setup.dmg'
        self.assertTrue(build.notarize(disk, self.key))
        self.assertEqual(self.commands, [
            ['xcrun', 'notarytool', 'submit', str(disk), '--key', str(self.file), '--key-id', KEY_ID,
             '--issuer', ISSUER, '--wait', '--timeout', '2h', '--output-format', 'json'],
            ['xcrun', 'stapler', 'staple', str(disk)], ['xcrun', 'stapler', 'validate', str(disk)]])
        self.wait.assert_not_called()

    def test_a_rejection_shows_apples_issues_without_the_credentials(self):
        issues = [dict(path='submission.zip/Proxy Workbench.app', message=f'unsigned code for {ISSUER}')]
        self.answers = {'submit': done(stdout='{"status": "Invalid", "id": "fixture"}'),
                        'log': done(stdout=json.dumps(dict(issues=issues)))}
        with self.assertRaises(build.BuildError) as error:
            build.notarize(self.home / 'setup.dmg', self.key)
        self.assertIn('Proxy Workbench.app: unsigned code for ***', str(error.exception))
        self.assertEqual(self.commands[-1], ['xcrun', 'notarytool', 'log', 'fixture', *self.key.arguments()])
        for text in ('{"issues": null}', '[]', '', '{"issues": ["text"]}'):
            self.answers['log'] = done(stdout=text)
            with self.assertRaisesRegex(build.BuildError, r'submission\.$'):
                build.notarize(self.home / 'setup.dmg', self.key)

    def test_an_unreachable_service_explains_itself_without_the_command(self):
        self.answers = {'submit': done(1, stderr=f'Error: HTTP status code: 403 for {KEY_ID} in {self.file}\nUsage: x')}
        with self.assertRaises(build.BuildError) as error:
            build.notarize(self.home / 'setup.dmg', self.key)
        self.assertIn('Error: HTTP status code: 403 for *** in ***', str(error.exception))
        self.assertNotIn('Usage', str(error.exception))
        self.assertNotIn('--issuer', str(error.exception))
        # An accepted answer never outweighs a failed command.
        self.answers = {'submit': done(1, stdout='{"status": "Accepted", "id": "fixture"}'), 'log': done(1)}
        with self.assertRaisesRegex(build.BuildError, 'did not accept'):
            build.notarize(self.home / 'setup.dmg', self.key)
        self.assertNotIn(['xcrun', 'stapler', 'staple', str(self.home / 'setup.dmg')], self.commands)

    def test_an_unfinished_submission_is_not_called_a_rejection(self):
        for code in (0, 1):
            self.commands.clear()
            self.answers = {'submit': done(code, stdout='{"status": "In Progress", "id": "fixture"}')}
            with self.assertRaisesRegex(build.BuildError, 'has not finished.*again later'):
                build.notarize(self.home / 'setup.dmg', self.key)
            self.assertEqual(len(self.commands), 1)  # no log request and no ticket
        # Two waits, the app and the disk image, fit into the time the keychain stays open.
        self.assertLess(2 * int(build.NOTARY_TIMEOUT.removesuffix('h')) * 3600, macos_ci.UNLOCKED_SECONDS)

    def test_a_late_ticket_is_retried_a_bounded_number_of_times(self):
        self.answers = {'staple': [done(65), done(65), done()]}
        self.assertTrue(build.notarize(self.home / 'setup.dmg', self.key))
        self.assertEqual(self.wait.call_count, 2)
        self.answers = {'staple': [done(65)] * build.STAPLE_ATTEMPTS}
        with self.assertRaises(build.BuildError):
            build.notarize(self.home / 'setup.dmg', self.key)
        self.assertEqual(self.answers['staple'], [])

    def test_release_build_notarizes_the_app_and_the_disk_image_with_the_key(self):
        bundle = self.home / 'Proxy Workbench.app'
        bundle.mkdir()
        signed = desktop.SignatureInfo(True, IDENTITY, 'codesign')
        self.enterContext(patch.dict(os.environ, self.env))
        self.enterContext(patch.object(desktop, 'signing_status', return_value=desktop.SigningStatus(
            'darwin', 'codesign', True, IDENTITY)))
        self.enterContext(patch.object(desktop, 'notarization_status', side_effect=AssertionError('profile lookup')))
        self.enterContext(patch.object(build, 'build_tray_helper', return_value=(None, 'fixture')))
        self.enterContext(patch.object(build, 'verify_bundle'))
        self.enterContext(patch.object(build, 'sign_app'))
        self.enterContext(patch.object(build, 'require_signature', return_value=signed))
        self.enterContext(patch.object(build, 'make_zip', side_effect=self.archive))
        self.enterContext(patch.object(build, 'make_dmg', side_effect=self.archive))
        self.enterContext(patch.object(desktop, 'signature_of', side_effect=lambda path, **_: (
            signed if Path(path).suffix == '.dmg' else desktop.SignatureInfo(False))))
        app = self.enterContext(patch.object(build, 'build_app', return_value=bundle))
        notarize = self.enterContext(patch.object(build, 'notarize', return_value=True))
        output = self.home / 'dist'
        output.mkdir()
        previous = Path.cwd()
        self.addCleanup(os.chdir, previous)
        os.chdir(self.home)
        args = ['--dist', 'dist', '--arch', 'arm64', '--sign', '--notarize', '--no-verify']
        self.assertEqual(build.main(args), 0)
        self.assertEqual([call.args[1] for call in notarize.call_args_list], [self.key, self.key])
        self.assertEqual([call.args[0].suffix for call in notarize.call_args_list], ['.app', '.dmg'])
        # PyInstaller runs inside the source folder, so its output path is absolute.
        self.assertEqual(Path(app.call_args.args[1]), output)
        manifest = release_manifest.read_manifest(next(output.glob('*.manifest.json')))
        self.assertTrue(manifest['bundle']['notarized'])
        self.file.chmod(0o644)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(build.main(args), 3)

    @staticmethod
    def archive(bundle, out, **_):
        Path(out).write_bytes(b'archive')
        return Path(out)


class DiskImage(unittest.TestCase):
    """GitHub's machines answer "Resource busy" now and then. One such moment must not cost a release."""

    def make(self, busy):
        tries = []

        def run(argv, **_):
            if argv[0] == 'hdiutil':
                tries.append(argv)
                if len(tries) <= busy:
                    raise build.BuildError('command failed with code 1: hdiutil create')
        with tempfile.TemporaryDirectory() as folder, patch.object(build, 'run', run), patch.object(build.time, 'sleep') as pause:
            try:
                build.make_dmg(Path(folder, 'App.app'), Path(folder, 'App.dmg'))
            finally:
                self.tries, self.pauses = len(tries), pause.call_count

    @unittest.skipIf(os.name == 'nt', 'the image is made on a Mac, and links need rights on Windows')
    def test_a_busy_image_is_tried_again_but_not_for_ever(self):
        self.make(2)
        self.assertEqual((self.tries, self.pauses), (3, 2))
        with self.assertRaises(build.BuildError):
            self.make(99)
        self.assertEqual((self.tries, self.pauses), (build.IMAGE_ATTEMPTS, build.IMAGE_ATTEMPTS - 1))


class NotaryWorkflow(unittest.TestCase):
    def test_secrets_reach_only_the_two_steps_that_need_them(self):
        prepare, _ = step('Check signing configuration and import a configured PKCS#12 identity')
        package, script = step('Build, verify and package the .app')
        for name in macos_ci.API_KEY:
            self.assertIn(f'{name}: ${{{{ secrets.{name} }}}}', prepare)
        self.assertEqual(WORKFLOW.count('secrets.MACOS_NOTARY_KEY }}'), 1)
        self.assertEqual(WORKFLOW.count('secrets.MACOS_CERTIFICATE }}'), 1)
        self.assertIn('MACOS_NOTARY_KEY_FILE: ${{ steps.signing.outputs.notary_key }}', package)
        for name in build.NOTARY_KEY_ENV:
            self.assertIn(name + ': ', package)
        self.assertIn('false) flags+=(--no-sign) ;;', script)

    @unittest.skipUnless(os.name == 'posix', 'shell step of the macOS runner')
    def test_cleanup_always_deletes_the_key_and_the_keychain(self):
        text, script = step('Remove the temporary build keychain and the notary key')
        self.assertIn('if: always()\n', text)
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            log = home / 'log'
            tool = home / 'security'
            tool.write_text('#!/bin/sh\necho "$@" >> "$LOG"\nrm "$2"\n')
            tool.chmod(0o700)
            env = dict(RUNNER_TEMP=folder, LOG=str(log), PATH=f'{folder}{os.pathsep}/bin{os.pathsep}/usr/bin')
            for name in (macos_ci.NOTARY_KEY, macos_ci.KEYCHAIN):
                (home / name).write_bytes(b'x')
            for _ in range(2):  # the second run finds nothing, as after an unsigned build
                subprocess.run(['bash', '-e', '-c', script], env=env, check=True, timeout=10)
                self.assertFalse((home / macos_ci.NOTARY_KEY).exists())
                self.assertFalse((home / macos_ci.KEYCHAIN).exists())
            self.assertEqual(log.read_text().splitlines(), [f'delete-keychain {home / macos_ci.KEYCHAIN}'])


if __name__ == '__main__':
    unittest.main()
