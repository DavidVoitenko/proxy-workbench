"""Move a published x64 copy on a Windows computer with an ARM processor to the programs made for it, as an update does.

    python packaging/verify_move_to_arm.py DIST [--from v4.7.0]

The x64 setup and ZIP come from the published release, DIST holds the new pair for ARM. The old program saves a key and
starts with Windows. Then the same exchange runs that the program uses for an update of itself. Afterwards both programs
are made for ARM, the old network component is gone, and the key, the folder and the start with Windows are still there.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / 'native_checks'))

from split_tun import disposable, finish, require, wait, windows_tool  # noqa: E402
from windows_setup import SILENT  # noqa: E402

RUN = r'HKCU\Software\Microsoft\Windows\CurrentVersion\Run'
KEY = 'ss://YWVzLTEyOC1nY206bm90LWEtcmVhbC1wYXNzd29yZA@192.0.2.10:8388#Mine'


def machine_of(program):
    from windows_kit_format import pe_info
    with program.open('rb') as stream:
        return pe_info(stream.read(0x10000))[0]


def published(tag, folder):
    from proxy_workbench.delivery import release_provenance as origin
    names = [f'proxy-workbench-{tag[1:]}-windows-x64-{kind}' for kind in ('setup.exe', 'portable.zip')]
    for name in names:
        origin.gh('release', 'download', tag, '--repo', origin.REPOSITORY, '--dir', str(folder), '--pattern', name, timeout=600)
    return [folder / name for name in names]


def ask(program, env, *arguments, data=b''):
    done = subprocess.run([program, *arguments], input=data, env=env, cwd=env['USERPROFILE'], capture_output=True, timeout=240)
    require(done.returncode == 0, 'command_failed', f'{arguments}: {(done.stdout + done.stderr)[-1200:].decode("utf-8", "replace")}')
    return done.stdout.decode('utf-8', 'replace')


def keys(cli, env, data):
    return 'Mine' in ask(cli, env, 'unblock', '--data', str(data), 'list', '--json')


def starts_with_windows():
    import winreg                   # reg.exe would spoil the letters of other languages on the way.
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN.partition('\\')[2]) as key:
            return winreg.QueryValueEx(key, 'ProxyWorkbench')[0]
    except FileNotFoundError:
        return ''


def exchange(kind, ending, folder, download):
    from proxy_workbench.base.branding import PRODUCT_VERSION
    from proxy_workbench.desktop.updates import self_install as install
    place = install._windows(kind, folder / install.GUI, ending)
    require(place.files(PRODUCT_VERSION) == [f'proxy-workbench-{PRODUCT_VERSION}-windows-{arch}-{ending}' for arch in ('arm64', 'x64')],
            'wrong_choice', repr(place))
    require(download.name == place.file(PRODUCT_VERSION), 'wrong_file', download.name)
    step = install.Exchange(place, PRODUCT_VERSION)
    step.apply(download)
    step.forget()


def check(dist, tag):
    disposable(('win32',))
    import ci_windows as ci
    from proxy_workbench.desktop.updates import self_install as install
    from windows_kit_format import PE_MACHINE_AMD64, PE_MACHINE_ARM64
    from verify_delivery import launch, stop

    new_setup, = dist.glob('*-windows-arm64-setup.exe')
    new_zip, = dist.glob('*-windows-arm64-portable.zip')
    require(not starts_with_windows(), 'login_item_exists')
    notes = {}
    with tempfile.TemporaryDirectory(prefix='pwb-arm-', ignore_cleanup_errors=True) as temp:
        work = Path(temp).resolve()
        old_setup, old_zip = published(tag, work)
        home = work / 'Человек'
        env = ci.environment(home)
        data, app, zipped = home / 'Local' / 'proxy-workbench', home / 'Programs' / 'Программа', work / 'Копия ZIP'

        def inside(folder, machine):
            names = [path.name for path in folder.glob('mihomo-windows-*.zip')]
            require([machine_of(folder / name) for name in (install.GUI, install.CLI)] == [machine] * 2, 'wrong_processor', str(folder))
            require(len(names) == 1 and ('arm64' if machine == PE_MACHINE_ARM64 else 'amd64') in names[0], 'wrong_component', repr(names))

        def opens(folder):
            process, _ = launch(folder / install.GUI, env, data=data, extra=['--no-tray'])
            try:
                ask(folder / install.CLI, env, '--quit')
                require(process.wait(timeout=60) == 0, 'unclean_end')
            finally:
                stop(process)

        uninstall = app / 'unins000.exe'
        try:
            subprocess.run([old_setup, *SILENT, f'/DIR={app}', '/NOICONS'], check=True, env=env, timeout=240)
            inside(app, PE_MACHINE_AMD64)
            opens(app)
            ask(app / install.CLI, env, 'unblock', '--data', str(data), 'add', data=KEY.encode())
            ask(app / install.GUI, env, '--autostart', 'on')
            line = starts_with_windows()
            require(keys(app / install.CLI, env, data) and str(app) in line, 'nothing_to_keep', line)

            exchange('windows-setup', 'setup.exe', app, new_setup)
            inside(app, PE_MACHINE_ARM64)
            require(keys(app / install.CLI, env, data), 'key_lost')
            require(starts_with_windows() == line, 'login_item_lost')
            status = json.loads(ask(app / install.CLI, env, '--autostart-status'))
            require(status['enabled'] is True, 'login_item_not_recognized', repr(status))
            opens(app)
            notes['installed_copy'] = 'moved'

            import shutil
            shutil.unpack_archive(old_zip, zipped)
            inside(zipped, PE_MACHINE_AMD64)
            exchange('windows-portable', 'portable.zip', zipped, new_zip)
            inside(zipped, PE_MACHINE_ARM64)
            require(keys(zipped / install.CLI, env, data), 'key_lost')
            opens(zipped)
            notes['zip_copy'] = 'moved'
        finally:
            subprocess.run([windows_tool('reg.exe'), 'delete', RUN, '/v', 'ProxyWorkbench', '/f'], capture_output=True, timeout=30)
            if uninstall.is_file():
                subprocess.run([uninstall, *SILENT], check=True, env=env, timeout=240)
                wait(lambda: not app.exists(), 'program_folder_left', 90)
    return dict(ok=True, published=tag, settings_kept=True, login_item_kept=True, removed=True, **notes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument('dist', type=Path)
    parser.add_argument('--from', dest='tag', default='v4.7.0')
    args = parser.parse_args(argv)
    return finish('From the x64 copy to the one for ARM', lambda: check(args.dist.resolve(), args.tag))


if __name__ == '__main__':
    raise SystemExit(main())
