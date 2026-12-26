"""Exercise the real per-user installer on a disposable Windows runner."""
from pathlib import Path
import subprocess
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).parent / 'native_checks'))

from split_tun import Machine, disposable, finish, require, wait
from system_proxy_macos import Gateway
from system_proxy_windows import Windows
from windows_setup import SILENT, stored, write, write_command
import ci_windows as ci
from build_windows import _portable_workspace
from verify_delivery import launch, stop


def restart_after_interruption(gui, cli, env, home, data):
    """Leave both records of a lost session, without a surviving watchdog."""
    disposable(('win32',))
    from proxy_workbench.network import system_proxy as sp, system_proxy_windows as win
    from proxy_workbench.unblock.service.service import Private

    switch = sp.Switch(home / '.proxy-workbench' / 'system-proxy', sp.Windows, win.Operations())
    marks = data / 'unblock' / 'running.json'
    system = Windows()
    with Machine() as machine, Gateway() as gateway:
        original = system.saved()
        machine.change('system_proxy', None, system.undo(original), attempts=3)
        system.prepare(machine)
        require(not system.active(), 'proxy_already_on')
        before = system.saved()
        with switch._guard():
            saved = switch.operations.read()
            Private(marks).set(system_proxy=gateway.port)
            switch._save(switch._record(saved, gateway.port))
            require(switch.operations.compare_exchange(saved, sp.Windows.target(gateway.port)), 'proxy_not_set')
        system.fetch()
        process, _ = launch(gui, env, data=data, extra=['--no-tray'])
        try:
            wait(lambda: not switch.journal.exists() and not Private(marks).get('system_proxy'),
                 'recovery_pending_on_restart', 60)
            require(system.saved() == before and not system.active(), 'recovery_incomplete')
            subprocess.run([cli, '--quit'], env=env, cwd=home, check=True, timeout=90)
            require(process.wait(timeout=45) == 0, 'restart_exit_failed')
        finally:
            stop(process)


def unpack(archive, folder, expected):
    require(0 < archive.stat().st_size <= ci.kit.MAX_KIT_BYTES, 'archive_size')
    with zipfile.ZipFile(archive) as source:
        entries = source.infolist()
        require(len(entries) == len(expected) and set(source.namelist()) == expected.keys(), 'archive_members')
        for item in entries:
            ci.kit._check_plain(item)
            source.extract(item, folder)
    ci.check_programs(folder, expected)


def registered():
    import winreg
    key = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6C0B2F1E-6C3B-4E3E-9E2B-7C7B1D0E5A21}_is1'
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key):
            return True
    except FileNotFoundError:
        return False


def check_path(app, install, uninstall, run):
    """The installer may encounter literal percent signs or a pre-existing entry."""
    disposable(('win32',))
    with Machine() as machine:
        machine.change('path', None, [write_command(stored())], attempts=3)
        for path in (r'C:\Tools\%USERNAME%', f'C:\\Other;{app};C:\\Later'):
            write([1, path])
            try:
                run(*install)
                expected = path if str(app) in path.split(';') else f'{path};{app}'
                require(stored() == [1, expected], 'literal_path_changed')
            finally:
                if uninstall.is_file():
                    run(uninstall, *SILENT)
                    wait(lambda: not app.exists(), 'path_test_files_left', 60)
            require(stored() == [1, path] and not registered(), 'existing_path_lost')


def check(dist):
    disposable(('win32',))
    setup, = dist.glob('*-setup.exe')
    archive, = dist.glob('*-portable.zip')
    before = stored()
    require(not registered(), 'existing_install')
    # Inno finishes removing its temporary copy after the launcher exits.
    with _portable_workspace() as temp:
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
            # The GUI check needs a clean profile to prove it uses the packed core.
            with ci.offline(app):
                ci.launch(app, env, portable=False)
            core, = (data / 'vpn-core').glob('mihomo-*.exe')
            digest = ci.desktop.sha256_file(core)
            note = app / 'mihomo-my-notes.txt'
            note.write_text('keep', encoding='ascii')
            process, _ = launch(gui, env, data=data, extra=['--no-tray'])
            try:
                refused = subprocess.run(install, env=env, cwd=home, timeout=180)
                require(refused.returncode == 7 and process.poll() is None, 'silent_close_without_consent')
                run(*install, '/PWBQUIT=1')
                require(process.wait(timeout=45) == 0, 'unclean_update')
            finally:
                stop(process)
            require(stored()[1].split(';').count(str(app)) == 1, 'duplicate_path')
            require(note.read_text(encoding='ascii') == 'keep', 'unrelated_file_lost')
            note.unlink()
            require(core.is_file() and ci.desktop.sha256_file(core) == digest, 'lost_profile')
            expected = {p.name: ci.desktop.sha256_file(p) for p in app.iterdir()
                        if p.name in ci.kit.LEGACY_MEMBERS or p.name.startswith('mihomo-')}
            restart_after_interruption(gui, cli, env, home, data)
            with ci.offline(app):
                ci.component(app, env, data, 'ok')
            run(cli, 'unblock', 'undo', '--everything', '--yes')
            require(not data.exists(), 'profile_left')
        finally:
            if uninstall.is_file():
                run(uninstall, *SILENT)
                wait(lambda: not app.exists(), 'files_left', 60)
        require(not registered() and stored() == before and not data.exists()
                and not (home / 'Roaming' / 'proxy-workbench').exists()
                and not (home / '.proxy-workbench' / 'system-proxy').exists(), 'uninstall_incomplete')
        check_path(app, install, uninstall, run)
        require(stored() == before and not data.exists(), 'path_test_leftovers')
        folder = work / 'Копия ZIP'
        unpack(archive, folder, expected)
        other = ci.environment(work / 'Второй пользователь')
        subprocess.run([folder / ci.kit.CLI_EXE, '--portable'], env=other, cwd=folder, check=True, timeout=90)
        with ci.offline(folder):
            ci.launch(folder, other, portable=True)
    return dict(ok=True, installed=True, updated=True, recovered_on_restart=True, removed=True, portable=True)


if __name__ == '__main__':
    raise SystemExit(finish('Windows setup', lambda: check(Path(sys.argv[1]).resolve())))
