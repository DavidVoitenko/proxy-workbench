"""``python -m proxy_workbench.desktop`` is what login items of macOS start."""
from .commands import main

if __name__ == '__main__':
    raise SystemExit(main())
