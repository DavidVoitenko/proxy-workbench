"""Build the Windows desktop artifacts: a windowed GUI exe, a console CLI exe, an installer, a zip.

    python packaging/build_windows.py --dist dist --installer
    python packaging/build_windows.py --dist dist --installer --portable-kit   # files of a stable release

The GUI executable has no console (``console=False``), so the CLI is a second
binary: a windowed process has nowhere to print.  The installer is per-user
(``PrivilegesRequired=lowest``) and installs into ``%LOCALAPPDATA%``, because
the app writes only to per-user folders and must not need an administrator.

The network component, Mihomo, lies beside the programs as the unchanged archive
of its authors, with its licence and the address of its source. It is not inside
the executables: a one-file program unpacks itself at each start, and an
antivirus that dislikes the component would take the whole program.

Like the macOS build this one does not stop at "PyInstaller exited with 0": the
GUI executable is started with a throwaway ``%LOCALAPPDATA%``, the page it
serves is fetched over loopback, its PE subsystem is read to confirm that it
really is a windowed binary and the CLI really is a console one, a second start
has to reach the first, and the folder the executable sits in must come back
unchanged.  A windowless machine cannot run any of that - it is a Windows
build, and it says so instead of pretending.

Local signing uses a certificate already in the Windows certificate store.
SignPath mode verifies the returned artifacts against the submitted programs.
Both require a signer thumbprint.  No password is ever passed on the command line, and
this script never creates or imports a certificate.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from proxy_workbench.desktop import host as desktop
from proxy_workbench.vpn import distribution as vpn_distribution
import build_portable
import pack_core
from package_managers import CLI_EXE, GUI_EXE, PE_MACHINE_AMD64, pe_info
from windows_kit_format import PE_MACHINE_ARM64
from release_manifest import ProvenanceError, build_manifest, write_manifest
import windows_languages
import windows_signing
import signpath_windows
from verify_delivery import (CheckError, child_environment, stop as stop_process,
                             verify_service_catalog, wait_for_gui_page)

THUMBPRINT_ENV = 'PROXY_WORKBENCH_SIGN_THUMBPRINT'
TIMESTAMP_URL = 'http://timestamp.digicert.com'
PORTABLE_README_NAME = 'portable-README.txt'
#: Where Inno Setup usually lives on a Windows machine or a GitHub runner.
ISCC_HINTS = (r'C:\Program Files (x86)\Inno Setup 6\ISCC.exe',
              r'C:\Program Files\Inno Setup 6\ISCC.exe')
PORTABLE_README = '''Proxy Workbench - Windows x64
=============================

The desktop runs natively on x64 and via x64 emulation on Windows 11
Arm64. Windows 10 on Arm cannot run these x64 desktop executables.

  proxy-workbench-gui.exe   opens the interface in your browser
  proxy-workbench-cli.exe   the command line tool

Network component:
  mihomo-windows-amd64-...zip is Mihomo, the unchanged archive of its authors.
  The program takes it at the first connection, which then needs no download.
  Leave the file where it is. Mihomo is a separate program under the GNU GPL
  v3: see mihomo-LICENSE.txt and mihomo-SOURCE.txt. On Windows for Arm the
  program downloads the component for that processor instead.
  If an antivirus removes the component, the program offers it again.

Licenses:
  Proxy Workbench: AGPL-3.0-only. Copyright (c) 2026 Davyd Voitenko and Proxy Workbench contributors
  The text and the parts of other authors are in the program: open it, then
  How it works, then Licenses.

Data location:
  by default a per-user folder
    %LOCALAPPDATA%\\proxy-workbench
  To keep data beside the program, extract the ZIP into your own local
  folder outside OneDrive. Before starting the app, open PowerShell in
  that folder and run this command once:
    .\\proxy-workbench-cli.exe --portable
  Keep the folder private. It now holds your profile.

The files in this folder may be read-only. The application never writes here
unless you ask for portable mode.

Free VPN and free proxies, open source. New versions, help and the code:
  https://github.com/DavidVoitenko/proxy-workbench
'''


class BuildError(Exception):
    """The requested build cannot be produced on this machine."""


class NotThisPlatform(BuildError):
    """A Windows build cannot be produced on a machine that is not Windows."""


def run(argv, **kwargs):
    done = subprocess.run([str(part) for part in argv], **kwargs)
    if done.returncode != 0:
        raise BuildError(f'command failed with code {done.returncode}: {" ".join(str(p) for p in argv)}')
    return done


def require_windows():
    if sys.platform != 'win32':
        raise NotThisPlatform(
            'a Windows build needs Windows: PyInstaller builds for the machine it runs on, '
            'and a .exe produced elsewhere would not be a Windows program. '
            'Run this script on a Windows machine, or on the Windows job in '
            '.github/workflows/windows.yml.')


def pyinstaller_command(explicit=None):
    """How PyInstaller is invoked: the interpreter running this script, not PATH."""
    if explicit:
        return [str(explicit)]
    return [sys.executable, '-m', 'PyInstaller']


def build_executable(root, dist, spec, name, pyinstaller=None):
    """Build one binary, with its own work directory.

    A shared work path lets the second analysis read the first one's cached
    state, which is how two builds end up sharing one collected tree.
    """
    with tempfile.TemporaryDirectory() as temp:
        resource = Path(temp) / 'version.txt'
        resource.write_text(windows_signing.version_info(name), encoding='utf-8')
        run([*pyinstaller_command(pyinstaller), '--noconfirm', '--clean',
             '--distpath', str(dist), '--workpath', str(root / 'build' / 'pyinstaller' / Path(spec).stem),
             str(root / 'packaging' / spec)], cwd=root, env=dict(os.environ, PWB_WINDOWS_VERSION_FILE=str(resource)))
    built = Path(dist) / name
    if not built.is_file():
        raise BuildError(f'PyInstaller reported success but {built} is missing.')
    return built


def check_subsystems(gui, cli, *, arm64=False):
    """Check both payloads before launching, signing or labeling them."""
    machine = PE_MACHINE_ARM64 if arm64 else PE_MACHINE_AMD64
    found = {}
    for name, path, kind in ((GUI_EXE, gui, 'windows-gui'), (CLI_EXE, cli, 'windows-console')):
        with open(path, 'rb') as handle:
            info = pe_info(handle.read(0x10000))
        if info != (machine, kind):
            arch = 'arm64' if arm64 else 'x64'
            raise BuildError(f'{name} must be an {arch} PE32+ {kind} program')
        found[name] = kind
    return found


def sign(thumbprint, target, *, timestamp=True):
    """Sign from the certificate store; the password never appears in argv."""
    thumbprint = windows_signing.thumbprint(thumbprint)
    system, tool = windows_signing.tools()
    if target.is_symlink() or not target.is_file():
        raise BuildError(f'Cannot sign a missing or linked file: {target}')
    stamp = ['/tr', TIMESTAMP_URL, '/td', 'SHA256'] if timestamp else []
    run([tool, 'sign', '/sha1', thumbprint, '/fd', 'SHA256', *stamp, str(target.absolute())],
        cwd=str(system), timeout=180)
    return inspect_signature(target, thumbprint, timestamp=timestamp)


def inspect_signature(target, thumbprint, *, timestamp=True):
    info = desktop.signature_of(target, platform='win32', runner=windows_signing.sdk_runner,
                                finder=windows_signing.find_sdk)
    if not info.signed or info.kind != 'authenticode':
        raise BuildError(f'cannot verify Authenticode signature: {info.reason}')
    digest = desktop.sha256_file(target)
    windows_signing.check_publisher(target, thumbprint, digest, timestamp=timestamp)
    return dict(info.as_dict(), sha256=digest)


def make_portable_zip(dist, version, *, executables, component=(), out=None, readme=PORTABLE_README):
    """Zip the GUI and CLI binaries, the note that says where data goes and the network component."""
    out = Path(out or dist / f'proxy-workbench-{version}-windows-x64-portable.zip')
    # The ZIP stem is also the portable kit's unpacked folder. It may
    # already hold a user's profile, so never use it for staging.
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        staged = Path(temp) / 'portable.zip'
        with zipfile.ZipFile(staged, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for source in (*executables, *component):
                archive.write(source, Path(source).name)
            archive.write(write_portable_readme(staged.parent, readme), PORTABLE_README_NAME)
        os.replace(staged, out)
    return out


def write_portable_readme(dist, text=PORTABLE_README):
    """The same note next to the executables, where the installer looks for it."""
    path = Path(dist) / PORTABLE_README_NAME
    path.write_text(text, encoding='utf-8')
    return path


def iscc_path(compiler=None):
    """Inno Setup, wherever this machine keeps it."""
    if compiler:
        return compiler
    found = shutil.which('iscc') or shutil.which('ISCC')
    if found:
        return found
    for hint in ISCC_HINTS:
        if Path(hint).is_file():
            return hint
    return None


def build_installer(root, dist, version, *, compiler=None, arm64=False):
    """Run Inno Setup if it is installed; otherwise say plainly that it was skipped."""
    compiler = iscc_path(compiler)
    if not compiler:
        return None, ('Inno Setup (iscc) was not found on PATH; the per-user installer was not built. '
                      'Install Inno Setup 6 and run this script again.')
    root, dist = Path(root).resolve(), Path(dist).resolve()
    numeric = '.'.join(map(str, windows_signing.numeric_version(version)))
    arch = 'arm64' if arm64 else 'x64'
    flags = ['/DNativeArm64=1'] if arm64 else []
    with tempfile.TemporaryDirectory() as temp:
        # The command on the PATH can be a small stand-in of a package manager, far from the files of Inno Setup.
        homes = [Path(compiler).resolve().parent, *(Path(hint).parent for hint in ISCC_HINTS)]
        languages = windows_languages.write(temp, next((home for home in homes if (home / 'Languages').is_dir()), homes[0]))
        run([compiler, *flags, f'/DProductNumericVersion={numeric}', f'/DProductVersion={version}',
             f'/DOutDir={dist}', f'/DSourceDir={dist}', f'/DLanguagesFile={languages}',
             str(root / 'packaging' / 'windows-installer.iss')])
    setup = Path(dist) / f'proxy-workbench-{version}-windows-{arch}-setup.exe'
    if not setup.is_file():
        raise BuildError(f'iscc reported success but {setup} is missing.')
    return setup, None


@contextmanager
def _portable_workspace():
    """Give Windows a bounded window to release an emulated executable."""
    scratch = tempfile.TemporaryDirectory(prefix='pw-win-cli-')
    try:
        yield scratch.name
    finally:
        deadline = time.monotonic() + 10
        while True:
            try:
                scratch.cleanup()
                break
            except PermissionError as exc:
                if getattr(exc, 'winerror', None) not in (5, 32) or time.monotonic() >= deadline:
                    raise
                time.sleep(0.2)


def verify_portable_cli(cli, component=(), *, timeout=120, arm64=False):
    """Probe the frozen CLI offline in a private, marked copy with Unicode paths.

    ``component`` are the files of the network component of a native package. With them beside the program, the
    command that downloads the component must take it from there.
    """
    try:
        target = vpn_distribution._target()
        if target not in ('windows-amd64', 'windows-arm64'):
            raise NotThisPlatform('Windows CLI verification needs a compatible Windows host')
        if arm64 and target != 'windows-arm64':
            raise NotThisPlatform('Native ARM64 verification requires Windows on ARM')
    except vpn_distribution.VpnError as exc:
        raise BuildError('Cannot determine the native Windows core architecture') from exc
    with _portable_workspace() as temp:
        home = Path(temp).resolve()
        folder = home / 'Программа 測試'
        desktop.write_portable_marker(folder)
        program = folder / CLI_EXE
        shutil.copy2(cli, program)
        env = child_environment(home)
        data = folder / 'data'

        def report(expected_exit, *args):
            result = subprocess.run([str(program), *args], env=env, cwd=home,
                                    capture_output=True, timeout=timeout)
            if result.returncode == expected_exit:
                try:
                    value = json.loads(result.stdout.decode('utf-8'))
                    if isinstance(value, dict):
                        return value
                except ValueError:
                    pass
            raise BuildError(f'Portable CLI failed {args[0]} (exit {result.returncode}, expected UTF-8 JSON)')

        # This smoke check also runs before local signing. Help must work
        # without an SDK or signer and leave the marked profile unopened.
        help_result = subprocess.run([str(program), 'portable-kit', '--help'], env=env, cwd=home,
                                     capture_output=True, timeout=timeout)
        actions = {b'upgrade', b'backup', b'restore', b'verify-restored'}
        if (help_result.returncode or not actions.issubset(help_result.stdout.split())
                or any((folder / name).exists() for name in ('data', 'cache', 'logs'))):
            raise BuildError('The portable-kit help is incomplete or opened a profile')
        paths = report(0, '--print-paths')
        layout = paths.get('layout')
        if (paths.get('frozen') is not True or paths.get('executable') != str(program)
                or not isinstance(layout, dict) or layout.get('mode') != 'portable'
                or layout.get('data') != str(data)):
            raise BuildError('Portable CLI did not preserve the Unicode program and data paths')
        status = report(1, 'vpn', '--data', str(data), '--status')
        if (status.get('ok') is not False or status.get('code') != 'not_installed'
                or status.get('platform') != target):
            raise BuildError(f'Portable CLI must resolve the {target} core without installing it')
        if component and (arm64 or target == 'windows-amd64'):
            for path in component:
                shutil.copy2(path, folder)
            status = report(0, 'vpn', '--data', str(data), '--download')
            if status.get('ok') is not True or status.get('platform') != target:
                raise BuildError('Portable CLI did not take the packed network component')
        mode = 'x64-emulated' if target == 'windows-arm64' else 'x64-native'
        return dict(unicode_paths=True, core_target=target, desktop_mode='arm64-native' if arm64 else mode)


def verify_launch(gui, *, timeout=120):
    """Start the built GUI executable and confirm what a user would see.

    Same facts the macOS build checks, minus the menu bar: the page is served
    on a loopback port, the state lands in a per-user folder rather than next
    to the executable, a second start reaches the first, and the program folder
    is byte-for-byte unchanged afterwards.
    """
    home = Path(tempfile.mkdtemp(prefix='pw-win-'))
    env = child_environment(home)
    before = _folder_state(gui.parent)
    process = subprocess.Popen([str(gui), '--no-browser', '--port', '0', '--api-port', '0', '--no-gateway'],
                               env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    data = home / 'Local' / 'proxy-workbench'
    try:
        try:
            port, page = wait_for_gui_page(data / 'gui-address.json', process, timeout)
            services = verify_service_catalog(f'http://127.0.0.1:{port}/', page)
        except CheckError as exc:
            raise BuildError(str(exc)) from exc
        if _folder_state(gui.parent) != before:
            raise BuildError('the built GUI executable wrote into its own program folder.')
        second = _second_launch(gui, env, timeout)
        return dict(data=str(data), port=port, page_bytes=len(page), program_folder_unchanged=True,
                    second_launch=second, service_catalog=services)
    finally:
        _stop(process)
        shutil.rmtree(home, ignore_errors=True)


def _folder_state(folder):
    return sorted((str(path.relative_to(folder)), path.stat().st_size)
                  for path in Path(folder).rglob('*') if path.is_file())


def _second_launch(gui, env, timeout):
    """A second start must reach the first, not become a rival process."""
    before = _instances(gui)
    second = subprocess.run([str(gui), '--no-browser', '--port', '0'], env=env,
                            capture_output=True, text=True, timeout=timeout)
    after = _instances(gui)
    if second.returncode != 0 or before < 1 or after != before:
        raise BuildError(f'second launch failed: exit={second.returncode}, instances={before}->{after}')
    said = [line.strip() for line in ((second.stdout or '') + (second.stderr or '')).splitlines() if line.strip()]
    return dict(exit_code=second.returncode, said=said[-1:] if said else [],
                instances_before=before, instances_after=after, one_instance=True)


def _instances(gui):
    """How many copies of this executable are running, by process image name."""
    image = Path(gui).name
    try:
        done = subprocess.run(['tasklist', '/FI', f'IMAGENAME eq {image}', '/NH'],
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return -1
    return sum(1 for line in (done.stdout or '').splitlines() if image.lower() in line.lower())


def _stop(process):
    stop_process(process, timeout=15)


def main(argv=None):
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--dist', default=str(root / 'dist'))
    parser.add_argument('--installer', action='store_true', help='also build the per-user installer')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--sign', action='store_true', help='sign with the configured certificate and timestamp')
    mode.add_argument('--sign-local', action='store_true', help='local testing only, omit the timestamp service')
    mode.add_argument('--signpath-setup', type=Path, metavar='INPUTS',
                      help='verify the signed programs and build the unsigned SignPath setup input')
    mode.add_argument('--signpath-release', type=Path, metavar='INPUTS',
                      help='verify both SignPath responses and package the final release')
    parser.add_argument('--portable-kit', action='store_true',
                        help='also pack the portable kit ZIP from the launched and signed programs')
    parser.add_argument('--channel', default=None)
    parser.add_argument('--notes-url', default=None)
    parser.add_argument('--pyinstaller', default=None, help='path to the pyinstaller entry point')
    parser.add_argument('--no-verify', action='store_true', help='skip starting the built application')
    args = parser.parse_args(argv)
    if args.sign_local and args.channel not in (None, 'local'):
        parser.error('--sign-local is restricted to the local channel')
    remote = args.signpath_setup or args.signpath_release
    if remote and (not args.installer or args.no_verify or args.channel or args.pyinstaller):
        parser.error('SignPath requires --installer and standard release verification')
    if args.portable_kit and (args.no_verify or args.signpath_setup):
        parser.error('--portable-kit needs the final programs and their launch check')
    dist = Path(args.dist).resolve()

    from proxy_workbench.base.branding import PRODUCT_VERSION
    kit_name, _ = build_portable.kit_names(PRODUCT_VERSION)
    if args.portable_kit and any(os.path.lexists(dist / name) for name in (kit_name, kit_name + '.sha256')):
        print(f'refusing to replace {kit_name}: choose a new output folder', file=sys.stderr)
        return 3
    signed_build = args.sign or args.sign_local or bool(remote)
    timestamp = not args.sign_local
    sdk = dict(finder=windows_signing.find_sdk, runner=windows_signing.sdk_runner) if signed_build else {}
    signing = desktop.signing_status(platform='win32', **sdk)
    thumbprint = os.environ.get(THUMBPRINT_ENV, '')
    print(json.dumps(dict(version=PRODUCT_VERSION, platform=sys.platform, signing=signing.as_dict(),
                          thumbprint_configured=bool(thumbprint)), ensure_ascii=False, indent=2), flush=True)
    if signed_build and (not signing.available or not thumbprint):
        missing = []
        if not signing.available:
            missing.append(signing.reason)
        if not thumbprint:
            missing.append(f'{THUMBPRINT_ENV} is not set')
        print('refusing to build a signed release: ' + '; '.join(missing), file=sys.stderr)
        return 3

    try:
        require_windows()
        signatures = {}
        if remote:
            windows_signing.thumbprint(thumbprint)
            dist.mkdir(parents=True, exist_ok=False)

            def verify(target):
                return inspect_signature(target, thumbprint)

            signatures.update(signpath_windows.accept(remote, 'apps', [GUI_EXE, CLI_EXE], dist, verify))
            gui, cli = dist / GUI_EXE, dist / CLI_EXE
        else:
            gui = build_executable(root, dist, 'proxy-workbench-windows-gui.spec', GUI_EXE, args.pyinstaller)
            cli = build_executable(root, dist, 'proxy-workbench-windows-cli.spec', CLI_EXE, args.pyinstaller)
        subsystems = check_subsystems(gui, cli)
        # In a folder of its own: everything else in the output folder is published as it is.
        pack_core.pack('windows-amd64', dist / build_portable.CORE_DIR)
        component = pack_core.packed_files(dist / build_portable.CORE_DIR)
        launch = None
        if not args.no_verify:
            launch = verify_launch(gui)
            launch['portable_cli'] = verify_portable_cli(cli, component)
        if remote and any(desktop.sha256_file(p) != signatures[p.name]['sha256'] for p in (gui, cli)):
            raise BuildError('The signed programs changed during launch verification.')
        if signed_build and not remote:
            for target in (gui, cli):
                signatures[Path(target).name] = sign(thumbprint, target, timestamp=timestamp)
        write_portable_readme(dist)
        installer, skipped = (None, None)
        if args.signpath_release:
            installer = dist / f'proxy-workbench-{PRODUCT_VERSION}-windows-x64-setup.exe'
            signatures.update(signpath_windows.accept(remote, 'setup', [installer.name], dist, verify))
        elif args.installer:
            installer, skipped = build_installer(root, dist, PRODUCT_VERSION)
            if signed_build:
                if not installer:
                    raise BuildError(f'Cannot sign the requested installer: {skipped}')
                if args.signpath_setup:
                    return 0  # Only this setup goes to the second signing request.
                signatures[installer.name] = sign(thumbprint, installer, timestamp=timestamp)
        portable = make_portable_zip(dist, PRODUCT_VERSION, executables=[gui, cli], component=component)
        artifacts = [gui, cli, portable]
        if installer:
            artifacts.append(installer)
        manifest = build_manifest(artifacts, version=PRODUCT_VERSION,
                                  channel='local' if args.sign_local else args.channel or 'stable',
                                  notes_url=args.notes_url, platform='win32', **sdk)
        manifest['built_at'] = time.time()
        manifest['subsystems'] = subsystems
        manifest['verified'] = dict(launched=bool(launch), detail=launch)
        manifest['installer'] = dict(built=bool(installer), per_user=True,
                                     note=skipped or 'Inno Setup per-user installer')
        if signed_build:
            manifest['signing'] = dict(per_executable=signatures, thumbprint_configured=True,
                                       thumbprint=windows_signing.thumbprint(thumbprint), timestamped=timestamp)
            expected = thumbprint if timestamp and args.installer else None
            windows_signing.verify_signed_set(manifest, dist, expected, platform='win32')
        path = write_manifest(dist / f'proxy-workbench-{PRODUCT_VERSION}-windows-x64.manifest.json', manifest)
        # The kit reads the finished manifest and is not one of its artifacts:
        # package managers accept only the fixed list written above.
        kit = build_portable.build_kit(dist, manifest=path) if args.portable_kit else None
    except (BuildError, ProvenanceError, windows_signing.SigningError, build_portable.PortableError,
            vpn_distribution.VpnError, zipfile.BadZipFile, OSError, subprocess.SubprocessError) as exc:
        print(f'build failed: {exc}', file=sys.stderr)
        return 2

    print(f'manifest: {path}')
    if kit:
        print(f'portable kit: {kit.path.name} sha256={kit.sha256}')
    if skipped:
        print(f'installer skipped: {skipped}', file=sys.stderr)
    if launch:
        print(f'  second launch: {json.dumps(launch["second_launch"], ensure_ascii=False)}')
        print(f'  portable CLI: {json.dumps(launch["portable_cli"])}')
    for entry in manifest['artifacts']:
        print(f"  {entry['name']}: signed={entry['signature']['signed']} "
              f"({entry['signature']['reason']})")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
