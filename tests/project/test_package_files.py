"""One file list for every build: wheels, frozen programs, OpenWrt, portable archives and Docker."""
from importlib import metadata
from pathlib import Path, PurePosixPath
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import MagicMock, Mock, patch

from proxy_workbench.network import ipv6_prefix


ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / 'proxy_workbench'
SPECS = ('proxy-workbench', 'proxy-workbench-macos', 'proxy-workbench-windows-gui', 'proxy-workbench-windows-cli')
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import build_macos
    import pack_core
    import package_files


def analysis_of(spec):
    """What a spec, which is a Python script, hands to PyInstaller on any system."""
    steps = {name: MagicMock() for name in ('Analysis', 'PYZ', 'EXE', 'COLLECT', 'BUNDLE')}
    licences = Mock(frozen=Mock(return_value=[]))       # tests/base/test_licences.py is about its content.

    def compile_swift(command, **_):
        Path(command[command.index('-o') + 1]).touch()

    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        if spec == 'proxy-workbench-macos':  # it compiles two helpers below its own root
            shutil.copytree(ROOT / 'packaging', folder / 'packaging', ignore=lambda _, names: [
                name for name in names if name != 'package_files.py'])
            branding = folder / 'proxy_workbench/base/branding.py'
            branding.parent.mkdir(parents=True)
            shutil.copyfile(PACKAGE / 'base/branding.py', branding)
            (folder / 'tray').touch()
            place = folder / 'packaging'
        else:
            place = ROOT / 'packaging'
        with patch.object(sys, 'path', sys.path.copy()), \
                patch.object(build_macos.tray_helper, 'stage', return_value=(folder / 'tray', 'fixture')), \
                patch.object(pack_core, 'pack'), \
                patch.object(pack_core, 'packed_files', return_value=[Path('mihomo-LICENSE.txt')]), \
                patch.dict(sys.modules, notices=licences), \
                patch.object(subprocess, 'run', side_effect=compile_swift):
            runpy.run_path(str(ROOT / f'packaging/{spec}.spec'), init_globals=dict(steps, SPECPATH=str(place)))
    licences.frozen.assert_called_once_with(steps['Analysis'].return_value)
    return steps['Analysis'].call_args.kwargs


def packed_by(spec):
    """Path inside the frozen program -> file in the checkout."""
    return {f'{folder}/{Path(source).name}': Path(source) for source, folder in analysis_of(spec)['datas']}


def tree(*suffixes):
    return {path.relative_to(ROOT).as_posix() for path in PACKAGE.rglob('*')
            if path.is_file() and path.suffix in suffixes}


class PackageFiles(unittest.TestCase):
    def test_the_list_has_every_module_and_every_data_file_of_the_tree(self):
        listed = package_files.files()
        self.assertLessEqual(tree('.py', '.json', '.js', '.css', '.html', '.webp', '.svg', '.xz'), set(listed))
        self.assertEqual({name for name, path in listed.items() if not path.is_file()}, set())
        for name in ('gateway/rotation/automatic', 'gateway/rotation/mobile', 'gateway/rotation/modem', 'proxies/export/antidetect', 'proxies/export/antidetect_push', 'network/dns/system',
                     'network/dns/system_apply', 'integrations/dev/appsec_tools', 'network/ipv6_prefix', 'network/ipv6_prefix_server', 'unblock/service/service',
                     'unblock/ways/_aes_ctr'):
            self.assertIn(f'proxy_workbench/{name}.py', listed)

    def test_every_checksum_list_is_packed(self):
        # unblock/sharing/handoff.py recognizes the files of a release by any list it finds there.
        lists = {f'proxy_workbench/demo/{path.name}' for path in (ROOT / 'docs').glob('checksums-v*.txt')}
        self.assertGreaterEqual(len(lists), 3)
        self.assertEqual(lists - set(package_files.files()), set())

    def test_module_names_can_be_imported(self):
        names = package_files.modules()
        self.assertEqual(len(names), len(set(names)))
        launcher = {'proxy_workbench/desktop.py'}  # layout: keep
        self.assertEqual(len(names), len(tree('.py') - launcher))
        self.assertLessEqual({'proxy_workbench', 'proxy_workbench.__main__', 'proxy_workbench.unblock',
                              'proxy_workbench.unblock.nodes.formats', 'proxy_workbench.gateway.rotation.automatic'}, set(names))
        self.assertFalse([name for name in names if not re.fullmatch(r'[A-Za-z_]\w*(\.[A-Za-z_]\w*)*', name)])

    def test_every_frozen_program_gets_every_module_and_every_data_file(self):
        for spec in SPECS:
            with self.subTest(spec=spec):
                analysis = analysis_of(spec)
                self.assertLessEqual({*package_files.modules(), 'h11', 'socksio', 'keyring', 'tzdata'},
                                     set(analysis['hiddenimports']))
                vault = [(src, folder) for src, folder in analysis['datas'] if Path(src).name == 'vault.js']
                self.assertEqual(len(vault), 1)
                self.assertEqual(vault[0][1], 'proxy_workbench/ui')
                packed = packed_by(spec)
                self.assertEqual(package_files.data_files().items() - packed.items(), set())
                # Compiled modules have no text to read, and plan() gives this one to the owner's server.
                with tempfile.TemporaryDirectory() as folder:
                    source = packed.get('proxy_workbench/network/ipv6_prefix_server.py', Path(folder))
                    with patch.object(ipv6_prefix.server, '__file__', str(source.with_suffix('.pyc'))):
                        self.assertEqual(ipv6_prefix._program(), source.read_text(encoding='utf-8'))
        self.assertIn('pystray._win32', analysis_of('proxy-workbench-windows-gui')['hiddenimports'])

    def test_only_the_bundle_of_a_mac_holds_the_network_component_itself(self):
        # A program in one file would unpack it at each start, so there it lies beside the program.
        self.assertEqual([spec for spec in SPECS if 'proxy_workbench/core/mihomo-LICENSE.txt' in packed_by(spec)],
                         ['proxy-workbench-macos'])
        self.assertFalse([name for name in package_files.frozen_files() if 'mihomo' in name])

    def test_modules_used_as_text_are_listed(self):
        found = {(path.parent / name).relative_to(ROOT).as_posix() for path in PACKAGE.rglob('*.py')
                 for name in re.findall(r"with_name\('(\w+\.py)'\)", path.read_text(encoding='utf-8'))}
        # A frozen program runs these two checks itself or refuses them, and never reads their text.
        found -= {'proxy_workbench/vpn/devices/bundle_linux.py', 'proxy_workbench/vpn/wireguard/port_guard.py'}
        self.assertEqual(found, set(package_files.SCRIPTS))

    def test_git_does_not_ignore_a_file_of_the_package(self):
        # `data/` in .gitignore means the private workspace of a checkout. Archives are made
        # from commits, so a reference file caught by that rule would silently be left out.
        if not shutil.which('git') or not (ROOT / '.git').exists():
            self.skipTest('requires a Git checkout')
        names = sorted(path.relative_to(ROOT).as_posix() for path in package_files.files().values())
        found = subprocess.run(['git', 'check-ignore', '--no-index', '--stdin', '-z'], cwd=ROOT,
                               input='\0'.join(names).encode('utf-8'), capture_output=True, timeout=60)
        self.assertEqual((found.returncode, found.stdout), (1, b''), found.stderr)
        private = subprocess.run(['git', 'check-ignore', '--no-index', 'data/proxies.sqlite3'], cwd=ROOT,
                                 capture_output=True, timeout=60)
        self.assertEqual(private.returncode, 0)

    def test_the_image_gets_every_data_file_except_the_interface(self):
        rules = (ROOT / '.dockerignore').read_text(encoding='utf-8').splitlines()
        wanted = {path.relative_to(ROOT).as_posix() for name, path in package_files.data_files().items()
                  if name.endswith('.json')}
        self.assertEqual({name for name in wanted if '!' + name not in rules}, set())
        self.assertIn('COPY proxy_workbench/ ./proxy_workbench/\n', (ROOT / 'Dockerfile').read_text(encoding='utf-8'))
        folders = {str(PurePosixPath(name).parent) for name in tree('.py')}
        self.assertEqual({folder for folder in folders if f'!{folder}/*.py' not in rules}, set())

    def test_the_pinned_dependencies_bring_h11_everywhere(self):
        """The unblock package imports h11, which the project does not pin itself."""
        pins = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']['dependencies']
        self.assertEqual(pins, (ROOT / 'requirements.txt').read_text(encoding='utf-8').split())
        self.assertIn('httpx[socks]==' + metadata.version('httpx'), pins)
        for name, needs in (('httpx', 'httpcore'), ('httpcore', 'h11')):
            found = [line for line in metadata.requires(name) if re.match(needs + r'\b', line)]
            self.assertEqual(len(found), 1)
            self.assertNotIn(';', found[0])  # on every system and without an extra


class BundleIsComplete(unittest.TestCase):
    def test_the_macos_build_refuses_a_bundle_without_one_data_file(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        bundle = build_macos.app_bundle(home)
        program = build_macos.bundle_executable(bundle)
        program.parent.mkdir(parents=True)
        program.touch()
        (bundle / 'Contents/Info.plist').write_text(
            'CFBundleIdentifier CFBundleShortVersionString CFBundleExecutable', encoding='utf-8')
        for missing in ('dns-regions.json', 'public_sources.json', 'seed_servers.json', 'whitelist_data.json', 'unblock.js',
                        'ipv6_prefix_server.py'):
            with patch.object(build_macos, '_bundled_resource', side_effect=lambda _, name: name != missing), \
                    self.assertRaisesRegex(build_macos.BuildError, re.escape(missing)):
                build_macos.verify_bundle(bundle)


if __name__ == '__main__':
    unittest.main()
