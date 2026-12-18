"""Prepare a private scheduled export. Only a separately installed Actions job may deliver it."""
from __future__ import annotations

from contextlib import closing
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

from . import corporate_bundle, db, offline_kit, proxytool, quick_find, vpn_distribution
from .export_events_archive import _digest, _json
from .export_events_local import _destination, _owner, _tree

_MAX_AGE = 7 * 86400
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


def prepare(args):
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
    if hasattr(args, 'port'):
        from .export_events_gitea import settings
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
    confirmation = _digest(raw + workflow)
    if args.confirm is None and not args.confirm_owned:
        return dict(result=provider + '_preview', **destination, repository=args.repository,
                    repository_id=args.repository_id,
                    branch=_branch(digest), until=args.until, entries=rows, confirmation=confirmation)
    if args.confirm != confirmation or not args.confirm_owned:
        raise Refused('review_required')
    files = {'approval.json': raw, 'workbench-private.yml': workflow}
    with offline_kit._staged_folder(target, parent, 'archive_exists') as (stage, transaction):
        for name, value in files.items():
            offline_kit._write_new(stage / name, value, transaction)
        _tree(stage, files)
        if _current(plan) != rows:
            raise Refused('selection_changed')
    return dict(result=provider + '_prepared', approval=digest, branch=_branch(digest), count=len(rows))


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


def _deliver(client, plan, digest):
    root = '/repos/' + plan['repository']
    branch = _branch(digest)
    ref = 'heads/' + branch
    marker = 'Private Workbench ' + digest + ' '

    def check_destination():
        repo = _request(client, 'GET', root)
        if (repo['private'] is not True or repo['visibility'] != 'private' or repo['fork'] is not False
                or str(repo['id']) != plan['repository_id'] or repo['full_name'] != plan['repository']
                or repo['default_branch'] != 'main' or repo['archived'] is not False):
            raise Refused('repository_changed')

    check_destination()
    git = root + '/git/'
    previous = _request(client, 'GET', git + 'ref/' + ref, missing=True)
    parents = []
    old_tree = None
    if previous is not None:
        if previous['ref'] != 'refs/' + ref or previous['object']['type'] != 'commit':
            raise Refused('branch_changed')
        parents = [_sha(previous['object'])]
        tip = _request(client, 'GET', git + 'commits/' + parents[0])
        old_tree = _sha(tip['tree'])
        if _sha(tip) != parents[0] or tip['message'] != marker + old_tree:
            raise Refused('branch_changed')
    rows = _current(plan)
    check_destination()
    if _current(plan) != rows:
        raise Refused('selection_changed')
    tree = _sha(_request(client, 'POST', git + 'trees', dict(tree=_snapshot(rows, plan))))
    if tree == old_tree:
        return dict(result='unchanged', count=len(rows))
    commit = _sha(_request(client, 'POST', git + 'commits',
                           dict(message=marker + tree, tree=tree, parents=parents)))
    check_destination()
    if _current(plan) != rows:
        raise Refused('selection_changed')
    if parents:
        updated = _request(client, 'PATCH', git + 'refs/' + ref, dict(sha=commit, force=False))
    else:
        updated = _request(client, 'POST', git + 'refs', dict(sha=commit, ref='refs/' + ref))
    if (updated['ref'] != 'refs/' + ref or updated['object']['type'] != 'commit'
            or _sha(updated['object']) != commit):
        raise Refused('unconfirmed_update')
    return dict(result='published', count=len(rows), commit=commit)


def publish(digest, *, local=False):
    if not re.fullmatch('[a-f0-9]{64}', digest):
        raise Refused('invalid_approval')
    path = Path.home() / '.proxy-workbench-publish' / 'approval.json'
    vpn_distribution._safe(path.parent.lstat(), directory=True)
    raw = _read(path)
    if _digest(raw) != digest:
        raise Refused('invalid_approval')
    plan = json.loads(raw)
    repo = plan['repository']
    if plan['schema'] != 1 or not _REPO.fullmatch(repo) or type(plan['until']) is not int:
        raise Refused('invalid_approval')
    if local != ('gitea' in plan):
        raise Refused('invalid_approval')
    if local:
        from .export_events_gitea import deliver
        return deliver(plan, digest)
    required = dict(GITHUB_ACTIONS='true', GITHUB_REPOSITORY=repo,
                    GITHUB_REPOSITORY_ID=plan['repository_id'], GITHUB_REF='refs/heads/main',
                    GITHUB_WORKFLOW_REF=repo + '/.github/workflows/workbench-private.yml@refs/heads/main',
                    GITHUB_API_URL='https://api.github.com', RUNNER_OS='Linux')
    if (any(os.environ.get(k) != v for k, v in required.items())
            or os.environ.get('GITHUB_EVENT_NAME') not in ('schedule', 'workflow_dispatch')):
        raise Refused('unapproved_runner')
    _current(plan)
    token = os.environ.get('PWB_PUBLISH_TOKEN')
    if not token or not re.fullmatch('[!-~]{12,1024}', token):
        raise Refused('missing_workflow_token')
    headers = {'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
               'X-GitHub-Api-Version': '2026-03-10'}
    with httpx.Client(base_url='https://api.github.com', headers=headers, trust_env=False,
                      follow_redirects=False, timeout=10) as client:
        return _deliver(client, plan, digest)


def _parser(command):
    from .export_events import _Parser
    parser = _Parser(prog='proxy-workbench export-events ' + command, allow_abbrev=False)
    if command in ('github-workflow', 'gitea-workflow'):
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
    generate = argv[0] in ('github-workflow', 'gitea-workflow')
    args = _parser(argv[0]).parse_args(argv[1:])
    try:
        result = prepare(args) if generate else publish(args.approval, local=argv[0] == 'publish-gitea')
    except Refused as exc:
        result = dict(result='refused', reason=str(exc))
    except (OSError, sqlite3.Error, quick_find.Refusal, ValueError, TypeError, KeyError, AttributeError,
            RecursionError, OverflowError, httpx.HTTPError):
        result = dict(result='refused', reason='review_workspace' if generate else 'unconfirmed')
    print(json.dumps(result, sort_keys=True))
    return 2 if result['result'] == 'refused' else 0
