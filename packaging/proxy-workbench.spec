# PyInstaller build: one executable that opens the GUI when started without arguments.
# Build with: pyinstaller packaging/proxy-workbench.spec
from pathlib import Path
import runpy

root = Path(SPECPATH).parent
# run_path keeps this folder out of sys.path, where PyInstaller would look for modules.
package_files = runpy.run_path(str(root / 'packaging' / 'package_files.py'))

analysis = Analysis(
    [str(root / 'packaging' / 'launcher.py')],
    pathex=[str(root)],
    datas=package_files['frozen_data'](),
    hiddenimports=package_files['frozen_imports'](),
    excludes=[*package_files['UNUSED']],
)
analysis.datas += package_files['notices'](analysis)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name='proxy-workbench',
    console=True,
    upx=False,
)
