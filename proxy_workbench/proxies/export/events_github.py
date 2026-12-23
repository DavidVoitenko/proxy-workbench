"""Prepare a private scheduled export. Only a separately installed Actions job may deliver it."""
from __future__ import annotations

from contextlib import closing
import base64
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from types import SimpleNamespace
from urllib.parse import urlsplit

import httpx

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.base.storage import db
from proxy_workbench.delivery import offline_kit
from ..checks import engine as proxytool
from ..results import quick_find
from proxy_workbench.vpn import distribution as vpn_distribution
from .events_archive import _digest, _json
from .events_local import _destination, _owner, _tree

_MAX_AGE = 7 * 86400
_WORKFLOW = '.github/workflows/workbench-private.yml'
_SHA = re.compile('[0-9a-f]{40}')
_REPO = re.compile(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}')


class Refused(ValueError):
    pass


def _read(path):
    with vpn_distribution._read(corporate_bundle.local_path(path)) as (stream, info):
        if info.st_size > 32768:
            raise Refused('file_too_large')
        return stream.read(32769)


def _allow(path):
    lines = _read(path).decode('ascii').splitlines()
    if not 1 <= len(lines) <= 64 or len(set(lines)) != len(lines):
        raise Refused('invalid_selection_size')
    for line in lines:
        if (not line.isprintable() or not line.startswith(('http://', 'socks5://'))
                or '@' in line or '%' in line or proxytool.normalize_custom(line) != line):
            raise Refused('invalid_address')
        parts = urlsplit(line)
        ip = ipaddress.ip_address(parts.hostname)
        if ip.is_multicast or ip.is_unspecified or ip.is_link_local or ip.is_loopback or ip.is_reserved:
            raise Refused('invalid_address')
    return sorted(lines)


def _current(plan):
    """Reuse the read-only match policy on every run. Never start discovery or a check."""
    if not plan['until'] - _MAX_AGE <= time.time() < plan['until']:
        raise Refused('expired')
    if _allow(plan['allow']) != plan['approved']:
        raise Refused('selection_changed')
    data = corporate_bundle.local_path(plan['data'])
    vpn_distribution._safe(data.lstat(), directory=True, private=False)
    if _owner(data.lstat()) != tuple(plan['folder']):
        raise Refused('workspace_changed')
    file = corporate_bundle.local_path(data / db.DB_FILENAME)
    vpn_distribution._safe(file.lstat(), private=False)
    args = SimpleNamespace(collection=plan['collection'], profile=plan['profile'],
                           profile_revision=plan['revision'], protocol='all', want=1000)
    with closing(db.connect(file, read_only=True)) as conn:
        result = quick_find.cached(proxytool.Workbench(data, conn=conn), args, (), cap=5000,
                                   min_valid_seconds=60)
    if time.time() >= plan['until']:
        raise Refused('expired')
    permitted = set(plan['approved'])
    rows = []
    for item in result['items']:
        if item['proxy'] in permitted:
            rows.append(dict(proxy=item['proxy'], checked_at=item['checked_at'],
                             valid_until=min(item['valid_until'], plan['until'])))
    return sorted(rows, key=lambda row: row['proxy'])


def _workflow(plan, digest):
    # No paths, user content, IPs, credentials or shell arguments from config.
    local = 'gitea' in plan
    repo_id = 'github.event.repository.id' if local else 'github.repository_id'
    command = 'publish-gitea' if local else 'publish-github'
    if plan.get('package'):
        command = 'publish'
    return f"""name: Private Workbench snapshot
'on':
  schedule:
    - cron: '7,22,37,52 * * * *'
  workflow_dispatch:
permissions: {{}}
concurrency: workbench-private-snapshot
jobs:
  publish:
    if: >-
      github.repository == '{plan["repository"]}' &&
      {repo_id} == '{plan["repository_id"]}' &&
      github.event.repository.private == true &&
      github.ref == 'refs/heads/main'
    runs-on: [self-hosted, linux, workbench-private]
    timeout-minutes: 3
    permissions:
      contents: write
    steps:
      - name: Publish only approved, fresh measurements
        shell: bash
        env:
          PWB_PUBLISH_TOKEN: ${{{{ github.token }}}}
        run: |
          "$HOME/.proxy-workbench-publish/venv/bin/python" -IB -m proxy_workbench export-events {command} --approval {digest}
""".encode('ascii')


def prepare(args, *, package=False):
    # No token lookup or GitHub connection during preview or generation.
    now = int(time.time())
    if (not _REPO.fullmatch(args.repository) or not re.fullmatch('[1-9][0-9]{0,18}', args.repository_id)
            or not 120 < args.until - now <= _MAX_AGE or args.profile_revision < 1):
        raise Refused('invalid_destination_or_expiry')
    data = corporate_bundle.local_path(args.data)
    allow = corporate_bundle.local_path(args.allow)
    target, parent = _destination(args.archive, data.lstat(), False)
    _owner(parent)
    plan = dict(schema=1, data=str(data), folder=list(_owner(data.lstat())), allow=str(allow),
                approved=_allow(allow), repository=args.repository, repository_id=args.repository_id,
                collection=args.collection, profile=args.profile, revision=args.profile_revision,
                until=args.until, output=str(target))
    destination = {}
    provider = 'github'
    if package:
        # A workflow-only approval never authorizes a local copy of the lists.
        plan['package'] = True
    if hasattr(args, 'port'):
        from .events_gitea import settings
        provider = 'gitea'
        plan[provider] = destination = settings(args.port, args.ca)
    raw = _json(plan)
    if len(raw) > 32768:
        raise Refused('file_too_large')
    digest = _digest(raw)
    rows = _current(plan)
    if [row['proxy'] for row in rows] != plan['approved']:
        raise Refused('selection_not_fresh')
    workflow = _workflow(plan, digest)
    files = {'approval.json': raw, 'workbench-private.yml': workflow}
    if package:
        snapshot = {item['path']: item['content'].encode() for item in _snapshot(rows, plan)}
        files = {'approval.json': raw, 'snapshot': snapshot,
                 '.github': {'workflows': {'workbench-private.yml': workflow}}}
        destination.update(workflow=_WORKFLOW, snapshot='snapshot',
                           sha256={name: _digest(value) for name, value in snapshot.items()})
    confirmation = _digest(raw + workflow + (_json(destination) if package else b''))
    if args.confirm is None and not args.confirm_owned:
        return dict(result=provider + '_preview', **destination, repository=args.repository,
                    repository_id=args.repository_id,
                    branch=_branch(digest), until=args.until, entries=rows, confirmation=confirmation)
    if args.confirm != confirmation or not args.confirm_owned:
        raise Refused('review_required')
    with offline_kit._staged_folder(target, parent, 'archive_exists') as (stage, transaction):
        def write(folder, entries):
            for name, value in entries.items():
                if isinstance(value, dict):
                    transaction.mkdir(folder / name)
                    write(folder / name, value)
                else:
                    offline_kit._write_new(folder / name, value, transaction)

        write(stage, files)
        _tree(stage, files)
        if _current(plan) != rows:
            raise Refused('selection_changed')
    return dict(result=provider + '_prepared', approval=digest, branch=_branch(digest), count=len(rows),
                **(destination if package else {}))


def _branch(digest):
    return 'pwb-snapshot-' + digest[:24]


def _snapshot(rows, plan):
    readme = ('# Private proxy snapshot\n\nСделано с Proxy Workbench\n\n'
              'Only use an entry while checked_at <= now < valid_until (Unix seconds).\n'
              'Recheck proxies.json before use. Old commits and copies can outlive approvals.\n')
    expires = min((row['valid_until'] for row in rows), default=plan['until'])
    metadata = dict(schema=1, entries=rows, expires_at=expires)
    files = {'README.md': readme, 'proxies.json': _json(metadata).decode('ascii')}
    for label in ('all', 'http', 'socks5'):
        files[label + '.txt'] = ''.join(row['proxy'] + '\n' for row in rows
                                        if label == 'all' or row['proxy'].startswith(label + '://'))
    return [dict(path=name, mode='100644', type='blob', content=content)
            for name, content in sorted(files.items())]


def _request(client, method, path, body=None, *, missing=False):
    # Do not log request/response data or follow a redirected repository.
    with client.stream(method, path, json=body) as response:
        if missing and response.status_code == 404:
            return None
        if response.status_code != (201 if method == 'POST' else 200):
            raise Refused('github_rejected')
        raw = bytearray()
        for chunk in response.iter_bytes():
            if len(raw) + len(chunk) > 262144:
                raise Refused('unexpected_response')
            raw.extend(chunk)
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise Refused('unexpected_response')
        return value


def _sha(obj):
    value = obj['sha']
    if not _SHA.fullmatch(value):
        raise Refused('unexpected_response')
    return value


def _github_tree(files):
    """Compute Git object IDs for the fixed, flat snapshot locally."""
    def oid(kind, raw):
        header = f'{kind} {len(raw)}\0'.encode('ascii')
        return hashlib.sha1(header + raw, usedforsecurity=False).digest()

    blobs = {item['path']: oid('blob', item['content'].encode()) for item in files}
    tree = oid('tree', b''.join(b'100644 ' + name.encode('ascii') + b'\0' + blobs[name]
                                for name in sorted(blobs))).hex()
    return tree, {name: blob.hex() for name, blob in blobs.items()}


def _tree_changes(client, git, tree, files, blobs):
    remote = _request(client, 'GET', git + 'trees/' + tree)
    entries = remote['tree']
    if (_sha(remote) != tree or remote['truncated'] is not False
            or not isinstance(entries, list) or len(entries) != len(files)
            or {item['path'] for item in entries} != blobs.keys()
            or any(item['type'] != 'blob' or item['mode'] != '100644' for item in entries)):
        raise Refused('branch_changed')
    existing = {item['path']: _sha(item) for item in entries}
    return [item for item in files if existing[item['path']] != blobs[item['path']]]


def _ref_commit(value, ref, expected=None):
    if value['ref'] != 'refs/' + ref or value['object']['type'] != 'commit':
        raise Refused('branch_changed' if expected is None else 'unconfirmed_update')
    commit = _sha(value['object'])
    if expected is not None and commit != expected:
        raise Refused('unconfirmed_update')
    return commit


def _approval(digest):
    path = Path.home() / '.proxy-workbench-publish' / 'approval.json'
    vpn_distribution._safe(path.parent.lstat(), directory=True)
    raw = _read(path)
    if _digest(raw) != digest:
        raise Refused('invalid_approval')
    return json.loads(raw)


def _check_runner(plan):
    repo = plan['repository']
    required = dict(GITHUB_ACTIONS='true', GITHUB_REPOSITORY=repo,
                    GITHUB_REPOSITORY_ID=plan['repository_id'], GITHUB_REF='refs/heads/main',
                    GITHUB_WORKFLOW_REF=repo + '/' + _WORKFLOW + '@refs/heads/main',
                    GITHUB_API_URL='https://api.github.com', RUNNER_OS='Linux')
    if (any(os.environ.get(k) != v for k, v in required.items())
            or os.environ.get('GITHUB_EVENT_NAME') not in ('schedule', 'workflow_dispatch')):
        raise Refused('unapproved_runner')


def _deliver(client, plan, digest):
    root = '/repos/' + plan['repository']
    branch = _branch(digest)
    ref = 'heads/' + branch
    marker = 'Private Workbench ' + digest + ' '
    package = plan.get('package')

    def check_destination():
        repo = _request(client, 'GET', root)
        if (repo['private'] is not True or repo['visibility'] != 'private' or repo['fork'] is not False
                or str(repo['id']) != plan['repository_id'] or repo['full_name'] != plan['repository']
                or repo['default_branch'] != 'main' or repo['archived'] is not False):
            raise Refused('repository_changed')
        if package:
            if (repo.get('disabled', False) is not False
                    or ('permissions' in repo and repo['permissions'].get('push') is not True)):
                raise Refused('repository_changed')
            file = _request(client, 'GET', root + '/contents/' + _WORKFLOW + '?ref=main')
            content = file['content'].replace('\r', '').replace('\n', '')
            if (file['type'] != 'file' or file['encoding'] != 'base64'
                    or base64.b64decode(content, validate=True) != _workflow(plan, digest)):
                raise Refused('workflow_changed')

    def check_local():
        _check_runner(plan)
        if _current(plan) != rows:
            raise Refused('selection_changed')
        _approval(digest)

    def recheck():
        check_destination()
        check_local()

    check_destination()
    git = root + '/git/'
    previous = _request(client, 'GET', git + 'ref/' + ref, missing=True)
    parents = []
    old_tree = None
    if previous is not None:
        parents = [_ref_commit(previous, ref)]
        tip = _request(client, 'GET', git + 'commits/' + parents[0])
        old_tree = _sha(tip['tree'])
        if _sha(tip) != parents[0] or tip['message'] != marker + old_tree:
            raise Refused('branch_changed')
    rows = _current(plan)
    files = _snapshot(rows, plan)
    body = dict(tree=files)
    if package:
        expected, blobs = _github_tree(files)
        if old_tree and old_tree != expected:
            changes = _tree_changes(client, git, old_tree, files, blobs)
            body = dict(base_tree=old_tree, tree=changes)
    recheck()
    if package and expected == old_tree:
        return dict(result='unchanged', count=len(rows), commit=parents[0])
    tree = _sha(_request(client, 'POST', git + 'trees', body))
    if package and tree != expected:
        raise Refused('tree_mismatch')
    if tree == old_tree:
        return dict(result='unchanged', count=len(rows))
    commit = _sha(_request(client, 'POST', git + 'commits',
                           dict(message=marker + tree, tree=tree, parents=parents)))
    recheck()
    result = dict(result='published', count=len(rows), commit=commit)
    try:
        if parents:
            updated = _request(client, 'PATCH', git + 'refs/' + ref, dict(sha=commit, force=False))
        else:
            updated = _request(client, 'POST', git + 'refs', dict(sha=commit, ref='refs/' + ref))
    except (httpx.TransportError, OSError, json.JSONDecodeError, UnicodeDecodeError):
        # Only the installed package binds both the workflow and a locally computed tree.
        # The commit ID is already known. Never repeat a write to resolve a lost reply.
        if not package:
            raise
        check_local()
        check_destination()
        _ref_commit(_request(client, 'GET', git + 'ref/' + ref), ref, commit)
        tip = _request(client, 'GET', git + 'commits/' + commit)
        if (_sha(tip) != commit or _sha(tip['tree']) != expected or tip['message'] != marker + expected
                or not isinstance(tip['parents'], list) or [_sha(p) for p in tip['parents']] != parents
                or _tree_changes(client, git, expected, files, blobs)):
            raise Refused('unconfirmed_update')
        check_destination()
        updated = _request(client, 'GET', git + 'ref/' + ref)
        check_local()
        result['reconciled'] = True
    _ref_commit(updated, ref, commit)
    return result


def publish(digest, *, local=False, package=False):
    if not re.fullmatch('[a-f0-9]{64}', digest):
        raise Refused('invalid_approval')
    plan = _approval(digest)
    repo = plan['repository']
    if plan['schema'] != 1 or not _REPO.fullmatch(repo) or type(plan['until']) is not int:
        raise Refused('invalid_approval')
    if local != ('gitea' in plan) or package != plan.get('package', False):
        raise Refused('invalid_approval')
    if local:
        from .events_gitea import deliver
        return deliver(plan, digest)
    _check_runner(plan)
    _current(plan)
    token = os.environ.get('PWB_PUBLISH_TOKEN')
    if not token or not re.fullmatch('[!-~]{12,1024}', token):
        raise Refused('missing_workflow_token')
    headers = {'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
               'X-GitHub-Api-Version': '2026-03-10'}
    with httpx.Client(base_url='https://api.github.com', headers=headers, trust_env=False,
                      follow_redirects=False, timeout=10) as client:
        return _deliver(client, plan, digest)


def _parser(command, *, runner=False):
    from .events import _Parser
    parser = _Parser(prog='proxy-workbench export-events ' + command, allow_abbrev=False)
    if command in ('github-workflow', 'gitea-workflow') or (command == 'publish' and not runner):
        if command == 'publish':
            parser.description = ('Preview your own saved private addresses. Confirm to write a private '
                                  'snapshot, approval and GitHub workflow offline.')
            parser.epilog = ('Only the installed workflow runs publish --approval SHA256 to deliver '
                             'the current approved snapshot to a dedicated private repository.')
        if command == 'gitea-workflow':
            parser.add_argument('--port', required=True, type=int, help='HTTPS port of Gitea on 127.0.0.1')
            parser.add_argument('--ca', required=True, help='private file with the local CA certificate (PEM)')
        for name in ('data', 'archive', 'collection', 'profile', 'allow', 'repository', 'repository-id'):
            parser.add_argument('--' + name, required=True)
        parser.add_argument('--profile-revision', required=True, type=int)
        parser.add_argument('--until', type=int, required=True, help='exclusive Unix deadline within seven days')
        parser.add_argument('--confirm', metavar='SHA256')
        parser.add_argument('--confirm-owned', action='store_true', help='approve sharing these own addresses privately')
    else:
        parser.add_argument('--approval', required=True, help='approval SHA-256 from the installed private workflow')
    return parser


def main(argv):
    package = argv[0] == 'publish'
    args = _parser(argv[0], runner=argv[1:2] == ['--approval']).parse_args(argv[1:])
    generate = not hasattr(args, 'approval')
    try:
        if generate:
            result = prepare(args, package=package)
        else:
            result = publish(args.approval, local=argv[0] == 'publish-gitea', package=package)
    except Refused as exc:
        result = dict(result='refused', reason=str(exc))
    except (OSError, sqlite3.Error, quick_find.Refusal, ValueError, TypeError, KeyError, AttributeError,
            RecursionError, OverflowError, httpx.HTTPError):
        result = dict(result='refused', reason='review_workspace' if generate else 'unconfirmed')
    print(json.dumps(result, sort_keys=True))
    return 2 if result['result'] == 'refused' else 0
