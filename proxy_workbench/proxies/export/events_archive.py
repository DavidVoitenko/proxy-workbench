"""Write a dedicated local report directory and provide isolated local Git primitives."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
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
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 16384
            or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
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


def _git(directory, *args, raw=None, published_at=None):
    # No inherited identity, tokens, Git configuration, templates, remotes or hooks.
    env = {k: os.environ[k] for k in ('PATH', 'SystemRoot') if k in os.environ}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_ATTR_NOSYSTEM='1',
               GIT_ALLOW_PROTOCOL='', GIT_TERMINAL_PROMPT='0', GIT_NO_REPLACE_OBJECTS='1',
               GIT_AUTHOR_NAME='Proxy Workbench', GIT_AUTHOR_EMAIL='reports@example.invalid',
               GIT_COMMITTER_NAME='Proxy Workbench', GIT_COMMITTER_EMAIL='reports@example.invalid')
    if published_at is not None:
        date = f'@{int(published_at)} +0000'
        env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    try:
        command = ['git', '-c', 'core.hooksPath=' + os.devnull, '-c', 'gc.auto=0',
                   '-c', 'maintenance.auto=false', *args]
        capture = raw is not None or published_at is not None
        result = subprocess.run(command, cwd=directory, env=env, input=raw or b'',
                                stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, check=True, timeout=30)
        if capture:
            return result.stdout.strip().decode('ascii')
    except subprocess.SubprocessError:
        raise ValueError from None


def _identity(directory):
    info = directory.lstat()
    if (not stat.S_ISDIR(info.st_mode)
            or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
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


def _receiver_tip(repo, state):
    # No imported repository metadata, additional refs, redirects, packs or
    # alternates. Inspect this before running any Git command in an existing repo.
    def names(path):
        _identity(path)
        return {p.name for p in path.iterdir()}

    refs, objects = repo / 'refs', repo / 'objects'
    if (state['identity'] != _identity(repo)
            or names(repo) != {'HEAD', 'config', 'refs', 'objects'}
            or _digest(_read(repo / 'config')) != state['config']
            or _read(repo / 'HEAD') != b'ref: refs/heads/main\n'
            or names(refs) != {'heads', 'tags'} or names(refs / 'tags')
            or not {'info', 'pack'} <= names(objects) or names(objects / 'info') or names(objects / 'pack')):
        raise ValueError
    for prefix in names(objects) - {'info', 'pack'}:
        if not re.fullmatch('[0-9a-f]{2}', prefix):
            raise ValueError
        directory = objects / prefix
        _identity(directory)
        with os.scandir(directory) as entries:
            for entry in entries:
                if (not entry.is_file(follow_symlinks=False) or len(entry.name) not in (38, 62)
                        or not re.fullmatch('[0-9a-f]+', entry.name)):
                    raise ValueError
    heads = names(refs / 'heads')
    if not heads:
        return None
    if heads != {'main'}:
        raise ValueError
    raw = _read(refs / 'heads/main')
    if len(raw) not in (41, 65) or not re.fullmatch(b'[0-9a-f]+\n', raw):
        raise ValueError
    return raw[:-1].decode('ascii')


def _receiver(args, target, collection):
    from proxy_workbench.base.local_files import local_path

    if os.name == 'nt':
        from .events_live_windows import check_local

        check_local(args.publish_local, offline=True)
    repo = local_path(args.publish_local)
    if (any(':' in part or '\\' in part for part in repo.parts[1:])
            or repo.name.casefold() == '.git' or repo == target or repo in target.parents
            or target in repo.parents or args.data.resolve() in (repo, *repo.parents)
            or any(os.path.lexists(p / '.git') or (os.path.lexists(p / 'HEAD') and os.path.lexists(p / 'objects'))
                   for p in repo.parents)):
        raise ValueError
    receipt = args.data / ('export-receiver-' + _digest(os.fsencode(repo)) + '.json')
    source = _digest(os.fsencode(target))
    if not os.path.lexists(receipt):
        if os.path.lexists(repo):
            raise ValueError
        state = dict(collection=collection, source=source, tip=None, snapshot=None)
    else:
        try:
            state = json.loads(_read(receipt))
        except RecursionError:
            raise ValueError from None
        if not isinstance(state, dict) or state['collection'] != collection or state['source'] != source:
            raise ValueError
        actual = _receiver_tip(repo, state)
        # A previous update may have reached Git before the final receipt.
        pending = state.pop('pending', None)
        if actual != state['tip']:
            if not isinstance(pending, dict) or not actual or pending['tip'] != actual:
                raise ValueError
            state.update(tip=actual, snapshot=pending['snapshot'])
        if actual:
            _git(repo, '--git-dir=.', 'fsck', '--strict', '--no-dangling')
        if pending is not None:
            _replace(receipt, _json(state))
    return repo, receipt, state


def _write_tree(repo, files, git_dir):
    # Feed only generated bytes, never copy objects or refs from the checkout.
    entries = []
    for name, raw in sorted(files.items()):
        blob = _git(repo, git_dir, 'hash-object', '-w', '--stdin', raw=raw)
        entries.append(f'100644 blob {blob}\t{name}\n')
    return _git(repo, git_dir, 'mktree', raw=''.join(entries).encode('ascii'))


def _commit_files(repo, files, old, published_at, message, *, bare=False):
    git_dir = '--git-dir=.' if bare else '--git-dir=.git'
    tree = _write_tree(repo, files, git_dir)
    parent = ['-p', old] if old else []
    return _git(repo, git_dir, 'commit-tree', tree, *parent, '-m', message, published_at=published_at)


def _mkdir_private(path):
    if os.name == 'nt' and sys.version_info < (3, 13):
        from proxy_workbench.delivery.offline_kit import _mkdir_private as create_private
        from proxy_workbench.vpn.exits import VpnError

        try:
            create_private(path)
        except VpnError:
            raise ValueError from None
    else:
        path.mkdir(mode=0o700)


def _publish(receiver, files, hashes, published_at):
    repo, receipt, state = receiver
    if 'identity' not in state:
        _mkdir_private(repo)
        _git(repo, 'init', '--bare', '--quiet', '--template=', '--initial-branch=main')
        state.update(identity=_identity(repo), config=_digest(_read(repo / 'config')))
        if _receiver_tip(repo, state) is not None:
            raise ValueError
        _replace(receipt, _json(state))
    if state['snapshot'] == hashes:
        return 'unchanged'

    old = state['tip']
    tip = _commit_files(repo, files, old, published_at, 'Update Proxy Workbench export counts', bare=True)
    state['pending'] = dict(tip=tip, snapshot=hashes)
    _replace(receipt, _json(state))
    _git(repo, '--git-dir=.', 'update-ref', '--no-deref', 'refs/heads/main', tip, old or '0' * len(tip))
    state.update(state.pop('pending'))
    _replace(receipt, _json(state))
    return 'published'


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
    receiver = _receiver(args, target, collection) if args.publish_local else None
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
        _mkdir_private(target)
        state = dict(collection=collection, identity=_identity(target), files={}, git=None, committed=None)
    hashes = {name: _digest(raw) for name, raw in files.items()}
    changed = hashes != state['files']
    if changed:
        for name, raw in files.items():
            if hashes[name] != state['files'].get(name):
                _replace(target / name, raw)
        state['files'] = hashes
        _replace(receipt, _json(state))
    result = 'archived' if changed else 'unchanged'
    if args.confirm_commit and hashes != state['committed']:
        if not state['git']:
            _git(target, 'init', '--quiet', '--template=', '--initial-branch=main')
        _git(target, 'add', '--', *files)
        _git(target, 'commit', '--quiet', '--no-gpg-sign', '--only',
             '-m', 'Update Proxy Workbench export counts', '--', *files)
        state.update(git=_git_state(target), committed=hashes)
        _replace(receipt, _json(state))
        result = 'committed'
    if receiver:
        return _publish(receiver, files, hashes, event['published_at'])
    return result
