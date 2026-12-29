"""Build both packages offline in a private copy of a prepared OpenWrt SDK."""
from __future__ import annotations

import argparse
from email.parser import BytesParser
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import zlib

import stage


CLI = 'proxy-workbench'
API = CLI + '-api'
DEPS = {
    CLI: {'python3', 'python3-sqlite3', 'python3-cryptography', 'ca-bundle'},
    API: {CLI, 'procd', 'uci'},
}
SCRIPTS = {'usr/bin/proxy-workbench', 'etc/init.d/proxy-workbench'}
CONFIG = 'etc/config/proxy_workbench'
MAX_ARCHIVE = 64 << 20  # one unpacked tar of an .ipk
# The SDK's TCP fakeroot client needs loopback. Bring up only lo inside
# the fresh network namespace, then drop the namespace capabilities.
OFFLINE = [
    'unshare', '--user', '--map-current-user', '--net', '--keep-caps', '--',
    'sh', '-ec', 'ip link set lo up; exec setpriv --inh-caps=-all --ambient-caps=-all -- "$@"',
    'openwrt-build',
]


def run(sdk, *args, capture=False):
    # Fail closed if this build host does not permit network namespaces.
    env = os.environ.copy()
    for key in ('TOPDIR', 'MAKEFLAGS', 'MAKEOVERRIDES', 'MFLAGS', 'MAKEFILES'):
        env.pop(key, None)
    return subprocess.run([*OFFLINE, *args], cwd=sdk, env=env, check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def target(sdk):
    config = (sdk / '.config').read_text('utf-8')
    arches = re.findall(r'^CONFIG_(?:TARGET_)?ARCH_PACKAGES="([\w.+-]+)"$', config, re.M)
    if len(set(arches)) != 1:
        raise ValueError('missing or ambiguous SDK package architecture, prepare .config')
    fmt = 'apk' if 'CONFIG_USE_APK=y' in config.splitlines() else 'ipk'
    index = (sdk / 'tmp/.packageinfo').read_text('utf-8')
    missing = (DEPS[CLI] | DEPS[API]) - {CLI} - set(re.findall(r'^Package: (\S+)$', index, re.M))
    if missing:
        raise ValueError('missing SDK packages: ' + ', '.join(sorted(missing)))
    return dict(architecture=arches[0], format=fmt, sdk_packages=stage.sdk_versions(sdk))


def tar_files(blob):
    # OpenWrt's ipkg-build writes a gzip-compressed tar, including the outer
    # container. Read to gzip EOF for the CRC. Never unpack paths to disk.
    with gzip.GzipFile(fileobj=io.BytesIO(blob)) as stream:
        raw = stream.read(MAX_ARCHIVE + 1)
    if len(raw) > MAX_ARCHIVE or not raw.endswith(bytes(1024)):
        raise ValueError('oversized or incomplete ipk archive')
    files = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as archive:
        for entry in archive:
            path = PurePosixPath(entry.name)
            if path.is_absolute() or '..' in path.parts or path.as_posix() in files:
                raise ValueError('invalid ipk path: ' + entry.name)
            if entry.isdir():
                continue
            if not entry.isfile():
                raise ValueError('unsupported ipk member: ' + entry.name)
            files[path.as_posix()] = archive.extractfile(entry).read(), entry.mode
        if any(raw[archive.offset:]):
            raise ValueError('invalid trailing ipk data')
    return files


def read_ipk(path):
    outer = tar_files(path.read_bytes())
    if (set(outer) != {'debian-binary', 'control.tar.gz', 'data.tar.gz'}
            or outer['debian-binary'][0].strip() != b'2.0'):
        raise ValueError('unsupported OpenWrt ipk container')
    control = tar_files(outer['control.tar.gz'][0])
    if 'control' not in control:
        raise ValueError('missing ipk control')
    fields = BytesParser().parsebytes(control['control'][0])
    if fields.defects or any(len(fields.get_all(k, [])) != 1 for k in
                             ('Package', 'Version', 'Architecture', 'Depends')):
        raise ValueError('missing or ambiguous ipk metadata')
    deps = [x.strip() for x in fields['Depends'].split(',')]
    return fields['Package'], fields['Version'], fields['Architecture'], deps, tar_files(outer['data.tar.gz'][0])


def apk_info(dump):
    # Read only the top-level info block of apk-tools v3 adbdump. Dependency
    # entries may be short scalars or expanded records.
    match = re.search(r'^info:\s*?\n((?:[ \t]+.*\n)+)', dump + '\n', re.M)
    if not match:
        raise ValueError('unsupported apk adbdump output')
    fields, deps = {}, []
    section = None
    for line in match[1].splitlines():
        if line.startswith('  ') and not line.startswith('   '):
            section, _, value = line.strip().partition(':')
            if section in fields:
                raise ValueError('ambiguous apk metadata')
            fields[section] = value.strip().strip('"')
        elif section == 'depends' and line.strip().startswith('- '):
            deps.append(line.strip()[2:].removeprefix('name: ').strip('"'))
    if not all(fields.get(k) for k in ('name', 'version', 'arch')) or not deps:
        raise ValueError('incomplete apk metadata')
    return fields['name'], fields['version'], fields['arch'], deps


def read_apk(sdk, path):
    apk = sdk / 'staging_dir/host/bin/apk'
    if not apk.is_file():
        raise ValueError('APK build requires SDK staging_dir/host/bin/apk with adbdump and extract')
    args = [apk, '--no-network', '--allow-untrusted']
    # Inspect only the just-built local archive. No apk add or host database.
    info = apk_info(run(sdk, *args, 'adbdump', path, capture=True))
    with tempfile.TemporaryDirectory(dir=sdk.parent) as tmp:
        run(sdk, *args, 'extract', '--destination', tmp, '--no-chown', path)
        files = {}
        for file in Path(tmp).rglob('*'):
            if file.is_symlink() or not (file.is_file() or file.is_dir()):
                raise ValueError('unexpected apk member')
            if file.is_file():
                files[file.relative_to(tmp).as_posix()] = file.read_bytes(), stat.S_IMODE(file.stat().st_mode)
        return *info, files


def inspect(sdk, path, target_info, version, release, manifest):
    fmt = target_info['format']
    name, pkgver, arch, deps, files = read_ipk(path) if fmt == 'ipk' else read_apk(sdk, path)
    if name not in DEPS:
        raise ValueError('wrong package name: ' + name)
    versions = {version + '-r' + release}
    arches = {'all', target_info['architecture']}
    if fmt == 'ipk':
        versions.add(version + '-' + release)
        filename = f'{name}_{pkgver}_{arch}.ipk'
    else:
        arches.add('noarch')
        filename = f'{name}-{pkgver}.apk'
    if pkgver not in versions or arch not in arches or path.name != filename:
        raise ValueError('wrong package version, architecture or filename: ' + path.name)
    # The recipe declares simple package names. Never count an alternative,
    # conflict or an unverified version constraint as a required dependency.
    missing = DEPS[name] - set(deps)
    if missing:
        raise ValueError('missing dependencies: ' + ', '.join(sorted(missing)))
    prefix = 'files/usr/' if name == CLI else 'files/etc/'
    expected = {key[6:]: digest for key, digest in manifest.items() if key.startswith(prefix)}
    required = {'usr/bin/proxy-workbench', 'usr/lib/proxy-workbench/runtime.json'} if name == CLI else {
        'etc/init.d/proxy-workbench', CONFIG}
    if not required <= expected.keys():
        raise ValueError('incomplete staged files')
    for key, digest in expected.items():
        if key not in files or hashlib.sha256(files[key][0]).hexdigest() != digest:
            raise ValueError('missing or changed file: ' + key)
        mode = files[key][1]
        if mode != (0o755 if key in SCRIPTS else 0o600 if key == CONFIG else 0o644):
            raise ValueError('wrong mode: ' + key)
    extras = files.keys() - expected.keys()
    if fmt == 'apk':
        extras -= {f'lib/apk/packages/{name}.{suffix}' for suffix in
                   ('list', 'conffiles', 'conffiles_static', 'rusers')}
    if extras:
        raise ValueError('unexpected payload file: ' + min(extras))
    return dict(name=name, version=pkgver, architecture=arch, dependencies=deps,
                file=path.name, bytes=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                verified_files=len(expected), entry_points=sorted(required))


def build(source, out):
    if out.exists() or out.is_symlink():
        raise ValueError('use a new output directory')
    source = source.resolve(strict=True)
    out = out.resolve()
    if out.is_relative_to(source):
        raise ValueError('output must be outside SDK')
    info = target(source)
    if not (source / 'Makefile').is_file() or not (source / 'package').is_dir():
        raise ValueError('expected prepared SDK with Makefile and package directory')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        work = Path(tmp)
        # Keep relative SDK feed links. Never copy in a previous bin tree.
        sdk = work / 'sdk'
        shutil.copytree(source, sdk, symlinks=True,
                        ignore=lambda folder, names: {'bin'} if Path(folder) == source else set())
        for directory in ('package', 'tmp', 'build_dir', 'staging_dir', 'feeds', '.config', 'dl'):
            if (sdk / directory).is_symlink():
                raise ValueError('use a self-contained SDK: ' + directory)
        recipe = sdk / 'package' / CLI
        stage.stage(recipe, '', sdk)
        stage.verify(recipe)
        manifest = json.loads((recipe / 'manifest.json').read_text('utf-8'))
        version = (recipe / 'version.mk').read_text().strip().split(':=')[1]
        release = re.search(r'^PKG_RELEASE:=(\d+)$', (recipe / 'Makefile').read_text(), re.M)[1]
        with (sdk / '.config').open('a', encoding='utf-8') as config:
            config.write('\nCONFIG_PACKAGE_proxy-workbench=m\nCONFIG_PACKAGE_proxy-workbench-api=m\n')
        run(sdk, 'make', 'defconfig')
        if target(sdk) != info:
            raise ValueError('SDK target or runtime changed during defconfig')
        config = (sdk / '.config').read_text().splitlines()
        for name in DEPS:
            if f'CONFIG_PACKAGE_{name}=m' not in config:
                raise ValueError('SDK did not select ' + name)
        # This pure Python recipe has no build dependencies. Rebuilding the
        # router's Python and Rust stacks would require their source caches.
        run(sdk, 'make', 'package/proxy-workbench/compile', 'NO_DEPS=1', 'V=s')
        if target(sdk) != info or stage.inventory(recipe) != manifest:
            raise ValueError('SDK target or staged files changed during build')
        result = work / 'verified'
        result.mkdir()
        packages = {}
        for path in sorted((sdk / 'bin/packages').rglob('proxy-workbench*')):
            if path.suffix not in ('.ipk', '.apk'):
                continue
            if (path.suffix != '.' + info['format'] or path.is_symlink() or not path.is_file()
                    or path.resolve() != path):
                raise ValueError('unexpected package output: ' + path.name)
            item = inspect(sdk, path, info, version, release, manifest)
            if item['name'] in packages:
                raise ValueError('duplicate package: ' + item['name'])
            packages[item['name']] = item
            shutil.copyfile(path, result / path.name)
        if packages.keys() != DEPS.keys():
            raise ValueError('SDK did not produce both packages')
        if packages[CLI]['version'] != packages[API]['version']:
            raise ValueError('package versions disagree')
        report = dict(**info, project_version=stage.__version__, packages=packages,
                      verified='package metadata, dependencies, file hashes and modes')
        (result / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        result.rename(out)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.sdk, args.out), indent=2))
    except (ValueError, OSError, EOFError, tarfile.TarError, zlib.error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'OpenWrt build failed: {exc}\n')
