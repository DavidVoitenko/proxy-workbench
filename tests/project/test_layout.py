"""The folders of docs/architecture.md, and the script that puts files into them."""  # layout: keep file
import importlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = next(folder for folder in Path(__file__).resolve().parents if (folder / 'pyproject.toml').is_file())
sys.path.insert(0, str(ROOT / 'packaging/layout'))
try:
    import android
    import move
    import patch as carry
    from names import LayoutError, Names
    from places import Places
    from rewrite import Rewriter
finally:
    sys.path.pop(0)
PLACES = Places(ROOT / 'packaging/layout/layout.json')
MOVED = move.load(ROOT / move.MOVED)


def rewriter(moves, others=(), earlier=None, public=()):
    names = Names({*moves, *others}, moves, earlier or {})
    names.public = set(public)
    return Rewriter(names)


class Texts(unittest.TestCase):
    MOVES = {'proxy_workbench/vpn_core.py': 'proxy_workbench/vpn/core.py',
             'proxy_workbench/vpn_exits.py': 'proxy_workbench/vpn/exits.py',
             'proxy_workbench/paths.py': 'proxy_workbench/base/paths.py',
             'proxy_workbench/unblock/links.py': 'proxy_workbench/unblock/nodes/links.py',
             'proxy_workbench/unblock/service.py': 'proxy_workbench/unblock/service/service.py',
             'tests/test_vpn_core.py': 'tests/vpn/test_vpn_core.py', 'tests/web_support.py': 'tests/support/web_support.py'}

    def become(self, path, text, new, **options):
        tool = rewriter(self.MOVES, ('proxy_workbench/__init__.py', 'proxy_workbench/vpn-cores.json', 'README.md'), **options)
        self.assertEqual(tool.python(text, path=path, target=self.MOVES.get(path, path)), new)

    def test_imports(self):
        for old, new in (
                ('from . import vpn_exits\n', 'from . import exits as vpn_exits\n'),
                ('from . import paths, vpn_exits as e\n',
                 'from proxy_workbench.base import paths\nfrom . import exits as e\n'),
                ('from .vpn_exits import (A,\n                        B)  # both\n', 'from .exits import (A,\n                    B)  # both\n'),
                ('from . import __version__\n', 'from proxy_workbench import __version__\n'),
                ('def f():\n    from .unblock.links import parse\n', 'def f():\n    from proxy_workbench.unblock.nodes.links import parse\n'),
                ('import proxy_workbench.paths\nproxy_workbench.paths.PACKAGE\n',
                 'import proxy_workbench.base.paths\nproxy_workbench.base.paths.PACKAGE\n')):
            with self.subTest(old):
                self.become('proxy_workbench/vpn_core.py', old, new)
        self.become('proxy_workbench/unblock/links.py', 'from .service import run\n', 'from ..service.service import run\n')
        self.become('tests/test_vpn_core.py', 'import web_support as ws\nfrom web_support import a\n',
                    'from tests.support import web_support as ws\nfrom tests.support.web_support import a\n')

    def test_places_on_disk_stay_the_same_places(self):
        self.become('proxy_workbench/vpn_core.py', "Path(__file__).with_name('vpn-cores.json')\nPath(__file__).resolve().parent\n"
                    "Path(__file__).resolve().parents[1]\nPath(__file__).with_name('vpn_exits.py')\n",
                    "Path(__file__).parents[1].joinpath('vpn-cores.json')\nPath(__file__).resolve().parents[1]\n"
                    "Path(__file__).resolve().parents[2]\nPath(__file__).with_name('exits.py')\n")
        self.become('tests/test_vpn_core.py', "ROOT = Path(__file__).resolve().parents[1]\n(ROOT / 'proxy_workbench' / 'paths.py')\n",
                    "ROOT = Path(__file__).resolve().parents[2]\n(ROOT / 'proxy_workbench' / 'base/paths.py')\n")

    def test_strings_commands_and_links(self):
        self.become('tests/test_vpn_core.py', "patch('proxy_workbench.vpn_core.run')\n", "patch('proxy_workbench.vpn.core.run')\n")
        self.become('tests/test_vpn_core.py', "run('from proxy_workbench import paths; paths.x()')\n",
                    "run('from proxy_workbench.base import paths; paths.x()')\n")
        self.become('tests/test_vpn_core.py', "a = 'proxy_workbench/paths.py'  # layout: keep\n", "a = 'proxy_workbench/paths.py'  # layout: keep\n")
        for line in ("run(['-m', 'proxy_workbench.vpn_core'])\n", "run('python -m proxy_workbench.vpn_core')\n",
                     "find('proxy_workbench.vpn_core \"$TAG\"')\n"):
            self.become('tests/test_vpn_core.py', line, line, public=['proxy_workbench.vpn_core'])
        self.become('tests/test_vpn_core.py', "run(['-m', 'proxy_workbench.vpn_core'])\n", "run(['-m', 'proxy_workbench.vpn.core'])\n")
        tool = rewriter(self.MOVES, public=['proxy_workbench.vpn_core'])
        self.assertEqual(tool.text(r"'a\nfrom proxy_workbench.vpn_core import B'", path='frontend/a.js', published=True),
                         r"'a\nfrom proxy_workbench.vpn_core import B'")
        text = tool.text('Run `python -m proxy_workbench.vpn_core`, see [vpn_core.py](../proxy_workbench/vpn_core.py) and '
                         'https://github.com/a/b/blob/v3.3.3/proxy_workbench/vpn_core.py.', path='docs/a.md', published=True)
        self.assertEqual(text, 'Run `python -m proxy_workbench.vpn_core`, see [vpn/core.py](../proxy_workbench/vpn/core.py) and '
                               'https://github.com/a/b/blob/v3.3.3/proxy_workbench/vpn_core.py.')

    def test_a_merged_branch_with_former_names(self):
        names = Names({*self.MOVES.values(), 'proxy_workbench/ssh_new.py'}, {'proxy_workbench/ssh_new.py': 'proxy_workbench/vpn/ssh/new.py'}, self.MOVES)
        text = 'from .exits import A\nfrom .vpn_exits import B\nfrom . import ssh_new\n'
        self.assertEqual(Rewriter(names).python(text, path='proxy_workbench/vpn/core.py'),
                         'from .exits import A\nfrom .exits import B\nfrom .ssh import new as ssh_new\n')

    def test_a_patch_from_before_the_folders(self):
        text = ('diff --git a/proxy_workbench/vpn_core.py b/proxy_workbench/vpn_core.py\nindex 1..2 100644\n--- a/proxy_workbench/vpn_core.py\n'
                '+++ b/proxy_workbench/vpn_core.py\n@@ -1 +1 @@\n--- a/proxy_workbench/vpn_core.py\n+x\n')
        self.assertEqual(carry.translate(text, self.MOVES, PLACES).count('proxy_workbench/vpn/core.py'), 4)
        self.assertEqual(carry.present('proxy_workbench/vpn_linux_new.py', {}, PLACES), 'proxy_workbench/vpn/linux/new.py')


class Map(unittest.TestCase):
    def test_a_file_without_a_rule_is_an_error(self):
        moves, missing = PLACES.package({'proxy_workbench/zebra.py', 'proxy_workbench/vpn_linux_zebra.py'}, {})
        self.assertEqual(moves, {'proxy_workbench/vpn_linux_zebra.py': 'proxy_workbench/vpn/linux/zebra.py'})
        self.assertIn('proxy_workbench/zebra.py: no rule knows', missing[0])
        rows, missing = android.plan(PLACES.data['android'], {f'{android.APP}/src/Zebra.java'}, lambda path: '')
        self.assertEqual((rows, len(missing)), ({}, 1))

    def test_components_of_android_keep_their_names(self):
        path = f'{android.APP}/src/TunnelService.java'
        rows, _ = android.plan(PLACES.data['android'], {path}, lambda path: '')
        self.assertEqual(rows[path], (path, android.NAME))
        broken = json.loads(json.dumps(PLACES.data['android']))
        broken['packages']['']['classes'].remove('TunnelService')
        broken['packages']['session']['classes'].append('TunnelService')
        _, missing = android.plan(broken, {path}, lambda path: '<service android:name=".TunnelService"/>')
        self.assertIn('keeps its name', missing[0])

    def test_two_files_never_share_a_place(self):
        found = list(PLACES.exact.values())
        self.assertEqual(sorted({place for place in found if found.count(place) > 1}), [])
        with self.assertRaises(LayoutError):
            PLACES.package({'proxy_workbench/vpn_core.py'}, {'proxy_workbench/vpn_core.py': 'proxy_workbench/vpn/core.py'})


@unittest.skipUnless(MOVED, 'the files are not in their folders yet')
class Tree(unittest.TestCase):
    def setUp(self):
        self.files = {path.relative_to(ROOT).as_posix() for top in ('proxy_workbench', 'tests', android.APP)
                      for path in (ROOT / top).rglob('*') if path.suffix in ('.py', '.java') and '__pycache__' not in path.parts}

    def test_every_file_is_in_its_folder(self):
        moves, missing = PLACES.package(self.files, MOVED)
        loose = [path for path in self.files if path.startswith('tests/') and path.count('/') == 1 and path != 'tests/__init__.py']
        loose += [path for path in android.loose(self.files)[0] if android.place(PLACES.data['android'], Path(path).stem) != '']
        self.assertEqual((moves, missing, loose), ({}, [], []), 'run python packaging/layout/move.py')

    def test_no_folder_is_a_heap_and_none_holds_a_single_module(self):
        self.assertEqual(PLACES.sizes(self.files), [])

    def test_no_new_import_goes_up(self):
        known = set(json.loads((ROOT / move.KNOWN).read_text(encoding='utf-8')))
        self.assertEqual([item for item in move.against(ROOT, PLACES) if item not in known], [],
                         'a folder may use its own step and the steps below it, see docs/architecture.md')

    def test_former_names_give_the_present_modules(self):
        table = importlib.import_module('proxy_workbench._moved').MOVED
        self.assertIn('route_policy', table)
        for former in ('route_policy', 'vpn_exits', 'clients'):
            place = 'proxy_workbench.' + table[former].replace('/', '.')
            self.assertIs(importlib.import_module('proxy_workbench.' + former), importlib.import_module(place))
        for path in table.values():
            self.assertIn(f'proxy_workbench/{path}.py', self.files)
        done = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.route_policy', '--help'], cwd=ROOT, capture_output=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-500:])

    def test_what_released_versions_look_for_is_there(self):
        from proxy_workbench.base.storage import db
        text = (ROOT / 'proxy_workbench/db.py').read_text(encoding='utf-8')
        for name in ('SCHEMA_VERSION', 'APPLICATION_ID', 'DB_FILENAME'):
            self.assertIn(f'\n{name} = {getattr(db, name)!r}\n', text)
        self.assertTrue((ROOT / 'proxy_workbench/pipx_update.py').is_file())
        for command in (['-m', 'proxy_workbench.desktop'], [str(ROOT / 'proxy_workbench/desktop.py')]):
            done = subprocess.run([sys.executable, '-B', *command, '--help'], cwd=ROOT, capture_output=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr[-500:])


if __name__ == '__main__':
    unittest.main()
