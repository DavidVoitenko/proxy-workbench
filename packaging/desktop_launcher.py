"""Entry point of every frozen GUI build: the desktop host, with a way out.

The packaged host also knows the release schedule of these builds.

**Routing.** A frozen build is one file, and the product inside it is three
entry points: the desktop host, the interface, and the command line.  The host
starts the application; the interface is ``gui`` or ``--no-desktop``; and
everything else is the CLI - which is not a nicety, it is how a check runs at
all.  ``proxy_workbench.web.app`` starts its worker with
``[sys.executable, 'scan', ...]``, so a frozen executable that did not route
command words to the CLI would start an application that can never check a
single proxy.  The rule itself lives in ``proxy_workbench.__main__`` and is the
same one the installed console script uses.

The shared data-path resolver already handles installed and portable builds.
The host pins its child environment after parsing the user's ``--data``.
"""
import os
import sys


def quietly(exc):
    """The first start of an update. The old program waits for the end of this one, and a window about the crash would keep it
    alive: a windowed build shows `Unhandled exception in script` and waits for a person."""
    if 'PWB_STARTED_BY_UPDATE' in os.environ:
        raise SystemExit(70) from exc


# The standalone subcommands can run before desktop.resolve_layout().
# Pin a marked portable profile before any of those routes can access data.
try:
    if __name__ == '__main__' and sys.platform == 'win32' and getattr(sys, 'frozen', False):
        from proxy_workbench.desktop.updates.portable_profile import prepare_windows
        result = prepare_windows(sys.argv[1:])
        if result is not None:
            raise SystemExit(result)
    from proxy_workbench.__main__ import _launches_app, main as route
except Exception as exc:
    quietly(exc)
    raise


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if not getattr(sys, 'frozen', False) or not _launches_app(args):
        return route(args)
    from proxy_workbench.delivery import rollout
    return rollout.launch(route, args)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:
        quietly(exc)
        raise
