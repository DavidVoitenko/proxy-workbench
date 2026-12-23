"""Entry point for the separate console CLI build.

A windowed executable has no console to print to, so the CLI ships as its own
binary instead of being the same one with an argument.  Everything below
``proxy_workbench.__main__`` is the CLI that the wheel already exposes, which
is what F23 asks to preserve.

It also shares one rule with the GUI build: an installed binary defaults to the
user's own folders instead of a folder next to the executable, which is
read-only under ``Program Files`` and would turn every command without an
explicit ``--data`` into a permission error.  An explicit ``PROXY_WORKBENCH_DATA``,
``PROXY_WORKBENCH_PORTABLE`` or a portable marker still wins.
"""
import os
import sys

if __name__ == '__main__' and sys.platform == 'win32' and getattr(sys, 'frozen', False):
    if sys.argv[1:2] == ['portable-kit']:
        # A recovery command must never initialize the profile beside this EXE.
        # Keep only the one-file bootloader's own import paths, including its
        # standard library. Never look beside the EXE, in the cwd or in a kit.
        bundle = getattr(sys, '_MEIPASS', None)
        if not bundle or not os.path.isabs(bundle) or bundle not in sys.path:
            print('{"error":"windows_cli_bundle_required"}', file=sys.stderr)
            raise SystemExit(2)
        allowed = {bundle, os.path.join(bundle, 'base_library.zip'), os.path.join(bundle, 'lib-dynload')}
        sys.path[:] = [path for path in sys.path if path in allowed]
        try:
            from portable_windows_upgrade import frozen_main
        except ImportError:
            print('{"error":"windows_cli_bundle_required"}', file=sys.stderr)
            raise SystemExit(2) from None
        raise SystemExit(frozen_main(sys.argv[2:]))

    # Pin a marked portable profile before normal standalone commands run.
    from proxy_workbench.desktop.updates.portable_profile import prepare_windows
    result = prepare_windows(sys.argv[1:])
    if result is not None:
        raise SystemExit(result)

from proxy_workbench.__main__ import main as entry

if __name__ == '__main__':
    raise SystemExit(entry())
