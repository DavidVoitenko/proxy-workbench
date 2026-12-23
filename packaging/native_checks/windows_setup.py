"""Install and remove the real Windows setup on a disposable machine and compare the user's Path.

Inno Setup compiles packaging/windows-installer.iss with two harmless system
programs in place of the application, so nothing has to be built first. Each
round installs twice with the PATH task selected, lets another program add an
entry after ours, uninstalls and expects every other character of Path back.
The guard process puts the first value back at the end, whatever happens here.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from split_tun import ROOT, Machine, disposable, finish, require, wait, windows_tool  # noqa: E402

SILENT = ('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')
LATER = r'C:\pwb-added-later'
_EXPANDABLE = 2  # REG_EXPAND_SZ
#: The stored Path of each round, None for a user without one. The first is the real one.
ROUNDS = ('as found', r'%USERPROFILE%\pwb-bin;;C:\pwb-tools;', None)
_WRITE = ('import json, sys, winreg\nvalue = json.loads(sys.argv[1])\n'
          'with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_ALL_ACCESS) as key:\n'
          '    if value is not None: winreg.SetValueEx(key, "Path", 0, *value)\n'
          '    elif any(winreg.EnumValue(key, n)[0].lower() == "path" for n in range(winreg.QueryInfoKey(key)[1])):\n'
          '        winreg.DeleteValue(key, "Path")')


def stored():
    """Type and text of the user's own Path, or None."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as key:
        try:
            text, kind = winreg.QueryValueEx(key, 'Path')
        except FileNotFoundError:
            return None
    return [kind, text]


def write(value):
    subprocess.run(write_command(value), check=True, timeout=60)


def write_command(value):
    return [sys.executable, '-c', _WRITE, json.dumps(value)]


def compile_setup(work):
    from build_windows import iscc_path
    from proxy_workbench.base.branding import PRODUCT_VERSION

    compiler = iscc_path()
    require(compiler, 'inno_setup_missing')
    source = work / 'source'
    source.mkdir()
    for name in ('proxy-workbench-gui.exe', 'proxy-workbench-cli.exe'):
        shutil.copyfile(windows_tool('where.exe'), source / name)
    (source / 'portable-README.txt').write_text('native check', encoding='ascii')
    (source / 'core').mkdir()
    (source / 'core' / 'mihomo-SOURCE.txt').write_text('native check', encoding='ascii')
    done = subprocess.run([compiler, '/Q', f'/DProductVersion={PRODUCT_VERSION}', f'/DOutDir={work}',
                           f'/DSourceDir={source}', '/Fsetup', str(ROOT / 'packaging/windows-installer.iss')],
                          capture_output=True, timeout=300)
    require(done.returncode == 0, 'setup_not_compiled', (done.stdout + done.stderr)[-2000:].decode('utf-8', 'replace'))
    return work / 'setup.exe'


def check_round(machine, setup, app, before):
    write(before)
    mine = [_EXPANDABLE, f'{before[1] if before else ""};{app}']
    install = [str(setup), *SILENT, '/NOICONS', '/MERGETASKS=addtopath,!desktopicon', f'/DIR={app}']
    remove = [str(app / 'unins000.exe'), *SILENT]
    machine.change('setup', install, [remove], seconds=180)
    require(stored() == mine, 'path_entry_missing', repr(stored()))
    machine.change('update', install, [], seconds=180)
    require(stored() == mine, 'path_entry_repeated', repr(stored()))
    expected = before and [_EXPANDABLE, f'{before[1]};{LATER}']
    if before:
        write([_EXPANDABLE, f'{mine[1]};{LATER}'])
    machine.change('removal', remove, [], seconds=180)
    # The uninstaller continues from a temporary copy of itself.
    wait(lambda: not app.exists(), 'program_folder_left', 60)
    machine.ask('forget', label='setup')
    require(stored() == expected, 'path_changed', f'{stored()!r} instead of {expected!r}')


def run():
    disposable(('win32',))
    with tempfile.TemporaryDirectory(prefix='pwb-setup-') as work, Machine() as machine:
        work = Path(work).resolve()
        setup = compile_setup(work)
        found = stored()
        machine.change('path', [], [write_command(found)], attempts=3)
        for number, path in enumerate((found and found[1], *ROUNDS[1:])):
            check_round(machine, setup, work / f'Программа {number}', path and [_EXPANDABLE, path])
    require(stored() == found, 'path_not_restored')
    return dict(ok=True, platform='windows', rounds=len(ROUNDS), restored=True)


def main(argv=None):
    argparse.ArgumentParser(description=__doc__, allow_abbrev=False).parse_args(argv)
    return finish('Windows setup and Path', run)


if __name__ == '__main__':
    raise SystemExit(main())
