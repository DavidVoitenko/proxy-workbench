"""Owner-dispatched GitHub Actions step. Create updates.json once, without replacement."""
from contextlib import closing
import hashlib
from http.client import HTTPException, HTTPSConnection
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from urllib.parse import urlsplit
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench.base import branding
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.delivery import update_preflight as check


OWNER = origin.REPOSITORY.split('/')[0]
ENVIRONMENT = 'desktop-update-attachment'
PREPARE = '.github/workflows/update-catalog.yml'
MAX_ZIP = 2 * check.MAX_MANIFEST


def positive(value):
    return type(value) is int and value > 0


def confirm():
    env = os.environ
    tag, commit, run, digest = (env[k] for k in ('RELEASE_TAG', 'GITHUB_SHA', 'PREPARE_RUN_ID', 'CATALOG_SHA256'))
    branch = env['DEFAULT_BRANCH']
    if (env['ATTACH_UPDATE_CATALOG'] != 'true' or env['GITHUB_REPOSITORY'] != origin.REPOSITORY
            or env['GITHUB_EVENT_NAME'] != 'workflow_dispatch' or env['GITHUB_RUN_ATTEMPT'] != '1'
            or env['GITHUB_ACTOR'] != OWNER or env['GITHUB_TRIGGERING_ACTOR'] != OWNER
            or not branch or env['GITHUB_REF'] != 'refs/heads/' + branch
            or not origin.COMMIT.fullmatch(commit) or not check.VERSION.fullmatch(branding.PRODUCT_VERSION)
            or tag != 'v' + branding.PRODUCT_VERSION or not re.fullmatch('[1-9][0-9]{0,18}', run)
            or not re.fullmatch('[0-9a-f]{64}', digest) or not re.fullmatch('[0-9a-fA-F]{64}', env['UPDATE_PUBLIC_KEY'])
            or not env['GH_TOKEN']):
        raise check.Refusal('invalid_confirmation')

    # A workflow can reference an absent environment, which GitHub may create
    # without protection. Require actual approval history for this first attempt.
    current = env['GITHUB_RUN_ID']
    if not re.fullmatch('[1-9][0-9]{0,18}', current) or current == run:
        raise check.Refusal('invalid_run')
    raw = origin.gh('api', '--hostname', 'github.com', f'repos/{origin.REPOSITORY}/actions/runs/{current}/approvals')
    reviews = json.loads(raw, object_pairs_hook=check._unique)
    if not isinstance(reviews, list) or not any(
            r['state'] == 'approved' and any(e['name'] == ENVIRONMENT for e in r['environments']) for r in reviews):
        raise check.Refusal('approval_required')
    return tag, commit, run, digest


def prepared_artifact(run, commit):
    path = f'actions/runs/{run}'
    source = origin._api(path)
    repo_id = source['repository']['id']
    branch = os.environ['DEFAULT_BRANCH']
    if (not positive(repo_id) or source['repository']['full_name'] != origin.REPOSITORY
            or source['head_repository']['full_name'] != origin.REPOSITORY or source['head_repository']['id'] != repo_id
            or source['id'] != int(run) or source['path'] != PREPARE or source['event'] != 'workflow_dispatch'
            or source['head_sha'] != commit or source['head_branch'] != branch
            or source['actor']['login'] != OWNER or source['triggering_actor']['login'] != OWNER
            or source['status'] != 'completed' or source['conclusion'] != 'success'
            or not positive(source['run_attempt']) or source['run_attempt'] != 1):
        raise check.Refusal('untrusted_run')
    listing = origin._api(path + '/artifacts')
    if not positive(listing['total_count']) or listing['total_count'] != 1 or len(listing['artifacts']) != 1:
        raise check.Refusal('ambiguous_artifact')
    artifact = listing['artifacts'][0]
    link = artifact['workflow_run']
    if (not positive(artifact['id']) or artifact['name'] != f'desktop-update-catalog-{run}-1'
            or artifact['expired'] is not False or not positive(artifact['size_in_bytes'])
            or artifact['size_in_bytes'] > MAX_ZIP or not re.fullmatch('sha256:[0-9a-f]{64}', artifact['digest'])
            or link['id'] != int(run) or link['head_sha'] != commit or link['head_branch'] != branch
            or link['repository_id'] != repo_id or link['head_repository_id'] != repo_id):
        raise check.Refusal('untrusted_artifact')
    return artifact['id'], artifact['size_in_bytes'], artifact['digest'][7:]


def request(host, path, *, body=None):
    """No automatic redirects or retries. Never send credentials to storage."""
    headers = {'User-Agent': 'proxy-workbench-catalog'}
    if host in ('api.github.com', 'uploads.github.com'):
        headers['Authorization'] = 'Bearer ' + os.environ['GH_TOKEN']
        headers['Accept'] = 'application/vnd.github+json'
    if body is not None:
        headers['Content-Type'] = 'application/json'
    with closing(HTTPSConnection(host, timeout=60)) as conn:
        conn.request('GET' if body is None else 'POST', path, body=body, headers=headers)
        with conn.getresponse() as response:
            if host == 'api.github.com' and response.status == 302:
                return response.getheader('Location')
            if response.status != (200 if body is None else 201):
                raise check.Refusal('github_request_failed')
            data = response.read(MAX_ZIP + 1)
            if len(data) > MAX_ZIP:
                raise check.Refusal('response_too_large')
            return data


def reviewed_catalog(artifact, digest):
    identifier, size, archive_digest = artifact
    data = request('api.github.com', f'/repos/{origin.REPOSITORY}/actions/artifacts/{identifier}/zip')
    if isinstance(data, str):
        redirect = urlsplit(data)
        if (redirect.scheme != 'https' or redirect.fragment or not redirect.path.startswith('/')
                or not re.fullmatch(r'[a-z0-9-]+\.blob\.core\.windows\.net|release-assets\.githubusercontent\.com',
                                    redirect.netloc)):
            raise check.Refusal('untrusted_redirect')
        data = request(redirect.netloc, redirect.path + '?' + redirect.query)
    if len(data) != size or hashlib.sha256(data).hexdigest() != archive_digest:
        raise check.Refusal('archive_mismatch')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        item, = archive.infolist()
        if (item.orig_filename != origin.CATALOG or not 0 < item.file_size <= check.MAX_MANIFEST
                or item.flag_bits & 1 or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                or stat.S_IFMT(item.external_attr >> 16) not in (0, stat.S_IFREG)):
            raise check.Refusal('unexpected_contents')
        raw = archive.read(item)
    if len(raw) != item.file_size or hashlib.sha256(raw).hexdigest() != digest:
        raise check.Refusal('catalog_mismatch')
    payload = json.loads(raw.decode('utf-8'), object_pairs_hook=check._unique)
    entries = check._verify_catalog(payload, os.environ['UPDATE_PUBLIC_KEY'], require_newer=False)
    names = {f'proxy-workbench-{branding.PRODUCT_VERSION}-{target}' for target in check.TARGETS}
    if entries.keys() != names or any(
            e.max_data_schema != db.SCHEMA_VERSION or e.extra['target_data_schema'] != db.SCHEMA_VERSION
            for e in entries.values()):
        raise check.Refusal('unexpected_targets')
    return raw, entries


def asset(asset_info, digest, size):
    if (not positive(asset_info['id']) or asset_info['name'] != origin.CATALOG
            or asset_info['size'] != size or asset_info['digest'] != 'sha256:' + digest
            or asset_info['state'] != 'uploaded' or asset_info['uploader']['login'] != 'github-actions[bot]'):
        raise check.Refusal('unexpected_upload')
    return asset_info['id']


def release(tag, commit, entries, uploaded=None):
    if origin._tag_commit(tag) != commit:
        raise check.Refusal('wrong_commit')
    info = origin._api('releases/tags/' + tag)
    if (not positive(info['id']) or info['prerelease'] is not False or not info['published_at']
            or info.get('immutable', False) is not False):
        raise check.Refusal('ineligible_release')
    digests, catalog = origin._release_digests(tag, info, for_update=False)
    assets = {item['name']: item for item in info['assets']}
    if (any(not positive(item['id']) or not positive(item['size']) for item in assets.values())
            or len({item['id'] for item in assets.values()}) != len(assets)):
        raise check.Refusal('invalid_inventory')
    if uploaded is None:
        if catalog is not None:
            raise check.Refusal('catalog_exists')
    else:
        identifier, digest, size = uploaded
        if asset(assets.pop(origin.CATALOG), digest, size) != identifier:
            raise check.Refusal('unexpected_upload')
    for name, entry in entries.items():
        if digests[name] != entry.sha256 or assets[name]['size'] != entry.size:
            raise check.Refusal('artifact_mismatch')
    return info['id'], digests, {name: (item['id'], item['size']) for name, item in assets.items()}


def attest(tag, commit, entries, digests):
    names = sorted({*entries, origin.INDEX})
    patterns = [arg for name in names for arg in ('--pattern', name)]
    with tempfile.TemporaryDirectory() as folder:
        origin.gh('release', 'download', tag, '--repo', origin.REPOSITORY, '--dir', folder, *patterns, timeout=600)
        origin.verify_files(Path(folder), names, digests, commit)


def main():
    attempted = False
    try:
        tag, commit, run, digest = confirm()
        artifact = prepared_artifact(run, commit)
        raw, entries = reviewed_catalog(artifact, digest)
        before = release(tag, commit, entries)
        attest(tag, commit, entries, before[1])
        if prepared_artifact(run, commit) != artifact or release(tag, commit, entries) != before:
            raise check.Refusal('changed_during_check')

        # Bind the single create to the numeric release, never to an API-provided
        # upload URL. GitHub rejects duplicate names, including a concurrent create.
        path = f'/repos/{origin.REPOSITORY}/releases/{before[0]}/assets?name=updates.json'
        attempted = True
        result = request('uploads.github.com', path, body=raw)
        identifier = asset(json.loads(result, object_pairs_hook=check._unique), digest, len(raw))
        if release(tag, commit, entries, (identifier, digest, len(raw))) != before:
            raise check.Refusal('release_changed')
    except (check.Refusal, origin.VerificationError, desktop.UpdateError, OSError, HTTPException, KeyError,
            TypeError, ValueError, RecursionError, IndexError, zipfile.BadZipFile, zlib.error, NotImplementedError) as error:
        if attempted:
            print('Upload unconfirmed. Stop and inspect the release. Do not retry.', file=sys.stderr)
        else:
            code = error.code if isinstance(error, origin.VerificationError) else (
                str(error) if isinstance(error, check.Refusal) else 'invalid_input_or_unavailable')
            print(f'No upload attempted ({code}).', file=sys.stderr)
        return 1
    print(f'Verified updates.json for {tag} ({commit}), preparation {run}, SHA-256 {digest}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
