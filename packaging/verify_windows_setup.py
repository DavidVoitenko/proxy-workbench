"""Exercise the real per-user installer on a disposable Windows runner."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
import subprocess
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).parent / 'native_checks'))

from split_tun import Machine, disposable, finish, require, run_tests, wait
from system_proxy_macos import Gateway
from system_proxy_windows import Windows, end_session
from windows_setup import SILENT, stored, write, write_command
import ci_windows as ci
from build_windows import _portable_workspace
from verify_delivery import launch, stop


@contextmanager
def interrupted_connection(home, data):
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
        yield
        wait(lambda: not switch.journal.exists() and not Private(marks).get('system_proxy'),
             'recovery_pending', 60)
        require(system.saved() == before and not system.active(), 'recovery_incomplete')


def family(pid):
    """A packed program is two processes: the launcher and the application."""
    from proxy_workbench.unblock.connection.elevated_windows import _parents
    return [pid, *(child for child, parent in _parents().items() if parent == pid)]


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


def added_path():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Proxy Workbench') as key:
            return winreg.QueryValueEx(key, 'AddedPath')[0]
    except FileNotFoundError:
        return None


def check_path(app, install, uninstall, run):
    """The installer may encounter literal percent signs or a pre-existing entry."""
    disposable(('win32',))
    with Machine() as machine:
        machine.change('path', None, [write_command(stored())], attempts=3)
        for kind, path in ((1, r'C:\Tools\%USERNAME%'), (1, f'C:\\Other;{app};C:\\Later'),
                           (2, r'%USERPROFILE%\bin;;C:\Tools;')):
            write([kind, path])
            existing = str(app) in path.split(';')
            try:
                run(*install)
                expected = path if existing else f'{path};{app}'
                require(stored() == [kind, expected], 'literal_path_changed')
                require(added_path() == (None if existing else str(app)), 'path_ownership_incorrect')
                if kind == 2:
                    write([kind, expected + r';C:\Later'])
                    path += r';C:\Later'
            finally:
                if uninstall.is_file():
                    run(uninstall, *SILENT)
                    wait(lambda: not app.exists(), 'path_test_files_left', 60)
            require(stored() == [kind, path], 'existing_path_lost')
            require(not registered() and added_path() is None, 'path_registration_left')


def check(dist):
    disposable(('win32',))
    run_tests(('tests.base.test_download_guidance.DownloadGuidance.test_windows_checks_just_the_file_copied_from_explorer',
               'tests.desktop.test_windows_login195.WindowsLogin.test_windows_runs_the_exact_generated_line_with_a_local_argv_probe',
               *('tests.desktop.test_windows_session_end.' + name for name in (
                   'Window', 'Settings', 'Host', 'DoubleClick.test_a_program_opened_inside_the_zip_asks_first'))))
    setup, = dist.glob('*-setup.exe')
    archive, = dist.glob('*-portable.zip')
    before = stored()
    require(not registered() and added_path() is None, 'existing_install')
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
            with ExitStack() as cleanup:
                with interrupted_connection(home, data):
                    process, _ = launch(gui, env, data=data, extra=['--no-tray'])
                    cleanup.callback(stop, process)
                # Windows signs the person out while the installed program is open.
                end_session(*family(process.pid), leaves=True)
                require(process.wait(timeout=45) == 0, 'sign_out_exit_failed')
            with ci.offline(app):
                ci.component(app, env, data, 'ok')
            # A silent uninstall must restore the proxy but keep the profile.
            with interrupted_connection(home, data):
                run(uninstall, *SILENT)
                wait(lambda: not app.exists(), 'uninstall_after_interruption_failed', 60)
            require(not registered() and stored() == before and added_path() is None, 'registration_left')
            require(core.is_file() and ci.desktop.sha256_file(core) == digest, 'silent_removal_lost_profile')
            run(setup, *SILENT, f'/DIR={app}', '/NOICONS', '/MERGETASKS=!addtopath,!desktopicon')
            require(stored() == before and added_path() is None, 'path_changed_without_consent')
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
        readme = (folder / ci.kit.PORTABLE_README).read_text(encoding='utf-8')
        require(r'.\proxy-workbench-cli.exe --portable' in readme, 'missing_portable_instructions')
        with ci.offline(folder):
            ci.launch(folder, env, portable=False)
        run(folder / ci.kit.CLI_EXE, 'unblock', 'undo', '--everything', '--yes')
        require(not data.exists(), 'zip_profile_left')
        other = ci.environment(work / 'Второй пользователь')
        subprocess.run([folder / ci.kit.CLI_EXE, '--portable'], env=other, cwd=folder, check=True, timeout=90)
        # Windows stops at 260 characters, and the files of the program lie some folders deeper.
        deep = work / (('Папка с длинным именем ' * 9)[:max(1, 170 - len(str(work)))].strip() + '!')
        folder.rename(deep)
        with ci.offline(deep):
            ci.launch(deep, other, portable=True)
            ci.component(deep, other, deep / 'data', 'ok')
    return dict(ok=True, installed=True, updated=True, recovered_on_restart=True, left_at_sign_out=True,
                recovered_on_uninstall=True, removed=True, zip_per_user=True, portable=True,
                portable_path=len(str(deep)))


if __name__ == '__main__':
    raise SystemExit(finish('Windows setup', lambda: check(Path(sys.argv[1]).resolve())))
