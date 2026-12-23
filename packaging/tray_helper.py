"""The menu bar helper the macOS bundle has to contain.

F22 uses a small native Swift program for the status item. The source is
embedded in ``proxy_workbench.desktop.tray``, compiled once per machine
and cached under a digest of that source.  A build that does not compile it
first produces a bundle that starts, serves its page and has **no menu bar at
all** - and the application would honestly say "this build has no menu bar
helper" instead of failing, which is the worst possible outcome for a release:
the artifact works, and half of what it promises is missing.

So the helper is compiled by the build, staged under the plain name
``desktop.resource_path('tray', TRAY_HELPER_NAME)`` looks for, and collected
into the bundle as data.  Compilation itself is the product's own
``ensure_tray_helper`` - the build does not get a second, drifting copy of how
the helper is built, and a missing ``swiftc`` produces the product's own
sentence about it.
"""
from __future__ import annotations

import os
from pathlib import Path
import platform
import shutil
import subprocess

MIN_MACOS_VERSION = '11.0'

#: Where the helper goes inside a macOS bundle: ``datas=[(helper, 'tray')]``
#: collects it at ``sys._MEIPASS/tray/<name>``, and ``sys._MEIPASS`` is what
#: ``desktop.resource_path`` is built from.  For a bundle that directory is
#: ``Contents/Frameworks``.
BUNDLE_SUBFOLDER = 'tray'
BUNDLE_DATA_DIR = Path('Contents') / 'Frameworks'


def build(cache, *, finder=None, runner=None):
    """Compile the helper once into ``cache/tray`` and return ``(path, reason)``.

    ``path`` is ``None`` when this machine cannot produce the helper; the
    reason is the product's own, so the build log and the running application
    say the same thing about why there is no menu bar.
    """
    from proxy_workbench.desktop import host as desktop
    target = f'{platform.machine().lower()}-apple-macosx{MIN_MACOS_VERSION}'
    cache = Path(cache) / target
    layout = desktop.Layout(data=cache, cache=cache, logs=cache, mode='build',
                            root=cache, reason='macOS artifact build')

    def compile_for_bundle(argv):
        compiler, *args = argv
        command = [compiler, '-target', target, *args]
        if runner is not None:
            return runner(command)
        return subprocess.run(command, capture_output=True, text=True, timeout=300)

    return desktop.ensure_tray_helper(layout, finder=finder, runner=compile_for_bundle)


def stage(cache, staging=None):
    """The helper under the plain name the bundle looks for.

    The cached file carries the source digest in its name, so a changed source
    never reuses a stale binary - but the bundle has to contain exactly one
    path, and that path must not change when the source does.  Returns
    ``(path, reason)``; ``path`` is ``None`` when the helper cannot be built.
    """
    from proxy_workbench.desktop import host as desktop
    path, reason = build(cache)
    if path is None:
        return None, reason
    staging = Path(staging) if staging is not None else Path(cache) / 'staged'
    staging.mkdir(parents=True, exist_ok=True)
    target = staging / desktop.TRAY_HELPER_NAME
    shutil.copy2(path, target)
    os.chmod(target, 0o755)
    return target, reason


def in_bundle(bundle):
    """The helper inside a built bundle, or None when the spec forgot it."""
    from proxy_workbench.desktop import host as desktop
    candidate = Path(bundle) / BUNDLE_DATA_DIR / BUNDLE_SUBFOLDER / desktop.TRAY_HELPER_NAME
    return candidate if candidate.is_file() else None
