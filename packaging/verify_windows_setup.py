"""Exercise the real per-user installer on a disposable Windows runner."""
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).parent / 'native_checks'))

from split_tun import disposable, finish, require, wait
from windows_setup import SILENT, stored
import ci_windows as ci
from verify_delivery import launch, stop


def registered():
    import winreg
    key = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6C0B2F1E-6C3B-4E3E-9E2B-7C7B1D0E5A21}_is1'
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key):
            return True
    except FileNotFoundError:
        return False


def check(dist):
    disposable(('win32',))
    setup, = dist.glob('*-setup.exe')
    archive, = dist.glob('*-portable.zip')
    before = stored()
    require(not registered(), 'existing_install')
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp).resolve()
        home = work / 'Новый пользователь'
        env = ci.environment(home)
        app = home / 'Local' / 'Programs' / 'Моя программа'
        data = home / 'Local' / 'proxy-workbench'
        gui, cli = app / ci.kit.GUI_EXE, app / ci.kit.CLI_EXE
        uninstall = app / 'unins000.exe'

        def run(*cmd):
            subprocess.run(cmd, check=True, env=env, cwd=home, timeout=180, stdout=subprocess.DEVNULL)

        install = [setup, *SILENT, f'/DIR={app}', '/NOICONS', '/MERGETASKS=addtopath,!desktopicon']
        try:
            run(*install)
            require(registered() and uninstall.is_file() and gui.is_file(), 'install_missing')
            require(str(app) in stored()[1].split(';'), 'path_missing')
            ci.component(app, env, data, 'ok')
            process, _ = launch(gui, env, data=data, extra=['--no-tray'])
            try:
                run(*install)
                require(process.wait(timeout=45) == 0, 'unclean_update')
            finally:
                stop(process)
            require(stored()[1].split(';').count(str(app)) == 1, 'duplicate_path')
            require((data / 'vpn-core').is_dir(), 'lost_profile')
            ci.launch(app, env, portable=False)
            run(cli, 'unblock', 'undo', '--everything', '--yes')
            require(not data.exists(), 'profile_left')
        finally:
            if uninstall.is_file():
                run(uninstall, *SILENT)
                wait(lambda: not app.exists(), 'files_left', 60)
        require(not registered() and stored() == before and not data.exists(), 'uninstall_incomplete')
        folder = work / 'Копия ZIP'
        with zipfile.ZipFile(archive) as source:
            source.extractall(folder)
        ci.desktop.write_portable_marker(folder)
        ci.launch(folder, ci.environment(work / 'Второй пользователь'), portable=True)
    return dict(ok=True, installed=True, updated=True, removed=True, portable=True)


if __name__ == '__main__':
    raise SystemExit(finish('Windows setup', lambda: check(Path(sys.argv[1]).resolve())))
