"""Private Gitea Actions on the same host only. No fallback from GitHub."""
from __future__ import annotations

import base64
import os
from pathlib import Path
import re
import ssl
import subprocess
import tempfile
import time

import httpx

from proxy_workbench.base import local_files as corporate_bundle
from .events_archive import _digest, _git, _write_tree
from .events_github import (
    Refused, _SHA, _branch, _current, _read, _request, _snapshot, _workflow,
)


def settings(port, ca):
    if not 1 <= port <= 65535:
        raise Refused('invalid_destination_or_expiry')
    path = corporate_bundle.local_path(ca)
    raw = _read(path)
    _context(raw)
    return dict(port=port, ca=str(path), ca_sha256=_digest(raw))


def _context(raw):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if not raw.startswith(b'-----BEGIN CERTIFICATE-----') or b'PRIVATE KEY' in raw:
        raise Refused('invalid_ca')
    context.load_verify_locations(cadata=raw.decode('ascii'))
    return context


def deliver(plan, digest):
    local = plan['gitea']
    port = local['port']
    if type(port) is not int or not 1 <= port <= 65535:
        raise Refused('invalid_approval')
    origin = f'https://127.0.0.1:{port}'
    repo = plan['repository']
    expected = dict(GITEA_ACTIONS='true', GITHUB_ACTIONS='true', GITHUB_REPOSITORY=repo,
                    GITHUB_REF='refs/heads/main', GITHUB_SERVER_URL=origin,
                    GITHUB_API_URL=origin + '/api/v1', RUNNER_OS='linux')
    if (any(os.environ.get(k) != v for k, v in expected.items())
            or os.environ.get('GITHUB_EVENT_NAME') not in ('schedule', 'workflow_dispatch')):
        raise Refused('unapproved_runner')
    raw = _read(local['ca'])
    if _digest(raw) != local['ca_sha256']:
        raise Refused('ca_changed')
    token = os.environ.get('PWB_PUBLISH_TOKEN', '')
    if not re.fullmatch('[!-~]{12,1024}', token):
        raise Refused('missing_workflow_token')
    _current(plan)
    remote = origin + '/' + repo + '.git'
    root = '/repos/' + repo
    with httpx.Client(base_url=origin + '/api/v1', verify=_context(raw), trust_env=False,
                      follow_redirects=False, timeout=10,
                      headers={'Authorization': 'Bearer ' + token}) as client:
        def check_destination():
            info = _request(client, 'GET', root)
            if (info['private'] is not True or info['fork'] is not False or info['archived'] is not False
                    or info['full_name'] != repo or str(info['id']) != plan['repository_id']
                    or info['default_branch'] != 'main' or info['clone_url'] != remote):
                raise Refused('repository_changed')
            # act_runner does not supply GITHUB_WORKFLOW_REF or GITHUB_REPOSITORY_ID.
            file = _request(client, 'GET', root + '/contents/.gitea/workflows/workbench-private.yml?ref=main')
            if (file['type'] != 'file' or file['encoding'] != 'base64'
                    or base64.b64decode(file['content']) != _workflow(plan, digest)):
                raise Refused('workflow_changed')

        check_destination()
        with tempfile.TemporaryDirectory(dir=Path.home() / '.proxy-workbench-publish') as tmp:
            directory = Path(tmp)
            (directory / 'ca.pem').write_bytes(raw)
            return _update(directory, remote, token, plan, digest, check_destination)


def _update(directory, remote, token, plan, digest, check_destination):
    # Only smart-HTTP operations get the job token. Never expose it in argv.
    auth = base64.b64encode(('runner:' + token).encode('ascii')).decode('ascii')
    env = dict(PATH='/usr/bin:/bin', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_ALLOW_PROTOCOL='https', GIT_TERMINAL_PROMPT='0', GIT_CONFIG_COUNT='1',
               GIT_SSL_CAINFO=str(directory / 'ca.pem'), GIT_CONFIG_KEY_0='http.extraHeader',
               GIT_CONFIG_VALUE_0='Authorization: Basic ' + auth)

    def transfer(*args):
        try:
            result = subprocess.run(['/usr/bin/git', '-c', 'core.hooksPath=/dev/null',
                                     '-c', 'http.followRedirects=false', *args], env=env, cwd=directory,
                                    capture_output=True, stdin=subprocess.DEVNULL, check=True, timeout=20)
        except subprocess.SubprocessError:
            raise Refused('push_unconfirmed' if args[0] == 'push' else 'git_unconfirmed') from None
        return result.stdout.strip().decode('ascii')

    _git(directory, 'init', '--bare', '--quiet', '--template=', '--initial-branch=main')
    ref = 'refs/heads/' + _branch(digest)
    marker = 'Private Workbench ' + digest + ' '
    previous = transfer('ls-remote', '--refs', remote, ref)
    parents, old_tree = [], None
    if previous:
        old, name = previous.split('\t')
        if name != ref or not _SHA.fullmatch(old):
            raise Refused('branch_changed')
        transfer('fetch', '--depth=1', '--no-tags', '--no-recurse-submodules', remote, ref)
        log = _git(directory, 'log', '-1', '--format=%H%n%T%n%B', 'FETCH_HEAD', raw=b'')
        head, old_tree, message = log.split('\n', 2)
        if head != old or not _SHA.fullmatch(old_tree) or message != marker + old_tree:
            raise Refused('branch_changed')
        parents = ['-p', old]
    rows = _current(plan)
    files = {item['path']: item['content'].encode() for item in _snapshot(rows, plan)}
    tree = _write_tree(directory, files, '--git-dir=.')
    if tree == old_tree:
        return dict(result='unchanged', count=len(rows))
    commit = _git(directory, 'commit-tree', tree, *parents, '-m', marker + tree, published_at=time.time())
    check_destination()
    if _current(plan) != rows:
        raise Refused('selection_changed')
    transfer('push', remote, commit + ':' + ref)
    if transfer('ls-remote', '--refs', remote, ref) != commit + '\t' + ref:
        raise Refused('unconfirmed_update')
    return dict(result='published', count=len(rows), commit=commit)
