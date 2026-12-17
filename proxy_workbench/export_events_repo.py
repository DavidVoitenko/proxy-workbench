"""One private, time-limited Git history of approved loopback group ports."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import tempfile
import time

from . import corporate_bundle, vpn_distribution
from .export_events_archive import _commit_files, _digest, _git, _json, _replace
from .export_events_local import _owner, _tree

_README = """# Private group ports

Сделано с Proxy Workbench

[All](all.txt) · [HTTP](http.txt) · [SOCKS5](socks5.txt) · [Snapshot](proxies.json)

These loopback addresses belong to the computer that created this snapshot.
Each port accepts both protocols. A listener heartbeat is evidence of a
running local port at checked_at, not an upstream connectivity test.
Times are Unix seconds. Discard the list at expires_at or when a port stops.
Recheck the group before use. Another process can reuse a port.

Keep this history private. workflow.yml.example is an inactive, offline
validation example for a trusted private runner with a local copy.
""".encode()


def templates(files, ports, interval, until):
    """The preview binds the literal files and both variable time fields."""
    workflow = f"""name: Check private group ports
'on':
  workflow_dispatch:
permissions: {{}}
jobs:
  verify:
    runs-on: [self-hosted, private-ports]
    steps:
      - name: Validate the pre-staged local snapshot
        shell: python3 -I {{0}}
        run: |
          import json, time
          from pathlib import Path
          root = Path.home() / "private-ports"
          ports = {ports}
          entries = [dict(protocol=s, host="127.0.0.1", port=p)
                     for p in ports for s in ("http", "socks5")]
          raw = (root / "proxies.json").read_bytes()
          checked = json.loads(raw)["checked_at"]
          if type(checked) is not int:
              raise SystemExit("Invalid check time")
          expires = min(checked + {interval}, {until})
          expected = dict(schema=1, checked_at=checked, expires_at=expires, entries=entries)
          if raw != (json.dumps(expected, sort_keys=True, indent=2) + "\\n").encode():
              raise SystemExit("Unexpected snapshot")
          for label in ("all", "http", "socks5"):
              lines = [f"{{e['protocol']}}://127.0.0.1:{{e['port']}}\\n" for e in entries
                       if label in ("all", e["protocol"])]
              if (root / (label + ".txt")).read_bytes() != "".join(lines).encode():
                  raise SystemExit("Unexpected list")
          if not checked <= time.time() < expires:
              raise SystemExit("Snapshot outside its time window")
"""
    return {**files, 'README.md': _README, 'workflow.yml.example': workflow.encode(),
            'proxies.json': _json(dict(schema=1, entries=json.loads(files['proxies.json']),
                                       checked_at='$checked_at', expires_at='$expires_at'))}


def _metadata(folder, depth=0):
    """Detect any change to Git state between ticks, before invoking Git again."""
    if depth > 6:
        raise ValueError
    info = folder.lstat()
    vpn_distribution._safe(info, directory=True, private=False)
    proof = {'.': _owner(info)}
    for path in folder.iterdir():
        if stat.S_ISDIR(path.lstat().st_mode):
            proof[path.name] = _metadata(path, depth + 1)
        else:
            with vpn_distribution._read(path, private=False) as (stream, opened):
                if opened.st_size > 1024 * 1024:
                    raise ValueError
                proof[path.name] = (_owner(opened), opened.st_ctime_ns, _digest(stream.read()))
    return proof


def _proof(folder, files):
    return _tree(folder, files, staging=folder / '.git'), _metadata(folder / '.git')


def _commit(folder, files, checked, previous, verify):
    # Only the clock fields of proxies.json change. Keep even those bytes
    # out of the visible checkout until the final lease check succeeds.
    if previous is None:
        _git(folder, 'init', '--quiet', '--template=', '--initial-branch=main')
        for name, raw in files.items():
            corporate_bundle.publish_private_file(folder / name, raw)
    tip = _commit_files(folder, files, previous, checked, 'Verify local group ports')
    verify()
    _git(folder, '--git-dir=.git', 'update-ref', '--no-deref', 'refs/heads/main', tip, previous or '0' * len(tip))
    _git(folder, '--git-dir=.git', 'read-tree', tip)
    if previous:
        _replace(folder / 'proxies.json', files['proxies.json'])
    return tip


def watch(target, parent, templates, *, interval, until, remaining, recheck, wait, log):
    previous = proof = None
    files = templates.copy()

    def verify_folder():
        vpn_distribution._safe(target.lstat(), directory=True)
        if _owner(target.lstat()) != proof[0]['.']:
            raise ValueError

    def verify_time():
        recheck(previous is not None)
        if not checked <= time.time() < expires:
            raise ValueError

    while remaining() > 0:
        recheck(previous is not None)
        if previous and _proof(target, files) != proof:
            raise ValueError
        checked = int(time.time())
        expires = min(checked + interval, until)
        files['proxies.json'] = _json(dict(json.loads(templates['proxies.json']),
                                           checked_at=checked, expires_at=expires))
        if previous is None:
            # Build the first checkout privately, then publish without replacing
            # any directory another process may have created in the meantime.
            with tempfile.TemporaryDirectory(dir=target.parent) as scratch:
                repo = Path(scratch) / 'repository'
                repo.mkdir(mode=0o700)
                tip = _commit(repo, files, checked, None, verify_time)
                proof = _proof(repo, files)
                verify_time()
                with corporate_bundle._directory(target.parent) as fd:
                    if not os.path.samestat(parent, target.parent.lstat() if fd is None else os.fstat(fd)):
                        raise ValueError
                    corporate_bundle._publish(fd, repo if fd is None else repo.relative_to(target.parent),
                                              target if fd is None else target.name)
        else:
            tip = _commit(target, files, checked, previous, verify_time)
            proof = _proof(target, files)
        previous = tip
        verify_time()
        verify_folder()
        log('local_committed', commit=tip, checked_at=checked, expires_at=expires,
            sha256={name: _digest(raw) for name, raw in files.items()})
        wait(verify_folder, expires)
    log('local_expired')
