"""One private, time-limited Git history of approved loopback group ports."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.vpn import distribution as vpn_distribution
from .events_archive import _commit_files, _digest, _git, _json, _replace
from .events_local import _owner, _tree, _verified
from proxy_workbench.base.maintenance import exclusive_lock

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


@dataclass
class _History:
    path: Path
    tip: str | None = None
    files: dict | None = None
    proof: tuple | None = None
    receipt: bytes | None = None

    def check_receipt(self):
        if self.receipt is None:
            if os.path.lexists(self.path):
                raise ValueError
        else:
            _verified(self.path, self.receipt)


def _receipt(path, target, tip, files, proof):
    # Store only digests, never addresses, listener leases or reusable consent.
    return _json(dict(schema=1, tip=tip, state=_digest(_json([
        _owner(path.parent.lstat()), str(target), _owner(target.parent.lstat()),
        proof, {name: _digest(raw) for name, raw in files.items()},
    ]))))


def history(data, target, templates):
    """Recognize only this data folder's exact checkout, without executing Git."""
    path = data / ('export-local-repo-' + _digest(os.fsencode(target)) + '.json')
    state = _History(path)
    if os.path.lexists(path):
        vpn_distribution._safe(target.lstat(), directory=True)
        files = templates.copy()
        # Stable URI lists pin every port and its order. The previous clock
        # fields and validation example can differ across approved schedules.
        for name in ('proxies.json', 'workflow.yml.example'):
            with vpn_distribution._read(target / name) as (stream, info):
                if info.st_size > 128 * 1024:
                    raise ValueError
                files[name] = stream.read()
        proof = _proof(target, files)
        with vpn_distribution._read(target / '.git/refs/heads/main', private=False) as (stream, _):
            ref = stream.read(66)
        if not re.fullmatch(rb'(?:[a-f0-9]{40}|[a-f0-9]{64})\n', ref):
            raise ValueError
        tip = ref[:-1].decode('ascii')
        state = _History(path, tip, files, proof, _receipt(path, target, tip, files, proof))
    elif os.path.lexists(target):
        raise ValueError
    state.check_receipt()
    return state


def _stage(folder, files, checked, history, verify):
    # Git refreshes timestamps even on duplicate blobs. Build loose objects
    # separately so losing a lease during commit-tree leaves the old proof valid.
    with tempfile.TemporaryDirectory(dir=folder.parent) as scratch:
        stage = Path(scratch)
        _git(stage, 'init', '--quiet', '--template=', '--initial-branch=main')
        objects = folder / '.git/objects'
        new = stage / '.git/objects'
        # commit-tree needs the parent commit, not a clone or an alternate.
        prefix, suffix = history.tip[:2], history.tip[2:]
        (new / prefix).mkdir()
        with vpn_distribution._read(objects / prefix / suffix, private=False) as (stream, _):
            corporate_bundle.publish_private_file(new / prefix / suffix, stream.read())
        tip = _commit_files(stage, files, history.tip, checked, 'Verify local group ports')
        verify()
        if _proof(folder, history.files) != history.proof:
            raise ValueError
        for directory in new.iterdir():
            if directory.name in ('info', 'pack'):
                continue
            if not re.fullmatch('[a-f0-9]{2}', directory.name):
                raise ValueError
            dest = objects / directory.name
            dest.mkdir(exist_ok=True, mode=0o700)
            vpn_distribution._safe(dest.lstat(), directory=True, private=False)
            for path in directory.iterdir():
                if not re.fullmatch('[a-f0-9]{38}|[a-f0-9]{62}', path.name):
                    raise ValueError
                if path.name not in history.proof[1]['objects'].get(directory.name, {}):
                    with vpn_distribution._read(path, private=False) as (stream, _):
                        corporate_bundle.publish_private_file(dest / path.name, stream.read())
        return tip


def _commit(folder, files, checked, history, verify):
    previous = history.tip
    if previous is None:
        _git(folder, 'init', '--quiet', '--template=', '--initial-branch=main')
        for name, raw in files.items():
            corporate_bundle.publish_private_file(folder / name, raw)
        tip = _commit_files(folder, files, previous, checked, 'Verify local group ports')
    else:
        tip = _stage(folder, files, checked, history, verify)
    verify()
    _git(folder, '--git-dir=.git', 'update-ref', '--no-deref', 'refs/heads/main', tip, previous or '0' * len(tip))
    _git(folder, '--git-dir=.git', 'read-tree', tip)
    if previous:
        for name, raw in files.items():
            if history.files[name] != raw:
                _replace(folder / name, raw)
    return tip


def watch(target, parent, templates, history, **options):
    lock = history.path.with_suffix('.lock')
    if not os.path.lexists(lock):
        corporate_bundle.publish_private_file(lock, b'0')
    _verified(lock, b'0')
    with exclusive_lock(lock) as handle:
        if not os.path.samestat(lock.lstat(), os.fstat(handle.fileno())):
            raise ValueError
        _watch(target, parent, templates, history, **options)


def _watch(target, parent, templates, history, *, interval, until, remaining, recheck, wait, log):
    previous, proof = history.tip, history.proof
    files = templates.copy()

    def verify_folder():
        vpn_distribution._safe(target.lstat(), directory=True)
        if _owner(target.lstat()) != proof[0]['.']:
            raise ValueError

    def verify_time():
        recheck(previous is not None)
        history.check_receipt()
        if not checked <= time.time() < expires:
            raise ValueError

    while remaining() > 0:
        recheck(previous is not None)
        history.check_receipt()
        if previous and _proof(target, history.files) != proof:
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
                tip = _commit(repo, files, checked, history, verify_time)
                proof = _proof(repo, files)
                verify_time()
                with corporate_bundle._directory(target.parent) as fd:
                    if not os.path.samestat(parent, target.parent.lstat() if fd is None else os.fstat(fd)):
                        raise ValueError
                    corporate_bundle._publish(fd, repo if fd is None else repo.relative_to(target.parent),
                                              target if fd is None else target.name)
        else:
            tip = _commit(target, files, checked, history, verify_time)
            proof = _proof(target, files)
        previous = tip
        verify_time()
        verify_folder()
        receipt = _receipt(history.path, target, tip, files, proof)
        if history.receipt is None:
            corporate_bundle.publish_private_file(history.path, receipt)
        else:
            _replace(history.path, receipt)
        history = _History(history.path, tip, files.copy(), proof, receipt)
        log('local_committed', commit=tip, checked_at=checked, expires_at=expires,
            sha256={name: _digest(raw) for name, raw in files.items()})
        wait(verify_folder, expires)
    log('local_expired')
