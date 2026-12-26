"""One list of the files that make up the installed program, read from pyproject.toml.

The wheel check, the PyInstaller specs, the OpenWrt package and the builds with publisher
keys all use it. A new module needs nothing. A new data file is declared once, in
[tool.setuptools.package-data]. proxy_workbench/delivery/portable_verify.py also runs alone, far from
a checkout, so it has a list of its own, and .dockerignore cannot read this one. The tests in
tests/project/test_package_files.py compare both with it.
"""
from __future__ import annotations

from pathlib import Path, PurePosixPath
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
#: Python adds it to its own command line only. On Linux it brings GNU Readline, whose licence, the GPL, would hold for the whole program.
UNUSED = ('tkinter', 'unittest', 'pydoc', 'readline')
#: Imported by name or through a dependency, which PyInstaller does not follow by itself.
THIRD_PARTY = ('socksio', 'h11', 'keyring', 'tzdata')
#: Modules that the program reads as text for another Python: on a server, in a container or in
#: the user's own environment. A frozen program keeps its modules compiled inside the executable,
#: so these also travel as files.
SCRIPTS = tuple(f'proxy_workbench/{name}.py' for name in (
    'integrations/monitor/snapshot', 'network/ipv6_prefix_server', 'integrations/mcp/browser_use_client'))


def files(root=ROOT):
    """Every installed file: its path in the wheel -> its path in the checkout."""
    setup = tomllib.loads((root / 'pyproject.toml').read_text(encoding='utf-8'))['tool']['setuptools']
    found = {}
    for package in setup['packages']:
        inside = package.replace('.', '/')
        folder = root / setup['package-dir'].get(package, inside)
        names = sorted(path.name for path in folder.glob('*.py'))
        for name in (*names, *setup['package-data'].get(package, ())):
            found[f'{inside}/{name}'] = folder / name
    return found


def data_files(root=ROOT):
    return {name: path for name, path in files(root).items() if not name.endswith('.py')}


def modules(root=ROOT):
    """Import names of every module below a source folder, which may lack pyproject.toml."""
    names = (path.relative_to(root).with_suffix('') for path in (root / 'proxy_workbench').rglob('*.py'))
    # A set: desktop.py is also a launcher beside the folder of that name.
    return sorted({'.'.join(name.parts).removesuffix('.__init__') for name in names})


def frozen_files(root=ROOT):
    """What a frozen program keeps as files beside its compiled modules. `pack_core.py` adds the network component."""
    return {**data_files(root), **{name: root / name for name in SCRIPTS}}


def frozen_data(root=ROOT, *, windows=False):
    """The `datas` of a PyInstaller spec."""
    files = frozen_files(root)
    if windows:
        # Older wheel manifests omit this script required by the bundled index.
        name = 'proxy_workbench/ui/vault.js'
        files.setdefault(name, root / name)
    return [(str(path), str(PurePosixPath(name).parent)) for name, path in files.items()]


def frozen_imports(root=ROOT):
    """The `hiddenimports` of a PyInstaller spec. Some modules are only loaded by name."""
    return [*modules(root), *THIRD_PARTY]


def notices(analysis):
    """One more entry for `datas`: the licences of everything that PyInstaller has collected. An unknown one stops the build."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import notices
    finally:
        sys.path.pop(0)
    return notices.frozen(analysis)
