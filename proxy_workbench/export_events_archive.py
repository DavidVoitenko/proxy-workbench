"""Write a dedicated local report directory. Only generated counts enter Git."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile


def _json(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + '\n').encode('ascii')


def _reports(event, protocols):
    files = {'summary.json': _json(event)}
    lines = [
        '# Proxy Workbench export report', '',
        'Generated locally by Proxy Workbench for one authorized collection.',
        'These counts describe the export at publication time. Availability can change.', '',
        f"Published at {event['published_at']} (Unix seconds).", '',
        f"Of {event['scope_candidates']} candidates, {event['checked']} were checked, "
        f"{event['passed']} passed and {event['exported']} were exported.", '',
        '| Protocol | Exported |', '| --- | ---: |',
    ]
    for name, count in sorted(protocols.items()):
        files[name + '.json'] = _json(dict(protocol=name, exported=count, published_at=event['published_at']))
        lines.append(f'| [{name.upper()}]({name}.json) | {count} |')
    lines.extend(['', '[Summary](summary.json)', ''])
    files['README.md'] = '\n'.join(lines).encode('ascii')
    return files


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _read(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 16384:
        raise ValueError
    return path.read_bytes()


def _replace(path, raw):
    handle = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with handle:
            handle.write(raw)
        os.replace(handle.name, path)
    finally:
        Path(handle.name).unlink(missing_ok=True)


def _git(directory, *args):
    # No inherited identity, tokens, Git configuration, templates, remotes or hooks.
    env = {k: os.environ[k] for k in ('PATH', 'SystemRoot') if k in os.environ}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_ATTR_NOSYSTEM='1',
               GIT_ALLOW_PROTOCOL='', GIT_TERMINAL_PROMPT='0', GIT_NO_REPLACE_OBJECTS='1',
               GIT_AUTHOR_NAME='Proxy Workbench', GIT_AUTHOR_EMAIL='reports@example.invalid',
               GIT_COMMITTER_NAME='Proxy Workbench', GIT_COMMITTER_EMAIL='reports@example.invalid')
    try:
        subprocess.run(['git', '-c', 'core.hooksPath=' + os.devnull, '-c', 'gc.auto=0',
                        '-c', 'maintenance.auto=false', *args], cwd=directory, env=env,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       check=True, timeout=30)
    except subprocess.SubprocessError:
        raise ValueError from None


def _identity(directory):
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError
    return [info.st_dev, info.st_ino]


def _git_state(directory):
    git = directory / '.git'
    identity = _identity(git)
    for folder, dirs, files in os.walk(git):
        if any((Path(folder) / name).is_symlink() for name in dirs + files):
            raise ValueError
    if (_read(git / 'HEAD') != b'ref: refs/heads/main\n'
            or (git / 'objects/info/alternates').exists() or (git / 'commondir').exists()):
        raise ValueError
    return dict(identity=identity, config=_digest(_read(git / 'config')),
                head=_digest(_read(git / 'refs/heads/main')))


def update(args, event, protocols):
    """Refuse to adopt existing directories or overwrite edits, including on restart."""
    if args.archive.startswith(('//', '\\\\')) or '://' in args.archive:
        raise ValueError
    target = Path(args.archive)
    if target.is_symlink():
        raise ValueError
    target = target.resolve()
    if (args.data.resolve() in target.parents or target.name.lower() == '.git'
            or any((parent / '.git').exists() or (parent / '.git').is_symlink()
                   or ((parent / 'HEAD').exists() and (parent / 'objects').exists())
                   for parent in target.parents)):
        raise ValueError
    receipt = args.data / ('export-archive-' + _digest(os.fsencode(target)) + '.json')
    collection = _digest(args.collection.encode('utf-8'))
    files = _reports(event, protocols)
    if receipt.exists():
        try:
            state = json.loads(_read(receipt))
        except RecursionError:
            raise ValueError from None
        if (not isinstance(state, dict) or state['collection'] != collection
                or state['identity'] != _identity(target)
                or set(p.name for p in target.iterdir()) != set(files) | ({'.git'} if state['git'] else set())
                or state['files'] != {name: _digest(_read(target / name)) for name in files}):
            raise ValueError
        if state['git']:
            if state['git'] != _git_state(target):
                raise ValueError
            if args.confirm_commit:
                _git(target, 'diff', '--cached', '--quiet', '--exit-code')
    else:
        if receipt.is_symlink():
            raise ValueError
        target.mkdir(mode=0o700)
        state = dict(collection=collection, identity=_identity(target), files={}, git=None, committed=None)
    hashes = {name: _digest(raw) for name, raw in files.items()}
    changed = hashes != state['files']
    if changed:
        for name, raw in files.items():
            if hashes[name] != state['files'].get(name):
                _replace(target / name, raw)
        state['files'] = hashes
        _replace(receipt, _json(state))
    if args.confirm_commit and hashes != state['committed']:
        if not state['git']:
            _git(target, 'init', '--quiet', '--template=', '--initial-branch=main')
        _git(target, 'add', '--', *files)
        _git(target, 'commit', '--quiet', '--no-gpg-sign', '--only',
             '-m', 'Update Proxy Workbench export counts', '--', *files)
        state.update(git=_git_state(target), committed=hashes)
        _replace(receipt, _json(state))
        return 'committed'
    return 'archived' if changed else 'unchanged'
