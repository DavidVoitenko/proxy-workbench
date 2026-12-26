"""Windows delivery gate with synthetic PE files and mocked native processes."""
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.desktop.test_build_portable import COMPONENT, component, pe, sha
from tests.project.test_ci_gate148 import CI, GATE, JOBS, NIGHTLY, WINDOWS

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import ci_windows as ci
    from build_windows import make_portable_zip
    from package_managers import PackageManagerError

STAMP = 'a' * 40 + '/123/portable-kit,portable-zip,installed'


class GateTests(unittest.TestCase):
    def test_delivery_is_a_required_output_of_the_same_windows_job(self):
        self.assertIn('check-delivery: true', JOBS['windows-artifact'])
        self.assertIn('value: ${{ jobs.windows-artifact.outputs.launches }}', WINDOWS)
        self.assertIn('launches: ${{ steps.delivery.outputs.launches }}', WINDOWS)
        self.assertIn('if: inputs.check-delivery\n        id: delivery\n'
                      '        run: python packaging/ci_windows.py dist', WINDOWS)
        self.assertLess(WINDOWS.index('python packaging/verify_release.py'), WINDOWS.index('id: delivery'))
        self.assertIn('LAUNCHES: ${{ needs.windows-artifact.outputs.launches }}', GATE)

    def test_a_running_main_check_never_loses_its_windows_job(self):
        # windows.yml has a group of its own even when CI calls it. Runs of one
        # branch must therefore wait for each other in CI as well.
        cancel = "  cancel-in-progress: ${{ github.event_name == 'pull_request' }}\n"
        self.assertIn('\nconcurrency:\n  group: ci-${{ github.ref }}\n' + cancel, CI)
        self.assertNotIn('windows.yml', NIGHTLY)
        slot, = re.findall(r'^concurrency:\n  group: windows-\$\{\{ (.+) \}\}\n' + re.escape(cancel), WINDOWS, re.M)

        def group(event, run, ref='refs/heads/main'):
            scope = {'github.event_name': event, 'github.run_id': run, 'github.ref': ref}
            code = re.sub(r'github\.\w+', lambda name: repr(scope[name[0]]), slot)
            return eval(code.replace('&&', 'and').replace('||', 'or'))

        # GitHub also drops the older of two waiting runs, so a manual run needs its own group.
        manual = {group('workflow_dispatch', run) for run in ('7', '8')}
        self.assertEqual(len(manual | {group('push', '9')}), 3)
        # A newer commit still replaces the build of the same PR.
        self.assertEqual(*(group('pull_request', run, 'refs/pull/5/merge') for run in ('1', '2')))

    def test_only_a_docs_run_may_finish_without_windows_launches(self):
        self.assertIn("    needs: classify\n    if: needs.classify.outputs.scope == 'full'\n", JOBS['windows-artifact'])
        self.assertIn("      - name: Require Windows launches from this run\n"
                      "        if: needs.classify.outputs.scope == 'full'\n", GATE)
        self.assertLess(GATE.index('Require every CI result'), GATE.index('Require Windows launches from this run'))

    def test_isolated_inno_uses_the_same_files_without_registration_or_shortcuts(self):
        script = ci.ISS_PATH.read_text(encoding='utf-8')
        common = re.sub(r'#ifndef CiFilesOnly\n.*?#endif', '', script, flags=re.S)
        isolated = re.sub(r'#ifdef CiFilesOnly\n(.*?)#else.*?#endif', r'\1', common, flags=re.S)
        for option in ('PrivilegesRequired=lowest', 'Uninstallable=no', 'CreateUninstallRegKey=no',
                       'CloseApplications=no', 'RestartApplications=no', 'UsePreviousAppDir=no'):
            self.assertIn(option, isolated)
        for side_effect in ('[Tasks]', '[Icons]', '[Registry]', '[Run]', '[UninstallRun]', '[Code]',
                            'ChangesEnvironment=yes'):
            self.assertIn(side_effect, script)
            self.assertNotIn(side_effect, isolated)
        sources = re.findall(r'^Source: .+$', script, re.M)
        self.assertEqual(len(sources), 4)
        self.assertIn('Source: "{#SourceDir}\\core\\mihomo-*"; DestDir: "{app}"; Flags: ignoreversion', sources)
        self.assertIn('Type: files; Name: "{app}\\mihomo-*"', isolated)
        self.assertEqual(sources, re.findall(r'^Source: .+$', isolated, re.M))

    @unittest.skipIf(os.name == 'nt', 'PR ready runs in bash on Ubuntu')
    def test_exact_commit_run_and_launch_list(self):
        step = GATE.split('Require Windows launches from this run', 1)[1]
        script = step.split('run: |', 1)[1].split('      - name:', 1)[0]
        for marker in (STAMP, '', 'success', STAMP[:-1], STAMP + '\ntoo much', STAMP.replace('123', '1'),
                       STAMP.replace('a', 'f', 1), STAMP.replace('portable-kit,', ''),
                       STAMP.replace('installed', 'portable-zip')):
            with self.subTest(marker=marker):
                result = subprocess.run(['bash', '-ec', script], timeout=10,
                                        env=dict(os.environ, GITHUB_SHA='a' * 40, GITHUB_RUN_ID='123',
                                                 LAUNCHES=marker))
                self.assertEqual(result.returncode == 0, marker == STAMP)


class WindowsDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.dist = self.work / 'dist'
        self.dist.mkdir()
        self.output = self.work / 'marker'
        self.enterContext(patch.dict(os.environ, GITHUB_OUTPUT=str(self.output), GITHUB_SHA='a' * 40,
                                     GITHUB_RUN_ID='123', PROXY_WORKBENCH_DATA='real profile',
                                     PROXY_WORKBENCH_PORTABLE='1', PROXY_WORKBENCH_PREVIOUS_DATA='old profile'))
        self.enterContext(patch.object(sys, 'argv', ['ci_windows.py', str(self.dist)]))
        self.enterContext(patch.object(ci, 'require_windows'))
        self.enterContext(patch.object(ci.desktop, 'signature_of', return_value=ci.desktop.SignatureInfo(False)))
        self.enterContext(patch.object(ci, 'iscc_path', return_value='iscc-fixture'))
        self.commands = self.enterContext(patch.object(ci.subprocess, 'run', side_effect=self.inno))
        self.cli = self.enterContext(patch.object(ci.subprocess, 'check_output', side_effect=self.command))
        self.gui = self.enterContext(patch.object(ci.subprocess, 'Popen'))
        self.process = self.gui.return_value.__enter__.return_value
        self.process.poll.return_value = None
        self.process.wait.return_value = 0
        self.stop = self.enterContext(patch.object(ci, 'stop'))
        self.page = self.enterContext(patch.object(ci, 'wait_for_gui_page', return_value=(1111, 'page')))
        self.catalog = self.enterContext(patch.object(ci, 'verify_service_catalog', return_value={'sets': 1}))
        self.packed = self.enterContext(patch.object(ci, 'verify_component', return_value={'installed': True}))
        self.enterContext(patch.dict(os.environ, SystemRoot=str(self.work / 'Windows')))
        component(self, self.dist)
        self.rules, self.open_firewall = [], False
        self.programs = [self.dist / name for name in ci.kit.SUBSYSTEMS]
        for program, kind in zip(self.programs, (2, 3)):
            program.write_bytes(pe(kind))
        stem = f'{ci.kit.PRODUCT}-{ci.PRODUCT_VERSION}-windows-x64'
        self.setup = self.dist / f'{stem}-setup.exe'
        self.setup.write_bytes(pe(2, filler=b'normal setup, never executed'))
        self.archive = make_portable_zip(self.dist, ci.PRODUCT_VERSION, executables=self.programs,
                                         component=sorted((self.dist / 'core').iterdir()))
        (self.dist / ci.kit.PORTABLE_README).write_text('note', encoding='utf-8')
        entries = [dict(name=path.name, bytes=path.stat().st_size, sha256=sha(path.read_bytes()),
                        kind='windows-portable' if path == self.archive else 'windows-executable',
                        signature=dict(signed=False))
                   for path in [*self.programs, self.setup, self.archive]]
        self.manifest = self.dist / f'{stem}.manifest.json'
        self.info = dict(schema=1, product=ci.kit.PRODUCT, version=ci.PRODUCT_VERSION,
                         verified=dict(launched=True), installer=dict(built=True, per_user=True),
                         artifacts=entries, subsystems=ci.kit.SUBSYSTEMS)
        self.manifest.write_text(json.dumps(self.info), encoding='utf-8')
        self.status = dict(ok=True, url='http://127.0.0.1:1111/')
        self.doctor = dict(ok=True, internet_checked=False, checks=[dict(name='resources', ok=True, detail='frozen')])
        self.bad_install = self.bad_paths = self.bad_profile = False
        self.enterContext(patch.object(ci.locale, 'getencoding', return_value='cp1252'))

    def inno(self, args, *, timeout, check=False, cwd=None, env=None, capture_output=False, text=False):
        if Path(args[0]).name == 'netsh.exe':
            self.assertTrue(check)
            if 'add' in args:
                self.assertIn('action=block', args)
                self.rules.append(Path(args[-1].removeprefix('program=')))
            else:
                self.rules.clear()
            return None
        if args[1:] == ['-v']:
            return subprocess.CompletedProcess(args, 0, 'Mihomo Meta v1.0.0 windows amd64\n')
        if args[1] == 'vpn':
            self.assertIn(args[0], self.rules)
            packed = set(COMPONENT) <= {path.name for path in args[0].parent.iterdir()}
            if packed or self.open_firewall:
                program = Path(args[3]) / 'vpn-core' / 'mihomo-windows-amd64-v1.0.0.exe'
                program.parent.mkdir(parents=True)
                program.write_bytes(b'core')
            code = 'ok' if packed or self.open_firewall else 'download_failed'
            return subprocess.CompletedProcess(args, 0, json.dumps(dict(code=code, version='v1.0.0')).encode())
        self.assertTrue(check)
        self.assertNotIn('GITHUB_OUTPUT', env)
        if args[0] == 'iscc-fixture':
            self.assertIn('/DCiFilesOnly=1', args)
            self.assertIn('/Fci-files-only', args)
            self.assertIn(f'/DSourceDir={self.dist}', args)
            self.assertIn(f'/DOutDir={cwd}', args)
            self.assertEqual(args[-1], ci.ISS_PATH)
            (cwd / 'ci-files-only.exe').write_bytes(b'temporary setup')
            return
        self.assertEqual(args[0], cwd / 'ci-files-only.exe')
        self.assertNotEqual(args[0], self.setup)
        self.assertIn('/NORESTART', args)
        self.assertIn('/NOCLOSEAPPLICATIONS', args)
        target = Path(args[-1].removeprefix('/DIR='))
        self.assertEqual(target.parent, cwd.parent)
        target.mkdir()
        for name in ci.kit.LEGACY_MEMBERS:
            shutil.copy(self.dist / name, target / name)
        shutil.copytree(self.dist / 'core', target, dirs_exist_ok=True)
        if self.bad_install:
            (target / ci.kit.GUI_EXE).write_bytes(pe(2, filler=b'changed'))

    def command(self, args, *, env, cwd, timeout):
        cli = args[0]
        self.assertEqual(cli.name, ci.kit.CLI_EXE)
        self.assertNotEqual(cli.parent, self.dist)
        self.assertTrue(cli.is_file())
        self.assertEqual(str(cwd), env['HOME'])
        for key in ('LOCALAPPDATA', 'APPDATA', 'TEMP', 'USERPROFILE'):
            self.assertTrue(Path(env[key]).is_relative_to(cwd))
        for key in ('PROXY_WORKBENCH_DATA', 'PROXY_WORKBENCH_PREVIOUS_DATA', 'PROXY_WORKBENCH_PORTABLE',
                    'GITHUB_OUTPUT', 'PYTHONPATH'):
            self.assertNotIn(key, env)
        if args[1] == '--print-paths':
            layout = ci.desktop.resolve_layout(executable=cli, platform='win32', frozen_=True, environ=env)
            for folder in (layout.data, layout.cache, layout.logs):
                folder.mkdir(parents=True, exist_ok=True)
            if self.bad_profile:
                (cwd / 'Local' / ci.kit.PRODUCT).mkdir(parents=True, exist_ok=True)
            return json.dumps(dict(executable=str(self.dist / cli.name if self.bad_paths else cli),
                                   frozen=True, writable=True, layout=layout.as_dict()))
        if args[1] == 'doctor':
            self.assertNotIn('--check-internet', args)
            return json.dumps(self.doctor)
        if args[1] == '--status':
            return json.dumps(dict(self.status, badge='—'), ensure_ascii=False).encode('cp1252')
        self.assertEqual(args[1], '--quit')
        return b''

    def test_native_commands_use_each_delivery_and_report_after_cleanup(self):
        ci.main()
        self.assertEqual(self.output.read_text().splitlines(), ['launches=' + STAMP])
        self.assertEqual(len([call for call in self.commands.call_args_list if 'cwd' in call.kwargs
                              and call.args[0][1] != 'vpn']), 2)
        self.assertEqual(self.packed.call_count, 3)
        self.assertEqual(self.rules, [], 'the firewall rules went away')
        self.assertEqual(self.cli.call_count, 12)
        self.assertEqual(self.gui.call_count, 3)
        self.assertEqual(self.catalog.call_count, 3)
        self.assertEqual(self.stop.call_count, 3)
        for index, name in enumerate(('portable-kit', 'portable-zip', 'installed')):
            call = self.gui.call_args_list[index]
            gui, *flags = call.args[0]
            self.assertEqual(gui.name, ci.kit.GUI_EXE)
            self.assertEqual(gui.parent.name, f'{name} Desktop')
            self.assertFalse(gui.exists())
            self.assertIn('--no-gateway', flags)
            self.assertIn('--no-browser', flags)
            self.assertNotIn('--data', flags)
            data = gui.parent / 'data' if not index else call.kwargs['cwd'] / 'Local' / ci.kit.PRODUCT
            self.assertEqual(self.page.call_args_list[index].args[0], data / 'gui-address.json')

    def test_an_open_firewall_proves_nothing(self):
        self.open_firewall = True
        with self.assertRaisesRegex(ci.CheckError, 'expected download_failed'):
            ci.main()
        self.assertFalse(self.output.exists())

    def test_partial_firewall_setup_is_cleaned_up(self):
        error = subprocess.CalledProcessError(1, 'netsh.exe')
        self.commands.side_effect = [None, error, None]
        with self.assertRaises(subprocess.CalledProcessError), ci.offline(self.dist):
            self.fail('Both programs must be isolated before they run')
        first, second, cleanup = [call.args[0] for call in self.commands.call_args_list]
        self.assertIn('delete', cleanup)
        self.assertIn(cleanup[-1], first)
        self.assertIn(cleanup[-1], second)

    def test_rejects_unverified_build_before_launch(self):
        for key, wrong in [('verified', dict(launched='true')), ('installer', dict(built=True, per_user=1)),
                           ('artifacts', self.info['artifacts'][:-1])]:
            self.manifest.write_text(json.dumps({**self.info, key: wrong}), encoding='utf-8')
            with self.assertRaises((ci.CheckError, ci.kit.PortableError, PackageManagerError)):
                ci.main()
        self.gui.assert_not_called()
        self.commands.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_tampered_archived_or_installed_program_never_launches(self):
        self.bad_install = True
        with self.assertRaisesRegex(ci.CheckError, 'differs'):
            ci.main()
        self.assertEqual(self.gui.call_count, 2)
        self.assertFalse(self.output.exists())
        self.archive.write_bytes(b'changed')
        with self.assertRaisesRegex(PackageManagerError, 'portable.zip'):
            ci.main()
        self.assertEqual(self.gui.call_count, 2)
        self.assertFalse(self.output.exists())

    def test_portable_write_to_the_temporary_user_profile_is_rejected(self):
        self.bad_profile = True
        with self.assertRaisesRegex(ci.CheckError, 'per-user profile'):
            ci.main()
        self.assertFalse(self.output.exists())

    def test_false_success_and_abnormal_exit_have_no_completion_marker(self):
        self.bad_paths = True
        with self.assertRaisesRegex(ci.CheckError, 'profile'):
            ci.main()
        self.bad_paths = False
        self.doctor['internet_checked'] = True
        with self.assertRaisesRegex(ci.CheckError, 'doctor'):
            ci.main()
        self.doctor['internet_checked'] = False
        self.status['ok'] = 1
        with self.assertRaisesRegex(ci.CheckError, 'reach'):
            ci.main()
        self.status['ok'] = True
        self.process.wait.return_value = 2
        with self.assertRaisesRegex(ci.CheckError, 'exit'):
            ci.main()
        self.assertEqual(self.stop.call_count, 2)
        self.assertFalse(self.output.exists())
