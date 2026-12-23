"""The module names that people already use keep working.

``import proxy_workbench.vpn_exits`` and ``python -m proxy_workbench.route_policy`` stand in the
documentation, in scripts and in services of released versions. ``_moved.py`` lists exactly those names
with their present places. An old and a new import always give one and the same module object.
"""  # layout: keep
from __future__ import annotations

import importlib
from importlib.machinery import ModuleSpec
import importlib.util
import sys

from ._moved import MOVED

PACKAGE = __package__


class _Loader:
    """Hand out the module that already owns the code, never a second copy."""

    def __init__(self, former, spec):
        self.former = former
        self.spec = spec

    def create_module(self, _spec):
        module = importlib.import_module(self.spec.name)
        # The import system is about to overwrite this with the alias spec.
        self.spec = module.__spec__ or self.spec
        return module

    def exec_module(self, module):
        module.__spec__ = self.spec
        sys.modules[self.former] = module

    # ``python -m`` and tracebacks ask a loader for code by name.
    def get_code(self, _name):
        return self.spec.loader.get_code(self.spec.name)

    def get_source(self, _name):
        return self.spec.loader.get_source(self.spec.name)

    def is_package(self, _name):
        return False


class FormerNames:
    """Answers for the names of the table, before a path finder can see a file that an old version left."""

    package = PACKAGE

    @staticmethod
    def find_spec(fullname, path=None, target=None):
        place = MOVED.get(fullname.removeprefix(PACKAGE + '.')) if fullname.startswith(PACKAGE + '.') else None
        if place is None:
            return None
        spec = importlib.util.find_spec(f"{PACKAGE}.{place.replace('/', '.')}")
        if spec is None:
            return None
        # The current name keeps relative imports and __spec__ correct under -m.
        alias = ModuleSpec(spec.name, _Loader(fullname, spec), origin=spec.origin)
        alias.has_location = spec.has_location
        alias.cached = spec.cached
        return alias


# A test that loads the package again must not leave two finders behind.
sys.meta_path[:] = [finder for finder in sys.meta_path if getattr(finder, 'package', None) != PACKAGE]
sys.meta_path.insert(0, FormerNames)
