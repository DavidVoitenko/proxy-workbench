# Windows GUI build: no console window on double-click, browser GUI as before.
#
#   pyinstaller --noconfirm packaging/proxy-workbench-windows-gui.spec
#
# console=False is the whole point of this file (F23: "GUI без лишней консоли").
# The CLI ships separately as proxy-workbench-windows-cli.spec, because a
# windowed process has nowhere to print.
#
# The entry point is the same one the installed command uses, so this one file
# is the whole product: no arguments start the desktop host, ``gui`` (or
# ``--no-desktop``) opens the interface alone, and a command word such as
# ``scan`` runs the command line.  That last part is not optional - the
# interface starts its worker by running this very executable again with
# ``scan`` in front of it, so a build that could not route it could never
# check a single proxy.
from pathlib import Path
import os
import runpy

root = Path(SPECPATH).parent
# run_path keeps this folder out of sys.path, where PyInstaller would look for modules.
package_files = runpy.run_path(str(root / 'packaging' / 'package_files.py'))

analysis = Analysis(
    [str(root / 'packaging' / 'desktop_launcher.py')],
    pathex=[str(root)],
    datas=package_files['frozen_data'](windows=True),
    hiddenimports=[*package_files['frozen_imports'](), 'pystray._win32', 'PIL.PngImagePlugin'],
    excludes=[*package_files['UNUSED']],
)
analysis.datas += package_files['notices'](analysis)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    # Redirected host reports and startup errors must preserve Unicode paths.
    [('X utf8', None, 'OPTION')],
    name='proxy-workbench-gui',
    console=False,
    version=os.environ.get('PWB_WINDOWS_VERSION_FILE'),
    icon=str(root / 'packaging' / 'icon' / 'workbench.ico'),
    upx=False,
)
