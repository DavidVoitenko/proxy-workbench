"""Login items of released versions start this file by its path, and so do new ones.

The code lives in desktop/host.py.
"""
from pathlib import Path
import sys

if __name__ == '__main__':
    # A login item runs this file from an arbitrary folder. Without the folder of the
    # script on the path no module of ours can stand in for one of the standard library.
    folder = Path(__file__).resolve().parent
    if sys.path and Path(sys.path[0]).resolve() == folder:
        sys.path.pop(0)
    sys.path.insert(0, str(folder.parent))
    from proxy_workbench.desktop.commands import main
    raise SystemExit(main())
