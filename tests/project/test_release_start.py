"""The finished files of a release are started before they are published, and a tag that main does not hold stops at once."""
import contextlib
import io
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch

from tests.project.test_workflow_pins import ROOT, WORKFLOWS, _job_permissions, _jobs, _run_blocks, _steps

sys.path.insert(0, str(ROOT / 'packaging'))
import live_check                                                   # noqa: E402
import release_start as start                                       # noqa: E402

RELEASE = _jobs((WORKFLOWS / 'release.yml').read_text(encoding='utf-8'))
CORE = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')
VERSION = 'v1.19.36'


def head(name):
    return RELEASE[name].split('    steps:\n', 1)[0]


def step(job, words):
    found, = [item for item in _steps(RELEASE[job]) if words in item]
    return found


class Order(unittest.TestCase):
    def test_nothing_starts_before_the_question_about_main(self):
        self.assertEqual(next(iter(RELEASE)), 'main-has-workflows')
        first = [name for name in RELEASE if 'needs:' not in head(name)]
        self.assertEqual(first, ['main-has-workflows'])
        for name in ('release-tests', 'full-tests'):
            self.assertIn('    needs: main-has-workflows\n', head(name))
        self.assertIn('timeout-minutes: 5\n', head('main-has-workflows'))

    def test_the_image_connects_on_both_processors_before_it_is_pushed(self):
        job = RELEASE['container-image']
        self.assertIn('{os: ubuntu-24.04'.replace('{', '- '), job)
        for row in ('os: ubuntu-24.04\n            arch: amd64', 'os: ubuntu-24.04-arm\n            arch: arm64'):
            self.assertIn(row, job)                                 # A machine of its own for each, no emulation.
        self.assertNotIn('qemu', job.lower())
        check = 'python packaging/release_start.py container "$IMAGE"'
        self.assertIn('timeout-minutes:', step('container-image', check))
        self.assertEqual(job.count('docker push "$IMAGE"'), 2)      # the second one only after a failure
        self.assertLess(job.index('docker buildx build'), job.index(check))
        self.assertLess(job.index(check), job.index('docker login'))
        self.assertLess(job.index('docker login'), job.index('docker push'))

    def test_only_a_signed_android_package_that_has_connected_is_published(self):
        build, emulator, publish = RELEASE['android-build'], RELEASE['android-start'], RELEASE['android-apk']
        self.assertLess(build.index('release.py sign'), build.index('name: signed-android'))
        self.assertNotIn('softprops/', build)
        self.assertEqual(_job_permissions(build), {'contents': 'read'})
        self.assertEqual(_job_permissions(emulator), {'contents': 'read'})
        self.assertNotIn('secrets.', emulator)
        self.assertNotIn('--test-only', emulator)
        same = 'artifact-ids: ${{ needs.android-build.outputs.artifact }}\n'
        self.assertIn(same, emulator)
        self.assertIn(same, publish)
        self.assertIn('release_start.py android "dist/workbench-vpn-${TAG#v}-android-x86_64.apk"', emulator)
        self.assertEqual(emulator.count('        timeout-minutes: 10\n'), 2)
        self.assertIn("needs.android-build.result == 'success'", head('android-start'))
        self.assertIn("needs.android-start.result == 'success'", head('android-apk'))
        self.assertIn('android-start', head('android-apk').split('needs: [', 1)[1].split(']', 1)[0])

    def test_the_core_of_each_desktop_package_starts_before_the_package_is_attested(self):
        for name, times in (('windows-desktop', 2), ('macos-desktop', 1)):
            job = RELEASE[name]
            command = 'python packaging/release_start.py core '
            self.assertEqual(job.count(command), times, name)
            self.assertIn('timeout-minutes:', step(name, command))
            self.assertLess(job.rindex(command), job.index('actions/attest@'))
        self.assertIn("runner.environment == 'github-hosted'", step('windows-desktop', 'release_start.py core'))
        self.assertIn('.dmg', step('macos-desktop', 'release_start.py core'))
        arm = (WORKFLOWS / 'windows-arm64.yml').read_text(encoding='utf-8')
        self.assertLess(arm.rindex('release_start.py core'), arm.index('actions/upload-artifact@'))
        appimage = (ROOT / 'packaging/ci_appimage.py').read_text(encoding='utf-8')
        self.assertLess(appimage.index("exercise(core, component['version'])"), appimage.index('    verify_recovery(run'))


@unittest.skipUnless(shutil.which('git') and shutil.which('bash') and os.name == 'posix', 'the job runs on Linux')
class MainHoldsTheWorkflows(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.main, self.tag = self.root / 'main', self.root / 'tag'
        self.main.mkdir()
        self.git(self.main, 'init', '--quiet', '--initial-branch', 'main')
        self.write(self.main, 'ci.yml', 'one\n')
        self.git(self.root, 'clone', '--quiet', str(self.main), str(self.tag))
        script, = [text for _, text in _run_blocks(step('main-has-workflows', 'Compare the workflow files'))]
        self.script = textwrap.dedent(script)
        # macOS has no `timeout`, and nobody wants to wait ten seconds here.
        tools = self.root / 'tools'
        tools.mkdir()
        for name, body in (('timeout', 'shift; exec "$@"'), ('sleep', 'echo waited >&2')):
            (tools / name).write_text(f'#!/bin/sh\n{body}\n')
            (tools / name).chmod(0o755)
        self.path = f'{tools}{os.pathsep}{os.environ["PATH"]}'

    def git(self, folder, *args):
        subprocess.run(['git', '-c', 'user.name=x', '-c', 'user.email=x@example.invalid', '-c', 'commit.gpgsign=false', *args],
                       cwd=folder, check=True, capture_output=True, timeout=30)

    def write(self, folder, name, text):
        path = folder / '.github/workflows' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        self.git(folder, 'add', '-A')
        self.git(folder, 'commit', '--quiet', '-m', name)

    def ask(self):
        return subprocess.run(['bash', '-e', '-c', self.script], cwd=self.tag, capture_output=True, text=True, timeout=60,
                              env=dict(os.environ, BRANCH='main', PATH=self.path))

    def test_the_same_files_and_more_of_them_in_main_go_on(self):
        self.assertEqual(self.ask().returncode, 0)
        self.write(self.main, 'later.yml', 'new in main\n')
        done = self.ask()
        self.assertEqual((done.returncode, done.stdout), (0, ''), done.stderr)

    def test_a_new_or_changed_file_of_the_tag_stops_with_its_name_and_the_way_out(self):
        for name, text in (('new.yml', 'x\n'), ('ci.yml', 'two\n')):
            with self.subTest(name):
                self.write(self.tag, name, text)
                done = self.ask()
                self.assertEqual(done.returncode, 1)
                self.assertIn('::error title=Merge into main first::', done.stdout)
                self.assertIn('Merge the program into main, then run all jobs again.', done.stdout)
                self.assertIn(f'.github/workflows/{name}\n', done.stdout)
                self.git(self.tag, 'reset', '--quiet', '--hard', 'HEAD~1')

    def test_a_question_without_an_answer_is_asked_twice_and_never_counts_as_a_yes(self):
        self.git(self.tag, 'remote', 'set-url', 'origin', str(self.root / 'nowhere'))
        done = self.ask()
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(done.stderr.count('waited'), 1)


class FakeDevice:
    """An emulator that shows the button of the app and answers `nc` with these texts, one after the other."""

    #: As Android 10 and Android 16 write it.
    VPN = ('NetworkAgentInfo{ ni{[type: VPN[], state: CONNECTED/CONNECTED]}  network{101}  lp{{InterfaceName: tun0 }}',
           'NetworkAgentInfo{network{101}  ni{VPN CONNECTED extra: VPN:org.proxyworkbench.vpn}  lp{{InterfaceName: tun0 }}')
    WIFI = 'NetworkAgentInfo{ ni{[type: WIFI[], state: CONNECTED/CONNECTED]}  lp{{InterfaceName: wlan0 }}  nc{NOT_VPN}'

    def __init__(self, answers, version='9.9.9', log='', networks=VPN[0]):
        self.answers, self.version, self.log, self.calls = list(answers), version, log, []
        self.networks = f'{self.WIFI}\n{networks}'

    def shell(self, *command, check=True):
        self.calls.append(command)
        text = ' '.join(command)
        if 'dumpsys package' in text:
            return f'  versionCode=7\n    versionName={self.version}'
        if 'ro.build.version.sdk' in text:
            return '29'
        if '| timeout 12 nc -w 10 page 80' in text:
            return self.answers.pop(0) if self.answers else ''
        return self.networks if 'connectivity' in text else ''

    def adb(self, *command, check=True, timeout=180):
        self.calls.append(command)
        return self.log if command[0] == 'logcat' else ''

    def nodes(self):
        return [{'text': 'Add and connect', 'content-desc': '', 'bounds': '[10,20][30,60]'}]


class Check(unittest.TestCase):
    def test_it_refuses_every_other_computer(self):
        for env in ({}, dict(GITHUB_ACTIONS='true', RUNNER_ENVIRONMENT='self-hosted')):
            with (patch.dict(os.environ, env, clear=True), contextlib.redirect_stderr(io.StringIO()) as said,
                  patch.object(start, 'container') as run, self.assertRaises(SystemExit)):
                start.main(['container', 'image'])
            run.assert_not_called()
            self.assertIn('Only for a machine of GitHub', said.getvalue())

    def test_the_program_reads_the_key_of_the_test_server(self):
        from proxy_workbench.unblock.nodes import links
        own = start.Server('core')
        own.port = 4321
        nodes = links.parse_links(own.key('10.0.2.2'))
        nodes = getattr(nodes, 'nodes', nodes)
        node = nodes[0]
        self.assertEqual((node.kind, node.options['server'], node.options['port'], node.options['cipher'], node.options['password']),
                         ('ss', '10.0.2.2', 4321, start.CIPHER, own.password))

    def test_the_container_gets_the_key_and_no_servers_of_strangers(self):
        seen = {}

        def docker(command, env=None, **_):
            seen.update({name: env[name] for name in ('PW_VPN_KEY', 'PW_VPN_STRANGERS', 'PW_IMAGE')})
            return subprocess.CompletedProcess(command, 1, '', '')

        for key, wanted in (('ss://key', ('ss://key', '')), (None, ('', 'yes'))):
            live_check.run_docker('image', key=key, retries=0, runner=docker, direct_ip=lambda: None)
            self.assertEqual((seen['PW_VPN_KEY'], seen['PW_VPN_STRANGERS']), wanted)

    def test_another_page_is_no_proof(self):
        own = start.Server('core')
        own.port, own.text, own.page, own.seen = 1, 'secret text', 'http://page/', ['/']

        def docker(image, *, prober, key, **_):
            replies = [prober(7890, 'https://example.com/', username='workbench', secret='x')]
            return dict(ok=replies[0].ok, defect=None if replies[0].ok else 'proxy_request_failed')

        for body, good in (('<html>a sign-in page</html>', False), ('secret text', True)):
            with (patch.object(start, 'server', lambda address: contextlib.nullcontext(own)),
                  patch.object(start.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, '172.17.0.1\n', '')),
                  patch.object(live_check, 'run_docker', docker), contextlib.redirect_stdout(io.StringIO()),
                  patch.object(live_check, 'probe_via_proxy', return_value=live_check.ProxyReply(True, 200, 200, body)) as ask):
                if good:
                    start.container('image')
                else:
                    with self.assertRaisesRegex(start.StartError, 'proxy_request_failed'):
                        start.container('image')
                self.assertEqual(ask.call_args.args, (7890, 'http://page/'))

    def android(self, device):
        own = start.Server('core')
        own.port, own.text, own.page = 4321, 'secret text', 'http://page/'
        with patch.object(sys, 'path', [str(ROOT / 'native/android-vpn/tests/device'), *sys.path]):
            import remote
        clock = iter(range(0, 100000, 5))
        with patch.object(start.time, 'monotonic', lambda: next(clock)), patch.object(start.time, 'sleep'):
            start._android(remote, device, Path('app.apk'), '9.9.9', own)

    def test_the_app_connects_only_with_the_page_of_our_server(self):
        device = FakeDevice(['', 'a page of the hotel', 'secret text'])
        self.android(device)
        self.assertIn(('input', 'tap', '20', '40'), device.calls)
        self.assertIn(('appops', 'set', start.APP, 'ACTIVATE_VPN', 'allow'), device.calls)
        with self.assertRaisesRegex(start.StartError, 'No page comes through the VPN'):
            self.android(FakeDevice(['a page of the hotel']))
        with self.assertRaisesRegex(start.StartError, 'does not say that it is 9.9.9'):
            self.android(FakeDevice(['secret text'], version='9.9.8'))
        self.android(FakeDevice(['secret text'], networks=FakeDevice.VPN[1]))
        with self.assertRaisesRegex(start.StartError, 'knows nothing of the VPN'):
            self.android(FakeDevice(['secret text'], networks=''))
        with self.assertRaisesRegex(start.StartError, 'Fatal signal'):
            self.android(FakeDevice(['secret text'], log='F libc: Fatal signal 11 in org.proxyworkbench.vpn\n'))

    def test_the_button_has_the_words_of_the_app(self):
        with patch.object(sys, 'path', [str(ROOT / 'native/android-vpn/tests/device'), *sys.path]):
            import remote
        self.assertEqual(remote.words('values')['review_add'], 'Add and connect')

    @unittest.skipIf(os.name == 'nt', 'a script stands for the program')
    def test_a_core_that_is_missing_or_does_not_start_is_named(self):
        with tempfile.TemporaryDirectory() as folder:
            core = Path(folder, 'core')
            core.write_text(f'#!/bin/sh\n[ "$1" = -v ] && echo "Mihomo Meta {VERSION} linux" && exit\necho no room; exit 3\n')
            core.chmod(core.stat().st_mode | stat.S_IXUSR)
            with self.assertRaisesRegex(start.StartError, 'does not say that it is v0.0.1'):
                start.exercise(core, 'v0.0.1')
            with self.assertRaisesRegex(start.StartError, r'does not start \(exit code 3\):\nno room'):
                start.exercise(core, VERSION)
            with self.assertRaisesRegex(start.StartError, 'is not in the package'):
                start.packed_core(core)


@unittest.skipUnless(CORE, 'requires PROXY_WORKBENCH_TEST_CORE_DATA')
class RealCore(unittest.TestCase):
    def test_the_core_carries_a_page_alone_and_through_the_test_server(self):
        from proxy_workbench.unblock.nodes import links
        from proxy_workbench.vpn import distribution
        core, _, version = distribution.resolve_pinned(Path(CORE))
        with contextlib.redirect_stdout(io.StringIO()):
            start.exercise(core, version)
        with start.Server(core).open() as own:
            nodes = links.parse_links(own.key('127.0.0.1'))
            node = getattr(nodes, 'nodes', nodes)[0]
            port = start.free_port()
            with start.running(core, port, hosts={}, **{
                    'mixed-port': port, 'bind-address': '127.0.0.1', 'rules': ['MATCH,own'],
                    'proxies': [dict(node.options, name='own', type='ss')]}):
                self.assertIn(own.text, live_check.probe_via_proxy(port, own.page).body)
                self.assertFalse(live_check.probe_via_proxy(port, 'http://example.invalid/').ok)
            self.assertEqual(len(own.seen), 1)


if __name__ == '__main__':
    unittest.main()
