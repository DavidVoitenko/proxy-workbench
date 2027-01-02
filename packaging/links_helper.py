"""The part of the macOS app that receives clicked links of servers, see native/server-links/main.swift.

An installed application has no swiftc, so the build compiles the program and collects it as data. The application writes the
small bundle around it into the data folder of a person who turns the switch on, see `proxy_workbench.desktop.link_handler`.
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess

from proxy_workbench.desktop.link_handler import HELPER_FOLDER, HELPER_NAME
from tray_helper import BUNDLE_DATA_DIR, MIN_MACOS_VERSION


def stage(root, arch):
    """Compile it for one processor and return its path."""
    target = Path(root) / 'build' / HELPER_FOLDER / arch / HELPER_NAME
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['swiftc', '-O', '-target', f'{arch}-apple-macosx{MIN_MACOS_VERSION}', '-o', target,
                    Path(root) / 'native' / HELPER_FOLDER / 'main.swift'], check=True, timeout=300)
    os.chmod(target, 0o755)
    return target


def in_bundle(bundle):
    """The program inside a built bundle, or None when the spec forgot it."""
    path = Path(bundle) / BUNDLE_DATA_DIR / HELPER_FOLDER / HELPER_NAME
    return path if path.is_file() else None
