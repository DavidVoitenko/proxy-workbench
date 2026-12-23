"""Public user setup, real new interactive shells and offline client config reads."""
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.integrations.dev.user_check import _SEARCH


OLD = 'http://127.0.0.1:8000'
NEW = 'http://127.0.0.1:8899'


@unittest.skipUnless(os.name == 'posix' and os.getuid() != 0, 'unprivileged POSIX only')
class FreshSessions(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.root / 'home $ with spaces'
        self.home.mkdir(mode=0o700)
        self.env = dict(PATH=_SEARCH, HOME=str(self.home), ZDOTDIR=str(self.home), TMPDIR=str(self.root),
                        HISTFILE=os.devnull, PYTHONPYCACHEPREFIX=str(self.root / 'pycache'), PYTHONNOUSERSITE='1',
                        PYTHONPATH=str(Path(__file__).resolve().parents[3]),
                        GIT_CONFIG_NOSYSTEM='1', GIT_CEILING_DIRECTORIES=str(self.root.parent),
                        PIP_NO_INDEX='1', PIP_DISABLE_PIP_VERSION_CHECK='1', PIP_NO_INPUT='1',
                        npm_config_globalconfig=str(self.root / 'empty.npmrc'),
                        npm_config_update_notifier='false', npm_config_fetch_retries='0')
        (self.root / 'package.json').write_text('{}')
        compose = self.root / 'compose.json'
        compose.write_text(json.dumps({
            'services': {'egress': {'labels': {'proxy-workbench.local/docker-proxy': 'enabled'},
                                    'expose': [8899], 'networks': ['isolated']}},
            'networks': {'isolated': {'internal': True}},
        }))
        self.project = ['--project', str(self.root)]
        self.args = ['--tool', 'all', '--port', '8899', *self.project, '--base-compose', str(compose),
                     '--service', 'egress', '--network', 'isolated', '--shell-profile']
        self.apt = self.home / '.proxy-workbench-apt.conf'
        self.docker = self.home / '.proxy-workbench-docker/config.json'
        self.gradle = self.home / '.gradle/gradle.properties'
        self.marker = self.home / '.proxy-workbench-dev.json'
        self.shell = []

    def command(self, *args, code=0, **env):
        result = subprocess.run([*self.shell, *args], env=dict(self.env, **env), cwd=self.root,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=40, text=True)
        self.assertEqual(result.returncode, code, (args, result.stderr[:250], result.stdout[:250]))
        return result.stdout.strip()

    def cli(self, action, *options, **kwargs):
        return json.loads(self.command(sys.executable, '-m', 'proxy_workbench', 'dev-clients', 'setup',
                                       action, '--scope', 'user', '--json', *options, **kwargs))

    def observe(self, active):
        # Each command must pick up the startup file on its own, without sourcing it.
        names = ('PWB_KEEP', 'APT_CONFIG', 'DOCKER_CONFIG')
        env = self.command(sys.executable, '-I', '-c',
                           'import json,os,sys; print(json.dumps([os.getenv(k) for k in sys.argv[1:]]))', *names)
        self.assertEqual(json.loads(env), ['retained', str(self.apt) if active else None,
                                          str(self.docker.parent) if active else None])
        endpoint = NEW if active else OLD
        if shutil.which('git', path=_SEARCH):
            self.assertEqual(self.command('git', 'config', '--get-urlmatch', 'http.proxy',
                                          'https://workbench.invalid'), endpoint)
        pip = shutil.which('pip3', path=_SEARCH) or shutil.which('pip', path=_SEARCH)
        if pip:
            self.assertEqual(self.command(pip, 'config', 'get', 'global.proxy'), endpoint)
        if shutil.which('npm', path=_SEARCH):
            values = self.command('npm', '--offline', '--ignore-scripts', 'config', 'get', 'proxy', 'https-proxy')
            self.assertCountEqual(values.splitlines(), ['proxy=' + endpoint, 'https-proxy=' + endpoint])
        if shutil.which('docker', path=_SEARCH):
            # A different context in the synthetic default home proves the CLI switched directories.
            self.assertEqual(self.command('docker', 'context', 'show'), 'default' if active else 'fixture')
        if not active:
            for path in (self.apt, self.docker, self.marker):
                self.assertFalse(path.exists())
            return
        defaults = json.loads(self.docker.read_text())['proxies']['default']
        apt = self.apt.read_text().splitlines()
        gradle = self.gradle.read_text().splitlines()
        for scheme in ('http', 'https'):
            self.assertEqual(defaults[scheme + 'Proxy'], 'http://egress:8899')
            self.assertIn(f'Acquire::{scheme}::Proxy "{NEW}";', apt)
            self.assertIn(f'systemProp.{scheme}.proxyHost=127.0.0.1', gradle)
            self.assertIn(f'systemProp.{scheme}.proxyPort=8899', gradle)
        if shutil.which('apt-config', path=_SEARCH):
            result = self.command('apt-config', 'shell', 'HTTP', 'Acquire::http::Proxy',
                                  'HTTPS', 'Acquire::https::Proxy')
            self.assertEqual(result.splitlines(), [f"HTTP='{NEW}'", f"HTTPS='{NEW}'"])

    def check_clients(self):
        programs = {'apt': 'apt-config', 'docker': 'docker', 'git': 'git', 'gradle': 'gradle',
                    'npm': 'npm', 'pip': 'pip3' if shutil.which('pip3', path=_SEARCH) else 'pip'}
        expected = {}
        for tool, program in programs.items():
            kind = 'version' if tool in ('docker', 'gradle') else 'config'
            expected[tool] = kind if shutil.which(program, path=_SEARCH) else 'missing'
        result = self.cli('check', *self.project, '--confirm', code=int('missing' in expected.values()))
        self.assertEqual({i['tool']: i['result'] for i in result['checks']}, expected)
        self.assertFalse(result['connectivity_verified'])

    def exercise(self, shell, *flags):
        if not shutil.which(shell, path=_SEARCH):
            self.skipTest(f'{shell} unavailable')
        startup = shell + 'rc'
        rc = self.home / ('.' + startup)
        pip = '.config/pip/pip.conf'
        if sys.platform == 'darwin' and shell == 'zsh':
            pip = 'Library/Application Support/pip/pip.conf'
        originals = {
            rc: b'# existing user settings\r\nset -u\nexport PWB_KEEP=retained',
            self.home / '.gitconfig': f'[http]\n proxy = {OLD}\n[core]\n pager = cat'.encode(),
            self.home / pip: f'[global]\r\ntimeout = 17\r\nproxy = {OLD}\r\n[install]\r\nuser = true'.encode(),
            self.home / '.npmrc': f'fund=false\nproxy={OLD}\nhttps-proxy={OLD}'.encode(),
            self.gradle: b'org.gradle.parallel=false\nsystemProp.http.proxyPort=8000',
            self.home / '.docker/config.json': b'{"currentContext":"fixture"}',
        }
        for path, data in originals.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(0o640)
        self.shell = [shell, *flags, '-ic', 'exec "$@"', 'test']
        self.observe(False)
        plan = self.cli('plan', *self.args, startup)
        self.assertEqual(plan['state'], 'planned')
        self.assertEqual(self.cli('apply', *self.args, startup, '--revision', plan['revision'],
                                  '--confirm')['state'], 'applied')
        self.assertEqual(rc.read_bytes(), originals[rc] + b'\n' + plan['shell_profile']['settings'].encode())
        self.observe(True)
        status = self.cli('status', *self.project)
        self.assertEqual(status['state'], 'verified')
        self.assertEqual({i['variable']: i['session'] for i in status['preview'] if 'variable' in i},
                         {'APT_CONFIG': 'active', 'DOCKER_CONFIG': 'active'})
        self.check_clients()
        conflict = self.cli('status', *self.project, APT_CONFIG='', DOCKER_CONFIG='keep-other')
        self.assertEqual([i['session'] for i in conflict['preview'] if 'session' in i], ['conflict', 'conflict'])
        self.assertNotIn('keep-other', json.dumps(conflict))
        self.assertEqual(self.cli('restore', '--confirm')['state'], 'restored')
        self.assertEqual(self.cli('status')['state'], 'absent')
        self.observe(False)
        for path, data in originals.items():
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)

    def test_bash(self):
        self.exercise('bash', '--noprofile')

    def test_zsh(self):
        self.exercise('zsh', '-d')  # Skip global startup files, still read the user's .zshrc.

    def test_zdotdir_override(self):
        other = self.root / 'other'
        other.mkdir()
        (other / '.zshrc').write_bytes(b'# keep\n')
        args = ['--tool', 'apt', '--port', '8899', '--shell-profile', 'zshrc']
        plan = self.cli('plan', *args)
        for value in ('', str(other)):
            self.assertEqual(self.cli('plan', *args, code=1, ZDOTDIR=value)['code'], 'conflict')
            self.assertEqual(self.cli('apply', *args, '--confirm', '--revision', plan['revision'],
                                      code=1, ZDOTDIR=value)['code'], 'conflict')
        self.assertEqual(list(self.home.iterdir()), [])
        self.cli('apply', *args, '--confirm', '--revision', plan['revision'])
        self.cli('restore', '--confirm', ZDOTDIR=str(other))
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertEqual((other / '.zshrc').read_bytes(), b'# keep\n')
