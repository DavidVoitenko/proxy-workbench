"""Build and launch native Windows ARM64 programs before staging their two downloads."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import sys
import sysconfig
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.delivery import release_provenance as origin


def names(version):
    if not origin.TAG.fullmatch('v' + version):
        raise ValueError('Invalid release version')
    base = f'proxy-workbench-{version}-windows-arm64'
    return f'{base}-setup.exe', f'{base}-portable.zip'


def included(tag):
    """The release verifier must know the complete set before we can attach it."""
    pair = names(tag.removeprefix('v'))
    required = {*pair, *(name + '.sha256' for name in pair)}
    listed = origin.asset_names(tag)
    if listed & required and not required <= listed:
        raise ValueError('Incomplete ARM64 release inventory')
    return required <= listed


def checksum(path):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 512 << 20:
        raise ValueError(f'Invalid ARM64 download: {path.name}')
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify(folder, version):
    """Bind the Windows job to the exact pair launched by the ARM runner."""
    pair = names(version)
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError('Expected an ARM64 build folder')
    if {p.name for p in folder.iterdir()} != {*pair, *(n + '.sha256' for n in pair)}:
        raise ValueError('Expected only the ARM64 installer, ZIP and their checksums')
    sums = {}
    for name in pair:
        sums[name] = checksum(folder / name)
        sidecar = folder / (name + '.sha256')
        if sidecar.is_symlink() or not sidecar.is_file() or sidecar.stat().st_size > 256 or (
                sidecar.read_bytes() != origin.checksum_bytes({name: sums[name]})):
            raise ValueError(f'Incorrect checksum for {name}')
    return hashlib.sha256(origin.checksum_bytes(sums)).hexdigest()


def build(destination):
    import build_windows as win

    win.require_windows()
    if sysconfig.get_platform() != 'win-arm64' or win.vpn_distribution._target() != 'windows-arm64':
        raise win.BuildError('Use native ARM64 Python on Windows ARM64')
    if os.path.lexists(destination):
        raise win.BuildError('Use a new folder for the ARM64 build')
    destination.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        work = Path(temp)
        gui = win.build_executable(ROOT, work, 'proxy-workbench-windows-gui.spec', win.GUI_EXE)
        cli = win.build_executable(ROOT, work, 'proxy-workbench-windows-cli.spec', win.CLI_EXE)
        win.check_subsystems(gui, cli, arm64=True)
        core = work / 'core'
        win.pack_core.pack('windows-arm64', core)
        component = win.pack_core.packed_files(core)
        win.verify_launch(gui)
        win.verify_portable_cli(cli, component, arm64=True)

        readme = ('Proxy Workbench - Windows ARM64\n\n'
                  'Run proxy-workbench-gui.exe to open the app or proxy-workbench-cli.exe for commands.\n'
                  'Keep the included Mihomo ARM64 ZIP next to both programs for the first connection.\n'
                  'See mihomo-LICENSE.txt and mihomo-SOURCE.txt for its licence and source.\n\n'
                  'Licenses:' + win.PORTABLE_README.split('Licenses:', 1)[1])
        win.write_portable_readme(work, readme)
        setup, reason = win.build_installer(ROOT, work, PRODUCT_VERSION, arm64=True)
        if not setup:
            raise win.BuildError(reason)
        ready = work / 'ready'
        ready.mkdir()
        installer, archive = names(PRODUCT_VERSION)
        setup.rename(ready / installer)
        win.make_portable_zip(work, PRODUCT_VERSION, executables=[gui, cli], component=component,
                              out=ready / archive, readme=readme)
        for name in installer, archive:
            (ready / (name + '.sha256')).write_bytes(origin.checksum_bytes({name: checksum(ready / name)}))
        pin = verify(ready, PRODUCT_VERSION)
        ready.rename(destination)
    return pin


def stage(source, destination, expected_sha256, version=PRODUCT_VERSION):
    """Copy a verified ARM64 pair into the common Windows dist folder without overwriting."""
    if not included('v' + version):
        raise ValueError('Unrecognized ARM64 release')
    if not expected_sha256 or verify(source, version) != expected_sha256:
        raise ValueError('The ARM64 files changed after launch verification')
    if destination.is_symlink() or not destination.is_dir():
        raise ValueError('Destination must be an existing directory')
    for path in sorted(source.iterdir()):
        with path.open('rb') as inp, (destination / path.name).open('xb') as out:
            shutil.copyfileobj(inp, out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--dist', type=Path)
    mode.add_argument('--included', metavar='TAG')
    mode.add_argument('--stage', type=Path)
    parser.add_argument('--dest', type=Path, default=Path('dist'))
    args = parser.parse_args(argv)
    if args.included:
        try:
            flag = included(args.included)
        except ValueError as exc:
            parser.error(str(exc))
        print('windows_arm64=' + str(flag).lower())
    elif args.stage:
        try:
            stage(args.stage, args.dest, os.environ.get('ARM64_SHA256', ''), PRODUCT_VERSION)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
    else:
        pin = build(args.dist.resolve())
        print('Windows ARM64 verified:', pin)
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as output:
                print('sha256=' + pin, file=output)


if __name__ == '__main__':
    main()
