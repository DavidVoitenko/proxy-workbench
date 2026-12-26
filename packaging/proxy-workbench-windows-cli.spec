# Windows CLI build: the existing command line in its own console executable.
#
#   pyinstaller --noconfirm packaging/proxy-workbench-windows-cli.spec
#
# Same entry point as the wheel's console script, so `proxy-workbench-cli.exe
# scan ...` and `pipx run proxy-workbench scan ...` behave the same way.
from pathlib import Path
import os
import runpy

root = Path(SPECPATH).parent
# run_path keeps this folder out of sys.path, where PyInstaller would look for modules.
package_files = runpy.run_path(str(root / 'packaging' / 'package_files.py'))

analysis = Analysis(
    [str(root / 'packaging' / 'cli_launcher.py')],
    pathex=[str(root), str(root / 'packaging')],
    datas=package_files['frozen_data'](windows=True),
    hiddenimports=[*package_files['frozen_imports'](), 'portable_windows_upgrade', 'build_portable',
                   'windows_kit_format', 'windows_signing'],
    # Release tooling is only used by windows_signing.verify_signed_set at build time.
    excludes=[*package_files['UNUSED'], 'package_managers'],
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
    name='proxy-workbench-cli',
    console=True,
    version=os.environ.get('PWB_WINDOWS_VERSION_FILE'),
    icon=str(root / 'packaging' / 'icon' / 'workbench.ico'),
    upx=False,
)
