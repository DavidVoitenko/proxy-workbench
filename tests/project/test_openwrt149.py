"""Model SDK and packages only. Never invoke a real SDK, apk or network namespace."""
import hashlib
import importlib
import json
import os
from pathlib import Path
from runpy import run_path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __version__
from tests.support.offline_guard import offline_network


BUILD = Path(__file__).resolve().parents[2] / 'packaging/openwrt/build.py'
INDEX = """Package: python3
Version: 3.13.4-r1
Package: python3-cryptography
Version: 45.0.2-r2
Package: python3-sqlite3
Package: ca-bundle
Package: procd
Package: uci
"""

# The model writes genuine nested OpenWrt-style tar.gz files. APK is a
# stand-in consumed exclusively by the fixture's adbdump/extract commands.
MODEL = r'''
import io, os, re, tarfile, zipfile
from pathlib import Path

case = os.environ.get('CASE')
recipe = Path('package/proxy-workbench')
assert not Path('bin').exists()
assert 'CONFIG_PACKAGE_proxy-workbench-api=m' in Path('.config').read_text()
assert 'CONFIG_PACKAGE_proxy-workbench=m' in Path('.config').read_text()
out = Path('bin/packages/fixture/base')
out.mkdir(parents=True)
release = re.search(r'^PKG_RELEASE:=(\d+)$', (recipe/'Makefile').read_text(), re.M)[1]
version = (recipe/'version.mk').read_text().strip().split(':=')[1] + '-r' + release
apk = 'CONFIG_USE_APK=y' in Path('.config').read_text()

def archive(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz') as tar:
        for key, (data, mode) in members.items():
            entry = tarfile.TarInfo('./' + key)
            entry.mode = mode
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
    return buf.getvalue()

for name, prefix, deps in [
        ('proxy-workbench', 'usr', ['python3', 'python3-sqlite3', 'ca-bundle', 'python3-cryptography']),
        ('proxy-workbench-api', 'etc', ['proxy-workbench', 'uci', 'procd'])]:
    if case == 'missing' and prefix == 'etc':
        continue
    files = {f.relative_to(recipe/'files').as_posix(): (f.read_bytes(), f.stat().st_mode & 0o777)
             for f in (recipe/'files'/prefix).rglob('*') if f.is_file()}
    if prefix == 'etc':
        if case == 'config':
            del files['etc/config/proxy_workbench']
        if case == 'mode':
            key = 'etc/init.d/proxy-workbench'
            files[key] = (files[key][0], 0o644)
        if case == 'deps':
            deps[-1] += '-wrong'
        if case == 'pin':
            deps[0] += ' (= 0.1.0)'
        if case == 'stale':
            version = '1.0.0-r2'
    elif case == 'cli':
        files['usr/bin/proxy-workbench'] = b'wrong', 0o755
    arch = 'arm_wrong' if case == 'arch' else 'all'
    if apk:
        output = out / f'{name}-{version}.apk'
        with zipfile.ZipFile(output, 'w') as package:
            package.writestr('metadata', f'info:\n  name: {name}\n  version: {version}\n  arch: {arch}\n  depends:\n' +
                             ''.join(f'    - {dep}\n' for dep in deps))
            for key, (data, mode) in files.items():
                entry = zipfile.ZipInfo(key)
                entry.external_attr = mode << 16
                package.writestr(entry, data)
    else:
        output = out / f'{name}_{version}_{arch}.ipk'
        control = (f'Package: {name}\nVersion: {version}\nArchitecture: {arch}\nDepends: ' +
                   ', '.join(deps) + '\n').encode()
        data = archive({'debian-binary': (b'2.0\n', 0o644),
                        'control.tar.gz': (archive({'control': (control, 0o644)}), 0o644),
                        'data.tar.gz': (archive(files), 0o644)})
        output.write_bytes(data[:-4] if case == 'truncated' else data)
        if case == 'duplicate':
            (out.parent / output.name).write_bytes(data)
'''

APK = '''
import sys, zipfile
from pathlib import Path
assert sys.argv[1:3] == ['--no-network', '--allow-untrusted']
with zipfile.ZipFile(sys.argv[-1]) as package:
    if sys.argv[3] == 'adbdump':
        print(package.read('metadata').decode())
    else:
        assert sys.argv[3:5] == ['extract', '--destination']
        for info in package.infolist():
            if info.filename != 'metadata':
                file = Path(package.extract(info, sys.argv[5]))
                file.chmod(info.external_attr >> 16)
'''


@unittest.skipUnless(os.name == 'posix' and shutil.which('make'), 'requires make on POSIX')
class SDKBuild(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.sdk = self.root / 'prepared'
        self.out = self.root / 'output'
        for name in ('package', 'tmp', 'bin/packages', 'staging_dir/host/bin'):
            (self.sdk / name).mkdir(parents=True)
        (self.sdk / 'tmp/.packageinfo').write_text(INDEX)
        (self.sdk / '.config').write_text('CONFIG_TARGET_ARCH_PACKAGES="fixture"\n')
        (self.sdk / 'bin/packages/proxy-workbench-old.ipk').write_bytes(b'old')
        (self.sdk / 'Makefile').write_text('defconfig:\n\t@true\npackage/proxy-workbench/compile:\n'
                                         '\t@test "$(NO_DEPS)" = 1\n'
                                         '\t@"$(PYTHON)" -B model.py\n')
        (self.sdk / 'model.py').write_text(MODEL)
        wrapper = self.root / 'unshare'
        wrapper.write_text('#!/bin/sh\nset -eu\n'
                           'test "$1 $2 $3 $4 $5 $6 $7" = "--user --map-current-user --net --keep-caps -- sh -ec"\n'
                           'test "$8" = \'ip link set lo up; exec setpriv --inh-caps=-all --ambient-caps=-all -- "$@"\'\n'
                           'test "$9" = "openwrt-build"\n'
                           'shift 9\nexec "$@"\n')
        wrapper.chmod(0o755)
        apk = self.sdk / 'staging_dir/host/bin/apk'
        apk.write_text('#!/bin/sh\nexec "$PYTHON" -B - "$@" <<\'EOF\'\n' + APK + '\nEOF\n')
        apk.chmod(0o755)

    def invoke(self, case='', fail=False):
        env = dict(os.environ, HOME=str(self.root), CASE=case, PYTHON=sys.executable,
                   PATH=str(self.root) + os.pathsep + os.environ['PATH'])
        before = (self.sdk / '.config').read_bytes()
        command = [sys.executable, '-B', BUILD]
        if case:
            # Full wheel staging runs in both success cases. Keep only the
            # entry points for the malformed archive matrix.
            command = [sys.executable, '-B', '-c', """
from pathlib import Path
import json, runpy, shutil, sys
sys.path.insert(0, str(Path(sys.argv[1]).parent))
import stage
def small_stage(recipe, version, sdk):
    recipe.mkdir()
    shutil.copyfile(stage.HERE / 'Makefile', recipe / 'Makefile')
    (recipe / 'version.mk').write_text('PKG_VERSION:=3.2.0')
    for key in ('usr/bin/proxy-workbench', 'etc/init.d/proxy-workbench', 'etc/config/proxy_workbench',
                'usr/lib/proxy-workbench/runtime.json'):
        file = recipe / 'files' / key
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text('fixture')
        file.chmod(0o755 if key.endswith('proxy-workbench') else 0o600 if key.endswith('workbench') else 0o644)
    (recipe / 'manifest.json').write_text(json.dumps(stage.inventory(recipe)))
stage.stage = small_stage
sys.argv.pop(0)
runpy.run_path(sys.argv[0], run_name='__main__')
""", BUILD]
        result = subprocess.run([*command, '--sdk', self.sdk, '--out', self.out],
                                cwd=self.root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, timeout=60)
        self.assertEqual(result.returncode == 0, not fail, result.stdout[-1500:])
        self.assertEqual((self.sdk / '.config').read_bytes(), before)
        self.assertEqual(list((self.sdk / 'package').iterdir()), [])
        self.assertTrue((self.sdk / 'bin/packages/proxy-workbench-old.ipk').is_file())
        return result.stdout

    def success(self, fmt):
        self.invoke()
        report = json.loads((self.out / 'report.json').read_text())
        self.assertEqual(report['project_version'], __version__)
        self.assertEqual(report['format'], fmt)
        self.assertEqual(report['architecture'], 'fixture')
        self.assertEqual(report['sdk_packages']['python3-cryptography'], '45.0.2-r2')
        self.assertEqual(set(report['packages']), {'proxy-workbench', 'proxy-workbench-api'})
        for package in report['packages'].values():
            path = self.out / package['file']
            self.assertEqual(path.suffix, '.' + fmt)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), package['sha256'])
            self.assertEqual(path.stat().st_size, package['bytes'])
        self.assertEqual(len(list(self.out.iterdir())), 3)
        self.assertIn('new output', self.invoke(fail=True))

    def test_the_application_still_fits_into_one_ipk(self):
        """The check of the finished package refuses a larger archive, and that would show only at the SDK."""
        with patch.object(sys, 'path', [str(BUILD.parent), str(BUILD.parents[1]), *sys.path]):
            limit = run_path(str(BUILD))['MAX_ARCHIVE']
            package_files = importlib.import_module('package_files')
        blocks = sum(512 + -(-path.stat().st_size // 512) * 512 for path in package_files.files().values())
        self.assertLess(blocks + (4 << 20), limit, 'raise MAX_ARCHIVE in packaging/openwrt/build.py')  # 4 MiB for the dependencies

    def test_ipk(self):
        self.success('ipk')

    def test_apk_tool_contract(self):
        with (self.sdk / '.config').open('a') as config:
            config.write('CONFIG_USE_APK=y\n')
        self.success('apk')

    def test_rejects_bad_results_without_partial_publication(self):
        for case, message in [('missing', 'both packages'), ('stale', 'wrong package version'),
                              ('arch', 'architecture'), ('deps', 'missing dependencies'),
                              ('pin', 'missing dependencies'),
                              ('cli', 'changed file'), ('config', 'changed file'), ('mode', 'wrong mode'),
                              ('duplicate', 'duplicate package'), ('truncated', 'OpenWrt build failed')]:
            with self.subTest(case=case):
                self.assertIn(message, self.invoke(case, fail=True))
                self.assertFalse(self.out.exists())

    def test_rejects_sdk_without_x509_verification(self):
        (self.sdk / 'tmp/.packageinfo').write_text(INDEX.replace('45.0.2-r2', '41.0.7-r1'))
        self.assertIn('python3-cryptography >= 42', self.invoke(fail=True))
        self.assertFalse(self.out.exists())

    def test_incomplete_sdk(self):
        (self.sdk / 'tmp/.packageinfo').write_text(INDEX.replace('Package: procd', ''))
        self.assertIn('missing SDK packages: procd', self.invoke(fail=True))
        self.assertFalse(self.out.exists())
