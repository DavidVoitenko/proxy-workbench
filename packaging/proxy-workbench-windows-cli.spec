# Windows CLI build: the existing command line in its own console executable.
#
#   pyinstaller --noconfirm packaging/proxy-workbench-windows-cli.spec
#
# Same entry point as the wheel's console script, so `proxy-workbench-cli.exe
# scan ...` and `pipx run proxy-workbench scan ...` behave the same way.
from pathlib import Path
import os

root = Path(SPECPATH).parent
package = root / 'proxy_workbench'

analysis = Analysis(
    [str(root / 'packaging' / 'cli_launcher.py')],
    pathex=[str(root)],
    datas=[(str(root / 'docs' / 'demo.*'), 'proxy_workbench/demo'),
           (str(root / 'examples' / 'gallery' / '*.json'), 'proxy_workbench/gallery'),
           (str(root / 'docs' / 'checksums-v3.2.0.txt'), 'proxy_workbench/demo'),
           (str(root / 'docs' / 'checksums-v3.1.0.txt'), 'proxy_workbench/demo'),
           (str(root / 'docs' / 'privacy*.md'), 'proxy_workbench/demo'),
           (str(package / 'ui'), 'proxy_workbench/ui'), (str(package / 'data'), 'proxy_workbench/data'), (str(package / 'sources.json'), 'proxy_workbench'), (str(package / 'source-catalog.json'), 'proxy_workbench'), (str(package / 'openapi.json'), 'proxy_workbench'), (str(package / 'vpn-cores.json'), 'proxy_workbench')],
    hiddenimports=['socksio', 'keyring', 'tzdata', 'proxy_workbench.gui', 'proxy_workbench.proxytool',
                   'proxy_workbench.__main__'],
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
    name='proxy-workbench-cli',
    console=True,
    version=os.environ.get('PWB_WINDOWS_VERSION_FILE'),
    upx=False,
)
