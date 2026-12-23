"""Shared local command arguments with fixed errors and no source or job imports."""
from __future__ import annotations

import argparse
from pathlib import Path


class Refusal(Exception):
    """Fixed diagnostic only. Arguments, paths and source data stay private."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refusal('invalid_arguments')


def _local(value):
    if not value.strip() or '://' in value or value.replace('\\', '/').startswith('//'):
        raise Refusal('local_path_required')
    path = Path(value).absolute()
    if path.is_symlink():
        raise Refusal('local_path_required')
    return path
