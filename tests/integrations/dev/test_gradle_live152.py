"""Opt-in Gradle user setup test with a standalone distribution and JDK."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.integrations.dev import user_check as dev_user_check


_BUILD = """
tasks.register('inspectProxy') {
    doLast {
        def home = new File(System.getenv('HOME'))
        assert new File(System.getProperty('user.home')).canonicalFile == home
        assert gradle.gradleUserHomeDir == new File(home, '.gradle')
        println "Gradle ${gradle.gradleVersion}, Java ${System.getProperty('java.version')}"
        ['http', 'https'].each { scheme ->
            ['Host', 'Port'].each { suffix ->
                def key = scheme + '.proxy' + suffix
                println key + '=' + System.getProperty(key)
            }
        }
    }
}
"""


@unittest.skipUnless(os.name == 'posix' and os.getenv('PWB_GRADLE_LAB') == '1',
                     'requires the isolated Gradle lab')
class GradleUserSetup(unittest.TestCase):
    def setUp(self):
        self.assertNotEqual(os.getuid(), 0)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.root / 'user home'
        self.home.mkdir(mode=0o700)
        bins = []
        for variable, program in [('GRADLE_HOME', 'gradle'), ('JAVA_HOME', 'java')]:
            folder = Path(os.environ[variable]) / 'bin'
            self.assertTrue(folder.is_absolute() and os.access(folder / program, os.X_OK))
            bins.append(str(folder))
        # Pin the two local distributions without changing the product's fixed search path.
        search = os.pathsep.join([*bins, '/usr/bin', '/bin'])
        self.enterContext(patch.object(dev_user_check, '_SEARCH', search))
        self.env = dict(PATH=search, HOME=str(self.home), TMPDIR=str(self.root), LC_ALL='C')
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        (self.root / 'settings.gradle').write_text("rootProject.name = 'fixture'\n")
        (self.root / 'build.gradle').write_text(_BUILD)

    def cli(self, action, *options):
        output = io.StringIO()
        with redirect_stdout(output):
            code = __main__.main(['dev-clients', 'setup', action, '--scope', 'user', '--json', *options])
        self.assertEqual(code, 0, output.getvalue())
        return json.loads(output.getvalue())

    def observe(self, stage, expected):
        # Match the launcher and build JVM options to avoid a single-use daemon.
        jvm = '-Xmx256m -Xms64m -XX:-UsePerfData'
        opts = jvm + ' "-Duser.home=./user home" -Djava.io.tmpdir=.'
        proc = subprocess.run(
            ['gradle', '--offline', '--no-daemon', '--no-watch-fs', '--max-workers=1',
             '-Dorg.gradle.jvmargs=' + jvm, '--quiet', 'inspectProxy'],
            cwd=self.root, env=dict(self.env, JAVA_OPTS=opts), stdin=subprocess.DEVNULL,
            capture_output=True, timeout=60, text=True)
        self.assertEqual(proc.returncode, 0, (proc.stderr, proc.stdout))
        self.assertFalse((self.home / '.gradle/daemon').exists())
        lines = proc.stdout.splitlines()
        self.assertCountEqual([line for line in lines if line.startswith(('http.', 'https.'))], expected)
        print(stage, *lines, flush=True)

    def test_setup_jvm_and_restore(self):
        properties = self.home / '.gradle/gradle.properties'
        properties.parent.mkdir(mode=0o700)
        original = (b'org.gradle.parallel=false\r\nsystemProp.http.proxyHost=127.0.0.2\r\n'
                    b'systemProp.http.proxyPort=8000')
        properties.write_bytes(original)
        properties.chmod(0o640)
        before = ['http.proxyHost=127.0.0.2', 'http.proxyPort=8000',
                  'https.proxyHost=null', 'https.proxyPort=null']
        self.observe('before', before)
        options = ['--tool', 'gradle', '--port', '8899']
        plan = self.cli('plan', *options)
        self.assertEqual(plan['state'], 'planned')
        self.assertEqual(properties.read_bytes(), original)
        apply = self.cli('apply', *options, '--revision', plan['revision'], '--confirm')
        self.assertEqual(apply['state'], 'applied')
        # Observe the actual launcher environment. HOME alone cannot isolate Java.
        with patch.object(subprocess, 'run', wraps=subprocess.run) as launch:
            check = self.cli('check', '--tool', 'gradle', '--confirm')
        launch.assert_called_once()
        work = launch.call_args.kwargs['cwd']
        env = launch.call_args.kwargs['env']
        self.assertNotEqual(work, str(self.home))
        self.assertEqual(env['GRADLE_USER_HOME'], work)
        self.assertIn('-Duser.home=.', env['JAVA_OPTS'].split())
        self.assertIn('-Djava.io.tmpdir=.', env['JAVA_OPTS'].split())
        self.assertEqual(check['checks'], [dict(tool='gradle', result='version', ok=True)])
        self.assertFalse(check['connectivity_verified'])
        print('setup check', check['checks'], flush=True)
        self.observe('applied', ['http.proxyHost=127.0.0.1', 'http.proxyPort=8899',
                                 'https.proxyHost=127.0.0.1', 'https.proxyPort=8899'])
        self.assertEqual(self.cli('restore', '--confirm')['state'], 'restored')
        self.assertEqual(self.cli('status')['state'], 'absent')
        self.assertEqual(properties.read_bytes(), original)
        self.assertEqual(stat.S_IMODE(properties.stat().st_mode), 0o640)
        self.observe('restored', before)
