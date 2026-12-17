"""Write package manager manifests for a release that was already built and verified here.

    python packaging/package_managers.py --dist dist --out build/package-managers
    python packaging/package_managers.py --dist dist --out out --target winget --target scoop

What goes in is a local folder with the build manifests that
``build_windows.py`` and ``build_macos.py`` wrote next to the artifacts.  Every
artifact is re-hashed and its signature re-checked through
``verify_release.verify_manifest`` before a single digest is copied into a
package manager manifest, and once more right before the files are written.

What comes out is text for a human to review and submit:

* winget: the three-file multi-file manifest for the per-user Inno Setup
  installer (``*-windows-x64-setup.exe``);
* Scoop: a manifest for the portable zip with the CLI on PATH and a GUI
  shortcut;
* Homebrew: a cask draft, only when every macOS disk image and the app inside
  it carry a verified Developer ID signature and a stapled notarization ticket.
  An unsigned or unnotarized macOS build is refused, never written as a cask.

Nothing is downloaded, uploaded, committed or submitted.  No value from the
command line reaches the output unless it matches a strict pattern: URLs are
derived from ``branding.PROJECT_URL`` and the release tag, never passed in.
If any requested target cannot be produced, nothing is written at all.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import struct
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# `packaging` is also an installed distribution, so this directory is imported
# by path rather than as a package.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from proxy_workbench import branding, desktop
import verify_release

PRODUCT = 'proxy-workbench'
APP_NAME = 'Proxy Workbench'
APP_BUNDLE = 'Proxy Workbench.app'
PUBLISHER = 'Proxy Workbench contributors'
GUI_EXE = 'proxy-workbench-gui.exe'
CLI_EXE = 'proxy-workbench-cli.exe'
CLI_ALIAS = 'proxy-workbench'
PORTABLE_README = 'portable-README.txt'
MAC_ARCHES = ('arm64', 'x86_64')
TARGETS = ('winget', 'scoop', 'homebrew')
WINGET_MANIFEST_VERSION = '1.6.0'
WINGET_LOCALE = 'en-US'
DEFAULT_PACKAGE_ID = 'ProxyWorkbench.ProxyWorkbench'
ISS_PATH = ROOT / 'packaging' / 'windows-installer.iss'
MAX_MANIFEST_BYTES = 1 << 20
PE_MACHINE_AMD64 = 0x8664
PE_SUBSYSTEMS = {2: 'windows-gui', 3: 'windows-console'}

VERSION_RE = re.compile(r'(?:0|[1-9][0-9]{0,4})\.(?:0|[1-9][0-9]{0,4})\.(?:0|[1-9][0-9]{0,4})')
SHA256_RE = re.compile(r'[0-9a-f]{64}')
PACKAGE_ID_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9-]{0,31}\.[A-Za-z0-9][A-Za-z0-9-]{0,31}')
WINDOWS_DEVICE_RE = re.compile(r'CON|PRN|AUX|NUL|(?:COM|LPT)[1-9]', re.I)
GUID_RE = re.compile(r'\{[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}\}')
FILE_NAME_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._ -]{0,127}')
URL_RE = re.compile(r'https://[A-Za-z0-9.-]+(?:/[A-Za-z0-9._~-]+)+')
# Plain prose for descriptions: no quotes, backslashes, '#', braces or controls,
# so the text means the same thing in YAML, JSON and a Ruby string literal.
TEXT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ,.;:()+/'-]{0,255}")
AUTHORITY_RE = re.compile(r'Developer ID Application: [A-Za-z0-9 .,()&-]{1,120}')


class PackageManagerError(Exception):
    """The release folder does not prove what a package manifest would claim."""


def _strict(value, pattern, what):
    """Return ``value`` only if the whole of it matches ``pattern``."""
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise PackageManagerError(f'{what} has an unexpected value: {value!r}')
    return value


# --------------------------------------------------------------------------
# facts the generator relies on, read from the files that define them
# --------------------------------------------------------------------------

def installer_facts(iss_path=ISS_PATH):
    """What the Inno Setup script promises, checked against what this module assumes.

    If the installer script changes its file names, its scope or its
    architecture, the generator stops instead of describing a different setup.
    """
    text = Path(iss_path).read_text(encoding='utf-8')

    def one(pattern, what):
        found = re.findall(pattern, text, re.M)
        if len(found) != 1:
            raise PackageManagerError(f'windows-installer.iss: expected exactly one {what}')
        return found[0]

    facts = dict(
        app_id=one(r'^AppId=\{(\{[0-9A-Fa-f-]{36}\})\s*$', 'AppId'),
        gui=one(r'^#define AppExeName "([^"\r\n]+)"\s*$', 'AppExeName'),
        cli=one(r'^#define AppCliExeName "([^"\r\n]+)"\s*$', 'AppCliExeName'),
        output=one(r'^OutputBaseFilename=(\S+)\s*$', 'OutputBaseFilename'),
        privileges=one(r'^PrivilegesRequired=(\S+)\s*$', 'PrivilegesRequired'),
        arches=one(r'^ArchitecturesAllowed=(\S+)\s*$', 'ArchitecturesAllowed'),
        publisher=one(r'^#define AppPublisher "([^"\r\n]+)"\s*$', 'AppPublisher'),
    )
    expected = dict(gui=GUI_EXE, cli=CLI_EXE, output=f'{PRODUCT}-{{#ProductVersion}}-windows-x64-setup',
                    privileges='lowest', arches='x64compatible', publisher=PUBLISHER)
    for key, value in expected.items():
        if facts[key] != value:
            raise PackageManagerError(
                f'windows-installer.iss changed: {key} is {facts[key]!r}, the generator expects {value!r}')
    facts['app_id'] = _strict(facts['app_id'].upper(), GUID_RE, 'AppId')
    # Inno Setup registers the uninstall entry under "<AppId>_is1".
    facts['product_code'] = facts['app_id'] + '_is1'
    return facts


def project_facts(pyproject=ROOT / 'pyproject.toml', license_file=ROOT / 'LICENSE'):
    """Description and license from the project, held to the plain-text pattern."""
    import tomllib
    data = tomllib.loads(Path(pyproject).read_text(encoding='utf-8'))
    first = Path(license_file).read_text(encoding='utf-8').splitlines()[0].strip()
    if first != 'MIT License':
        raise PackageManagerError(f'LICENSE starts with {first!r}; only MIT is mapped to an identifier')
    return project_description(data['project']['description'])


def project_description(description):
    description = _strict(description, TEXT_RE, 'description')
    # Homebrew and winget want one short sentence without a trailing period.
    short = _strict(description.split(',')[0].strip().rstrip('.'), TEXT_RE, 'short description')
    homepage = _strict(branding.PROJECT_URL, URL_RE, 'PROJECT_URL')
    return dict(description=description, short=short, license='MIT', homepage=homepage)


def release_url(version, name):
    """Where a GitHub release of tag ``v<version>`` serves ``name``; never taken from input."""
    url = f'{branding.PROJECT_URL}/releases/download/v{version}/{name}'
    return _strict(url, URL_RE, 'release URL')


# --------------------------------------------------------------------------
# reading a verified release folder
# --------------------------------------------------------------------------

def _regular_file(path, what):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise PackageManagerError(f'{what} must be a regular file: {path.name}')
    return path


def load_verified(directory, manifest_name, *, version, platform, runner=None, finder=None,
                  require_notarized=False):
    """A build manifest whose every artifact was re-hashed and re-checked just now."""
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise PackageManagerError(f'{directory} must be a local folder, not a link')
    path = _regular_file(directory / manifest_name, 'the build manifest')
    if path.stat().st_size > MAX_MANIFEST_BYTES:
        raise PackageManagerError(f'{manifest_name} is too large to be a build manifest')
    try:
        manifest = json.loads(path.read_text(encoding='utf-8'))
    except (UnicodeError, ValueError) as exc:
        raise PackageManagerError(f'{manifest_name} is not valid JSON: {exc}') from None
    if not isinstance(manifest, dict) or manifest.get('version') != version:
        raise PackageManagerError(
            f'{manifest_name} is for version {manifest.get("version") if isinstance(manifest, dict) else None!r}, '
            f'not {version}')
    report = verify_release.verify_manifest(manifest, directory, platform=platform, runner=runner,
                                            finder=finder, require_notarized=require_notarized)
    if not report['ok']:
        problems = [f"{item.get('name', '?')}: {item['problem']}" for item in report['results'] if not item['ok']]
        if report.get('problem'):
            problems.append(report['problem'])
        raise PackageManagerError(f'{manifest_name} did not verify: ' + '; '.join(problems))
    entries = {}
    for entry in manifest['artifacts']:
        _strict(entry['name'], FILE_NAME_RE, 'artifact name')
        entries[entry['name']] = dict(entry, sha256=_strict(entry['sha256'], SHA256_RE, 'sha256'))
    return manifest, entries


def pe_info(head):
    """(machine, subsystem) from the first bytes of a PE image, or None."""
    if len(head) < 0x40 or head[:2] != b'MZ':
        return None
    offset = struct.unpack_from('<I', head, 0x3C)[0]
    rest = head[offset:offset + 0x100]
    if offset < 0x40 or len(rest) < 0x60 or rest[:4] != b'PE\0\0':
        return None
    machine = struct.unpack_from('<H', rest, 4)[0]
    magic = struct.unpack_from('<H', rest, 0x18)[0]
    if magic not in (0x10B, 0x20B) or (machine == PE_MACHINE_AMD64 and magic != 0x20B):
        return None
    return machine, PE_SUBSYSTEMS.get(struct.unpack_from('<H', rest, 0x18 + 68)[0])


def inspect_portable_zip(path, expected):
    """The portable zip holds exactly the verified GUI and CLI binaries and the note.

    ``expected`` maps each executable name to the digest its standalone file
    verified with: a zip with a different binary inside is a different release.
    """
    wanted = {GUI_EXE: 'windows-gui', CLI_EXE: 'windows-console'}
    try:
        with zipfile.ZipFile(path) as archive:
            items = archive.infolist()
            names = [item.filename for item in items]
            if sorted(names) != sorted([GUI_EXE, CLI_EXE, PORTABLE_README]):
                raise PackageManagerError(f'{Path(path).name} must contain exactly {GUI_EXE}, {CLI_EXE} '
                                          f'and {PORTABLE_README} at its root, found {names}')
            for item in items:
                if item.flag_bits & 0x1 or item.is_dir() or stat.S_ISLNK(item.external_attr >> 16):
                    raise PackageManagerError(f'{item.filename} in the portable zip is not a plain file')
                if item.filename not in wanted:
                    continue
                digest = hashlib.sha256()
                head = b''
                with archive.open(item) as handle:
                    for block in iter(lambda: handle.read(1 << 20), b''):
                        if len(head) < 0x10000:
                            head += block[:0x10000 - len(head)]
                        digest.update(block)
                if digest.hexdigest() != expected[item.filename]:
                    raise PackageManagerError(
                        f'{item.filename} inside the portable zip differs from the verified {item.filename}')
                info = pe_info(head)
                if info != (PE_MACHINE_AMD64, wanted[item.filename]):
                    raise PackageManagerError(
                        f'{item.filename} inside the portable zip is not an x64 {wanted[item.filename]} program')
    except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
        raise PackageManagerError(f'{Path(path).name} cannot be read as a zip: {exc}') from None


def windows_release(directory, version, *, runner=None, finder=None):
    """The verified Windows artifacts for one version, or an explanation why not."""
    names = dict(gui=GUI_EXE, cli=CLI_EXE,
                 portable=f'{PRODUCT}-{version}-windows-x64-portable.zip',
                 setup=f'{PRODUCT}-{version}-windows-x64-setup.exe')
    manifest_name = f'{PRODUCT}-{version}-windows-x64.manifest.json'
    manifest, entries = load_verified(directory, manifest_name, version=version, platform='win32',
                                      runner=runner, finder=finder)
    unknown = sorted(set(entries) - set(names.values()))
    if unknown:
        raise PackageManagerError(f'{manifest_name} lists unexpected artifacts: {unknown}')
    for key in ('gui', 'cli', 'portable'):
        if names[key] not in entries:
            raise PackageManagerError(f'{manifest_name} has no {names[key]}')
    if manifest.get('subsystems') != {GUI_EXE: 'windows-gui', CLI_EXE: 'windows-console'}:
        raise PackageManagerError(f'{manifest_name} does not record a windowed GUI and a console CLI')
    if entries[names['portable']].get('kind') != 'windows-portable':
        raise PackageManagerError(f'{names["portable"]} is not recorded as a Windows portable zip')
    inspect_portable_zip(Path(directory) / names['portable'],
                         {GUI_EXE: entries[GUI_EXE]['sha256'], CLI_EXE: entries[CLI_EXE]['sha256']})
    setup = entries.get(names['setup'])
    if setup is not None:
        installer = manifest.get('installer')
        if (setup.get('kind') != 'windows-executable' or not isinstance(installer, dict)
                or installer.get('built') is not True or installer.get('per_user') is not True):
            raise PackageManagerError(f'{names["setup"]} is not recorded as the per-user installer')
        with open(Path(directory) / names['setup'], 'rb') as handle:
            if pe_info(handle.read(0x10000)) is None:
                raise PackageManagerError(f'{names["setup"]} is not a Windows program')
    return dict(names=names, entries=entries, setup=setup)


def macos_release(directory, version, *, runner=None, finder=None, skip_unnotarized=False):
    """Only verified, signed and notarized images can enter a cask.

    The release workflow can omit the whole cask for an explicitly unnotarized
    build. It still verifies every artifact, signature and ticket claim.
    """
    directory = Path(directory)
    found = {}
    authorities = set()
    skipped = False
    for arch in MAC_ARCHES:
        manifest_name = f'{PRODUCT}-{version}-macos-{arch}.manifest.json'
        if not (directory / manifest_name).exists() and not (directory / manifest_name).is_symlink():
            continue
        manifest, entries = load_verified(directory, manifest_name, version=version, platform='darwin',
                                          runner=runner, finder=finder, require_notarized=not skip_unnotarized)
        if manifest.get('arch') != arch:
            raise PackageManagerError(f'{manifest_name} records arch {manifest.get("arch")!r}, not {arch}')
        dmg_name = f'{PRODUCT}-{version}-macos-{arch}.dmg'
        allowed = {dmg_name, f'{PRODUCT}-{version}-macos-{arch}.zip'}
        if set(entries) != allowed:
            raise PackageManagerError(f'{manifest_name} must list {dmg_name} and the matching zip')
        dmg = entries[dmg_name]
        signature = dmg.get('signature') or {}
        bundle = manifest.get('bundle') or {}
        if skip_unnotarized and bundle.get('notarized') is False:
            skipped = True
            continue
        if (not signature.get('signed') or signature.get('kind') != 'codesign' or dmg.get('notarized') is not True
                or bundle.get('name') != APP_BUNDLE or bundle.get('notarized') is not True
                or (bundle.get('signature') or {}).get('authority') != signature.get('authority')):
            raise PackageManagerError(f'{dmg_name} is not a signed and notarized disk image of {APP_BUNDLE}')
        authorities.add(_strict(signature.get('authority'), AUTHORITY_RE, 'signing authority'))
        found[arch] = dict(name=dmg_name, sha256=dmg['sha256'])
    if skipped:
        return None
    if not found:
        raise PackageManagerError(f'no {PRODUCT}-{version}-macos-<arch>.manifest.json in {directory}')
    if len(authorities) != 1:
        raise PackageManagerError('the macOS disk images are signed by different publishers')
    return found


# --------------------------------------------------------------------------
# rendering: fixed templates, every inserted value already pattern-checked
# --------------------------------------------------------------------------

def _yaml(pairs):
    """Flat YAML from (key, value) pairs; strings are double-quoted and pattern-checked upstream."""
    lines = []
    for key, value in pairs:
        if isinstance(value, list):
            lines.append(f'{key}:')
            for item in value:
                first = True
                for inner_key, inner_value in item:
                    lines.append(f'{"- " if first else "  "}{inner_key}: {json.dumps(inner_value)}')
                    first = False
        else:
            lines.append(f'{key}: {json.dumps(value)}')
    return '\n'.join(lines) + '\n'


def winget_identifier(package_id):
    _strict(package_id, PACKAGE_ID_RE, 'package identifier')
    if any(WINDOWS_DEVICE_RE.fullmatch(part) for part in package_id.split('.')):
        raise PackageManagerError('Reserved Windows device name in package identifier')
    return package_id


def render_winget(version, windows, project, installer, package_id=DEFAULT_PACKAGE_ID):
    package_id = winget_identifier(package_id)
    setup = windows['setup']
    if setup is None:
        raise PackageManagerError('winget needs the per-user setup; the build manifest has no installer')
    header = ('# Generated by packaging/package_managers.py from a verified local release.\n'
              f'# yaml-language-server: $schema=https://aka.ms/winget-manifest.{{kind}}.{WINGET_MANIFEST_VERSION}.schema.json\n')
    common = [('PackageIdentifier', package_id), ('PackageVersion', version)]
    files = {}
    files[f'{package_id}.yaml'] = header.replace('{kind}', 'version') + _yaml(common + [
        ('DefaultLocale', WINGET_LOCALE), ('ManifestType', 'version'),
        ('ManifestVersion', WINGET_MANIFEST_VERSION)])
    files[f'{package_id}.installer.yaml'] = header.replace('{kind}', 'installer') + _yaml(common + [
        ('InstallerType', 'inno'), ('Scope', 'user'), ('ProductCode', installer['product_code']),
        ('Installers', [[('Architecture', 'x64'),
                         ('InstallerUrl', release_url(version, setup['name'])),
                         ('InstallerSha256', setup['sha256'].upper())]]),
        ('ManifestType', 'installer'), ('ManifestVersion', WINGET_MANIFEST_VERSION)])
    files[f'{package_id}.locale.{WINGET_LOCALE}.yaml'] = header.replace('{kind}', 'defaultlocale') + _yaml(common + [
        ('PackageLocale', WINGET_LOCALE), ('Publisher', PUBLISHER), ('PackageName', APP_NAME),
        ('PackageUrl', project['homepage']), ('License', project['license']),
        ('ShortDescription', project['short']), ('Description', project['description']),
        ('ManifestType', 'defaultLocale'), ('ManifestVersion', WINGET_MANIFEST_VERSION)])
    return {f'winget/{package_id}/{version}/{name}': text for name, text in files.items()}


def render_scoop(version, portable, project):
    manifest = {
        'version': version,
        'description': project['short'],
        'homepage': project['homepage'],
        'license': project['license'],
        'architecture': {'64bit': {'url': release_url(version, portable['name']),
                                   'hash': portable['sha256']}},
        'bin': [[CLI_EXE, CLI_ALIAS]],
        'shortcuts': [[GUI_EXE, APP_NAME]],
        'notes': 'Data is kept in %LOCALAPPDATA%\\proxy-workbench, not in the Scoop app folder.',
    }
    return {f'scoop/{PRODUCT}.json': json.dumps(manifest, indent=4) + '\n'}


def render_homebrew(version, macos, project):
    def ruby(value):
        # Patterns already exclude quotes, backslashes and '#'; this is a second lock.
        if any(char in value for char in '"\\#\n\r'):
            raise PackageManagerError(f'unsafe value for a Ruby string: {value!r}')
        return f'"{value}"'

    lines = ['# Draft cask generated by packaging/package_managers.py from a verified,',
             '# signed and notarized local release. Review it before any submission.',
             f'cask {ruby(PRODUCT)} do',
             f'  version {ruby(version)}', '']
    if len(macos) == 1:
        (arch, dmg), = macos.items()
        lines += [f'  sha256 {ruby(dmg["sha256"])}', f'  url {ruby(release_url(version, dmg["name"]))}']
    else:
        for arch, block in (('arm64', 'on_arm'), ('x86_64', 'on_intel')):
            dmg = macos[arch]
            lines += [f'  {block} do', f'    sha256 {ruby(dmg["sha256"])}',
                      f'    url {ruby(release_url(version, dmg["name"]))}', '  end']
    lines += ['', f'  name {ruby(APP_NAME)}', f'  desc {ruby(project["short"])}',
              f'  homepage {ruby(project["homepage"])}', '']
    if len(macos) == 1:
        lines += [f'  depends_on arch: {":arm64" if "arm64" in macos else ":x86_64"}', '']
    lines += [f'  app {ruby(APP_BUNDLE)}', 'end']
    return {f'homebrew/{PRODUCT}.rb': '\n'.join(lines) + '\n'}


# --------------------------------------------------------------------------
# the whole run
# --------------------------------------------------------------------------

def confirm_unchanged(directory, digests):
    """Hash the artifacts again: the files may not change between check and write."""
    for name, expected in digests.items():
        path = _regular_file(Path(directory) / name, 'artifact')
        if desktop.sha256_file(path) != expected:
            raise PackageManagerError(f'{name} changed after it was verified')


def generate(directory, version=None, *, targets=TARGETS, package_id=DEFAULT_PACKAGE_ID,
             iss_path=ISS_PATH, project_dir=ROOT, runner=None, finder=None):
    """Render every requested target or raise; returns {relative path: text} and a report."""
    version = _strict(version or branding.PRODUCT_VERSION, VERSION_RE, 'version')
    targets = tuple(dict.fromkeys(targets))
    if not targets or set(targets) - set(TARGETS):
        raise PackageManagerError(f'targets must be chosen from {", ".join(TARGETS)}')
    project = project_facts(Path(project_dir) / 'pyproject.toml', Path(project_dir) / 'LICENSE')
    files, digests, report = {}, {}, dict(version=version, targets={})
    if {'winget', 'scoop'} & set(targets):
        installer = installer_facts(iss_path)
        windows = windows_release(directory, version, runner=runner, finder=finder)
        if 'winget' in targets:
            files.update(render_winget(version, windows, project, installer, package_id))
            digests[windows['setup']['name']] = windows['setup']['sha256']
            report['targets']['winget'] = dict(
                artifact=windows['setup']['name'], sha256=windows['setup']['sha256'],
                signed=windows['setup']['signature']['signed'], architecture='x64',
                package_id=package_id, app_id=installer['app_id'], description=project['description'])
        if 'scoop' in targets:
            portable = windows['entries'][windows['names']['portable']]
            files.update(render_scoop(version, portable, project))
            digests[portable['name']] = portable['sha256']
            for name in (GUI_EXE, CLI_EXE):
                digests[name] = windows['entries'][name]['sha256']
            report['targets']['scoop'] = dict(artifact=portable['name'], sha256=portable['sha256'],
                                              signed=all(windows['entries'][name]['signature']['signed']
                                                         for name in (GUI_EXE, CLI_EXE)))
    if 'homebrew' in targets:
        macos = macos_release(directory, version, runner=runner, finder=finder)
        files.update(render_homebrew(version, macos, project))
        for dmg in macos.values():
            digests[dmg['name']] = dmg['sha256']
        report['targets']['homebrew'] = dict(draft=True, artifacts={arch: dmg for arch, dmg in macos.items()})
    confirm_unchanged(directory, digests)
    return files, report


def report_bytes(summary):
    return (json.dumps(summary, indent=2, sort_keys=True) + '\n').encode('utf-8')


def output_bytes(files, report):
    data = {name: text.encode('utf-8') for name, text in files.items()}
    digests = {name: hashlib.sha256(raw).hexdigest() for name, raw in data.items()}
    summary = dict(report, files=digests, submitted=False)
    data['package-managers.json'] = report_bytes(summary)
    return data, summary


def write_bytes(out, data):
    """Write into a new or empty folder only; never over an earlier result."""
    out = Path(out)
    if out.is_symlink() or (out.exists() and (not out.is_dir() or any(out.iterdir()))):
        raise PackageManagerError(f'{out} must be a new or empty folder')
    for relative, raw in sorted(data.items()):
        path = out / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)


def write_outputs(out, files, report):
    data, summary = output_bytes(files, report)
    write_bytes(out, data)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--dist', required=True, help='local folder with the verified build and its manifests')
    parser.add_argument('--out', required=True, help='new or empty folder for the generated manifests')
    parser.add_argument('--version', default=None, help=f'default: {branding.PRODUCT_VERSION}')
    parser.add_argument('--target', action='append', choices=TARGETS, default=None,
                        help='repeat to choose; default: all three')
    parser.add_argument('--package-id', default=DEFAULT_PACKAGE_ID, help='winget PackageIdentifier')
    args = parser.parse_args(argv)
    try:
        files, report = generate(args.dist, args.version, targets=args.target or TARGETS,
                                 package_id=args.package_id)
        if Path(args.out).resolve() == Path(args.dist).resolve():
            raise PackageManagerError('write the manifests outside the release folder')
        summary = write_outputs(args.out, files, report)
    except (PackageManagerError, OSError) as exc:
        print(f'package manifests not written: {exc}', file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
