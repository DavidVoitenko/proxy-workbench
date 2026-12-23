"""Validate the exact catalog kits on Windows and macOS, including disposable Windows installs."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import package_managers as pm
import package_managers_catalog as catalog
import package_managers_scoop as scoop
import package_managers_winget_install as winget
from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.delivery import update_preflight as local


CASK = 'tap-and-bucket/homebrew-tap/Casks/proxy-workbench.rb'
SCOOP = scoop.MANIFEST
REPORT = 'native-validation.json'
WINGET = dict(status='passed', check='winget validate')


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


def run_tool(name, *args, data=b'', cwd=None, env=None):
    # Do not let a downloaded file or a relative PATH entry supply a validator.
    exe = Path(name)
    if not exe.is_absolute():
        exe = next((Path(p) / name for p in os.get_exec_path()
                    if Path(p).is_absolute() and (Path(p) / name).is_file()), None)
    if exe is None:
        raise pm.PackageManagerError(f'{name} not checked: required validator unavailable')
    if env is None:
        env = dict(os.environ, HOMEBREW_NO_AUTO_UPDATE='1', HOMEBREW_NO_ANALYTICS='1',
                   HOMEBREW_NO_ENV_HINTS='1', HOMEBREW_DEVELOPER='1')
    try:
        result = subprocess.run([exe, *args], input=data, capture_output=True, check=False,
                                timeout=120, env=env, cwd=cwd)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise pm.PackageManagerError(f'{name} not checked: {error}') from error
    if result.returncode:
        message = (result.stderr or result.stdout)[:1024].decode(errors='replace')
        raise pm.PackageManagerError(f'{name} validation failed ({result.returncode}): {message!r}')
    return result.stdout


def windows(root, win):
    folder = root / 'winget' / win['manifest_dir']
    run_tool('winget.exe', 'validate', '--manifest', str(folder.resolve()), '--disable-interactivity')


def homebrew_plan(win, tap, expected):
    target = tap['targets'].get('homebrew')
    if target is None:
        if CASK in expected or not tap.get('skipped', {}).get('homebrew'):
            raise pm.PackageManagerError('Missing Homebrew verification result')
        return None, None, dict(status='not_checked', reason=tap['skipped']['homebrew'])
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
    return text, wanted, dict(status='passed', check='Homebrew CaskLoader', architectures=list(pm.MAC_ARCHES))


def homebrew(win, tap, expected):
    text, wanted, receipt = homebrew_plan(win, tap, expected)
    if text is None:
        return receipt
    stdout = run_tool('brew', 'ruby', str(Path(__file__).with_suffix('.rb').resolve()), data=text)
    if json.loads(stdout, object_pairs_hook=local._unique) != wanted:
        raise pm.PackageManagerError('Homebrew resolved unexpected app, URL, version or checksum')
    return receipt


def validate(root, platform, *, winget_install=False):
    win, tap, expected = checked_catalogs(root)
    pin = catalog.sha(origin.checksum_bytes(expected))
    manifest, receipt = scoop.plan(win, tap, expected)
    receipt_pin = catalog.sha(pm.report_bytes(receipt))
    if winget_install:
        plan = winget.plan(win)
    if platform == 'win32':
        windows(root, win)
        if winget_install:
            installation = winget.check(win, plan, run_tool)
        scoop.check(manifest, receipt)
        catalog.validate_tree(root, expected)
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
            print(f'validated_sha256={pin}', file=output)
            print('scoop_sha256=' + receipt_pin, file=output)
            if winget_install:
                print('winget_install_sha256=' + catalog.sha(pm.report_bytes(installation)), file=output)
        print('WinGet manifest validation passed. Scoop:', receipt)
        return
    if platform != 'darwin' or os.environ['VALIDATED_SHA256'] != pin:
        raise pm.PackageManagerError('Expected Windows validation for this exact catalog')
    if os.environ['SCOOP_SHA256'] != receipt_pin:
        raise pm.PackageManagerError('Expected the Scoop install and removal result for this release')
    checks = {'winget': WINGET, 'scoop': receipt}
    if winget_install:
        _, passed, skipped = plan
        digest = os.environ.get('WINGET_INSTALL_SHA256')
        for result in (passed, skipped):
            if catalog.sha(pm.report_bytes(result)) == digest:
                checks['winget_install'] = result
                break
        else:
            raise pm.PackageManagerError('Expected the WinGet install result for this release')
    checks['homebrew'] = homebrew(win, tap, expected)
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
    parser.add_argument('--winget-install', action='store_true', help='Require hosted WinGet installation evidence')
    args = parser.parse_args(argv)
    try:
        validate(args.catalogs, sys.platform, winget_install=args.winget_install)
    except (pm.PackageManagerError, local.Refusal, OSError, ValueError, KeyError) as error:
        print(f'Catalog validation stopped: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
