# PyInstaller build: one executable that opens the GUI when started without arguments.
# Build with: pyinstaller packaging/proxy-workbench.spec
from pathlib import Path

root = Path(SPECPATH).parent
package = root / 'proxy_workbench'

analysis = Analysis(
    [str(root / 'packaging' / 'launcher.py')],
    pathex=[str(root)],
    datas=[(str(root / 'docs' / 'demo.*'), 'proxy_workbench/demo'),
           (str(root / 'examples' / 'gallery' / '*.json'), 'proxy_workbench/gallery'),
           (str(root / 'docs' / 'checksums-v3.2.0.txt'), 'proxy_workbench/demo'),
           (str(root / 'docs' / 'checksums-v3.1.0.txt'), 'proxy_workbench/demo'),
           (str(root / 'docs' / 'privacy*.md'), 'proxy_workbench/demo'),
           (str(package / 'ui'), 'proxy_workbench/ui'), (str(package / 'data'), 'proxy_workbench/data'), (str(package / 'sources.json'), 'proxy_workbench'), (str(package / 'source-catalog.json'), 'proxy_workbench'), (str(package / 'openapi.json'), 'proxy_workbench'), (str(package / 'vpn-cores.json'), 'proxy_workbench')],
    hiddenimports=['socksio', 'keyring', 'tzdata', 'proxy_workbench.gui', 'proxy_workbench.proxytool'],
    excludes=['tkinter', 'unittest', 'pydoc'],
)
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
