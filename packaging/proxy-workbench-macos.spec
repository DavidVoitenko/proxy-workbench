# macOS .app: one self-contained bundle with the background layer inside it.
#
#   pyinstaller --noconfirm packaging/proxy-workbench-macos.spec
#   ARCHFLAGS="$(_PYTHON_SYSCONFIGDATA_NAME -A)" pyinstaller ...
#
# The bundle is read-only for a normal user, so nothing may be written next to
# the executable: proxy_workbench.desktop.host resolves per-user data/cache/logs and
# the worker gets a writable working directory.
#
# Runtime dependencies that the bundle must provide:
#
#   * the menu bar helper.  The status item is a native Swift program
#     whose source lives in proxy_workbench.desktop.tray.  On a source checkout the
#     application compiles it on first run, but an installed application has no
#     swiftc and no writable cache to compile into, so the build compiles it
#     here and collects it as data.  Without this the app runs with no menu bar
#     and says so - which is a truthful failure and a missing feature;
#   * the local explanation helper. It checks FoundationModels availability
#     on the user's Mac, independently of the build machine's model state.
#   * the interface assets.  ui/ and sources.json are read at run time, so an
#     app without them starts and shows nothing;
#   * the network component, Mihomo, as the unchanged archive of its authors
#     with its licence. The first connection then needs no download.
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

root = Path(SPECPATH).parent
package = root / 'proxy_workbench'
# This spec is a Python script, so it can import the build helper next to it
# instead of repeating how the menu bar program is compiled.
sys.path.insert(0, str(root))
sys.path.insert(0, str(Path(SPECPATH)))
import pack_core
import package_files
import tray_helper
from build_macos import cryptography_binaries
from proxy_workbench.desktop import link_handler
from proxy_workbench.reports import local_explanation

arch = os.environ.get('PROXY_WORKBENCH_BUILD_ARCH', platform.machine().lower())

# Read the version from the single place that defines it, so the bundle can
# never advertise a number the program does not report.
version = re.search(r'PRODUCT_VERSION = "([^"]+)"',
                    (package / 'base/branding.py').read_text(encoding='utf-8')).group(1)

# F22: compile the menu bar helper and collect it.  A missing swiftc stops the
# build here rather than shipping an application whose menu bar does not exist.
tray, tray_reason = tray_helper.stage(Path(root) / 'build' / 'tray')
if tray is None:
    raise SystemExit(f'the macOS bundle needs the menu bar helper and it was not built: {tray_reason}\n'
                     'Install the Xcode Command Line Tools (xcode-select --install) and build again.')
os.chmod(tray, 0o755)

# Compile even on older SDKs. The helper itself reports sdk_unavailable there.
staged_local_explanation = root / 'build' / 'local-explanation' / arch / local_explanation.HELPER_NAME
staged_local_explanation.parent.mkdir(parents=True, exist_ok=True)
subprocess.run(['swiftc', '-O', '-target', f'{arch}-apple-macosx{tray_helper.MIN_MACOS_VERSION}',
                '-o', staged_local_explanation, root / 'native' / 'local-explanation' / 'main.swift'],
               check=True, timeout=300)
os.chmod(staged_local_explanation, 0o755)

# One folder per processor, so that two builds never share it. An archive that is there already is only checked.
core = root / 'build' / 'core' / arch
pack_core.pack('darwin-arm64' if arch == 'arm64' else 'darwin-amd64', core)

analysis = Analysis(
    [str(root / 'packaging' / 'desktop_launcher.py')],
    pathex=[str(root)],
    binaries=cryptography_binaries(),
    datas=[*package_files.frozen_data(), (str(tray), tray_helper.BUNDLE_SUBFOLDER),
           *((str(path), 'proxy_workbench/core') for path in pack_core.packed_files(core))],
    # Hooks collect keyring backends and tzdata's IANA files and resource packages.
    hiddenimports=package_files.frozen_imports(),
    excludes=[*package_files.UNUSED],
)
# `unblock/_aes_ctr.py` looks for a shared OpenSSL on Linux only. On an Intel Mac PyInstaller follows its words to the one
# of Homebrew, which the app never opens and which needs the macOS of the build machine.
analysis.binaries = [row for row in analysis.binaries if row[0] != 'libcrypto.dylib']
analysis.datas += package_files.notices(analysis)
pyz = PYZ(analysis.pure)
# Onedir inside the bundle, not onefile: PyInstaller 6.22 reports that onefile
# combined with a .app bundle "clashes with macOS's security" and will be an
# error in v7.  It also keeps the packaged resources inspectable on disk, which
# is what the build verifies.
exe = EXE(
    pyz,
    analysis.scripts,
    exclude_binaries=True,
    name='Proxy Workbench',
    codesign_identity=os.environ.get('PROXY_WORKBENCH_BUILD_IDENTITY') or None,
    target_arch=arch,
    console=False,
    upx=False,
)
coll = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    # A standalone Swift executable is not a dynamic library. Processing it
    # as a BINARY rewrites its load commands and can break Swift startup.
    [(str(Path(local_explanation.BUNDLE_SUBFOLDER) / local_explanation.HELPER_NAME),
      str(staged_local_explanation), 'EXECUTABLE')],
    strip=False,
    upx=False,
    name='Proxy Workbench',
)
app = BUNDLE(
    coll,
    name='Proxy Workbench.app',
    icon=str(Path(SPECPATH) / 'icon' / 'workbench.icns'),
    bundle_identifier='org.proxyworkbench.app',
    version=version,
    info_plist={
        'CFBundleName': 'Proxy Workbench',
        'CFBundleDisplayName': 'Proxy Workbench',
        'CFBundleShortVersionString': version,
        'CFBundleVersion': version,
        'LSMinimumSystemVersion': tray_helper.MIN_MACOS_VERSION,
        'LSApplicationCategoryType': 'public.app-category.developer-tools',
        'NSHighResolutionCapable': True,
        # macOS 15 and later ask before a program may reach a device at home, such as the router. The person reads this.
        'NSLocalNetworkUsageDescription':
            'Lets the app reach your router and share the connection with your own devices.',
        # The app is a launcher for a loopback page: a dock icon points at the
        # only window the user has (their browser), so it stays a normal app.
        # The menu bar is a separate helper process with its own accessory
        # activation policy; this key says nothing about it either way.
        'LSUIElement': False,
        # A click on a link of a server. The app reads none of them until the person turns that on, see `link_handler`, and
        # `Alternate` leaves the links of a program that was there before to it.
        'CFBundleURLTypes': [{'CFBundleURLName': 'org.proxyworkbench.server', 'CFBundleTypeRole': 'Viewer',
                              'LSHandlerRank': 'Alternate', 'CFBundleURLSchemes': list(link_handler.SCHEMES)}],
    },
)
