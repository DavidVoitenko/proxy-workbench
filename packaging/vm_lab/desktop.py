"""Prepare a private interactive VM folder with a separately verified local launcher."""

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import stat
import sys

if __package__:
    from .prepare import prepare
else:
    from prepare import prepare

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from proxy_workbench.vpn.lab_inputs import create


def stage(boot, archive, parent, launcher, digest):
    info = launcher.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.geteuid()
        or info.st_mode & 0o077
        or not 1 <= info.st_size <= 16 << 20
    ):
        raise ValueError
    with launcher.open('rb') as source:
        if not os.path.samestat(info, os.fstat(source.fileno())):
            raise ValueError
        raw = source.read(info.st_size + 1)
    if len(raw) != info.st_size or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), digest):
        raise ValueError
    directory = prepare(boot, archive, parent.resolve(strict=True), service_interactive=True)
    target = directory / 'IsolatedLinux'
    with target.open('xb') as output:
        output.write(raw)
    target.chmod(0o500)
    return dict(directory=str(directory), sha256=create(directory))


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ('boot', 'archive', 'parent', 'launcher'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--launcher-sha256', dest='digest', required=True)
    args = parser.parse_args()
    try:
        result = stage(**vars(args))
    except (ValueError, OSError):
        print('Could not verify or prepare guest inputs.', file=sys.stderr)
        raise SystemExit(2)
    print(json.dumps(result, sort_keys=True))
