"""Validate the exact catalog kits on Windows and macOS, without installing packages."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import package_managers as pm
import package_managers_catalog as catalog
from proxy_workbench import release_provenance as origin
from proxy_workbench import update_preflight as local


CASK = 'tap-and-bucket/homebrew-tap/Casks/proxy-workbench.rb'
SCOOP = 'tap-and-bucket/scoop-bucket/bucket/proxy-workbench.json'
REPORT = 'native-validation.json'
WINGET = dict(status='passed', check='winget validate')
SCOOP_SCHEMA = dict(status='passed', check='PowerShell Test-Json with local Scoop schema')
SCOOP_MISSING = dict(status='not_checked', reason='Scoop schema absent on runner')


def trusted_kit(root, folder, pin, expected):
    raw = catalog.read_file(root, f'{folder}/{catalog.REPORT}')
    if catalog.sha(raw) != pm._strict(pin, pm.SHA256_RE, 'catalog report pin'):
        raise pm.PackageManagerError(f'{folder} report differs from the prepare job')
    report = json.loads(raw, object_pairs_hook=local._unique)
    files = {**report['files'], catalog.REPORT: pin}
    files[origin.INDEX] = catalog.sha(origin.checksum_bytes(files))
    expected.update({f'{folder}/{name}': digest for name, digest in files.items()})
    return report


def checked_catalogs(root):
    local._require_release_dir(root)
    expected = {}
    win = trusted_kit(root, 'winget', os.environ['WINGET_SHA256'], expected)
    tap = trusted_kit(root, 'tap-and-bucket', os.environ['TAP_SHA256'], expected)
    if any(win[key] != tap[key] for key in ('version', 'release', 'review_sha256')):
        raise pm.PackageManagerError('The two catalogs came from different review bundles')
    catalog.validate_tree(root, expected)
    return win, tap, expected


def run_tool(name, *args, data=b''):
    # Do not let a downloaded file or a relative PATH entry supply a validator.
    exe = next((Path(p) / name for p in os.get_exec_path()
                if Path(p).is_absolute() and (Path(p) / name).is_file()), None)
    if exe is None:
        raise pm.PackageManagerError(f'{name} not checked: required validator unavailable')
    env = dict(os.environ, HOMEBREW_NO_AUTO_UPDATE='1', HOMEBREW_NO_ANALYTICS='1',
               HOMEBREW_NO_ENV_HINTS='1', HOMEBREW_DEVELOPER='1')
    try:
        result = subprocess.run([exe, *args], input=data, capture_output=True, timeout=120, env=env)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise pm.PackageManagerError(f'{name} not checked: {error}') from error
    if result.returncode:
        message = (result.stderr or result.stdout)[:1024].decode(errors='replace')
        raise pm.PackageManagerError(f'{name} validation failed ({result.returncode}): {message!r}')
    return result.stdout


def windows(root, win):
    folder = root / 'winget' / win['manifest_dir']
    run_tool('winget.exe', 'validate', '--manifest', str(folder.resolve()), '--disable-interactivity')
    # Hosted runners need not have Scoop. Never bootstrap it or download a schema.
    schema = Path.home() / 'scoop/apps/scoop/current/schema.json'
    if not schema.is_file():
        return SCOOP_MISSING
    run_tool('pwsh.exe', '-NoLogo', '-NoProfile', '-NonInteractive', '-Command',
             "$ErrorActionPreference = 'Stop'; "
             "if (-not (Test-Json -Json ([Console]::In.ReadToEnd()) "
             "-SchemaFile (Join-Path $HOME 'scoop/apps/scoop/current/schema.json'))) { exit 1 }",
             data=catalog.read_file(root, SCOOP))
    return SCOOP_SCHEMA


def homebrew(win, tap, expected):
    target = tap['targets'].get('homebrew')
    if target is None:
        if CASK in expected or not tap.get('skipped', {}).get('homebrew'):
            raise pm.PackageManagerError('Missing Homebrew verification result')
        return dict(status='not_checked', reason=tap['skipped']['homebrew'])
    # Never evaluate a downloaded Ruby file. Rebuild the cask with our trusted
    # template and compare bytes by digest before sending it to the native DSL.
    version = pm._strict(win['version'], pm.VERSION_RE, 'version')
    project = pm.project_description(win['targets']['winget']['description'])
    images = target['artifacts']
    wanted = {}
    for arch in pm.MAC_ARCHES:
        image = images[arch]
        if image['name'] != f'{pm.PRODUCT}-{version}-macos-{arch}.dmg':
            raise pm.PackageManagerError('Unexpected disk image')
        digest = pm._strict(image['sha256'], pm.SHA256_RE, 'disk image SHA-256')
        wanted[arch] = [pm.PRODUCT, version, pm.release_url(version, image['name']), digest, [pm.APP_BUNDLE]]
    text = pm.render_homebrew(version, images, project)['homebrew/proxy-workbench.rb'].encode()
    if catalog.sha(text) != expected[CASK]:
        raise pm.PackageManagerError('Cask differs from the trusted generator')
    stdout = run_tool('brew', 'ruby', str(Path(__file__).with_suffix('.rb').resolve()), data=text)
    if json.loads(stdout, object_pairs_hook=local._unique) != wanted:
        raise pm.PackageManagerError('Homebrew resolved unexpected app, URL, version or checksum')
    return dict(status='passed', check='Homebrew CaskLoader', architectures=list(pm.MAC_ARCHES))


def validate(root, platform):
    win, tap, expected = checked_catalogs(root)
    pin = catalog.sha(origin.checksum_bytes(expected))
    if platform == 'win32':
        scoop = windows(root, win)
        catalog.validate_tree(root, expected)
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
            print(f'validated_sha256={pin}', file=output)
            print('scoop=' + scoop['status'], file=output)
        print('WinGet passed. Scoop:', scoop)
        return
    if platform != 'darwin' or os.environ['VALIDATED_SHA256'] != pin:
        raise pm.PackageManagerError('Expected Windows validation for this exact catalog')
    scoop = {'passed': SCOOP_SCHEMA, 'not_checked': SCOOP_MISSING}[os.environ['SCOOP_STATUS']]
    checks = dict(winget=WINGET, scoop=scoop, homebrew=homebrew(win, tap, expected))
    catalog.validate_tree(root, expected)
    report = dict(release=win['release'], review_sha256=win['review_sha256'], submitted=False,
                  files=expected.copy(), checks=checks)
    raw = pm.report_bytes(report)
    with (root / REPORT).open('xb') as stream:
        stream.write(raw)
    expected[REPORT] = catalog.sha(raw)
    sums = origin.checksum_bytes(expected)
    with (root / origin.INDEX).open('xb') as stream:
        stream.write(sums)
    expected[origin.INDEX] = catalog.sha(sums)
    catalog.validate_tree(root, expected)
    print(json.dumps(checks, indent=2))
    print('Native validation report SHA-256:', expected[REPORT])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('catalogs', type=Path)
    args = parser.parse_args(argv)
    try:
        validate(args.catalogs, sys.platform)
    except (pm.PackageManagerError, local.Refusal, OSError, ValueError, KeyError) as error:
        print(f'Catalog validation stopped: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
