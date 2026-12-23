"""Build and inspect a local, unsigned macOS Installer product from a trusted .app."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import stat
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from xml.parsers.expat import ExpatError

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_macos as mac
from proxy_workbench.base.branding import PRODUCT_VERSION

BUNDLE = mac.APP_NAME + '.app'
IDENTIFIER = 'org.proxyworkbench.app'
COMPONENT = 'application.pkg'
LOCATION = '/Applications'
MIN_OS = mac.tray_helper.MIN_MACOS_VERSION
BuildError = mac.BuildError


def tool(command, *args):
    env = {key: os.environ[key] for key in ('HOME', 'TMPDIR') if key in os.environ}
    env.update(PATH='/usr/bin:/usr/sbin:/bin:/sbin', LC_ALL='C')
    result = subprocess.run([command, *map(str, args)], capture_output=True, text=True,
                            timeout=300, env=env)
    if result.returncode:
        raise BuildError(f'{command} failed ({result.returncode}): {result.stderr.strip()}')
    return result.stdout


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def inventory(app):
    """Record the tree without following links into duplicate PyInstaller subtrees."""
    if app.name != BUNDLE or app.is_symlink() or not app.is_dir():
        raise BuildError(f'Expected a directory named {BUNDLE}.')
    root = app.resolve()
    entries = {}
    for path in (app, *app.rglob('*')):
        name = path.relative_to(app.parent).as_posix()
        info = path.lstat()
        mode = info.st_mode
        if stat.S_ISLNK(mode):
            value = os.readlink(path)
            if os.path.isabs(value) or not path.resolve(strict=True).is_relative_to(root):
                raise BuildError(f'Unsafe link: {name}')
        elif mode & (stat.S_ISUID | stat.S_ISGID | stat.S_IWOTH):
            raise BuildError(f'Unsafe permissions: {name}')
        elif stat.S_ISREG(mode) and info.st_nlink == 1:
            value = digest(path)
        elif stat.S_ISDIR(mode):
            value = None
        else:
            raise BuildError(f'Unexpected file type or hard link: {name}')
        entries[name] = (mode, value)
    return entries


def verify_app(app, arch, entries):
    with (app / 'Contents' / 'Info.plist').open('rb') as stream:
        info = plistlib.load(stream)
    required = dict(CFBundleIdentifier=IDENTIFIER, CFBundleExecutable=mac.APP_NAME,
                    CFBundlePackageType='APPL', CFBundleShortVersionString=PRODUCT_VERSION,
                    CFBundleVersion=PRODUCT_VERSION, LSMinimumSystemVersion=MIN_OS)
    for key, value in required.items():
        if not isinstance(info, dict) or info.get(key) != value:
            raise BuildError(f'Expected {key} = {value} in Info.plist.')
    mac.verify_bundle(app)
    launcher = mac.bundle_executable(app)
    if launcher.resolve() != launcher or not os.access(launcher, os.X_OK):
        raise BuildError('The launcher is redirected or not executable.')
    for name, (mode, _) in entries.items():
        path = app.parent / name
        if stat.S_ISREG(mode) and (mode & 0o111 or path.suffix in ('.dylib', '.so')):
            if tool('/usr/bin/lipo', '-archs', path).split() != [arch]:
                raise BuildError(f'Expected only {arch} in {name}.')


def build_product(work, app, arch):
    root = work / 'root'
    root.mkdir()
    root.chmod(0o755)
    tool('/usr/bin/ditto', app, root / BUNDLE)
    components = work / 'components.plist'
    components.write_bytes(plistlib.dumps([dict(
        RootRelativeBundlePath=BUNDLE, BundleIsRelocatable=False,
        BundleHasStrictIdentifier=True, BundleIsVersionChecked=True,
        BundleOverwriteAction='upgrade')]))
    component = work / COMPONENT
    tool('/usr/bin/pkgbuild', '--root', root, '--install-location', LOCATION,
         '--identifier', IDENTIFIER, '--version', PRODUCT_VERSION,
         '--component-plist', components, '--ownership', 'recommended', component)
    requirements = work / 'requirements.plist'
    requirements.write_bytes(plistlib.dumps(dict(arch=[arch], os=[MIN_OS])))
    distribution = work / 'Distribution'
    tool('/usr/bin/productbuild', '--synthesize', '--product', requirements,
         '--package', component, distribution)
    product = work / 'test.pkg'
    tool('/usr/bin/productbuild', '--distribution', distribution,
         '--package-path', work, product)
    return product


def verify_metadata(distribution, package, arch):
    options = distribution.findall('options')
    versions = distribution.findall('volume-check/allowed-os-versions/os-version')
    refs = distribution.findall('.//pkg-ref')
    sources = [ref for ref in refs if (ref.text or '').strip()]
    if (distribution.tag != 'installer-gui-script' or len(options) != 1
            or options[0].get('hostArchitectures') != arch or options[0].get('require-scripts') != 'false'
            or distribution.find('.//script') is not None
            or len(versions) != 1 or versions[0].get('min') != MIN_OS
            or any(ref.get('id') != IDENTIFIER for ref in refs)
            or len(sources) != 1 or sources[0].text != '#' + COMPONENT
            or sources[0].get('version') != PRODUCT_VERSION):
        raise BuildError('Unexpected Installer distribution or architecture.')
    required = {'identifier': IDENTIFIER, 'version': PRODUCT_VERSION,
                'install-location': LOCATION, 'relocatable': 'false', 'postinstall-action': 'none'}
    if (package.tag != 'pkg-info' or any(package.get(k) != v for k, v in required.items())
            or package.find('.//scripts') is not None or package.findall('relocate/*')
            or package.findall('update-bundle/*') or package.findall('atomic-update-bundle/*')):
        raise BuildError('Unexpected component identity, install location or scripts.')
    for parent, path in ((distribution, BUNDLE), (package, './' + BUNDLE)):
        bundles = parent.findall('.//bundle[@path]')
        if (len(bundles) != 1 or bundles[0].get('path') != path
                or bundles[0].get('id') != IDENTIFIER
                or bundles[0].get('CFBundleVersion') != PRODUCT_VERSION
                or bundles[0].get('CFBundleShortVersionString') != PRODUCT_VERSION):
            raise BuildError('Unexpected application bundle or version.')
    for tag in ('upgrade-bundle', 'strict-identifier', 'bundle-version'):
        if [b.get('id') for b in package.findall(f'{tag}/bundle')] != [IDENTIFIER]:
            raise BuildError(f'Expected {tag} for {IDENTIFIER}.')


def verify_product(product, arch, entries):
    # Only expand the freshly built product in our private temporary directory.
    expanded = product.parent / 'expanded'
    tool('/usr/sbin/pkgutil', '--expand-full', product, expanded)
    component = expanded / COMPONENT
    payload = component / 'Payload'
    for folder, expected in ((expanded, {'Distribution', COMPONENT}),
                             (component, {'PackageInfo', 'Bom', 'Payload'}), (payload, {BUNDLE})):
        if folder.is_symlink() or {p.name for p in folder.iterdir()} != expected:
            raise BuildError(f'Unexpected package contents in {folder.name}.')
    verify_metadata(ET.parse(expanded / 'Distribution').getroot(),
                    ET.parse(component / 'PackageInfo').getroot(), arch)
    if inventory(payload / BUNDLE) != entries:
        raise BuildError('Expanded payload differs from the original application.')
    # The receipt must describe exactly this tree, owned by root:wheel.
    bom = tool('/usr/bin/lsbom', '-p', 'fmug', component / 'Bom').splitlines()
    expected = ['.\t40755\t0\t0', *(f'./{name}\t{mode:o}\t0\t0' for name, (mode, _) in entries.items())]
    if sorted(bom) != sorted(expected):
        raise BuildError('Installer bill of materials differs from the application or ownership policy.')


def build_test_package(app, dist, arch):
    if sys.platform != 'darwin' or arch not in mac.SUPPORTED_ARCHES:
        raise BuildError('A macOS build host and a supported architecture are required.')
    entries = inventory(app)
    app = app.resolve()
    dist = dist.resolve()
    if dist.is_relative_to(app):
        raise BuildError('The output directory must be outside the application.')
    verify_app(app, arch, entries)
    dist.mkdir(parents=True, exist_ok=True)
    target = dist / f'proxy-workbench-{PRODUCT_VERSION}-macos-{arch}-unsigned-test.pkg'
    with tempfile.TemporaryDirectory(dir=dist) as temp:
        product = build_product(Path(temp), app, arch)
        verify_product(product, arch, entries)
        checksum = digest(product)
        # Publish only a complete package, without replacing an earlier result.
        os.link(product, target)
    return dict(path=str(target), sha256=checksum, bundle_id=IDENTIFIER, version=PRODUCT_VERSION,
                arch=arch, install_path=f'{LOCATION}/{BUNDLE}', payload_entries=len(entries),
                structure_verified=True, signed=False, notarized=False, release_ready=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--app', type=Path, required=True)
    parser.add_argument('--dist', type=Path, required=True)
    parser.add_argument('--arch', choices=mac.SUPPORTED_ARCHES, required=True)
    parser.add_argument('--test-unsigned', action='store_true', help='local inspection only')
    args = parser.parse_args(argv)
    if not args.test_unsigned:
        print('Release disabled. Developer ID Installer signing and product notarization '
              'are unavailable here. Use --test-unsigned for local inspection only.', file=sys.stderr)
        return 3
    try:
        report = build_test_package(args.app, args.dist, args.arch)
    except (BuildError, OSError, ValueError, RuntimeError, plistlib.InvalidFileException,
            ExpatError, ET.ParseError, subprocess.SubprocessError) as exc:
        print(f'Package build failed: {exc}', file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
