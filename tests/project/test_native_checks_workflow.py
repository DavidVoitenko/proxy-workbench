"""The workflow that runs packaging/native_checks, and the two checks without a test file of their own."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.serialization import pkcs12


ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / 'packaging' / 'native_checks'
WORKFLOW = (ROOT / '.github/workflows/native-checks.yml').read_text(encoding='utf-8')
RELEASE = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
JOBS = dict(re.findall(r'^  ([\w-]+):\n(.*?)(?=^  (?:# .*\n  )*[\w-]+:\n|\Z)', WORKFLOW.split('\njobs:\n', 1)[1], re.M | re.S))
ROWS = [dict(re.findall(r'(\w+): ([^,}]+)', row)) for row in re.findall(r'^ +- \{(.+)\}$', WORKFLOW, re.M)]
with patch.object(sys, 'path', [str(FOLDER), str(ROOT / 'packaging'), *sys.path]):
    import app_routes
    import macos_ci
    import macos_keychain
    import split_tun
    import system_dns


#: Scripts with a workflow of their own, because they need servers or a built app: (workflow, systems).
OWN = {'open_link': ('open-links.yml', {'macos', 'windows', 'ubuntu'}),
       'openvpn_real': ('openvpn-real.yml', {'macos', 'windows', 'ubuntu'}),
       'openvpn_softether': ('openvpn-real.yml', {'macos', 'windows', 'ubuntu'})}


def systems(script):
    """The systems on which the workflow starts a script."""
    if script == 'windows_tunnel.py':
        return {'windows' for _ in re.findall(re.escape(script), JOBS['windows-tunnel'])}
    return {row['os'].partition('-')[0] for row in ROWS if row.get('script') == script}


#: Scripts that take long or need a machine set up for them alone: the workflow that starts each of them.
ALONE = {'neverdark': 'neverdark.yml', 'neverdark_power_linux': 'neverdark.yml', 'break_check': 'health-checks.yml',
         'hotel_linux': 'health-checks.yml', 'hotel_android': 'hotel-android.yml'}


class LastingHelper(unittest.TestCase):
    def test_the_lasting_helper_is_tried_on_every_system_with_each_change(self):
        text = (ROOT / '.github/workflows/stay-allowed.yml').read_text(encoding='utf-8')
        rows = re.findall(r'- \{program: ([^,]+), os: ([\w.-]+)\}', text)
        self.assertEqual({system for _, system in rows},
                         {'ubuntu-24.04', 'macos-15', 'macos-15-intel', 'macos-26', 'windows-2025', 'windows-11-arm'})
        self.assertEqual({program for program, system in rows if system == 'ubuntu-24.04'}, {'AppImage', 'Installed with pipx'})
        for path in ('proxy_workbench/unblock/connection/elevated*.py', 'packaging/native_checks/stay_allowed.py'):
            self.assertIn(f'      - {path}\n', text)
            self.assertTrue(list(ROOT.glob(path)))
        self.assertIn('\npermissions:\n  contents: read\n', text)
        for word in ('secrets.', 'write', 'continue-on-error', 'push:'):
            self.assertNotIn(word, text)
        self.assertEqual(len(re.findall(r'uses: actions/checkout@[0-9a-f]{40}\b', text)), text.count('persist-credentials: false'))


class Workflow(unittest.TestCase):
    def test_every_check_runs_on_every_system_it_supports(self):
        expected = {'split_tun': {'macos', 'windows'}, 'app_routes': {'macos', 'windows'},
                    'system_dns': {'macos', 'windows', 'ubuntu'}, 'device_vpn': {'macos', 'windows', 'ubuntu'},
                    'pause': {'macos', 'windows', 'ubuntu'}, 'unix_ssh': {'macos', 'ubuntu'},
                    'home_gateway': {'macos', 'windows'}}
        # The others are parts of a script, such as `way_in_linux.py` of `device_vpn.py`.
        scripts = {path.stem for path in FOLDER.glob('*.py') if "__name__ == '__main__'" in path.read_text(encoding='utf-8')}
        self.assertGreaterEqual(len(scripts), 12)
        scripts -= {'stay_allowed'}              # It needs the finished program, see `LastingHelper`.
        for name, (workflow, wanted) in OWN.items():
            text = (ROOT / '.github/workflows' / workflow).read_text(encoding='utf-8')
            self.assertIn(f'python packaging/native_checks/{name}.py', text.replace('"$(which python)"', 'python'))
            self.assertIn(f'      - packaging/native_checks/{name}.py\n', text)         # A change of the script runs it.
            self.assertEqual(re.findall(r'^  (\w+):', text.split('\non:\n', 1)[1].split('\npermissions:', 1)[0], re.M),
                             ['pull_request', 'workflow_dispatch'])
            self.assertEqual({os.partition('-')[0] for os in re.search(r'os: \[(.+?)\]', text)[1].split(', ')}, wanted)
        scripts -= OWN.keys()
        # It builds two versions of the program and closes GitHub for its machine, so it has workflows of its own.
        own = (FOLDER.parents[1] / '.github/workflows/spare-check.yml').read_text(encoding='utf-8')
        self.assertEqual(set(re.findall(r'machine: (macos|windows|ubuntu)', own)), {'macos', 'windows', 'ubuntu'})
        self.assertIn('packaging/native_checks/spare_update.py', own)
        scripts.remove('spare_update')
        for name, workflow in ALONE.items():
            self.assertIn(f'packaging/native_checks/{name}.py', (ROOT / '.github/workflows' / workflow).read_text(encoding='utf-8'))
        scripts -= ALONE.keys()
        for name in scripts:
            with self.subTest(script=name):
                native = {'macos'} if 'macos' in name else {'ubuntu'} if 'linux' in name else {'windows'}
                self.assertEqual(systems(name + '.py'), expected.get(name, native))
        self.assertEqual({row['script'].removesuffix('.py') for row in ROWS if 'script' in row} | {'windows_tunnel'}, scripts)

    def test_it_runs_only_by_hand_or_at_night_without_secrets_or_write_access(self):
        triggers = WORKFLOW.split('\non:\n', 1)[1].split('\npermissions:', 1)[0]
        self.assertEqual(re.findall(r'^  (\w+):', triggers, re.M), ['schedule', 'workflow_dispatch', 'pull_request'])
        # A pull request that changes the program with administrator rights starts its check and nothing else.
        paths = re.findall(r'^      - (\S+)$', triggers.split('  pull_request:\n    paths:\n', 1)[1], re.M)
        self.assertIn('packaging/native_checks/device_vpn.py', paths)
        for path in paths:
            self.assertTrue(list(ROOT.glob(path)), path)
        for name, body in JOBS.items():
            self.assertEqual("    if: github.event_name != 'pull_request'\n" in body,
                             name not in ('device-vpn', 'native-ready'), name)
        self.assertNotIn('secrets.', WORKFLOW)
        self.assertNotIn('write', re.sub(r'#.*', '', WORKFLOW))
        self.assertIn('\npermissions:\n  contents: read\n', WORKFLOW)
        self.assertEqual(len(re.findall(r'uses: actions/checkout@[0-9a-f]{40}\b', WORKFLOW)),
                         WORKFLOW.count('persist-credentials: false'))
        self.assertNotIn('continue-on-error', WORKFLOW)
        # Two manual runs never replace each other, and the last job has a result every night.
        self.assertIn("github.event_name == 'schedule' && 'schedule' || github.run_id", WORKFLOW)

    def test_images_and_rights_match_the_scripts(self):
        rows = {(row['script'], row['os'].partition('-')[0]): row for row in ROWS if 'script' in row}
        self.assertEqual(rows['app_routes.py', 'macos']['os'], 'macos-' + app_routes.MACOS_RELEASE)
        self.assertEqual({key for key, row in rows.items() if row.get('root')},
                         {('system_dns.py', 'macos'), ('system_dns.py', 'ubuntu'), ('ipv6_prefix_linux.py', 'ubuntu'),
                          ('friend_router_linux.py', 'ubuntu'), ('home_door_linux.py', 'ubuntu'), ('calls_linux.py', 'ubuntu'),
                          ('home_gateway.py', 'macos'), ('nearby_linux.py', 'ubuntu'),
                          ('device_vpn.py', 'macos'), ('device_vpn.py', 'ubuntu'),
                          ('pause.py', 'macos'), ('pause.py', 'ubuntu')})
        for (script, _), row in rows.items():  # the core has to belong to the user who runs it
            wants_core = "'--core'" in (FOLDER / script).read_text(encoding='utf-8')
            self.assertEqual((row.get('core'), row.get('root')) == ('true', 'true'), wants_core, script)
        self.assertIn('ndppd', rows['ipv6_prefix_linux.py', 'ubuntu']['packages'])
        # What a screen reader has said is kept, also when it was wrong.
        self.assertEqual({script for (script, _), row in rows.items() if row.get('heard')},
                         {script for script, _ in rows if script.startswith('screen_reader')})
        self.assertEqual(WORKFLOW.count('if: always() && matrix.heard\n'), 2)
        for job in ('unix', 'windows', 'windows-tunnel', 'pinned-core'):  # windows_login.py and windows_ssh.py refuse an older Python
            self.assertIn('python-version: "3.13"', JOBS[job])
        # A step that `go test` skipped must not look like a passed one.
        self.assertIn("-match '^--- PASS: TestEngineAcceptsGuard '", JOBS['windows-tunnel'])
        self.assertIn('func TestEngineAcceptsGuard(', (ROOT / 'native/windows-tun/native_windows_test.go').read_text(encoding='utf-8'))

    def test_tests_that_the_ordinary_suite_skips_run_here(self):
        relay = JOBS['linux-relay']
        module, _, case = re.search(r'-m unittest -v (\S+)', relay)[1].rpartition('.')
        source = (ROOT / (module.replace('.', '/') + '.py')).read_text(encoding='utf-8')
        self.assertIn(f"@unittest.skipUnless(NATIVE, 'changes services: only for a disposable GitHub machine')\nclass {case}(", source)
        conditions = re.findall(r"environ\.get\('(\w+)'\) == '(\w+)'", source)
        self.assertEqual(len(conditions), 2)
        for name, value in conditions:
            self.assertIn(f' {name}={value} ', relay)
        self.assertIn('grep -qx OK ', relay)
        # The script finds the modules by the variable that names the folder of the core.
        core = JOBS['pinned-core']
        self.assertRegex(core, r'(?m)^ +python packaging/core_tests\.py$')
        name = re.search(r"(?m)^MARK = '(\w+)'$", (ROOT / 'packaging/core_tests.py').read_text(encoding='utf-8'))[1]
        self.assertIn(f'{name}: ${{{{ runner.temp }}}}/', core)
        self.assertIn(f'vpn_distribution --data "${name}" --download', core)
        for module in ('friend', 'runtime', 'warp', 'whitelist'):
            self.assertIn(name, next((ROOT / 'tests').rglob(f'test_unblock_{module}.py')).read_text(encoding='utf-8'))

    def test_pinned_core_builds_the_loopback_peer_offline_on_both_systems(self):
        job = JOBS['pinned-core']
        self.assertIn('os: [ubuntu-24.04, windows-2025]', job)
        self.assertIn('go-version-file: native/android-vpn/engine/go.mod', job)
        self.assertIn('working-directory: native/android-vpn/engine', job)
        self.assertLess(job.index('go list -mod=readonly'), job.index('python packaging/core_tests.py'))
        self.assertIn('github.com/metacubex/amneziawg-go/device_v1', job)

    def test_the_appimage_rehearsal_equals_the_release(self):
        release = RELEASE.split('\n  linux-appimage:\n', 1)[1].split('\n  linux-desktop:\n', 1)[0]
        rows = set(re.findall(r'- os: (\S+)\n +arch: (\S+)', release))
        self.assertEqual({tuple(row) for row in re.findall(r'- \{os: (\S+), arch: (\w+)\}', JOBS['release-appimage'])}, rows)
        tools = release.split('name: Install the packaging tools\n', 1)[1].split('      - name:', 1)[0]
        self.assertIn(tools.strip(), JOBS['release-appimage'])
        self.assertIn('python packaging/build_appimage_release.py --dist dist', release)

    @unittest.skipUnless(os.name == 'posix' and shutil.which('bash'), 'the last job runs in bash')
    def test_the_last_job_needs_every_other_one(self):
        gate = JOBS['native-ready']
        needs = re.search(r'needs: \[(.+)\]', gate)[1].split(', ')
        self.assertEqual({*needs, 'native-ready'}, set(JOBS))
        self.assertIn('if: ${{ always() }}', gate)
        script = gate.split('run: |\n', 1)[1]
        for bad in (None, 'failure', 'cancelled', 'skipped', 'abandoned', ''):
            results = ['success'] * len(needs)
            if bad is not None:
                results[1] = bad
            done = subprocess.run(['bash', '-ec', script], env=dict(os.environ, RESULTS=' '.join(results)),
                                  capture_output=True, timeout=10)
            self.assertEqual(done.returncode == 0, bad is None, bad)
        for only in ('success', 'failure', 'cancelled'):    # A pull request, where every other job is skipped.
            done = subprocess.run(['bash', '-ec', script], env=dict(os.environ, RESULTS='skipped ' * 6 + only, ONLY=only),
                                  capture_output=True, timeout=10)
            self.assertEqual(done.returncode == 0, only == 'success', only)


class SystemDNS(unittest.TestCase):
    def test_windows_powershell_does_not_inherit_the_module_path_of_powershell_7(self):
        # A workflow step runs in PowerShell 7. With its module path, Windows PowerShell 5.1
        # cannot load Get-NetAdapter and the other commands of the check.
        with patch.dict(os.environ, {'PSModulePath': r'C:\Program Files\PowerShell\7\Modules', 'KEPT': 'yes'}), \
                patch.object(system_dns.subprocess, 'run', return_value=Mock(returncode=0, stdout='text', stderr='')) as run:
            self.assertEqual(system_dns.powershell('Get-NetAdapter'), 'text')
            env = run.call_args.kwargs['env']
            self.assertEqual(env['KEPT'], 'yes')
            self.assertEqual([name for name in env if name.upper() == 'PSMODULEPATH'], [])
            system_dns.run('tasklist')
            self.assertIsNone(run.call_args.kwargs['env'])


    def test_the_rescue_waits_while_the_check_shows_that_it_goes_on(self):
        # The whole check takes a quarter of an hour on Windows. A rescue by the clock came in the middle of it.
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        saved, alive, now = folder / 'before.json', folder / 'alive', [1_000_000]
        saved.write_text('{"adapter": "old"}', encoding='utf-8')
        turns = []

        def sleep(seconds):
            now[0] += 100
            if len(turns) < 30:                     # Fifty minutes with a sign of life in each of them, then silence.
                turns.append(seconds)
                system_dns.beat()
                os.utime(alive, (now[0], now[0]))

        with patch.object(system_dns, 'ALIVE', [alive]), patch.object(system_dns, 'rescue') as rescue, \
                patch.object(system_dns.time, 'time', lambda: now[0]), patch.object(system_dns.time, 'sleep', sleep):
            system_dns.beat()
            os.utime(alive, (now[0], now[0]))
            system_dns.rescue_late(saved)
        rescue.assert_called_once_with({'adapter': 'old'})
        self.assertEqual(now[0], 1_000_000 + 30 * 100 + system_dns.RESCUE_SECONDS)

    def test_every_step_of_the_check_is_a_sign_of_life(self):
        alive = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'alive'
        with patch.object(system_dns, 'ALIVE', [alive]), \
                patch.object(system_dns.subprocess, 'run', return_value=Mock(returncode=0, stdout='', stderr='')):
            system_dns.run('tasklist')
            self.assertTrue(alive.exists())
            alive.unlink()
            with patch.object(system_dns.socket, 'getaddrinfo', return_value=[1]):
                self.assertTrue(system_dns.resolves())
            self.assertTrue(alive.exists())

    def test_check_beats_before_rescue_and_stops_rescue_before_restoring(self):
        from proxy_workbench.network.dns import system as dns, system_apply as apply
        from proxy_workbench.vpn import distribution as vpn_distribution
        events = []

        class Guard:
            def poll(self):
                return None

            def kill(self):
                events.append('kill')

            def wait(self, timeout=None):
                events.append('wait')
                return 0

        picked = Mock(best=lambda *args: Mock(), public=lambda: {})

        async def pick(*args, **kwargs):
            return picked

        def popen(*args, **kwargs):
            events.append('start_guard')
            return Guard()

        with patch.object(system_dns, 'snapshot', return_value={'ok': True}), \
                patch.object(system_dns, 'beat', side_effect=lambda: events.append('beat')), \
                patch.object(vpn_distribution, 'install'), \
                patch.object(dns, 'pick', pick), \
                patch.object(system_dns.subprocess, 'Popen', side_effect=popen), \
                patch.object(system_dns.time, 'sleep'), \
                patch.object(system_dns, 'block'), \
                patch.object(system_dns, 'resolves', side_effect=[False, True]), \
                patch.object(apply, 'native', return_value={}), \
                patch.object(system_dns, 'unblock'), \
                patch.object(system_dns, 'rescue', side_effect=lambda before: events.append('rescue')):
            system_dns.check()
        start = events.index('start_guard')
        self.assertEqual(events[start - 1], 'beat')
        self.assertLess(events.index('kill'), events.index('rescue'))
        self.assertLess(events.index('wait'), events.index('rescue'))


class SigningKeychain(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.keychain = self.folder / macos_ci.KEYCHAIN
        self.calls = []
        self.found, self.timeout = macos_keychain.NAME, macos_ci.UNLOCKED_SECONDS
        self.enterContext(patch.dict(os.environ, RUNNER_TEMP=str(self.folder)))
        self.enterContext(patch.object(macos_keychain, 'disposable'))
        self.enterContext(patch.object(macos_keychain, '_security', side_effect=self.security))
        self.enterContext(patch.object(macos_ci, 'import_identity', side_effect=self.imported))

    def imported(self, env, folder, clean):
        self.assertEqual(folder, self.folder)
        self.assertLessEqual(set(clean), {'HOME', 'PATH', 'TMPDIR'})
        self.assertEqual(set(env), set(macos_ci.CERTIFICATE))
        self.keychain.touch()
        return self.keychain

    def security(self, *arguments):
        self.calls.append(arguments)
        return {'list-keychains': '    "/login.keychain-db"\n', 'show-keychain-info': f'timeout={self.timeout}s',
                'find-identity': f'1) ABC "{self.found}"'}.get(arguments[0], '')

    def test_the_keychain_is_checked_and_removed(self):
        self.assertTrue(macos_keychain.run()['ok'])
        self.assertEqual([call[0] for call in self.calls], ['list-keychains', 'find-identity', 'show-keychain-info',
                                                            'delete-keychain', 'list-keychains', 'list-keychains'])
        self.assertEqual(self.calls[4][-1], '/login.keychain-db')

    def test_an_unusable_keychain_fails_and_is_removed_too(self):
        for change, code in (dict(found='nobody'), 'identity_missing'), (dict(timeout=300), 'keychain_locks_too_early'):
            with self.subTest(code=code), patch.multiple(self, **change):
                self.calls.clear()
                with self.assertRaises(split_tun.CheckFailed) as caught:
                    macos_keychain.run()
                self.assertEqual(caught.exception.code, code)
                self.assertIn(('delete-keychain', str(self.keychain)), self.calls)

    def test_the_throwaway_certificate_can_sign_code(self):
        key, certificate, _ = pkcs12.load_key_and_certificates(macos_keychain.identity('fixture'), b'fixture')
        self.assertEqual(certificate.public_key(), key.public_key())
        self.assertLessEqual((certificate.not_valid_after_utc - certificate.not_valid_before_utc).days, 1)

    def test_an_ordinary_computer_is_refused(self):
        env = {name: value for name, value in os.environ.items()
               if name not in ('GITHUB_ACTIONS', 'RUNNER_ENVIRONMENT', 'GITHUB_STEP_SUMMARY')}
        done = subprocess.run([sys.executable, '-B', FOLDER / 'macos_keychain.py'], env=env, capture_output=True,
                              text=True, timeout=60)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn('disposable_machine_required', done.stdout)


if __name__ == '__main__':
    unittest.main()
