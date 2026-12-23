"""Teach builders, launchers and tests about folders. These edits go in before the move, in its first run.

Each one names the text it expects. When a release has changed that text, the script stops and shows the
edit: make it by hand in the source, or bring the text here up to date.
"""
from __future__ import annotations

from pathlib import Path

from names import LayoutError

NEW = Path(__file__).resolve().parent / 'new'
#: New files: where they arrive (in the names of the old layout) and what is in them.
FILES = {'proxy_workbench/_compat.py': '_compat.py', 'proxy_workbench/module_tree.py': 'module_tree.py'}

# (path, the text that is there, the text that comes instead)
EDITS = [
    ('.dockerignore', '!proxy_workbench/*.py\n',
     '!proxy_workbench/*.py\n# Package folders, listed by packaging/layout/move.py.\n# End of package folders.\n'),
    ('.dockerignore', '!proxy_workbench/unblock/\nproxy_workbench/unblock/**\n!proxy_workbench/unblock/*.py\n', ''),
    ('Dockerfile', '''COPY proxy_workbench/*.py proxy_workbench/*.json ./proxy_workbench/
COPY proxy_workbench/data/*.json ./proxy_workbench/data/
COPY proxy_workbench/unblock/*.py proxy_workbench/unblock/*.json ./proxy_workbench/unblock/
''', '''# .dockerignore admits only the modules and the public JSON of this folder.
COPY proxy_workbench/ ./proxy_workbench/
'''),
    ('proxy_workbench/__init__.py', 'from .branding import', 'from . import _compat as _compat\nfrom .branding import'),

    # Tests are packages now, so one test is one module whoever imports it.
    ('packaging/run_tests.py', "sys.path.insert(0, str(Path(__file__).resolve().parents[1]))\n",
     "ROOT = str(Path(__file__).resolve().parents[1])\nsys.path.insert(0, ROOT)\n"),
    ('packaging/run_tests.py', "unittest.defaultTestLoader.discover('tests')",
     "unittest.defaultTestLoader.discover('tests', top_level_dir=ROOT)"),
    ('tests/test_offline_guard.py', '        def discover(*args):\n', '        def discover(*args, **kwargs):\n'),
    ('docs/program/guide.md', 'unittest discover -s tests -v', 'unittest discover -s tests -t . -v'),
    ('docs/program/guide.ru.md', 'unittest discover -s tests -v', 'unittest discover -s tests -t . -v'),

    # Login items of every release start desktop.py by its path or with -m.
    ('proxy_workbench/desktop.py', '''if __name__ == '__main__' and not __package__ and not getattr(sys, 'frozen', False):
    # A source login runs this file from an arbitrary cwd. Remove the script
    # directory before any import can mistake our secrets.py for the stdlib.
    package_dir = Path(__file__).resolve().parent
    if sys.path and Path(sys.path[0]).resolve() == package_dir:
        sys.path.pop(0)
    sys.path.insert(0, str(package_dir.parent))
    __package__ = 'proxy_workbench'

if __name__ == '__main__':
    # The script and -m launchers must share the same host module as the GUI,
    # including its portable profile and platform callbacks.
    from .desktop_commands import main as launch
    raise SystemExit(launch())

''', ''),
    ('proxy_workbench/desktop.py', '#: Flags this host consumes; everything else is passed on to the interface.\n',
     '''# Login items of every release start this file by its path on Linux and Windows.
LOGIN_SCRIPT = str(PACKAGE / 'desktop.py')  # layout: keep

#: Flags this host consumes; everything else is passed on to the interface.
'''),
    ('proxy_workbench/desktop_autostart.py', 'Path(desktop.__file__).resolve()', 'Path(desktop.LOGIN_SCRIPT).resolve()'),
    ('proxy_workbench/desktop_autostart.py', "    return (program, '-m', 'proxy_workbench.desktop', '--background')\n",
     "    return (program, '-m', 'proxy_workbench.desktop', '--background')  # layout: keep\n"),
    ('packaging/verify_tray_windows.py', 'Path(desktop.__file__).resolve()', 'Path(desktop.LOGIN_SCRIPT).resolve()'),
    ('tests/test_windows_login195.py', "patch.object(desktop, '__file__', str(self.script)))", "patch.object(desktop, 'LOGIN_SCRIPT', str(self.script)))"),
    ('tests/test_windows_login195.py', "patch.object(desktop, '__file__', str(self.script) + extra)", "patch.object(desktop, 'LOGIN_SCRIPT', str(self.script) + extra)"),
    ('tests/test_tray_windows195.py', "patch.object(desktop, '__file__'", "patch.object(desktop, 'LOGIN_SCRIPT'"),
    ('tests/test_wintray203.py', "(desktop.__file__, '__main__')", "(desktop.LOGIN_SCRIPT, '__main__')"),
    ('tests/test_wintray203.py', "patch.object(desktop, '__file__'", "patch.object(desktop, 'LOGIN_SCRIPT'"),
    ('tests/test_wintray203.py', "runtime.argv = [desktop.__file__,", "runtime.argv = [desktop.LOGIN_SCRIPT,"),

    # A folder for the core that a build packs lies beside the modules and keeps its place.
    ('proxy_workbench/wireguard_port_guard.py', 'import subprocess\nimport sys\n',
     "import subprocess\nimport sys\n\n_MANIFEST = Path(__file__).with_name('vpn-cores.json')\n"),
    ('proxy_workbench/wireguard_port_guard.py', "json.loads(Path(__file__).with_name('vpn-cores.json').read_bytes())",
     'json.loads(_MANIFEST.read_bytes())'),
    ('tests/test_wireguard_guard171.py', "patch.object(guard,'__file__',str(root/'guard.py'))", "patch.object(guard,'_MANIFEST',root/'vpn-cores.json')"),
    ('tests/test_vpn_cpu184.py', "Path(guard.__file__).with_name('vpn-cores.json').write_text", 'guard._MANIFEST.write_text'),

    # The gallery takes exactly the modules that its checker loads.
    ('proxy_workbench/gallery_repository.py', '''from . import gallery_bundle, profile_gallery

_ROOT = Path(__file__).resolve().parents[1]
''', '''from . import gallery_bundle, gallery_git, module_tree, pools, profile_gallery
from .paths import PACKAGE

_ROOT = PACKAGE.parent
'''),
    ('proxy_workbench/gallery_repository.py', '''_MODULES = (
    '__init__', 'branding', 'backup_guard', 'db', 'db_backup', 'db_collections', 'db_connection',
    'db_retention', 'db_secrets', 'db_startup', 'gallery_bundle', 'gallery_git', 'i18n',
    'pools', 'probes', 'probe_capabilities', 'probe_contract', 'probe_dnsbl', 'probe_judge',
    'probe_reference', 'probe_speed', 'probe_targets', 'profile_gallery', 'profiles', 'servicecatalog',
)
_FILES = (
    'LICENSE', 'packaging/check_gallery.py', 'proxy_workbench/data/service_sets.json',
    *(f'proxy_workbench/{name}.py' for name in _MODULES),
)
''', '''# The database opens pools only when a stored policy needs them.
_ROOTS = (gallery_bundle, gallery_git, pools, profile_gallery)
_FILES = ('LICENSE', 'packaging/check_gallery.py', 'proxy_workbench/data/service_sets.json')


def _files():
    modules = module_tree.closure(PACKAGE, [module.__file__ for module in _ROOTS])
    return (*_FILES, *(f'{PACKAGE.name}/{name}' for name in modules))


'''),
    ('proxy_workbench/gallery_repository.py', '    for name in _FILES:\n', '    for name in _files():\n'),

    # The fingerprint for a rollback covers every folder. Older flat installations keep their digest.
    ('proxy_workbench/pipx_update.py', 'from . import corporate_bundle, db, delivery_signature, desktop, offline_delivery, portable_wheels\n',
     'from . import corporate_bundle, db, delivery_signature, desktop, module_tree, offline_delivery, portable_wheels\n'),
    ('proxy_workbench/pipx_update.py', 'from .branding import PRODUCT_VERSION\n', 'from .branding import PRODUCT_VERSION\nfrom .paths import PACKAGE\n'),
    ('proxy_workbench/pipx_update.py', '''def _launcher(prefix, version):
''', '''def _installed(path):
    """The bytes of one installed file. The reader of kits refuses an empty one."""
    return portable_wheels._read(path, portable_wheels.MAX_WHEEL) if path.lstat().st_size else b''


def _module_hashes(code):
    modules = module_tree.modules(code)
    for folder in {path.parent for path in modules.values()} - {code}:
        _owned(folder, directory=True)
    return {name: _sha(_installed(path)) for name, path in modules.items()}


def _launcher(prefix, version):
'''),
    ('proxy_workbench/pipx_update.py', '''    code = prefix / Path(__file__).resolve().parent.relative_to(Path(sys.prefix).resolve())
    modules = {p.name: _sha(portable_wheels._read(p, portable_wheels.MAX_WHEEL))
               for p in code.glob('*.py')}
''', '''    modules = _module_hashes(prefix / PACKAGE.relative_to(Path(sys.prefix).resolve()))
'''),
    ('proxy_workbench/pipx_update.py', "        _require('proxy_workbench/pipx_update.py' in archive.namelist(), 'rollback_unavailable')\n",
     "        # Installed releases look for these two paths, so they stay in every wheel.\n"
     "        _require('proxy_workbench/pipx_update.py' in archive.namelist(), 'rollback_unavailable')  # layout: keep\n"),
    ('proxy_workbench/pipx_update.py', "archive.read('proxy_workbench/db.py'))\n", "archive.read('proxy_workbench/db.py'))  # layout: keep\n"),
    ('proxy_workbench/pipx_update.py', 'site = prefix / Path(__file__).resolve().parents[1].relative_to(', 'site = prefix / PACKAGE.parent.relative_to('),
    ('proxy_workbench/pipx_update.py', '''                _require(portable_wheels._read(site/member, portable_wheels.MAX_WHEEL) == archive.read(member),
                         'installation_mismatch')
''', '''                _require(_installed(site/member) == archive.read(member), 'installation_mismatch')
'''),

    # Portable archives: modules in folders, and a folder is whole only with its __init__.py.
    ('proxy_workbench/portable_verify.py', '''SOURCE = re.compile(r'proxy_workbench/(?:(?:unblock/)?[A-Za-z_]\\w*\\.py|'
''', '''# Python belongs to the package or to one of its folders, never to its resources.
SOURCE = re.compile(r'proxy_workbench/(?:(?!(?:data|demo|gallery|tray|ui)/)(?:[a-z][a-z0-9_]*/){0,3}[A-Za-z_]\\w*\\.py|'
'''),
    ('proxy_workbench/portable_verify.py', '''    if not required.issubset(files) or manifest != manifest_for(files):
''', '''    folders = {name.rpartition('/')[0] for name in files
               if name.startswith('proxy_workbench/') and name.endswith('.py')}
    required = required | {folder + '/__init__.py' for folder in folders}
    if not required.issubset(files) or manifest != manifest_for(files):
'''),
    ('packaging/package_files.py', "    return sorted('.'.join(name.parts).removesuffix('.__init__') for name in names)\n",
     "    # A set: desktop.py is also a launcher beside the folder of that name.\n"
     "    return sorted({'.'.join(name.parts).removesuffix('.__init__') for name in names})\n"),
    ('integrations/proxmox/deploy.py', "HASH = re.compile('[a-f0-9]{64}')\n",
     "HASH = re.compile('[a-f0-9]{64}')\nVERIFIER = re.compile(r'proxy_workbench/(?:[a-z_]+/)*portable_wheels\\.py')\n"),
    ('integrations/proxmox/deploy.py', "        if 'proxy_workbench/portable_wheels.py' not in package.namelist():\n",
     "        # Its folder depends on the release, its name does not.\n"
     "        if len([name for name in package.namelist() if VERIFIER.fullmatch(name)]) != 1:\n"),
    ('integrations/proxmox/guest.py', "UNIT = 'proxy-workbench.service'\n",
     "VERIFIER = re.compile(r'proxy_workbench/(?:[a-z_]+/)*portable_wheels\\.py')\nUNIT = 'proxy-workbench.service'\n"),
    ('integrations/proxmox/guest.py', "            verifier.write_bytes(wheel.read('proxy_workbench/portable_wheels.py'))\n",
     "            name, = (name for name in wheel.namelist() if VERIFIER.fullmatch(name))\n"
     "            verifier.write_bytes(wheel.read(name))\n"),

    # Tests that listed the flat folder.
    ('tests/test_area_ddl_sourcedesk.py', 'from proxy_workbench import db, sourcedesk as sd', 'from proxy_workbench import apikeys, db, module_tree, paths, sourcedesk as sd'),
    ('tests/test_area_ddl_sourcedesk.py', 'KNOWN_SCHEMA_WRITERS = {"apikeys.py"}', 'KNOWN_SCHEMA_WRITERS = {apikeys.__file__}'),
    ('tests/test_area_ddl_sourcedesk.py', '        package = Path(db.__file__).resolve().parent\n', ''),
    ('tests/test_area_ddl_sourcedesk.py', '''        for path in sorted(package.glob("*.py")):
            if path.name == "db.py":
''', '''        for name, path in module_tree.modules(paths.PACKAGE).items():
            if path == Path(db.__file__).resolve():
'''),
    ('tests/test_area_ddl_sourcedesk.py', 'offenders.append(f"{path.name}:{number}")', 'offenders.append((name, number))'),
    ('tests/test_area_ddl_sourcedesk.py', '''        modules = sorted({item.split(":")[0] for item in offenders})
        self.assertEqual([name for name in modules if name not in KNOWN_SCHEMA_WRITERS], [],
''', '''        known = {Path(writer).resolve() for writer in KNOWN_SCHEMA_WRITERS}
        self.assertEqual([item for item in offenders if paths.PACKAGE / item[0] not in known], [],
'''),
    ('tests/test_core_admission.py', '''                "print(sorted(m for m in sys.modules if m.startswith('proxy_workbench')))")
''', '''                "print(sorted(name for name, module in sys.modules.items() if name.startswith('proxy_workbench.') "
                "and not name.startswith('proxy_workbench._') and not hasattr(module, '__path__')))")
'''),
    ('tests/test_core_admission.py', "['proxy_workbench', 'proxy_workbench.branding', 'proxy_workbench.core']", "['proxy_workbench.core', 'proxy_workbench.branding']"),
    ('tests/test_delivery_signature137.py', 'from proxy_workbench import vpn_distribution as dist\n',
     'from proxy_workbench import module_tree, vpn_distribution as dist\nfrom proxy_workbench.paths import PACKAGE\n'),
    ('tests/test_delivery_signature137.py', '''        for source in Path(cli.__file__).parent.glob('*.py'):
            shutil.copyfile(source, package / source.name)
''', '''        for name, source in module_tree.modules(PACKAGE).items():
            (package / name).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(source, package / name)
'''),
    ('tests/test_desktop_signing.py', 'from proxy_workbench import desktop\n', 'from proxy_workbench import desktop, desktop_artifacts\n'),
    ('tests/test_desktop_signing.py', '''        host = Path(desktop.__file__)
        source = '\\n'.join(path.read_text(encoding='utf-8')
                           for path in (host, host.with_name('desktop_artifacts.py')))
''', '''        source = '\\n'.join(Path(module.__file__).read_text(encoding='utf-8')
                           for module in (desktop, desktop_artifacts))
'''),
    ('tests/test_explanation_build.py', '        branding.parent.mkdir()\n', '        branding.parent.mkdir(parents=True)\n'),
    ('tests/test_intel321.py', '''        package.mkdir()
        (package / 'branding.py').write_text(''', '''        branding = package / 'branding.py'
        branding.parent.mkdir(parents=True)
        branding.write_text('''),
    ('tests/test_package_files.py', '''            (folder / 'proxy_workbench').mkdir()
            shutil.copyfile(PACKAGE / 'branding.py', folder / 'proxy_workbench/branding.py')
''', '''            branding = folder / 'proxy_workbench/branding.py'
            branding.parent.mkdir(parents=True)
            shutil.copyfile(PACKAGE / 'branding.py', branding)
'''),
    ('tests/test_package_files.py', "        self.assertEqual(len(names), len(tree('.py')))\n",
     "        launcher = {'proxy_workbench/desktop.py'}  # layout: keep\n"
     "        self.assertEqual(len(names), len(tree('.py') - launcher))\n"),
    ('tests/test_package_files.py', '        found = {name for path in PACKAGE.rglob(\'*.py\')\n',
     '        found = {(path.parent / name).relative_to(ROOT).as_posix() for path in PACKAGE.rglob(\'*.py\')\n'),
    ('tests/test_package_files.py', "        found -= {'device_bundle_linux.py', 'wireguard_port_guard.py'}\n"
     "        self.assertEqual({'proxy_workbench/' + name for name in found}, set(package_files.SCRIPTS))\n",
     "        found -= {'proxy_workbench/device_bundle_linux.py', 'proxy_workbench/wireguard_port_guard.py'}\n"
     "        self.assertEqual(found, set(package_files.SCRIPTS))\n"),
    ('tests/test_package_files.py', '''        copied = ' '.join(re.findall(r'^COPY (.*) \\S+$', (ROOT / 'Dockerfile').read_text(encoding='utf-8'), re.M)).split()
        folders = {str(PurePosixPath(name).parent) for name in wanted}
        self.assertEqual({folder for folder in folders if f'{folder}/*.json' not in copied}, set())
        self.assertLessEqual({'proxy_workbench/*.py', 'proxy_workbench/unblock/*.py'}, set(copied))
''', '''        self.assertIn('COPY proxy_workbench/ ./proxy_workbench/\\n', (ROOT / 'Dockerfile').read_text(encoding='utf-8'))
        folders = {str(PurePosixPath(name).parent) for name in tree('.py')}
        self.assertEqual({folder for folder in folders if f'!{folder}/*.py' not in rules}, set())
'''),
    ('tests/test_system_proxy_watch150.py', '''    for name in ('macos', 'windows', 'gnome', 'gateway'):
        sys.modules['proxy_workbench.system_proxy_' + name] = None
''', '''    for name in ('proxy_workbench.system_proxy_macos', 'proxy_workbench.system_proxy_windows',
                 'proxy_workbench.system_proxy_gnome', 'proxy_workbench.system_proxy_gateway'):
        sys.modules[name] = None
'''),
    ('tests/test_workspace_image.py', 'from pathlib import Path\nimport shutil\n', 'from pathlib import Path\nimport re\nimport shutil\n'),
    ('tests/test_workspace_image.py', 'from tests.offline_guard import offline_network\n',
     'from proxy_workbench import module_tree\nfrom tests.offline_guard import offline_network\n'),
    ('tests/test_workspace_image.py', '''class WorkspaceImage(unittest.TestCase):
''', '''def context_filter():
    """Apply .dockerignore as the builder does: the last matching line decides."""
    rules = []
    for line in (ROOT / '.dockerignore').read_text().splitlines():
        if line and not line.startswith('#'):
            pattern = re.escape(line.removeprefix('!').rstrip('/'))
            pattern = pattern.replace(r'\\*\\*', '.*').replace(r'\\*', '[^/]*')
            rules.append((re.compile(pattern), line.startswith('!')))

    def admitted(path):
        name = path.relative_to(ROOT)
        names = [name.as_posix(), *(parent.as_posix() for parent in name.parents[:-1])]
        result = True
        for pattern, keep in rules:
            if any(pattern.fullmatch(item) for item in names):
                result = keep
        return result
    return admitted


class WorkspaceImage(unittest.TestCase):
'''),
    ('tests/test_workspace_image.py', "        included = (ROOT / '.dockerignore').read_text().splitlines()\n", '        admitted = context_filter()\n'),
    ('tests/test_workspace_image.py', '''                    if source.suffix == '.json' and source.parent != ROOT:
                        if '!' + source.relative_to(ROOT).as_posix() not in included:
                            continue
                    shutil.copyfile(source, folder / source.name)
''', '''                    base = source if source.is_dir() else source.parent
                    for path in source.rglob('*') if source.is_dir() else [source]:
                        if path.is_file() and admitted(path):
                            target = folder / path.relative_to(base)
                            target.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copyfile(path, target)
'''),
    ('tests/test_workspace_image.py', '''        packed = {path.relative_to(app).as_posix() for path in (app / 'proxy_workbench/unblock').iterdir()}
        self.assertEqual(packed, {path.relative_to(ROOT).as_posix() for path in (ROOT / 'proxy_workbench/unblock').iterdir()
                                  if path.suffix in ('.py', '.json')})
''', '''        self.assertFalse((app / 'proxy_workbench/ui').exists())
        self.assertFalse(list(app.rglob('__pycache__')))
        self.assertEqual(list(module_tree.modules(app / 'proxy_workbench')),
                         list(module_tree.modules(ROOT / 'proxy_workbench')))
        packed = {path.relative_to(app).as_posix() for path in (app / 'proxy_workbench/unblock').glob('*.json')}
        self.assertEqual(packed, {path.relative_to(ROOT).as_posix() for path in (ROOT / 'proxy_workbench/unblock').glob('*.json')})
'''),
    ('tests/test_unblock_service.py', 'from proxy_workbench.unblock.model import UnblockError\n',
     'from proxy_workbench import antidetect, rotation, rotation_mobile, rotation_modem, system_dns, system_dns_apply\n'
     'from proxy_workbench.unblock.model import UnblockError\n'),
    ('tests/test_unblock_service.py', '''        raised, base = {}, ROOT.parent
        extra = ('rotation', 'rotation_mobile', 'rotation_modem', 'system_dns', 'system_dns_apply', 'antidetect')
        for path in (*ROOT.glob('*.py'), *(base / f'{name}.py' for name in extra)):
            for node in ast.walk(ast.parse(path.read_text('utf-8'))) if path.exists() else ():
''', '''        raised = {}
        extra = (rotation, rotation_mobile, rotation_modem, system_dns, system_dns_apply, antidetect)
        for path in (*ROOT.rglob('*.py'), *(Path(module.__file__) for module in extra)):
            for node in ast.walk(ast.parse(path.read_text('utf-8'))):
'''),
    ('tests/test_unblock_service.py', "        for path in sorted(ROOT.glob('service*.py')):\n", "        for path in sorted((ROOT / 'service').glob('*.py')):\n"),
    ('tests/test_unblock_service.py', '''                    if isinstance(node, ast.ImportFrom) and node.level:
                        base = importlib.import_module('.' * node.level + (node.module or ''), 'proxy_workbench.unblock')
''', '''                    if isinstance(node, ast.ImportFrom) and (node.level or node.module.startswith('proxy_workbench')):
                        base = importlib.import_module('.' * node.level + (node.module or ''), f'{service.__package__}')
'''),
    ('tests/test_unblock_service.py', "(ROOT / 'elevated.py').exists()", "(ROOT / 'connection/elevated.py').exists()"),
    ('tests/test_android_desktop_parity.py', "        names = [f'src/{path.name}' for path in sorted(",
     '        names = [path.relative_to(PHONE).as_posix() for path in sorted('),
    ('tests/test_android_desktop_parity.py', "'tests/Texts.java', 'tests/PhoneTest.java'", "'tests/unit/state/Texts.java', 'tests/unit/state/PhoneTest.java'"),
    ('native/android-vpn/tests/TextsTest.java', '''        File[] files = new File("src").listFiles((folder, name) -> name.endsWith(".java"));
        Arrays.sort(files);
        return Arrays.asList(files);
''', '''        try (java.util.stream.Stream<java.nio.file.Path> files = Files.walk(new File("src").toPath())) {
            return files.map(java.nio.file.Path::toFile).filter(file -> file.getName().endsWith(".java")).sorted()
                .collect(java.util.stream.Collectors.toList());
        } catch (java.io.IOException error) { throw new java.io.UncheckedIOException(error); }
'''),
    ('.github/workflows/native-checks.yml', 'proxy_workbench/unblock/elevated*.py', 'proxy_workbench/unblock/connection/elevated*.py'),
    ('.github/workflows/native-checks.yml', '$(grep -l PROXY_WORKBENCH_TEST_CORE_DATA tests/test_*.py)',
     "$(grep -rl PROXY_WORKBENCH_TEST_CORE_DATA tests --include='test_*.py')"),
    ('tests/test_native_checks_workflow.py', r"r'grep -l (\w+) tests/test_\*\.py'", r"r'grep -rl (\w+) tests --include='"),
    ('tests/test_native_checks_workflow.py', "(ROOT / f'tests/test_unblock_{module}.py').read_text", "next((ROOT / 'tests').rglob(f'test_unblock_{module}.py')).read_text"),
    ('tests/test_vpn_distribution.py', "patch.object(dist, '__file__', str(folder / 'vpn_distribution.py'))",
     "patch.object(dist, '__file__', str(folder / 'vpn/distribution.py'))"),
    ('tests/test_unblock_together.py', 'FOLDER = Path(runtime.__file__).parent', 'FOLDER = Path(service_promise.__file__).parent'),
    ('tests/test_unblock_together.py', "self.FOLDER.glob('service*.py')", "self.FOLDER.glob('*.py')"),
    ('tests/test_unblock_together.py', "but=('service_promise.py',)", "but=('promise.py',)"),
    ('tests/test_unblock_together.py', "        text = (self.FOLDER / 'runtime.py').read_text('utf-8') + (self.FOLDER / 'runtime_guests.py').read_text('utf-8')\n",
     "        text = ''.join(Path(module.__file__).read_text('utf-8') for module in (runtime, runtime_guests))\n"),
    ('tests/test_unblock_together.py', 'from proxy_workbench.unblock import runtime, service_promise\n',
     'from proxy_workbench.unblock import runtime, runtime_guests, service_promise\n'),
    ('tests/test_socket_address.py', "{'trusted_modems_port.py'}", "{'modems_port.py'}"),
    ('tests/test_clients242.py', "[name.split('.')[1] for name in ci.REQUIRED]", "[name.split('.')[-3] for name in ci.REQUIRED]"),
    ('tests/test_unblock_ways.py', '''        space = {}
        exec(compile(text.partition('\\ndef ')[0].replace('from .', 'from proxy_workbench.unblock.'), 'pins', 'exec'), space)
''', '''        space = {'__package__': pin_tor.tor_bundle.__package__}
        exec(compile(text.partition('\\ndef ')[0], 'pins', 'exec'), space)
'''),
    ('tests/test_privacy_docs.py', "(PACKAGE / 'unblock').glob('*.py')", "(PACKAGE / 'unblock').rglob('*.py')"),
]


def prepare(read, files):
    """The changed texts, and what no longer fits."""
    result, wrong = {}, []
    for name, source in FILES.items():
        if name not in files:
            result[name] = (NEW / source).read_text(encoding='utf-8')
    for path, old, new in EDITS:
        text = result.get(path)
        if text is None:
            if path not in files:
                if not path.startswith('tests/'):  # a test that this tree does not have needs no edit
                    wrong.append(f'{path}: the file is not there')
                continue
            text = read(path)
        if text.count(old) == 1:
            result[path] = text.replace(old, new)
        elif not (new and new in text):
            wrong.append(f'{path}: expected once, found {text.count(old)} times:\n' + '\n'.join('    ' + line for line in old.splitlines()[:6]))
    if wrong:
        raise LayoutError('packaging/layout/prepare.py does not fit this tree:\n' + '\n'.join(wrong))
    return result
