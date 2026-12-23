"""Offline rehearsal of the manual Windows job. Never start the fixture binaries."""
from contextlib import chdir, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from tests.delivery import test_embedded176 as fixtures
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import ci_windows_embedded as ci


class EmbeddedJobTests(unittest.TestCase):
    def test_manual_job_contract(self):
        workflow = (ROOT / '.github/workflows/windows-embedded.yml').read_text('utf-8')
        self.assertEqual(workflow.split('on:\n', 1)[1].split('permissions:', 1)[0].strip(), 'workflow_dispatch:')
        self.assertIn('permissions:\n  contents: read\n\n', workflow)
        self.assertNotIn('continue-on-error', workflow)
        self.assertNotIn('secrets.', workflow)
        for setting in ('WINDOWS_EMBED_PYTHON_VERSION', 'WINDOWS_EMBED_PYTHON_SHA256'):
            self.assertIn('vars.' + setting, workflow)
        steps = ['-notmatch', 'actions/setup-python@', 'architecture: x64',
                 'https://www.python.org/ftp/python/', 'Get-FileHash', 'pip wheel --no-deps',
                 'pip download --only-binary=:all:', 'ci_windows_embedded.py build',
                 'pip install --no-index', '--require-hashes', 'ci_windows_embedded.py verify',
                 'actions/upload-artifact@']
        self.assertEqual(sorted(steps, key=workflow.index), steps)
        self.assertEqual(workflow.split('          path: |\n')[1].split(), [
            'embedded-dist/proxy-workbench-*-windows-x64-embedded.zip',
            'embedded-dist/proxy-workbench-*-windows-x64-embedded.zip.sha256',
            'embedded-dist/requirements.lock', 'embedded-dist/receipt.json'])

    def test_rehearsal(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(chdir(home))
        self.enterContext(redirect_stdout(io.StringIO()))
        inputs = home / 'embedded-inputs'
        source = inputs / 'wheels'
        source.mkdir(parents=True)
        version = '3.14.10'
        runtime = inputs / f'python-{version}-embed-amd64.zip'
        runtime.write_bytes(fixtures.zip_bytes({
            'python.exe': fixtures.pe(dll=False), 'pythonw.exe': fixtures.pe(2, dll=False),
            'python314._pth': b'python314.zip\n.\n', 'LICENSE.txt': b'test',
            'python314.zip': fixtures.zip_bytes({'encodings/__init__.pyc': b'x', 'sqlite3/__init__.pyc': b'y'}),
            **dict.fromkeys(('python314.dll', 'python3.dll', 'sqlite3.dll', '_ssl.pyd',
                             '_socket.pyd', '_sqlite3.pyd', '_ctypes.pyd'), fixtures.pe()),
        }))
        wheel = fixtures.application(inputs)
        for line in (ROOT / 'requirements.txt').read_text().splitlines():
            package, release = line.split('==')
            metadata = ['Provides-Extra: socks', 'Requires-Dist: socksio; extra == "socks"'] if '[' in package else []
            fixtures.wheel(source, package.partition('[')[0], release, {}, metadata)
        socks = fixtures.wheel(source, 'socksio', '1.0', {})
        digest = ci.desktop.sha256_file(runtime)
        self.enterContext(patch.dict(os.environ, EMBED_VERSION=version, EMBED_SHA256=digest.upper(),
                                     SYSTEMROOT='system', PROXY_WORKBENCH_DATA='other', PYTHONPATH='checkout'))
        self.enterContext(patch.object(ci.builder, '_host_python', return_value=version))
        self.enterContext(patch.object(ci.ci_windows, 'require_windows'))
        ci.main(['build'])
        out = home / 'embedded-dist'
        archive = out / ci.BUNDLE
        report = json.loads((out / 'receipt.json').read_bytes())
        self.assertEqual(report['wheel_sha256'], ci.desktop.sha256_file(wheel))
        self.assertEqual(report['runtime_sha256'], digest)
        self.assertEqual(report['dependency_wheels'], 5)
        self.assertIn('socksio==1.0 --hash=sha256:' + ci.desktop.sha256_file(socks),
                      (out / 'requirements.lock').read_text())
        self.assertEqual(report['lock_sha256'], ci.desktop.sha256_file(out / 'requirements.lock'))
        self.assertEqual(report['zip_sha256'], ci.desktop.sha256_file(archive))

        roots, homes = [], []

        def cli(command, env, cwd, timeout):
            program, option = command
            root = program.parent
            self.assertEqual(program.name, 'proxy-workbench-cli.cmd')
            self.assertTrue(program.is_file())
            self.assertEqual(str(cwd), env['USERPROFILE'])
            self.assertEqual(env['LOCALAPPDATA'], str(cwd / 'Local'))
            self.assertEqual(env['APPDATA'], str(cwd / 'Roaming'))
            self.assertNotIn('PYTHONPATH', env)
            self.assertNotIn('PROXY_WORKBENCH_DATA', env)
            if option == '--version':
                roots.append(root)
                homes.append(cwd)
                for key in ci.PRIVATE:
                    (root / key).mkdir(exist_ok=True)
                return f'{ci.PRODUCT_NAME} {ci.__version__}\r\n'.encode()
            if option == '--print-paths':
                layout = {key: str(root / key) for key in ci.PRIVATE}
                return json.dumps(dict(layout=dict(layout, root=str(root), mode='portable'),
                                       executable=str(root / 'python.exe'), frozen=False, writable=True,
                                       resource_root=str(root / 'Lib/proxy_workbench'), python=version)).encode()
            if option == '--status':
                return b'{"ok":true,"url":"http://127.0.0.1:1234/"}'
            self.assertEqual(option, '--quit')
            return b''

        def page(address, process, timeout, previous_marker):
            self.assertEqual(previous_marker is None, len(roots) == 1)
            address.write_text('fixture')
            return 1234, 'page'

        self.enterContext(patch.object(ci.subprocess, 'check_output', side_effect=cli))
        popen = self.enterContext(patch.object(ci.subprocess, 'Popen'))
        process = popen.return_value.__enter__.return_value
        process.poll.return_value = None
        process.wait.return_value = 0
        self.enterContext(patch.object(ci, 'stop'))
        self.enterContext(patch.object(ci, 'wait_for_gui_page', side_effect=page))
        catalog = self.enterContext(patch.object(ci, 'verify_service_catalog', return_value={'sets': 1}))
        ci.main(['verify'])
        self.assertEqual(len(set(roots)), 2)
        self.assertEqual(len(set(homes)), 2)
        self.assertEqual(catalog.call_count, 2)
        for i, call in enumerate(popen.call_args_list):
            self.assertEqual(call.args[0][:3], [roots[i] / 'pythonw.exe', '-IB', roots[i] / ci.builder.LAUNCHER])
            self.assertIn('--no-browser', call.args[0])
            self.assertEqual(call.kwargs['cwd'], homes[i])
        with zipfile.ZipFile(archive) as built:
            self.assertFalse(any(name.split('/')[1] in ci.PRIVATE for name in built.namelist()))
        self.assertEqual(report['zip_sha256'], ci.desktop.sha256_file(archive))
        archive.write_bytes(b'changed')
        with self.assertRaises(ci.CheckError):
            ci.main(['verify'])
        self.assertEqual(popen.call_count, 2)
