"""Build a self-contained OpenWrt SDK package directory without installing anything."""
from __future__ import annotations

import argparse
import base64
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'packaging'))
sys.path.insert(0, str(ROOT))
import verify_wheel
from proxy_workbench import __version__, portable_wheels


def project_wheel(work):
    """Let the project's build backend assemble its normal wheel in a clean tree."""
    project = tomllib.loads((ROOT / 'pyproject.toml').read_text('utf-8'))
    if project['project']['version'] != __version__ or not re.fullmatch(r'\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?', __version__):
        raise ValueError('inconsistent version')
    files = [ROOT / name for name in ('pyproject.toml', 'LICENSE', 'README.md')]
    files.extend((ROOT / 'proxy_workbench').glob('*.py'))
    setup = project['tool']['setuptools']
    for package, names in setup['package-data'].items():
        folder = ROOT / setup['package-dir'].get(package, package.replace('.', '/'))
        files.extend(folder / name for name in names)
    source = work / 'source'
    for path in files:
        dest = source / path.relative_to(ROOT)
        if path.is_symlink() or not path.is_file() or path.resolve() != path:
            raise ValueError('invalid project file')
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
    subprocess.run([sys.executable, '-B', '-m', 'pip', '--isolated', '--disable-pip-version-check',
                    'wheel', '--no-index', '--no-deps', '--no-build-isolation', '--no-cache-dir',
                    '--wheel-dir', str(work), '.'], cwd=source, check=True,
                   env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
    wheel, = work.glob('*.whl')
    verify_wheel.verify(wheel)
    info, layout = portable_wheels._wheel_metadata(wheel.read_bytes())
    if (info['Name'] != 'proxy-workbench' or info['Version'] != __version__
            or layout['Root-Is-Purelib'] != 'true' or layout['Tag'] != 'py3-none-any'):
        raise ValueError('wrong application wheel')
    return wheel, project['project']


def sdk_versions(sdk):
    """Resolve the target packages from the prepared SDK, never the build host."""
    index = Path(sdk) / 'tmp/.packageinfo'
    packages = {}
    current = None
    with index.open(encoding='utf-8') as stream:
        for line in stream:
            if line.startswith('Package: '):
                current = line.split(':', 1)[1].strip()
            elif line.startswith('Version: ') and current in ('python3', 'python3-cryptography'):
                value = line.split(':', 1)[1].strip()
                if current in packages or not re.fullmatch(r'\d+\.\d+\.\d+(?:-r?\d+)?', value):
                    raise ValueError('ambiguous or unsupported SDK package version: ' + current)
                packages[current] = value
                current = None
    for name in ('python3', 'python3-cryptography'):
        if name not in packages:
            raise ValueError('prepare SDK package feeds first: missing ' + name)
    # The launcher and TLS checks require cryptography.x509.verification.
    if int(packages['python3-cryptography'].split('.', 1)[0]) < 42:
        raise ValueError('python3-cryptography >= 42 required for X.509 verification')
    return packages


def vendor(lib, project, version, sdk_packages):
    """Only recorded, hash-checked files of pure Python dependencies can cross to the router."""
    requirements, specifiers, _, utils, _ = portable_wheels._pep()
    target = dict(sys_platform='linux', platform_system='Linux', os_name='posix',
                  python_version=version, python_full_version=version + '.0', platform_python_implementation='CPython')
    pending = [requirements.Requirement(text) for text in project['dependencies']]
    versions = {}
    while pending:
        req = pending.pop()
        name = utils.canonicalize_name(req.name)
        if name == 'cryptography':
            pin, = req.specifier
            if pin.operator != '==':
                raise ValueError('expected pinned cryptography')
            native = (sdk_packages['python3-cryptography'].split('-', 1)[0]
                      if sdk_packages else pin.version)
            continue
        if name == 'keyring':
            # No desktop keyring service in this headless package.
            continue
        dist = metadata.distribution(name)
        if not req.specifier.contains(dist.version) or not specifiers.SpecifierSet(
                dist.metadata.get('Requires-Python', '')).contains(version):
            raise ValueError('incompatible build dependency: ' + name)
        if name in versions:
            continue
        versions[name] = dist.version
        wheel = dist.read_text('WHEEL') or ''
        if ('Root-Is-Purelib: true' not in wheel or not re.search(r'^Tag: py3-none-any$', wheel, re.M)):
            raise ValueError('native dependency must come from the target SDK: ' + name)
        for text in dist.requires or ():
            dep = requirements.Requirement(text)
            if not dep.marker or any(dep.marker.evaluate(dict(target, extra=e)) for e in ('', *req.extras)):
                pending.append(dep)
        for entry in dist.files or ():
            top = entry.parts[0]
            if top == '..' or '__pycache__' in entry.parts:
                continue  # installer-generated scripts and host bytecode
            if top.endswith('.dist-info'):
                if entry.parts[1] not in ('METADATA', 'WHEEL', 'licenses', 'LICENSE', 'LICENSE.txt', 'LICENSE.md'):
                    continue  # no direct_url.json, installation paths or host entry points
            if (entry.is_absolute() or '..' in entry.parts or not entry.hash or entry.hash.mode != 'sha256'
                    or entry.suffix in ('.so', '.dylib', '.pyd', '.exe', '.pyc', '.pth')):
                raise ValueError('unsupported dependency file: ' + name)
            source = Path(dist.locate_file(entry))
            if source.is_symlink() or not source.is_file():
                raise ValueError('invalid dependency file: ' + name)
            data = source.read_bytes()
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip('=')
            if digest != entry.hash.value or len(data) != entry.size:
                raise ValueError('dependency RECORD mismatch: ' + name)
            destination = lib / entry
            destination.parent.mkdir(exist_ok=True, parents=True)
            with destination.open('xb') as handle:
                handle.write(data)
    return dict(python=version, cryptography=native, sdk_packages=sdk_packages,
                packages=versions, version=__version__)


def inventory(folder):
    files = {}
    for path in sorted(folder.rglob('*')):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError('unexpected link or special file')
        if path.is_file() and path != folder / 'manifest.json':
            files[path.relative_to(folder).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return files


def verify(folder):
    expected = json.loads((folder / 'manifest.json').read_text('utf-8'))
    if not expected or inventory(folder) != expected:
        raise ValueError('staged package changed')
    for script in ('usr/bin/proxy-workbench', 'etc/init.d/proxy-workbench'):
        if not os.access(folder / 'files' / script, os.X_OK):
            raise ValueError('script is not executable: ' + script)
    return dict(files=len(expected), bytes=sum((folder / path).stat().st_size for path in expected),
                version=__version__)


def stage(folder, version, sdk=''):
    if folder.exists() or folder.is_symlink():
        raise ValueError('output must be new')
    sdk_packages = sdk_versions(sdk) if sdk else {}
    if sdk_packages:
        target = '.'.join(sdk_packages['python3'].split('.')[:2])
        if version and version != target:
            raise ValueError('TARGET_PYTHON disagrees with SDK')
        version = target
    elif not version:
        version = f'{sys.version_info.major}.{sys.version_info.minor}'
    if not re.fullmatch(r'3\.[0-9]{2}', version):
        raise ValueError('use target Python major.minor')
    project = tomllib.loads((ROOT / 'pyproject.toml').read_text('utf-8'))['project']
    if not portable_wheels._pep()[1].SpecifierSet(project['requires-python']).contains(version):
        raise ValueError('target Python unsupported by project')
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        work = Path(tmp).resolve()
        wheel, project = project_wheel(work)
        staged = work / 'package'
        lib = staged / 'files/usr/lib/proxy-workbench'
        lib.mkdir(parents=True)
        with zipfile.ZipFile(wheel) as archive:
            archive.extractall(lib)  # all members checked by portable_wheels._wheel_metadata
        runtime = vendor(lib, project, version, sdk_packages)
        (lib / 'runtime.json').write_text(json.dumps(runtime, sort_keys=True) + '\n', encoding='utf-8')
        launcher = staged / 'files/usr/bin/proxy-workbench'
        launcher.parent.mkdir()
        shutil.copyfile(HERE / 'launcher.py', launcher)
        launcher.chmod(0o755)
        for name, destination, mode in (
                ('proxy-workbench.init', 'etc/init.d/proxy-workbench', 0o755),
                ('proxy_workbench.config', 'etc/config/proxy_workbench', 0o600)):
            path = staged / 'files' / destination
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(HERE / name, path)
            path.chmod(mode)
        # A restrictive umask on the SDK host must not make the application
        # unreadable to the service account after packaging.
        for path in (lib, *lib.rglob('*')):
            path.chmod(0o755 if path.is_dir() else 0o644)
        for name in ('Makefile', 'stop_for_upgrade.py'):
            shutil.copyfile(HERE / name, staged / name)
        shutil.copyfile(ROOT / 'LICENSE', staged / 'LICENSE')
        pkg_version = re.sub(r'(a|b|rc)(\d+)$', lambda m: '_' + {'a':'alpha','b':'beta','rc':'rc'}[m[1]] + m[2], __version__)
        (staged / 'version.mk').write_text('PKG_VERSION:=' + pkg_version + '\n', encoding='ascii')
        (staged / 'manifest.json').write_text(json.dumps(inventory(staged), sort_keys=True) + '\n', encoding='utf-8')
        if folder.exists() or folder.is_symlink():
            raise ValueError('output must be new')
        staged.rename(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True)
    parser.add_argument('--target-python', default='')
    parser.add_argument('--sdk', default='')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    if not args.out:
        parser.error('OUT must name a package directory')
    target = Path(args.out).absolute()
    if not args.verify:
        stage(target, args.target_python, args.sdk)
    print(json.dumps(verify(target), sort_keys=True))


if __name__ == '__main__':
    main()
