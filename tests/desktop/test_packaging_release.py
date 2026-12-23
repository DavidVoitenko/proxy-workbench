"""What the build produces, and what a release note is allowed to claim.

The macOS build itself needs PyInstaller, a signing identity and macOS, so it is
not run here.  What is checked instead is the part that must never be wrong: the
build descriptors, the per-user installer settings, the manifest the release
note is written from, and the refusal to call an unsigned artifact signed.
"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import MappingProxyType
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'packaging'))

import release_manifest
import verify_release
from proxy_workbench.desktop import host as desktop
from tests.desktop.test_build_portable import pack
from tests.project.test_package_files import SPECS, packed_by


def workspace():
    return Path(tempfile.mkdtemp(prefix='pw-pack-'))


def done(returncode=0, stdout='', stderr=''):
    return mock.Mock(returncode=returncode, stdout=stdout, stderr=stderr)


def unsigned_runner(command):
    return done(returncode=1)


def manifest_for(path, **extra):
    payload = dict(version='2.2.1', url='https://example.invalid/x',
                   sha256=desktop.sha256_file(path), size=path.stat().st_size)
    payload.update(extra)
    return payload


def pascal(script, name, registry):
    """One procedure of the installer as a Python function over a small registry."""
    body = re.search(rf'^(?:function|procedure) {name}\(Param: string\).*?^begin\n(.*?)^end;', script, re.M | re.S)[1]
    place = r"HKEY_CURRENT_USER, 'Environment', 'Path'"
    lines = [f'def {name}(Param):', '  Result = None']
    for line in body.splitlines():
        indent, code = re.fullmatch(r'( *)(.*?);?', line).groups()
        code = re.sub(rf'not RegQueryStringValue\({place}, (\w+)\)', r"(\1 := registry.get('Path')) is None", code)
        code = re.sub(rf'^RegWriteExpandStringValue\({place}, (\w+)\)$', r"registry['Path'] = \1", code)
        code = re.sub(rf'^RegDeleteValue\({place}\)$', "del registry['Path']", code)
        code = re.sub(r'^Delete\((\w+), 1, 1\)$', r'\1 = \1[1:]', code)
        code = {'repeat': 'while True:', 'else': 'else:', 'exit': 'return Result'}.get(code, code)
        if code in ('begin', 'end'):
            continue  # the indentation of the file says the same
        if found := re.fullmatch(r'if (.*) then', code):
            code = f"if {found[1].replace(' = ', ' == ')}:"
        elif found := re.fullmatch(r'until (.*)', code):
            code = f"  if {found[1].replace(' = ', ' == ')}: break"
        elif found := re.fullmatch(r'(\w+) := (.*)', code):
            code = f"{found[1]} = {found[2].replace(' = ', ' == ')}"
        lines.append(indent + code)
    lines.append('  return Result')
    scope = dict(registry=registry, Uppercase=str.upper, Length=len, Pos=lambda part, text: text.find(part) + 1,
                 Copy=lambda text, start, count: text[start - 1:start - 1 + max(count, 0)])
    exec('\n'.join(lines), scope)
    return scope[name]


class BuildDescriptorTests(unittest.TestCase):
    """F23: a windowed GUI, a separate CLI, and a per-user installer."""

    def spec(self, name):
        return (ROOT / 'packaging' / name).read_text(encoding='utf-8')

    def test_the_windows_gui_build_has_no_console(self):
        self.assertIn('console=False', self.spec('proxy-workbench-windows-gui.spec'))

    def test_the_windows_cli_build_has_a_console(self):
        self.assertIn('console=True', self.spec('proxy-workbench-windows-cli.spec'))

    def test_the_gui_and_cli_builds_have_different_names(self):
        self.assertIn("name='proxy-workbench-gui'", self.spec('proxy-workbench-windows-gui.spec'))
        self.assertIn("name='proxy-workbench-cli'", self.spec('proxy-workbench-windows-cli.spec'))

    def test_both_windows_builds_use_the_same_gui_entry_point_as_the_wheel(self):
        # The browser path has to keep working, so the windowed build must run
        # the real GUI entry point rather than a second front end.
        self.assertIn('desktop_launcher.py', self.spec('proxy-workbench-windows-gui.spec'))
        self.assertIn('cli_launcher.py', self.spec('proxy-workbench-windows-cli.spec'))

    def test_every_spec_copies_the_interface_and_the_source_list(self):
        for name in SPECS:
            packed = packed_by(name)
            for resource in ('ui/index.html', 'ui/app.js', 'ui/i18n/uk.js', 'sources.json', 'source-catalog.json',
                             'openapi.json'):
                self.assertEqual(packed[f'proxy_workbench/{resource}'], ROOT / 'proxy_workbench' / resource, name)

    def test_the_macos_bundle_declares_the_version_it_reads_from_the_package(self):
        text = self.spec('proxy-workbench-macos.spec')
        self.assertIn('PRODUCT_VERSION', text)
        self.assertIn("bundle_identifier='org.proxyworkbench.app'", text)

    def test_the_macos_build_is_onedir_not_onefile(self):
        # PyInstaller 6.22 reports that onefile combined with a .app bundle
        # clashes with macOS security and becomes an error in v7.
        text = self.spec('proxy-workbench-macos.spec')
        self.assertIn('COLLECT(', text)
        self.assertIn('exclude_binaries=True', text)

    def test_the_installer_is_per_user_and_never_elevates(self):
        text = self.spec('windows-installer.iss')
        self.assertIn('PrivilegesRequired=lowest', text)
        self.assertIn('DefaultDirName={localappdata}\\Programs', text)
        self.assertNotIn('PrivilegesRequired=admin', text)

    def test_the_installer_refuses_to_build_without_a_version(self):
        self.assertIn('#error ProductVersion is required', self.spec('windows-installer.iss'))

    def test_command_line_shortcuts_open_the_console_cli(self):
        # The GUI executable is windowed: "--help" on it prints nowhere.  A
        # command line shortcut has to run the console binary in a console
        # that stays open.
        lines = [line for line in self.spec('windows-installer.iss').splitlines()
                 if line.startswith('Name:') and 'Filename:' in line and 'command line' in line.lower()]
        self.assertEqual(len(lines), 2, lines)
        for line in lines:
            self.assertIn('Filename: "{cmd}"', line)
            self.assertIn('/k ', line)
            self.assertIn('{#AppCliExeName}', line)
            self.assertNotIn('{#AppExeName}', line)

    def test_the_installed_application_can_be_quit_without_the_task_manager(self):
        # No menu bar on Windows and no console on the GUI build: the Start
        # menu and the uninstaller use the host's --quit command instead.
        text = self.spec('windows-installer.iss')
        self.assertIn('Filename: "{app}\\{#AppExeName}"; Parameters: "--quit"', text)
        uninstall = text.split('[UninstallRun]', 1)[1].split('\n[', 1)[0]
        self.assertIn('Parameters: "--quit --uninstall"', uninstall)
        self.assertIn('RunOnceId:', uninstall)
        from proxy_workbench import __main__ as entry
        self.assertEqual(entry.resolve(['--quit'])[0], 'desktop')

    def test_the_uninstaller_gives_the_system_proxy_back_after_a_power_cut(self):
        uninstall = self.spec('windows-installer.iss').split('[UninstallRun]', 1)[1].split('\n[', 1)[0]
        steps = [line for line in uninstall.splitlines() if line.startswith('Filename:')]
        self.assertEqual(len(steps), 2, steps)
        self.assertIn('Parameters: "--quit --uninstall"', steps[0])         # A running program gives them back itself.
        self.assertIn('Filename: "{app}\\{#AppCliExeName}"; Parameters: "unblock undo --yes"', steps[1])
        self.assertIn('runhidden waituntilterminated', steps[1])
        self.assertEqual(len({line.split('RunOnceId:')[1] for line in steps}), 2)
        from proxy_workbench.unblock.terminal import cli
        wishes = []
        with mock.patch.dict(cli._COMMANDS, undo=lambda args: wishes.append((args.everything, args.yes))):
            for line in ('undo --yes', 'undo --everything --yes'):
                self.assertEqual(cli.main(line.split()), 0)
        self.assertEqual(wishes, [(False, True), (True, True)])

    def test_the_uninstaller_deletes_the_data_only_after_a_yes(self):
        script = self.spec('windows-installer.iss')
        code = script.split('procedure PutBack;', 1)[1].split('\nend;', 1)[0]
        ask, everything = code.index('MB_YESNO or MB_DEFBUTTON2) = IDYES then'), code.index("'unblock undo --everything --yes'")
        self.assertLess(code.index('if not UninstallSilent then'), ask)     # A silent removal is never a yes.
        self.assertLess(ask, everything)
        self.assertEqual(script.count('--everything'), 1)
        self.assertLess(code.index("'--quit --uninstall'"), code.index('{#AppCliExeName}'))
        self.assertTrue(script.isascii())

    def test_the_uninstaller_takes_only_its_own_entry_out_of_path(self):
        # The two procedures run as Python, because a build machine without Windows has no
        # Pascal Script. packaging/native_checks/windows_setup.py runs the real setup.
        script = self.spec('windows-installer.iss')
        self.assertIn('  if CurUninstallStep = usUninstall then\n'
                      "    RemoveFromPath(ExpandConstant('{app}'));\n", script)
        app = 'C:\\Users\\Имя\\Programs\\Proxy Workbench'
        for path in (None, 'C:\\Tools', '%USERPROFILE%\\bin;C:\\Tools', 'C:\\Tools;', ';;C:\\Tools;;', app + '\\bin',
                     'D:' + app[2:], app + ' 2;' + app + '\\'):
            with self.subTest(path=path):
                registry = {} if path is None else {'Path': path}
                before = dict(registry)
                self.assertTrue(pascal(script, 'NeedsAddPath', registry)(app))
                registry['Path'] = registry.get('Path', '') + ';' + app  # what [Registry] writes
                self.assertFalse(pascal(script, 'NeedsAddPath', registry)(app.upper().replace('ИМЯ', 'Имя')))
                pascal(script, 'RemoveFromPath', registry)(app)
                self.assertEqual(registry, before)
                # A user who did not select the task gets no write at all, not even of the same text.
                pascal(script, 'RemoveFromPath', MappingProxyType(registry))(app)
        # Another program can add its own entry after ours, and the case can change.
        registry = {'Path': f'A;{app.lower()};;B;'}
        pascal(script, 'RemoveFromPath', registry)(app)
        self.assertEqual(registry, {'Path': 'A;;B;'})

    def test_an_installer_that_edits_path_announces_the_change(self):
        text = self.spec('windows-installer.iss')
        self.assertIn('ValueName: "Path"', text)
        self.assertIn('ChangesEnvironment=yes', text)


class ManifestTests(unittest.TestCase):
    def test_an_artifact_entry_records_size_digest_and_signature_state(self):
        path = workspace() / 'proxy-workbench-2.2.1-macos-arm64.dmg'
        path.write_bytes(b'disk image')
        entry = release_manifest.artifact_entry(path, platform='linux')
        self.assertEqual(entry['name'], path.name)
        self.assertEqual(entry['kind'], 'macos-dmg')
        self.assertEqual(entry['sha256'], desktop.sha256_file(path))
        self.assertFalse(entry['signature']['signed'])

    def test_a_directory_is_refused_because_it_has_no_single_digest(self):
        with self.assertRaises(release_manifest.ProvenanceError):
            release_manifest.artifact_entry(workspace(), platform='linux')

    def test_a_manifest_never_records_a_signature_nobody_verified(self):
        path = workspace() / 'app.zip'
        path.write_bytes(b'zip')
        entry = release_manifest.artifact_entry(path, platform='linux')
        self.assertFalse(entry['signature']['signed'])

    def test_a_signer_must_match_the_verified_publisher_exactly(self):
        path = workspace() / 'app.dmg'
        path.write_bytes(b'dmg')
        identity = 'Developer ID Application: Proxy Workbench (T)'
        options = dict(version='2.2.1', platform='darwin', finder=lambda name: name,
                       runner=lambda command: done(stderr=f'Authority={identity}\n'))
        for claimed in ('Proxy Workbench', 'Developer ID Application: Someone Else (T)'):
            with self.assertRaises(release_manifest.ProvenanceError):
                release_manifest.build_manifest([path], signed_by=claimed, **options)
        manifest = release_manifest.build_manifest([path], signed_by=identity, **options)
        self.assertEqual(manifest['version'], '2.2.1')
        with self.assertRaises(release_manifest.ProvenanceError):
            release_manifest.build_manifest(manifest['artifacts'], **options)
        with self.assertRaises(release_manifest.ProvenanceError):
            release_manifest.build_manifest([path], version='2.2.1', platform='linux', signed_by=identity)

    def test_a_written_manifest_round_trips(self):
        path = workspace() / 'app.dmg'
        path.write_bytes(b'dmg')
        manifest = release_manifest.build_manifest([path], version='2.2.1', platform='linux')
        written = release_manifest.write_manifest(workspace() / 'manifest.json', manifest)
        self.assertEqual(release_manifest.read_manifest(written)['artifacts'][0]['name'], 'app.dmg')


class VerifyReleaseTests(unittest.TestCase):
    def setUp(self):
        self.dir = workspace()
        self.artifact = self.dir / 'proxy-workbench-2.2.1-macos-arm64.dmg'
        self.artifact.write_bytes(b'disk image')
        self.manifest = release_manifest.build_manifest([self.artifact], version='2.2.1', platform='linux')
        self.manifest['artifacts'][0]['name'] = self.artifact.name

    def test_an_untouched_artifact_verifies(self):
        report = verify_release.verify_manifest(self.manifest, self.dir, platform='linux')
        self.assertTrue(report['ok'], report['results'])

    def test_a_changed_artifact_fails(self):
        self.artifact.write_bytes(b'disk image, edited')
        report = verify_release.verify_manifest(self.manifest, self.dir, platform='linux')
        self.assertFalse(report['ok'])
        self.assertIn('checksum', report['results'][0]['problem'])

    def test_a_missing_artifact_fails(self):
        self.artifact.unlink()
        report = verify_release.verify_manifest(self.manifest, self.dir, platform='linux')
        self.assertFalse(report['ok'])

    def test_a_manifest_claiming_a_signature_local_tools_cannot_confirm_fails(self):
        self.manifest['artifacts'][0]['signature'] = dict(signed=True, authority='Somebody (T)',
                                                          kind='codesign', reason='claimed')
        report = verify_release.verify_manifest(self.manifest, self.dir, platform='linux',
                                                runner=unsigned_runner)
        self.assertFalse(report['ok'])
        self.assertIn('signature', report['results'][0]['problem'])

    def test_a_signed_file_the_manifest_calls_unsigned_fails(self):
        self.manifest['artifacts'][0]['signature'] = dict(signed=False, kind='unsigned', reason='none')
        report = verify_release.verify_manifest(
            self.manifest, self.dir, platform='darwin', finder=lambda name: f'/usr/bin/{name}',
            runner=lambda command: done(stderr='Authority=Developer ID Application: E (T)\n'))
        self.assertFalse(report['ok'])
        self.assertIn('signed', report['results'][0]['problem'])

    def test_an_adhoc_build_is_recorded_as_unsigned(self):
        # This is the exact state a PyInstaller build lands in with no identity:
        # codesign --verify passes on it, so a naive check would record it as
        # signed and a release note would call a plain build signed.
        adhoc = lambda command: done(stderr='CodeDirectory flags=0x2(adhoc)\nSignature=adhoc\n')
        entry = release_manifest.artifact_entry(self.artifact, platform='darwin', runner=adhoc,
                                                finder=lambda name: f'/usr/bin/{name}')
        self.assertFalse(entry['signature']['signed'])
        self.assertEqual(entry['signature']['kind'], 'adhoc')
        manifest = release_manifest.build_manifest(
            [self.artifact], version='2.2.1', platform='darwin', runner=adhoc, finder=lambda name: f'/usr/bin/{name}')
        self.assertFalse(manifest['artifacts'][0]['signature']['signed'])


class BuildScriptTests(unittest.TestCase):
    def test_delivery_wait_retries_a_connection_reset_after_address_publication(self):
        import httpx
        import verify_delivery

        process = mock.Mock()
        process.poll.return_value = None
        url = 'http://127.0.0.1:12345/'
        ready = httpx.Response(200, text='GUI', request=httpx.Request('GET', url))
        with tempfile.TemporaryDirectory() as temporary:
            address = Path(temporary) / 'gui-address.json'
            address.write_text('{"port":12345}', encoding='utf-8')
            with mock.patch.object(httpx, 'get', side_effect=[httpx.ReadError('connection reset'), ready]) as get:
                self.assertEqual(verify_delivery.wait_for_gui_page(address, process, 5), (12345, 'GUI'))
        self.assertEqual(get.call_count, 2)
        self.assertTrue(all(call.args == (url,) and call.kwargs['trust_env'] is False for call in get.call_args_list))

    def test_delivery_wait_surfaces_http_failures_and_process_exit(self):
        import httpx
        import verify_delivery

        process = mock.Mock()
        process.poll.return_value = None
        url = 'http://127.0.0.1:12345/'
        failed = httpx.Response(500, request=httpx.Request('GET', url))
        with tempfile.TemporaryDirectory() as temporary:
            address = Path(temporary) / 'gui-address.json'
            address.write_text('{"port":12345}', encoding='utf-8')
            with mock.patch.object(httpx, 'get', return_value=failed) as get:
                with self.assertRaisesRegex(verify_delivery.CheckError, 'HTTP 500'):
                    verify_delivery.wait_for_gui_page(address, process, 5)
                get.assert_called_once()
            process.poll.side_effect = [None, 17]
            process.returncode = 17
            with mock.patch.object(httpx, 'get', side_effect=httpx.ReadError('connection reset')) as get:
                with self.assertRaisesRegex(verify_delivery.CheckError, 'exited with code 17'):
                    verify_delivery.wait_for_gui_page(address, process, 5)
                get.assert_called_once()

    def test_delivery_wait_ignores_the_previous_launch_port(self):
        import httpx
        import verify_delivery

        process = mock.Mock()
        process.poll.return_value = None
        url = 'http://127.0.0.1:12346/'
        ready = httpx.Response(200, text='GUI', request=httpx.Request('GET', url))
        with tempfile.TemporaryDirectory() as temporary:
            address = Path(temporary) / 'gui-address.json'
            address.write_text('{"port":12345}', encoding='utf-8')
            previous = verify_delivery._marker_version(address)
            replacement = address.with_suffix('.tmp')
            replacement.write_text('{"port":12346}', encoding='utf-8')
            with mock.patch.object(verify_delivery.time, 'sleep', side_effect=lambda delay: replacement.replace(address)), \
                    mock.patch.object(httpx, 'get', return_value=ready) as get:
                result = verify_delivery.wait_for_gui_page(address, process, 5, previous_marker=previous)
            self.assertEqual(result, (12346, 'GUI'))
        get.assert_called_once()
        self.assertEqual(get.call_args.args, (url,))

    def test_windows_installer_receives_absolute_source_and_output_paths(self):
        import build_windows
        with tempfile.TemporaryDirectory(prefix='pw-installer-') as temporary:
            root = Path(temporary).resolve()
            relative = Path('dist with spaces')
            expected = relative.resolve() / 'proxy-workbench-2.3.0-windows-x64-setup.exe'
            def compile_installer(command):
                values = dict(value[2:].split('=', 1) for value in command if str(value).startswith('/D'))
                self.assertEqual(Path(values['SourceDir']), relative.resolve())
                self.assertEqual(Path(values['OutDir']), relative.resolve())
            with mock.patch.object(build_windows, 'run', side_effect=compile_installer), \
                    mock.patch.object(Path, 'is_file', return_value=True):
                result, reason = build_windows.build_installer(root, relative, '2.3.0', compiler='iscc-fixture')
            self.assertEqual(result, expected)
            self.assertIsNone(reason)

    def test_the_macos_build_refuses_to_claim_an_unavailable_signature(self):
        import build_macos
        with mock.patch.object(desktop, 'signing_status',
                               return_value=desktop.SigningStatus('darwin', 'codesign', False,
                                                                 reason='no identity here')):
            with mock.patch.dict('os.environ', {}, clear=False):
                with mock.patch('builtins.print'):
                    code = build_macos.main(['--sign', '--dist', str(workspace())])
        self.assertEqual(code, 3)

    def test_the_windows_build_refuses_to_sign_without_a_thumbprint(self):
        import build_windows
        with mock.patch.object(desktop, 'signing_status',
                               return_value=desktop.SigningStatus('win32', 'signtool', True,
                                                                 reason='tool present')), \
                mock.patch.dict('os.environ', {build_windows.THUMBPRINT_ENV: ''}, clear=False), \
                mock.patch('builtins.print'):
            code = build_windows.main(['--sign', '--dist', str(workspace())])
        self.assertEqual(code, 3)

    def test_explicit_windows_signing_also_covers_the_installer_and_rechecks_it(self):
        import build_windows as build
        home = self.enterContext(tempfile.TemporaryDirectory())
        gui, cli, portable, setup = [Path(home) / name for name in ('gui.exe', 'cli.exe', 'app.zip', 'setup.exe')]
        for path in (gui, cli, portable, setup):
            path.write_bytes(b'fixture')
        self.enterContext(mock.patch.dict('os.environ', {build.THUMBPRINT_ENV: 'fixture'}))
        self.enterContext(mock.patch('builtins.print'))
        self.enterContext(mock.patch.object(desktop, 'signing_status',
                                           return_value=desktop.SigningStatus('win32', 'signtool', True)))
        self.enterContext(mock.patch.object(build, 'require_windows'))
        self.enterContext(mock.patch.object(build, 'build_executable', side_effect=[gui, cli]))
        self.enterContext(mock.patch.object(build, 'check_subsystems', return_value={}))
        self.enterContext(mock.patch.object(build, 'make_portable_zip', return_value=portable))
        self.enterContext(mock.patch.object(build.pack_core, 'pack', side_effect=pack))
        self.enterContext(mock.patch.object(build, 'build_installer', return_value=(setup, None)))
        signed = desktop.SignatureInfo(True, kind='authenticode')
        sign = self.enterContext(mock.patch.object(build, 'sign', return_value=signed))
        self.enterContext(mock.patch.object(desktop, 'signature_of', side_effect=[
            signed, signed, desktop.SignatureInfo(False), desktop.SignatureInfo(False)]))
        self.assertEqual(build.main(['--dist', home, '--no-verify', '--installer', '--sign']), 2)
        self.assertEqual([call.args[1] for call in sign.call_args_list], [gui, cli, setup])
        self.assertFalse(list(Path(home).glob('*.manifest.json')))

    def test_a_build_script_never_creates_a_credential(self):
        for name in ('build_macos.py', 'build_windows.py'):
            text = (ROOT / 'packaging' / name).read_text(encoding='utf-8')
            for forbidden in ('create-keypair', 'certutil -addstore', 'New-SelfSignedCertificate',
                              'openssl req', 'generate-private-key'):
                self.assertNotIn(forbidden, text, name)

    def test_no_packaging_file_contains_a_credential(self):
        for path in sorted((ROOT / 'packaging').glob('*')):
            if path.is_dir() or path.suffix == '.pyc':
                continue
            text = path.read_text(encoding='utf-8', errors='replace')
            for marker in ('BEGIN PRIVATE KEY', 'BEGIN RSA PRIVATE KEY', 'p@ssw0rd', 'password='):
                self.assertNotIn(marker, text, path.name)


if __name__ == '__main__':
    unittest.main()
