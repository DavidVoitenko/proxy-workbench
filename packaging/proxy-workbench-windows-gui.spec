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

root = Path(SPECPATH).parent
package = root / 'proxy_workbench'

analysis = Analysis(
    [str(root / 'packaging' / 'desktop_launcher.py')],
    pathex=[str(root)],
    datas=[(str(root / 'docs' / 'demo.*'), 'proxy_workbench/demo'),
           (str(root / 'examples' / 'gallery' / '*.json'), 'proxy_workbench/gallery'),
           (str(root / 'docs' / 'assets' / 'social-preview.png'), 'docs/assets'),
           (str(root / 'docs' / 'checksums-v3.2.0.txt'), 'proxy_workbench/demo'),
           (str(root / 'docs' / 'checksums-v3.1.0.txt'), 'proxy_workbench/demo'),
           (str(root / 'docs' / 'privacy*.md'), 'proxy_workbench/demo'),
           (str(package / 'ui'), 'proxy_workbench/ui'), (str(package / 'data'), 'proxy_workbench/data'), (str(package / 'sources.json'), 'proxy_workbench'), (str(package / 'source-catalog.json'), 'proxy_workbench'), (str(package / 'openapi.json'), 'proxy_workbench'), (str(package / 'vpn-cores.json'), 'proxy_workbench')],
    hiddenimports=['socksio', 'keyring', 'tzdata', 'proxy_workbench.desktop', 'proxy_workbench.gui', 'proxy_workbench.proxytool',
                   'proxy_workbench.__main__', 'pystray._win32', 'PIL.PngImagePlugin'],
    excludes=['tkinter', 'unittest', 'pydoc'],
)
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
    upx=False,
)
