"""Check a built or downloaded release against its manifest.

Run it before publishing and after downloading: the first catches a build that
does not match what the note says, the second catches a transfer that changed
a byte.  A manifest that claims a signature the local tooling cannot confirm is
a failure, not a warning - that is the case where an unsigned artifact would be
published as a signed one.

    python packaging/verify_release.py dist/release-manifest.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import posixpath
import stat
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# `packaging` is also an installed distribution, so this directory is imported
# by path rather than as a package.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from proxy_workbench.desktop import host as desktop
from release_manifest import read_manifest
import windows_signing


def verify_artifact(directory, entry, *, platform=None, runner=None, finder=None):
    """Re-derive size, digest and signature for one manifest entry."""
    name = entry.get('name') if isinstance(entry, dict) else None
    if (not isinstance(name, str) or not name or name in ('.', '..')
            or any(c in name for c in ('/', '\\', ':', '\x00', '\r', '\n'))):
        return dict(ok=False, problem='Invalid artifact name')
    path = Path(directory) / name
    if path.is_symlink() or not path.is_file():
        return dict(name=name, ok=False, problem=desktop.tr('файла нет', 'the file is missing'))
    size = path.stat().st_size
    digest = desktop.sha256_file(path)
    problems = []
    if not size or type(entry.get('bytes')) is not int or size != entry['bytes']:
        problems.append(desktop.tr('размер не совпал', 'the size does not match'))
    if digest != entry.get('sha256'):
        problems.append(desktop.tr('контрольная сумма не совпала', 'the checksum does not match'))
    if problems:
        return dict(name=name, ok=False, problem='; '.join(problems))
    signature = desktop.signature_of(path, platform=platform, runner=runner, finder=finder)
    expected = entry.get('signature')
    if not isinstance(expected, dict) or type(expected.get('signed')) is not bool:
        problems.append('Missing or invalid signature claim')
    elif expected['signed'] and not signature.signed:
        problems.append(f'The claimed signature could not be verified: {signature.reason}')
    elif not expected['signed'] and signature.signed:
        problems.append('The file is signed but the manifest says it is not')
    elif signature.kind == 'unverified':
        problems.append(signature.reason)
    elif signature.signed and (expected.get('authority') != signature.authority or
                               expected.get('kind') != signature.kind):
        problems.append('The verified signature does not match the declared publisher')
    ticket = entry.get('notarized', False)
    if type(ticket) is not bool or (ticket and (path.suffix.lower() != '.dmg'
            or signature.kind != 'codesign' or not signature.signed
            or desktop._run(['xcrun', 'stapler', 'validate', str(path)], runner) is None)):
        problems.append('Invalid or unverifiable notarization claim')
    return dict(name=name, ok=not problems, size=size, sha256=digest,
                signed=signature.signed, authority=signature.authority,
                reason=signature.reason, problem='; '.join(problems))


def _check_archive(path, app_name):
    """Keep extraction inside the temporary folder, including framework symlinks."""
    try:
        with zipfile.ZipFile(path) as archive:
            for item in archive.infolist():
                parts = item.filename.split('/')
                if parts[0] not in (app_name, '__MACOSX') or '..' in parts:
                    return False
                if stat.S_ISLNK(item.external_attr >> 16):
                    if item.file_size > 4096:
                        return False
                    target = archive.read(item).decode('utf-8')
                    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(item.filename), target))
                    if not resolved.startswith(app_name + '/'):
                        return False
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile):
        return False
    return True


def _verify_bundle(bundle, entries, directory, platform, runner, finder):
    """Check the application actually shipped inside the macOS ZIP."""
    if not isinstance(bundle, dict) or bundle.get('name') != 'Proxy Workbench.app':
        return 'Invalid macOS bundle'
    expected = bundle.get('signature')
    ticket = bundle.get('notarized')
    if (not isinstance(expected, dict) or type(expected.get('signed')) is not bool
            or type(ticket) is not bool or (ticket and not expected['signed'])):
        return 'Invalid bundle signature or notarization claim'
    archives = [entry for entry in entries if entry['name'].lower().endswith('.zip')]
    if len(archives) != 1 or archives[0]['signature']['signed']:
        return 'Expected exactly one macOS ZIP container without a publisher signature of its own'
    for entry in entries:
        if entry['name'].lower().endswith('.dmg'):
            signature = entry['signature']
            if (signature['signed'] != expected['signed'] or entry.get('notarized', False) != ticket
                    or (expected['signed'] and signature.get('authority') != expected.get('authority'))):
                return 'The disk image and application signing states disagree'
    if (platform or sys.platform) != 'darwin':
        return 'macOS is required to verify the app inside the ZIP'
    with tempfile.TemporaryDirectory() as temporary:
        archive = Path(directory) / archives[0]['name']
        if not _check_archive(archive, bundle['name']):
            return 'Invalid or unsafe macOS ZIP'
        if desktop._run(['ditto', '-x', '-k', str(archive), temporary], runner) is None:
            return 'Cannot unpack the macOS ZIP'
        app = Path(temporary) / bundle['name']
        if app.is_symlink() or not app.is_dir():
            return 'The macOS ZIP is missing the application'
        actual = desktop.signature_of(app, platform='darwin', runner=runner, finder=finder)
        if (actual.signed != expected['signed'] or actual.kind == 'unverified'
                or (actual.signed and (actual.authority != expected.get('authority')
                                       or expected.get('kind') != 'codesign'))):
            return 'The archived application signature does not match the manifest'
        if ticket and desktop._run(['xcrun', 'stapler', 'validate', str(app)], runner) is None:
            return 'The archived application has no valid stapled ticket'
    return ''


def verify_manifest(manifest, directory, *, platform=None, runner=None, finder=None,
                    require_notarized=False, require_windows_publisher=None):
    if (not isinstance(manifest, dict) or manifest.get('schema') != 1
            or manifest.get('product') != 'proxy-workbench' or not manifest.get('version')
            or not isinstance(manifest.get('artifacts'), list) or not manifest['artifacts']):
        return dict(ok=False, results=[], problem='Invalid or empty release manifest')
    entries = manifest['artifacts']
    windows = (require_windows_publisher is not None
               or ('signing' in manifest and 'installer' in manifest)
               or any(isinstance(item, dict) and isinstance(item.get('signature'), dict)
                      and item['signature'].get('kind') == 'authenticode' for item in entries))
    if windows:
        if (platform or sys.platform) != 'win32':
            return dict(ok=False, results=[], problem='Windows is required to verify Authenticode.')
        if require_notarized or 'bundle' in manifest:
            return dict(ok=False, results=[], problem='Conflicting platform claims.')
        runner = runner or windows_signing.sdk_runner
        finder = finder or windows_signing.find_sdk
    results = [verify_artifact(directory, entry, platform=platform, runner=runner, finder=finder)
               for entry in entries]
    problem = ''
    if all(result['ok'] for result in results):
        if len({entry['name'].casefold() for entry in entries}) != len(entries):
            problem = 'Duplicate artifact names'
        elif windows:
            try:
                windows_signing.verify_signed_set(manifest, directory, require_windows_publisher, platform=platform)
            except windows_signing.SigningError as exc:
                problem = str(exc)
        elif 'bundle' in manifest or any(entry.get('kind') == 'macos-zip' for entry in entries):
            problem = _verify_bundle(manifest.get('bundle'), entries, directory, platform, runner, finder)
        if require_notarized and not problem and not (manifest.get('bundle') or {}).get('notarized'):
            problem = 'A signed, notarized release was required'
    return dict(ok=not problem and all(result['ok'] for result in results), results=results,
                problem=problem, version=manifest.get('version'), channel=manifest.get('channel'))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('manifest')
    policy = parser.add_mutually_exclusive_group()
    policy.add_argument('--require-notarized', action='store_true')
    policy.add_argument('--require-windows-publisher', metavar='THUMBPRINT',
                        help='require timestamped GUI, CLI and setup signed by this Windows certificate')
    parser.add_argument('--dir', default=None, help='where the artifacts live (default: manifest folder)')
    parser.add_argument('--platform', default=None, choices=['darwin', 'win32', 'linux'])
    args = parser.parse_args(argv)
    manifest_path = Path(args.manifest)
    report = verify_manifest(read_manifest(manifest_path), args.dir or manifest_path.parent,
                             platform=args.platform, require_notarized=args.require_notarized,
                             require_windows_publisher=args.require_windows_publisher)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
