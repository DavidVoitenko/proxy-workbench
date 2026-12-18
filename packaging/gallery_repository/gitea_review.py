"""Run from a dedicated trusted checkout of a public Gitea gallery's protected main."""
from __future__ import annotations

import argparse
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
CONTEXT = 'Gallery review'
MAX_JSON = 1024 * 1024


class Refused(Exception):
    """Fixed diagnostics only. A server response or an access token is never a message."""


def repository(url):
    parsed = urlsplit(url)
    segment = r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}'
    if (parsed.scheme != 'https' or not parsed.hostname or not url.isascii()
            or not re.fullmatch(r'[a-zA-Z0-9.-]+(?::[0-9]{1,5})?', parsed.netloc)
            or parsed.port == 0 or url != 'https://' + parsed.netloc + parsed.path
            or not re.fullmatch(f'/{segment}/{segment}', parsed.path)
            or parsed.path.endswith('.git')):
        raise Refused('invalid_repository')
    return parsed


def request(repo, path, *, token=None, body=None):
    if os.environ.get('SSLKEYLOGFILE'):
        raise Refused('tls_logging_enabled')
    connection = http.client.HTTPSConnection(repo.hostname, repo.port or 443,
                                             context=ssl.create_default_context(), timeout=12)
    try:
        headers = {'Accept': 'application/json', 'User-Agent': 'Proxy-Workbench-gallery-review'}
        if body is not None:
            headers.update({'Content-Type': 'application/json', 'Authorization': 'token ' + token})
        connection.request('GET' if body is None else 'POST', '/api/v1/repos' + repo.path + path,
                           body=json.dumps(body).encode() if body is not None else None, headers=headers)
        response = connection.getresponse()
        if response.status not in ((201, 200) if body is not None else (200,)):
            raise Refused('status_not_confirmed' if body is not None else 'pr_read_failed')
        raw = response.read(MAX_JSON + 1)
        if len(raw) > MAX_JSON:
            raise Refused('invalid_response')
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise Refused('invalid_response')
        return data
    finally:
        connection.close()


def revisions(repo, number):
    pr = request(repo, f'/pulls/{number}')
    if (pr['number'] != number or pr['state'] != 'open' or pr['merged'] is not False
            or pr['base']['ref'] != 'main' or pr['base']['repo']['full_name'] != repo.path[1:]):
        raise Refused('wrong_pull_request')
    base, head = pr['base']['sha'], pr['head']['sha']
    if not all(re.fullmatch('[a-f0-9]{40}|[a-f0-9]{64}', value) for value in (base, head)):
        raise Refused('invalid_revision')
    return base, head


def run(args):
    repo = repository(args.repository)
    number = args.pull_request
    if not 1 <= number <= 2**63 - 1:
        raise Refused('invalid_number')
    base, head = revisions(repo, number)
    with tempfile.TemporaryDirectory() as home:
        # Keep git, the offline validator and untrusted data away from
        # credentials. The PR ref is fetched as objects, never checked out.
        env = dict(PATH=os.environ['PATH'], HOME=home, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1',
                   GIT_TERMINAL_PROMPT='0', GIT_NO_REPLACE_OBJECTS='1', GIT_NO_LAZY_FETCH='1',
                   GIT_ALLOW_PROTOCOL='https')
        if os.name == 'nt':
            env['SYSTEMROOT'] = os.environ['SYSTEMROOT']
        if os.environ.get('SSL_CERT_FILE'):
            env['GIT_SSL_CAINFO'] = os.environ['SSL_CERT_FILE']

        def git(*cmd):
            return subprocess.check_output(
                ['git', '-c', 'http.followRedirects=false', '-c', 'credential.helper=',
                 '-c', 'core.hooksPath=' + os.devnull, *cmd], cwd=ROOT, env=env,
                stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60).strip()

        remote = args.repository + '.git'
        if (git('remote', 'get-url', 'origin') != remote.encode()
                or git('rev-parse', 'HEAD') != base.encode()
                or git('status', '--porcelain', '--untracked-files=normal')):
            raise Refused('trusted_base_required')
        git('fetch', '--no-tags', '--no-recurse-submodules', remote,
            '+refs/heads/main:refs/remotes/origin/main', f'+refs/pull/{number}/head:refs/pull/{number}/head')
        result = subprocess.run(
            [sys.executable, '-I', '-B', '-S', 'packaging/review_pr.py', base, head,
             '--pull-request', str(number), '--json'], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=120)
        if result.returncode not in (0, 1):
            raise Refused('review_failed')
        report = json.loads(result.stdout)
        if (report['base'] != base or report['head'] != head or report['pull_request'] != number
                or report['passed'] is not (result.returncode == 0)):
            raise Refused('review_failed')
        token = None
        if args.publish_status:
            if sys.stdin.isatty():
                raise Refused('token_pipe_required')
            token = sys.stdin.buffer.readline(257).rstrip(b'\r\n')
            if not re.fullmatch(rb'[A-Za-z0-9_-]{20,250}', token):
                raise Refused('invalid_token')
        if (git('rev-parse', 'HEAD') != base.encode() or revisions(repo, number) != (base, head)
                or request(repo, '/branches/main')['commit']['id'] != base):
            raise Refused('stale_pull_request')
        report['status_published'] = False
        if token:
            state = 'success' if report['passed'] else 'failure'
            status = request(repo, '/statuses/' + head, token=token.decode('ascii'),
                             body=dict(context=CONTEXT, state=state, description='Canonical gallery review'))
            if (status.get('context') != CONTEXT or status.get('status') != state
                    or status.get('sha', head) != head):
                raise Refused('status_not_confirmed')
            report['status_published'] = True
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('repository', help='https://git.example.org/owner/gallery, without .git')
    parser.add_argument('--pull-request', type=int, required=True)
    parser.add_argument('--publish-status', action='store_true',
                        help='Read one Gitea token from a private pipe and send the review status to the same repository')
    args = parser.parse_args()
    try:
        report = run(args)
    except Refused as exc:
        print(json.dumps(dict(error=str(exc))), file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError, KeyError, RecursionError, http.client.HTTPException,
            subprocess.SubprocessError):
        print(json.dumps(dict(error='gitea_review_failed')), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
