"""Install, start and remove the published release through WinGet, Scoop and Homebrew on machines of GitHub.

    python packaging/package_managers_trial.py winget scoop          on Windows
    python packaging/package_managers_trial.py homebrew              on macOS
    python packaging/package_managers_trial.py --tag v4.7.0 scoop    another release than the newest one

The descriptions are made here by the generator of this project from the checksums of the release. They stay on the
machine: nothing goes to a catalogue, and nobody else can install from them. Every file is first confirmed as a product of
the release workflow. A Mac build without notarization gets no cask for a catalogue, see package_managers_release. Here it
still shows whether the description works, and the mark of a downloaded file is taken off as a person does with "Open
Anyway".
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))

import package_managers as pm
import package_managers_scoop as scoop
import package_managers_winget_install as winget_install
from proxy_workbench.delivery import release_provenance as origin
from verify_delivery import child_environment, launch

SETUP = 'proxy-workbench-{}-windows-x64-setup.exe'
ZIP = 'proxy-workbench-{}-windows-x64-portable.zip'


def require(ok, message):
    if not ok:
        raise pm.PackageManagerError(message)


def command(*argv, seconds=600, env=None, check=True):
    # A file and not a pipe: WinGet leaves a helper running that would hold a pipe open for ever.
    with tempfile.TemporaryFile() as output:
        try:
            done = subprocess.run([str(part) for part in argv], stdin=subprocess.DEVNULL, stdout=output,
                                  stderr=subprocess.STDOUT, timeout=seconds, env=env, check=False)
        finally:
            output.seek(0)
            said = re.sub(r'(?m)^[ \t]*[-\\|/]?[ \t]*\r?\n|[^\n]*\r(?!\n)', '', output.read().decode('utf-8', 'replace'))
            print(f'$ {" ".join(map(str, argv[:3]))}\n{said[-1200:]}', flush=True)
    require(not check or done.returncode == 0, f'{Path(str(argv[0])).name} {argv[1]}: code {done.returncode}\n{said[-1500:]}')
    return said


def newest():
    return origin._api('releases/latest')['tag_name']


def confirmed(tag, name, folder):
    """The file of the release, its checksum and its origin in the release workflow."""
    for item in (name, origin.INDEX):
        if not (folder / item).exists():
            origin.gh('release', 'download', tag, '--repo', origin.REPOSITORY, '--dir', str(folder), '--pattern', item, timeout=600)
    report = origin.verify_release(tag, folder / name)
    require(report['ok'], f'{name}: {report["message"]}')
    with (folder / name).open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    print(f'{name} is from the release workflow of {tag}', flush=True)
    return dict(name=name, sha256=digest)


def opens(program, home):
    """The program itself answers on its page, as after a double-click."""
    env = child_environment(home)
    data = {'win32': home / 'Local' / 'proxy-workbench',
            'darwin': home / 'Library' / 'Application Support' / 'proxy-workbench'}[sys.platform]
    process, _ = launch(program, env, data=data)
    try:
        cli = program.with_name(pm.CLI_EXE) if sys.platform == 'win32' else program
        command(cli, '--quit', env=env, seconds=120)
        require(process.wait(60) == 0, 'The program does not end when it is asked to')
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(20)


def winget_log():
    """What WinGet has written down and what is on the screen, for a machine that nobody can look at later."""
    from contextlib import suppress
    logs = Path(os.environ['LOCALAPPDATA']) / 'Packages' / 'Microsoft.DesktopAppInstaller_8wekyb3d8bbwe' / 'LocalState' / 'DiagOutputDir'
    found = sorted(logs.glob('*.log'), key=lambda path: path.stat().st_mtime) if logs.is_dir() else []
    if found:
        print('\n'.join(found[-1].read_text(encoding='utf-8', errors='replace').splitlines()[-40:]), flush=True)
    with suppress(OSError, ImportError):
        from PIL import ImageGrab
        ImageGrab.grab(all_screens=True).save(Path(os.environ['RUNNER_TEMP']) / 'winget.png')


def winget_install_from(manifests):
    """Windows asks before it starts a downloaded program without a signature, and nobody is here to answer.

    The second try starts it as after a yes. Returns whether that was needed.
    """
    words = ('winget.exe', 'install', '--manifest', manifests, '--silent', '--disable-interactivity', '--skip-dependencies')
    try:
        command(*words, seconds=150)
        return False
    except subprocess.TimeoutExpired:
        winget_log()
        for name in ('winget.exe', 'AppInstallerCLI.exe', 'WindowsPackageManagerServer.exe'):
            subprocess.run(['taskkill.exe', '/F', '/IM', name, '/T'], capture_output=True, timeout=30)
    try:
        command(*words, seconds=240, env=dict(os.environ, SEE_MASK_NOZONECHECKS='1'))
    except subprocess.TimeoutExpired:
        winget_log()
        raise
    return True


def by_winget(tag, folder, work):
    version = tag[1:]
    setup = confirmed(tag, SETUP.format(version), folder)
    facts = pm.installer_facts()
    files = pm.render_winget(version, {'setup': setup}, pm.project_facts(), facts)
    manifests = work / 'manifests'
    manifests.mkdir()
    for path, text in files.items():
        (manifests / Path(path).name).write_bytes(text.encode())
    command('winget.exe', 'validate', '--manifest', manifests, '--disable-interactivity')
    # A switch of the administrator for descriptions from a folder. It is off on every new Windows.
    command('winget.exe', 'settings', '--enable', 'LocalManifestFiles')
    product = facts['product_code']
    require(winget_install.registration(product) is None, 'The program is installed here already')
    asked = winget_install_from(manifests)
    found = winget_install.registration(product)
    require(found and found[0] == version, f'WinGet has installed {found}')
    app = found[1]
    try:
        require(pm.desktop.sha256_file(app / pm.GUI_EXE) == confirmed(tag, pm.GUI_EXE, folder)['sha256'], 'Another program was installed')
        opens(app / pm.GUI_EXE, work / 'home')
    finally:
        # The source of the Microsoft Store wants a yes to its terms before any removal. Nobody can give that here, so this
        # machine goes without that source, as WinGet itself proposes.
        command('winget.exe', 'source', 'remove', '--name', 'msstore', '--disable-interactivity', check=False)
        said = command('winget.exe', 'uninstall', '--manifest', manifests, '--silent', '--disable-interactivity', check=False)
        by = 'winget uninstall'
        if winget_install.registration(product) is not None:
            print(said[-600:], flush=True)
            by = 'its own uninstaller, because winget uninstall did not do it'
            command(app / 'unins000.exe', '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')
    end = time.monotonic() + 60
    while app.exists() and time.monotonic() < end:
        time.sleep(1)
    require(winget_install.registration(product) is None and not app.exists(), 'WinGet has left something behind')
    return dict(validated=True, installed=version, started=True, removed_by=by, asked_by_windows=asked)


def by_scoop(tag, folder, work):
    version = tag[1:]
    portable = confirmed(tag, ZIP.format(version), folder)
    manifest = pm.render_scoop(version, portable, pm.project_facts())['scoop/proxy-workbench.json'].encode()
    source = work / 'input'
    source.mkdir()
    shutil.copyfile(folder / portable['name'], source / portable['name'])
    os.environ['SCOOP_INPUT'] = str(source)
    receipt = dict(artifact=portable['name'], sha256=portable['sha256'], cli_version=f'{pm.APP_NAME} {version}')
    scoop.check(manifest, receipt)          # Schema, install, shortcut, command, uninstall, nothing left.
    # Scoop itself only unpacks. So the same file, unpacked the same way, shows that the program opens.
    app = work / 'unpacked'
    shutil.unpack_archive(source / portable['name'], app)
    opens(app / pm.GUI_EXE, work / 'home')
    return dict(validated=True, installed=version, started=True, removed_by='scoop uninstall', scoop=scoop.COMMIT[:12])


def by_homebrew(tag, folder, work):
    version, arch = tag[1:], platform.machine()
    images = {name: confirmed(tag, f'proxy-workbench-{version}-macos-{name}.dmg', folder) for name in pm.MAC_ARCHES}
    text = pm.render_homebrew(version, images, pm.project_facts())[f'homebrew/{pm.PRODUCT}.rb']
    env = dict(os.environ, HOMEBREW_NO_AUTO_UPDATE='1', HOMEBREW_NO_ANALYTICS='1', HOMEBREW_NO_ENV_HINTS='1',
               HOMEBREW_NO_INSTALL_CLEANUP='1')
    tap, apps = 'workbench/trial', work / 'Applications'
    apps.mkdir()
    command('brew', 'tap-new', '--no-git', tap, env=env)
    try:
        cask = Path(command('brew', '--repository', tap, env=env).strip()) / 'Casks' / f'{pm.PRODUCT}.rb'
        cask.parent.mkdir(exist_ok=True)
        cask.write_text(text, encoding='ascii')
        command('brew', 'install', '--cask', f'--appdir={apps}', f'{tap}/{pm.PRODUCT}', env=env)
        app = apps / pm.APP_BUNDLE
        require(app.is_dir(), 'Homebrew has not put the program in its place')
        marked = subprocess.run(['/usr/bin/xattr', '-p', 'com.apple.quarantine', str(app)], capture_output=True).returncode == 0
        command('/usr/bin/xattr', '-dr', 'com.apple.quarantine', app)
        program = app / 'Contents' / 'MacOS' / 'Proxy Workbench'
        require(version in command(program, '--version').split(), 'Another version was installed')
        opens(program, work / 'home')
        command('brew', 'uninstall', '--cask', f'{tap}/{pm.PRODUCT}', env=env)
        require(not app.exists() and pm.PRODUCT not in command('brew', 'list', '--cask', env=env).split(), 'Homebrew has left something behind')
    finally:
        command('brew', 'untap', '--force', tap, env=env, check=False)
    return dict(validated=True, installed=version, started=True, removed_by='brew uninstall', arch=arch, asked_by_macos=marked)


WAYS = {'winget': ('win32', by_winget), 'scoop': ('win32', by_scoop), 'homebrew': ('darwin', by_homebrew)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument('ways', nargs='+', choices=WAYS)
    parser.add_argument('--tag', default='')
    args = parser.parse_args(argv)
    if os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted' or any(WAYS[way][0] != sys.platform for way in args.ways):
        parser.error('Only for a machine of GitHub with the system of these package managers')
    failed = False
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')      # WinGet draws its progress with letters of its own.
    with tempfile.TemporaryDirectory(prefix='pwb-packages-', ignore_cleanup_errors=True) as temp:
        root = Path(temp).resolve()
        (root / 'release').mkdir()
        tag = args.tag or newest()
        pm._strict(tag.removeprefix('v'), pm.VERSION_RE, 'version')
        for way in args.ways:
            work = root / way
            (work / 'home').mkdir(parents=True)
            try:
                report = dict(ok=True, **WAYS[way][1](tag, root / 'release', work))
            except (pm.PackageManagerError, origin.VerificationError, OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                failed, report = True, dict(ok=False)
                print(f'::error title={way} does not work with {tag}::{str(error).splitlines()[0]}\n{error}', flush=True)
            print(json.dumps({way: report}), flush=True)
            if os.environ.get('GITHUB_STEP_SUMMARY'):
                with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as output:
                    print(f'{way}, {tag}: `{json.dumps(report)}`\n', file=output)
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
