"""Temporarily substitute only named imports, keeping other loaded classes intact."""
import sys
from contextlib import contextmanager


@contextmanager
def aliases(modules):
    # A full sys.modules snapshot can discard modules first imported by Desktop
    # while references to their classes are still held by the parent package.
    missing = object()
    previous = {name: sys.modules.get(name, missing) for name in modules}
    try:
        sys.modules.update(modules)
        yield
    finally:
        for name, value in previous.items():
            if value is missing:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value
